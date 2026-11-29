"""Server-owned conversational conditions; user evidence, never write authority."""
import re
from typing import Literal
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
from pydantic import BaseModel, ConfigDict, Field
from app.travel_language import CALENDAR_MONTH_BOUNDARY, CALENDAR_MONTH_DAY, CALENDAR_NUMBER, CALENDAR_YEAR, chinese_number

DATE_TOKEN = re.compile(r"(?<![\d/-])(?:今天|明天|后天|20\d{2}[-/]\d{1,2}[-/]\d{1,2}(?:\.\d+)?|\d{1,2}/\d{1,2}/20\d{2}(?:\.\d+)?|"
    + CALENDAR_MONTH_DAY + r"|(?:下下|下|本|这)?(?:周|星期)[一二三四五六日天])(?![\d/-])")
_MONTH_DAY_PARTS = rf"{CALENDAR_MONTH_BOUNDARY}(?:({CALENDAR_YEAR})年)?({CALENDAR_NUMBER})月({CALENDAR_NUMBER})"
NUMERAL = r"[一二三四五六七八九十两\d]+"


def scalar_tokens(key, quote):
    if key=='start_date':
        return list(DATE_TOKEN.finditer(quote))
    unit = r'(?:天|日)' if key=='duration_days' else r'(?:个?人|位)'
    return [token for token in re.finditer(rf'({NUMERAL})\s*{unit}',quote)
        if not (key=='duration_days' and re.search(r'[年月./-]\s*$',quote[:token.start()]))]


def literal_companions(quote):
    """A complete list of singular family roles is count evidence, not a guess
    from plural groups or a sentence merely discussing a relative."""
    role = r'我|(?:我(?:的)?)?(?:爸爸|妈妈|父亲|母亲|哥哥|姐姐|弟弟|妹妹|丈夫|妻子|老公|老婆|爷爷|奶奶|外公|外婆)'
    # An explicit singular subject can also introduce a travel declaration.
    # Only bounded date wording may intervene before 去; discussion, plural
    # groups and conditional/negative clauses still supply no head count.
    declaration = re.fullmatch(
        rf'(?P<members>(?:{role})(?:(?:和|与|跟|、)(?:{role}))+)' +
        r'(?:想|打算|计划|准备)?(?:[\d年月日号到至一二三四五六七八九十上下本这周星期天明后今\-/]{0,30})去[^，,。；;!?！？\n]+', quote.strip())
    if declaration:
        from app.requirement_language import current_user_evidence_reason
        if current_user_evidence_reason(quote, quote) or re.search(r'不去|不同行|不参加|退出|或|还是|吗|是否', quote):
            return None
        quote = declaration['members']
    members = [part.strip() for part in re.split(r'和|与|跟|、', quote.strip())]
    canonical = [re.sub(r'^我的?', '', member) if member != '我' else member for member in members]
    aliases = {'母亲':'妈妈', '父亲':'爸爸', '丈夫':'老公', '妻子':'老婆'}
    canonical = [aliases.get(member, member) for member in canonical]
    if (2 <= len(members) <= 8 and '我' in members and len(set(canonical)) == len(members)
            and all(re.fullmatch(role, member) for member in members)):
        return len(members)
    return None


def scalar_source_question(message, quote):
    start = message.find(quote)
    before = re.split(r'[，,。；;!?！？\n]', message[:start])[-1]
    after = re.split(r'([，,。；;!?！？\n])', message[start:], maxsplit=1)
    return bool(len(after) > 1 and after[1] in {'?', '？'} or re.search(r'吗|是否|合适', before + after[0]))


class MemoryUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    field: str = Field(pattern=r"^(city|start_date|duration_days|party_size|budget|preferences|requirements|images)$")
    operation: str = Field(default="set", pattern=r"^(set|add|remove|clear)$")
    value: str = Field(default="", max_length=240)
    replaces: str = Field(default="", max_length=240)
    source_quote: str = Field(min_length=1, max_length=300)
    scope: Literal["personal", "trip", "topic", "destination"] = "personal"
    subject: str = Field(default='', max_length=50)
    budget_basis: Literal['trip_total', 'per_person', 'per_day', 'per_person_per_day', 'component', 'unknown'] | None = None


def verified_budget_amount(value, quote, basis=None):
    """Check numerical evidence; semantic total/basis extraction happens once.

    A model may classify the full user clause, never invent an amount, multiply
    people/days, omit qualifiers or turn a component price into a trip cap.
    """
    from app.budget_evidence import budget_evidence, money_number
    observed = budget_evidence(quote, basis)
    if observed['status'] != 'confirmed' or observed['basis'] != 'trip_total':
        return None
    literal = money_number(str(value).removesuffix('元').removesuffix('块'))
    if literal is not None:
        return observed['amount_fen'] if literal * 100 == observed['amount_fen'] else None
    proposed = budget_evidence(str(value), basis)
    # A paraphrased amount clause is representation only. Both readings must
    # identify the same literal amount and basis in the current user's evidence.
    if (proposed['status'] == 'confirmed' and proposed['basis'] == 'trip_total'
        and proposed['amount_fen'] == observed['amount_fen']
        and proposed['literal_amount'] in quote):
        return observed['amount_fen']
    return None


def local_today():
    return datetime.now(ZoneInfo("Asia/Shanghai")).date()


def candidate_scalar_updates(decision, message, *, today):
    """Retain verified user conditions even when place preparation fails.

    The plan is a proposal, never scalar evidence. Only its current affirmative
    generation quote can supply exact matching literals through the existing
    memory validator; historical values and model allocations cannot do so.
    """
    command = decision.candidate_command
    if decision.intent != 'create' or command is None or command.action != 'generate' or command.plan is None:
        return []
    from app.conversation_candidate.commands import validate_command, ACTION_VERBS
    try:
        validate_command(command, message)
    except ValueError:
        return []
    from app.assistant_capabilities import affirmative_action_source
    clauses = [part.strip() for part in re.split(r'[，,。；;!?！？\n]',command.source_quote) if part.strip()]
    generation = [part for part in clauses if affirmative_action_source(message,part,ACTION_VERBS['generate'])]
    values = {'start_date':command.plan.schedule_constraints.start_date.isoformat(),
        'duration_days':str(len(command.plan.days))}
    from app.companion_state import destination_from_text
    city=destination_from_text(command.source_quote,planning_authorized=True)
    if city and decision.city and city.removesuffix('市')!=decision.city.removesuffix('市'):
        city=None
    if city and city in message:
        values['city']=city
    # Literal condition withdrawals run before semantic selection. Do not
    # overwrite their receipt merely because the model omitted its duplicate.
    literal_fields = {update.field for update in literal_conditions(message)}
    updates=[]
    for key,value in values.items():
        if key in literal_fields or any(update.field==key for update in decision.memory_updates):
            continue
        # Count every scalar-bearing source before equality testing. A second
        # conflicting date cannot disappear merely because it differs from plan.
        sources=[part for part in generation if (value in part if key=='city' else scalar_tokens(key,part))]
        if key == 'start_date' and not sources and len(scalar_tokens(key, message)) == 1:
            # The action clause can precede a separate, unambiguous date.
            sources = [part.strip() for part in re.split(r'[，,。；;!?！？\n]', message)
                if part.strip() and anchored_date(part.strip(), today) == value]
        if len(sources)!=1 or len(sources[0])>300:
            continue
        quote=sources[0]
        if key=='city' or _quoted_scalar(key,value,quote,today,message) is not None:
            updates.append(MemoryUpdate(field=key,value=value,source_quote=quote,scope='trip'))
    return updates


def reset_requested(message):
    return bool(re.search(r"^(?:请|我们|那就|现在|先)?(?:换个话题|换一个话题|重新开始|开始新对话|另一次旅行|另一趟旅行|新的旅行|新的一次旅行|新的一趟旅行)", message.strip()))


def server_memory(envelope):
    value = envelope.conversation_memory
    return value if isinstance(value, dict) and value.get("version") == 1 else {"version": 1, "epoch": "", "slots": {}, "preferences": [], "requirements": []}


