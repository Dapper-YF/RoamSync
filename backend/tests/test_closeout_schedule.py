from datetime import time
import pytest
from app.conversation_candidate.schedule_evidence import daily_window_source


@pytest.mark.parametrize('message', [
    '确认，2026年11月14日当天上午9:00到下午17:00。请现在生成这份候选行程，只预览，不正式保存。',
    '2026-11-14当天上午9点到下午5点',
    '游玩时间是上午9点到下午5点',
])
def test_explicit_daily_bounds_are_evidence_without_save_permission(message):
    assert daily_window_source(message,time(9),time(17))
    assert not daily_window_source(message,time(8),time(18))


@pytest.mark.parametrize('message', [
    '博物馆当天上午9点到下午5点',
    '如果当天上午9点到下午5点',
    '不要当天上午9点到下午5点',
    '当天上午9点到下午5点的要求取消',
    '上午去，下午再看情况',
])
def test_non_authoritative_daily_ranges_remain_rejected(message):
    assert not daily_window_source(message,time(9),time(17))
