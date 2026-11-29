"""Conversation controls preserve prior history and formal adoption boundaries."""
import asyncio
import copy
from datetime import datetime, UTC
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

from app.assistant_sessions import can_read, fork_question
from app.assistant_stream import cancel_turn, emit, running_turns, session_events


def test_reading_old_unverifiable_candidate_preserves_conversation_and_disables_adoption():
    from app.assistant_service import session_response

    message = {"user": "之前的安排", "context": {"topic_id": "old-topic", "surface": "retired-surface"}}
    presentation = {"stage": "ready", "evidence_expires_at": "2099-01-01T00:00:00Z"}
    row = SimpleNamespace(id=uuid4(), trip_id=None, latest_run_id=None, messages=[message], applied_actions={},
        pending_action={"kind": "itinerary_candidate_v2", "conditions_hash": "old-binding",
                        "topic_id": "old-topic", "presentation": presentation})
    response = session_response(row)

    assert response["messages"] == [message]
    assert response["candidate"]["stage"] == "needs_review"
    assert row.pending_action["presentation"]["stage"] == "ready"


def test_worker_stop_is_bound_to_the_owned_conversation_and_revokes_the_claim():
    import os
    import pytest
    from fastapi import HTTPException
    from sqlalchemy import select
    from sqlalchemy.ext.asyncio import create_async_engine,async_sessionmaker
    from sqlalchemy.pool import NullPool
    from datetime import date,timedelta
    from app.database import AssistantSession,PlanningRun,Trip
    from app.repository import create_trip
    from app.schemas import TripCreate
    from app.assistant_sessions import cancel_session_run
    from app.planning_claim import PlanningClaim,active_claim,assert_planning_claim,LostPlanningClaim
    engine=create_async_engine(os.environ['DATABASE_URL'],poolclass=NullPool)
    sessions=async_sessionmaker(engine,expire_on_commit=False)
    async def run():
        owner='cancel-test-'+str(uuid4())
        async with sessions() as db:
            trip=await create_trip(db,TripCreate(title='取消隔离测试',destination='成都',start_date=date(2026,11,1),end_date=date(2026,11,1)))
            task=PlanningRun(id=uuid4(),trip_id=trip.id,run_type='initial_plan',status='planning',
                base_trip_version=trip.version,user_request='生成候选',worker_id='attempt',worker_lease_expires_at=datetime.now(UTC)+timedelta(minutes=5))
            row=AssistantSession(id=uuid4(),trip_id=trip.id,latest_run_id=task.id,messages=[],applied_actions={'conversation-owner':owner})
            db.add(task);await db.flush();db.add(row);await db.commit()
            sid,rid,tid=row.id,task.id,trip.id
            with pytest.raises(HTTPException):await cancel_session_run(db,sid,uuid4(),owner)
            await db.rollback()
            result=await cancel_session_run(db,sid,rid,owner)
            assert result['status']=='cancelled' and task.worker_id is None
            token=active_claim.set(PlanningClaim(rid,tid,'attempt'))
            try:
                with pytest.raises(LostPlanningClaim):await assert_planning_claim(db,rid,tid)
            finally:active_claim.reset(token)
            await db.rollback()
            assert (await db.get(Trip,tid)).version==1
            assert (await cancel_session_run(db,sid,rid,owner))['status']=='finished'
            await db.delete(row);await db.flush();await db.delete(task);await db.flush();await db.delete(trip);await db.commit()
        await engine.dispose()
    asyncio.run(run())


def test_ownership_never_exposes_another_assigned_owner(monkeypatch):
    monkeypatch.setenv("ROAMSYNC_INTEGRATION_OWNER", "local")
    assert can_read(SimpleNamespace(applied_actions={}), "local")
    assert not can_read(SimpleNamespace(applied_actions={}), "different")
    assert not can_read(SimpleNamespace(applied_actions={"conversation-owner":"other"}), "local")


def test_question_branch_keeps_original_and_does_not_copy_adoption_authority(monkeypatch):
    monkeypatch.setenv("ROAMSYNC_INTEGRATION_OWNER", "local")
    async def run():
        sid, mid, trip = uuid4(), uuid4(), uuid4()
        messages=[{"id":str(uuid4()),"user":"前置偏好","assistant":"前置回答","candidate":{"old":True},
                   "context":{"topic_id":"old","action_target":{"operation":"accept_plan"}}},
                  {"id":str(mid),"user":"旧问题","assistant":"旧回答"}]
        before=copy.deepcopy(messages)
        row=SimpleNamespace(id=sid,trip_id=trip,messages=messages,applied_actions={"old-action":True},updated_at=datetime.now(UTC))
        db=SimpleNamespace(scalar=AsyncMock(return_value=row),add=Mock(),commit=AsyncMock())
        branch, topic=await fork_question(db,sid,mid,"local")
        assert row.messages==before and branch.trip_id==trip
        assert len(branch.messages)==1 and branch.messages[0]["context"]["topic_id"]==topic
        assert branch.messages[0]["context"]["action_target"] is None
        assert "candidate" not in branch.messages[0]
        assert branch.pending_action is None and branch.latest_run_id is None
        assert "old-action" not in branch.applied_actions
    asyncio.run(run())


