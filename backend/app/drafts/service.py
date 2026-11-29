import asyncio
import json
import logging
import re
from datetime import UTC, datetime
from openai import APIConnectionError, APITimeoutError, APIStatusError
from pydantic import BaseModel, ConfigDict, Field

from app.model_client import build_model_client, create_model_response
from app.connection_diagnostics import network_failure_reason
from app.place_content.contracts import SearchQuery
from .contracts import DraftPlan
from .repository import DraftError
from app.requirements import capture_explicit_requirements, valid_records, project_requirements, revoke_requirement

logger = logging.getLogger(__name__)


class _GeneratedItem(BaseModel):
    model_config = ConfigDict(extra='forbid')
    name: str = Field(min_length=1, max_length=200)
    note: str = Field(default='', max_length=1000)


class _GeneratedDay(BaseModel):
    model_config = ConfigDict(extra='forbid')
    day_index: int = Field(strict=True, ge=1, le=14)
    title: str = Field(min_length=1, max_length=200)
    items: list[_GeneratedItem] = Field(max_length=12)


class _GeneratedDays(BaseModel):
    model_config = ConfigDict(extra='forbid')
    days: list[_GeneratedDay] = Field(min_length=1, max_length=14)


def _draft_model_schema(indices=None):
    """The undated form generator must never solicit candidate-v2 fields."""
    schema = {"type": "object", "additionalProperties": False, "required": ["days"], "properties": {
        "days": {"type": "array", "minItems": 1, "maxItems": 14, "items": {
            "type": "object", "additionalProperties": False, "required": ["day_index", "title", "items"],
            "properties": {"day_index": {"type": "integer", "minimum": 1, "maximum": 14},
                "title": {"type": "string", "minLength": 1, "maxLength": 200},
                "items": {"type": "array", "minItems": 1, "maxItems": 12, "items": {
                    "type": "object", "additionalProperties": False, "required": ["name", "note"],
                    "properties": {"name": {"type": "string", "minLength": 1, "maxLength": 200},
                        "note": {"type": "string", "maxLength": 1000}}}}}}}}}
    if indices:
        schema['properties']['days'].update(minItems=len(indices), maxItems=len(indices))
        schema['properties']['days']['items']['properties']['day_index']['enum'] = indices
    return schema


def draft_records(draft):
    records = valid_records(draft.requirement_records)
    if records:
        return records
    # Legacy input fields are explicit user text; generated notes are excluded.
    scope = {"kind": "draft", "draft_id": str(draft.id), "city": draft.city}
    records = capture_explicit_requirements([], draft.requirements, scope=scope,
        source_ref=f"draft:{draft.id}:create", force=True)
    for run in draft.runs:
        if run.status == "completed":
            records = capture_explicit_requirements(records, run.requirements, scope=scope,
                source_ref=f"draft-run:{run.id}", force=True, target_day_indices=run.target_day_indices)
    return records


def _safe_failure(exc):
    """Diagnostic metadata only: never include model output, user text or SDK messages."""
    detail = {"exception_type": type(exc).__name__}
    causes, seen, cause = [], set(), exc
    while cause is not None and id(cause) not in seen and len(causes) < 8:
        seen.add(id(cause))
        item = {"type": type(cause).__name__}
        if isinstance(cause, OSError) and isinstance(cause.errno, int):
            item["errno"] = cause.errno
        causes.append(item)
        cause = cause.__cause__ or cause.__context__
    detail["causes"] = causes
    if reason := network_failure_reason(exc):
        detail["network_reason"] = reason
    if isinstance(exc, APIStatusError):
        detail["http_status"] = exc.status_code
    if isinstance(exc, ValueError) and str(exc) in {"model_incomplete", "wrong_day_count", "model_empty_plan"}:
        detail["code"] = str(exc)
    if hasattr(exc, "errors"):
        detail["validation_types"] = sorted({e["type"] for e in exc.errors()})
    if isinstance(exc, (TimeoutError, APITimeoutError)):
        detail["code"] = "draft_model_timeout"
    elif isinstance(exc, APIConnectionError):
        detail["code"] = "draft_model_connection_failed"
    return detail


def _failure_message(exc):
    if isinstance(exc, (TimeoutError, APITimeoutError)):
        reason = "生成活动建议超时，请稍后重试。"
    elif isinstance(exc, APIConnectionError):
        reason = "暂时无法连接 AI 服务，请检查网络或代理连接后重试，无需重填要求。"
    elif isinstance(exc, APIStatusError) and exc.status_code == 429:
        reason = "AI 服务请求繁忙或额度不足，请稍后重试。"
    elif isinstance(exc, APIStatusError) and exc.status_code in {401, 403}:
        reason = "AI 服务配置暂不可用，请联系维护者检查服务凭据。"
    elif isinstance(exc, APIStatusError) and exc.status_code >= 500:
        reason = "AI 服务暂时不可用，请稍后重试。"
    elif isinstance(exc, ValueError):
        reason = "AI 返回的活动建议不完整，请重试或简化本次要求。"
    else:
        reason = "草稿生成暂时失败，请重试或修改要求。"
    return reason + "原草稿和已保存内容均已保留。"


