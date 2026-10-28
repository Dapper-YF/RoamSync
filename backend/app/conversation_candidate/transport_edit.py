"""A transport-only instruction changes routes, never the chosen itinerary."""
import re

from app.planning_continuation import requested_transport


def transport_only_request(message):
    if not requested_transport(message):
        return False
    text = re.sub(r'[，,。！!？?\s]', '', message)
    text = re.sub(r'(?:其他|其它|所有|原来的|原有)?(?:地点|景点|安排|行程)(?:都)?(?:保持不变|保持原样|不变)', '', text)
    return bool(re.fullmatch(
        r'(?:能不能|可以|请|请你|帮我|麻烦)*(?:只|仅)?(?:把)?(?:交通方式|交通)?'
        r'(?:全部|全程|整趟)?(?:改成|改为|换成|选择|我们|我想|我要|就用|全程|坐|乘坐)?'
        r'(?:用|坐)?(?:步行|走路|自驾|开车|驾车|公交|地铁|公共交通)(?:吧|好吗|可以吗)?', text))


def transport_plan(original, mode):
    result = original.model_copy(deep=True)
    result.schedule_constraints.transport_mode = mode
    return result
