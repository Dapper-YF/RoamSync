import pytest

from app.conversation_candidate.edit_scope import current_action, editable_days, explicit_item_withdrawn


@pytest.mark.parametrize('message', [
    '能不能在第二天再加一个景点？第一天保持不变',
    '第二天能不能再加一个景点？第一天保持不变',
    '可不可以在第二天再加一个景点？第一天保持不变',
    '请在第二天再加一个景点，第一天保持原样',
])
def test_polite_add_edits_only_requested_day(message):
    assert editable_days(message, {1, 2}) == {2}


@pytest.mark.parametrize('message', [
    '第二天不能再加一个景点，第一天保持不变',
    '能不能不要在第二天再加一个景点，第一天保持不变',
    '第二天不希望再加一个景点，第一天保持不变',
    '如果第二天能不能再加一个景点，第一天保持不变',
    '朋友说第二天能不能再加一个景点，第一天保持不变',
    '“第二天能不能再加一个景点”，第一天保持不变',
])
def test_polite_form_does_not_authorize_negative_or_noncurrent_action(message):
    clause = message.split('，')[0]
    assert not current_action(message, clause, clause.index('再加'))


@pytest.mark.parametrize('message', ['能不能删掉花果山', '可不可以把花果山换成海州古城'])
def test_polite_named_withdrawal(message):
    assert explicit_item_withdrawn('花果山', message)


@pytest.mark.parametrize('message', [
    '能不能不要删掉花果山', '别把花果山换成海州古城',
    '如果能不能删掉花果山', '朋友说能不能删掉花果山', '“能不能删掉花果山”',
])
def test_named_withdrawal_keeps_refusals_and_provenance(message):
    assert not explicit_item_withdrawn('花果山', message)
