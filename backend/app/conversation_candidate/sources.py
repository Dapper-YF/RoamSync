"""Request-local literal spans. They bind user data, never approval authority."""
import re


def named_user_clauses(name, history, message):
    """Literal target clauses, without promoting them to action authority."""
    base=re.split(r'[（(]',name)[0].removesuffix('景区')
    return [clause for text in [*(t.get('user','') for t in history),message]
        for clause in re.split(r'[，,。；;!?！？\n]',text) if base and base in clause]


def shared_visit_duration(name, history, message):
    """Bind an adjacent duration to one named visit, or to a list marked 'each'."""
    from app.requirement_language import current_user_evidence_reason
    from .commands import literal_minutes
    place = re.split(r'[（(]', name)[0].removesuffix('景区')
    quantity = r'(?:\d+(?:\.\d+)?|半|一|两|二|三)(?:个)?(?:小时|分钟)'
    group = re.compile(
        r'(?:只(?:想)?|打算|想)?(?:去|逛|参观|游览)\s*(?P<places>[^，,。；;!?！？\n]+?)'
        r'[，,]\s*(?:(?P<each>每(?:一)?(?:处|站|个地方)|(?:两处|两地|两个地方)?各)(?:都)?'
        rf'(?:待|停留|逛|游玩)?|(?:待|停留|逛|游玩))\s*{quantity}(?=\s*(?:[，,。；;!！\n]|$))')
    for text in [message, *(turn.get('user', '') for turn in reversed(history))]:
        if not place or place not in text:
            continue
        for clause in re.findall(r'[^。；;!?！？\n]+[!?！？]?', text):
            for match in group.finditer(clause):
                places = re.split(r'、|和|以及|与', match['places'])
                prefix = re.split(r'[，,]', clause[:match.start()])[-1].strip()
                if (prefix not in {'', '我', '我们'} or (len(places) > 1 and not match['each'])
                    or place not in [p.strip().removesuffix('景区') for p in places]
                    or current_user_evidence_reason(text, match[0]) is not None
                    or re.search(r'如果|或者|还是|不要|别去|不去|不含|除了|[？?]', clause)
                    or text.count(match[0]) != 1 or place in text.split(match[0], 1)[1]
                    or re.search(r'时长.{0,6}(?:取消|作废|待定)|(?:不用|不要)(?:各|每处)', text.split(match[0], 1)[1])):
                    continue
                minutes = literal_minutes(match[0].split(match['places'], 1)[1])
                if len(minutes) == 1:
                    return match[0], minutes[0]
        # Picking a branch by its address selects identity only. Other newer
        # mentions may change the activity, so do not borrow past timing.
        mentions = [c.strip().rstrip('。！!') for c in re.split(r'[，,。；;!?！？\n]', text) if place in c]
        address_choice = re.escape(place) + r'(?:就)?选[\u4e00-\u9fff\d]{2,25}(?:那家|那个|那处)'
        if mentions and all(re.fullmatch(address_choice, c) for c in mentions):
            continue
        return None
    return None


def action_clause(message, quote):
    """Literal scope including an elliptical question about this operation."""
    if not quote or message.count(quote) != 1:
        return ''
    start=message.index(quote)
    before=list(re.finditer(r'[，,；;。!?！？\n]',message[:start]))
    tail=message[start+len(quote):]
    boundary=re.search(r'[，,；;。!?！？\n]',tail)
    end=start+len(quote)+(boundary.start() if boundary else len(tail))
    dependent=re.match(r'[，,]\s*(?:那|这样|这|又)?(?:会怎样|会如何|是否可行|是否合适|能不能这样)[^。!?！？\n]*',message[end:])
    if dependent:
        end+=dependent.end()
    return message[before[-1].end() if before else 0:end]


def source_registry(history, message):
    spans = {}
    for i, text in enumerate([*(t.get('user', '') for t in history[-8:]), message]):
        if not isinstance(text, str) or not text:
            continue
        spans[f'user_{i}'] = text
        for j, match in enumerate(re.finditer(r'[^，,。；;!?！？\n]+', text)):
            spans[f'user_{i}_span_{j}'] = match[0]
    return spans
