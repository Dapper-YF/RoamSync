"""Bounded local control for model-authored state assertions, not a fact checker.

Never certify free model prose from a nearby fact/source. Verified live values
remain owned by the existing server Fact Resolver renderers. No model retry.
"""
import re
from dataclasses import dataclass, field

MONEY = re.compile(r"(?:\d+(?:\.\d+)?|[一二三四五六七八九十百千两几数]+)(?:\s*[—–~至到-]\s*\d+)?\s*(?:元|块(?:钱)?|美元|日元|欧元)")
QUEUE = re.compile(r"(?:排队|等候|等待).{0,10}(?:\d+|[一二三四五六七八九十两几]+)\s*(?:分钟|小时)|(?:几乎|基本|完全)?(?:不(?:用|需要|需|要)|无需|免)排队|排队.{0,6}(?:很短|很快)|(?:保证|一定|肯定|必定).{0,10}(?:避开|躲开).{0,8}(?:排队|人流|人群)")
CROWD = re.compile(r"(?:行人|游客|游人|人流|人群|旅行团|人)(?:非常|特别|相对|比较|更|很|通常|一般|往往)?(?:少(?:得多)?|不多|很少|多得多|很多)|(?:几乎|基本)(?:没有|不见)(?:人|游客|旅行团)|(?:一定|保证|肯定|必定|绝对|十分|非常|特别|相对|比较|很)(?:安静|清幽)|小而静|人(?:立刻|马上|也)少|(?:尤其|特别|一定|肯定|能)(?:安静|清静)|基本没什么人|人流(?:最|较)?集中|主街人多|人数多|人流明显更多|比.{0,18}(?:安静|清静|清净|清幽)|没有.{0,8}拥挤|(?:比.{0,18})?(?:安静|清静|清净|清幽)(?:得多|许多)|氛围安静|人流高峰.{0,15}(?:点|时)|(?:能|天然|最大程度).{0,8}(?:避开|躲开).{0,8}(?:排队|人流|人群)")
OPERATING = re.compile(r"(?:今天|明天|今晚|现在|目前|当天|下午场|上午场).{0,20}(?:开门|开放|营业|闭馆|演出|场次|场多|多是|有\d+场)|(?:每天|每日|每晚|每周).{0,15}(?:开放|营业|演出|场)|(?:开门|开馆|营业|开放).{0,8}\d{1,2}(?:点|时|[:：]\d{2})|(?:今晚|当晚|晚上)(?:可以|可|能)?看一场|(?:偶有|常有|经常有).{0,20}(?:演出|场次)")
AVAILABILITY = re.compile(r"(?:还有|有|剩余|剩下|可以|能|无需).{0,8}(?:预约名额|余票|空位)|(?:预约|门票|名额).{0,8}(?:充足|可用|售罄|约满|已满|有余|紧张|压力小)|(?:保证|一定|肯定).{0,8}(?:入馆|进馆|订到|约到)")
PHOTO = re.compile(r"摄影|拍照|拍摄|出片|机位|构图|长焦|快门|感光度|镜头")
FORMAL_WRITE = re.compile(r"(?:我(?:已经|已)|已经(?:为你|帮你)|已(?:为你|帮你|替你|把|将)).{0,40}(?:创建|保存|加入|加进|添加|调整|修改|安排|改期|采用)|(?:已经|已)安排好")
HISTORICAL = re.compile(r"(?:公元|建于|始建|历史上|古代|唐代|宋代|明代|清代|民国时期|曾经|当时)")
FREE_COST = (r'免费(?:开放|参观|游览|入园|入馆|入场|进入|提供)?|免(?:门票|票|费)'
    r'|(?:不(?:需要|用|必)|无需|无须)(?:再|另行|另外|单独)?(?:购买|买|购)?(?:门票|入场券)'
    r'|(?:不(?:需要|用|必)|无需|无须)(?:再|另行|另外|单独)?(?:买票|购票|付费|花钱|缴费)'
    r'|(?:门票|票价|入场费|入园费|入馆费|参观费)(?:全免|免收|为零)'
    r'|不收(?:门票|费)|不收费|零门票')


