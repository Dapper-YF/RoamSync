"""Publish a changed-source preview without transferring its old authorization."""
from uuid import UUID, uuid4

from sqlalchemy import select

from app.database import AssistantSession
from app.conversation_candidate.binding import row_conditions_hash
from app.conversation_candidate.presentation import candidate_presentation
from .contracts import PromotionError
from .guard import locked_draft
from .preparation import prepare, bind_hashes
from .repository import get_operation, prepared_plans, save_operation


def refresh_changes(before, after):
    old, new = candidate_presentation(before), candidate_presentation(after)
    changes = []
    previous = {item['ref']: item for item in old['stops']}
    for item in new['stops']:
        prior = previous.get(item['ref'])
        if not prior:
            changes.append(f"新增：{item['name']}")
            continue
        for field, label in [('name','地点'), ('address','地址'), ('start_time','开始时间'), ('end_time','结束时间')]:
            if item.get(field) != prior.get(field):
                changes.append(f"{item['name']} · {label}：{prior.get(field) or '未提供'} → {item.get(field) or '未提供'}")
    routes = {(r['from_ref'],r['to_ref'],r['day_date']):r for r in old['routes']}
    names = {item['ref']:item['name'] for item in new['stops']}
    for route in new['routes']:
        prior = routes.get((route['from_ref'],route['to_ref'],route['day_date']))
        if prior and prior['duration_minutes'] != route['duration_minutes']:
            changes.append(f"{names.get(route['from_ref'],'起点')} → {names.get(route['to_ref'],'终点')}：交通约{prior['duration_minutes']} → {route['duration_minutes']}分钟")
    return changes or ['地点或路线来源信息已更新，请核对完整行程后重新确认']


def matches_publication(row, owner, operation, plan):
    binding = operation.publication_binding or {}
    action = (row.pending_action if row else None) or {}
    view = action.get('presentation') or {}
    return (action.get('owner_id') == owner
        and action.get('kind') == 'itinerary_candidate_v2'
        and action.get('id') == binding.get('publication_id')
        and action.get('topic_id') == binding.get('topic_id')
        and action.get('conditions_hash') == row_conditions_hash(row, action.get('topic_id'))
        and view.get('prepared_id') == str(plan.id)
        and view.get('presentation_hash') == binding.get('presentation_hash'))


async def refresh_candidate(service, owner, operation, plan):
    """Persist invalidation first, then prepare outside locks; never adopt here."""
    binding = operation.publication_binding or {}
    if operation.status != 'needs_review' or not binding.get('session_id'):
        return operation
    session_id = UUID(binding['session_id'])
    async with service.sessions() as db, db.begin():
        current, _ = await get_operation(db, owner, operation.id, lock=True)
        if current.status != 'needs_review' or current.revoked_at or current.consumed_at:
            return current
        row = await db.scalar(select(AssistantSession).where(AssistantSession.id == session_id).with_for_update())
        if not matches_publication(row, owner, current, plan):
            return current
        row.pending_action = {**row.pending_action, 'presentation': {
            **row.pending_action['presentation'], 'stage': 'stale'}}
    # A failed provider request leaves a durable stale card, including after reload.
    try:
        async with service.sessions() as db:
            draft = await locked_draft(db, owner, plan.draft_id, plan.draft_version)
        request = plan.constraints.model_copy(update={'expected_version': draft.version, 'operation_id': None})
        # Fresh evidence can require more travel time. Preserve reviewed
        # windows and retain each visit's start whenever it still fits.
        updated = await prepare(draft, request, service.places,
            earliest_starts={activity.ref: activity.planned_start_time for activity in plan.activities},
            preserved_starts={window.ref: window.start_time for window in plan.windows if window.start_time},
            preserved_window_ends={window.ref: window.end_time for window in plan.windows if window.end_time})
        updated.change_summary = refresh_changes(plan, updated)
        bind_hashes(updated)
    except Exception:
        return operation
    async with service.sessions() as db, db.begin():
        current, record = await get_operation(db, owner, operation.id, lock=True)
        if current.status != 'needs_review' or current.revoked_at or current.consumed_at:
            return current
        try:
            await locked_draft(db, owner, plan.draft_id, plan.draft_version)
        except PromotionError:
            return current
        row = await db.scalar(select(AssistantSession).where(AssistantSession.id == session_id).with_for_update())
        if not matches_publication(row, owner, current, plan):
            return current
        await db.execute(prepared_plans.insert().values(id=str(updated.id), owner_id=owner,
            snapshot=updated.model_dump(mode='json')))
        row.pending_action = {**row.pending_action, 'id': str(uuid4()),
            'presentation': candidate_presentation(updated)}
        current.error = ('地点或路线信息发生变化，行程卡已更新；请查看后重新保存。'
            if not updated.coverage.blockers else '行程卡已按最新信息更新，请先调整卡片中的时间或路线问题。')
        await save_operation(db, current, record)
        return current
