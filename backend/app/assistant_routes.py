import uuid
from fastapi import APIRouter, Depends, HTTPException, Request, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from pydantic import ConfigDict
from typing import Literal
from sqlalchemy.ext.asyncio import AsyncSession

from app.account_scope import account_id, require_owned_trip, require_owned_conversation
from app.assistant_service import AssistantToolError, confirm_action, get_or_create_session, reset_pre_trip_session, send_message, session_response
from app.database import get_session, session_factory
from app.maps_service import MapProviderError
from app.planning_errors import PlannerProviderError
from app.planning_intent_service import UnsupportedPlanningIntentError, IntentContextError
from app.repository import TripNotFoundError

from app.assistant_context import ContextEnvelope
from app.assistant_places import request_place_port

def get_place_port(request: Request):
    return request_place_port(request)

router = APIRouter(prefix="/api/v1/assistant", tags=["assistant"])


class SessionInput(BaseModel):
    session_id: uuid.UUID | None = None
    trip_id: uuid.UUID | None = None
    new_session: bool = False


@router.get("/sessions")
async def history_endpoint(request: Request, offset: int = Query(default=0, ge=0),
                           limit: int = Query(default=30, ge=1, le=100), db: AsyncSession = Depends(get_session)):
    from app.assistant_sessions import list_sessions, request_owner
    return await list_sessions(db, request_owner(request), offset, limit, account_owner=account_id(request))


@router.get("/candidate-drafts/{draft_id}/conversation")
async def candidate_conversation(draft_id: uuid.UUID, request: Request, version: int = Query(ge=1), db: AsyncSession = Depends(get_session)):
    from sqlalchemy import select
    from app.database import AssistantSession
    from app.assistant_sessions import can_read, request_owner
    owner = request_owner(request)
    account = account_id(request)
    if account is not None:
        await require_accessible_draft(request, draft_id)
    pending = AssistantSession.pending_action
    rows = (await db.scalars(select(AssistantSession).where(
        pending["owner_id"].as_string() == owner,
        pending["kind"].as_string() == "itinerary_candidate_v2",
        pending["presentation"]["draft_id"].as_string() == str(draft_id)))).all()
    rows = [r for r in rows if can_read(r, owner) and r.pending_action["presentation"].get("draft_version")==version]
    if len(rows) != 1:
        raise HTTPException(409, detail={"message":"这份候选已更新、确认或撤回。请刷新草稿，或从对话历史查看原安排。"})
    await require_owned_conversation(db, account, rows[0].id)
    return session_response(rows[0])


@router.get("/sessions/{session_id}")
async def read_session_endpoint(session_id: uuid.UUID, request: Request, db: AsyncSession = Depends(get_session)):
    from app.assistant_sessions import owned_session, request_owner
    return session_response(await owned_session(db, session_id, request_owner(request)))


@router.post("/sessions/{session_id}/messages/{message_id}/fork")
async def fork_endpoint(session_id: uuid.UUID, message_id: uuid.UUID, request: Request, db: AsyncSession = Depends(get_session)):
    from app.assistant_sessions import fork_question, request_owner
    row, topic = await fork_question(db, session_id, message_id, request_owner(request))
    return {"session": session_response(row), "topic_id": topic}


@router.post("/sessions/{session_id}/messages/{message_id}/cancel")
async def cancel_endpoint(session_id: uuid.UUID, message_id: uuid.UUID, request: Request, db: AsyncSession = Depends(get_session)):
    from app.assistant_sessions import owned_session, request_owner
    from app.assistant_stream import cancel_turn
    await owned_session(db, session_id, request_owner(request))
    await db.rollback()
    return {"status": await cancel_turn(str(session_id), str(message_id))}


class MessageInput(BaseModel):
    context: ContextEnvelope | None = None
    message: str = Field(min_length=1, max_length=4000)
    message_id: uuid.UUID
    selected_day_id: uuid.UUID | None = None
    selected_activity_id: uuid.UUID | None = None


