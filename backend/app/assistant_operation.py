"""Translate the one source-bound semantic decision into existing operations.

No model, Session, generated IDs or write authority lives in this module.
"""
import re
from datetime import date, time, timedelta
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.flexible_creation import CreationChoice
from app.schemas import SemanticIntentDraft


class OperationSourceError(ValueError):
    """Finite source-check diagnostics without persisting rejected model text."""
    def __init__(self, code, message):
        self.code = code
        super().__init__(message)


class CreationItemProposal(BaseModel):
    """Extraction may be incomplete; the existing writer owns precision."""
    model_config = ConfigDict(extra="forbid")
    kind: Literal["selected", "optional", "free_window", "appointment", "blank_day"]
    label: str = Field(min_length=1, max_length=160)
    origin: Literal["user_explicit", "ai_suggestion"] = "user_explicit"
    source_quote: str = Field(default="", max_length=600)
    day_date: date | None = None
    start: time | None = None
    end: time | None = None


class CreationProposal(BaseModel):
    model_config = ConfigDict(extra="forbid")
    destination: str = Field(default="", max_length=120)
    start_date: date | None = None
    end_date: date | None = None
    total_budget_fen: int | None = Field(default=None, gt=0, le=100_000_000)
    flexible: bool = False
    choices: list[CreationItemProposal] = Field(default_factory=list, max_length=30)

    @model_validator(mode="before")
    @classmethod
    def normalize_literal_whole_day(cls, value):
        if not isinstance(value, dict):
            return value
        from app.flexible_creation import whole_day_quote
        result = dict(value)
        result["choices"] = []
        for item in value.get("choices", []):
            if isinstance(item, dict) and item.get("kind") == "free_window" and not item.get("start") and not item.get("end"):
                start, day = value.get("start_date"), item.get("day_date")
                try:
                    start = date.fromisoformat(start) if isinstance(start, str) else start
                    day = date.fromisoformat(day) if isinstance(day, str) else day
                    if whole_day_quote(item.get("source_quote", ""), day, start):
                        item = {**item, "kind":"blank_day", "label":item["source_quote"]}
                except (ValueError, TypeError):
                    pass
            result["choices"].append(item)
        return result


def normalize_creation_evidence(decision, message):
    """Repair source representation only, never invent intent or identities.

    Creation owns the entire new-trip request, including earlier literal place
    selections. A unique current affirmative creation clause can supply its
    exact authorization quote; later policy still checks negation/revocation.
    """
    if decision.intent != "create" or decision.creation is None:
        return decision
    quote=decision.authorization_quote
    if not quote or quote not in message:
        clauses=[part.strip() for part in re.split(r"[，,。；;!?！？\n]",message) if part.strip()]
        candidates=[part for part in clauses if re.match(r"(?:请|帮我|替我|麻烦|能不能帮我|能否帮我)?(?:创建|生成|制定|规划)",part)]
        if len(candidates)==1:
            quote=candidates[0]
    mapping={};choices=[]
    for choice in decision.creation.choices:
        label=choice.label
        if choice.origin=="user_explicit" and choice.source_quote and choice.source_quote in message:
            subject=re.fullmatch(r"(.{2,80}?)选[^，,。；;]+",choice.source_quote.strip())
            base=re.split(r"[（(]",label,maxsplit=1)[0].strip()
            if subject and base.startswith(subject[1]) and len(subject[1])>=2:
                mapping[base]=subject[1];label=subject[1]
        choices.append(choice.model_copy(update={"label":label}))
    draft=decision.planning_draft
    if draft is not None:
        operations=[op.model_copy(update={"raw_text":message,
            "place_mentions":[mapping.get(name,name) for name in op.place_mentions]})
            if op.operation=="create_plan" else op for op in draft.operations]
        draft=draft.model_copy(update={"operations":operations})
    creation=decision.creation.model_copy(update={"choices":choices})
    # Explicit departure and finish bounds require a timed candidate. These
    # are constraints for the existing Planner, not ready-made saved choices.
    depart=re.search(r"\d{1,2}(?:点|时|:\d{2})[^，,。；;]{0,8}出发",message)
    finish=re.search(r"\d{1,2}(?:点|时|:\d{2})[^，,。；;]{0,8}(?:结束|返回)",message)
    if depart and finish:
        from app.assistant_capabilities import _non_authorizing_context
        if not _non_authorizing_context(message,depart[0]) and not _non_authorizing_context(message,finish[0]):
            creation=creation.model_copy(update={"flexible":False,"choices":[]})
    return decision.model_copy(update={"authorization_quote":quote,"creation":creation,
        "names":[mapping.get(name,name) for name in decision.names],"planning_draft":draft})


