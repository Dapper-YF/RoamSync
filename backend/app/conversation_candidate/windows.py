"""Location-free window labels; named venues still require POI resolution."""
import re
from datetime import date, time


WINDOW_TERMS = {
    'meal': r'[早午晚中]餐|[早午晚中]饭|吃饭|用餐',
    'rest': r'休息|午休|歇脚|休憩|茶歇',
    'free_window': r'自由|留白|留空|空白|不安排|空出|空闲|空着',
}
BREAK_TERMS = '|'.join(WINDOW_TERMS[kind] for kind in ('meal', 'rest'))


def is_location_free_window(name):
    # Temporal qualifiers describe placement, not a destination. Match the
    # entire label: a venue prefix/suffix must never disappear during parsing.
    label = re.sub(r'\s+', '', name)
    label = re.sub(r'^(?:早餐后|午餐后|晚餐后|上午|中午|下午|傍晚|晚上|全天)', '', label)
    activity = r'(?:(?:早|午|晚|中|正)?(?:餐|饭)|用餐|吃饭|休息|午休|休憩|茶歇|歇脚|自由活动|留白|空闲|缓冲)'
    return bool(re.fullmatch(activity + r'(?:(?:和|与|及|、)' + activity + r')*(?:时间|时段)?', label))


def align_window_kind(item):
    """A generic model label cannot relabel the user's explicit break.

    Preserve the source and all timing. This only aligns the display type of a
    location-free interval when exactly one literal role is present. Named
    venues, unsupported/ambiguous sources and assistant proposals are untouched.
    """
    roles = WINDOW_TERMS
    kind=item['kind']
    if (kind not in roles or not is_location_free_window(item['name'])
        or item['selection_origin']!='user_explicit' and item.get('duration_source')!='user_explicit'):
        return
    quote=item['source_quote']
    if re.search(roles[kind],quote):
        return
    found=[key for key,pattern in roles.items() if re.search(pattern,quote)]
    if len(found)==1:
        item['kind']=found[0]
        item['name']={'meal':'午餐' if '午' in quote or '中午' in quote else '用餐',
            'rest':'休息','free_window':'自由活动'}[found[0]]


DAY_NUMBER = r'[一二两三四五六七八九十\d]{1,3}'
DAY_RANGE = rf'第({DAY_NUMBER})天?\s*(?:至|到|—|–)\s*第?({DAY_NUMBER})天'
DATE_TOKEN = r'(?:\d{4}-\d{2}-\d{2}|(?:\d{4}年)?\d{1,2}月\d{1,2}[日号])'
DATE_RANGE = rf'({DATE_TOKEN})\s*(?:至|到|—|–)\s*({DATE_TOKEN}|\d{{1,2}}[日号])'
SCOPE_PART = rf'(?:(?:{DAY_RANGE}|第{DAY_NUMBER}天|{DATE_RANGE}|{DATE_TOKEN})(?:[、和与及]|以及)?\s*)+'


def _date_token(token, default_year, default_month=None):
    if '-' in token:
        return date.fromisoformat(token)
    match = re.fullmatch(r'(?:(\d{4})年)?(?:(\d{1,2})月)?(\d{1,2})[日号]', token)
    year, month, day = match.groups()
    return date(int(year or default_year), int(month or default_month), int(day))


def _break_applies(scope, day_index, day_date):
    from app.travel_language import chinese_number
    from .edit_scope import day_mentions

    days = day_mentions(re.sub(DAY_RANGE, '', scope))
    day_ranges = [(chinese_number(start), chinese_number(end)) for start, end in re.findall(DAY_RANGE, scope)]
    if (days or day_ranges) and day_index not in days and not any(start <= day_index <= end for start, end in day_ranges):
        return False
    try:
        ranges = []
        for match in re.finditer(DATE_RANGE, scope):
            start, end = match.groups()
            first = _date_token(start, day_date.year)
            ranges.append((first, _date_token(end, first.year, first.month)))
        standalone = [_date_token(token, day_date.year) for token in re.findall(DATE_TOKEN, re.sub(DATE_RANGE, '', scope))]
    except ValueError:
        return False
    return not (ranges or standalone) or day_date in standalone or any(start <= day_date <= end for start, end in ranges)


def _break_parts(text):
    """Yield a clause and its directly preceding comma-separated bare scope."""
    prefix = None
    for match in re.finditer(r'([^，,。；;!?！？\n]+)([，,。；;!?！？\n]?)', text):
        clause = match[1].strip()
        if match[2] in {'，', ','} and re.fullmatch(SCOPE_PART, clause):
            if prefix is None:
                prefix = match.start(1)
            continue
        start = match.start(1) if prefix is None else prefix
        yield text[start:match.end(1)].strip(), clause, match[2], match.start(1), match.end(1)
        prefix = None


def break_clauses(quote, day_index, day_date):
    from .edit_scope import current_action

    for scoped, clause, punctuation, _, _ in _break_parts(quote):
        role = re.search(BREAK_TERMS, clause)
        if not role or not current_action(quote, clause, role.start()):
            continue
        if (punctuation in {'?', '？'} or re.search(r'(?:吗|么|如何|怎么样|合适不合适)\s*$', clause)) and not re.match(
            r'\s*(?:请|能不能|可不可以|可以帮我|能否帮我)', clause):
            continue
        if re.search(r'取消|撤销|去掉|不再|无需|不用|不要|别留|闭馆|闭园|营业|开放|打烊|售票|预约|是否|多久', clause):
            continue
        if _break_applies(scoped, day_index, day_date):
            yield clause


