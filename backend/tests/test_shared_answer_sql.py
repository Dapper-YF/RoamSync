"""Actual PostgreSQL transaction/cancellation boundaries, isolated test DB only."""
import asyncio
import os
from uuid import uuid4
from unittest.mock import AsyncMock
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from app.database import Base, AssistantSession
from app import shared_answer


@pytest.mark.parametrize('outcome', ['failed', 'timed_out', 'cancelled', 'superseded'])
def test_pending_explanation_settles_without_reverting_publication(monkeypatch, outcome):
    async def run():
        engine = create_async_engine(os.environ['DATABASE_URL'])
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        sid = uuid4()
        entered = asyncio.Event()
        async def generate(*args, **kwargs):
            entered.set()
            if outcome == 'cancelled': await asyncio.Event().wait()
            if outcome == 'failed': raise ValueError('invalid full answer')
            if outcome == 'timed_out': raise TimeoutError()
            from app.companion_contracts import CompanionDraft
            return CompanionDraft(response_text='obsolete explanation')
        provider = AsyncMock(); provider.generate.side_effect = generate
        monkeypatch.setattr(shared_answer, 'ModelCompanionProvider', lambda: provider)
        monkeypatch.setattr(shared_answer, 'memory_prompt', lambda env: {})
        async with sessions() as db:
            row = AssistantSession(id=sid, pending_action={'presentation':{'prepared_id':'v3','presentation_hash':'h3'}},
                messages=[{'id':'m','user':'edit','assistant':'receipt','dialogue_status':'pending'}])
            if outcome == 'superseded': row.messages = [*row.messages, {'id':'new','assistant':'later'}]
            db.add(row); await db.commit()
            task = asyncio.create_task(shared_answer.complete_candidate_answer(db,row,message_id='m',message='edit',envelope=None))
            if outcome == 'cancelled':
                await entered.wait(); task.cancel()
                with pytest.raises(asyncio.CancelledError): await task
            else: await task
        async with sessions() as db:
            saved = await db.get(AssistantSession, sid)
            assert saved.pending_action['presentation']['prepared_id'] == 'v3'
            assert saved.messages[0]['dialogue_status'] == ('cancelled' if outcome == 'cancelled' else 'failed')
            assert 'obsolete' not in saved.messages[0]['assistant']
            if outcome == 'superseded': assert saved.messages[-1] == {'id':'new','assistant':'later'}
        await engine.dispose()
    import sys
    if sys.platform == 'win32': asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(run())


def test_committed_publication_cancel_and_concurrent_message(monkeypatch):
    async def run():
        engine = create_async_engine(os.environ["DATABASE_URL"])
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        sid = uuid4()
        provider = AsyncMock()
        entered, release = asyncio.Event(), asyncio.Event()
        async def generate(*args, **kwargs):
            entered.set()
            await release.wait()
            return __import__("app.companion_contracts",fromlist=["CompanionDraft"]).CompanionDraft(response_text="自然解释")
        provider.generate.side_effect = generate
        monkeypatch.setattr(shared_answer, "ModelCompanionProvider", lambda: provider)
        monkeypatch.setattr(shared_answer, "memory_prompt", lambda env: {})
        async with sessions() as db:
            row = AssistantSession(id=sid, messages=[{"id":"m","user":"plan","assistant":"receipt"}],
                pending_action={"presentation":{"prepared_id":"p","presentation_hash":"h"}})
            db.add(row)
            await db.commit()
            task = asyncio.create_task(shared_answer.complete_candidate_answer(db,row,message_id="m",message="plan",envelope=None))
            await entered.wait()
            assert not db.in_transaction()
            async with sessions() as other:
                current = await other.scalar(select(AssistantSession).where(AssistantSession.id==sid).with_for_update())
                current.messages = [*current.messages, {"id":"new", "assistant":"new"}]
                await other.commit()
            release.set()
            await task
            assert row.messages[-1]["id"] == "new"
            assert row.messages[0]["assistant"] == "receipt"
            entered.clear(); release.clear()
            task = asyncio.create_task(shared_answer.complete_candidate_answer(db,row,message_id="m",message="plan",envelope=None))
            await entered.wait()
            task.cancel()
            with pytest.raises(asyncio.CancelledError): await task
        async with sessions() as db:
            saved = await db.get(AssistantSession,sid)
            assert saved.pending_action["presentation"]["prepared_id"] == "p"
            assert saved.messages[-1]["id"] == "new"
        await engine.dispose()
    import sys
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(run())