def anchored_date(value, today):
    relative = {"今天": 0, "明天": 1, "后天": 2}
    if value in relative:
        return (today + timedelta(days=relative[value])).isoformat()
    week = re.fullmatch(r"(下下|下|本|这)?(?:周|星期)([一二三四五六日天])", value)
    if week:
        weekday = "一二三四五六日".index(week[2].replace("天", "日"))
        offset = {"下下": 2, "下": 1, "本": 0, "这": 0}.get(week[1], 0)
        result = today - timedelta(days=today.weekday()) + timedelta(days=offset * 7 + weekday)
        if not week[1] and result < today:
            result += timedelta(days=7)
        return result.isoformat()
    try:
        numeric = re.fullmatch(r"(20\d{2})([-/])(\d{1,2})\2(\d{1,2})",value)
        if numeric:
            return date(int(numeric[1]),int(numeric[3]),int(numeric[4])).isoformat()
        slash = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(20\d{2})",value)
        if slash:
            first,second,year=map(int,slash.groups())
            # Accept only a unique valid interpretation. 03/04 is ambiguous;
            # 21/11, 11/21 and 11/11 each identify one calendar day.
            choices=set()
            for month,day in ((second,first),(first,second)):
                try:
                    choices.add(date(year,month,day))
                except ValueError:
                    continue
            return next(iter(choices)).isoformat() if len(choices)==1 else None
        match = re.fullmatch(_MONTH_DAY_PARTS + r"[日号]?", value)
        if match and (value.endswith(('日', '号')) or match[2].isdigit() and match[3].isdigit()):
            year = int(match[1].translate(str.maketrans('〇零一二三四五六七八九', '00123456789'))) if match[1] else today.year
            chosen = date(year, chinese_number(match[2]), chinese_number(match[3]))
            if not match[1] and chosen < today:
                chosen = chosen.replace(year=today.year + 1)
            return chosen.isoformat()
    except ValueError:
        pass
    return None


def _affirmative_scalar_token(message, start, end):
    """A literal quantity is not an assertion when its clause negates it."""
    punctuation = r"[，,。；;!?！？\n]"
    correction = r"改(?:为|成|玩|到|(?=[一二三四五六七八九十两\d]|$))|而是"
    prefix = re.split(punctuation, message[:start])[-1]
    correction_end = 0
    for marker in re.finditer(correction, prefix):
        # A negated correction is not an affirmative clause boundary either.
        if not re.search(r"(?:不|没|别|非)(?:是|有|要|想|再|会|能)?\s*$", prefix[:marker.start()]):
            correction_end = marker.end()
    prefix = prefix[correction_end:]
    suffix = re.split(punctuation + "|" + correction, message[end:])[0]
    return not (re.search(r"不|没|别|取消|撤销", prefix)
                or re.match(r"\s*(?:不(?:是|要|去|出发|开始|玩|待|同行|出游)|没|取消|撤销)", suffix))


def _quoted_scalar(key, value, quote, today, message):
    """Normalize a single affirmative quoted quantity/date equal to proposal."""
    quote_start = message.find(quote)
    if key in {'start_date','duration_days'}:
        date_range = explicit_date_range(quote, today)
        if not date_range and re.search(r'\d{1,2}[日号]\s*(?:到|至|[-—~～])\s*\d{1,2}[日号]', quote):
            date_range = explicit_date_range(message, today)
        if date_range:
            expected = date_range[0] if key == 'start_date' else date_range[1]
            if str(expected) == str(value):
                return expected
    if key == "start_date":
        tokens = scalar_tokens(key,quote)
        tokens = [token for token in tokens if _affirmative_scalar_token(message, quote_start + token.start(), quote_start + token.end())]
        absolute = [token for token in tokens if not re.fullmatch(r'(?:下下|下|本|这)?(?:周|星期)[一二三四五六日天]', token[0])]
        dates = list(dict.fromkeys(anchored_date(token[0], today) for token in absolute or tokens))
        if absolute and len(dates) == 1 and dates[0]:
            weekdays = ["一二三四五六日".index(token[0][-1].replace('天','日')) for token in tokens if token not in absolute]
            # A selector's short date quote cannot erase an adjacent, conflicting
            # weekday that the user included in that same calendar declaration.
            following = message[quote_start + len(quote):]
            adjacent = re.match(r'\s*(?:这个|那个)?(?:周|星期)([一二三四五六日天])', following)
            if adjacent:
                weekdays.append("一二三四五六日".index(adjacent[1].replace('天','日')))
            if any(day != date.fromisoformat(dates[0]).weekday() for day in weekdays):
                return None
        proposed = anchored_date(value, today)
        return proposed if len(dates) == 1 and proposed and dates[0] == proposed else None
    from app.travel_language import chinese_number
    if key == 'party_size':
        companions = literal_companions(quote)
        if companions is not None and not scalar_source_question(message, quote) and value in {quote, str(companions), str(companions)+'人'}:
            return companions
        family = re.search(rf'(?:一家|全家)\s*({NUMERAL})\s*口', quote)
        if family and not re.search(r'另外|加上|再带|以及|还有|不去|不来|退出', quote):
            count = chinese_number(family[1])
            if (value == quote or value in {family[0], str(count), str(count)+'人'} or value in quote and family[0] in value):
                return count if 1 <= count <= 100 else None
    if key == 'party_size' and (value in {'1', '一', '一个人', '1人'} or value and value in quote):
        solo = re.search(r'(?:就|只剩|只|剩下)?我(?:(?:自己|独自|单独)(?:一个人)?|一个人)(?:去|出发|旅行|玩)', quote)
        if solo and _affirmative_scalar_token(message, quote_start + solo.start(), quote_start + solo.end()):
            return 1
    if key == 'party_size':
        # Enumerated individuals are count evidence even without a numeric
        # token. Groups/plurals and mixed adult/child quantities stay unknown.
        group = re.fullmatch(r'(.+?)(?:一起|一同)(?:去|出发|旅行)', quote.strip())
        members = re.split(r'和|与|跟|、', group[1]) if group else []
        if (2 <= len(members) <= 8 and '我' in members and len(set(members)) == len(members)
            and all(re.fullmatch(r'[\u4e00-\u9fff]{1,8}', m) and not re.search(
                r'们|家人|全家|一家|同事|同学|大家|几|[一二三四五六七八九十两]',m) for m in members)
            and (value == quote or value in {str(len(members)), str(len(members))+'人'})):
            return len(members)
    numeral = NUMERAL
    unit = r"(?:天|日)" if key == "duration_days" else r"(?:个?人|位)"
    proposed = re.fullmatch(rf"({numeral})\s*(?:{unit})?", value)
    if proposed is None and key == 'party_size' and value in quote:
        proposed_tokens = re.findall(rf'{numeral}\s*{unit}', value)
        if len(proposed_tokens) == 1:
            proposed = re.fullmatch(rf"({numeral})\s*{unit}", proposed_tokens[0])
    tokens = [token[1] for token in scalar_tokens(key,quote)
              if _affirmative_scalar_token(message, quote_start + token.start(), quote_start + token.end())]
    # Mixed adult/child groups require a semantic sum, not a verified scalar.
    if key == "party_size" and re.search(r"成人|儿童|孩子|小孩", quote):
        return None
    if not proposed or len(tokens) != 1:
        return None
    number = chinese_number(proposed[1])
    return number if 1 <= number <= (31 if key == "duration_days" else 100) and number == chinese_number(tokens[0]) else None


def literal_withdrawals(message):
    """Independent literal withdrawals retain their own evidence scope."""
    from app.requirement_language import current_user_evidence_reason
    fields = {"目的地": "city", "出发日期": "start_date", "日期": "start_date", "预算": "budget", "同行人数": "party_size",
        "游玩天数":"duration_days", "天数":"duration_days"}
    labels = "|".join(fields)
    def declared(match):
        if current_user_evidence_reason(message,match[0]):
            return False
        clause=next((part[0].strip() for part in re.finditer(r'[^，,。；;!！\n]+',message)
            if part.start()<=match.start()<part.end()),'')
        # This fallback owns complete literal declarations only. Questions,
        # explanations and negated commands retain their surrounding scope.
        return bool(re.fullmatch(r'(?:请(?:帮我)?|我(?:先|想|要)?|现在|这次|先|但|不过)?\s*'
            +re.escape(match[0])+r'(?:吧|即可|一下|了)?',clause))
    return [MemoryUpdate(field=fields[match[1] or match[2]],operation='clear',source_quote=match[0],scope='trip')
        for match in re.finditer(rf"(?:取消|清除|忘掉)(?:这次的?|原来的?)?({labels})|({labels})(?:也|都)?(?:先|暂时|还)?(?:不定|未定|待定|没定|不确定)",message)
        if declared(match)]


