"""Literal affirmative edit clauses bound changes to their requested scope."""
import re

from app.requirement_language import current_user_evidence_reason, term_is_negated


def current_action(message, clause, start):
    if current_user_evidence_reason(message, clause):
        return False
    if re.search(r'只(?:是)?(?:问问|了解|聊聊)|先聊',clause):
        return False
    # A-not-A questions request an action: the internal “不能” in “能不能”
    # is not a refusal. Mask only that complete construction, preserving offsets
    # and every independent negation (e.g. “能不能不要删除”). Provenance still
    # uses the original text above, so quotes/hypotheses gain no edit authority.
    polarity_clause = re.sub(r'能不能|可不可以', lambda match: ' ' * len(match.group()), clause)
    if term_is_negated(polarity_clause, start):
        return False
    return not re.search(r'(?:别|不准|不许|不是|并非|不希望|不打算|不准备)[^，,；;。\n]{0,12}$', polarity_clause[:start])


def clauses(message):
    return [part.strip() for part in re.split(r'[，,。；;!?！？\n]+', message) if part.strip()]


def explicit_item_withdrawn(name, message):
    name = re.escape(name.removesuffix('景区'))
    pattern = (r'(?:不去|去掉|删除|删掉)' + name + r'(?:景区)?(?:了|吧|$)'
        r'|(?:把)?' + name + r'(?:景区)?(?:换成|换回|替换为)')
    return any(current_action(message, clause, match.start())
        for clause in clauses(message) for match in re.finditer(pattern, clause))


def editable_days(message, available):
    """Preservation mentions never expand the affirmative edit-day set."""
    numerals = {'一':1, '二':2, '两':2, '三':3, '四':4, '五':5, '六':6,
        '七':7, '八':8, '九':9, '十':10, '十一':11, '十二':12, '十三':13, '十四':14}
    selected, protected = set(), set()
    unscoped = False
    for clause in clauses(message):
        if current_user_evidence_reason(message, clause):
            continue
        days = {int(n) if n.isdigit() else numerals.get(n, 0)
            for n in re.findall(r'第(\d{1,2}|[一二两三四五六七八九十]+)天', clause)}
        if re.search(r'保持原样|保持不变|维持原样|维持不变|不变|(?:不要|别)(?:再)?(?:调整|改|动)|不动', clause):
            protected.update(days)
            continue
        actions = [match for match in re.finditer(
            r'减少|少一站|增加|添加|加上|再加|加一个|加一处|删掉|删除|去掉|不去|换成|换回|替换|换一个|换一处|移到|挪到|调整|改成|改为|留空|留白|空出来', clause)
            if current_action(message, clause, match.start())]
        if actions:
            selected.update(days)
            unscoped = unscoped or not days or bool(re.search(r'每天|每日|整趟|全部|所有|整个', clause))
    if not selected and not protected:
        return set(available)
    return ((set(available) if unscoped else selected) - protected)