def unsupported_advice(sentence, request=""):
    """Bounded assertion checks, never a certificate of overall factual truth.

    General prose cannot turn proximity into a route result, a route result
    into comfort, or a food style into an individual merchant's menu.
    Conditional strategies and explicit evidence gaps remain useful advice.
    """
    # Uncertainty belongs to its own proposition. An unknown opening time
    # cannot waive an independent walking measurement or accessibility claim.
    clauses = re.split(r"[，,；;。！？!?\n]|但是|但|不过|然而|而且|并且|同时|另外|且", sentence)
    return list(dict.fromkeys(issue for clause in clauses
        for issue in _unsupported_advice_clause(clause, request)))


def _asserted(pattern, sentence, *, conditional=False):
    """A caveat must immediately govern this detected claim, not another fact.

    Do not let arbitrary words between a caveat and a claim establish scope.
    Unknown grammar stays conservative; this is still a bounded lexical gate.
    """
    subject = r"(?:这段|这里|这家店|这些店|这条路|它|其|是否|能够|能|为|会|实际|现场|完全|\s){0,6}"
    for match in re.finditer(pattern, sentence):
        prefix, suffix = sentence[:match.start()], sentence[match.end():]
        scoped = re.search(r"(?:(?:不|不能|无法|尚未|未能)(?:保证|确认|证明|核实|推出|推断|据此断定)|不代表|不意味着|不足以(?:证明|说明)|"
            r"需要(?:另行)?核实|(?:若|如果|假如)(?:经)?(?:确认|核实|查询|实测)|是否)" + subject + r"$", prefix)
        question = re.fullmatch(r"(?:是否)?(?:准确|可靠|可行|属实|能到|可达|能否到达)?(?:吗|需要核实|仍需确认|尚未核实)[。！？!?\s]*", suffix)
        if conditional:
            scoped = scoped or re.search(r'(?:如果|若|假如|不一定|不确定是否|尚不清楚是否)(?:当天|明天|到时|届时)?' + subject + r'$',prefix)
            question = question or re.fullmatch(r'(?:政策|条件|资格|与否)?(?:还|仍|尚)?(?:需(?:要)?核实|待核实|有待核实|未确认|不确定)[。！？!?\s]*',suffix)
        if not scoped and not question:
            return True
    return False