def literal_date_update(message):
    """A date declaration proposal; consumers still own source/scope checks."""
    match=re.search(rf"({DATE_TOKEN.pattern})(?:\s*(?:开始|出发|去))|(?:出发(?:日期)?(?:改为|改成|为|是)?|改为|改成)\s*({DATE_TOKEN.pattern})",message)
    if match:
        return MemoryUpdate(field='start_date',value=match[1] or match[2],source_quote=match[0],scope='trip')
    # A date can lead a travel declaration with the traveller between it and
    # the destination. Keep the full clause so its provenance is checked.
    trip = dated_trip_declaration(message)
    return MemoryUpdate(field='start_date', value=trip[1], source_quote=trip[0], scope='trip') if trip else None


def dated_trip_declaration(message):
    from app.requirement_language import current_user_evidence_reason
    travel = re.compile(rf"({DATE_TOKEN.pattern})\s*(?:我(?:们|一个人|和[\u4e00-\u9fff]{{1,5}})?|我们一家人)"
                        r"(?:打算|准备|计划)?(?:去|到|在)([\u4e00-\u9fff]{2,12}?)(?:游玩|玩|待)[一二三四五六七八九十两\d]+天")
    dates = list(DATE_TOKEN.finditer(message))
    if len(dates) == 1:
        for clause in re.split(r'[，,。；;!?！？\n]', message):
            trip = travel.fullmatch(clause.strip())
            if trip and current_user_evidence_reason(message, trip[0]) is None:
                return trip
    return None


def literal_total_budget(message):
    """One explicit trip cap, including the ordinary shorthand ``预算800``.

    Units may be omitted only after a budget declaration. Component prices,
    per-person/day limits, alternatives and reported statements are not totals.
    The returned quote still goes through apply_memory's current-source guard.
    """
    from app.budget_evidence import budget_evidence
    if re.search(r'预算|元|块|千|百|万',message) and re.search(r'别定死|不定死|还没想好',message):
        return None
    from app.requirement_language import current_user_evidence_reason
    declarations=[]
    for clause in re.split(r'[，,。；;!?！？\n]',message):
        clause=clause.strip()
        if current_user_evidence_reason(message,clause):
            continue
        evidence = budget_evidence(clause)
        if evidence['status'] == 'confirmed' and evidence['basis'] == 'trip_total':
            declarations.append((evidence['amount_fen'],clause,evidence['literal_amount']))
        elif evidence['basis'] == 'trip_total' and re.search(r'预算|限额|支出上限|花费上限',clause):
            return None
    if not declarations or len({item[0] for item in declarations})!=1:
        return None
    amount,quote,value=declarations[-1]
    return amount,MemoryUpdate(field='budget',value=value,source_quote=quote,scope='trip',budget_basis='trip_total')


def explicit_date_range(message, today=None):
    """An affirmative inclusive calendar range supplies duration, not a guess."""
    today = today or local_today()
    found = list(re.finditer(_MONTH_DAY_PARTS + rf"[日号]?\s*(?:到|至|[-—~～])\s*(?:({CALENDAR_NUMBER})月)?({CALENDAR_NUMBER})(?:[日号]|(?=\s*(?:去|出发|玩|旅行|[，,。；;!?！？]|$)))", message))
    if not found:
        # A preceding full date may supply the omitted month, but never history,
        # a model date, or an alternative month. Keep the complete current span.
        short = list(re.finditer(r'(\d{1,2})[日号]\s*(?:到|至|[-—~～])\s*(\d{1,2})[日号]', message))
        if len(short) == 1:
            part = short[0]
            anchors = list(re.finditer(r'(?:(20\d{2})年)?(\d{1,2})月(\d{1,2})[日号]?', message[:part.start()]))
            if len(anchors) == 1 and int(anchors[0][3]) == int(part[1]):
                anchor = anchors[0]
                month = int(anchor[2])
                try:
                    start = date(int(anchor[1] or today.year), month, int(part[1]))
                    end = date(start.year, month, int(part[2]))
                    span = message[anchor.start():part.end()]
                    from app.requirement_language import current_user_evidence_reason
                    if (1 <= (end-start).days+1 <= 14 and not current_user_evidence_reason(message, span)
                        and not re.search(r'不去|取消|未定|不是|[?？]',span)):
                        weekdays = re.findall(r'(?:周|星期)([一二三四五六日天])', message[anchor.end():part.start()])
                        if not weekdays or all("一二三四五六日".index(day.replace('天','日')) == start.weekday() for day in weekdays):
                            return start.isoformat(), (end-start).days+1, span
                except ValueError:
                    pass
        return None
    if len(found) != 1:
        return None
    m = found[0]
    from app.requirement_language import current_user_evidence_reason
    clause = next((c for c in re.split(r'[，,。；;!?！？\n]',message) if m[0] in c),m[0])
    if current_user_evidence_reason(message, m[0]) or scalar_source_question(message, m[0]) or re.search(r'取消|撤销|不去|不是|未定', clause):
        return None
    try:
        start = date.fromisoformat(anchored_date(f"{m[1]+'年' if m[1] else ''}{m[2]}月{m[3]}日", today))
        end = date(start.year, chinese_number(m[4] or m[2]), chinese_number(m[5]))
        days = (end-start).days+1
        return (start.isoformat(), days, m[0]) if 1 <= days <= 14 else None
    except (ValueError, TypeError):
        return None


def literal_destination_update(message):
    """A raw declared journey target, not a place ID or preview authorization."""
    from app.requirement_language import current_user_evidence_reason
    intent_text = re.sub(r'暂时(?:别|不|不要)保存', '', message)
    if re.search(r'[?？]|是否|适合|怎么样|比较|还是|或者|可能|也许|暂时|只(?:问|聊)|先聊', intent_text):
        return None
    patterns = (
        r'(?:预览|规划|安排|生成|制定)(?:一份|一个|完整的?)?\s*([\u4e00-\u9fff]{2,8}?)(?=[零一二两三四五六七八九十\d]+[天日](?:行程|游|旅行)|旅行|旅游|行程)',
        r'(?:^|[，,。；;])\s*去([\u4e00-\u9fff]{2,8}?)(?=玩|待|旅游|旅行)',
        r'(?:目的地(?:改为|改成|是|为|选)|决定去|改去|那就去|就去)\s*([\u4e00-\u9fff]{2,8}?)(?=吧|玩|待|旅游|旅行|[，,。；;]|$)',
        r'(?:从|由)[^，,。；;]{1,25}?去([\u4e00-\u9fff]{2,8}?)(?=玩|待|旅游|旅行|[，,。；;]|$)',
        r'(?:我(?:们)?[^，,。；;]{0,30}?)(?:想|打算|准备)?去([\u4e00-\u9fff]{2,8}?)(?=玩|待|旅游|旅行|[，,。；;]|$)',
    )
    date_range = explicit_date_range(message)
    if date_range:
        patterns += (re.escape(date_range[2]) + r'\s*(?:去|到)([\u4e00-\u9fff]{2,8}?)(?=吧|玩|待|旅游|旅行|[，,。；;]|$)',)
    from app.assistant_capabilities import affirmative_action_source
    matches = [match for pattern in patterns for match in re.finditer(pattern, message)
        if not re.match(r'预览|规划|安排|生成|制定', match[0])
        or affirmative_action_source(message, match[0], r'预览|规划|安排|生成|制定')]
    names = {match[1].removesuffix('市') for match in matches}
    trip = dated_trip_declaration(message)
    if trip:
        names.add(trip[2].removesuffix('市'))
    if len(names) != 1:
        return None
    name = names.pop()
    if (re.fullmatch(rf'{NUMERAL}[天日](?:{NUMERAL}晚)?', name)
        or name in {'完整','一份','一个','本次','这次','当前','全部','全程'}):
        return None
    if re.search(r'博物馆|公园|石窟|景区|景点|古镇|寺庙|广场|街区|园林|海边|酒店|山顶|的|刚才|之前|那个|这个|那家|那处|(?:街|路)$',name):
        return None
    source = trip[0] if trip else next(match[0] for match in matches if match[1].removesuffix('市') == name)
    if current_user_evidence_reason(message,source) or re.search(r'不去|别去|不要去|不想去|取消去', source):
        return None
    return MemoryUpdate(field='city',value=name,source_quote=source,scope='trip')


