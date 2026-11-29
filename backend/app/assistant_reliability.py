"""Request-local budgets and allowlisted diagnostics; never persist provider text."""
import asyncio
import json
import logging
from contextvars import ContextVar
from dataclasses import dataclass, field
from time import monotonic

from pydantic import ValidationError
from app.connection_diagnostics import network_failure_reason


active_turn = ContextVar("assistant_reliable_turn", default=None)

# Exact server-owned rejection identifiers only. Never log arbitrary exception
# text, Pydantic input or a model's explanation to diagnose a failed answer.
RECOMMENDATION_CONTRACT_CODES = frozenset({
    "recommendation_name_contains_attribute_claim",
    "recommendation_quantity_or_identity_mismatch",
    "recommendation_requires_primary_choice",
    "recommendation_day_groups_incomplete",
    "recommendation_extension_must_be_optional_and_contiguous",
    "recommendation_unrequested_day_count",
    "recommendation_interest_without_current_user_source",
})

# Exact application-owned validator messages only; never retain arbitrary
# provider text or the rejected plan. Root model errors otherwise all collapse
# to ``candidate_command.plan: value_error`` and cannot be diagnosed.
PLAN_VALIDATION_CODES = {
    "days must be consecutive relative day_index values starting at 1": "plan_day_sequence",
    "v2 item_ref must be present and globally unique": "plan_item_refs",
    "v2 supports at most 100 scheduled visits": "plan_visit_limit",
    "blank_day must be the sole item and use the full day bounds": "plan_blank_day_shape",
    "scheduled v2 items require a duration or explicit interval": "plan_missing_duration",
    "v2 requires explicit schedule_constraints": "plan_missing_schedule",
}

CANDIDATE_SOURCE_CODES = {
    '候选窗口缺少对应类型的用户原话。':'candidate_window_source_mismatch',
    '候选的指定时长无法绑定对应活动原话，尚未应用。':'candidate_duration_source_mismatch',
    '候选停留时长与该地点本次明确要求不一致，尚未应用。':'candidate_duration_source_mismatch',
    '候选窗口时长与用户要求不一致。':'candidate_duration_source_mismatch',
}


def validation_detail(error):
    detail = {"field": ".".join(map(str, error["loc"])), "type": error["type"]}
    reason = error.get("ctx", {}).get("error")
    code = PLAN_VALIDATION_CODES.get(str(reason)) if type(reason) is ValueError else None
    if code and error["loc"] and error["loc"][-1] == "plan":
        detail["contract_code"] = code
    return detail


class AnswerBudgetExceeded(RuntimeError):
    code = "answer_budget_exhausted"


def error_details(exc, stage="answer"):
    chain, seen, validation = [], set(), []
    current = exc
    code = getattr(exc, "code", None)
    http_status = None
    contract_code = None
    finish_reason = None
    while current is not None and id(current) not in seen and len(chain) < 6:
        seen.add(id(current))
        chain.append(type(current).__name__)
        if type(current) is ValueError and str(current) in RECOMMENDATION_CONTRACT_CODES:
            contract_code = contract_code or str(current)
        if type(current) is ValueError and str(current) in CANDIDATE_SOURCE_CODES:
            contract_code = contract_code or CANDIDATE_SOURCE_CODES[str(current)]
        http_status = http_status or getattr(current, "status_code", None) or getattr(getattr(current, "response", None), "status_code", None)
        finish_reason = finish_reason or getattr(current, "finish_reason", None)
        if isinstance(current, ValidationError):
            validation = [validation_detail(e)
                          for e in current.errors(include_input=False, include_url=False)][:12]
        current = current.__cause__ or current.__context__
    if http_status == 409:
        category = "state_conflict"
    elif "AssistantToolError" in chain:
        category = "request_rejected"
    elif "AnswerBudgetExceeded" in chain:
        category = "budget_exhausted"
    elif validation:
        category = "schema_failure"
    elif "JSONDecodeError" in chain:
        category = "json_failure"
    elif contract_code or any(t in chain for t in ("CompanionContractError", "GroundingContractError", "DuplicateSuggestionsError", "CapabilityContractError", "AdviceContractError")):
        category = "contract_failure"
    elif finish_reason or "CompanionProviderError" in chain:
        category = "incomplete_output"
    elif any(t in chain for t in ("TimeoutError", "APITimeoutError", "ReadTimeout")):
        category = "timeout"
    elif code and str(code).startswith("planner_"):
        category = "provider_failure"
    elif any(t in chain for t in ("AuthenticationError", "PermissionDeniedError", "APIConnectionError", "APIStatusError")):
        category = "provider_failure"
    elif stage not in {"answer", "model", "selection"}:
        category = "tool_failure"
    else:
        category = "provider_failure"
    return {"stage": stage, "code": str(code or category)[:80], "category": category,
            "exception_chain": chain, "http_status": http_status,
            "finish_reason": finish_reason, "validation": validation,
            **({"contract_code": contract_code} if contract_code else {}),
            **({"network_reason": reason} if (reason := network_failure_reason(exc)) else {})}