def _unsupported_advice_clause(sentence, request):
    issues = []
    # Travel times/distances must come from route results rendered by the
    # server. General knowledge cannot invent them even inside an introduction.
    quantity = r"(?:\d+(?:\.\d+)?|[一二三四五六七八九十百两半几]+)\s*(?:分钟|小时|公里|千米)"
    if (_asserted(r"(?:车程|路程|步行|驾车|开车|打车|坐车|乘车|走路).{0,12}?" + quantity, sentence)
        or _asserted(quantity + r"\s*(?:左右|上下)?(?:车程|路程)", sentence)):
        issues.append("output_unverified_travel_measurement")
    if _asserted(r"顺路|(?:步行|走路).{0,12}(?:轻松|不累|方便|可达|就到)|全程平路|(?:路面|地势|道路|园内|区域|地形).{0,8}(?:平坦|平路)|(?:完全|很|非常|比较|相对|十分|更)?适合.{0,8}(?:老人|老年人|轮椅|推车)|(?:很近|相邻|隔壁|挨着).{0,18}(?:一起|一天|串|步行|走)|(?:半天|一天|\d+小时)(?:就|也)?(?:足够|够了|能逛完)", sentence):
        issues.append("output_unverified_route_or_effort")
    if _asserted(r'(?:完全|全程|一点也)?(?:不(?:用|必|需要)|无需)(?:再)?(?:走路|步行)|(?:门口|入口|出口|地铁站).{0,12}(?:很近|不远|就到|方便)', sentence):
        issues.append('output_unverified_access_or_effort')
    if _asserted(r'(?:全程|基本[都是为]*|主要是|一条|这里是|地势|路面|都[是为])(?:平路|平地)|坡少路平|走走停停不累|步行的?总量很小|这段基本一条直线',sentence):
        issues.append('output_unverified_route_or_effort')
    if _asserted(r'点与点之间近|不(?:太)?(?:需要|用)(?:再)?长距离(?:步行|赶路)|(?:这几个|这些)点.{0,8}(?:距离近|间隔近)',sentence):
        issues.append('output_unverified_route_or_effort')
    if _asserted(r'(?:来回|往返|实际在城里|交通|车程).{0,18}(?:少|多|省|需要|耗时).{0,5}(?:半天|[一二三四五六七八九十\d]+天)',sentence):
        issues.append('output_unverified_travel_measurement')
    if _asserted(r'(?:消费|住宿|车票|物价|住得简单).{0,10}(?:都不高|不高|便宜|宽裕|更贵|更省)',sentence):
        issues.append('output_unverified_price')
    if _asserted(FREE_COST, sentence, conditional=True):
        issues.append('output_unverified_price')
    if _asserted(r'(?:整餐|这一餐|整顿|全部菜|这顿饭)(?:都|均|肯定|一定|保证|会|能|可以|完全|是|绝对|很|\s){0,6}(?:不辣|无辣|没辣椒|没有辣椒)|(?:肯定|保证|一定|都|均)(?:是|会|能|可以|完全|绝对|很|\s){0,3}不辣', sentence):
        issues.append('output_unverified_whole_meal')
    if re.search(r'清汤|原味|白汤', sentence) and _asserted(r'不辣的?(?:汤|锅底)|不(?:含|加|放)辣椒|完全无辣', sentence):
        issues.append('output_unverified_menu_ingredients')
    if _asserted(r'(?:账单|结算|总价|实际花费).{0,12}(?:一定|肯定|保证|不会|不超过|只要|就是)', sentence):
        issues.append('output_unverified_final_bill')
    if _asserted(r'(?:预算|参考价|参考费用|参考消费|估计费用|这笔钱|这些钱).{0,18}(?:兜住|不会超|不超标|足够|够用|有保障)',sentence):
        issues.append('output_unverified_final_bill')
    if _asserted(r"(?:口碑|评价).{0,8}(?:好|稳定|不错|可靠)|(?:出品|味道).{0,6}(?:稳定|有保障)|(?:都|均|一定|肯定)(?:能|可以|有|提供|供应).{0,16}(?:清汤|菌汤|鸳鸯|不辣|素食)|(?:清汤).{0,20}(?:辣锅|红锅).{0,8}(?:舀|兑)", sentence):
        issues.append("output_unverified_merchant_attribute")
    if re.search(r"不吃辣|不能吃辣", request) and _asserted(r"(?:直接点|点全|可以点|建议.{0,6})(?:鸳鸯|清油|微辣)|(?:红汤|红锅).{0,15}(?:兑淡|加汤)", sentence):
        issues.append("output_diet_advice_without_menu_confirmation")
    return issues


@dataclass
class TextControl:
    text: str
    issues: list[str] = field(default_factory=list)
    removed_clauses: int = 0


