import pytest

from app.planning_continuation import candidate_adjustment_requested, requested_transport


@pytest.mark.parametrize('message', [
    '别改成公交', '不能改成公交', '不要改成公交', '不改成公交',
    '不再改成公交', '能不能不要改成公交', '请不要选择公共交通',
    '如果改成公交', '朋友说改成公交', '“改成公交”',
])
def test_refusal_or_noncurrent_transport_never_authorizes_adjustment(message):
    assert requested_transport(message) is None
    assert not candidate_adjustment_requested(message)


@pytest.mark.parametrize('message', [
    '能不能改成公交', '可不可以改成公交', '请帮我改成公交',
    '全程公交', '改成公交，景点保持不变',
])
def test_affirmative_transport_request_starts_adjustment(message):
    assert requested_transport(message) == 'transit'
    assert candidate_adjustment_requested(message)


@pytest.mark.parametrize('message', [
    '别删掉花果山', '不能再加一个景点', '不要把花果山换成海州古城',
    '能不能不要再加一个景点',
])
def test_edit_fallback_does_not_bypass_refusal(message):
    assert not candidate_adjustment_requested(message)


def test_mixed_request_grants_only_affirmative_mode():
    message = '不要改成公交，改成自驾'
    assert requested_transport(message) == 'driving'
    assert candidate_adjustment_requested(message)


def test_polite_scoped_add_still_starts_adjustment():
    assert candidate_adjustment_requested('能不能在第二天再加一个景点？第一天保持不变')
