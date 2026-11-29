"""Literal daily-window evidence, distinct from venue clocks and appointments."""
import re
from dataclasses import dataclass
from datetime import time

from app.drafts.contracts import DraftPlan
from app.drafts.timing import quoted_clocks
from app.requirement_language import current_user_evidence_reason

CLOCK=r'(?:[01]?\d|2[0-3])(?::[0-5]\d|(?:点|时)(?:[0-5]?\d分?|半|整)?)'
CLOCK_RANGE = rf'(?P<start>{CLOCK})\s*(?:—|–|-|~|～|至|到)\s*(?P<end>{CLOCK})'
DEFAULT_DAY_BOUNDS = (time(9), time(18))


@dataclass(frozen=True)
class ScheduleRevision:
    plan: DraftPlan
    changed_refs: frozenset[str]
    authorization: str


def visit_interval(name, message, day_index, day_date):
    """Bind an explicit interval only to its named visit and scoped day."""
    from .edit_scope import current_action
    from .sources import VISIT_VERB, visit_name
    from .windows import SCOPE_PART, _break_applies

    name = re.escape(visit_name(name))
    scope = rf'(?P<scope>{SCOPE_PART})?\s*'
    venue = rf'(?:只)?{VISIT_VERB}\s*{name}(?:景区)?'
    patterns = (scope + CLOCK_RANGE + r'\s*' + venue,
                scope + venue + r'\s*' + CLOCK_RANGE)
    found = []
    for clause in re.split(r'[，,。；;!?！？\n]', message):
        quote = clause.strip()
        for pattern in patterns:
            match = re.fullmatch(pattern, normalize_period_clocks(quote))
            if match and current_action(message, quote, 0) and _break_applies(match['scope'] or '', day_index, day_date):
                start, end = (time(*next(iter(quoted_clocks(match[field])))) for field in ('start', 'end'))
                if end > start:
                    found.append((quote, start, end))
    return found[0] if len(found) == 1 else None


def visit_period_start(name, quote, day_index, day_date, *, aliases=()):
    """An afternoon visit has an earliest start, not a fixed appointment."""
    from .edit_scope import current_action
    from .place_resolution import literal_provider_title
    from .sources import VISIT_VERB, visit_name
    from .windows import SCOPE_PART, _break_applies

    literal_names = {visit_name(variant) for variant in (
        literal_provider_title(name, quote) or name, *aliases,
    )}
    venue = '(?:' + '|'.join(map(re.escape, sorted(literal_names, key=len, reverse=True))) + ')'
    pattern = rf'(?P<scope>{SCOPE_PART})?\s*(?:的)?(?P<period>中午|下午|傍晚|晚上)\s*(?:只)?{VISIT_VERB}\s*{venue}(?:景区)?'
    for field in re.split(r'[，,。；;!?！？\n]', quote):
        match = re.fullmatch(pattern, field.strip())
        if match and current_action(quote, field.strip(), 0) and _break_applies(match['scope'] or '', day_index, day_date):
            return time({'中午': 12, '下午': 13, '傍晚': 17, '晚上': 18}[match['period']])
    return None


def project_breaks(day, day_date, message, refs):
    """Place supported recurring or dated breaks in the applicable day."""
    from .windows import break_slot, is_location_free_window, scoped_break_requirements

    requirements = scoped_break_requirements(message, day['day_index'], day_date)
    projected = set()
    for slot, timing in requirements.items():
        if any(item['kind'] == 'blank_day' for item in day['items']):
            raise ValueError('同一天同时要求整天留空和保留用餐或休息时间，请确认安排。')
        matches = [item for item in day['items'] if item['kind'] in {'meal', 'rest', 'free_window'}
                   and is_location_free_window(item['name'])
                   and (break_slot(item['name']) == slot or break_slot(item['source_quote']) == slot)]
        if len(matches) > 1:
            raise ValueError('当天有多项相同的用餐或休息安排，请确认保留哪项。')
        position = len(day['items'])
        if matches:
            item = matches[0]
            position = day['items'].index(item)
            day['items'].pop(position)
            item.update(timing)
        else:
            ref = f"d{day['day_index']}:break:{len(projected) + 1}"
            while ref in refs:
                ref += ':user'
            refs.add(ref)
            item = {'item_ref': ref, **timing, 'note': '', 'place_id': None,
                    'provider_place_id': None, 'identity_status': 'unknown'}
        clock = time.fromisoformat(timing['start_time']) if timing['start_time'] else (
            time(12) if slot == '午餐' else None)
        if clock:
            position = len(day['items'])
            for index, row in enumerate(day['items']):
                start = time.fromisoformat(row['start_time']) if row['start_time'] else None
                if start is None and row['kind'] == 'visit':
                    start = visit_period_start(row['name'], row['source_quote'], day['day_index'], day_date)
                if start is not None and start >= clock:
                    position = index
                    break
        day['items'].insert(position, item)
        projected.add(item['item_ref'])
    return projected


