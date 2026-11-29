"""Literal money evidence, independent of model output and mutation authority.

The parser normalizes amounts actually present in a user clause. It never adds
people/day amounts, converts currencies, or turns tentative prices into caps.
"""
import re
from decimal import Decimal, InvalidOperation

NUMBER = r'[零〇一二两三四五六七八九十百千万\d]+(?:[.点][零〇一二两三四五六七八九\d]+)?(?:万|千|百)?'
NUMBERS = re.compile(NUMBER)
UNCERTAIN = re.compile(r'可能|也许|或许|暂(?:时)?(?:先)?(?:别|不)(?:定死|确定|定)|还没(?:有)?(?:想好|定|确定)|尚未确定|预算(?:未定|待定|不确定)')
MONEY_CONTEXT = re.compile(r'预算|限额|上限|花费|支出|花|控制在|一共|总共|总计|合计|合起来|加起来|(?:人|口|位)共|最多|以内|不超过|封顶')
FOREIGN = re.compile(r'美元|美金|港币|港元|日元|欧元|英镑|韩元|USD|EUR|HKD|JPY|GBP|[$€£]', re.I)

COMPONENTS = {
    'lodging': r'住宿|酒店|房费',
    'transport': r'交通|车费|机票|车票',
    'tickets': r'门票',
    'food': r'餐饮|伙食费?|餐费|饭钱',
    'breakfast': r'早餐|早饭', 'lunch': r'午餐|午饭', 'dinner': r'晚餐|晚饭',
    'meal': r'单餐|每餐|(?:每|一)顿饭?',
}


def budget_scope(quote):
    """Classify the scope independently of amount, including withdrawals."""
    from app.travel_language import chinese_number
    # Coverage prose can mention a component without making it the subject of
    # the budget, e.g. “总预算2000元，包括住宿费用”.
    quote = re.split(r'其中|不包括|包括|不包含|包含|不含', quote, maxsplit=1)[0] or quote
    day = re.search(r'第([一二两三四五六七八九十\d]+)天', quote)
    person = bool(re.search(r'每(?:个)?人|人均|单人|一人(?:预算|每天|每日)', quote))
    # A travel window in a compound reminder is not the unit of its money:
    # “每天9点到17点、两人2000元总预算” retains the trip-total amount.
    money_scope = re.sub(r'(?:每天|每日)(?:游玩|游览|活动)?(?:时间)?\s*(?:早上|上午|下午|中午|晚上)?[零一二两三四五六七八九十\d]{1,3}(?:点|时|:[0-5]\d)', '', quote)
    daily = bool(re.search(r'每天|每日|每晚', money_scope))
    suffix = rf'(?:方面|部分)?(?:的)?(?:预算|费用|花费|人均|每人|每天|每日|每晚|一晚|最多|不超过|控制在|{NUMBER}(?=元|块|人民币|以内|封顶|$))'
    component = next((key for key, terms in COMPONENTS.items() if re.search(rf'(?:{terms}){suffix}', quote)), None)
    unit = 'per_person_per_day' if person and daily else 'per_person' if person else 'per_day' if daily else 'total'
    basis = 'component' if component else unit if unit != 'total' else 'day_total' if day else 'trip_total'
    return {'basis': basis, 'day_index': chinese_number(day[1]) if day else None, 'component': component, 'unit': unit}


def budget_record_key(scope):
    component = f"budget_component:{scope['component']}"
    if scope['unit'] != 'total':
        component += ':' + scope['unit']
    return {'trip_total': 'budget_fen', 'day_total': 'budget_fen', 'per_day': 'daily_budget_fen',
            'component': component}.get(scope['basis'], f"budget_rate:{scope['basis']}")


def budget_withdrawal_matches(withdrawal, target):
    """A generic component withdrawal covers its units at the stated day scope."""
    if withdrawal['basis'] == 'trip_total':
        return target['component'] is None and target['day_index'] is None
    if withdrawal['basis'] == 'component' and withdrawal['unit'] == 'total':
        return (withdrawal['component'], withdrawal['day_index']) == (target['component'], target['day_index'])
    return withdrawal == target


