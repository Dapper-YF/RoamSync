"""Explicit, version-fenced archive and restore commands for the journey page."""
from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_session
from app.formal_write import FormalWriteConflictError, lock_trip
from app.repository import TripNotFoundError, get_trip
from app.schemas import TripResponse

router = APIRouter(prefix="/api/v1/trips", tags=["trips"])


class TripArchiveCommand(BaseModel):
    version: int = Field(ge=1)


async def set_trip_archived(session: AsyncSession, trip_id: UUID, version: int, archived: bool):
    """Use the existing Trip lock/version so all old candidates become stale."""
    try:
        await get_trip(session, trip_id)
        trip = await lock_trip(session, trip_id, expected_version=version)
        if (trip.archived_at is not None) != archived:
            trip.archived_at = datetime.now(UTC) if archived else None
            trip.version += 1
        await session.commit()
        await session.refresh(trip)
        # Trip.status is derived from its dates; never restore an old status.
        return trip
    except BaseException:
        await session.rollback()
        raise


async def _command(session, trip_id, payload, archived):
    try:
        return TripResponse.model_validate(await set_trip_archived(session, trip_id, payload.version, archived))
    except TripNotFoundError as exc:
        raise HTTPException(404, "旅行不存在") from exc
    except FormalWriteConflictError as exc:
        raise HTTPException(409, "旅行已在别处更新，请重新读取后核对。") from exc


@router.post("/{trip_id}/management/archive", response_model=TripResponse)
async def archive(trip_id: UUID, payload: TripArchiveCommand, session: AsyncSession = Depends(get_session)):
    return await _command(session, trip_id, payload, True)


@router.post("/{trip_id}/restore", response_model=TripResponse)
async def restore(trip_id: UUID, payload: TripArchiveCommand, session: AsyncSession = Depends(get_session)):
    return await _command(session, trip_id, payload, False)
