"""Literal travel-day boundaries, separate from venue and appointment clocks."""
import re
from datetime import time

from app.drafts.timing import quoted_clocks
from app.travel_language import chinese_number
from .edit_scope import KEEP_FIELDS, current_action, preview_control, preview_paused, protected_field_days
from .schedule_evidence import CLOCK, normalize_period_clocks


SCOPE = r'第[一二两三四五六七八九十\d]+天|每天|每日|每一天|全程'
PREFIX = r'(?:(?:请你|请|帮我|麻烦|我想|我要|我们|只|仅|把|将|在)\s*)*'
CHANGE = r'(?:调整为|调整到|改成|改为|改到|定为|是|为|从)?'
ROLE = r'(?:游玩时间|可用时间|活动时间|游玩时段|可安排时间|时间窗口)'
START = r'(?:出门|出发|开始游玩|开始活动|开始)'
END = r'(?:回到酒店|回酒店|结束游玩|结束活动|结束|返回|收工)'
KEEP = rf'(?:{SCOPE}|其他|其它|其余)(?:的)?(?:安排|时间|时段|行程)?(?:都|全部|也)?(?:保持原样|保持不变|维持原样|不变|不动)'
KEEP_LIST = r'(?:其他|其它|其余)(?:的)?(?:地点|景点|顺序|午餐|留白|交通|公交|地铁|步行|(?:\d+(?:\.\d+)?元)?(?:总)?预算)(?:[、和与及](?:地点|景点|顺序|午餐|留白|交通|公交|地铁|步行|(?:\d+(?:\.\d+)?元)?(?:总)?预算))*(?:都|全部|也)?(?:保持原样|保持不变|不变|不动)'


def window_requests(message, *, transport_clauses=()):
    """Return exact scoped boundary fields and whether no other edit was asked.

    Only a comma-separated boundary can inherit the preceding day. An unrelated
    clause or sentence clears that scope. Full matches prevent a venue's opening
    or booking time from being promoted into a travel-day constraint.
    """
    from app.requirement_language import current_user_evidence_reason
    normalized = normalize_period_clocks(message)
    if current_user_evidence_reason(message, message) or preview_paused(message) or re.search(
        rf'或(?:者|是)?[^，,。；;!?！？\n]{{0,8}}{CLOCK}|是否|合适|够不够', normalized):
        return [], False
    requests, complete, active = [], True, None
    # Keep a field-preservation list together; a boundary pair may still use
    # the same ideographic comma as a separator (11点开始、17点结束).
    parts_text = re.sub(KEEP_LIST, lambda m: m[0].replace('、', '和'), message)
    for part in re.split(r'([，,、。；;!?！？\n])', parts_text):
        if not part.strip():
            continue
        if re.fullmatch(r'[，,、。；;!?！？\n]', part):
            if part not in '，,、':
                active = None
            continue
        raw = part.strip()
        if re.fullmatch(KEEP_LIST, raw):
            active = None
            continue
        if preview_control(raw) or raw in transport_clauses:
            active = None
            continue
        if not current_action(message, raw, 0):
            complete, active = False, None
            continue
        text = re.sub(r'\s+', '', normalize_period_clocks(raw))
        text = re.sub(r'(?:吧|好吗|可以吗)$', '', text)
        text = re.sub(r'^(?:还是|仍然|仍按|依然)', '', text)
        if re.fullmatch(KEEP_LIST, text):
            active = None
            continue
        if re.fullmatch(KEEP, text):
            active = None
            continue
        if re.fullmatch(rf'(?:{SCOPE}|其他|其它|其余)(?:的)?{KEEP_FIELDS.pattern}', text):
            active = None
            continue
        scope = re.match(rf'{PREFIX}(?P<scope>{SCOPE})(?:的)?', text)
        if scope:
            token = scope['scope']
            active = chinese_number(token[1:-1]) if token.startswith('第') else 'all'
            text = text[scope.end():]
        else:
            text = re.sub(rf'^{PREFIX}', '', text)
        body = re.sub(rf'^{CHANGE}', '', text)
        fields = None
        range_match = re.fullmatch(rf'{ROLE}{CHANGE}({CLOCK})(?:—|–|-|~|～|至|到)({CLOCK})', text)
        range_match = range_match or re.fullmatch(rf'({CLOCK})(?:—|–|-|~|～|至|到)({CLOCK})(?:期间)?(?:游玩|活动|可安排|安排日程)', body)
        if scope:
            range_match = range_match or re.fullmatch(rf'({CLOCK})(?:—|–|-|~|～|至|到)({CLOCK})', body)
        if range_match:
            clocks = [time(*next(iter(quoted_clocks(m[0])))) for m in re.finditer(CLOCK, range_match[0])]
            fields = {'start_time': clocks[0], 'end_time': clocks[1]}
        else:
            for name, role in [('start_time', START), ('end_time', END)]:
                qualifier = r'(?:以后|后)?(?:再)?' if name == 'start_time' else r'(?:以前|前)?'
                match = re.fullmatch(rf'{CLOCK}{qualifier}{role}', body)
                match = match or re.fullmatch(rf'{role}(?:时间)?{CHANGE}{CLOCK}', text)
                if match:
                    fields = {name: time(*next(iter(quoted_clocks(match[0]))))}
                    break
        explicit_role = re.match(rf'(?:{ROLE}|{START}时间|{END}时间|调整为|调整到|改成|改为|改到)', text)
        if fields and (active or explicit_role):
            active = active or 'all'
            requests.append((active, fields))
        else:
            complete, active = False, None
    return requests, bool(requests) and complete


def requested_windows(original, message, *, parsed=None):
    requests, only = window_requests(message) if parsed is None else parsed
    available = {day.day_index for day in original.days}
    result = {}
    for scope, fields in requests:
        days = available if scope == 'all' else {scope}
        if not days <= available:
            raise ValueError('这份行程没有你提到的时间调整日期。')
        for index in days:
            current = result.setdefault(index, {})
            for key, value in fields.items():
                if key in current and current[key] != value:
                    raise ValueError('同一天有不同的时间要求，请确认要使用哪一个。')
                current[key] = value
    bounds = original.schedule_constraints
    if protected_field_days(message, available, {'时间', '时段'}) & result.keys():
        raise ValueError('同一天同时要求改时间和保持不变，请确认要调整的日期。')
    from .edit_scope import clauses
    for clause in clauses(message):
        if re.fullmatch(KEEP, clause):
            match = re.match(r'第([一二两三四五六七八九十\d]+)天', clause)
            protected = {chinese_number(match[1])} if match else (available if clause.startswith(('每天','每日','每一天','全程')) else set())
            if protected & result.keys():
                raise ValueError('同一天同时要求改时间和保持不变，请确认要调整的日期。')
    for day in original.days:
        if day.day_index not in result:
            continue
        fields = result[day.day_index]
        fields.setdefault('start_time', day.start_time or bounds.daily_start_time)
        fields.setdefault('end_time', day.end_time or bounds.daily_end_time)
        if fields['end_time'] <= fields['start_time']:
            raise ValueError('结束时间早于或等于出发时间，请确认当天可安排的时间。')
    return result, only


def apply_windows(original, proposed, windows):
    """The server owns all bounds; unchanged days retain their prior values."""
    result = proposed.model_copy(deep=True)
    for before, after in zip(original.days, result.days):
        fields = windows.get(before.day_index, {})
        after.start_time = fields.get('start_time', before.start_time)
        after.end_time = fields.get('end_time', before.end_time)
    return type(proposed).model_validate(result.model_dump(mode='json'))