def derived_trip_budget(memory):
    """Read-only arithmetic projection of effective facts, never a quoted total.

    Unknown coverage, competing rates or missing factors cannot establish a
    total. Recompute on every read so changing/withdrawing factors invalidates
    the projection without maintaining another writable memory slot.
    """
    slots = memory.get('slots', {})
    if any(r.get('field') == 'budget' and r.get('reason') in
           {'budget_tentative', 'budget_amount_unverified'}
           for r in memory.get('latest_receipt', {}).get('updates', [])):
        return None
    if slots.get('budget'):
        return None  # An explicit total owns its own semantics.
    requirements = memory.get('requirements', [])
    if any(re.search(r'不含|不包括|不算|另算|住宿预算|交通预算|门票预算', r.get('source_quote', '')) for r in requirements):
        return None
    rates = {}
    for requirement in requirements:
        quote = requirement.get('source_quote', '')
        evidence = requirement.get('budget_evidence')
        if not evidence:
            continue
        observed = budget_evidence(quote)
        if observed.get('status') != 'confirmed' or observed.get('qualifier') == 'approximate':
            return None
        if observed.get('basis') not in {'per_person', 'per_day', 'per_person_per_day'} or observed.get('day_index'):
            return None
        rates[(observed['basis'], observed['amount_fen'])] = (requirement, observed)
    if len(rates) != 1:
        return None
    requirement, rate = next(iter(rates.values()))
    factors = {}
    for key, needed in [('party_size', 'person' in rate['basis']), ('duration_days', 'day' in rate['basis'])]:
        if not needed:
            continue
        fact = slots.get(key, {})
        value = fact.get('value')
        if type(value) is not int or value <= 0 or not fact.get('source_quote'):
            return None
        factors[key] = {k: fact.get(k) for k in ('value', 'source_quote', 'message_id')}
    amount = rate['amount_fen']
    for fact in factors.values():
        amount *= fact['value']
    if not 0 < amount <= 100_000_000:
        return None
    return {'amount_fen': amount, 'basis': 'trip_total', 'origin': 'derived',
            'qualifier': rate['qualifier'], 'hard_limit': rate['hard_limit'],
            'rate': {k: rate[k] for k in ('amount_fen', 'basis', 'source_quote')},
            'rate_message_id': requirement.get('message_id'), 'factors': factors}


def money_number(text):
    """Return a positive CNY number; support ordinary Chinese/mixed shorthand.

    一千五/1千5 mean 1500; explicit zero (一千零五) keeps the ones place.
    Explicit following units (一千五十) keep their stated positional meaning.
    """
    text = text.replace('两', '二').replace('〇', '零')
    digits = dict(zip('零一二三四五六七八九', '0123456789'))
    try:
        if re.fullmatch(r'\d+(?:\.\d+)?', text):
            return Decimal(text)
        scaled = re.fullmatch(r'(\d+(?:\.\d+)?)(万|千|百)', text)
        if scaled:
            return Decimal(scaled[1]) * {'万': 10000, '千': 1000, '百': 100}[scaled[2]]
        if '点' in text:
            whole, fraction = text.split('点')
            if not fraction or any(c not in digits and not c.isdigit() for c in fraction):
                return None
            integer = money_number(whole)
            return integer + Decimal('0.' + ''.join(digits.get(c, c) for c in fraction)) if integer is not None else None
        if not re.fullmatch(r'[零一二三四五六七八九十百千万\d]+', text):
            return None
        # Decimal coefficient with a large unit, e.g. 1.5万, is handled above.
        total = section = 0
        pending = ''
        last_unit = 1
        zero_after_unit = False
        for char in text:
            if char in digits or char.isdigit():
                pending += digits.get(char, char)
                zero_after_unit |= char == '零'
                continue
            unit = {'十': 10, '百': 100, '千': 1000, '万': 10000}[char]
            count = int(pending) if pending else 1
            if unit == 10000:
                total += (section + count if pending else section or 1) * unit
                section = 0
            else:
                section += count * unit
            pending = ''
            last_unit = unit
            zero_after_unit = False
        if pending:
            tail = int(pending)
            # Omitted trailing unit is unambiguous for a single nonzero digit.
            if last_unit >= 100 and len(pending) == 1 and not zero_after_unit:
                tail *= last_unit // 10
            section += tail
        return Decimal(total + section)
    except (InvalidOperation, ValueError):
        return None


