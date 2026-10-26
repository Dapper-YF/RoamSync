"""Pure command tests: no DB connection or formal itinerary fixture writes."""
import asyncio
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.database import Trip
from app.formal_write import FormalWriteConflictError
from app.repository import TripNotFoundError
from app import trip_management_api as management


@pytest.mark.parametrize("archived", [False, True])
def test_archive_restore_uses_formal_trip_lock_and_advances_version(monkeypatch, archived):
    trip = SimpleNamespace(archived_at=datetime.now(UTC) if not archived else None, version=5)
    session = SimpleNamespace(commit=AsyncMock(), refresh=AsyncMock(), rollback=AsyncMock())
    get = AsyncMock(return_value=trip)
    lock = AsyncMock(return_value=trip)
    monkeypatch.setattr(management, "get_trip", get)
    monkeypatch.setattr(management, "lock_trip", lock)
    trip_id = uuid4()
    assert asyncio.run(management.set_trip_archived(session, trip_id, 5, archived)) is trip
    lock.assert_awaited_once_with(session, trip_id, expected_version=5)
    assert trip.version == 6
    assert (trip.archived_at is not None) == archived
    session.commit.assert_awaited_once()
    session.refresh.assert_awaited_once_with(trip)
    session.rollback.assert_not_awaited()


def test_version_conflict_rolls_back_without_restoring(monkeypatch):
    trip = SimpleNamespace(archived_at=datetime.now(UTC), version=6)
    session = SimpleNamespace(commit=AsyncMock(), rollback=AsyncMock())
    monkeypatch.setattr(management, "get_trip", AsyncMock(return_value=trip))
    monkeypatch.setattr(management, "lock_trip", AsyncMock(side_effect=FormalWriteConflictError()))
    with pytest.raises(HTTPException) as caught:
        asyncio.run(management._command(session, uuid4(), management.TripArchiveCommand(version=5), False))
    assert caught.value.status_code == 409
    assert trip.archived_at is not None and trip.version == 6
    session.commit.assert_not_awaited()
    session.rollback.assert_awaited_once()


def test_missing_trip_returns_404(monkeypatch):
    session = SimpleNamespace(rollback=AsyncMock())
    monkeypatch.setattr(management, "get_trip", AsyncMock(side_effect=TripNotFoundError()))
    with pytest.raises(HTTPException) as caught:
        asyncio.run(management._command(session, uuid4(), management.TripArchiveCommand(version=1), False))
    assert caught.value.status_code == 404


def test_repeated_restore_does_not_invent_a_semantic_version(monkeypatch):
    trip = SimpleNamespace(archived_at=None, version=5)
    session = SimpleNamespace(commit=AsyncMock(), refresh=AsyncMock(), rollback=AsyncMock())
    monkeypatch.setattr(management, "get_trip", AsyncMock(return_value=trip))
    monkeypatch.setattr(management, "lock_trip", AsyncMock(return_value=trip))
    asyncio.run(management.set_trip_archived(session, uuid4(), 5, False))
    assert trip.version == 5


@pytest.mark.parametrize("offset,expected", [(10, "upcoming"), (0, "active"), (-10, "completed")])
def test_restored_status_is_derived_from_current_dates(offset, expected):
    today = datetime.now(UTC).date()
    trip = Trip(id=uuid4(), start_date=today + timedelta(days=offset), end_date=today + timedelta(days=offset), archived_at=None)
    assert trip.status == expected