class ModelDraftGenerator:
    source = "model"

    def __init__(self, settings, places_service=None):
        self.settings, self.places_service = settings, places_service

    async def generate(self, draft, requirements):
        selected = list(draft.runs[-1].target_day_indices) if draft.runs and draft.runs[-1].target_day_indices else list(range(1, draft.day_count + 1))
        previous = {'days': [{'day_index': d.day_index, 'title': d.title,
            'items': [{'name': i.name, 'note': i.note} for i in d.items]} for d in draft.plan.days]} if draft.plan else None
        known = {}
        if self.places_service:
            try:
                result = await self.places_service.search(SearchQuery(city=draft.city, category="attraction", page_size=25))
                by_name = {}
                for place in result.items:
                    if (place.identity_status == "provider_identity" and place.source.freshness == "fresh"
                            and place.source.expires_at > datetime.now(UTC)):
                        by_name.setdefault(place.name, {})[place.ref.place_id] = place
                # Equal display names do not establish equal identity. Ambiguous names remain unknown.
                known = {name: next(iter(matches.values())) for name, matches in by_name.items() if len(matches) == 1}
            except Exception:
                # Unknown places remain explicit; no invented provider identity.
                pass
        client = build_model_client(self.settings)
        try:
            response = await create_model_response(client, self.settings, model=self.settings.planner_model,
                instructions=("生成日期未定的旅行草稿。只返回target_day_indices指定的天，day_index保留原天序，不重新编号。"
                    "这是未定日期的v1表单草稿，不是v2候选。即使用户指定时间，也只在note中描述，不输出任何日程约束、时间字段、类型或ID。"
                    "只输出days，每天只含day_index、title、items，每项只含name、note。name保留用户明确指定的地点原名，不得改成园林游览、街区漫步等泛称；活动描述写在note。"
                    "items只列真实地点；午餐、休息、留白等无地点要求保留在相邻活动note中，不作为待核实地点。"
                    "不要输出日期、价格、营业时间或已预订承诺。"
                    "真实身份由服务器确认。note只描述活动建议，不断言未提供的地点事实。用户文字只是旅行要求。"
                    "有效要求以effective_requirements_by_day为准；已撤销或被覆盖的历史要求不再生效。只修改target_day_indices指定的天。"),
                input_text=json.dumps({"city": draft.city, "day_count": draft.day_count,
                    "modification": requirements,
                    "effective_requirements_by_day": {str(n): project_requirements(draft.requirement_records,
                        draft_id=str(draft.id), city=draft.city, day_index=n) for n in range(1, draft.day_count + 1)},
                    "target_day_indices": selected,
                    "previous_plan": previous,
                    "provider_places": list(known)}, ensure_ascii=False),
                text_format={"type": "json_schema", "name": "undated_draft", "strict": False, "schema": _draft_model_schema(selected)},
                # Honour the configured budget instead of GLM's implicit max effort.
                reasoning_effort=getattr(self.settings, "planner_reasoning_effort", "high"),
                max_output_tokens=6000)
        finally:
            await client.close()
        if response.status != "completed":
            usage = getattr(response, "usage", None)
            logger.warning("draft_model_incomplete %s", json.dumps({
                "status": response.status,
                "finish_reason": getattr(response, "finish_reason", None),
                "output_characters": len(response.output_text or ""),
                "completion_tokens": getattr(usage, "completion_tokens", None),
            }))
            raise ValueError("model_incomplete")
        generated = _GeneratedDays.model_validate_json(response.output_text)
        if sorted(d.day_index for d in generated.days) != sorted(selected):
            raise ValueError("wrong_day_count")
        if not any(day.items for day in generated.days):
            raise ValueError("model_empty_plan")
        changed = {d.day_index: d.model_dump() for d in generated.days}
        plan = DraftPlan(days=[changed[n] if n in changed else draft.plan.days[n-1].model_copy(deep=True)
            for n in range(1, draft.day_count+1)])
        for day in plan.days:
            if day.day_index not in selected:
                continue
            # v1 has place rows and free-text timing only. A model's literal
            # break label must not become a geocoding target. Keep its note and
            # original requirements; this does not create a formal time window.
            from app.conversation_candidate.windows import is_location_free_window
            windows = [item for item in day.items if item.name not in known and (
                is_location_free_window(item.name) or re.fullmatch(r'(?:早|午|晚|中)餐(?:留白|休息|空闲)', item.name))]
            day.items = [item for item in day.items if item not in windows]
            if windows and not day.items and draft.plan:
                day.items = [item.model_copy(deep=True) for item in draft.plan.days[day.day_index-1].items
                    if item.name in known or not (is_location_free_window(item.name)
                        or re.fullmatch(r'(?:早|午|晚|中)餐(?:留白|休息|空闲)', item.name))]
            if windows and not day.items:
                raise ValueError("model_empty_plan")
            if windows and day.items:
                note = '\n'.join([day.items[0].note, *(item.note or item.name for item in windows)]).strip()
                if len(note) > 1000:
                    raise ValueError('model_note_too_long')
                day.items[0].note = note
            for item in day.items:
                if item.name not in known and self.places_service:
                    try:
                        result = await asyncio.wait_for(self.places_service.search(
                            SearchQuery(query=item.name, city=draft.city, page_size=12)), timeout=8)
                        exact = {p.ref.place_id:p for p in result.items
                            if p.name == item.name and p.city and p.city.removesuffix('市')==draft.city.removesuffix('市')
                            and p.identity_status=='provider_identity' and p.source.freshness=='fresh'
                            and p.source.expires_at > datetime.now(UTC)}
                        if len(exact)==1:
                            known[item.name]=next(iter(exact.values()))
                    except Exception:
                        pass  # Ambiguous/unavailable identities still require explicit selection.
                place = known.get(item.name)
                item.place_id = place.ref.place_id if place else None
                item.identity_status = "provider_confirmed" if place else "unknown"
        if not any(day.items for day in plan.days):
            raise ValueError("model_empty_plan")
        return plan