def budget_evidence(quote, basis_hint=None):
    """Describe one monetary statement; no source/authorization is granted here."""
    # Negating the declaration is different from a negative upper bound such
    # as "预算不要超过700元". Neither a model hint nor a number grants authority.
    scope = budget_scope(quote)
    from app.requirement_language import clause_polarity
    if clause_polarity(quote) == 'historical_reference' or re.search(r'(?:别|不要|不必|不用|无需|不再|不)(?:再)?(?:取消|撤销|撤掉|清除)', quote):
        return {'status': 'reference', 'source_quote': quote, **scope}
    prefix = r'^\s*(?:我(?:们)?|请(?:帮我)?|先|现在|这次|暂时|还|但|不过)*\s*'
    if re.search(prefix + r'(?:取消|撤销|撤掉|清除|不要|不用|无需|不必|别|不再|不)(?:设置|设定|设|定|采用)?(?:总|旅行|行程)?预算', quote) or (
        scope['basis'] != 'trip_total' and re.search(prefix + r'(?:取消|撤销|撤掉|清除).{1,24}预算', quote)
    ) or re.search(r'预算(?:先)?(?:不限|不设)(?:了|吧)?$', quote):
        return {'status': 'withdrawn', 'source_quote': quote, **scope}
    if UNCERTAIN.search(quote):
        return {'status': 'tentative', 'source_quote': quote, **scope}
    if FOREIGN.search(quote):
        return {'status': 'unsupported_currency', 'source_quote': quote, **scope}
    candidates = []
    for token in NUMBERS.finditer(quote):
        before, after = quote[:token.start()], quote[token.end():]
        if re.match(r'共|起|家|样|定|般|些', after):
            continue  # 一共/一家/一起 are grammatical words, not money.
        if re.match(r'\s*(?:个|人|位|口|天|日|月|年|号|岁|点|分钟|小时|处|座|场|段|公里|米|步|站|条|瓶|份|顿|杯|次|张)', after):
            continue
        currency = bool(re.match(r'\s*(?:元|块(?:钱)?|人民币)', after))
        bounded = bool(re.match(r'\s*(?:以内|左右|上下|以下|封顶)', after))
        role = bool(re.search(r'(?:预算|限额|上限|总共|一共|合计|总计|合起来|加起来|控制在|最多|花|花费|支出|每人|人均|每天|每日)\s*(?:为|是|约|大约|大概|人民币|共计|一共|合计|共|不超过|不能超过|不要超过|别超过|最多)?\s*$', before))
        if currency or bounded or role:
            amount = money_number(token[0])
            literal = token[0]
            cents = re.match(r'元([零一二两三四五六七八九\d])角(?:([零一二两三四五六七八九\d])分)?',after)
            if amount is not None and cents:
                amount += money_number(cents[1]) / 10
                if cents[2]:
                    amount += money_number(cents[2]) / 100
                literal += cents[0]
            if amount is not None and 0 < amount <= 1_000_000 and amount * 100 == int(amount * 100):
                candidates.append((int(amount * 100), literal))
    if len(candidates) != 1:
        return {'status': 'ambiguous_amount', 'source_quote': quote, **scope}
    if scope['basis'] == 'trip_total' and not (MONEY_CONTEXT.search(quote) or basis_hint == 'trip_total'):
        scope['basis'] = 'unknown'
    if re.search(r'或者|还是|\d(?:元)?(?:或|到|至|[-~～])|[一二两三四五六七八九十百千万](?:元)?(?:或|到|至)', quote):
        return {'status': 'ambiguous_amount', 'source_quote': quote, **scope}
    if re.search(r'[?？]|够(?:不够|吗)|是否|行不行', quote):
        return {'status': 'question', 'source_quote': quote, **scope}
    amount, literal = candidates[0]
    qualifier = ('ceiling' if re.search(r'以内|以下|最多|上限|不超过|不能超过|不要超过|别超过|封顶', quote)
                 else 'approximate' if re.search(r'左右|上下|大约|大概|约', quote) else 'stated')
    return {'status': 'confirmed', 'amount_fen': amount, **scope, 'literal_amount': literal,
            'qualifier': qualifier, 'hard_limit': qualifier == 'ceiling', 'source_quote': quote}