def normalize_modification_evidence(decision, message):
    """One validated operation already owns its exact current source.

    The optional duplicate top-level quote cannot suppress that preview. This
    never creates an operation, accepts a plan, or joins separate source spans.
    """
    draft = decision.planning_draft
    if (decision.intent != 'modify' or decision.authorization_quote or draft is None
        or len(draft.operations) != 1
        or draft.primary_intent not in {'replan_trip','add_activity','remove_activity','replace_activity','reorder_activities'}
        or draft.operations[0].operation != draft.primary_intent):
        return decision
    quote = draft.operations[0].raw_text
    if not quote or message.count(quote) != 1:
        return decision
    from app.assistant_capabilities import affirmative_entity_source
    operation = draft.operations[0]
    targets = [*operation.activity_mentions, *operation.place_mentions]
    # Reuse a literal quote only when every proposed object owns a positive
    # change. A preserved peer cannot borrow another object's action verb.
    if not targets or any(not affirmative_entity_source(message, quote,
        r'调整|修改|改|加入|添加|增加|删除|删掉|撤销|取消|替换|换|移|挪|延长|缩短|多留|少留|停留',
        name, permission_particles=True) for name in targets):
        return decision
    try:
        checked = approved_draft(decision, message)
    except ValueError:
        return decision
    if checked is None:
        return decision
    return decision.model_copy(update={'authorization_quote': quote,
        'planning_draft': checked, 'response_purpose': 'answer'})