def literal_conditions(message):
    """Exact date/duration slot answers also work in the existing planning handoff."""
    # A verified single-person declaration does not depend on the selector's
    # optional memory patch or on another clause mentioning a companion.
    from app.requirement_language import current_user_evidence_reason
    solo_updates=[]
    withdrawals=literal_withdrawals(message)
    for clause in re.split(r'[，,。；;!?！？]',message):
        companions = literal_companions(clause)
        if companions is not None and not current_user_evidence_reason(message, clause.strip()):
            solo_updates.append(MemoryUpdate(field='party_size', value=str(companions), source_quote=clause.strip(), scope='trip'))
        if (re.fullmatch(r'(?:这次|这趟)?(?:就|只剩|只|剩下)?我(?:(?:自己|独自|单独)(?:一个人)?|一个人)(?:去|出发|旅行|玩)',clause.strip())
            and not current_user_evidence_reason(message,clause.strip())):
            solo_updates.append(MemoryUpdate(field='party_size',value='1',source_quote=clause.strip(),scope='trip'))
        family = re.search(rf'(?:我们)?(?:一家|全家)\s*({NUMERAL})\s*口', clause)
        if family and not current_user_evidence_reason(message, family[0]):
            from app.travel_language import chinese_number
            count = chinese_number(family[1])
            if 1 <= count <= 100 and not re.search(r'另外|再带|加上|还有|不去|退出',clause):
                solo_updates.append(MemoryUpdate(field='party_size',value=str(count),source_quote=family[0],scope='trip'))
        people = scalar_tokens('party_size', clause)
        if len(people) == 1 and not re.search(r'[?？]|如果|假如|可能|每人|单人|人均|不去|不来|退出', clause):
            from app.travel_language import chinese_number
            count = chinese_number(people[0][1])
            if 1 <= count <= 100 and not current_user_evidence_reason(message,clause.strip()):
                solo_updates.append(MemoryUpdate(field='party_size',value=str(count),source_quote=clause.strip(),scope='trip'))
        from app.travel_language import trip_duration
        count=trip_duration(clause)
        if (count and (re.search(r'候选|行程|安排|规划|游玩|玩|旅行|[天日]游',clause)
            or re.fullmatch(rf'\s*(?:这次|本次|这趟|一共|总共)?\s*{NUMERAL}\s*(?:天|日)\s*',clause))
            and _quoted_scalar('duration_days',str(count),clause,local_today(),message)==count
            and not current_user_evidence_reason(message,clause)
            and not re.search(r'是否|吗|合适|够不够|[?？]',message)):
            solo_updates.append(MemoryUpdate(field='duration_days',value=str(count),source_quote=clause.strip(),scope='trip'))
    if re.search(r"如果|假如|假设|要是|[“”「」\"?？]|是否|吗|几天|合适|介绍|解释|朋友说|听说|他说|她说|取消出发|不出发", message):
        return sorted([*solo_updates,*withdrawals],key=lambda update:message.find(update.source_quote))
    updates = list(solo_updates)
    date_range = explicit_date_range(message)
    if date_range:
        updates.extend([MemoryUpdate(field='start_date', value=date_range[0], source_quote=date_range[2], scope='trip'),
            MemoryUpdate(field='duration_days', value=str(date_range[1]), source_quote=date_range[2], scope='trip')])
    budget=literal_total_budget(message)
    if budget:
        updates.append(budget[1])
    from app.budget_evidence import budget_evidence
    for clause in re.split(r'[，,。；;!?！？\n]',message):
        clause = clause.strip()
        if not clause or current_user_evidence_reason(message,clause):
            continue
        info = budget_evidence(clause)
        if info['status'] == 'confirmed' and info['basis'] == 'trip_total' and info['qualifier'] == 'approximate':
            updates.append(MemoryUpdate(field='requirements',value=clause,source_quote=clause,scope='trip'))
        if info['status'] == 'confirmed' and info['basis'] not in {'trip_total', 'unknown'}:
            updates.extend([MemoryUpdate(field='budget',value=clause,source_quote=clause,scope='trip',
                budget_basis=info['basis'] if info['basis'] in {'per_person','per_day','per_person_per_day','component'} else 'unknown'),
                MemoryUpdate(field='requirements',value=clause,source_quote=clause,scope='trip')])
        elif info['status'] == 'withdrawn':
            updates.append(MemoryUpdate(field='budget', operation='clear', source_quote=clause, scope='trip'))
        elif info['status'] == 'tentative' and info['basis'] == 'trip_total' and re.search(r'预算|元|块|千|百|万',clause):
            updates.append(MemoryUpdate(field='budget',value=clause,source_quote=clause,scope='trip'))
        if re.search(r'(?:不含|不包括|不算|另算|已(?:经)?订好).*(?:酒店|住宿|车票|交通)|(?:酒店|住宿|车票|交通).*(?:另算|已(?:经)?订好)',clause):
            updates.append(MemoryUpdate(field='requirements',value=clause,source_quote=clause,scope='trip'))
        # Preserve literal travel conditions even if the enclosing plan fails
        # its schema. These do not select a venue or grant planning authority.
        if re.search(r'^(?:住(?:在)?|每天|每日|不去|别安排|不要安排|不进|别爬)|膝盖|连续走路|孩子.{0,4}岁|从.{1,12}(?:出发|坐|乘)',clause):
            updates.append(MemoryUpdate(field='requirements',value=clause,source_quote=clause,scope='trip'))
        if info['basis'] == 'trip_total' and re.search(r'预算.{0,8}(?:还没想好|未定|待定|不确定|别定死|不定死)|(?:不设|先不设|不限|暂不定).{0,4}(?:总预算|预算)',clause):
            updates.append(MemoryUpdate(field='budget',operation='clear',source_quote=clause,scope='trip'))
    if re.search(r'预算|元|块|千|百|万',message) and re.search(r'别定死|不定死',message):
        updates.append(MemoryUpdate(field='budget',operation='clear',source_quote=message[:300],scope='trip'))
    city_update = literal_destination_update(message)
    if city_update:
        updates.append(city_update)
    date_update=literal_date_update(message)
    if date_update:
        updates.append(date_update)
    duration = re.search(r"(?:游玩|玩|待|改为|改成|那就)([一二三四五六七八九十两\d]+天)", message)
    if duration:
        updates.append(MemoryUpdate(field="duration_days", value=duration[1], source_quote=duration[0], scope="trip"))
    # High-precision personal declarations must not disappear when the single
    # semantic selector omits a memory patch beside dates/duration. These are
    # literal user data only; apply_memory still checks provenance and scope.
    for clause in re.split(r"[，,。；;!?！？]", message):
        clause = clause.strip()
        if re.search(r"不是不吃辣|不再不吃辣|不用不吃辣|不必不吃辣|不用吃素|不再吃素", clause):
            continue
        match = re.fullmatch(r"(?:我(?:们)?(?:都)?|这次|全程|完全|严格)?\s*(不吃辣|不能吃辣|吃不了辣|吃素|少走路|慢慢逛|别太赶)", clause)
        if match:
            updates.append(MemoryUpdate(field="preferences", operation="add", value=match[1], source_quote=clause,
                                        scope="trip" if re.match(r"这次|全程", clause) else "personal"))
    return sorted([*updates,*withdrawals],key=lambda update:message.find(update.source_quote))


def bound_scalar_withdrawals(memory, message):
    """Resolve revocation against existing facts, never against guessed entities."""
    from app.requirement_language import current_user_evidence_reason
    from app.budget_evidence import NUMBER, money_number
    result = []
    city = memory['slots'].get('city', {}).get('value')
    budget = memory['slots'].get('budget', {}).get('amount_fen')
    for clause in re.split(r'[，,。；;!?！？\n]', message):
        clause = clause.strip()
        if not clause or current_user_evidence_reason(message, clause) or re.search(r'[?？]|是否|要不要', message):
            continue
        if city and re.fullmatch(re.escape(str(city)) + r'(?:市)?(?:这次)?(?:也|就)?不去了?', clause):
            result.append(MemoryUpdate(field='city', operation='clear', source_quote=clause, scope='trip'))
        revoked = re.fullmatch(r'(?:前面|之前|原来)(?:说的|定的|的)(?:预算)?(' + NUMBER + r')(?:元|块)?(?:也)?(?:作废|取消)(?:了)?', clause)
        if revoked and budget and money_number(revoked[1]) * 100 == budget:
            result.append(MemoryUpdate(field='budget', operation='clear', source_quote=clause, scope='trip'))
    return result


def destination_bound_condition(item):
    """Recognize local scope, including lodging clauses saved before scope repair.

    Generic accommodation preferences remain reusable; a concrete location does
    not. This compatibility read avoids rewriting historical conversations.
    """
    if item.get('scope') in {'destination', 'topic'}:
        return True
    quote = item.get('source_quote', '').strip()
    return bool(re.fullmatch(r'住(?:在)?\s*.+(?:附近|周边|旁边|一带)', quote))


