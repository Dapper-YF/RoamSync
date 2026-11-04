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
    if UNCERTAIN.search(quote):
        return {'status': 'tentative', 'source_quote': quote}
    if FOREIGN.search(quote):
        return {'status': 'unsupported_currency', 'source_quote': quote}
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
        return {'status': 'ambiguous_amount', 'source_quote': quote}
    per_person = bool(re.search(r'每(?:个)?人|人均|单人|一人(?:预算|每天|每日)', quote))
    per_day = bool(re.search(r'每天|每日|每晚', quote))
    component = bool(re.search(r'(?:住宿|交通|餐饮|酒店|门票)预算', quote))
    if per_person or per_day:
        basis = 'per_person_per_day' if per_person and per_day else 'per_person' if per_person else 'per_day'
    elif component:
        basis = 'component'
    elif MONEY_CONTEXT.search(quote) or basis_hint == 'trip_total':
        basis = 'trip_total'
    else:
        basis = 'unknown'
    if re.search(r'或者|还是|\d(?:元)?(?:或|到|至|[-~～])|[一二两三四五六七八九十百千万](?:元)?(?:或|到|至)', quote):
        return {'status': 'ambiguous_amount', 'source_quote': quote, 'basis': basis}
    if re.search(r'[?？]|够(?:不够|吗)|是否|行不行', quote):
        return {'status': 'question', 'source_quote': quote, 'basis': basis}
    amount, literal = candidates[0]
    qualifier = ('ceiling' if re.search(r'以内|以下|最多|上限|不超过|不能超过|不要超过|别超过|封顶', quote)
                 else 'approximate' if re.search(r'左右|上下|大约|大概|约', quote) else 'stated')
    return {'status': 'confirmed', 'amount_fen': amount, 'basis': basis, 'literal_amount': literal,
            'qualifier': qualifier, 'hard_limit': qualifier == 'ceiling', 'source_quote': quote}
