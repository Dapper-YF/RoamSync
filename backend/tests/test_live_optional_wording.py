from types import SimpleNamespace

from app.conversation_candidate.dialogue import ambiguity_question
from app.conversation_candidate.edit_scope import editable_days
from app.planning_continuation import candidate_adjustment_requested


def draft():
    return SimpleNamespace(plan=SimpleNamespace(days=[SimpleNamespace(day_index=n,items=[
        SimpleNamespace(kind='visit',name=name) for name in names])
        for n,names in [(1,['拙政园','平江路']),(2,['留园','山塘街'])]]))


def test_optional_intention_and_future_replacement_are_separate_actions():
    message='把怡园记作第二天的备选，想去时再替换，别排进正式时间表。其他安排不变，也先不保存。'
    assert candidate_adjustment_requested(message)
    assert editable_days(message,{1,2}) == {2}
    assert ambiguity_question(message,draft()) is None


def test_future_replacement_alone_has_no_current_edit_permission():
    assert not candidate_adjustment_requested('想去时再替换')
    assert not candidate_adjustment_requested('以后再替换第二天的景点')
    assert not candidate_adjustment_requested('如果把怡园记作第二天的备选')


def test_present_replacement_still_requires_the_actual_target():
    message='把怡园记作第二天的备选，现在再替换一个景点'
    assert ambiguity_question(message,draft()) is not None
    assert ambiguity_question('第二天换一个景点',draft()) is not None