def apply_memory(envelope, history, message, message_id, updates=(), *, today=None):
    """Only exact current-user quotes can update persisted conditions.

    A city correction keeps personal conditions, but drops old place focus.
    A new conversation/task resets all local conditions and its prompt history.
    """
    from copy import deepcopy
    memory = deepcopy(server_memory(envelope))
    reset = reset_requested(message) and memory.get("epoch") != str(message_id)
    if reset:
        # A different journey within this chat can reuse explicitly personal
        # preferences. A new conversation/topic or "重新开始" clears everything.
        new_journey = bool(re.match(r"^(?:请|我们|那就|现在|先)?(?:另一次旅行|另一趟旅行|新的旅行|新的一次旅行|新的一趟旅行)", message.strip()))
        # Pre-B selectors labelled temporary trip constraints "personal" too.
        # Those legacy labels cannot acquire new cross-journey persistence.
        personal = {key: [item for item in memory[key] if item.get("scope") == "personal" and item.get("scope_version") == 2] if new_journey else []
                    for key in ("preferences", "requirements")}
        memory = {"version": 1, "epoch": str(message_id), "slots": {}, **personal, "detached_trip": True}
        history = []
        envelope = envelope.model_copy(update={"browsing_city": None, "discussing_place_id": None,
            "discussing_place_ids": [], "discovery_context": None, "requirements": None, "requirement_records": [], "read_trip_id": None,
            "read_draft_id": None, "read_draft_version": None, "action_target": None, "route_request": None})
    original_city = memory["slots"].get("city", {}).get("value") or envelope.browsing_city
    accepted = []
    records = envelope.requirement_records
    from app.requirement_language import current_user_evidence_reason
    # Reuse the same literal departure predicate as removal validation. The
    # event acts only on already-owned trip conditions for that exact subject;
    # it cannot revoke another person's, personal or global preference.
    bound_withdrawals = bound_scalar_withdrawals(memory, message)
    linked=list(bound_withdrawals)
    for clause in re.split(r'[，,。；;!?！？]',message):
        departed=_departed_subjects(clause.strip())
        if not departed or current_user_evidence_reason(message,clause.strip()):
            continue
        for field in ('preferences','requirements'):
            for item in memory[field]:
                if item.get('subject') in departed and item.get('scope')=='trip':
                    linked.append(MemoryUpdate(field=field,operation='remove',value=item['value'],
                        source_quote=clause.strip(),subject=item['subject'],scope='trip'))
    # Known per-person/day/component amounts remain user requirements. They are
    # never silently multiplied or relabelled as the trip-total scalar slot.
    from app.budget_evidence import budget_evidence, budget_scope, budget_withdrawal_matches
    for update in updates:
        if update.field != 'budget' or update.operation in {'clear','remove'}:
            continue
        if current_user_evidence_reason(message,update.source_quote):
            continue
        position = message.find(update.source_quote)
        boundaries = list(re.finditer(r'[，,。；;!?！？\n]',message))
        left = max((m.end() for m in boundaries if m.end() <= position),default=0)
        right = min((m.start() for m in boundaries if m.start() >= position+len(update.source_quote)),default=len(message))
        source = message[left:right].strip()
        info = budget_evidence(source,update.budget_basis)
        if info['status'] == 'confirmed' and info['basis'] in {'per_person','per_day','per_person_per_day','component'}:
            linked.append(MemoryUpdate(field='requirements',value=source,source_quote=source,
                scope=update.scope if update.scope in {'destination','topic'} else 'trip'))
    updates=[*linked,*updates]
    diagnostics = []
    previous_receipt = memory.get('latest_receipt', {})
    receipts = list(previous_receipt.get('updates', [])) if previous_receipt.get('message_id') == str(message_id) else []
    for update in updates:
        quote, value = update.source_quote, update.value.strip()
        receipt = {'field': update.field, 'operation': update.operation, 'value': value,
            'subject': update.subject, 'scope': 'trip' if update.subject else update.scope,
            'source_quote': quote, 'status': 'rejected', 'reason': 'source_or_scope_not_verified'}
        if update.field == 'budget':
            receipt['budget_basis'] = update.budget_basis
        receipts = [r for r in receipts if any(r.get(k) != receipt.get(k) for k in
            ('field', 'operation', 'value', 'subject', 'scope', 'source_quote'))]
        receipts.append(receipt)
        reason = current_user_evidence_reason(message, quote)
        if reason:
            receipt['reason'] = reason
            diagnostics.append({"field": update.field, "reason": reason, "source_quote": quote, "message_id": str(message_id)})
            continue
        prefix = message[:message.find(quote)]
        key, operation = update.field, update.operation
        from app.requirement_language import is_context_only_statement
        if key in {'preferences','requirements'} and operation not in {'remove','clear'} and is_context_only_statement(quote):
            receipt['reason']='workflow_not_travel_condition'
            continue
        if key == 'city' and re.search(r'(?:从|由)\s*'+re.escape(value)+r'(?:市)?\s*(?:出发|启程|坐|乘|去|到|来)', message):
            receipt['reason'] = 'origin_is_not_destination'
            diagnostics.append({'field':key,'reason':'origin_is_not_destination','message_id':str(message_id)})
            continue
        if key == "city" and value in {"哪里", "哪儿", "哪个城市", "什么城市", "某地", "未知", "未定"}:
            continue
        departed_subjects = _departed_subjects(quote)
        subject_withdrawal = bool(update.subject and update.subject in departed_subjects)
        if update.subject in {'我', '本人', '我们', '用户'}:
            continue
        if update.subject and not quote.startswith(update.subject) and operation not in {'remove', 'clear'}:
            continue
        if key in {"preferences", "requirements"} and (operation == "remove" or update.replaces) and not (subject_withdrawal or re.search(r"取消|不再|不看|不要|不喜欢|不想|改|换|可以|现在|清除|撤销|撤掉|忘掉", quote)):
            continue
        normalized = value
        if operation not in {"clear", "remove"}:
            if key == 'budget':
                # Keep the entire containing clause: a short quote cannot hide
                # a per-person/component qualifier elsewhere in that clause.
                # A source quote may span amount and coverage clauses. Expand
                # to whole containing clauses without dropping either qualifier.
                start = message.find(quote)
                separators = list(re.finditer(r'[，,。；;!?！？\n]', message))
                left = max((m.end() for m in separators if m.end() <= start), default=0)
                right = min((m.start() for m in separators if m.start() >= start+len(quote)), default=len(message))
                from app.budget_evidence import budget_evidence
                budget_statement = message[left:right].strip()
                budget_info = budget_evidence(budget_statement, update.budget_basis)
                amount = verified_budget_amount(value, budget_statement, update.budget_basis) if start >= 0 else None
                if amount is None:
                    receipt['observed_budget'] = budget_info
                    receipt['reason'] = ('budget_tentative' if budget_info['status'] == 'tentative' else
                        'budget_question' if budget_info['status'] == 'question' else
                        'budget_non_total' if budget_info['status'] == 'confirmed' and budget_info['basis'] != 'trip_total' else
                        'budget_amount_unverified')
                    if receipt['reason'] == 'budget_tentative' and budget_info['basis'] == 'trip_total':
                        # A current undecided budget invalidates old monetary
                        # constraints beyond this turn, including derived rates.
                        memory['slots'].pop('budget', None)
                        removed = [r for r in memory['requirements'] if r.get('budget_evidence')
                            and r.get('scope') != 'personal'
                            and budget_withdrawal_matches(budget_scope(budget_statement), budget_scope(r['source_quote']))]
                        memory['requirements'] = [r for r in memory['requirements'] if r not in removed]
                        from app.requirements import valid_records, revoke_requirement
                        for prior in removed:
                            for record in valid_records(records):
                                if (record['scope']['kind'] != 'global_preference' and
                                    record['source']['ref'] == prior.get('message_id') and
                                    record['text'].strip() == prior.get('source_quote', '').strip()):
                                    records = revoke_requirement(records, record['id'], source_ref=str(message_id))
                        accepted.append('budget')
                        receipt.update(status='applied', effective_value=None)
                    if receipt['reason'] == 'budget_non_total':
                        if (budget_info['basis'] in {'per_person', 'per_day', 'per_person_per_day'}
                            and not budget_info['day_index'] and literal_total_budget(message) is None):
                            # A standalone whole-journey rate can replace a total.
                            # A component or one-day cap is a different condition.
                            memory['slots'].pop('budget', None)
                        accepted.append('budget')
                        receipt.update(status='applied',reason='retained_non_total_requirement',
                                       effective_value=memory['slots'].get('budget', {}).get('amount_fen'))
                    continue
            elif key in {"duration_days", "party_size", "start_date"}:
                normalized = _quoted_scalar(key, value, quote, today or local_today(), message)
                if normalized is None:
                    diagnostics.append({"field": key, "reason": "unverified_date_value" if key == "start_date" else "unverified_numeric_value", "source_quote": quote, "message_id": str(message_id)})
                    continue
            elif key in {"preferences", "requirements"}:
                # A literal fragment may still erase negation/subject/scope.
                # Only removing a plain first-person declaration prefix is safe.
                safe_literal = value and value in quote and re.fullmatch(r"(?:我(?:们)?(?:一直|都)?|这次)?\s*" + re.escape(value), quote)
                if not safe_literal:
                    normalized = value = quote
                    diagnostics.append({"field": key, "reason": "preserved_literal_condition", "source_quote": quote, "message_id": str(message_id)})
            elif not value or value not in quote:
                diagnostics.append({"field": key, "reason": "value_not_in_source", "source_quote": quote, "message_id": str(message_id)})
                continue
        if key == "city" and operation not in {"clear", "remove"} and re.search(r"不去|别去|不要去|不想去|取消去", re.split(r"[，。；!?！？]", prefix)[-1] + quote):
            continue
        if key=='city' and operation not in {'clear','remove'}:
            from app.companion_state import destination_from_text
            declared=destination_from_text(message,planning_authorized=True)
            if declared and str(normalized).removesuffix('市')!=declared.removesuffix('市'):
                receipt['reason']='city_role_conflicts_with_literal_destination'
                continue
        if operation == "clear" and not re.search(r"取消|撤销|撤掉|不限|不设|清除|忘掉|不再|不要|无需|不用|待定|(?:先|还|也)?不定|未定|没(?:有)?定|没(?:有)?想好|别定死|不定死|不确定", quote) and not any(u.field == key and u.source_quote == quote for u in bound_withdrawals):
            continue
        evidence = {"value": normalized, "source_quote": quote, "message_id": str(message_id),
            "scope": 'trip' if update.subject else update.scope, "scope_version": 2,
            **({'subject': update.subject} if update.subject else {})}
        if key in {'preferences', 'requirements'} and destination_bound_condition(evidence):
            evidence['scope'] = 'destination'
        if key == 'budget' and operation not in {'clear', 'remove'}:
            evidence.update(amount_fen=amount, basis='trip_total', qualifier=budget_info['qualifier'],
                hard_limit=budget_info['hard_limit'])
        if key == 'requirements' and operation not in {'clear','remove'}:
            monetary = budget_evidence(quote)
            if monetary['status'] == 'confirmed':
                evidence['budget_evidence'] = {k:monetary[k] for k in ('amount_fen','basis','qualifier','hard_limit','day_index','component','unit')}
        if key == 'budget' and operation in {'clear','remove'}:
            # Withdraw the matching scoped monetary requirement too, without
            # deleting independent walking, timing or fee-coverage conditions.
            scope = budget_scope(quote)
            scoped = scope['basis'] != 'trip_total'
            removed_budgets = [item for item in memory['requirements'] if item.get('budget_evidence')
                and item.get('scope') != 'personal' and budget_withdrawal_matches(scope, budget_scope(item['source_quote']))]
            memory['requirements'] = [item for item in memory['requirements'] if item not in removed_budgets]
            from app.requirements import valid_records, revoke_requirement
            for item in removed_budgets:
                for record in valid_records(records):
                    if (record['status'] == 'active' and record['source']['ref'] == item.get('message_id')
                        and record['scope']['kind'] != 'global_preference'
                        and record['text'].strip() == item.get('source_quote','').strip()):
                        records = revoke_requirement(records,record['id'],source_ref=str(message_id))
            if scoped:
                from app.budget_evidence import budget_record_key
                withdrawal_key = f"budget:{budget_record_key(scope)}:{scope['day_index'] or 'trip'}"
                memory.setdefault('withdrawn', {})[withdrawal_key] = {
                    'source_quote': quote, 'message_id': str(message_id), 'state': 'withdrawn'}
                receipt.update(status='applied', reason='scoped_budget_withdrawn',
                               effective_value=memory['slots'].get('budget', {}).get('amount_fen'))
                accepted.append('budget')
                continue
        if key in {'preferences', 'requirements'} and operation == 'remove':
            remove = update.replaces or value
            matching = [item for item in memory[key] if item['value'] == remove and
                item.get('scope', 'personal') == ('trip' if update.subject else update.scope) and
                (item.get('subject', '') == update.subject or update.subject and
                 not item.get('subject') and item.get('source_quote', '').startswith(update.subject))]
            if not matching:
                prior_key=key+':'+remove+(':'+update.subject+':trip' if update.subject else '')
                if memory.get('withdrawn',{}).get(prior_key,{}).get('state')=='withdrawn':
                    receipt.update(status='applied',reason='already_withdrawn',effective_value=[i['value'] for i in memory[key]])
                    continue
                receipt['reason'] = 'matching_condition_not_found'
                continue
        withdrawn = memory.setdefault("withdrawn", {})
        withdrawal_key = key + (":" + (update.replaces or value) if key in {"preferences", "requirements"} and operation != "clear" else "")
        if update.subject:
            withdrawal_key += ':' + update.subject + ':trip'
        if operation in {"clear", "remove"}:
            withdrawn[withdrawal_key] = {"source_quote": quote, "message_id": str(message_id), "state": "unknown" if key not in {"preferences", "requirements"} else "withdrawn"}
        else:
            if key not in {'preferences','requirements'}:
                withdrawn.pop(key, None)
            withdrawn.pop(key + ":" + value, None)
            if update.replaces:
                withdrawn[key + ":" + update.replaces] = {"source_quote": quote, "message_id": str(message_id), "state": "superseded"}
        if key in {"preferences", "requirements"}:
            items = memory[key]
            removed_items = [item for item in items if (
                item.get('subject', '') == update.subject
                and item.get('scope', 'personal') == evidence['scope'])] if operation == 'clear' else (
                matching if operation == 'remove' else [item for item in items if update.replaces
                    and item['value'] == update.replaces and item.get('subject', '') == update.subject
                    and item.get('scope', 'personal') == evidence['scope']])
            if operation in {'clear','remove'}:
                removed=[{k:item.get(k) for k in ('value','source_quote','subject','scope')} for item in removed_items]
                withdrawn[withdrawal_key].update(subject=update.subject,scope=evidence['scope'],removed_conditions=removed)
                receipt['removed_conditions']=deepcopy(removed)
            # Both stores already contain provenance. Revoke only atoms from
            # the same source message and exact condition clause, never other
            # clauses sharing that message or a durable/global requirement.
            from app.requirements import valid_records, revoke_requirement
            for prior in removed_items:
                for record in valid_records(records):
                    if (record['status'] == 'active' and record['source']['ref'] == prior.get('message_id')
                        and record['scope']['kind'] != 'global_preference'
                        and record['text'].strip() == prior.get('source_quote', '').strip()
                        and (not update.subject or record['text'].startswith(update.subject))):
                        records = revoke_requirement(records, record['id'], source_ref=str(message_id))
            if operation == "clear":
                items = [item for item in items if not (
                    item.get('subject', '') == update.subject and
                    item.get('scope', 'personal') == ('trip' if update.subject else update.scope))]
            else:
                remove = update.replaces or (value if operation == "remove" else "")
                items = [item for item in items if item["value"] not in {remove, value}
                         or (item not in matching if operation == 'remove' else
                             item.get('subject', '') != update.subject or item.get('scope', 'personal') != evidence['scope'])]
                if operation != "remove":
                    if evidence.get('budget_evidence'):
                        items = [item for item in items if not (item.get('budget_evidence')
                            and item.get('scope') == evidence['scope'] and item.get('subject', '') == update.subject
                            and budget_scope(item['source_quote']) == budget_scope(quote))]
                    items.append(evidence)
            memory[key] = items[-20:]
        elif operation in {"clear", "remove"}:
            memory["slots"].pop(key, None)
        else:
            memory["slots"][key] = evidence
        accepted.append(key)
        receipt.update(status='applied', reason='validated', effective_value=normalized if key not in {'preferences', 'requirements'} else
            [i['value'] for i in memory[key]])
    city = memory["slots"].get("city", {}).get("value")
    # Latest-turn validation metadata is data, never an effective condition.
    memory["diagnostics"] = diagnostics[-20:]
    memory["withdrawn"] = dict(list(memory.get("withdrawn", {}).items())[-40:])
    changes = {"conversation_memory": memory, "requirement_records": records}
    # Scalar withdrawal must reach the older typed projection as well. It never
    # edits a saved Trip; these are only the current conversation's conditions.
    budget_owned = 'budget' in accepted or 'budget' in memory['slots'] or any(
        item.get('budget_evidence') for item in memory['requirements']) or any(
        key == 'budget' or key.startswith('budget:') for key in memory['withdrawn'])
    if budget_owned or 'party_size' in accepted:
        from app.assistant_context import TaskRequirements
        changes["requirements"] = (envelope.requirements or TaskRequirements()).model_copy(update={
            **({"budget_fen": memory['slots'].get('budget', {}).get('amount_fen')} if budget_owned else {}),
            **({"party_size": memory['slots'].get('party_size', {}).get('value')} if 'party_size' in accepted else {})})
    if city:
        changes["browsing_city"] = city
    cleared_city = "city" in accepted and not city
    if cleared_city or (city and original_city and city.removesuffix("市") != original_city.removesuffix("市")):
        # Old recommendation IDs, POI focus and local constraints cannot cross cities.
        history = []
        memory["epoch"] = str(message_id)
        memory["detached_trip"] = True
        for key in ("preferences", "requirements"):
            memory[key] = [r for r in memory[key] if
                r.get('message_id') == str(message_id) or not destination_bound_condition(r)]
        memory["slots"] = {key: item for key, item in memory["slots"].items()
                           if key == "city" or item.get("scope", "personal") not in {"destination", "topic"}}
        # Keep durable and city-independent topic records. Scoped Draft/Trip
        # records remain attached to their own owners, never the new journey.
        from app.requirements import valid_records
        records = [record for record in valid_records(records) if
            record['scope']['kind'] == 'global_preference' or
            (record['scope']['kind'] == 'topic' and
             not record['scope'].get('draft_id') and not record['scope'].get('trip_id') and
             (not record['scope'].get('city') or city and
              record['scope']['city'].removesuffix('市') == city.removesuffix('市')) and
             (record['source']['ref'] == str(message_id) or
              not destination_bound_condition({'source_quote': record['text']})))]
        changes.update(discussing_place_id=None, discussing_place_ids=[], discovery_context=None,
            requirement_records=records, requirements=None, read_trip_id=None, read_draft_id=None, read_draft_version=None,
            action_target=None, route_request=None)
        if cleared_city:
            changes["browsing_city"] = None
    memory['latest_receipt'] = {'version': 1, 'message_id': str(message_id), 'updates': receipts[-32:],
        'effective_slots': deepcopy(memory['slots']), 'effective_preferences': deepcopy(memory['preferences']),
        'effective_requirements': deepcopy(memory['requirements'])}
    return envelope.model_copy(update=changes), history, accepted


