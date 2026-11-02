"""Real isolated SQL commits: previews cannot become saved facts."""
import asyncio
import json
import os
import sys
from uuid import uuid4

import pytest
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from app.database import Base, AssistantSession
from app.assistant_stream import session_events, emit, cancel_turn, committed_session, public_work
from app.answer_presentation import with_rich_content
from app.assistant_service import session_response


def run(coroutine):
    if sys.platform == 'win32':
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(coroutine)


@pytest.mark.parametrize('published', [False, True])
def test_reset_and_cancel_keep_only_committed_business_state(published):
    async def scenario():
        engine = create_async_engine(os.environ['DATABASE_URL'])
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        sid, mid = uuid4(), str(uuid4())
        async with sessions() as db:
            row = AssistantSession(id=sid, messages=[], pending_action={'original':'retained'})
            db.add(row); await db.commit()
            async def operation():
                async with public_work('candidate_prepare'):
                    emit('answer_delta', delta='撤销的未经验证正文。')
                    emit('preview', delta='尚未提交的预览。')
                    emit('reset')
                    if published:
                        row.pending_action = {'committed':'new candidate'}
                        row.messages = [{'id':mid,'user':'调整','assistant':'候选回执','dialogue_status':'pending'}]
                        await db.commit()
                        committed_session(row, 'candidate')
                    emit('status', message='test gate')
                    await asyncio.Event().wait()
            iterator = session_events(operation, db, session_id=str(sid), correlation_id=mid, message='调整')
            received=[]
            while True:
                event=json.loads((await anext(iterator)).removeprefix('data: '))
                received.append(event)
                if event.get('message')=='test gate': break
            assert not any(e['type']=='answer_delta' for e in received)
            assert await cancel_turn(str(sid),mid)=='cancelled'
            tail=[json.loads(frame.removeprefix('data: ')) async for frame in iterator]
            assert tail[-1]['type']=='done'
        async with sessions() as db:
            saved=await db.get(AssistantSession,sid)
            assert saved.messages[-1]['status']=='cancelled'
            assert '撤销' not in saved.messages[-1]['assistant']
            assert '预览' not in saved.messages[-1]['assistant']
            assert saved.pending_action==({'committed':'new candidate'} if published else {'original':'retained'})
            if published: assert saved.messages[-1]['dialogue_status']=='cancelled'
            assert not any(s['state']=='running' for s in saved.messages[-1]['public_progress'])
        await engine.dispose()
    run(scenario())


def test_canonical_text_is_committed_before_media_and_survives_stop(monkeypatch):
    async def scenario():
        engine=create_async_engine(os.environ['DATABASE_URL'])
        async with engine.begin() as connection: await connection.run_sync(Base.metadata.create_all)
        sessions=async_sessionmaker(engine,expire_on_commit=False)
        sid,mid=uuid4(),str(uuid4())
        media_entered=asyncio.Event()
        async def media(*args):
            media_entered.set()
            await asyncio.Event().wait()
        monkeypatch.setattr('app.answer_presentation.prepare',media)
        async with sessions() as db:
            row=AssistantSession(id=sid,messages=[])
            db.add(row);await db.commit()
            @with_rich_content
            async def operation(db,session_id,message,message_id):
                row.messages=[{'id':mid,'user':'看照片','assistant':'公开正文。照片如下。','visual_subjects':[{'subject':'园林'}]}]
                await db.commit()
                return row
            async def response():return session_response(await operation(db,sid,'看照片',mid))
            iterator=session_events(response,db,session_id=str(sid),correlation_id=mid,message='看照片')
            while True:
                event=json.loads((await anext(iterator)).removeprefix('data: '))
                if event['type']=='session_update':break
            assert event['phase']=='answer'
            assert event['session']['messages'][-1]['assistant']=='公开正文。'
            async with sessions() as other:
                saved=await other.get(AssistantSession,sid)
                assert saved.messages[-1]['assistant']=='公开正文。'
            await media_entered.wait()
            await cancel_turn(str(sid),mid)
            tail=[json.loads(frame.removeprefix('data: ')) async for frame in iterator]
            assert tail[-1]['session']['messages'][-1]['dialogue_status']=='complete'
            assert tail[-1]['session']['messages'][-1]['assistant']=='公开正文。'
        await engine.dispose()
    run(scenario())
