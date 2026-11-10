"""Location-free window labels; named venues still require POI resolution."""
import re


def is_location_free_window(name):
    # Temporal qualifiers describe placement, not a destination. Match the
    # entire label: a venue prefix/suffix must never disappear during parsing.
    label = re.sub(r'\s+', '', name)
    label = re.sub(r'^(?:早餐后|午餐后|晚餐后|上午|中午|下午|傍晚|晚上|全天)', '', label)
    activity = r'(?:(?:早|午|晚|中|正)?(?:餐|饭)|用餐|吃饭|休息|午休|休憩|茶歇|歇脚|自由活动|留白|空闲|缓冲)'
    return bool(re.fullmatch(activity + r'(?:(?:和|与|及|、)' + activity + r')*(?:时间|时段)?', label))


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
