"""User-facing regressions, independent of provider fluency and task success."""
import pytest
from app.assistant_practical import practical_next_step
from app.companion_answer_reliability import control_model_text
from app.companion_recommendations import recommendation_scope
from app.companion_contracts import CompanionContext
from app.travel_goal_router import route_travel_goal
from app.answer_presentation import display_text

@pytest.mark.parametrize('message', [
    '我不想去太商业化的景点，苏州适合我吗？',
    '我累了，但想找个地方喝茶。',
    '不想去商场，园林呢？',
    '我想休息一下再出门。',
    '我不出门会不会错过展览？',
    '我不想去了，但朋友想去，怎么办？',
])
def test_exclusion_and_ambivalence_are_not_cancellation(message):
    assert practical_next_step(message,'attraction') != '那就先休息，不必再加一处。'

@pytest.mark.parametrize('message', ['我累了。','那就先不去了。','今天不出门了。','想休息。'])
def test_explicit_stop_is_respected(message):
    assert practical_next_step(message,'attraction') == '那就先休息，不必再加一处。'

@pytest.mark.parametrize('word', ['区别','差别','理由','特点'])
def test_distinguishing_places_requires_prose_not_theme_template(word):
    message=f'苏州推荐两个园林，想慢慢逛。说说具体{word}。'
    context=CompanionContext(current_message=message,current_destination='苏州',travel_goal=route_travel_goal(message,[]))
    assert recommendation_scope(context) is None

def test_independent_reason_survives_without_unsafe_route_claim():
    raw='我更倾向园林，因为你想看植物和造景。两个景点也顺路。营业时间还需要查询。'
    controlled=control_model_text(raw,'帮我选一个')
    displayed=display_text(controlled.text)
    assert '因为你想看植物和造景' in displayed
    assert '顺路' not in displayed
    assert 'output_unverified_route_or_effort' in controlled.issues

def test_dependent_claim_is_not_salvaged_as_a_conclusion():
    raw='因为步行10分钟就到，所以我推荐这个景点。'
    assert not control_model_text(raw,'选哪一个').text