def control_model_text(text: str, request: str) -> TextControl:
    """Remove affected clauses, keep adjacent culture/recommendation clauses.

    Numeric dates, dynasties, quantities and user budget strategies survive.
    '通常/据说/可能' never supply evidence for a price or state assertion.
    This lexical coverage is intentionally measured, not claimed exhaustive.
    """
    output, issues, removed = [], [], 0
    # Remove a rejected sentence as a unit, never leave its dependent fragments.
    sentences = re.findall(r"[^。！？!?\n]+[。！？!?\n]*|[。！？!?\n]+", text)
    retained = []
    for sentence in sentences:
        unsafe = unsupported_advice(sentence, request)
        if unsafe:
            issues.extend(unsafe)
            removed += 1
            if "\n" in sentence:
                retained.append("\n" * sentence.count("\n"))
        else:
            retained.append(sentence)
    text = "".join(retained)
    photo_requested = bool(PHOTO.search(request) or re.search(r"照片|照相",request))
    # Validate complete sentences before publication. Removing half a sentence
    # can turn a price caveat into a dangling budget conclusion.
    for sentence in re.findall(r"[^。！？!?\n]+[。！？!?\n]*|[。！？!?\n]+", text):
        reasons = []
        safe_parts = []
        for clause in re.findall(r"[^，,。；;！？!?\n]+[，,。；;！？!?\n]*|[，,。；;！？!?\n]+", sentence):
            before = len(reasons)
            if FORMAL_WRITE.search(clause) and re.search(r"行程|旅行|安排|计划|活动", clause + request):
                reasons.append("unexecuted_formal_write_claim")
            caveat = bool(re.search(r"不能保证|无法保证|不保证|无法确认|尚未确认|需要核实|需确认|不能确认", clause))
            negated_bill = re.search(r'(?:不代表|不足以(?:证明|说明)|不能(?:证明|推出|确认))\s*(?:这次|最后|实际)?(?:账单|结算|总价|实际花费)', clause)
            negated_bill = negated_bill and all(m.start() >= negated_bill.end() and
                re.fullmatch(r'(?:一定|肯定|会|不会|不超过|只要|就是|为|是|不到|超出|超过|[的这次最后实际\s])*',
                    clause[negated_bill.end():m.start()]) for m in MONEY.finditer(clause))
            if MONEY.search(clause) and not negated_bill and not (re.search(r"预算|预留|控制在|支出上限",clause)
                and not re.search(r"票价|售价|收费|只需|只要|每人|茶位费",clause)):
                reasons.append("output_unverified_price")
            if QUEUE.search(clause) and not caveat: reasons.append("output_unverified_queue")
            if CROWD.search(clause) and not HISTORICAL.search(clause) and not caveat:
                # A preference/conditional strategy is not an observation or promise.
                if not re.search(r"(?:喜欢|偏好|想找|希望|寻找|选择).{0,8}(?:安静|清幽)|(?:如果|若|假如).{0,12}(?:人多|拥挤)",clause):
                    reasons.append("output_unverified_crowding")
            if OPERATING.search(clause) and not HISTORICAL.search(clause) and not caveat: reasons.append("output_unverified_operation")
            if AVAILABILITY.search(clause) and not caveat and not re.search(r"(?:核实|确认|查询|查看|留意).{0,12}(?:预约|名额|余票|场次)",clause):
                reasons.append("output_unverified_availability")
            if len(reasons) == before:
                safe_parts.append(clause)
        if reasons:
            if not set(reasons).intersection({'output_unverified_price','unexecuted_formal_write_claim'}):
                retained_text=''.join(safe_parts).strip('，,；;。 \n')
                if retained_text:
                    output.append(retained_text+'。')
            if "\n" in sentence:
                output.append("\n" * sentence.count("\n"))
            removed += 1
            issues.extend(reasons)
        else:
            output.append(sentence)
    if not removed:
        return TextControl(text)
    cleaned="".join(output).strip("，,；;。 \n")
    cleaned=re.sub(r"[，,；;]+(?=\s*(?:\n|$))", "。", cleaned)
    cleaned=re.sub(r"[，,][ \t]*(\n+\s*\d+[.)）])",r"。\1",cleaned)
    # Remove empty headings/list items left by clause deletion, not numbers.
    cleaned=re.sub(r"(?m)^\s*\d+[.)、]\s*[^\n。]{0,35}[：:]\s*$","",cleaned).strip()
    if cleaned and cleaned[-1] not in "。！？!?": cleaned+="。"
    return TextControl(cleaned,list(dict.fromkeys(issues)),removed)