def scoped_break_source(quote, texts, day_index, day_date):
    """Recover the literal clause around a selector's possibly shortened quote."""
    if not quote:
        return None
    candidates = set()
    for text in texts:
        for match in re.finditer(re.escape(quote), text):
            for scoped, clause, punctuation, start, end in _break_parts(text):
                if not (match.start() < end and match.end() > start):
                    continue
                overlap = text[max(start, match.start()):min(end, match.end())]
                if re.search(BREAK_TERMS, overlap) and tuple(break_clauses(scoped + punctuation, day_index, day_date)):
                    from app.requirement_language import current_user_evidence_reason
                    if current_user_evidence_reason(text, clause) is None:
                        candidates.add(scoped)
    return next(iter(candidates)) if len(candidates) == 1 else None


def meal_or_rest_interval(quote, day_index, day_date):
    """Read a single clock range grammatically attached to a requested break."""
    from .schedule_evidence import CLOCK, normalize_period_clocks
    from app.drafts.timing import quoted_clocks

    intervals = []
    for clause in break_clauses(quote, day_index, day_date):
        clause = re.sub(r'(下午|晚上)([零一二三四五六七八九十两\d]{1,3}(?:点|时|:[0-5]\d)(?:半|[0-5]?\d分?)?\s*'
            r'(?:到|至|—|–|-|~|～)\s*)(?=[零一二三四五六七八九十两\d])', r'\1\2\1', clause)
        normalized = normalize_period_clocks(clause)
        for match in re.finditer(rf'({CLOCK})\s*(?:到|至|—|–|-|~|～)\s*({CLOCK})', normalized):
            prefix = normalized[:match.start()]
            suffix = normalized[match.end():]
            follows = re.match(rf'\s*(?:这段时间|期间)?(?:必须|需要)?(?:保留|留(?:作|给|出|做|空)?|安排|用于|作为|吃)?\s*(?:{BREAK_TERMS})', suffix)
            precedes = re.search(rf'(?:{BREAK_TERMS})(?:时间|时段)?(?:必须|需要)?(?:改为|改成|安排在|放在|留在|为|从|是|在)?\s*$', prefix)
            if not (follows or precedes):
                continue
            start, finish = (next(iter(quoted_clocks(clock))) for clock in match.groups())
            if start < finish:
                intervals.append(tuple(hour * 60 + minute for hour, minute in (start, finish)))
    return intervals[0] if len(intervals) == 1 else None


def break_slot(text):
    """Identity of a location-free break within a day, separate from its clocks."""
    if re.search(r'早[餐饭]', text):
        return '早餐'
    if re.search(r'[午中][餐饭]|中午.{0,20}(?:吃饭|用餐)', text):
        return '午餐'
    if re.search(r'晚[餐饭]', text):
        return '晚餐'
    if re.search(WINDOW_TERMS['meal'], text):
        return '用餐'
    if re.search(WINDOW_TERMS['rest'], text):
        return '休息'
    return None


def scoped_break_requirements(text, day_index, day_date):
    """Read dated or recurring breaks from user clauses without model quotes."""
    from app.requirement_language import current_user_evidence_reason
    from .commands import literal_minutes

    requirements = {}
    for scoped, clause, punctuation, _, _ in _break_parts(text):
        if not re.match(rf'(?:(?:每天|每日|每一天)|{SCOPE_PART})', scoped):
            continue
        if current_user_evidence_reason(text, clause) is not None:
            continue
        slot = break_slot(clause)
        if not slot or not _break_applies(scoped, day_index, day_date):
            continue
        if not tuple(break_clauses(scoped + punctuation, day_index, day_date)):
            # A later explicit cancellation can remove a previously stated slot.
            if re.search(r'取消|撤销|去掉|不再|无需|不用|不要|别留', clause):
                requirements.pop(slot, None)
            continue
        interval = meal_or_rest_interval(scoped, day_index, day_date)
        durations = literal_minutes(clause)
        if interval:
            start, end = interval
            clocks = {'start_time': time(*divmod(start, 60)).isoformat(),
                      'end_time': time(*divmod(end, 60)).isoformat()}
            minutes = end - start
        elif len(durations) == 1 and 0 < durations[0] <= 1440:
            clocks = dict(start_time=None, end_time=None)
            minutes = durations[0]
        else:
            continue
        requirements[slot] = dict(
            name=slot, kind='rest' if slot == '休息' else 'meal',
            source_quote=scoped, selection_origin='user_explicit',
            duration_source='user_explicit', duration_minutes=minutes, **clocks,
        )
    return requirements


def explicit_blank_day(quote, day_index, day_count):
    """Whole-day absence needs its own affirmative user scope."""
    from .edit_scope import clauses, current_action
    from app.travel_language import chinese_number
    for clause in clauses(quote):
        days = {chinese_number(n) for n in re.findall(r'第([一二两三四五六七八九十\d]+)天', clause)}
        every = bool(re.search(r'每天|每日|每一天|全程|整趟', clause))
        if days and day_index not in days or not days and not every and day_count != 1:
            continue
        # A half-day break cannot authorize throwing away the rest of a day.
        if re.search(r'上午|中午|下午|傍晚|晚上|早上|小时|分钟|\d+(?:点|时|:)', clause):
            continue
        whole = bool(days or every or re.search(r'全天|整天|一整天|休息日|自由活动日|休息一天|自由活动一天', clause))
        if not whole:
            continue
        for match in re.finditer(r'留白|空白|休息|自由活动|(?:不|不要|不用)安排(?:(?:任何)?(?:活动|景点|行程))?(?=$|了|吧)', clause):
            if current_action(quote, clause, match.start()):
                return True
    return False
