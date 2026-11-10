"""Current-location navigation over the existing execution and session owners."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from zoneinfo import ZoneInfo
import hashlib
import uuid

from sqlalchemy import select

from app.database import Activity, ActivityExecution, DayPlan, NavigationDetectionState, NavigationSession, PlaceCandidate, Trip, TripExecution
from app.repository import TripNotFoundError
from app.schemas import NavigationStartResponse, TripExecutionStart
from app.trip_execution_service import get_trip_execution, start_trip_execution
from .providers import RoutingCoordinate, RoutingProviderError, RoutingRequest
from .session_service import LIVE_STATUSES, navigation_session_response
from .start_navigation import NavigationStartConflictError


@dataclass(frozen=True)
class StartFrame:
    version: int
    execution_id: uuid.UUID | None
    current_id: uuid.UUID | None
    current_status: str | None
    target_id: uuid.UUID
    longitude: float
    latitude: float
    planned_arrival: datetime
    city: str
    mode: str
    live_id: uuid.UUID | None
    live_state_version: int | None


async def read_frame(db, trip_id, payload, *, lock=False):
    query = select(Trip).where(Trip.id == trip_id).execution_options(populate_existing=True)
    trip = await db.scalar(query.with_for_update() if lock else query)
    if trip is None:
        raise TripNotFoundError
    if trip.version != payload.expected_itinerary_version:
        raise NavigationStartConflictError('正式行程已经更新，请刷新后重新开始导航')
    execution = await db.scalar(select(TripExecution).where(TripExecution.trip_id == trip_id).execution_options(populate_existing=True))
    if execution and execution.status != 'in_progress':
        raise NavigationStartConflictError('请先恢复正在进行的旅行；已结束旅行不能重新开始导航')
    rows = list((await db.execute(select(Activity, DayPlan, PlaceCandidate)
        .join(DayPlan, Activity.day_plan_id == DayPlan.id)
        .join(PlaceCandidate, Activity.place_candidate_id == PlaceCandidate.id)
        .where(DayPlan.trip_id == trip_id).order_by(DayPlan.position, Activity.position))).tuples())
    statuses = {row.activity_id: row.status for row in (await db.scalars(select(ActivityExecution)
        .where(ActivityExecution.trip_execution_id == execution.id))).all()} if execution else {}
    current_id = execution.current_activity_id if execution else (rows[0][0].id if rows else None)
    index = next((i for i, row in enumerate(rows) if row[0].id == current_id), None)
    if index is None:
        raise NavigationStartConflictError('当前正式行程没有尚未完成的目标')
    current_status = statuses.get(current_id, 'pending')
    if current_status in {'arrived','in_progress','completed','skipped'}:
        index = next((i for i in range(index+1, len(rows)) if statuses.get(rows[i][0].id, 'pending') not in {'completed','skipped'}), None)
    if index is None:
        raise NavigationStartConflictError('当前正式行程没有下一站')
    target, day, place = rows[index]
    if target.id != payload.expected_target_activity_id:
        raise NavigationStartConflictError('当前导航目标已经变化，请重读行程后确认下一站')
    live_query = select(NavigationSession).where(NavigationSession.trip_execution_id == execution.id,
        NavigationSession.status.in_(LIVE_STATUSES)).execution_options(populate_existing=True) if execution else None
    live = await db.scalar(live_query.with_for_update() if lock else live_query) if live_query is not None else None
    if live and (live.itinerary_version != trip.version or live.to_activity_id != target.id):
        raise NavigationStartConflictError('已有其他目标的导航，请先停止原导航并确认当前目标')
    frame = StartFrame(trip.version, execution.id if execution else None, current_id, current_status,
        target.id, float(place.longitude), float(place.latitude),
        datetime.combine(day.date, target.scheduled_time, tzinfo=ZoneInfo(trip.timezone)), trip.destination,
        payload.travel_mode or day.route_mode or 'walk', live.id if live else None, live.state_version if live else None)
    return frame, live


def validate_fix(fix):
    if fix.observed_at.tzinfo is None or not -5 <= (datetime.now(UTC)-fix.observed_at.astimezone(UTC)).total_seconds() <= 120:
        raise NavigationStartConflictError('当前位置已过期，请重新获取真实定位后开始导航')


async def reject_closed_replay(db, trip_id, fingerprint):
    closed = await db.scalar(select(NavigationSession.id).where(
        NavigationSession.trip_id == trip_id,
        NavigationSession.provider_metadata['start_request_fingerprint'].as_string() == fingerprint,
        NavigationSession.status.notin_(LIVE_STATUSES),
    ).limit(1))
    if closed:
        raise NavigationStartConflictError('这次导航已经结束，请重新定位后发起新的导航')


async def reject_older_start(db, trip_id, fix, live):
    newer = await db.scalar(select(NavigationSession.id).where(
        NavigationSession.trip_id == trip_id,
        NavigationSession.from_activity_id.is_(None),
        NavigationSession.planned_departure_at >= fix.observed_at,
    ).limit(1))
    if newer or (live and live.last_location_at and live.last_location_at > fix.observed_at):
        raise NavigationStartConflictError('已有更新的导航或定位，请重新获取当前位置')


async def start_from_current_location(db, trip_id, payload, provider):
    fix = payload.origin
    validate_fix(fix)
    fingerprint = hashlib.sha256(payload.model_dump_json().encode()).hexdigest()
    before, live = await read_frame(db, trip_id, payload)
    await reject_closed_replay(db, trip_id, fingerprint)
    if live and live.provider_metadata.get('start_request_fingerprint') == fingerprint:
        return NavigationStartResponse(navigation_session=navigation_session_response(live),
            execution=await get_trip_execution(db, trip_id), resumed=True)
    await reject_older_start(db, trip_id, fix, live)
    await db.rollback()
    if provider is None:
        raise RoutingProviderError('实时路线服务不可用')
    request = RoutingRequest(origin=RoutingCoordinate(fix.position.longitude, fix.position.latitude),
        destination=RoutingCoordinate(before.longitude,before.latitude), travel_mode=before.mode,
        departure_at=datetime.now(UTC), coordinate_system=fix.coordinate_system, city=before.city,
        origin_observed_at=fix.observed_at, origin_accuracy_meters=fix.accuracy_meters, origin_source=fix.source)
    # No execution/session is created until the real route succeeds. Network IO
    # holds no database lock. The complete execution/target frame is checked again.
    result = await provider.route(request)
    validate_fix(fix)
    after, live = await read_frame(db, trip_id, payload, lock=True)
    await reject_closed_replay(db, trip_id, fingerprint)
    if live and live.provider_metadata.get('start_request_fingerprint') == fingerprint:
        return NavigationStartResponse(navigation_session=navigation_session_response(live),
            execution=await get_trip_execution(db, trip_id), resumed=True)
    await reject_older_start(db, trip_id, fix, live)
    if after != before:
        raise NavigationStartConflictError('导航查询期间行程或执行状态发生变化，本次路线未写入')
    if after.execution_id is None:
        await start_trip_execution(db, trip_id, TripExecutionStart(), commit=False)
        execution = await db.scalar(select(TripExecution).where(TripExecution.trip_id == trip_id))
        execution_id = execution.id
    else:
        execution_id = after.execution_id
    resumed = live is not None
    navigation = live or NavigationSession(trip_id=trip_id, trip_execution_id=execution_id,
        itinerary_version=after.version, to_activity_id=after.target_id, status='active')
    navigation.from_activity_id = None
    navigation.formal_route_leg_id = None
    navigation.travel_mode = after.mode
    navigation.coordinate_system = 'gcj02'
    navigation.origin_longitude, navigation.origin_latitude = fix.position.longitude,fix.position.latitude
    navigation.destination_longitude, navigation.destination_latitude = after.longitude,after.latitude
    navigation.planned_departure_at = fix.observed_at
    navigation.planned_arrival_at = after.planned_arrival
    navigation.current_eta = result.eta
    navigation.remaining_distance_meters = result.distance_meters
    navigation.current_duration_minutes = result.duration_minutes
    navigation.remaining_duration_seconds = result.duration_minutes*60
    navigation.provider = result.provider
    navigation.provider_metadata = {**result.provider_metadata, 'start_request_fingerprint':fingerprint,
        'origin_kind':'current_location', 'origin_observed_at':fix.observed_at.isoformat()}
    navigation.route_path = [[p.longitude,p.latitude] for p in result.path]
    navigation.last_location_longitude, navigation.last_location_latitude = fix.position.longitude,fix.position.latitude
    navigation.last_location_accuracy_meters, navigation.last_location_at = fix.accuracy_meters,fix.observed_at
    navigation.observation_source = 'real_gps'
    navigation.navigation_status = None
    navigation.status = 'active'
    if resumed:
        navigation.route_revision += 1
        navigation.state_version += 1
    else:
        db.add(navigation)
        await db.flush()
        db.add(NavigationDetectionState(navigation_session_id=navigation.id,itinerary_version=after.version))
    await db.commit()
    await db.refresh(navigation)
    return NavigationStartResponse(navigation_session=navigation_session_response(navigation),
        execution=await get_trip_execution(db,trip_id),resumed=resumed)