def compile_schedule_revision(plan, message):
    """Project a fully covered preview request onto its existing itinerary."""
    from datetime import timedelta
    from .commands import preview_request_source
    from .edit_scope import edit_clauses
    from .local_edits import visit_has_name
    from .place_resolution import literal_provider_title

    authorization = preview_request_source(message)
    if not authorization or re.search(r'保存|采用|提交', message):
        return None
    data = plan.model_dump(mode='json')
    refs = {item.item_ref for day in plan.days for item in day.items}
    handled = {authorization}
    changed = set()
    for day, original in zip(data['days'], plan.days):
        day_date = plan.schedule_constraints.start_date + timedelta(days=original.day_index - 1)
        for item, old in zip(day['items'], original.items):
            if old.kind != 'visit' or old.identity_status != 'provider_confirmed':
                continue
            literal = literal_provider_title(old.name, message) or old.name
            suffix = old.name.rsplit('-', 1)[-1]
            if '-' in old.name and visit_has_name(old, suffix) and suffix in message:
                literal = suffix
            interval = visit_interval(literal, message, original.day_index, day_date)
            if interval:
                quote, start, end = interval
                item.update(start_time=start.isoformat(), end_time=end.isoformat(),
                            duration_minutes=(end.hour - start.hour) * 60 + end.minute - start.minute,
                            source_quote=quote, duration_source='user_explicit')
                handled.add(quote)
                changed.add(old.item_ref)
        breaks = project_breaks(day, day_date, message, refs)
        handled.update(item['source_quote'] for item in day['items'] if item['item_ref'] in breaks)
        changed.update(breaks)

    uncovered = {part for quote in handled for part in edit_clauses(quote)}
    uncovered = set(edit_clauses(message)) - uncovered
    # Allow explanations of the timing request and an explicit instruction to
    # keep the existing places. Every other clause belongs to the normal selector.
    framing = r'(?:(?:这|那|前面|[一二两三四五六七八九十\d]+)?(?:站|处|项|天)的)?(?:时间|时段)(?:我)?(?:想)?(?:说清楚|说具体|说明一下)'
    preserve = r'(?:其他|其它|其余)(?:的)?(?:景点|地点|活动)(?:先|暂时)?(?:别加|不加|不要新增|保持原样|保持不变|照旧)'
    if not changed or any(not re.fullmatch(rf'(?:{framing}|{preserve})', field) for field in uncovered):
        return None
    return ScheduleRevision(type(plan).model_validate(data), frozenset(changed), authorization)


def normalize_period_clocks(text):
    """Resolve explicit day periods before comparing local clock evidence."""
    from app.travel_language import chinese_number
    text = re.sub(r'([零一二三四五六七八九十两]{1,3})(?=点|时)',
        lambda match: str(chinese_number(match[1])), text)
    def replace(match):
        period, hour, suffix = match[1], int(match[2]), match[3]
        if period in {'下午','晚上'} and 1 <= hour < 12:
            hour += 12
        elif period == '凌晨' and hour == 12:
            hour = 0
        return str(hour) + suffix
    return re.sub(r'(早上|早晨|上午|中午|下午|晚上|凌晨)\s*(\d{1,2})(点|时|:[0-5]\d)', replace, text)


def daily_window_source(message,start,end,history=(), *, answering_window=False):
    evidence = trip_window(message, history, answering_window=answering_window)
    expected = ((start.hour, start.minute), (end.hour, end.minute))
    return evidence[1] if evidence and evidence[0] == expected else None


