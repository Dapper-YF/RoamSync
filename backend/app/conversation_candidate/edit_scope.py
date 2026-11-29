"""Literal affirmative edit clauses bound changes to their requested scope."""
import re
from dataclasses import dataclass
from datetime import time

from app.requirement_language import current_user_evidence_reason, term_is_negated

WORKING_PLAN = r'(?:候选(?:行程)?|方案|草案|行程|日程|安排)'
PLAN_DEMONSTRATIVE = r'(?:(?:当前|这|那|本|原来|原有|已有)(?:份|个|次|版)?(?:的)?)?'
PREVIEW_RESULT = rf'{PLAN_DEMONSTRATIVE}(?:(?:修改|调整|更新)(?:后)?(?:的)?)?{WORKING_PLAN}'
PREVIEW_READ = re.compile(
    rf'(?:请|先|让我|我先|我想先|我想|帮我|你|那|那么|再)*'
    rf'(?:看(?:看|一下|一眼)?|查看|展示|给我看(?:看)?|预览)\s*{PREVIEW_RESULT}'
    r'(?:一下|吧|即可|就行|了|再决定)?'
)
PREVIEW_CONTROL = re.compile(
    r'(?:(?:请|先|暂时|暂|还|现在|目前|先暂时)*'
    r'(?:别|不要|不用|不必|不)(?:再|立即|直接|正式)*(?:保存|提交|采用)'
    r'(?:(?:当前|这|那|本)(?:份|个|次|版)?(?:的)?)?(?:修改后的|调整后的)?(?:候选|方案|草案|行程|安排|修改|结果)?'
    r'|(?:请|先|让我|我先|我想先|我想)*(?:给我看|给我|展示|更新|看看|看一下|看一眼)'
    r'(?:(?:当前|这|那)(?:份|个)?(?:的)?)?(?:修改(?:后)?(?:的)?|调整(?:后)?(?:的)?)?'
    r'(?:候选|方案|草案|行程|安排|怎么安排|效果)?(?:预览)?)'
    r'(?:给我看(?:看)?|让我看看)?(?:一下|吧|即可|就行|了)?'
)
PREVIEW_SURFACE = re.compile(rf'(?:先|这次)?(?:只|仅)(?:改|修改|调整){PLAN_DEMONSTRATIVE}{WORKING_PLAN}')
PREVIEW_METHOD = re.compile(
    r'(?:请)?先(?:帮我|让我|给我)?(?:看(?:看|一下|一眼)?|展示|预览)'
    r'(?:怎么|怎样|如何)(?:改|修改|调整)(?:一下|吧)?'
)
FIELD = r'(?:地点|景点|顺序|活动|时间|时段|交通方式|交通|路线|条件)'
KEEP_FIELDS = re.compile(rf'(?P<fields>{FIELD}(?:[、和与及]{FIELD})*)'
                         r'(?:都|全部|也|均)?(?:保持原样|保持不变|维持原样|维持不变|不变|不动)')
EDIT_VERBS = (r'减少|少一站|增加|添加|加上|再加|加一个|加一处|删掉|删除|去掉|不去|换成|换回|替换|换一个|换一处|'
              r'移到|挪到|调整|改成|改为|留空|留白|空出来|'
              r'记作(?=.{0,12}备选)|记为(?=.{0,12}备选)')


def preview_read_clause(clause):
    """A display verb governs the plan object, including its result-state modifier."""
    return bool(PREVIEW_READ.fullmatch(clause.strip()))


def preview_control(clause):
    clause = clause.strip()
    return bool(preview_read_clause(clause) or PREVIEW_CONTROL.fullmatch(clause)
        or PREVIEW_SURFACE.fullmatch(clause) or PREVIEW_METHOD.fullmatch(clause))


def edit_clauses(message):
    """Keep literal obligations and drop only whole preview control clauses."""
    return [clause for clause in clauses(message) if not preview_control(clause)]


def preview_paused(message):
    pause = (r'(?:请|我|我们|现在|暂时|先|暂)*(?:别|不要|不用|不|先别)'
        r'(?:再)?(?:(?:保存|提交|采用)(?:并|和|或))?(?:修改|改动|调整|更新|生成|规划|安排)?'
        r'(?:(?:这|当前)(?:份|个)?(?:的)?)?(?:候选|方案|行程|安排)?(?:了|吧)?'
        r'|(?:请|先|现在)*(?:取消|放弃)(?:当前|这次|这份)?(?:调整|修改|候选|方案|行程|安排|生成)(?:了|吧)?')
    return any(re.fullmatch(pause, clause)
        and not preview_control(clause) and not current_user_evidence_reason(message, clause)
        for clause in clauses(message))


@dataclass(frozen=True)
class CandidateEdit:
    requested: bool
    windows: list[tuple[int | str, dict[str, time]]]
    window_only: bool = False
    mode: str | None = None
    mode_days: frozenset[int] = frozenset()
    transport_only: bool = False
    refresh_only: bool = False

    def days(self, message, available):
        scoped = set(available) if any(day == 'all' for day, _ in self.windows) else {day for day, _ in self.windows}
        scoped.update(self.mode_days)
        if self.window_only and not self.mode_days:
            return scoped
        return editable_days(message, available, window_days=scoped)