def _complete_prose_prefix(text):
    """Recognize an unfinished final clause without requiring punctuation."""
    text = text.rstrip()
    line_start = text.rfind("\n") + 1
    last_line = text[line_start:].strip()
    if re.fullmatch(r"(?:[-*+]|\d+[.)、）]|#{1,6}(?:\s+.*)?)", last_line):
        return text[:line_start].rstrip(), True
    last_clause = re.search(r"[^。！？!?\n]+[。！？!?]*\Z", text)
    if last_clause:
        tail = last_clause[0].strip().rstrip("。*_ ")
        if tail.endswith(("：", ":", "，", ",")) or re.search(
            r"(?:共同点|相同点|区别|差别|原因|理由|重点|关键|特点|主要)(?:在于|是|包括)$"
            r"|(?:分别是|分别为|比如|例如|如下)$", tail,
        ):
            return text[:last_clause.start()].rstrip(), True
    return text, False


def control_draft(draft, request, context=None, *, check_prose_completion=False):
    """Control every model-authored surface before identities/persistence.

    Only the generation branch calls this; original rationale and server-owned
    fact/assertion rendering bypass it. Empty dependent suggestions are dropped.
    """
    from app.companion_contracts import CompanionDraft
    issues = []
    def clean(value):
        result = control_model_text(value, request)
        issues.extend(result.issues)
        return result.text
    suggestions = []
    for suggestion in draft.suggestions:
        title = clean(suggestion.title).rstrip("。")
        summary = clean(suggestion.summary)
        reasons = [text for reason in suggestion.reasons if (text := clean(reason))]
        if title and summary:
            suggestions.append(suggestion.model_copy(update=dict(title=title, summary=summary, reasons=reasons)))
    updates = {"suggestions": suggestions}
    allocation_projected = False
    if isinstance(draft, CompanionDraft):
        from app.companion_budget_comparison import selection_from_draft, destination_suggestions
        budget_selection = selection_from_draft(draft)
        body, incomplete = draft.response_text, False
        if check_prose_completion and not draft.outline_days:
            prefix, incomplete = _complete_prose_prefix(body.partition("资料限制：")[0])
            if incomplete:
                body = prefix
        response = clean(body)
        if draft.outline_days:
            days=[]
            for day in draft.outline_days:
                places=[name for name in day.places if re.fullmatch(r'[\w·（）()\- ]{2,60}',name)]
                if not places:raise ValueError('outline_day_without_place')
                focus=clean(day.focus)
                days.append(f'第{day.day_index}天：建议先考虑'+ '、'.join(places)+'。'+focus)
            response='\n\n'.join([*days,
                '这是按兴趣提出的初步轮廓；具体路段、入口和当天步行量还需要查询，再据此取舍地点。'])
        assistant_context = getattr(context, 'assistant_context', None) if context is not None else None
        allocation = budget_allocation(request, assistant_context)
        scoped = None
        if allocation:
            response = allocation
            allocation_projected = True
            # The budget table is a complete server-owned projection. Model
            # chips/analysis/images/day outlines/comparisons can otherwise keep
            # conflicting totals or silently choose a city after this answer.
            updates.update(suggestions=[], analysis_summary="", visual_subjects=[],
                outline_days=[], comparison=None)
        else:
            scoped=budget_comparison_scope(request,response,assistant_context,selection=budget_selection)
            if scoped:
                response=scoped
                updates['suggestions']=destination_suggestions(budget_selection) if budget_selection else []
                updates['analysis_summary']=''
                updates['visual_subjects']=[]
                updates['outline_days']=[]
        if allocation or scoped:
            issues.append('output_budget_quotes_unknown')
            if budget_context(request,assistant_context)['status'] != 'total':
                issues.append('output_budget_incomplete')
        elif incomplete:
            issues.append("output_incomplete_answer")
            if response.strip():
                response = response.rstrip() + "\n\n这次只回答了一部分，可以重试。"
            else:
                response = "这次回答没有完成，可以重试。"
                updates.update(suggestions=[], analysis_summary="", visual_subjects=[], comparison=None)
        response = re.sub(r'\n[ \t]*\n(?:[ \t]*\n)+', '\n\n', response).strip()
        updates["response_text"] = response or "这次生成的内容没有留下足够可靠的建议。可以先从你的兴趣和步行节奏讨论，具体费用及现场情况需要另行确认。"
        if not response: issues.append("output_no_useful_content")
    else:
        updates["agent_claims"] = [claim.model_copy(update={"text": text}) for claim in draft.agent_claims if (text := clean(claim.text))]
    if allocation_projected:
        updates['comparison']=None
    elif draft.comparison and budget_comparison_scope(request,'',getattr(context,'assistant_context',None)):
        updates['comparison']=None
    elif draft.comparison and "comparison" not in updates:
        comparison = draft.comparison
        options = [value for item in comparison.options if (value := clean(item))]
        dimensions = [value for item in comparison.dimensions if (value := clean(item))]
        summary = clean(comparison.summary)
        updates["comparison"] = comparison.model_copy(update=dict(options=options, dimensions=dimensions, summary=summary)) if len(options) >= 2 and summary else None
    return draft.model_copy(update=updates), list(dict.fromkeys(issues))