def trip_window(message, history=(), *, answering_window=False, continuing=False):
    """Return verified bounds independently of the clocks proposed by the model."""
    def find(text):
        text = normalize_period_clocks(text)
        from app.travel_language import trip_duration
        travel_context = answering_window or bool(trip_duration(text) and re.search(r'去|游玩|旅行|旅游|玩', text))
        # The pending question supplies the role of a terse answer. A venue's
        # hours, unrelated clock range or hypothetical statement cannot do so.
        if answering_window and re.fullmatch(rf'\s*{CLOCK}\s*(?:—|–|-|~|～|至|到)\s*{CLOCK}[。\s]*', text):
            times = tuple(next(iter(quoted_clocks(m[0]))) for m in re.finditer(CLOCK,text))
            return times,text
        clauses=[part.strip() for part in re.split(r'[。；;!?！？\n]',text) if part.strip()]
        for clause in clauses:
            if current_user_evidence_reason(text,clause):
                continue
            if re.search(r'(?:时间|窗口|时段).{0,8}(?:未定|待定|不定|撤销|取消)|(?:撤销|取消).{0,8}(?:时间|窗口|时段)',clause):
                return (),None
            patterns=[rf'{CLOCK}\s*(?:—|–|-|~|～|至|到)\s*{CLOCK}\s*(?:期间)?\s*(?:游玩|游览|活动|可安排|安排日程)',
                rf'(?:(?:每天|每日)(?:的)?(?:游玩|游览|活动)?(?:时间)?|当日|当天|游玩时间|可安排时间|活动时间)\s*(?:是|为|从)?\s*{CLOCK}\s*(?:—|–|-|~|～|至|到)\s*{CLOCK}',
                rf'(?:每天|每日)\s*{CLOCK}\s*(?:以?后)?(?:再)?(?:出门|出发|开始)\s*[，,、]\s*{CLOCK}\s*(?:以?前)?(?:回(?:到)?酒店|结束|返回|收工)',
                rf'(?:每天|当日|当天|游玩时间|可安排时间|活动时间)?\s*{CLOCK}\s*(?:开始|出发|起)\s*[，,、]?\s*{CLOCK}\s*(?:前)?(?:结束|截止|收工)']
            from .windows import BREAK_TERMS
            matches = sorted((m for pattern in patterns for m in re.finditer(pattern, clause)
                              if not re.match(rf'\s*(?:这段时间|期间)?(?:必须|需要)?'
                                              rf'(?:保留|留(?:作|给|出|做|空)?|安排|用于|作为)?\s*(?:{BREAK_TERMS})',
                                              clause[m.end():])), key=lambda m: m.start())
            # A standalone range may be in the next sentence of the trip
            # request, or repeated with a confirmation after our window question.
            # Match a complete comma-delimited field so venue/booking clocks
            # never inherit travel authority merely from nearby trip words.
            if (not matches and travel_context
                    and not re.search(r'预约|开放|闭馆|闭园|营业|演出|航班|火车|会议', clause)):
                standalone = []
                for field in re.split(r'[，,]', clause):
                    field = field.strip()
                    match = re.fullmatch(
                        rf'(?:(?:就按|确认|确定|没错|是的|对|从)\s*)?'
                        rf'(?:(?:游玩|游览|活动)(?:时间|时段|窗口)?(?:是|为|从)?\s*)?'
                        rf'{CLOCK}\s*(?:—|–|-|~|～|至|到)\s*{CLOCK}'
                        r'\s*(?:期间)?(?:游玩|游览|活动|安排)?', field)
                    if match and current_user_evidence_reason(text, field) is None:
                        times = tuple(next(iter(quoted_clocks(m[0]))) for m in re.finditer(CLOCK, field))
                        standalone.append((times, field))
                if len(standalone) > 1:
                    return (), None
                if standalone:
                    return standalone[0]
            # In an explicit trip-duration sentence, a standalone comma-delimited
            # clock range is the user's travel window. Venue/event ranges need
            # their own role and must never acquire this meaning by proximity.
            from app.travel_language import trip_duration
            if (not matches and trip_duration(clause)
                and re.search(r'(?:去|游玩|旅行|旅游|玩)',clause)
                and not re.search(r'预约|开放|闭馆|闭园|营业|演出|航班|火车|会议',clause)):
                matches=list(re.finditer(rf'(?<=[，,])\s*{CLOCK}\s*(?:—|–|-|~|～|至|到)\s*{CLOCK}(?=\s*(?:[，,]|$))',clause))
                if len(matches)!=1 or len(list(re.finditer(CLOCK,clause)))!=2:
                    matches=[]
            if matches:
                match=matches[-1]
                if re.match(r'\s*(?:的)?(?:时间|窗口|时段|要求)?(?:已)?(?:取消|撤销|作废)',clause[match.end():]):
                    return (),None
                from app.assistant_memory import _affirmative_scalar_token
                if not _affirmative_scalar_token(clause,match.start(),match.end()):
                    return (),None
                # A daily boundary is its own clause, not two venue attributes.
                prefix=re.split(r'[，,]',clause[:match.start()])[-1].strip()
                if prefix and not re.fullmatch(r'(?:(?:\d{4}年)?\d{1,2}月\d{1,2}日|\d{4}-\d{2}-\d{2}|(?:我|我们)?(?:每天|当日|当天|游玩时间|可安排时间|活动时间)?(?:是|为|从|在)?)',prefix):
                    continue
                times=[next(iter(quoted_clocks(m[0]))) for m in re.finditer(CLOCK,match[0])]
                return tuple(times),match[0]
        return None
    current=find(message)
    if current is not None:
        return current if current[1] else None
    if re.search(r'(?:游玩|每日|活动|安排).{0,6}(?:时间|窗口).{0,8}(?:未定|不定|待定|撤销|取消)',message):
        return None
    reference=r'(?:请)?(?:其他|其余)?(?:就)?(?:沿用|按|照)(?:刚才|前面|原来|之前|上一条|上次)(?:说)?(?:的)?'
    inherited=[clause.strip() for clause in re.split(r'[。；;!?！？\n]',message)
        if re.match(reference,clause.strip()) and re.search(r'时间|窗口|要求|条件|其他|其余|刚才说',clause)
        and current_user_evidence_reason(message,clause.strip()) is None]
    clocks=list(re.finditer(CLOCK,normalize_period_clocks(message)))
    if not inherited and not (continuing and not clocks):
        return None
    repeated = None
    if clocks:
        # Repeating exactly the prior bounds inside an explicit condition
        # inheritance is not a new venue/appointment clock. Every current
        # clock must belong to that one range; never ignore another time.
        if len(clocks)!=2:
            return None
        ranges=[(clause,match) for clause in inherited for match in re.finditer(
            rf'{CLOCK}\s*(?:—|–|-|~|～|至|到)\s*{CLOCK}',clause)]
        if len(ranges)!=1:
            return None
        clause,match=ranges[0]
        prefix=clause[:match.start()]
        if (not re.fullmatch(reference+r'(?:全部|所有|完整|日期|时间|游玩|每日|活动|要求|条件|窗口|时段|[、，,和与及\s])*',prefix)
            or re.search(r'预约|开放|闭馆|闭园|营业',clause)):
            return None
        times=tuple(next(iter(quoted_clocks(m[0]))) for m in re.finditer(CLOCK,match[0]))
        repeated = times
        from app.requirement_language import is_context_only_statement
        condition=r'(?:[、和与及\s]*(?:(?:[一二三四五六七八九十两\d]+)(?:小时|分钟))?(?:日期|时间|窗口|时段|午餐|步行|交通|要求|条件))*'
        tails=[part.strip() for part in re.split(r'[，,]',clause[match.end():]) if part.strip()]
        if any(not (re.fullmatch(condition,part) or is_context_only_statement(part)) for part in tails):
            return None
    for turn in reversed(history):
        text=turn.get('user','')
        if re.search(r'(?:时间|窗口|时段).{0,8}(?:未定|待定|撤销|取消)|(?:撤销|取消).{0,8}(?:时间|窗口|时段)',text):
            return None
        result=find(text)
        if result is not None:
            return result if result[1] and (repeated is None or result[0] == repeated) else None
    return None