def approved_draft(decision, message):
    draft = decision.planning_draft
    if decision.intent == 'modify' and (draft is None or draft.primary_intent == 'unsupported'):
        from app.planning_intent_service import classify_planning_intent, _build_rule_semantic_draft
        intent = classify_planning_intent(message, has_activities=True)
        rules = _build_rule_semantic_draft(message, intent, None)
        if rules.primary_intent not in {'unsupported', 'general_chat', 'query_trip'}:
            draft = rules
    if draft is None:
        return None
    # Operation types describe object changes. A complete duration value is
    # an attribute of the existing activity, never a replacement venue. Reuse
    # the existing typed rule recognizer, retaining all source/constraints and
    # running normal authorization and grounding below. Mixed operations and
    # venue names containing a duration are deliberately not reinterpreted.
    if decision.intent == 'modify' and draft.primary_intent == 'replace_activity':
        from app.planning_intent_service import _REPLACE_PATTERN, _is_duration_change, _build_rule_semantic_draft
        matches = list(_REPLACE_PATTERN.finditer(message))
        rules = _build_rule_semantic_draft(message, 'modify_day', None)
        targets = [name for op in draft.operations for name in op.activity_mentions]
        if (len(matches) == len(draft.operations) == len(targets) == 1 and not draft.operations[0].place_mentions
            and _is_duration_change(matches[0]) and re.fullmatch(
                r'(?:(?:请|帮我|替我|麻烦|把|将)|(?:第[一二三四五六七八九十两\d]+天的?))*'
                + re.escape(targets[0]) + r'(?:的)?(?:停留|游玩|参观)?(?:时长|时间)?', matches[0][1].strip())
            and draft.operations[0].operation == 'replace_activity'
            and matches[0][0] in draft.operations[0].raw_text
            and [op.operation for op in rules.operations] == ['replan_trip']):
            draft = draft.model_copy(update={'primary_intent':'replan_trip', 'operations':[
                op.model_copy(update={'operation':'replan_trip'}) for op in draft.operations]})
    if any(op.raw_text not in message or any(name not in op.raw_text
           for name in [*op.place_mentions, *op.activity_mentions]) for op in draft.operations):
        raise OperationSourceError("operation_source_not_current", "操作及地点必须绑定本次用户原句")
    if decision.intent not in {"create", "modify"}:
        raise OperationSourceError("operation_decision_not_write", "读取决策不能授予规划操作")
    from app.assistant_capabilities import affirmative_action_source, affirmative_entity_source
    verbs = {"add_activity":r"加入|添加|增加|纳入|放进", "remove_activity":r"撤掉|撤销|取消|删除|删掉|不去",
        "replace_activity":r"换成|换掉|替换", "reorder_activities":r"移到|挪|晚|提前|延后|调整|顺序|改",
        "optimize_route":r"优化|协调|调整", "adjust_budget":r"控制|调整|预算", "weather_replan":r"调整|改|换",
        "create_plan":r"创建|生成|安排|规划", "replan_trip":r"重排|重做|重新|调整|安排|规划|改|停留|延长|缩短|增加|减少|多留|多待|少留|少待"}
    for op in draft.operations:
        if op.operation not in verbs:
            continue
        # Copy the containing clause from its beginning. A model cannot strip
        # a date/negator and borrow authority from another positive operation.
        if message.count(op.raw_text) != 1:
            raise OperationSourceError("operation_source_not_unique", "操作原句存在多个对应位置，请明确各项操作")
        prefix = re.split(r"[，,。；;!?！？\n]", message[:message.index(op.raw_text)])[-1].strip()
        if prefix and not re.fullmatch(r"(?:请|麻烦|帮我|替我|请你|给我|现在|实际)*", prefix):
            raise OperationSourceError("operation_source_qualifier_missing", "操作必须保留完整原句限定条件")
        if (not affirmative_action_source(message, op.raw_text, verbs[op.operation]) or
                re.match(r"\s*(?:假设|假如|如果|先别|不要|不用)", op.raw_text)):
            raise OperationSourceError("operation_source_not_affirmative", "每个操作都需要本次肯定请求，否定或假设子句不授予操作权限")
        if op.operation not in {"create_plan", "replan_trip"} and any(
                not affirmative_entity_source(message, op.raw_text, verbs[op.operation], name)
                for name in [*op.place_mentions, *op.activity_mentions]):
            raise OperationSourceError("operation_target_not_affirmative", "每个操作目标都需绑定其自身的肯定请求，不能借用其他地点的授权")
    return draft.model_copy(update={"parser":"hybrid", "parser_version":"approved-operation-v2"}, deep=True)


def _quoted_dates(text, today):
    from app.assistant_memory import anchored_date, scalar_tokens
    from app.travel_language import CALENDAR_MONTH_BOUNDARY, CALENDAR_NUMBER, CALENDAR_YEAR, chinese_number
    values = []
    for token in scalar_tokens('start_date',text):
        value = anchored_date(token[0], today)
        if not value:
            return []
        values.append(date.fromisoformat(value))
    # Explicit same-month ranges may omit the second month/year.
    short = re.search(rf"{CALENDAR_MONTH_BOUNDARY}(?:(?P<year>{CALENDAR_YEAR})年)?(?P<month>{CALENDAR_NUMBER})月"
        rf"(?P<start>{CALENDAR_NUMBER})[日号]?\s*(?:到|至|[-—–～~])\s*(?P<end>{CALENDAR_NUMBER})[日号]", text)
    if short:
        year = f"{short['year']}年" if short['year'] else ''
        start = anchored_date(f"{year}{short['month']}月{short['start']}日", today)
        try:
            first=date.fromisoformat(start) if start else None
            last=first.replace(day=chinese_number(short['end'])) if first else None
        except ValueError:
            return []
        if first is None or last is None or last<first:
            return []
        values.extend([first,last])
    return sorted(set(values))