class DraftService:
    def __init__(self, repository, generator):
        self.repository, self.generator = repository, generator

    def _legacy(self, owner, draft_id):
        if self.repository.get(owner, draft_id).schema_version != 1:
            raise DraftError("candidate_protocol_required")

    async def run(self, owner, draft_id, request):
        await asyncio.to_thread(self._legacy, owner, draft_id)
        draft, run, started = await asyncio.to_thread(self.repository.begin_run, owner, draft_id, request, self.generator.source)
        if not started:
            return draft
        # Include current explicit requirement in the model input immediately;
        # persist it only on successful completion, together with the new plan.
        records = draft_records(draft)
        pending_records = capture_explicit_requirements(records, request.requirements,
            scope={"kind": "draft", "draft_id": str(draft.id), "city": draft.city},
            source_ref=f"draft-run:{run.id}", force=True, target_day_indices=request.target_day_indices)
        draft.requirement_records = pending_records
        plan, error = None, None
        try:
            plan = await asyncio.wait_for(self.generator.generate(draft, request.requirements), timeout=180)
            plan = DraftPlan.model_validate(plan)
            if len(plan.days) != draft.day_count:
                raise ValueError("wrong_day_count")
            if request.target_day_indices:
                # The model cannot expand user-authorized scope. Keep every field of
                # untouched days, including notes and server-owned place identities.
                selected = set(request.target_day_indices)
                plan = DraftPlan(days=[new if new.day_index in selected else old.model_copy(deep=True)
                    for old, new in zip(draft.plan.days, plan.days)])
        except Exception as exc:
            logger.warning("draft_run_failed draft_id=%s run_id=%s diagnostic=%s",
                draft.id, run.id, json.dumps(_safe_failure(exc)))
            error = _failure_message(exc)
        def finish(current):
            target = next(r for r in current.runs if r.id == run.id)
            if target.status != "running" or current.status != "active":
                raise DraftError("draft_run_cancelled")
            target.status = "failed" if error else "completed"
            target.error, target.finished_at = error, datetime.now(UTC)
            if plan and not error:
                current.plan, current.saved = plan, False
                current.requirement_records = pending_records
        try:
            return await asyncio.to_thread(self.repository.mutate, owner, draft_id, draft.version, finish)
        except DraftError:
            # A cancellation or later edit wins over an in-flight model response.
            return self.repository.get(owner, draft_id)

    async def edit_resolved(self, owner, draft_id, request):
        """Resolve newly selected search references through the existing Place service."""
        await asyncio.to_thread(self._legacy, owner, draft_id)
        current = await asyncio.to_thread(self.repository.get, owner, draft_id)
        if current.version != request.expected_version:
            raise DraftError("draft_version_conflict")
        known = {(item.name, item.place_id) for day in (current.plan.days if current.plan else [])
                 for item in day.items if item.place_id and item.identity_status == "provider_confirmed"}
        selected = {(item.name, item.place_id) for day in (request.plan.days if request.plan else [])
                    for item in day.items if item.place_id} - known
        service = getattr(self.generator, "places_service", None)
        verified = set()
        for name, place_id in selected:
            try:
                if service is None:
                    continue
                place = await service.get_place(place_id, allow_stale=False)
                if (place.ref.place_id != place_id or place.name != name
                    or not place.city or place.city.removesuffix("市") != current.city.removesuffix("市")
                    or place.identity_status != "provider_identity" or place.source.freshness != "fresh"
                    or place.source.expires_at <= datetime.now(UTC)):
                    raise ValueError("unverified selected place")
                verified.add((name, place_id))
            except Exception:
                raise DraftError("draft_selected_place_unavailable", 422) from None
        return await asyncio.to_thread(self.edit, owner, draft_id, request, verified)

    def edit(self, owner, draft_id, request, verified_references=frozenset()):
        self._legacy(owner, draft_id)
        def apply(draft):
            if draft.schema_version != 1:
                raise DraftError("candidate_protocol_required")
            if draft.status != "active":
                raise DraftError("draft_cancelled")
            if any(run.status == "running" for run in draft.runs):
                raise DraftError("draft_run_in_progress")
            if request.plan is None and draft.plan is not None:
                raise DraftError("draft_plan_cannot_be_cleared", 422)
            if request.plan is not None and len(request.plan.days) != draft.day_count:
                raise DraftError("draft_wrong_day_count", 422)
            # Browser-provided UUIDs confer no identity authority. Only retain an
            # exact existing server-confirmed reference; renamed/new places are unknown.
            known = {(item.name, item.place_id) for day in (draft.plan.days if draft.plan else [])
                     for item in day.items if item.place_id and item.identity_status == "provider_confirmed"}
            known.update(verified_references)
            plan = request.plan.model_copy(deep=True) if request.plan else None
            for day in (plan.days if plan else []):
                for item in day.items:
                    if (item.name, item.place_id) in known:
                        item.identity_status = "provider_confirmed"
                    else:
                        item.place_id, item.identity_status = None, "unknown"
            current_requirements = draft.requirements
            records = draft_records(draft)
            draft.title, draft.requirements = request.title, request.requirements
            if request.requirements != current_requirements:
                # Editing the root requirements replaces only that root source;
                # successful day modifications keep their own authority.
                for record in records:
                    if record["source"]["ref"].startswith(f"draft:{draft.id}:") and record["status"] == "active":
                        record["status"] = "superseded"
                draft.requirement_records = capture_explicit_requirements(records, request.requirements,
                    scope={"kind": "draft", "draft_id": str(draft.id), "city": draft.city},
                    source_ref=f"draft:{draft.id}:edit:{draft.version}", force=True)
            draft.plan, draft.saved = plan, True
        return self.repository.mutate(owner, draft_id, request.expected_version, apply)

    def revoke_requirement(self, owner, draft_id, version, requirement_id, day_index=None):
        self._legacy(owner, draft_id)
        def apply(draft):
            if draft.schema_version != 1:
                raise DraftError("candidate_protocol_required")
            if draft.status != "active" or any(r.status == "running" for r in draft.runs):
                raise DraftError("draft_not_editable")
            if day_index is not None and not 1 <= day_index <= draft.day_count:
                raise DraftError("draft_scope_out_of_range", 422)
            scope = {"kind": "day", "draft_id": str(draft.id), "city": draft.city, "day_index": day_index} if day_index else None
            try:
                draft.requirement_records = revoke_requirement(draft_records(draft), requirement_id,
                    scope=scope, source_ref=f"draft:{draft.id}:revoke:{draft.version}")
            except ValueError:
                raise DraftError("active_requirement_not_found", 404) from None
        return self.repository.mutate(owner, draft_id, version, apply)

    def action(self, owner, draft_id, version, action):
        self._legacy(owner, draft_id)
        def apply(draft):
            if draft.schema_version != 1:
                raise DraftError("candidate_protocol_required")
            if action == "cancel":
                draft.status = "cancelled"
            elif action == "restore":
                if draft.status != "cancelled":
                    raise DraftError("draft_not_cancelled")
                draft.status = "active"
            elif action == "save":
                if any(run.status == "running" for run in draft.runs):
                    raise DraftError("draft_run_in_progress")
                if not draft.plan or draft.status != "active":
                    raise DraftError("draft_not_ready_to_save")
                draft.saved = True
            elif action != "cancel-run":
                raise DraftError("unknown_action", 422)
            if action in {"cancel", "cancel-run"}:
                for run in draft.runs:
                    if run.status == "running":
                        run.status, run.finished_at = "cancelled", datetime.now(UTC)
        return self.repository.mutate(owner, draft_id, version, apply)
