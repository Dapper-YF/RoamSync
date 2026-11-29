"""Zero-price wording cannot acquire source authority from general prose."""
import pytest

from app.companion_answer_reliability import control_model_text, control_draft, unsupported_advice
from app.companion_contracts import CompanionDraft, SuggestionDraft


@pytest.mark.parametrize('text',[
    '颐和路一带散步本身就是体验，不需要门票。',
    '这里免费开放。','参观免票。','门票全免。','无需购票。','无须买门票。',
    '参观不用花钱。','这里不收费。','入场费为零。','这是零门票的选择。',
    '通常免费。','据说免票。','可能不需要门票。',
    '营业时间需要核实，但参观免费。',
    '不能确认营业时间，这里无需付费。',
])
def test_unsourced_zero_price_assertions_are_filtered(text):
    result=control_model_text(text,'介绍当地建筑和街区体验')
    assert 'output_unverified_price' in result.issues
    assert not result.text


@pytest.mark.parametrize('text',[
    '请核实是否免票。','无法确认是否免费开放。','这里免费吗？',
    '是否免票还需核实。','免费政策需要核实。',
    '如果这里免费开放，可以再决定是否进去。','不一定免费。',
    '需要核实是否无需购票。','我喜欢自由散步。',
    '可以在街上观察不同屋顶和院墙。',
])
def test_questions_conditions_and_unrelated_culture_survive(text):
    assert control_model_text(text,'建筑体验').text==text


def test_actual_bad_case_keeps_independent_cultural_advice():
    result=control_model_text('梧桐树下的公馆可作为建筑观察方向。散步本身就是体验，不需要门票。也可以比较中式和欧式屋顶。',
        '介绍南京的建筑和老街体验，先聊聊，不用排行程。')
    assert '不需要门票' not in result.text
    assert '梧桐树' in result.text and '比较中式和欧式屋顶' in result.text


def test_unverified_suggestion_surfaces_do_not_keep_free_entry_claims():
    draft=CompanionDraft(response_text='可以观察院落的建筑外观。',suggestions=[
        SuggestionDraft(suggestion_type='place',title='颐和路公馆区',summary='免费开放。',reasons=['无需购票。'])])
    result,issues=control_draft(draft,'介绍建筑体验')
    assert 'output_unverified_price' in issues
    assert result.response_text=='可以观察院落的建筑外观。' and not result.suggestions
    assert not unsupported_advice(result.response_text)
