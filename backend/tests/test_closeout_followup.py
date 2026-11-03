import pytest
from app.conversation_candidate.commands import CandidateCommand, validate_command
from app.planning_continuation import candidate_adjustment_requested
from app.conversation_candidate.edit_scope import editable_days, explicit_item_withdrawn


def test_return_to_previous_garden_has_same_local_scope():
    message='还是把第二天的艺圃换回留园，第一天不动。只预览，不保存。'
    assert candidate_adjustment_requested(message)
    assert editable_days(message,{1,2})=={2}
    assert explicit_item_withdrawn('艺圃',message)
    assert not explicit_item_withdrawn('留园',message)
    assert not candidate_adjustment_requested('不要把艺圃换回留园')


@pytest.mark.parametrize('message', ['确认，请把当前这份候选正式保存到我的安排。','请将这份行程保存到我的安排','正式保存当前候选'])
def test_explicit_disposal_form_save_is_current_authority(message):
    validate_command(CandidateCommand(action='adopt',source_quote=message),message)


@pytest.mark.parametrize('message', ['如果把当前这份候选正式保存会怎样？','不要把当前这份候选正式保存到我的安排','等我确认后把当前候选正式保存','请把当前这份候选正式保存到我的安排，但先别保存','请把候选改成三天再保存','请把另一份候选正式保存','他说“把当前候选正式保存”'])
def test_disposal_save_does_not_borrow_unsupported_authority(message):
    with pytest.raises(ValueError):
        validate_command(CandidateCommand(action='adopt',source_quote=message),message)