def _departed_subjects(quote):
    departure=re.fullmatch(r'(.+?)(?:这次)?(?:都|也)?(?:不去了|不来了|不同行了?|退出了?|不参加(?:这次)?(?:旅行|行程)了?)[。！!\s]*',quote)
    return re.split(r'和|与|及|、',departure[1]) if departure else []


def memory_prompt(envelope):
    memory = server_memory(envelope)
    from app.budget_evidence import derived_trip_budget
    withdrawn = dict(memory.get('withdrawn', {}))
    if 'budget' not in withdrawn and not memory['slots'].get('budget') and not any(
        item.get('budget_evidence') for item in memory['requirements']
    ):
        last = next((value for key, value in reversed(list(withdrawn.items())) if key.startswith('budget:')), None)
        if last:
            withdrawn['budget'] = last
    return {"slots": memory["slots"], "preferences": memory["preferences"], "requirements": memory["requirements"],
            "derived_budget": derived_trip_budget(memory),
            "saved_preferences": saved_preference_projection(envelope),
            "pending_generation": ({k:v for k,v in memory["pending_generation"].items() if k != "place_question"}
                                   if memory.get("pending_generation") else None),
            "last_execution": memory.get("last_execution"),
            "withdrawn": withdrawn, "diagnostics": memory.get("diagnostics", [])}


