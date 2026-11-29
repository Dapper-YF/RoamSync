import asyncio
import json
from pathlib import Path
import pytest

from app.companion_answer_reliability import control_model_text, live_gap_text, source_gap_text
from app.companion_answer_reliability import unsupported_advice, control_draft
from app.companion_contracts import CompanionDraft, SuggestionDraft
from app.companion_provider import CompanionProviderError
from app.companion_runtime import CompanionRuntime
from app.travel_goal_router import route_travel_goal
from evals.companion_knowledge_strategy import Reader


def test_destination_choice_cannot_ignore_origin_time_and_unpriced_total_budget():
    draft=CompanionDraft(response_text='综合你的需求，我更建议泉州。泉州可以了解老街，景德镇可以了解陶瓷。两地消费都不高。实际在城里的时间少半天。',
        suggestions=[SuggestionDraft(suggestion_type='destination',title='泉州',summary='体验方向：老街与街区观察'),
            SuggestionDraft(suggestion_type='destination',title='景德镇',summary='体验方向：展览与馆藏')])
    result,issues=control_draft(draft,'泉州和景德镇哪个更适合一个人周末去？我从南昌出发，预算800元。')
    assert '南昌' in result.response_text and '周末' in result.response_text and '800元' in result.response_text
    assert '还未取得往返班次' in result.response_text and '餐饮和市内交通' in result.response_text
    assert '更建议泉州' not in result.response_text and '消费都不高' not in result.response_text and '少半天' not in result.response_text
    assert '老街' in result.response_text and '展览与馆藏' in result.response_text


@pytest.mark.parametrize('text,code', [
    ('园林讲究借景，茶位费几元一杯，可以观察窗景。', 'price'),
    ('通常门票30元。', 'price'),
    ('巷子几乎不用排队，可以慢慢看建筑。', 'queue'),
    ('下午场多是本地老听客。', 'operation'),
    ('这里行人少，适合观察建筑。', 'crowding'),
    ('一定安静。', 'crowding'),
    ('比拙政园清静得多。', 'crowding'),
    ('比前段商业区安静许多。', 'crowding'),
    ('小巷人也少。', 'crowding'),
    ('茶馆氛围安静。', 'crowding'),
    ('清晨尤其安静。', 'crowding'),
    ('两侧小巷基本没什么人。', 'crowding'),
    ('几乎不需要排队。', 'queue'),
    ('预约名额紧张。', 'availability'),
    ('明天正常营业。', 'operation'),
    ('博物馆偶有演出。', 'operation'),
    ('还有预约名额。', 'availability'),
])
def test_unsupported_state_clauses(text, code):
    result = control_model_text(text, '想慢慢旅行')
    assert 'output_unverified_' + code in result.issues
    assert not any(word in result.text for word in ['30元', '几元', '几乎不用排队', '行人少', '一定安静', '正常营业', '还有预约名额'])


@pytest.mark.parametrize('text', [
    '六朝指东吴、东晋、宋、齐、梁、陈。',
    '如果现场拥挤，可以换一条街巷；不能保证免排队。',
    '喜欢安静的话，可以先选择步行范围较小的片区。',
    '每天只安排两个体验，预留100元作为支出上限。',
    '宋代城市文化与园林意境值得讨论。',
    '请查看官方页面确认预约名额。',
])
def test_culture_conditions_and_budget_survive(text):
    result = control_model_text(text, '旅行建议')
    assert result.text == text and not result.issues


@pytest.mark.parametrize("joiner", ["，", "；", "但", "不过", "并且", "且", "同时"])
def test_unrelated_uncertainty_does_not_waive_route_or_accessibility_claim(joiner):
    text = "无法确认开放时间" + joiner + "步行10分钟即可且适合老人。"
    result = control_model_text(text, "少走路")
    assert "output_unverified_travel_measurement" in result.issues
    assert "output_unverified_route_or_effort" in result.issues
    assert "10分钟" not in result.text and "适合老人" not in result.text


def test_unrelated_question_and_merchant_caveat_cannot_exempt_other_assertions():
    assert "output_unverified_route_or_effort" in unsupported_advice("是否营业需要核实，但路面平坦。")
    assert "output_unverified_merchant_attribute" in unsupported_advice("无法确认价格，但这些店都提供不辣餐食。")
    assert not unsupported_advice("不能保证适合老人，若核实后再选择。")


@pytest.mark.parametrize("text", ["步行10分钟能到吗？", "需要核实步行10分钟能否到达。",
    "不能保证步行10分钟可达。", "如果核实路面平坦，再决定是否前往。"])