async def require_accessible_draft(request: Request, draft_id: uuid.UUID):
    from asyncio import to_thread
    from app.drafts.repository import DraftError
    try:
        await to_thread(request.app.state.draft_service.repository.get,
                        request.state.authenticated_owner, draft_id)
    except DraftError as exc:
        raise HTTPException(404, "草稿不存在") from exc


async def check_message_scope(request: Request, db: AsyncSession, payload: MessageInput):
    owner = account_id(request)
    if owner is None:
        return
    if payload.selected_day_id:
        await require_owned_trip(db, owner, payload.selected_day_id, reference="day_plan_id")
    if payload.selected_activity_id:
        await require_owned_trip(db, owner, payload.selected_activity_id, reference="activity_id")
    context = payload.context
    if context is None:
        return
    if context.read_trip_id:
        await require_owned_trip(db, owner, context.read_trip_id)
    if context.action_target:
        await require_owned_trip(db, owner, context.action_target.trip_id)
        if context.action_target.revision_id:
            await require_owned_trip(db, owner, context.action_target.revision_id, reference="revision_id")
    if context.read_draft_id:
        await require_accessible_draft(request, context.read_draft_id)


@router.post('/sessions/{session_id}/runs/{run_id}/cancel')
async def cancel_session_run_endpoint(session_id: uuid.UUID,run_id: uuid.UUID,request: Request,db: AsyncSession=Depends(get_session)):
    from app.assistant_sessions import cancel_session_run,request_owner
    return await cancel_session_run(db,session_id,run_id,request_owner(request))


class DecisionInput(BaseModel):
    action_id: uuid.UUID
    accept: bool


class CandidateDecisionInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    protocol_version: Literal[2]
    request_id: uuid.UUID
    prepared_id: uuid.UUID
    prepared_hash: str = Field(min_length=64, max_length=64)
    presentation_hash: str = Field(min_length=64, max_length=64)
    accept: bool


class CandidateRefreshInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: uuid.UUID
    prepared_id: uuid.UUID
    prepared_hash: str = Field(min_length=64,max_length=64)
    presentation_hash: str = Field(min_length=64,max_length=64)


@router.post("/sessions/{session_id}/candidate-refresh")
async def refresh_candidate_endpoint(session_id: uuid.UUID, payload: CandidateRefreshInput, request: Request, db: AsyncSession=Depends(get_session)):
    from app.conversation_candidate.service import refresh_candidate
    from app.draft_promotion.contracts import PromotionError
    from app.assistant_sessions import request_owner
    service=getattr(request.app.state,"draft_promotion_service",None)
    if not service:raise HTTPException(503,detail={"message":"候选核对服务暂不可用。"})
    try:
        return session_response(await refresh_candidate(db,service,request_owner(request),session_id,payload))
    except (PromotionError,ValueError) as exc:
        raise HTTPException(409,detail={"message":str(exc)}) from None


@router.post("/sessions/{session_id}/candidate-decision")
async def candidate_decision_endpoint(session_id: uuid.UUID, payload: CandidateDecisionInput, request: Request):
    from app.conversation_candidate.service import decide_candidate
    from app.draft_promotion.contracts import PromotionError
    service = getattr(request.app.state, "draft_promotion_service", None)
    owner = getattr(request.state, "authenticated_owner", None)
    if not service or not owner:
        raise HTTPException(503, {"code": "owner_boundary_not_configured", "message": "当前保存边界尚未配置。"})
    try:
        return session_response(await decide_candidate(service, owner, session_id, payload))
    except PromotionError as exc:
        raise HTTPException(exc.status, {"code": exc.code, "message": exc.message}) from None


async def respond(operation):
    try:
        return session_response(await operation)
    except TripNotFoundError as exc:
        raise HTTPException(404, "旅行不存在") from exc
    except (AssistantToolError, UnsupportedPlanningIntentError, IntentContextError) as exc:
        raise HTTPException(422, {"message": str(exc)}) from exc
    except (MapProviderError, PlannerProviderError) as exc:
        raise HTTPException(502, {"message": str(exc)}) from exc