def saved_preference_projection(envelope):
    """Soft defaults with separate provenance, never current-user quotes."""
    from copy import deepcopy
    saved = getattr(envelope, "_saved_preferences", {}) or {}
    values = {key: deepcopy(saved.get(key) or []) for key in ("interests", "preferred_categories")}
    memory = server_memory(envelope)
    explicit = bool(memory["preferences"] or memory["requirements"] or
        envelope.requirements and envelope.requirements.preferences)
    present = bool(values["interests"] or values["preferred_categories"])
    status = "overridden" if present and explicit else "available" if present else "empty"
    return {"source": "explicit_preferences_page", "status": status, "saved_values": values,
        "effective_values": values if status == "available" else {"interests": [], "preferred_categories": []},
        "semantics": "read_only_soft_defaults_current_explicit_conditions_override_not_user_source_quote_or_write_authority"}


def companion_context_projection(envelope):
    """A detached per-call copy, separate from the normal saved/wire context.

    The existing Companion graph reads preferences from this specific runtime
    memory shape. Extra entries have an explicit page source and no user quote.
    Nothing is inserted into the actual conversational memory or Trip.
    """
    from copy import deepcopy
    data = envelope.model_dump(mode="json")
    conditions = memory_prompt(envelope)
    saved = conditions["saved_preferences"]
    data["saved_preferences"] = deepcopy(saved)
    memory = deepcopy(server_memory(envelope))
    labels = {"attraction": "景点", "food": "餐饮", "lodging": "住宿"}
    if saved["status"] == "available":
        values = saved["effective_values"]
        text = (["偏好页保存的软兴趣：" + "、".join(values["interests"])] if values["interests"] else [])
        if values["preferred_categories"]:
            text.append("偏好页保存的软类别偏好：" + "、".join(labels[v] for v in values["preferred_categories"]))
        memory["preferences"] = [*memory["preferences"], *[{"value": value + "；本次明确条件优先，仅供建议参考",
            "message_id": "explicit_preferences_page", "source": "explicit_preferences_page", "scope": "conversation"} for value in text]]
    data["conversation_memory"] = memory
    return data


def attach_saved_preference_usage(bundle, envelope):
    """Availability is not use. Only exact returned-place matches get prose."""
    saved = saved_preference_projection(envelope)
    matches = []
    if saved["status"] == "available":
        values = saved["effective_values"]
        for card in bundle.get("place_cards") or []:
            if card.get("role") != "recommendation":
                continue
            place = card.get("place") or {}
            name = place.get("name") or ""
            # The real provider place name/category are the matching evidence;
            # generated recommendation prose is not evidence of personalization.
            interests = [term for term in values["interests"] if term.casefold() in name.casefold()]
            categories = [v for v in values["preferred_categories"] if place.get("category") == v]
            if interests or categories:
                matches.append({"place_id": place.get("place_id"), "name": name,
                    "interests": interests, "preferred_categories": categories,
                    "basis": "returned_place_name_or_exact_category"})
    receipt = {"source": saved["source"], "status": "matched" if matches else saved["status"],
        "available_values": saved["effective_values"], "matches": matches,
        "semantics": "output_match_not_proof_of_model_reasoning_or_venue_suitability"}
    bundle.setdefault("read_tools", {})["saved_preferences_usage"] = receipt
    if matches:
        labels = {"attraction": "景点", "food": "餐饮", "lodging": "住宿"}
        explanations = []
        for item in matches[:3]:
            parts = (["名称匹配兴趣“" + "、".join(item["interests"]) + "”"] if item["interests"] else [])
            if item["preferred_categories"]:
                parts.append("类别匹配“" + "、".join(labels[v] for v in item["preferred_categories"]) + "”")
            explanations.append(item["name"] + "的" + "，".join(parts))
        bundle["assistant"] = bundle.get("assistant", "").rstrip() + "\n\n与你在偏好页保存的条件相匹配：" + "；".join(explanations) + "。"