def test_uncertainty_bound_to_the_same_assertion_survives(text):
    result = control_model_text(text, "少走路")
    assert result.text == text and not result.issues


def test_relevant_gaps_and_no_unsolicited_photo():
    text = live_gap_text('明天还有预约名额吗')
    assert '预约' in text and all(x not in text for x in ['天气', '票价', '交通'])
    assert '小型知识库' not in source_gap_text('南京文献来源')
    from app.companion_provider import GENERAL_KNOWLEDGE_INSTRUCTIONS
    assert 'Do not add photography tips' in GENERAL_KNOWLEDGE_INSTRUCTIONS
    assert '拍照' in control_model_text('可以拍照。', '怎么拍照').text


def test_removed_list_clause_preserves_paragraph_boundaries():
    text = '1. 观察窗景，几乎不需要排队。\n\n2. 了解借景。'
    result = control_model_text(text, '文化体验')
    assert '\n\n2.' in result.text
    assert '观察窗景' in result.text and '了解借景' in result.text


def test_budget_degradation_is_complete_and_computes_allocation_without_claiming_quotes():
    from app.companion_answer_reliability import control_draft
    draft,issues=control_draft(CompanionDraft(response_text='交通500元，光这一项就吃掉大半预算。住宿两晚200元。'),
        '800元包含从南昌往返的交通和两晚住宿，请把交通、住宿、吃饭分别估算。')
    assert 'output_unverified_price' in issues
    assert '320.00' in draft.response_text and '240.00' in draft.response_text and '160.00' in draft.response_text and '80.00' in draft.response_text
    assert '800.00' in draft.response_text and '不是车票' in draft.response_text
    assert '光这一项' not in draft.response_text and '暂不能确认' in draft.response_text


@pytest.mark.parametrize('question',[
    '请把800元拆成交通、住宿、餐饮和游玩费用，列出每项与合计。没有班次或房价报价就明确说未知；不要只给一个没依据的能不能去结论。',
    '交通和酒店费用请逐项给支出上限，手头总共901.03元，吃饭和游玩的也列出来。',
    '总预算800元，帮我分配往返、住店、吃饭和游览的钱。',
])
def test_budget_distribution_rebuilds_all_components_and_integer_fen_sum(question):
    from decimal import Decimal
    import re
    expected=90103 if '901.03' in question else 80000
    result,issues=control_draft(CompanionDraft(response_text='住宿预留150–200元。\n\n\n- 游玩：60–90元。'),question)
    rows=re.findall(r'^\| (.+?) \| (\d+\.\d{2}) \|$',result.response_text,re.M)
    components=[int(Decimal(amount)*100) for label,amount in rows if label!='合计']
    total=next(int(Decimal(amount)*100) for label,amount in rows if label=='合计')
    assert len(components)==4 and sum(components)==total==expected
    assert all(label in result.response_text for label in ['往返交通合计','住宿合计','餐饮合计','游玩、市内交通及余量'])
    assert '不是车票' in result.response_text and '暂不能确认' in result.response_text
    assert 'output_budget_quotes_unknown' in issues and '\n\n\n' not in result.response_text
    assert '150–200' not in result.response_text


def test_budget_uses_only_current_effective_slot_not_old_assistant_or_trip_prices():
    from types import SimpleNamespace
    context=SimpleNamespace(assistant_context={'conversation_memory':{'slots':{'budget':{
        'value':'800元','source_quote':'总预算800元','message_id':'user-budget'}}}})
    question='请把交通、住宿、餐饮和游玩分别列出预留上限和合计。'
    result,issues=control_draft(CompanionDraft(response_text='合计900元就够了。'),question,context)
    assert '| 合计 | 800.00 |' in result.response_text and '900元' not in result.response_text
    assert 'output_budget_incomplete' not in issues


@pytest.mark.parametrize('source',[
    '每日预算800元','每人预算800元','总预算800美元','总预算800至1000元',
    '假如预算800元','朋友说预算800元','预算800元和1000元',
])
def test_budget_does_not_promote_rate_foreign_hypothetical_or_ambiguous_caps(source):
    from types import SimpleNamespace
    context=SimpleNamespace(assistant_context={'conversation_memory':{'slots':{'budget':{'value':'800元','source_quote':source}}}})
    result,issues=control_draft(CompanionDraft(response_text='住宿200元，其余够用。'),
        '请把交通、住宿、餐饮分别估算，列出合计。',context)
    assert '请确认整趟旅行的人民币总预算' in result.response_text
    assert '| 合计 |' not in result.response_text and 'output_budget_incomplete' in issues


