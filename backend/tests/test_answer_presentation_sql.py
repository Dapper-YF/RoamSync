"""Optional media commits against the exact saved answer, on isolated PG only."""
import asyncio
import os
from uuid import uuid4
import pytest
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from app.database import Base, AssistantSession
from app import answer_presentation as module


@pytest.mark.parametrize('change',['none','message','candidate','body','cancel'])
def test_post_commit_media_guard(monkeypatch,change):
    async def run():
        engine=create_async_engine(os.environ['DATABASE_URL'])
        async with engine.begin() as conn: await conn.run_sync(Base.metadata.create_all)
        factory=async_sessionmaker(engine,expire_on_commit=False)
        sid=uuid4();mid=str(uuid4())
        async with factory() as db:
            row=AssistantSession(id=sid,messages=[{'id':mid,'user':'介绍园林','assistant':'正文完整。'}],pending_action={'presentation':{'prepared_id':'p','presentation_hash':'h'}})
            db.add(row);await db.commit()
            async def prepare(turn):
                assert not db.in_transaction()
                async with factory() as other:
                    current=await other.get(AssistantSession,sid)
                    assert current.messages[-1]['assistant']=='正文完整。'
                    if change=='message':current.messages=[*current.messages,{'id':str(uuid4()),'assistant':'新回合'}]
                    if change=='candidate':current.pending_action={'presentation':{'prepared_id':'q','presentation_hash':'j'}}
                    if change=='body':current.messages=[{**current.messages[-1],'assistant':'新正文'}]
                    if change=='cancel':current.messages=[{**current.messages[-1],'status':'cancelled'}]
                    await other.commit()
                return {'version':1,'text_blocks':[{'id':'b0','markdown':'正文完整。'}],'inserts':[]}
            monkeypatch.setattr(module,'prepare',prepare)
            await module.attach(db,row,mid)
        async with factory() as db:
            row=await db.get(AssistantSession,sid)
            assert ('presentation' in row.messages[0])==(change=='none')
            assert row.pending_action['presentation']['prepared_id']==('q' if change=='candidate' else 'p')
        await engine.dispose()
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy()) if os.name=='nt' else None
    asyncio.run(run())