def candidate_edit(message):
    """Resolve the preview operation used by both authorization and preparation."""
    from app.assistant_capabilities import affirmative_action_source
    from app.planning_continuation import requested_transport
    from .window_edit import window_requests
    from .transport_edit import transport_only_request
    from .dialogue import refresh_unchanged_requested

    if current_user_evidence_reason(message, message) or preview_paused(message):
        return CandidateEdit(False, [])
    parts = edit_clauses(message)
    if any(affirmative_action_source(message, clause, r'保存|采用|提交') for clause in parts):
        return CandidateEdit(False, [])
    if any(re.search(r'是否|会怎样|会如何|为什么|怎么|如何|什么|合适|够不够|好处', clause) for clause in parts):
        return CandidateEdit(False, [])
    if refresh_unchanged_requested(message):
        return CandidateEdit(True, [], refresh_only=True)
    mode = requested_transport(message)
    transport_clauses = [clause for clause in parts if mode and not current_user_evidence_reason(message, clause)
                         and transport_only_request(clause, mode=mode) and requested_transport(clause) == mode]
    mode_days = frozenset().union(*(day_mentions(clause) for clause in transport_clauses)) if (
        transport_clauses and all(day_mentions(clause) for clause in transport_clauses)) else frozenset()
    windows, window_only = window_requests(message, transport_clauses=transport_clauses if mode_days else ())
    patterns = (EDIT_VERBS,
        r'(?:每天|每日)[^，,。；;!?！？\n]{0,20}(?:玩|游玩|逛|安排|参观|景点|地点)',
        r'(?:我(?:更|还)?(?:想|希望|喜欢)|(?:这份|当前|这个|原来)(?:候选|行程|安排).{0,8}(?:改|调整)|(?:改成|调整为|改为))'
        r'[^。；;!?！？\n]{0,30}(?:轻松|紧凑|慢一点|慢一些|少走路|多休息|多玩|少玩|多逛|景点|地点)')
    # Bare scheduling verbs are insufficient for a general edit request.
    general = any(current_action(message, clause, match.start()) and match[0] not in {'调整', '改成', '改为'}
        for clause in parts for pattern in patterns for match in re.finditer(pattern, clause))
    return CandidateEdit(bool(windows or mode or general), windows, window_only, mode, mode_days,
                         transport_only=bool(mode and transport_only_request(message, mode=mode)))


def current_action(message, clause, start):
    if current_user_evidence_reason(message, clause):
        return False
    if re.search(r'只(?:是)?(?:问问|了解|聊聊)|先聊',clause):
        return False
    if re.search(r'(?:想去时|到时候|以后|之后|将来|届时)[^，,。；;\n]{0,8}(?:再|才)', clause[:start+1]):
        return False
    # A-not-A questions request an action: the internal “不能” in “能不能”
    # is not a refusal. Mask only that complete construction, preserving offsets
    # and every independent negation (e.g. “能不能不要删除”). Provenance still
    # uses the original text above, so quotes/hypotheses gain no edit authority.
    polarity_clause = re.sub(r'能不能|可不可以', lambda match: ' ' * len(match.group()), clause)
    if term_is_negated(polarity_clause, start):
        return False
    prefix = polarity_clause[:start]
    return not re.search(r'(?:别|不准|不许|不是|并非|不希望|不打算|不准备)[^，,；;。\n]{0,12}$|不(?:再)?$', prefix)


def clauses(message):
    return [part.strip() for part in re.split(r'[，,。；;!?！？\n]+|但是|但现在|而现在', message) if part.strip()]


def explicit_item_withdrawn(name, message):
    name = re.escape(name.removesuffix('景区'))
    pattern = (r'(?:不去|去掉|删除|删掉)' + name + r'(?:景区)?(?:了|吧|$)'
        r'|(?:把)?' + name + r'(?:景区)?(?:换成|换回|替换为)')
    return any(current_action(message, clause, match.start())
        for clause in clauses(message) for match in re.finditer(pattern, clause))


def day_mentions(clause):
    from app.travel_language import chinese_number
    return {chinese_number(value) for value in re.findall(r'第(\d{1,2}|[一二两三四五六七八九十]+)天', clause)}


def protected_field_days(message, available, fields):
    protected = set()
    for clause in clauses(message):
        match = KEEP_FIELDS.search(clause)
        if match and not current_user_evidence_reason(message, clause) and fields.intersection(re.findall(FIELD, match['fields'])):
            days = day_mentions(clause)
            if days or not re.match(r'其他|其它|其余', clause):
                protected.update(days or available)
    return protected


def editable_days(message, available, *, window_days=()):
    """Preservation mentions never expand the affirmative edit-day set."""
    selected, protected = set(window_days), set()
    unscoped = False
    for clause in clauses(message):
        if current_user_evidence_reason(message, clause) or preview_control(clause):
            continue
        days = day_mentions(clause)
        if re.search(r'保持原样|保持不变|维持原样|维持不变|不变|(?:不要|别)(?:再)?(?:调整|改|动)|不动', clause):
            if not KEEP_FIELDS.search(clause):
                protected.update(days)
                continue
        actions = [match for match in re.finditer(
            EDIT_VERBS, clause)
            if current_action(message, clause, match.start())]
        if actions:
            selected.update(days)
            unscoped = unscoped or not days or bool(re.search(r'每天|每日|整趟|全部|所有|整个', clause))
    if not selected and not protected:
        return set(available)
    return ((set(available) if unscoped else selected) - protected)