def approved_tool_decision(decision, message, envelope, *, today):
    from app.assistant_service import ToolDecision
    from app.assistant_memory import memory_prompt
    if decision.intent == "modify":
        return ToolDecision(tool="plan_trip", reply="准备候选调整。", planning_request=message)
    proposal = decision.creation
    if proposal is None:
        return ToolDecision(tool="reply", reply="请提供这次旅行的城市和明确日期，我再准备可确认的候选。")
    effective = memory_prompt(envelope)
    slots = effective.get("slots", {})
    # A current server-read selected set is usable page provenance for a
    # preview city. It is neither a client browsing label nor a long-term slot.
    # Retain the exact selected set binding across internal model_copy only.
    receipt=envelope._verified_selected_city
    selected_city=""
    if (receipt and receipt[0] and receipt[0]!="未知城市" and receipt[1]
        and set(receipt[1])==set(envelope.discussing_place_ids)
        and len(receipt[1])==len(set(receipt[1]))
        and "city" not in envelope.conversation_memory.get("withdrawn", {})):
        selected_city=receipt[0]
    city = proposal.destination or (slots.get("city") or {}).get("value", "") or selected_city
    selected_matches=bool(selected_city and city.removesuffix("市")==selected_city.removesuffix("市")
        and (not (slots.get("city") or {}).get("value") or city.removesuffix("市")==
            str((slots.get("city") or {}).get("value")).removesuffix("市")))
    if not city or (city.removesuffix("市") not in message and city.removesuffix("市") !=
                    str((slots.get("city") or {}).get("value", "")).removesuffix("市") and not selected_matches):
        return ToolDecision(tool="reply", reply="想去哪个城市走走？")
    quoted = _quoted_dates(decision.authorization_quote, today)
    from app.assistant_memory import scalar_tokens, literal_date_update, anchored_date, server_memory
    from app.requirement_language import current_user_evidence_reason
    # Inspect the dependent date clause independently of other read subgoals.
    # This only blocks stale creation; it cannot apply a memory/write update.
    declarations=[literal_date_update(clause) for clause in re.split(r'[，,。；;!?！？\n]',message)]
    unresolved_literal=any(update and anchored_date(update.value,today) is None
        and current_user_evidence_reason(message,update.source_quote) is None for update in declarations)
    rejected_dates=any(update['field']=='start_date' and update['status']=='rejected'
        and update.get('source_quote') and update['source_quote'] in message
        and any(anchored_date(token[0],today) is None for token in scalar_tokens('start_date',update['source_quote']))
        for update in server_memory(envelope).get('latest_receipt',{}).get('updates',[]))
    if unresolved_literal or rejected_dates or (scalar_tokens('start_date',decision.authorization_quote) and not quoted):
        return ToolDecision(tool='reply',reply='本次日期存在歧义或不是有效日期，请只确认出发日期（例如2027-04-03）；其他条件保留。')
    saved_start = (slots.get("start_date") or {}).get("value")
    if saved_start and any(update and (value:=anchored_date(update.value,today)) and value!=saved_start
        and current_user_evidence_reason(message,update.source_quote) is None for update in declarations):
        return ToolDecision(tool='reply',reply='本次出发日期与当前有效日期不同，新日期尚未生效。请确认出发日期；其他条件保留。')
    if saved_start and quoted and quoted[0].isoformat()!=saved_start:
        return ToolDecision(tool='reply',reply='本次出发日期与当前有效日期不同，新日期尚未生效。请确认出发日期；其他条件保留。')
    start = date.fromisoformat(saved_start) if saved_start else (quoted[0] if quoted else None)
    if start is None:
        return ToolDecision(tool="reply", reply="请明确这次的出发日期。")
    from app.travel_language import trip_duration
    from app.requirement_language import current_user_evidence_reason
    duration = ((slots.get("duration_days") or {}).get("value") or trip_duration(decision.authorization_quote)
        or (trip_duration(message) if current_user_evidence_reason(message, message) is None else None))
    end = quoted[-1] if len(quoted)>1 else start + timedelta(days=int(duration)-1) if duration else None
    if end is None:
        return ToolDecision(tool="reply", reply="准备玩几天，还是已经有返程日期了？")
    # Optional model metadata cannot make a verified date/duration unknown.
    # The candidate adapter separately checks the actual plan's dates and day
    # count against these authoritative bounds; no activities are truncated.
    from app.assistant_memory import literal_total_budget
    from decimal import Decimal, InvalidOperation
    declared_budget=literal_total_budget(message)
    budget=declared_budget[0] if declared_budget else None
    budget_slot = slots.get('budget') or {}
    from app.budget_evidence import budget_scope
    total_budget_mentioned = any(budget_scope(clause)['basis'] == 'trip_total'
        and re.search(r'预算|限额|上限|花费总额', clause)
        for clause in re.split(r'[，,。；;!?！？\n]', message))
    # This slot is restored only from server-owned memory. Its amount was
    # checked against the full current user clause at the ingestion boundary.
    if (budget is None and budget_slot.get('basis') == 'trip_total'
        and type(budget_slot.get('amount_fen')) is int
        and (budget_slot.get('source_quote') in message or not total_budget_mentioned)):
        budget = budget_slot['amount_fen']
    # A current unsupported/withdrawn budget never falls back to an older cap.
    # Otherwise use only the server-owned slot with its matching literal source;
    # the model's proposal is not evidence for an amount or its basis.
    if budget is None and not total_budget_mentioned:
        budget_slot=slots.get('budget') or {}
        saved_budget=literal_total_budget(str(budget_slot.get('source_quote','')))
        if saved_budget:
            try:
                slot_value=re.fullmatch(r'\s*(\d+(?:\.\d{1,2})?)\s*(?:元|块钱?|人民币)?\s*',str(budget_slot.get('value','')))
                declared_value=literal_total_budget(str(budget_slot.get('value','')))
                if (slot_value and Decimal(slot_value[1])*100==saved_budget[0]
                    or declared_value and declared_value[0]==saved_budget[0]):
                    budget=saved_budget[0]
            except InvalidOperation:
                pass
    # A reference amount (左右/大约) informs planning without silently becoming
    # the schedule validator's strict maximum. Tentative amounts never enter
    # the effective slot. Explicit stated targets and ceilings keep the
    # existing total-budget allocation contract.
    from app.budget_evidence import budget_evidence
    budget_quote = declared_budget[1].source_quote if declared_budget else str(budget_slot.get('source_quote',''))
    if budget_quote and budget_evidence(budget_quote).get('qualifier') == 'approximate':
        budget = None
    if budget is None:
        from app.budget_evidence import derived_trip_budget
        from app.assistant_memory import server_memory
        derived = derived_trip_budget(server_memory(envelope))
        if derived is not None:
            budget = derived['amount_fen']
    choices=[]
    for choice in proposal.choices if proposal.flexible else []:
        if choice.origin != "user_explicit" or choice.source_quote not in message or choice.kind != "blank_day" and choice.label not in choice.source_quote:
            return ToolDecision(tool="reply", reply="请确认各地点或留白对应的原始要求。")
        try:
            choices.append(CreationChoice.model_validate(choice.model_dump()))
        except ValueError:
            return ToolDecision(tool="reply",reply="这项局部留白或预约还缺少明确的日期、起止时间；可以先保留未定，不会猜测钟点。")
    preferences = "\n".join(dict.fromkeys([*[p["value"] for p in
        [*effective.get("preferences", []), *effective.get("requirements", [])]], message]))
    return ToolDecision(tool="create_trip", reply="准备创建预览。", destination=city,
        start_date=start, end_date=end, total_budget_fen=budget, flexible=proposal.flexible,
        choices=choices, preferences=preferences, planning_request=message)
