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


async def list_sessions(db, owner, offset=0, limit=30):
    assigned = AssistantSession.applied_actions["conversation-owner"].as_string()
    condition = assigned == owner
    if owner == os.environ.get("ROAMSYNC_INTEGRATION_OWNER"):
        condition = or_(condition, assigned.is_(None))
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
    history = copy.deepcopy(original.messages[:index])
    for turn in history:
        if turn.get("context"):
            turn["context"]["topic_id"] = topic
            turn["context"]["action_target"] = None
            turn["context"]["preview_action_id"] = None
        # A historical preview is readable text, never a new adoption authority.
        for key in ("candidate", "planning_brief"):
            turn.pop(key, None)
    branch = AssistantSession(id=identity, trip_id=original.trip_id, messages=history,
        applied_actions={"conversation-owner": owner, "conversation-topic": topic,
            "conversation-parent": {"session_id": str(original.id), "message_id": str(message_id),
                                    "title": summary(original)["title"]}}, pending_action=None, latest_run_id=None)
    db.add(branch)
    await db.commit()
    return branch, topic