async def check_session_owner(request, db, session_id):
    if getattr(request.state, "authenticated_owner", None):
        from app.assistant_sessions import owned_session
        await owned_session(db, session_id, request.state.authenticated_owner)


@router.post("/sessions")
async def session_endpoint(payload: SessionInput, request: Request, db: AsyncSession = Depends(get_session)):
    owner = getattr(request.state, "authenticated_owner", None)
    account = account_id(request)
    if owner and payload.session_id:
        from app.assistant_sessions import owned_session
        await require_owned_conversation(db, account, payload.session_id)
        await owned_session(db, payload.session_id, owner)
    if payload.trip_id is not None:
        await require_owned_trip(db, account, payload.trip_id)
    try:
        row = await get_or_create_session(db, payload.trip_id, session_id=payload.session_id,
                                          new_session=payload.new_session, owner=owner, account_owner=account)
    except TripNotFoundError as exc:
        raise HTTPException(404, "旅行不存在") from exc
    except AssistantToolError as exc:
        raise HTTPException(422, {"message": str(exc)}) from exc
    if owner:
        from app.assistant_sessions import can_read
        if not can_read(row, owner):
            raise HTTPException(404, "对话不存在")
        if (row.applied_actions or {}).get("conversation-owner") != owner:
            row.applied_actions = {**(row.applied_actions or {}), "conversation-owner": owner}
            await db.commit()
    return session_response(row)


@router.post("/sessions/{session_id}/reset")
async def reset_session_endpoint(session_id: uuid.UUID, request: Request, db: AsyncSession = Depends(get_session)):
    await check_session_owner(request, db, session_id)
    return await respond(reset_pre_trip_session(db, session_id))


@router.post("/sessions/{session_id}/messages")
async def message_endpoint(session_id: uuid.UUID, payload: MessageInput, request: Request, db: AsyncSession = Depends(get_session), place_port=Depends(get_place_port)):
    await check_session_owner(request, db, session_id)
    await check_message_scope(request, db, payload)
    if not payload.message.strip():
        raise HTTPException(422, "请输入你的需求")
    return await respond(send_message(db, session_id, payload.message.strip(), payload.message_id,
        selected_day_id=payload.selected_day_id, selected_activity_id=payload.selected_activity_id, context=payload.context, place_port=place_port))


@router.post("/sessions/{session_id}/decision")
async def decision_endpoint(session_id: uuid.UUID, payload: DecisionInput, request: Request, db: AsyncSession = Depends(get_session)):
    await check_session_owner(request, db, session_id)
    return await respond(confirm_action(db, session_id, str(payload.action_id), payload.accept))


@router.post("/sessions/{session_id}/messages/stream")
async def stream_message_endpoint(session_id: uuid.UUID, payload: MessageInput, request: Request, place_port=Depends(get_place_port)):
    if not payload.message.strip():
        raise HTTPException(422, "请输入你的需求")
    from app.assistant_stream import session_events
    if getattr(request.state, "authenticated_owner", None):
        from app.assistant_sessions import owned_session
        async with session_factory() as ownership_db:
            await owned_session(ownership_db, session_id, request.state.authenticated_owner)
            await check_message_scope(request, ownership_db, payload)
    async def events():
        # Own the DB lifetime inside the iterator, including older FastAPI
        # versions that finalize yield dependencies before sending the body.
        async with session_factory() as db:
            async def operation():
                return await respond(send_message(db, session_id, payload.message.strip(), payload.message_id,
                    selected_day_id=payload.selected_day_id, selected_activity_id=payload.selected_activity_id, context=payload.context, place_port=place_port))
            async for event in session_events(operation, db, correlation_id=str(payload.message_id),
                    session_id=str(session_id), message=payload.message, context=payload.context):
                yield event
    return StreamingResponse(events(), media_type="text/event-stream",
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"})