def test_withdrawn_budget_cannot_be_recovered_from_old_raw_turns():
    from types import SimpleNamespace
    context=SimpleNamespace(assistant_context={'conversation_memory':{'slots':{},'withdrawn':{'budget':{'value':'800元'}}}},
        recent_turns=[{'user':'总预算800元'}])
    result,issues=control_draft(CompanionDraft(response_text='住宿200元。'),
        '交通和住宿等每项预算怎么分配？',context)
    assert 'output_budget_incomplete' in issues and '| 合计 |' not in result.response_text


@pytest.mark.parametrize('message',[
    '朋友说把800元拆成交通、住宿、餐饮四项。',
    '假如把800元拆成交通、住宿、餐饮四项。',
    '车票住宿总计800元，请把交通和住宿分项估算。',
    '我总共花了800元，请把交通和住宿分项估算。',
    '我手头支付了800元，请把交通和住宿分项估算。',
    '不是预算800元，请把交通和住宿分别估算。',
])
def test_component_cost_reported_or_negated_amount_never_becomes_trip_cap(message):
    from app.companion_answer_reliability import budget_context
    assert budget_context(message)['status']!='total'


@pytest.mark.parametrize('value,quote',[
    ('900元','总预算800元'),('800元','原来预算800元，现在预算900元'),
])
def test_effective_budget_value_must_match_its_unique_literal_source(value,quote):
    from app.companion_answer_reliability import budget_context
    context={'conversation_memory':{'slots':{'budget':{'value':value,'source_quote':quote}}}}
    assert budget_context('交通和住宿请分项估算。',context)['status']!='total'


def test_budget_large_or_current_negated_cap_never_recovers_an_old_total():
    from app.companion_answer_reliability import budget_context
    context={'conversation_memory':{'slots':{'budget':{'value':'800元','source_quote':'总预算800元'}}}}
    assert budget_context('不是预算800元，请把交通和住宿分项估算。',context)['status']!='total'
    assert budget_context('总预算999999999999999999999元，请把交通和住宿分项估算。')['status']!='total'


def test_real_origin_budget_comparison_has_no_unpriced_feasibility_conclusion():
    question='我从南昌出发，这个周末想出去玩两天，总预算800元，必须包含往返交通、住宿和餐饮。你觉得去哪里合适？先帮我比较，不要创建或保存行程。'
    raw='先说结论：我更倾向长沙。长沙可以了解老街。住宿一两百能解决，吃饭便宜。武汉也基本可行。交通住宿不超过550左右，剩下的留给吃饭就稳了。'
    result,issues=control_draft(CompanionDraft(response_text=raw,suggestions=[
        SuggestionDraft(suggestion_type='destination',title='长沙',summary='体验方向：老街与街区观察'),
        SuggestionDraft(suggestion_type='destination',title='景德镇',summary='体验方向：展览与馆藏')]),question)
    assert '南昌' in result.response_text and '800元' in result.response_text and '周末' in result.response_text
    assert '老街' in result.response_text and '不能据此判断' in result.response_text
    assert not any(word in result.response_text for word in ['更倾向','能解决','基本可行','就稳了','550'])
    assert 'output_budget_quotes_unknown' in issues


def test_budget_missing_quotes_and_missing_total_are_information_gaps_without_model_retry():
    from app.companion_contracts import InformationNeed
    need=InformationNeed(general_knowledge_allowed=True)
    provider=Provider(CompanionDraft(response_text='住宿预留200元。其余够用。'))
    runtime=CompanionRuntime(Reader(),provider,approved_need=need)
    result=asyncio.run(runtime.run(session_id='budget-gap',turn_id='one',
        message='请把交通、住宿、餐饮拆开列出合计。',goal=route_travel_goal('旅行建议'),messages=[]))
    assert result.status=='needs_information' and result.information_gaps and provider.calls==1
    assert 'output_budget_incomplete' in result.claim_validation_issues


class Provider:
    def __init__(self, response=None, filtered=False):
        self.response, self.filtered, self.calls = response, filtered, 0
    async def generate(self, context, need):
        self.calls += 1
        if self.filtered:
            raise CompanionProviderError('incomplete', finish_reason='sensitive')
        return self.response


def run(text, provider, history=None):
    return asyncio.run(CompanionRuntime(Reader(), provider).run(
        session_id='reliability-test', turn_id='turn', message=text,
        goal=route_travel_goal(text, history or []), messages=history or []))


