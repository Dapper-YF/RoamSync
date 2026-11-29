"""Request-local literal spans. They bind user data, never approval authority."""
import re


VISIT_VERB = r'(?:去|逛|参观|游览|安排)'


def self_stated_plan(clause):
    """The traveller's own intention is context for a request, not delegation."""
    return bool(re.match(
        r"\s*(?:那|其实|现在|目前|这次)?(?:我们|我|咱们)(?:就|先|还是)?"
        r"(?:想要|想|打算|准备|计划|希望|要)\s*(?:先)?(?:安排|规划|制定|排)",
        clause,
    ))


def named_user_clauses(name, history, message):
    """Literal target clauses, without promoting them to action authority."""
    base=re.split(r'[（(]',name)[0].removesuffix('景区')
    return [clause for text in [*(t.get('user','') for t in history),message]
        for clause in re.split(r'[，,。；;!?！？\n]',text) if base and base in clause]


def visit_name(name):
    return re.split(r'[（(]', name)[0].removesuffix('景区').strip()


def visit_duration_groups(text):
    """Compile a quantity and its adjacent, affirmatively selected antecedents."""
    from app.requirement_language import current_user_evidence_reason
    from app.travel_language import chinese_number
    from .commands import literal_minutes
    from .windows import DAY_NUMBER, SCOPE_PART

    selection = re.compile(
        rf'(?P<scope>{SCOPE_PART})?\s*(?:的)?(?:上午|中午|下午|晚上|傍晚)?\s*'
        rf'(?:(?:我们|我|请|就|先|只|打算|想)\s*)*(?P<verb>{VISIT_VERB})\s*(?P<places>[^，,]+)'
    )
    quantity = r'(?:\d+(?:\.\d+)?|半|一|两|二|三)(?:个)?(?:小时|分钟)'
    units = r'(?:处|站|地|个(?:地方|景点)?)'
    duration = re.compile(
        rf'(?P<each>每(?:一)?{units}(?:都)?|各(?:自)?|(?P<count>{DAY_NUMBER}){units}(?:都|各))?'
        rf'\s*(?P<verb>待|停留|逛|游玩|参观|游览)?\s*(?P<quantity>{quantity})'
    )
    preceding = []
    for sentence in re.finditer(r'[^。；;!?！？\n]+[。；;!?！？\n]?', text):
        if re.search(r'如果|或者|还是|不要|别去|不去|不含|除了|[？?]', sentence[0]):
            preceding = []
            continue
        for field in re.finditer(r'[^，,。；;!?！？\n]+', sentence[0]):
            clause = field[0].strip()
            measured = duration.fullmatch(clause)
            chosen = selection.fullmatch(clause)
            if (not measured and chosen and (chosen['scope'] or chosen['verb'] != '安排')
                    and current_user_evidence_reason(text, clause) is None):
                names = tuple(visit_name(p) for p in re.split(r'、|和|以及|与', chosen['places']))
                if all(re.fullmatch(r'[\u3400-\u9fffA-Za-z0-9·\- ]{2,120}', name) for name in names):
                    preceding.append((sentence.start() + field.start(), names, chosen['scope'] or ''))
                    continue
            if measured and preceding and (measured['each'] or measured['verb']):
                scopes = {name: scope for _, group, scope in preceding for name in group}
                names = tuple(name for _, group, _ in preceding for name in group)
                count = chinese_number(measured['count']) if measured['count'] else len(names)
                minutes = literal_minutes(measured['quantity'])
                start = preceding[0][0]
                end = sentence.start() + field.end()
                quote = text[start:end].strip()
                if (count == len(names) == len(set(names)) and (measured['each'] or len(names) == 1)
                        and len(minutes) == 1 and 0 < minutes[0] <= 1440 and len(quote) <= 1000
                        and current_user_evidence_reason(text, quote) is None
                        and not re.search(r'时长.{0,6}(?:取消|作废|待定)|(?:不用|不要)(?:各|每处)', text[end:])):
                    yield scopes, quote, minutes[0], end
            preceding = []
        if sentence[0].endswith(('；', ';', '\n')):
            preceding = []


def shared_visit_duration(name, history, message, *, groups=None, day_index=None, day_date=None):
    """Resolve a typed group against a literal visit, preferring current user facts."""
    place = visit_name(name)
    for text in [message, *(turn.get('user', '') for turn in reversed(history))]:
        if not place or place not in text:
            continue
        found = groups.get(text, ()) if groups is not None else visit_duration_groups(text)
        from .windows import _break_applies
        applicable = [(scopes[place], quote, minutes) for scopes, quote, minutes, end in found
                      if place in scopes and text.count(quote) == 1 and place not in text[end:]]
        if len(applicable) == 1:
            scope, quote, minutes = applicable[0]
            if day_date is not None and not _break_applies(scope, day_index, day_date):
                raise ValueError('候选景点所在日期与用户指定的活动日期不一致。')
            return quote, minutes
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
    return action_clause_at(message, start, start + len(quote))


def action_clause_at(message, start, end):
    before=list(re.finditer(r'[，,；;。!?！？\n]',message[:start]))
    tail=message[end:]
    boundary=re.search(r'[，,；;。!?！？\n]',tail)
    end+=boundary.start() if boundary else len(tail)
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