def budget_context(request, assistant_context=None):
    """Read a uniquely stated spending cap, never model prices or write authority.

    The stored slot is already server-owned; still retain its original basis.
    Do not multiply daily/person caps, infer totals, or revive withdrawn values.
    """
    from decimal import Decimal
    from app.requirement_language import current_user_evidence_reason
    from app.assistant_memory import literal_total_budget
    split = bool(re.search(r'估算|分项|分别|分开|分配|拆(?:成|分|开)|逐项|每项|各项|明细|合计|总计', request)
        and re.search(r'交通|往返',request) and re.search(r'住宿|酒店|住|房费',request))
    memory = (assistant_context or {}).get('conversation_memory') or {}
    result = {'status':'missing','total_fen':None,'source_quote':'','allocation_requested':split}
    if re.search(r'(?:取消|撤销|不设|不限|不再按|忘掉|不是|不知道|不确定).{0,8}预算|预算.{0,5}(?:取消|撤销|待定|未定|未知|不确定)',request):
        return {**result,'status':'withdrawn'}
    money = re.compile(r'(?<![\d.,-])(\d+(?:\.\d{1,2})?)\s*元(?![\d])')
    declarations=[]
    for clause in re.split(r'[，,。；;!?！？\n]',request):
        if not re.search(r'预算|限额|上限',clause):continue
        if not re.search(r'\d|[一二三四五六七八九十百千万两]',clause):continue
        if current_user_evidence_reason(request,clause.strip()):continue
        if re.search(r'超预算|不是|不按|不要按',clause):continue
        declarations.append(clause.strip())
    # A request to divide one literal amount is an explicit cap for this answer.
    # Multiple component prices are not silently summed into a new budget.
    if not declarations and split and len(list(money.finditer(request)))==1:
        amount=next(money.finditer(request))
        if (not current_user_evidence_reason(request,request)
            and (re.search(r'(?:把|将)\s*$',request[:amount.start()])
                and re.match(r'\s*(?:拆|分)',request[amount.end():])
                or re.match(r'\s*$',request[:amount.start()]) and re.match(r'\s*(?:包含|包括)',request[amount.end():]))):
            declarations=[request]
        elif (re.search(r'(?:手头(?:总共|一共)?|(?:总共|一共)(?:只有|可用|拿出|预留))\s*$',request[:amount.start()])
            and not re.search(r'已花|花了|结算|账单|票价|报价|已付|支付',request)
            and not current_user_evidence_reason(request,request)):
            declarations=[request]
    if not declarations:
        if 'budget' in (memory.get('withdrawn') or {}) and not (memory.get('slots') or {}).get('budget'):
            return {**result,'status':'withdrawn'}
        slot=(memory.get('slots') or {}).get('budget') or {}
        quote=slot.get('source_quote')
        if isinstance(quote,str) and quote and not current_user_evidence_reason(quote,quote):
            original=list(money.finditer(quote));effective=list(money.finditer(str(slot.get('value',''))))
            literal=literal_total_budget(quote)
            literal_value=literal_total_budget(str(slot.get('value','')))
            numeric_value=re.fullmatch(r'\s*(\d+(?:\.\d{1,2})?)\s*(?:元|块钱?|人民币)?\s*',str(slot.get('value','')))
            same_literal=bool(literal and (literal_value and literal_value[0]==literal[0]
                or numeric_value and Decimal(numeric_value[1])*100==literal[0]))
            if not same_literal and (len(original)!=1 or len(effective)!=1 or Decimal(original[0][1])!=Decimal(effective[0][1])):
                return {**result,'status':'ambiguous'}
            declarations=[quote]
    if not declarations:return result
    amounts=[]
    for quote in declarations:
        if re.search(r'每天|每日|每晚|每人|人均|每位|/人|/天|/晚|按人|按天|美元|日元|欧元|港元|USD|JPY|EUR|HKD|[$€£]|[~～至到—–-]\s*\d+\s*元',quote,re.I):
            return {**result,'status':'basis_requires_confirmation','source_quote':quote}
        matches=list(money.finditer(quote))
        literal=literal_total_budget(quote)
        if literal:
            amounts.append(literal[0])
        else:
            if len(matches)!=1:return {**result,'status':'ambiguous','source_quote':quote}
            amounts.append(int(Decimal(matches[0][1])*100))
    if len(set(amounts))!=1 or not 0<amounts[0]<=100_000_000:return {**result,'status':'ambiguous'}
    return {**result,'status':'total','total_fen':amounts[0],'source_quote':declarations[-1]}