def test_mixed_answer_and_saved_suggestion_both_controlled():
    provider = Provider(CompanionDraft(response_text='园林借景值得观察。门票30元。', suggestions=[
        SuggestionDraft(suggestion_type='experience', title='观察园林', summary='留意窗景。这里人少。', reasons=['几乎不用排队。', '可以观察借景。'])]))
    result = run('苏州有哪些文化体验？', provider)
    assert result.response_text == '园林借景值得观察。'
    assert result.suggestions[0].summary == '留意窗景。'
    assert result.suggestions[0].reasons == ['可以观察借景。']
    assert result.status == 'completed' and provider.calls == 1
    assert 'output_unverified_price' in result.claim_validation_issues


@pytest.mark.parametrize(('raw', 'kept'), [
    ('苏州老城区沿河展开，白墙黛瓦。\n\n园林可以观察借景。园林体验的共同点是',
     '苏州老城区沿河展开，白墙黛瓦。\n\n园林可以观察借景。'),
    ('门票30元。园林可以观察借景。园林体验的共同点是。', '园林可以观察借景。'),
    ('园林可以观察借景。\n\n## 小吃', '园林可以观察借景。'),
    ('园林可以观察借景。\n\n- ', '园林可以观察借景。'),
    ('园林可以观察借景。园林体验的共同点是资料限制：没有可用说明。', '园林可以观察借景。'),
    ('老街可以这样看：', ''),
])
def test_unfinished_chat_keeps_complete_prose_and_reports_a_retryable_gap(raw, kept):
    from app.companion_contracts import InformationNeed
    need = InformationNeed(general_knowledge_allowed=True)
    message = '我喜欢园林、老街和小吃，能先聊聊苏州吗？'
    provider = Provider(CompanionDraft(response_text=raw))
    result = asyncio.run(CompanionRuntime(Reader(), provider, approved_need=need).run(
        session_id='incomplete-answer', turn_id='one', message=message,
        goal=route_travel_goal(message), messages=[]))

    expected = kept + '\n\n这次只回答了一部分，可以重试。' if kept else '这次回答没有完成，可以重试。'
    assert result.response_text == expected
    assert result.status == 'needs_information'
    assert [gap.code for gap in result.information_gaps] == ['answer_incomplete']
    assert 'output_incomplete_answer' in result.claim_validation_issues
    assert provider.calls == 1


@pytest.mark.parametrize('body', [
    '可以先看看园林和老街',
    '也可以看看 Suzhou Museum',
    '想了解园林，不妨先看借景与框景：\n- 花窗\n- 回廊',
    '从园林的角度看，这里最适合观察的是借景。',
])
def test_complete_chat_short_sentences_names_and_lists_do_not_require_terminal_punctuation(body):
    draft, issues = control_draft(CompanionDraft(response_text=body), '聊聊苏州', check_prose_completion=True)
    assert draft.response_text == body
    assert 'output_incomplete_answer' not in issues


def test_filtered_provider_is_needs_information_without_retry():
    provider = Provider(filtered=True)
    result = run('一个人旅游有什么建议？', provider)
    assert result.status == 'needs_information' and provider.calls == 1
    assert 'provider_filtered' in result.claim_validation_issues
    assert not result.suggestions and not result.answer_evidence_refs


def test_live_and_original_rationale_do_not_generate():
    provider = Provider(filtered=True)
    assert '价格' in run('南京现在门票多少钱？', provider).response_text
    assert run('为什么当前行程把西湖安排在18点？', provider).explanation.explanation_type == 'rationale_unavailable'
    assert provider.calls == 0
    assert route_travel_goal('帮我规划南京三天行程').target_runtime == 'planning'


def test_original_failure_replay_and_explicit_historical_limit():
    path = Path(__file__).parents[1] / 'evals/fixtures/companion_answer_reliability_failures.json'
    rows = json.loads(path.read_text(encoding='utf-8'))
    for row in rows:
        result = control_model_text(row['answer'], row['input'])
        if row['blind_id'] in {'Q021', 'Q035', 'Q044'}:
            assert result.issues and result.text
    # State control deliberately cannot validate relationships between historical entities.
    result = control_model_text('白居易留下了白堤。', '杭州文化')
    assert result.text == '白居易留下了白堤。' and not result.issues