def failure_explanation(detail):
    """Public wording from allowlisted diagnostics, never exception text."""
    category = detail.get('category')
    chain = set(detail.get('exception_chain') or ())
    status = detail.get('http_status')
    if detail.get('finish_reason') in {'sensitive', 'content_filter'}:
        return '这次回答无法提供，可以换个旅行问题继续聊。'
    if detail.get('contract_code') in {'candidate_window_source_mismatch','candidate_duration_source_mismatch'}:
        return '候选中的休息或停留安排与已确认要求不一致，因此没有发布或保存。可以重试生成，已有条件会保留。'
    if category in {'timeout', 'budget_exhausted'} or chain & {'ConnectTimeout', 'PoolTimeout', 'WriteTimeout'}:
        return '这次回复等待超时。'
    if status == 429:
        return 'AI 服务暂时繁忙或额度不足。'
    if status in {401, 403}:
        return 'AI 服务配置暂不可用，请联系维护者检查。'
    if isinstance(status, int) and status >= 500:
        return 'AI 服务暂时不可用。'
    if chain & {'APIConnectionError', 'ConnectError', 'ConnectionError', 'ConnectionRefusedError'}:
        return '暂时无法连接 AI 服务。'
    if category in {'schema_failure', 'json_failure', 'contract_failure', 'incomplete_output'}:
        return '这次返回的内容不完整，未能形成可用回复。'
    if category == 'state_conflict':
        return '当前内容的版本已经变化，请重新读取后再操作。'
    return '这次请求未能完成。'


def failure_message(exc):
    detail = error_details(exc)
    reason = failure_explanation(detail)
    if detail.get('finish_reason') in {'sensitive', 'content_filter'}:
        return reason
    return reason + '问题已保留，可稍后点击“重试回答”，无需重新填写旅行要求。'


@dataclass
class TurnDiagnostics:
    correlation_id: str
    seconds: float = 90
    started: float = field(default_factory=monotonic)
    answer_attempts: int = 0
    events: list = field(default_factory=list)
    selection: dict = field(default_factory=dict)
    # Only public, sentence-checked output; excluded from logs and summary.
    public_answer: str = ""

    def remaining(self):
        return max(0.001, self.seconds - (monotonic() - self.started))

    def claim_answer(self):
        if self.answer_attempts >= 2 or self.remaining() <= .01:
            raise AnswerBudgetExceeded()
        self.answer_attempts += 1

    def record(self, stage, status, **data):
        from app.assistant_stream import progress, record_timing
        progress(stage, status)
        if (stage, status) in {('model','completed'), ('model_body_first','observed'), ('candidate_publish','completed')}:
            record_timing({'model':'model_completed', 'model_body_first':'model_body_first',
                'candidate_publish':'candidate_committed'}[stage])
        event = {"stage": stage, "status": status,
                 "elapsed_ms": round((monotonic() - self.started) * 1000), **data}
        self.events.append(event)
        self.events = self.events[-50:]
        logging.getLogger(__name__).info("assistant_turn %s", json.dumps(
            {"correlation_id": self.correlation_id, **event}, ensure_ascii=False))

    def failure(self, stage, exc):
        detail = error_details(exc, stage)
        self.record(stage, "failed", **{k: v for k, v in detail.items() if k != "stage"})
        logging.getLogger(__name__).warning("assistant_failure %s", json.dumps(
            {"correlation_id": self.correlation_id, **detail}, ensure_ascii=False))
        return detail

    def summary(self, status):
        return {"version": 1, "correlation_id": self.correlation_id,
                "answer_status": status, "answer_attempts": self.answer_attempts,
                "duration_ms": round((monotonic() - self.started) * 1000),
                "selection": self.selection, "events": self.events.copy()}


def record_failure(stage, exc, correlation_id=None):
    turn = active_turn.get()
    if turn:
        return turn.failure(stage, exc)
    detail = error_details(exc, stage)
    logging.getLogger(__name__).warning("assistant_failure %s", json.dumps(
        {"correlation_id": correlation_id, **detail}, ensure_ascii=False))
    return detail


async def bounded_call(operation, *, stage, limit=None):
    turn = active_turn.get()
    seconds = min(limit or 90, turn.remaining()) if turn else limit or 90
    if turn:
        turn.record(stage, "running")
    try:
        async with asyncio.timeout(seconds):
            result = await operation()
    except Exception as exc:
        record_failure(stage, exc)
        raise
    if turn:
        turn.record(stage, "completed")
    return result
