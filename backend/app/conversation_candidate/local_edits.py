"""Compile explicit visit edits against the versioned draft's existing refs."""
import re

from app.saved_references import activity_reference

from .commands import CandidateCommand, DurationPatch, PlaceReplacement, literal_minutes, validate_command
from .edit_scope import (
    PLAN_DEMONSTRATIVE, WORKING_PLAN, clauses, current_action, day_mentions, edit_clauses,
    preview_paused,
)


_REPLACEMENT = re.compile(r'(.+?)(?:换成|换回|替换成|替换为)(.+)')
_DURATION_VERBS = {
    'set': r'改成|改为|调整为|调整到|停留|逛|留',
    'increase': r'多留|多待|增加|延长',
    'decrease': r'少留|少待|少逛|减少|缩短',
}
_KEEP = re.compile(r'(?:请)?(?:其他|其它|其余|原来|原有|第.+?天|上午|下午|中午|晚上|午餐|晚餐)'
                   r'.*(?:保留|保持不变|保持原样|照旧|不动|不变)$|(?:请)?保留.+')
_PLAN_LOCATIVE = rf'(?:在)?{PLAN_DEMONSTRATIVE}{WORKING_PLAN}(?:里面|里|中|内)(?:的)?'
_VISIT_LEAD = re.compile(
    rf'^(?:(?:请(?:帮我)?|能不能帮我|可不可以帮我|麻烦(?:你)?|帮我|把|将|{_PLAN_LOCATIVE}|'
    r'第[一二两三四五六七八九十\d]+天|上午|中午|下午|晚上|的|先|再|就)\s*)+'
)


def duration_verbs(operation):
    return _DURATION_VERBS[operation]


def replacement_parts(clause):
    match = _REPLACEMENT.fullmatch(clause)
    if match and not re.search(r'换成|换回|替换成|替换为|同时|(?:并|然后|再)(?:把|将|停留|逛|安排|改|去)', match[2]):
        return match[1].strip(), re.sub(r'(?:吧|可以吗|好吗)$', '', match[2]).strip()
    return None


def visit_reference(mention):
    """Extract a written venue or ordinal after the grammatical edit scope."""
    name = _VISIT_LEAD.sub('', mention)
    return re.sub(r'(?:的)?(?:停留时间|停留时长|时长|时间|再|的|可以|可)$', '', name).strip()


def visit_has_name(item, name):
    target = name.removesuffix('景区')
    official = item.name.removesuffix('景区')
    return official == target or (
        item.identity_status == 'provider_confirmed' and target in item.source_quote
        and '-' in official and official.rsplit('-', 1)[-1] == target
    )


def bind_visit(plan, mention):
    """Match a literal venue or an ordinal within a uniquely scoped day."""
    days = day_mentions(mention)
    if len(days) > 1:
        return None
    scoped = [day for day in plan.days if not days or day.day_index in days]
    name = visit_reference(mention)
    ordinal = activity_reference(name)
    if ordinal:
        if name != ordinal.source_quote or len(scoped) != 1 or ordinal.ordinal < 1:
            return None
        visits = [item for item in scoped[0].items if item.kind == 'visit']
        if not ordinal.explicit_activity and len(visits) != len(scoped[0].items):
            return None
        index = ordinal.ordinal - 1
        return (scoped[0].day_index, visits[index]) if index < len(visits) else None
    matches = [(day.day_index, item) for day in scoped for item in day.items
        if item.kind == 'visit' and visit_has_name(item, name)]
    return matches[0] if len(matches) == 1 else None


def protected_visits(presentation, message):
    from .dialogue import venue_mentioned

    keep = [part for part in clauses(message) if _KEEP.fullmatch(part) and current_action(message, part, 0)]
    periods = {'上午': (0, 12), '中午': (12, 13), '下午': (13, 18), '晚上': (18, 24)}
    return {stop['ref'] for stop in presentation.get('stops', []) if any(
        venue_mentioned(stop['name'], part) or (stop.get('start_time') and any(
            period in part and start <= int(stop['start_time'][:2]) < end
            for period, (start, end) in periods.items()))
        for part in keep)}


def compile_local_edits(plan, message):
    """Consume a complete, explicit edit. Other requests use the semantic selector."""
    if preview_paused(message):
        return None
    patches = []
    for clause in edit_clauses(message):
        if _KEEP.fullmatch(clause):
            continue
        replacement = replacement_parts(clause)
        if replacement:
            mention, query = replacement
            bound = bind_visit(plan, mention)
            if not bound or not query or len(query) > 160:
                return None
            patches.append(PlaceReplacement(operation='replace', item_ref=bound[1].item_ref,
                source_quote=clause, place_query=query))
            continue
        for operation, verbs in _DURATION_VERBS.items():
            match = re.fullmatch(rf'(.+?)(?:{verbs})\s*(\d+\s*分钟|\d+(?:\.\d+)?\s*(?:个)?小时|'
                                 r'(?:半|一|两|三)(?:个)?小时)(?:吧)?', clause)
            if not match or not (bound := bind_visit(plan, match[1])):
                continue
            minutes = literal_minutes(match[2])
            if len(minutes) == 1 and 1 <= minutes[0] <= 1440:
                patches.append(DurationPatch(item_ref=bound[1].item_ref, source_quote=clause,
                    duration_minutes=minutes[0], operation=operation))
                break
        else:
            return None
    if not patches or len(patches) > 12:
        return None
    command = CandidateCommand(action='modify', source_quote=patches[0].source_quote, patches=patches)
    try:
        validate_command(command, message)
        for patch in patches:
            if not current_action(message, patch.source_quote, 0):
                return None
    except ValueError:
        return None
    return command
