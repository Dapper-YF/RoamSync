"""Project literal, effective user requirements into dated form previews.

Model notes cannot supply authority. Unrecognized requirements stay visible;
all projected windows remain part of the existing prepared hash and Accept.
"""
import re
from datetime import time, timedelta

from app.conversation_candidate.schedule_evidence import CLOCK, normalize_period_clocks, trip_window
from app.conversation_candidate.commands import literal_minutes
from app.drafts.timing import quoted_clocks
from app.requirement_language import current_user_evidence_reason
from app.requirements import project_requirements


def day_timing(draft, day, records, request):
    active = project_requirements(records, draft_id=str(draft.id), city=draft.city, day_index=day.day_index,
        target_date=request.start_date + timedelta(days=day.day_index-1))
    texts = [r['text'] for r in active if current_user_evidence_reason(r['text'], r['text']) is None]
    bounds, lunch = None, None
    for text in texts:
        evidence = trip_window(text)
        if evidence:
            pair = tuple(time(*clock) for clock in evidence[0])
            if len(pair) == 2 and pair[0] < pair[1]:
                bounds = pair
        normalized = normalize_period_clocks(text)
        # Clock normalization removes the period word (中午12点 -> 12点).
        # Identify the noon break from its original literal source first.
        if not re.search(r'午餐|午饭|中午.{0,18}(?:吃饭|休息|用餐)', text):
            continue
        match = re.search(rf'{CLOCK}\s*(?:到|至|—|–|-|~|～)\s*{CLOCK}', normalized)
        minutes = literal_minutes(normalized)
        if match:
            clocks = [next(iter(quoted_clocks(m[0]))) for m in re.finditer(CLOCK, match[0])]
            begin, end = (h * 60 + m for h, m in clocks)
        elif len(minutes) == 1 and 0 < minutes[0] <= 180:
            begin, end = 12 * 60, 12 * 60 + minutes[0]
        else:
            continue
        if 0 <= begin < end <= 24 * 60 - 1:
            lunch = (begin, end, text)
    begin, end = bounds or (request.daily_start_time, request.daily_end_time)
    return begin, end, lunch, texts


def visit_period(item, place, texts):
    names = {item.name, *(place.aliases if place else [])}
    result = None
    for text in texts:
        for name in names:
            match = re.search(r'(上午|早上|下午|晚上|中午)(?:去|到|在|游览|参观|逛|漫步|游玩)?\s*' + re.escape(name), text)
            if match:
                result = match[1]
    return result


def form_budgets(request, days):
    """Represent independent optional limits using existing paired Trip fields.

    A daily bound equal to the whole-trip cap adds no tighter restriction.
    A total equal to days*daily is already implied by a per-day-only cap.
    """
    changes, notes = {}, []
    if request.total_budget_fen is not None and request.daily_budget_fen is None:
        changes['daily_budget_fen'] = request.total_budget_fen
        notes.append('未单独设置每日预算，任一天可使用剩余的整趟额度；整趟总预算仍是全程上限。')
    elif request.daily_budget_fen is not None and request.total_budget_fen is None:
        changes['total_budget_fen'] = request.daily_budget_fen * days
        notes.append(f'按每日上限和{days}天计算整趟规划额度，实际支出仍需记账。')
    return request.model_copy(update=changes), notes
