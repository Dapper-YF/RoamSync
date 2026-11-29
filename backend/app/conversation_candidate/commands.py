"""One model decision proposes content; literal sources and stored refs bound it."""
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.drafts.contracts import DraftPlan, DraftScheduleConstraints
from app.drafts.timing import quoted_clocks, explicit_interval

CHANGE_VERBS = r"调整|修改|改|创建|生成|添加|加入|增加|删除|删掉|取消|替换|换|延后|提前|多留|多待|少逛|少留|延长|缩短|减少|移到|挪到"
# 排 requires a travel-plan object or a bounded itinerary duration. A bare 排
# (queueing, rankings, work shifts) supplies no preview authority.
PREVIEW_OUTLINE = (r"排(?:(?:个|一个|一份|一版)(?:能(?:继续)?(?:调整|修改|改)的|可(?:调整|修改|改)的)?"
    r"(?:行程|日程|候选|方案|版本)|(?:[一二两三四五六七八九十\d]+)天(?:看看|的(?:行程|安排))?"
    r"|成(?:[一二两三四五六七八九十\d]+)天)(?!队|班|号)")
PREVIEW_DOCUMENT = r"(?:做|拟|整理)(?:一份|一版|个|一个)(?:可以(?:继续)?改的|可(?:修改|调整)的|能(?:修改|调整|改)的)?(?:行程|安排|日程|方案|版本|草稿)"
PREVIEW_GIVE = r'给(?:我)?(?:一份|一版|个|一个)?(?:行程|日程)候选'
PREVIEW_DISPLAY = r"(?:给我看|展示)(?=.{0,12}(?:候选|方案|行程|安排|日程|计划|草稿))"
ACTION_VERBS = {"generate": r"创建|生成|安排|规划|制定|预览(?=.{0,24}(?:行程|日程|方案|候选))|" + PREVIEW_DISPLAY + r"|出(?:一份|一版)?(?:候选|方案)|" + PREVIEW_OUTLINE + '|' + PREVIEW_DOCUMENT + '|' + PREVIEW_GIVE,
    "modify": r"改|调整|延长|缩短|多待|少待|停留|留|逛|换|替换", "adopt": r"保存|采用",
    "discard": r"放弃|撤回|丢弃|取消"}


class CandidateSchedule(DraftScheduleConstraints):
    # A new operation proposes one supported semantic mode or explicitly
    # unsupported transit/unknown. Historical Draft decoders remain unchanged.
    transport_mode: Literal["walk", "driving", "transit", "unknown"]


class CandidateDraftPlan(DraftPlan):
    schema_version: Literal[2] = 2
    schedule_constraints: CandidateSchedule


class DurationPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    item_ref: str = Field(min_length=1, max_length=100)
    source_quote: str = Field(min_length=1, max_length=1000)
    duration_minutes: int = Field(strict=True, ge=1, le=1440)
    operation: Literal["set", "increase", "decrease"] = "set"
    quantity_source: Literal["user_explicit", "planning_allocation"] = "user_explicit"