def recall_conditions(envelope):
    """Render current server-owned conditions without semantic compression.

    Browsing context, history, rejected proposals and external places provide no
    additional confirmed condition. The approved semantic decision selects when
    this renderer is used; it never classifies the question or calls a model.
    """
    memory = server_memory(envelope)
    slots, withdrawn = memory["slots"], memory.get("withdrawn", {})
    lines = []
    for key, label, unit in (("city", "目的地", ""), ("start_date", "出发日期", ""),
                            ("duration_days", "游玩天数", "天"), ("party_size", "同行人数", "人"),
                            ("budget", "预算", "")):
        value = slots.get(key, {}).get("value")
        if value is not None and value != "":
            rendered = str(value) + (unit if isinstance(value, int) and not isinstance(value, bool) else "")
        elif key == "budget" and any(item.get('budget_evidence') for item in memory['requirements']):
            rendered = '；'.join(dict.fromkeys(item['source_quote'] for item in memory['requirements']
                if item.get('budget_evidence'))) + '（分项或按人/日条件，不是已声明的旅行总额）'
        elif key in withdrawn or key == 'budget' and any(name.startswith('budget:') for name in withdrawn):
            rendered = "待定" if key == "start_date" else "已撤销"
        else:
            rendered = "未确定"
        lines.append(label + "：" + rendered)
    for key, label in (("preferences", "偏好"), ("requirements", "要求")):
        literal = [item.get("source_quote") or item.get("value") for item in memory[key]]
        literal = [value for value in literal if isinstance(value, str) and value]
        removed = any(k == key or k.startswith(key + ':') for k in withdrawn)
        lines.append(label + "：" + ("；".join(literal) if literal else "已撤销" if removed else "未确定"))
    for key,record in withdrawn.items():
        if not key.startswith(('preferences','requirements')) or record.get('state')!='withdrawn':
            continue
        for item in record.get('removed_conditions',[]):
            text=item.get('source_quote') or item.get('value')
            active_key='preferences' if key.startswith('preferences') else 'requirements'
            active=any(current.get('value')==item.get('value') and (current.get('subject') or '')==(item.get('subject') or '')
                and (current.get('scope') or 'personal')==(item.get('scope') or 'personal') for current in memory[active_key])
            if text and not active:
                lines.append('已撤销条件：'+text+'（依据：'+record['source_quote']+'）')
    rejected = [r for r in memory.get('latest_receipt', {}).get('updates', []) if r['status'] == 'rejected']
    if rejected:
        lines.append('本次未应用：'+'；'.join(dict.fromkeys(r['field']+'（'+r['reason']+'）' for r in rejected))+'，以上为实际保留值。')
    saved = saved_preference_projection(envelope)
    values = saved["saved_values"]
    if values["interests"] or values["preferred_categories"]:
        labels = {"attraction": "景点", "food": "餐饮", "lodging": "住宿"}
        text = [*values["interests"], *[labels[v] for v in values["preferred_categories"]]]
        lines.append("偏好页已保存的软偏好：" + "、".join(text) +
            ("（本次明确条件优先，当前未用于默认推荐）" if saved["status"] == "overridden" else "（仅供建议参考）"))
    return "这次聊天当前的有效条件：\n" + "\n".join(lines)


def bootstrap_memory(envelope, history):
    """Conservative upgrade of older server messages, never assistant assertions.

    Old relative dates without their observation time stay unresolved instead of
    silently moving the user's departure to tomorrow again after deployment.
    """
    if envelope.conversation_memory.get("version") == 1:
        return envelope
    for turn in history:
        text = turn.get("user", "")
        if re.search(r"如果|假如|假设|要是|[“”「」\"]", text):
            continue
        updates = []
        if re.search(r"(?:我|我们|这次).{0,5}(?:去|到)", text):
            from app.companion_information import explicit_destination
            city = explicit_destination(text)
            if city and city in text:
                updates.append(MemoryUpdate(field="city", value=city, source_quote=text[:300]))
        absolute = re.search(r"20\d{2}-\d{2}-\d{2}", text)
        if absolute and re.search(r"出发|去|开始", text):
            updates.append(MemoryUpdate(field="start_date", value=absolute[0], source_quote=text[:300]))
        duration = re.search(r"(?:玩|游玩|待|改成|改为|那就)([一二三四五六七八九十两\d]+天)", text)
        if duration and not re.search(r"几天|合适|够吗|是否", text):
            updates.append(MemoryUpdate(field="duration_days", value=duration[1], source_quote=duration[0]))
        for clause in re.split(r"[，。；!?！？]", text):
            if re.search(r"我(?:们)?(?:不?喜欢|偏好)|不吃辣|吃素|少走路|慢慢逛", clause):
                literal = clause.strip()[:240]
                if literal:
                    updates.append(MemoryUpdate(field="preferences", operation="add", value=literal, source_quote=literal))
        # Historical messages have no verified scope evidence. Keep recovered
        # conditions useful within this journey without upgrading them into
        # durable personal preferences under the new selector contract.
        updates = [update.model_copy(update={"scope": "trip"}) for update in updates]
        envelope, _, _ = apply_memory(envelope, [], text, turn.get("id", "legacy"), updates)
    return envelope


def condition_ack(envelope, message, changed):
    receipt = server_memory(envelope).get('latest_receipt', {})
    rejected = [r for r in receipt.get('updates', []) if r['status'] == 'rejected']
    if (not changed and not rejected) or re.search(r"[?？]|吗|什么|哪些|如何|怎样|怎么|介绍|了解|想知道|聊|推荐|区别|解释|查询|搜索|看看|说说|建议|是否|能不能|列出|罗列|景点|攻略|展开|详细|告诉|给我|帮我", message):
        return None
    memory = server_memory(envelope)
    names = {"city": "目的地", "start_date": "出发日期", "duration_days": "游玩天数", "party_size": "同行人数", "budget": "预算", "images": "配图偏好"}
    parts = []
    for key in dict.fromkeys(changed):
        if key in {"preferences", "requirements"}:
            values = "、".join(i["value"] for i in memory[key])
            parts.append(("偏好" if key == "preferences" else "要求") + ("：" + values if values else "已清除"))
        else:
            value = memory["slots"].get(key, {}).get("value")
            unit={'party_size':'人','duration_days':'天'}.get(key,'') if type(value)==int else ''
            parts.append(names[key] + ("：" + str(value)+unit if value is not None else "已清除"))
    removed=[item for update in receipt.get('updates',[]) if update['status']=='applied'
        for item in update.get('removed_conditions',[])]
    if removed:
        parts.extend('已撤销：'+str(item.get('source_quote') or item['value']) for item in removed)
        personal=[item.get('source_quote') or item['value'] for item in memory['preferences'] if not item.get('subject')]
        if personal:
            parts.append('仍生效的偏好：'+'、'.join(personal))
    failed = '；'.join(dict.fromkeys(r['field'] for r in rejected))
    return ('已更新这次聊天的条件：' + '；'.join(parts) + '。' if parts else '') + (
        '未应用的字段：' + failed + '，原有值保留，请明确说明对应条件。' if failed else '')


def recover_origin_destination(envelope, history):
    """Correct only a provably origin-authored legacy destination, using user evidence."""
    from copy import deepcopy
    memory = deepcopy(envelope.conversation_memory)
    current = memory.get('slots', {}).get('city', {})
    source = next((m for m in history if str(m.get('id')) == current.get('message_id')), None)
    city = str(current.get('value', ''))
    if not city or not source or not re.search(r'(?:从|由)\s*'+re.escape(city)+r'(?:市)?\s*出发', source.get('user','')):
        return envelope
    # An explicit destination clause in the same utterance is not an origin bug.
    if re.search(r'(?:目的地.{0,4}|改去|去往|到达)'+re.escape(city), source['user']):
        return envelope
    earlier = history[:history.index(source)]
    for turn in reversed(earlier):
        prior = turn.get('context', {}).get('conversation_memory', {}).get('slots', {}).get('city')
        if not prior or prior.get('value') == city:
            continue
        origin = next((m for m in earlier if str(m.get('id')) == prior.get('message_id')), None)
        if not origin or not prior.get('source_quote') or prior['source_quote'] not in origin.get('user',''):
            continue
        from app.requirement_language import current_user_evidence_reason
        if current_user_evidence_reason(origin['user'], prior['source_quote']):
            continue
        memory['slots']['city'] = deepcopy(prior)
        memory.setdefault('diagnostics', []).append({'field':'city','reason':'legacy_origin_destination_recovered',
            'message_id':current.get('message_id')})
        return envelope.model_copy(update={'conversation_memory':memory,'browsing_city':prior['value']})
    return envelope