def budget_comparison_scope(request,response,assistant_context=None,*,selection=None):
    """Compare interests without pretending unquoted trips fit a spending cap."""
    budget=budget_context(request,assistant_context)
    choosing=bool(re.search(r'比较|对比|哪个|哪座|哪里|去哪|目的地',request)
        and re.search(r'推荐|建议|合适|适合|比较|对比|去哪',request))
    if re.search(r'另外|顺便|同时还|并(?:解释|介绍|查询)|再(?:讲讲|解释|介绍)',request):return None
    origin=re.search(r'从([^，,。；;\s]{2,12}?)出发',request)
    if not choosing or budget['allocation_requested'] or budget['status']=='missing':return None
    # Arbitrary prose cannot support cost comparisons, even without numeric
    # prices. Reconstruct only the narrow destination/theme selection instead
    # of deleting a growing list of price words and leaving dependent fragments.
    from app.companion_budget_comparison import comparison_body
    body=comparison_body(selection) if selection else ''
    total=budget['total_fen']
    shown=(str(total//100) if total is not None and total%100==0 else f'{total//100}.{total%100:02d}' if total is not None else '')
    basis=(f"整趟预算{shown}元" if budget['status']=='total'
        else '预算总额或计费口径还未确认')
    timing='周末出行，' if '周末' in request else ''
    prefix=((f'你从{origin[1]}出发，' if origin else '')+timing+basis+'。还未取得往返班次、实际可用游玩时间和住宿报价，'
        '下面先比较兴趣匹配；目前不能据此判断哪座城市能在这笔预算内成行。')
    return prefix+('\n\n'+body if body else '')+'\n\n建议先核对往返交通与住宿合计，再留出餐饮和市内交通。总额或往返时间不合适，就调整住宿晚数、目的地或预算后再决定。'


def budget_allocation(request,assistant_context=None):
    """Integer-fen cap allocation, never travel/hotel quotations or bill math."""
    budget=budget_context(request,assistant_context)
    if not budget['allocation_requested']:return None
    if budget['status']!='total':
        return ('这次还不能给出完整的支出上限分配：请确认整趟旅行的人民币总预算。'
            '目前的金额缺失、存在歧义、已撤销或是每日/人均口径，我不会把它当作整趟总额。'
            '往返交通、住宿、餐饮和游玩费用的实际报价也尚未核实。')
    total=budget['total_fen']
    transport=total*40//100;lodging=total*30//100;meals=total*20//100
    reserve=total-transport-lodging-meals
    amount=lambda fen:f'{fen//100}.{fen%100:02d}'
    return (f'目前没有查实往返交通和住宿的可订报价，暂不能确认这次旅行能控制在{amount(total)}元预算内。\n\n'
        '可以先用下面的支出上限筛选方案。按交通40%、住宿30%、餐饮20%、游玩与余量10%分配；比例只是可调整示例，不是车票、房间或餐厅报价：\n\n'
        '| 项目 | 预留上限（元） |\n| --- | ---: |\n'
        f'| 往返交通合计 | {amount(transport)} |\n| 住宿合计 | {amount(lodging)} |\n'
        f'| 餐饮合计 | {amount(meals)} |\n| 游玩、市内交通及余量 | {amount(reserve)} |\n'
        f'| 合计 | {amount(total)} |\n\n'
        '费用仍未知：实际往返班次票价、一晚或多晚住宿总价、餐饮与收费项目。'
        '下一步先核对这些报价和可用时间；若超过对应预留，就减少住宿晚数、换目的地或调整预算，再决定是否出发。')


def live_gap_text(request: str) -> str:
    if re.search(r"预约|名额|余票|订票",request):
        return "我目前无法核实所问日期的预约名额或余票。请查看场馆官方预约页面的日期和可选时段，以实际可提交的预约结果为准。"
    if re.search(r"票价|门票|价格|多少钱|消费|收费",request):
        return "我目前无法核实适用的最新价格，不能确认这次费用。请查看场馆官方购票页或商家价目表，确认日期、票种及优惠条件。"
    if re.search(r"排队|人流|人群|拥挤|游客|安静",request):
        return "我目前无法核实现场人流或排队情况。可以先查看景区官方客流提示或联系场馆；临行再确认，不能保证某个时段一定安静或免排队。"
    if re.search(r"天气|下雨|气温|降雨",request):
        return "我目前无法核实所问地点和时段的天气，没有取得可靠数据。请查看当地气象部门的最新预报，临行留意更新。"
    if re.search(r"开门|开放|营业|闭馆|关门|开馆",request):
        return "我目前无法核实所问日期的开放安排。请查看场馆官方公告，并确认临时调整和入馆要求。"
    if re.search(r"灯会|活动|节庆|展览|音乐节|场次|演出",request):
        return "我目前无法核实这次活动的具体日期、地点或场次。请查看主办方最新公告及官方售票信息，确认是否有临时调整。"
    if re.search(r"交通|车程|路线|多久|耗时|路况",request):
        return "我目前无法核实所问路线的实时交通情况。请在地图服务中按出发时间和交通方式查询，并留意临时管制。"
    return "我目前无法核实这个状态，没有可靠信息可以确认。请通过相关场馆或主办方的官方渠道核实。"


def source_gap_text(request: str) -> str:
    if re.search(r"碑|拓本|版本|训诂",request):
        return "我目前没有足够可靠的原文或研究资料支持这个具体问题。你可以提供碑名、拓本或文献内容，我再基于材料解释；不会补造出处或版本差异。"
    return "现有来源不足以为这个问题提供可靠出处。你可以提供指定文献或网页内容，我再据此解释；如果只需一般背景，也可以继续讨论。"
