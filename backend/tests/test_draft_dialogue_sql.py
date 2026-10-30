"""Actual PostgreSQL transaction/cancellation boundaries, isolated test DB only."""
import asyncio
import os
from uuid import uuid4
from unittest.mock import AsyncMock
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from app.database import Base, AssistantSession
from app import draft_dialogue


def test_committed_publication_cancel_and_concurrent_message(monkeypatch):
    async def run():
        engine = create_async_engine(os.environ["DATABASE_URL"])
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        sid = uuid4()
        provider = AsyncMock()
        entered, release = asyncio.Event(), asyncio.Event()
        async def generate(**kwargs):
            entered.set()
            await release.wait()
            return {"text":"自然解释", "refs":["place_0"]}
        provider.explain_execution.side_effect = generate
        monkeypatch.setattr(draft_dialogue, "ModelCompanionProvider", lambda: provider)
        monkeypatch.setattr(draft_dialogue, "memory_prompt", lambda env: {})
        async with sessions() as db:
            row = AssistantSession(id=sid, messages=[{"id":"m","user":"plan","assistant":"receipt"}],
                pending_action={"presentation":{"prepared_id":"p","presentation_hash":"h"}})
            db.add(row)
            await db.commit()
            task = asyncio.create_task(draft_dialogue.complete_draft_reply(db,row,message_id="m",message="plan",envelope=None))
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
            task = asyncio.create_task(draft_dialogue.complete_draft_reply(db,row,message_id="m",message="plan",envelope=None))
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
