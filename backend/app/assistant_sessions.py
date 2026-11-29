"""Owner-bound conversation history and non-destructive question branches."""
import copy
import os
import uuid

from fastapi import HTTPException
from sqlalchemy import select, or_

from app.database import AssistantSession


def request_owner(request):
    owner = getattr(request.state, "authenticated_owner", None)
    if not owner:
        raise HTTPException(503, {"code": "owner_boundary_not_configured", "message": "请通过正式页面打开对话。"})
    return owner


def can_read(row, owner):
    if row.owner_id is not None:
        return str(row.owner_id) == owner
    assigned = (row.applied_actions or {}).get("conversation-owner")
    # Only the configured local owner can inherit pre-ownership local history.
    return assigned == owner or (assigned is None and owner == os.environ.get("ROAMSYNC_INTEGRATION_OWNER"))


async def owned_session(db, session_id, owner, *, lock=False):
    query = select(AssistantSession).where(AssistantSession.id == session_id).execution_options(populate_existing=True)
    if lock:
        query = query.with_for_update()
    row = await db.scalar(query)
    if row is None or not can_read(row, owner):
        raise HTTPException(404, "对话不存在")
    return row


def summary(row):
    messages = row.messages or []
    first = next((m.get("user", "").strip() for m in messages if m.get("user", "").strip()), "新对话")
    context = next((m["context"] for m in reversed(messages) if m.get("context")), {})
    return {"id": str(row.id), "trip_id": str(row.trip_id) if row.trip_id else None,
            "title": first[:48], "updated_at": row.updated_at.isoformat(),
            "topic_id": context.get("topic_id"), "parent": (row.applied_actions or {}).get("conversation-parent")}


async def list_sessions(db, owner, offset=0, limit=30, *, account_owner=None):
    assigned = AssistantSession.applied_actions["conversation-owner"].as_string()
    condition = assigned == owner
    if owner == os.environ.get("ROAMSYNC_INTEGRATION_OWNER"):
        condition = or_(condition, assigned.is_(None))
    if account_owner is not None:
        from app.database import Trip
        condition = (AssistantSession.owner_id == account_owner) & (
            AssistantSession.trip_id.is_(None) | AssistantSession.trip_id.in_(
                select(Trip.id).where(Trip.owner_id == account_owner)
            )
        )
    rows = (await db.scalars(select(AssistantSession).where(condition)
        .order_by(AssistantSession.updated_at.desc(), AssistantSession.id.desc()).offset(offset).limit(limit + 1))).all()
    return {"items": [summary(row) for row in rows[:limit]], "has_more": len(rows) > limit}


async def fork_question(db, session_id, message_id, owner):
    original = await owned_session(db, session_id, owner, lock=True)
    index = next((i for i, message in enumerate(original.messages) if message.get("id") == str(message_id)), None)
    if index is None:
        raise HTTPException(404, "找不到要编辑的提问")
    identity = uuid.uuid4()
    topic = f"discovery-{identity}"
    prefix = original.messages[:index]
    target_context = original.messages[index].get('context')
    target_topic = ((target_context or {}).get('topic_id') if isinstance(target_context,dict)
        else next((m['context'].get('topic_id') for m in reversed(prefix) if isinstance(m.get('context'),dict)), None))
    history = copy.deepcopy([m for m in prefix
        if (m.get('context') or {}).get('topic_id') == target_topic and m.get('status') != 'cancelled'])
    for turn in history:
        if turn.get("context"):
            turn["context"]["topic_id"] = topic
            turn["context"]["action_target"] = None
            turn["context"]["preview_action_id"] = None
        # A historical preview is readable text, never a new adoption authority.
        for key in ("candidate", "planning_brief"):
            turn.pop(key, None)
    branch = AssistantSession(id=identity, trip_id=original.trip_id, owner_id=original.owner_id, messages=history,
        applied_actions={"conversation-owner": owner, "conversation-topic": topic,
            "conversation-parent": {"session_id": str(original.id), "message_id": str(message_id),
                                    "title": summary(original)["title"]}}, pending_action=None, latest_run_id=None)
    db.add(branch)
    await db.commit()
    return branch, topic
async def cancel_session_run(db, session_id, run_id, owner):
    """End this conversation's unfinished worker attempt without undoing a Trip."""
    from sqlalchemy import select
    from app.database import Trip, PlanningRun
    row=await owned_session(db,session_id,owner)
    if row.latest_run_id!=run_id or row.trip_id is None:
        raise HTTPException(404,'planning run not found in this conversation')
    # Keep the shared writer lock order: Trip, then Run. No provider calls here.
    await db.scalar(select(Trip.id).where(Trip.id==row.trip_id).with_for_update())
    run=await db.scalar(select(PlanningRun).where(PlanningRun.id==run_id,
        PlanningRun.trip_id==row.trip_id).with_for_update())
    if run is None:
        raise HTTPException(404,'planning run not found')
    if run.status not in {'queued','researching','planning','validating'}:
        return {'status':'finished','run_id':str(run_id)}
    run.status='cancelled'
    run.worker_id=None
    run.worker_lease_expires_at=None
    run.response_text='已停止生成，已保存安排保持原样。'
    await db.commit()
    return {'status':'cancelled','run_id':str(run_id)}
