from datetime import time
from types import SimpleNamespace
from app.day_availability import effective_day_window
import asyncio
from datetime import date
from unittest.mock import AsyncMock
import pytest


def test_day_override_and_global_fallback_are_distinct():
    preferences = SimpleNamespace(daily_start_time=time(9), daily_end_time=time(18))
    first = SimpleNamespace(available_start_time=None, available_end_time=None)
    second = SimpleNamespace(available_start_time=time(13), available_end_time=time(17))
    assert effective_day_window(first, preferences) == (time(9), time(18))
    assert effective_day_window(second, preferences) == (time(13), time(17))
    preferences.daily_end_time = time(20)
    assert effective_day_window(first, preferences) == (time(9), time(20))
    assert effective_day_window(second, preferences) == (time(13), time(17))


def test_materialization_and_pre_accept_verification_preserve_each_day():
    from app.draft_promotion.materialize import bind_day_windows
    from app.draft_promotion.contracts import PromotionError
    first, second = date(2026, 12, 1), date(2026, 12, 2)
    plan = SimpleNamespace(constraints=SimpleNamespace(daily_start_time=time(9), daily_end_time=time(18)),
        day_constraints=[SimpleNamespace(day_date=first, start_time=time(9), end_time=time(18), transport_mode=None),
                         SimpleNamespace(day_date=second, start_time=time(13), end_time=time(17), transport_mode=None)])
    rows = [SimpleNamespace(date=d, available_start_time=None, available_end_time=None) for d in (first, second)]
    session = SimpleNamespace(scalars=AsyncMock(return_value=SimpleNamespace(all=lambda: rows)), flush=AsyncMock())
    asyncio.run(bind_day_windows(session, plan, None))
    assert rows[0].available_start_time is None
    assert (rows[1].available_start_time, rows[1].available_end_time) == (time(13), time(17))
    asyncio.run(bind_day_windows(session, plan, None, verify=True))
    rows[1].available_end_time = time(18)
    with pytest.raises(PromotionError):
        asyncio.run(bind_day_windows(session, plan, None, verify=True))
