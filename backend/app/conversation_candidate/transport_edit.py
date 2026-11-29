"""A transport-only instruction changes routes, never the chosen itinerary."""
import re

from app.planning_continuation import requested_transport
from app.travel_language import TRANSPORT_WORDS


def explicit_day_modes(message, available):
    """A day-local mode needs an affirmative literal clause, never a mention."""
    from .edit_scope import clauses, current_action, editable_days
    result = {}
    for clause in clauses(message):
        day = re.search(r'第(?:\d{1,2}|[一二两三四五六七八九十]+)天', clause)
        if not day or not current_action(message, clause, day.start()):
            continue
        mode = requested_transport(clause)
        if mode is None:
            # "第二天公交" is still an explicit scoped choice. Retain every
            # negative/conditional token when checking its affirmative form.
            mode = requested_transport(clause[:day.start()] + '我想' + clause[day.end():])
        if mode:
            scoped = editable_days(clause + '改为' + {'walk':'步行','driving':'驾车','transit':'公交'}[mode], available)
            if not scoped <= set(available):
                raise ValueError('这份行程没有你提到的交通日期。')
            result.update({index: mode for index in scoped})
    return result


def transport_only_request(message, *, mode=None):
    if not (mode or requested_transport(message)):
        return False
    from .edit_scope import clauses, preview_control
    text = ''.join(clause for clause in clauses(message) if not re.fullmatch(
        r'第(?:\d{1,2}|[一二两三四五六七八九十]+)天(?:的)?(?:交通|安排|景点)?(?:也|全部)?(?:保持原样|保持不变|不变|不动)', clause)
        and not preview_control(clause)
        and not re.fullmatch(r'(?:其他|其它|其余)(?:的)?(?:条件|地点|景点|顺序|时间)(?:(?:、|和|与)(?:条件|地点|景点|顺序|时间))*(?:都)?(?:保持不变|保持原样|不变)',clause))
    text = re.sub(r'[，,。！!？?\s]', '', text)
    text = re.sub(r'(?:第(?:\d{1,2}|[一二两三四五六七八九十]+)天)(?:的)?', '', text)
    text = re.sub(r'(?:其他|其它|所有|原来的|原有)?(?:地点|景点|安排|行程)(?:都)?(?:保持不变|保持原样|不变)', '', text)
    return bool(re.fullmatch(
        r'(?:能不能|可以|请|请你|帮我|麻烦)*(?:只|仅)?(?:把)?(?:交通方式|交通)?'
        r'(?:全部|全程|整趟)?(?:改成|改为|换成|选择|我们|我想|我要|就用|全程|坐|乘坐)?'
        r'(?:用|坐)?(?:' + '|'.join(TRANSPORT_WORDS.values()) + r')(?:吧|好吗|可以吗)?', text))


def transport_plan(original, mode, target_days=None):
    result = original.model_copy(deep=True)
    target_days = set(target_days) if target_days is not None else {day.day_index for day in result.days}
    if target_days == {day.day_index for day in result.days}:
        result.schedule_constraints.transport_mode = mode
        for day in result.days:
            day.transport_mode = None
    else:
        for day in result.days:
            if day.day_index in target_days:
                day.transport_mode = mode if mode != result.schedule_constraints.transport_mode else None
    return result