def actual_allocation_with_conflicting_optional_surfaces():
    # Static reproduction of 8193's displayed strategy chip, with additional
    # optional model surfaces to keep the entire allocation projection bounded.
    from app.companion_contracts import CompanionComparison, OutlineDay, VisualSubject
    return CompanionDraft(response_text="暂时先核对真实报价。",
        analysis_summary="先按长沙核对交通住宿550元。",
        suggestions=[SuggestionDraft(suggestion_type="strategy",title="先定城市再核价",
            summary="先查选定城市的往返班次与一晚房价，两项控制在550元内，再确认餐饮游玩分配。",
            reasons=["交通或住宿任一超上限时优先替换目的地或降住宿档位，其余拆分不变。"],
            followup_question="先按长沙算，帮我看看往返车票和一晚住宿大概什么水平。")],
        visual_subjects=[VisualSubject(subject="长沙街头小吃",kind="food")],
        outline_days=[OutlineDay(day_index=1,places=["长沙"],focus="开始讨论当地体验")],
        comparison=CompanionComparison(options=["长沙","玩两天"],summary="先讨论长沙。"))


def test_actual_8193_allocation_drops_all_free_optional_surfaces_as_a_single_projection():
    from decimal import Decimal
    import re
    question="请把800元拆成交通、住宿、餐饮和游玩费用，列出每项与合计。没有班次或房价报价就明确说未知；不要只给一个没依据的能不能去结论。"
    original=actual_allocation_with_conflicting_optional_surfaces()
    before=original.model_dump()
    result,issues=control_draft(original,question)
    assert original.model_dump()==before
    assert result.suggestions==[] and result.analysis_summary=="" and result.visual_subjects==[]
    assert result.outline_days==[] and result.comparison is None
    assert not any(term in result.model_dump_json() for term in ["550","长沙","玩两天"])
    rows=dict(re.findall(r'^\| (.+?) \| (\d+\.\d{2}) \|$',result.response_text,re.M))
    assert Decimal(rows["往返交通合计"])+Decimal(rows["住宿合计"])==Decimal("560.00")
    assert sum(Decimal(value) for label,value in rows.items() if label!="合计")==Decimal(rows["合计"])==Decimal("800.00")
    assert "不是车票" in result.response_text and "实际往返班次票价" in result.response_text
    assert "output_budget_quotes_unknown" in issues
    again,_=control_draft(result,question)
    assert again==result


def test_budget_clarification_also_drops_optional_model_city_and_cost_hints():
    question="请把交通、住宿、餐饮和游玩逐项拆分并合计。"
    result,issues=control_draft(actual_allocation_with_conflicting_optional_surfaces(),question)
    assert result.suggestions==[] and result.analysis_summary=="" and result.visual_subjects==[]
    assert result.outline_days==[] and result.comparison is None
    assert "output_budget_incomplete" in issues and "550" not in result.response_text and "长沙" not in result.response_text


def test_general_chat_keeps_optional_surfaces_outside_budget_allocation():
    from app.companion_contracts import CompanionComparison,VisualSubject
    draft=CompanionDraft(response_text="可以按兴趣继续比较。",analysis_summary="按体验主题比较。",
        suggestions=[SuggestionDraft(suggestion_type="strategy",title="继续比较",summary="先看感兴趣的体验方向。")],
        visual_subjects=[VisualSubject(subject="蛋烘糕",kind="food")],
        comparison=CompanionComparison(options=["街区","小吃"],summary="按兴趣取舍。"))
    result,_=control_draft(draft,"喜欢成都街区和小吃，想继续聊聊。")
    assert result.analysis_summary==draft.analysis_summary and result.visual_subjects==draft.visual_subjects
    assert result.suggestions==draft.suggestions and result.comparison==draft.comparison


def test_runtime_allocation_has_no_conflicting_strategy_chip_destination_or_followup():
    from app.companion_contracts import InformationNeed
    question="总预算800元，请把交通、住宿、餐饮和游玩逐项拆分并合计。"
    calls=[]
    class AllocationProvider:
        async def generate(self,context,need):
            calls.append(context)
            return actual_allocation_with_conflicting_optional_surfaces()
    async def run():
        return await CompanionRuntime(Reader(),AllocationProvider(),approved_need=InformationNeed(general_knowledge_allowed=True)).run(
            session_id="allocation-optional-surfaces",turn_id="one",message=question,
            goal=route_travel_goal(question),messages=[],assistant_context={"browsing_city":"玩两天"})
    result=asyncio.run(run())
    assert len(calls)==1 and result.suggestions==[] and result.analysis_summary=="" and result.visual_subjects==[]
    assert result.comparison is None and "| 合计 | 800.00 |" in result.response_text
    assert "550" not in result.response_text and "长沙" not in result.response_text