def test_question_branch_does_not_relabel_hidden_topics_as_current_history(monkeypatch):
    monkeypatch.setenv('ROAMSYNC_INTEGRATION_OWNER','local')
    async def run():
        mid=uuid4()
        messages=[{'id':str(uuid4()),'user':'历史城市与条件','context':{'topic_id':'old'}},
            {'id':str(uuid4()),'user':'当前话题的前置要求','context':{'topic_id':'current'}},
            {'id':str(mid),'user':'编辑这里','context':{'topic_id':'current'}}]
        before=copy.deepcopy(messages)
        row=SimpleNamespace(id=uuid4(),trip_id=None,messages=messages,applied_actions={},updated_at=datetime.now(UTC))
        db=SimpleNamespace(scalar=AsyncMock(return_value=row),add=Mock(),commit=AsyncMock())
        branch,topic=await fork_question(db,row.id,mid,'local')
        assert [m['user'] for m in branch.messages]==['当前话题的前置要求']
        assert branch.messages[0]['context']['topic_id']==topic and row.messages==before
    asyncio.run(run())


def test_stop_discards_provisional_answer_and_removes_running_task():
    async def run():
        sid, mid=str(uuid4()), str(uuid4())
        row=SimpleNamespace(id=uuid4(),trip_id=None,messages=[],applied_actions={},pending_action=None,latest_run_id=None)
        db=SimpleNamespace(rollback=AsyncMock(),scalar=AsyncMock(return_value=row),commit=AsyncMock())
        async def operation():
            emit("answer_delta",delta="已核对的一段。")
            emit("preview",delta="临时回答的一段。")
            await asyncio.Event().wait()
        events=session_events(operation,db,session_id=sid,correlation_id=mid,message="三日游")
        await anext(events)
        assert '"type": "preview"' in await anext(events)
        assert await cancel_turn(sid,mid)=="cancelled"
        assert '"type": "preview_end"' in await anext(events)
        result=await anext(events)
        assert '"type": "done"' in result
        assert row.messages[0]["assistant"]=="回答已停止。"
        assert row.messages[0]["status"]=="cancelled"
        await events.aclose()
        assert (sid,mid) not in running_turns
    asyncio.run(run())


def test_history_and_fork_roundtrip_in_postgres_without_formal_changes():
    import os
    from sqlalchemy import select, func
    from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
    from sqlalchemy.pool import NullPool
    from app.database import AssistantSession, Trip, Activity
    from app.assistant_service import get_or_create_session
    from app.assistant_sessions import list_sessions, owned_session
    engine=create_async_engine(os.environ["DATABASE_URL"],poolclass=NullPool)
    sessions=async_sessionmaker(engine,expire_on_commit=False)
    async def run():
        owner="conversation-test-"+str(uuid4())
        async with sessions() as db:
            before=[await db.scalar(select(func.count()).select_from(model)) for model in (Trip,Activity)]
            original=await get_or_create_session(db,None,new_session=True,owner=owner)
            other=await get_or_create_session(db,None,new_session=True,owner="someone-else")
            mid=uuid4()
            original.messages=[{"id":str(mid),"user":"成都三天","assistant":"原回答","context":{"topic_id":"original"}}]
            await db.commit()
            branch,topic=await fork_question(db,original.id,mid,owner)
            assert (await owned_session(db,branch.id,owner)).applied_actions["conversation-topic"]==topic
            listed=await list_sessions(db,owner)
            ids={item["id"] for item in listed["items"]}
            assert str(original.id) in ids and str(branch.id) in ids and str(other.id) not in ids
            assert (await db.get(AssistantSession,original.id)).messages[0]["assistant"]=="原回答"
            after=[await db.scalar(select(func.count()).select_from(model)) for model in (Trip,Activity)]
            assert after==before
            for row in (branch,original,other):
                await db.delete(row)
            await db.commit()
        await engine.dispose()
    asyncio.run(run())