class PlaceReplacement(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operation: Literal["replace"]
    item_ref: str = Field(min_length=1, max_length=100)
    source_quote: str = Field(min_length=1, max_length=1000)
    place_query: str = Field(min_length=1, max_length=160)


class CandidateCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["generate", "modify", "adopt", "discard"]
    source_quote: str = Field(min_length=1, max_length=1000)
    plan: CandidateDraftPlan | None = None
    patches: list[DurationPatch | PlaceReplacement] = Field(default_factory=list, max_length=12)
    source_refs: dict[str, str] = Field(default_factory=dict, max_length=36)


class CandidateAuthorizationError(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def candidate_assent(message):
    """A complete decision about the current offer; praise, questions and partial consent are not decisions."""
    subject = r"(?:这(?:一)?[份个版条套]?|当前(?:这份)?|刚才那份|上面这份)(?:候选(?:行程)?|行程|安排|方案|计划)?"
    text = message.strip().rstrip("。！!").strip()
    yes = r"(?:我)?(?:确认|同意|接受)(?:采用|选择)?" + subject + r"(?:了)?"
    use = r"(?:那)?就?(?:按|照)" + subject + r"(?:来|安排|执行|走|定(?:了|下来)?)(?:吧|了)?"
    pick = r"(?:那)?就(?:定|选|用)" + subject + r"(?:了|吧)?"
    return bool(re.fullmatch(r"(?:(?:好(?:的)?|可以|没问题)[，,]\s*)?(?:" + yes + "|" + use + "|" + pick + r"|(?:我)?(?:确认|同意)(?:了)?|(?:那)?就这么定了)", text))


def validate_command(command, message):
    from app.assistant_capabilities import affirmative_action_source
    from app.requirement_language import current_user_evidence_reason
    verbs = ACTION_VERBS
    quote = command.source_quote
    if message.count(quote) != 1:
        raise CandidateAuthorizationError('candidate_source_not_unique','操作原句无法唯一定位，请明确本次操作。')
    # Restore the containing clause before classifying questions. A model may
    # not strip "会怎样" from a hypothetical edit, while an independent later
    # question need not cancel a genuine preview request.
    from .sources import action_clause
    clause = action_clause(message,quote)
    if current_user_evidence_reason(message, quote):
        raise CandidateAuthorizationError("candidate_source_non_declarative","假设、转述和引述不是本轮实际修改或保存的授权。")
    quoted = any(quote in match[0] for match in re.finditer(r"‘[^’]*’|“[^”]*”|\"[^\"]*\"|'[^']*'|「[^」]*」", message))
    inquiry = bool(re.search(r"会怎样|会如何|怎么|怎样|如何|是什么|什么意思|是否", clause))
    explicit_request = bool(re.search(r"(?:请|帮我|替我|给我|能不能帮我|能否帮我).{0,24}(?:保存|采用|改|调整|"+verbs['generate']+r")", clause))
    read_request = bool(re.search(r"告诉|解释|说明|介绍|想知道|了解|会怎样|会如何|怎么|如何", clause))
    # Delegating the actual arrangement differs from asking how a feature works.
    if command.action == 'generate' and re.search(
        r'(?:帮|替)(?:我们|我|咱们)(?:先)?看看?(?:怎么|如何)安排',clause
    ) and not re.search(r'告诉|解释|功能|按钮|操作|会怎样|会如何',clause):
        explicit_request, read_request = True, False
    if command.action=='generate':
        delegated=bool(re.search(r'帮我|替我|给我|请你',clause))
        if re.search(r'(?:你|系统|助手).{0,4}(?:会不会|能不能|能否)',clause) and not delegated:
            raise CandidateAuthorizationError('candidate_source_inquiry','你是在了解功能，还没有请求生成行程。')
        # An objectless conversational cancellation owns the earlier preview,
        # including when the model quotes the entire message as one wrapper.
        pauses=list(re.finditer(r'(?:算了[，,]?)?(?:暂时|现在|还是|先)?只(?:先)?聊聊|算了[，,]?(?:先)?不(?:排|做|安排)了',message))
        actions=list(re.finditer(verbs['generate'],message))
        if pauses and actions and pauses[-1].start()>actions[-1].start():
            raise CandidateAuthorizationError('candidate_preview_cancelled','先继续讨论，暂不生成行程。')
    assent = command.action == "adopt" and quote == message.strip() and candidate_assent(message)
    if command.action in {"adopt", "discard"} and not assent:
        # Recover the complete containing user clause. A model extracting only
        # the word 保存 from a question cannot create adoption authority.
        clauses = [part.strip() for part in re.split(r"[，,；;。!?！？\n]", message) if part.strip()]
        prefix = r"(?:(?:请|麻烦(?:你)?|现在|就|直接|确认|明确|同意)*(?:帮我|替我|给我|请你)?)"
        action = r"(?:采用并保存|保存|采用)" if command.action == "adopt" else r"(?:放弃|撤回|丢弃|取消)"
        target = r"(?:(?:(?:当前|这|上述|刚才)(?:的|份|个)?)*(?:修改|调整后)?(?:候选|安排|方案|行程|计划))?"
        destination = (r"(?:并保存)?" if command.action == 'adopt' else '') + r"(?:到我的安排)?(?:吧|即可|就行|一下)?"
        expression = prefix+action+target+destination
        if command.action == 'adopt':
            explicit_target = target[:-1]  # target is optional only in the original verb-first form
            expression = prefix+r'(?:正式)?'+action+target+destination+'|'+prefix+r'(?:把|将)'+explicit_target+r'(?:正式)?'+action+destination
        approved = [clause for clause in clauses if (quote in clause or clause in quote)
            and re.fullmatch(expression, clause)]
        neutral = {"可以", "好的", "好", "确认", "我确认", "同意", "没问题", "就这样", "就这样安排", "按这个来"}
        # A second deictic clause can complete the same explicit approval;
        # named targets, new changes and future approvals remain obligations.
        completions = [clause for clause in clauses if command.action=='adopt' and approved
            and re.fullmatch(r'(?:把|将)(?:刚才|刚刚|已经|已)?(?:审阅|核对|查看|展示|确认)(?:过|的)?(?:变化|改动)(?:都|全部)?(?:保存|应用|落实)',clause)]
        if not approved or any(clause not in approved and clause not in neutral and clause not in completions for clause in clauses):
            raise ValueError("请明确说“帮我保存这份安排”后再采用；询问保存方式或结果不会执行保存。")
    rejection = (
        'candidate_source_not_current' if quote not in message else
        'candidate_source_quoted' if quoted else
        'candidate_source_inquiry' if inquiry and (not explicit_request or read_request) else
        'candidate_action_not_affirmative' if not assent and not affirmative_action_source(
            message, quote, verbs[command.action], delegated_plan=command.action == 'generate') else
        'candidate_save_is_future' if command.action == 'adopt' and re.search(r"(?:等|待|确认后|之后|以后|再保存|先看|先展示|先给我看)", message) else None)
    if rejection:
        raise CandidateAuthorizationError(rejection,"这项操作需要本次明确请求，不能借用引述、否定或未来的保存授权。")
    if command.action != "generate" and command.plan is not None:
        raise ValueError("调整只接受当前候选的局部操作，不能替换整份草稿。")
    if command.action != "modify" and command.patches:
        raise ValueError("时长修改必须绑定当前候选。")
    if command.source_refs and command.action != 'generate':
        raise ValueError('来源片段仅用于新候选生成；修改需引用当前活动。')


def preview_request_source(message):
    """Return one current affirmative preview directive, never saving authority.

    Reuse the full-message source/polarity/revocation validator. The server does
    not invent a command or a plan: this only constrains the existing selector
    so an authorized creation cannot silently become a read-only day outline.
    """
    candidates=[]
    for part in re.split(r'[，,。；;!?！？\n]', message):
        clause=part.strip()
        if not clause or re.search(r'先聊|只聊|只(?:是)?(?:问|了解|讨论)|暂时只|不用.{0,4}(?:排|安排|规划)|不(?:用|必)急着', clause):
            continue
        # Ambiguous requests to view general advice are not working-copy
        # delegation. Explicit plan commands still use all existing guards.
        if re.search(r'大概怎么玩|大致怎么玩|有什么玩法|怎么取舍',clause):
            continue
        if not (re.search(r'创建|生成|安排|规划|制定|预览.{0,24}(?:行程|日程|方案|候选)|'+PREVIEW_OUTLINE+'|'+PREVIEW_DOCUMENT+'|'+PREVIEW_GIVE,clause)
            or re.search(r'(?:给我看|展示|出).{0,12}(?:候选|方案|行程|安排|日程|计划)',clause)):
            continue
        try:
            validate_command(CandidateCommand(action='generate',source_quote=clause),message)
        except ValueError:
            continue
        candidates.append(clause)
    # Several affirmative clauses can describe the same preview (arrange it,
    # then show an editable draft). This narrows the selector's operation type;
    # it does not resolve conflicting cities/dates or bind a plan itself.
    return candidates[0] if candidates else None


def bind_generation_source(command, parent_quote, message):
    """Bind preview to a complete affirmative clause in supplied current evidence.

    The model still chooses generate and supplies its plan. Each clause is
    checked with the existing full-message guard, including later revocations.
    Never repair modify/adopt/discard authority or strip hypothetical scopes.
    """
    if command.action != 'generate' or not command.plan:
        return command
    from app.requirement_language import current_user_evidence_reason
    from .sources import action_clause
    # The actual current user message is the authority. A model may quote only
    # the inspection tail; that omission cannot erase a separate user directive.
    sources = list(dict.fromkeys([command.source_quote, parent_quote, message]))
    for source in sources:
        if not source or message.count(source) != 1 or current_user_evidence_reason(message, source):
            continue
        rebound = command.model_copy(update={'source_quote':source}, deep=True)
        # Auto-recovery from the whole user message must select a unique
        # complete directive, not use the message wrapper to conceal repeated
        # source clauses. Explicit supplied spans keep their original checks.
        if source != message or source in (command.source_quote, parent_quote):
            try:
                validate_command(rebound, message)
                return rebound
            except ValueError:
                pass
        # A read-only tail or a save prohibition cannot veto a separate preview
        # directive. Only consume complete clauses already inside the evidence.
        offset = message.index(source)
        for part in re.finditer(r'[^，,。；;!?！？\n]+', source):
            clause = part[0].strip()
            if not clause or clause == source:
                continue
            full = action_clause(message, clause)
            if full.strip() != clause or not (offset <= message.index(clause) < offset+len(source)):
                continue
            rebound = command.model_copy(update={'source_quote':clause}, deep=True)
            try:
                validate_command(rebound, message)
                return rebound
            except ValueError:
                continue
    return command


def literal_minutes(quote):
    values = [int(m) for m in re.findall(r"(\d+)\s*分钟", quote)]
    values += [round(float(m) * 60) for m in re.findall(r"(\d+(?:\.\d+)?)\s*(?:个)?小时", quote)]
    for word, number in {"半小时": 30, "一小时": 60, "一个小时": 60, "两小时": 120,
                         "两个小时": 120, "三小时": 180, "三个小时": 180}.items():
        if word in quote:
            values.append(number)
    return values


def apply_patches(plan, command, message):
    from .local_edits import bind_visit, duration_verbs, replacement_parts, visit_reference

    validate_command(command, message)
    if not command.patches:
        raise ValueError("这次调整尚缺少可核对的活动和时长，原候选保持不变。")
    result = plan.model_dump(mode="json")
    items = {item["item_ref"]: item for day in result["days"] for item in day["items"]}
    refs = [patch.item_ref for patch in command.patches]
    if len(set(refs)) != len(refs):
        raise ValueError("一个活动不能同时应用两项时长。")
    from app.assistant_capabilities import affirmative_action_source, affirmative_entity_source
    from .edit_scope import clauses, edit_clauses, editable_days, protected_field_days
    # Unknown targets and quantities remain obligations. The same control
    # projection is used when compiling the patch and checking its coverage.
    changes = [clause for clause in edit_clauses(message)
        if affirmative_action_source(message, clause, CHANGE_VERBS)]
    patch_clauses = {patch.source_quote.strip().rstrip("。.!！?？") for patch in command.patches}
    if any(clause not in patch_clauses for clause in changes):
        raise ValueError("本轮还有未处理的变更，整项修改尚未生效。请先核对所有变化，再单独确认保存。")
    required = {item["item_ref"] for item in items.values() if item["kind"] == "visit" and any(
        affirmative_entity_source(message, clause, CHANGE_VERBS, item["name"].removesuffix("景区"), permission_particles=True) for clause in changes)}
    if not required.issubset(set(refs)):
        raise ValueError("候选操作漏掉了本轮要求调整的活动，尚未应用部分结果。")
    for patch in command.patches:
        validate_command(CandidateCommand(action="modify", source_quote=patch.source_quote), message)
        item = items.get(patch.item_ref)
        if isinstance(patch, PlaceReplacement):
            parts = replacement_parts(patch.source_quote)
            target = bind_visit(plan, parts[0]) if parts else None
            if not target or target[1].item_ref != patch.item_ref or parts[1] != patch.place_query:
                raise ValueError("替换地点和目标站点必须与本次的完整原句对应。")
            available = {day.day_index for day in plan.days}
            if (target[0] not in editable_days(message, available)
                or target[0] in protected_field_days(message, available, {'地点', '景点', '活动'})):
                raise ValueError("替换与本次要求保留的安排冲突。")
            if item.get("start_time") or item.get("end_time"):
                raise ValueError("这站有用户指定的钟点，请先确认替换后的起止时间。")
            item.update(name=patch.place_query, note="", place_id=None, provider_place_id=None,
                identity_status="unknown", source_quote=patch.source_quote,
                selection_origin="user_explicit", duration_source="planning_allocation")
            continue
        # A target and its action must belong to the same source clause. The
        # full compound sentence cannot lend another place's verb or quantity.
        verbs = duration_verbs(patch.operation)
        supported_actions = list(re.finditer(verbs, patch.source_quote))
        resolved = next(((bound, visit_reference(patch.source_quote[:action.start()]))
            for action in reversed(supported_actions)
            if (bound := bind_visit(plan, patch.source_quote[:action.start()]))), None)
        bound, label = resolved or (None, '')
        if len(clauses(patch.source_quote)) != 1 or not bound:
            raise ValueError("每项修改需要对应同一地点的完整独立原句。")
        if (bound[1].item_ref != patch.item_ref
            or (label and label in patch.source_quote
                and not affirmative_entity_source(message, patch.source_quote, verbs, label, permission_particles=True))):
            raise ValueError("修改目标存在同名或跨子句歧义，原候选保持不变。")
        if any(not any(action.start() <= match.start() and action.end() >= match.end() for action in supported_actions)
            for match in re.finditer(CHANGE_VERBS, patch.source_quote)):
            raise ValueError("同一子句还含有未支持的其他操作，尚未应用。")
        target = re.search(r"(?:"+verbs+r")([^，,；;。]*)$", patch.source_quote)
        final_minutes = literal_minutes(target[1]) if target else []
        explicit = final_minutes == [patch.duration_minutes]
        allocated = (patch.operation in {"increase", "decrease"} and patch.quantity_source == "planning_allocation"
            and target is not None and not literal_minutes(patch.source_quote) and re.search(r"一点|一些|稍微", target[1]))
        if (item is None or item["kind"] != "visit"
            or patch.source_quote not in message or not (explicit or allocated)
            or patch.operation == "set" and re.search(r"再多|再少|多留|少留|增加|减少|延长", patch.source_quote)):
            raise ValueError("修改目标或时长无法绑定本次原句，原候选保持不变。")
        available = {day.day_index for day in plan.days}
        if (bound[0] not in editable_days(message, available)
            or bound[0] in protected_field_days(message, available, {'时间', '时段', '活动'})):
            raise ValueError("时长修改与本次要求保留的安排冲突。")
        duration = (item["duration_minutes"] + patch.duration_minutes if patch.operation == "increase" else
            item["duration_minutes"] - patch.duration_minutes if patch.operation == "decrease" else patch.duration_minutes)
        if item.get("end_time"):
            from datetime import time, timedelta
            from .schedule_evidence import visit_interval
            from app.planning_continuation import PreviewNeedsInput

            day_date = plan.schedule_constraints.start_date + timedelta(days=bound[0] - 1)
            interval = visit_interval(label, item['source_quote'], bound[0], day_date)
            # Only a shorter, explicit stay can recalculate an ordinary visit
            # end. Keep the agreed start and every unrelated row from this version.
            if not (interval and explicit and patch.operation == 'set' and 0 < duration <= item['duration_minutes']):
                raise PreviewNeedsInput('这站已经定了起止时间。请告诉我希望几点开始、几点结束，我再更新行程。',
                                        fields=['visit_interval'])
            start = time.fromisoformat(item['start_time'])
            finish = start.hour * 60 + start.minute + duration
            item['end_time'] = time(*divmod(finish, 60)).isoformat()
        item.update(duration_minutes=duration, duration_source="user_explicit" if explicit else "planning_allocation", source_quote=patch.source_quote)
    return DraftPlan.model_validate(result)
