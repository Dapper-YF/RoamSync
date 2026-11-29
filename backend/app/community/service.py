from datetime import UTC, datetime, time
from decimal import Decimal
import hashlib
import json
import re

from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.arrangement_service import validate_current_arrangement
from app.database import (
    Activity, DayPlan, PlaceCandidate, RouteLeg, SourceRecord, Trip, TripArrangementItem,
    TripExecution, TripPreferences,
)
from app.day_availability import effective_day_window
from app.formal_write import lock_trip
from app.map_transport import MapProviderError
from app.maps_service import validate_day_time_bounds
from app.place_content.images import CATALOG, MEDIA
from .contracts import ConfirmImport, ImportRequest, ShareRequest
from .models import CommunityImport, CommunityPost
from .governance import member_profile, visible_post

UNKNOWN_COST_NOTE = "这条分享未提供费用估算。"


def fail(status: int, message: str):
    return HTTPException(status, detail=message)


def city_name(value: str) -> str:
    return value.strip().removesuffix("市")


def minutes(value: time) -> int:
    return value.hour * 60 + value.minute


def clock(value: int) -> time:
    return time(*divmod(value, 60))


COVERS = {
    photo["assets"]["480"]["filename"]: (entry, photo)
    for entry in CATALOG for photo in entry["files"]
}


def public_cover(filename):
    match = COVERS.get(filename)
    if match is None or not (MEDIA / filename).is_file():
        return None
    _, photo = match
    return {
        "filename": filename, "title": photo["caption"], "author": photo["author"],
        "url": photo["source_url"], "license": photo["license"], "license_url": photo["license_url"],
        "changes": photo["changes"],
    }


def post_view(post, bookmarked=False, owner=None):
    stops = [public_stop(stop) for stop in post.stops]
    span = max((stop["offset_minutes"] + stop["duration_minutes"] for stop in stops), default=None)
    return {
        "id": post.id, "kind": post.kind, "title": post.title, "body": post.body,
        "author": post.author, "avatar": post.avatar or 0, "city": post.city, "cover": public_cover(post.cover),
        "stops": stops, "duration_minutes": span - stops[0]["offset_minutes"] if span is not None else None,
        "sample": post.owner_id is None and post.status != "withdrawn", "bookmarked": bookmarked,
        "can_withdraw": owner is not None and owner == post.owner_id and post.status != "withdrawn",
        "status": post.status or "published", "version": post.version or 1, "revision": post.revision or 1,
        "media_ids": post.media_ids or [],
    }


def public_stop(stop):
    fields = ("name", "category", "longitude", "latitude", "offset_minutes", "duration_minutes", "cost_fen")
    return {key: stop[key] for key in fields}


async def owned_day(db: AsyncSession, owner, day_id, *, lock=False):
    match = (await db.execute(
        select(DayPlan, Trip).join(Trip).where(DayPlan.id == day_id, Trip.owner_id == owner)
    )).one_or_none()
    if match is None:
        raise fail(404, "找不到这一天的行程。")
    day, trip = match
    if lock:
        trip = await lock_trip(db, trip.id)
        day = await db.get(DayPlan, day_id, populate_existing=True)
        if day is None or day.trip_id != trip.id or trip.owner_id != owner:
            raise fail(404, "找不到这一天的行程。")
    return day, trip


async def draft_post(db: AsyncSession, owner, data: ShareRequest, *, lock=False):
    city = city_name(data.city)
    if not city:
        raise fail(422, "请填写城市。")
    stops = []
    if data.kind == "route":
        if not data.day_id or not data.activity_ids:
            raise fail(422, "请至少选择一个站点。")
        day, trip = await owned_day(db, owner, data.day_id, lock=lock)
        city = city_name(trip.destination)
        if not city or len(city) > 100:
            raise fail(422, "请将行程城市设置为 1 到 100 个字符。")
        if data.share_costs and trip.currency != "CNY":
            raise fail(422, "目前仅支持分享人民币费用。取消公开费用后可继续分享。")
        rows = (await db.execute(
            select(Activity, PlaceCandidate, SourceRecord)
            .join(PlaceCandidate, PlaceCandidate.id == Activity.place_candidate_id)
            .join(SourceRecord, SourceRecord.id == PlaceCandidate.source_record_id)
            .where(Activity.day_plan_id == day.id, Activity.id.in_(data.activity_ids), Activity.status != "skipped")
            .order_by(Activity.scheduled_time, Activity.position)
        )).all()
        if len(rows) != len(data.activity_ids):
            raise fail(422, "部分站点已变化，请重新选择。")
        first = minutes(rows[0][0].scheduled_time)
        for activity, place, source in rows:
            provider_id = amap_id(place, source)
            if is_accommodation(trip, place, activity, provider_id):
                raise fail(422, "请从分享中移除住宿站点。")
            if not (-180 <= place.longitude <= 180 and -90 <= place.latitude <= 90):
                raise fail(422, "部分站点缺少有效的地点坐标。")
            has_cost = activity.estimated_cost_fen != 0 or activity.note != UNKNOWN_COST_NOTE
            stops.append({
                "name": place.name, "category": place.category, "longitude": float(place.longitude),
                "latitude": float(place.latitude), "offset_minutes": minutes(activity.scheduled_time) - first,
                "duration_minutes": activity.duration_minutes, "provider_id": provider_id,
                "cost_fen": ((activity.estimated_cost_fen + 50) // 100 * 100) if data.share_costs and has_cost else None,
            })
    elif data.day_id or data.activity_ids:
        raise fail(422, "请选择路线类型来分享行程站点。")
    if data.cover and (not public_cover(data.cover) or city_name(COVERS[data.cover][0]["city"]) != city):
        raise fail(422, "请选择这座城市的封面。")
    return dict(owner_id=owner, kind=data.kind, title=data.title, body=data.body,
                author=data.author, city=city, cover=data.cover, stops=stops,
                media_ids=[str(media_id) for media_id in data.media_ids])


def amap_id(place, source):
    match = re.fullmatch(r"amap-(B[A-Za-z0-9]{5,24})", place.slug)
    if match and source.provider.lower().startswith("amap"):
        return match.group(1)
    match = re.fullmatch(r"https://www\.amap\.com/(?:search\?id=|place/)(B[A-Za-z0-9]{5,24})", source.url)
    return match.group(1) if match else None


def is_accommodation(trip, place, activity, provider_id):
    names = {name.strip().casefold() for name in (place.name, activity.custom_name) if name}
    accommodation = {name.strip().casefold() for name in (trip.accommodation, trip.accommodation_address) if name}
    if names & accommodation or provider_id is not None and provider_id == trip.accommodation_poi_id:
        return True
    return (
        trip.accommodation_longitude is not None and trip.accommodation_latitude is not None
        and abs(place.longitude - trip.accommodation_longitude) < Decimal("0.0001")
        and abs(place.latitude - trip.accommodation_latitude) < Decimal("0.0001")
    )


def stop_slug(stop):
    identity = stop.get("provider_id") or f'{stop["name"]}|{stop["longitude"]:.6f}|{stop["latitude"]:.6f}'
    return "community-" + hashlib.sha256(identity.encode()).hexdigest()[:32]


def same_place(stop, place, source):
    return place.slug == stop_slug(stop) or (stop.get("provider_id") is not None and stop["provider_id"] == amap_id(place, source)) or (
        place.name == stop["name"] and abs(float(place.longitude) - stop["longitude"]) < 0.0004
        and abs(float(place.latitude) - stop["latitude"]) < 0.0004
    )


async def import_preview(db, post, day, trip, data: ImportRequest):
    if post.kind != "route" or not post.stops:
        raise fail(422, "这条分享没有可加入的路线。")
    if city_name(trip.destination) != post.city or trip.archived_at is not None:
        raise fail(422, "请选择同城且未归档的行程。")
    indices = sorted(set(data.stop_indices))
    if len(indices) != len(data.stop_indices) or indices[0] < 0 or indices[-1] >= len(post.stops):
        raise fail(422, "请选择有效的站点。")
    if data.start_time.tzinfo or data.start_time.second or data.start_time.microsecond:
        raise fail(422, "请选择精确到分钟的开始时间。")
    rows = (await db.execute(
        select(Activity, PlaceCandidate, SourceRecord, DayPlan.id)
        .join(PlaceCandidate, PlaceCandidate.id == Activity.place_candidate_id)
        .join(SourceRecord, SourceRecord.id == PlaceCandidate.source_record_id)
        .join(DayPlan, DayPlan.id == Activity.day_plan_id).where(DayPlan.trip_id == trip.id)
    )).all()
    items = (await db.execute(select(TripArrangementItem, PlaceCandidate, SourceRecord)
        .outerjoin(PlaceCandidate, TripArrangementItem.place_id == PlaceCandidate.id)
        .outerjoin(SourceRecord, SourceRecord.id == PlaceCandidate.source_record_id)
        .where(TripArrangementItem.trip_id == trip.id, TripArrangementItem.kind != "cancelled")
    )).all()
    preferences = await db.get(TripPreferences, trip.id)
    bounds = effective_day_window(day, preferences) if preferences else (day.available_start_time, day.available_end_time)
    conflicts = []
    if await db.scalar(select(TripExecution.id).where(
        TripExecution.trip_id == trip.id, TripExecution.status.in_(["in_progress", "paused"])
    )):
        conflicts.append("行程正在执行中，请通过行程调整处理。")
    start = minutes(data.start_time)
    offset = post.stops[indices[0]]["offset_minutes"]
    scheduled = []
    previous_end = start
    for index in indices:
        stop = post.stops[index]
        left = start + stop["offset_minutes"] - offset
        right = left + stop["duration_minutes"]
        label = stop["name"]
        if any(stop_slug(stop) == stop_slug(other) or (
            stop["name"] == other["name"] and abs(stop["longitude"] - other["longitude"]) < 0.0004
            and abs(stop["latitude"] - other["latitude"]) < 0.0004
        ) for other in scheduled):
            conflicts.append(f"「{label}」在所选站点中重复。")
        scheduled.append({**stop, "index": index, "start_minute": left})
        if right > 24 * 60 or (bounds[0] is not None and (left < minutes(bounds[0]) or right > minutes(bounds[1]))):
            conflicts.append(f"「{label}」超出当天可用时间。")
        if left < previous_end:
            conflicts.append(f"「{label}」与前一个所选站点重叠。")
        previous_end = right
        for activity, place, source, day_id in rows:
            if same_place(stop, place, source):
                conflicts.append(f"「{label}」已经在这次行程里。")
            elif day_id == day.id and left < minutes(activity.scheduled_time) + activity.duration_minutes and right > minutes(activity.scheduled_time):
                conflicts.append(f"「{label}」与「{activity.custom_name or place.name}」时间重叠。")
        for item, place, source in items:
            if place and same_place(stop, place, source):
                conflicts.append(f"「{label}」已在行程事项中。")
            if (item.kind == "free_window" and item.day_date == day.date
                and left < minutes(item.end_time) and right > minutes(item.start_time)):
                conflicts.append(f"「{label}」与保留的空闲时间重叠。")
    planned = sum(a.estimated_cost_fen for a, _, _, day_id in rows if day_id == day.id and a.status != "skipped")
    added = sum(stop["cost_fen"] or 0 for stop in scheduled)
    if trip.currency != "CNY":
        conflicts.append("目前仅支持导入人民币行程。")
    return {
        "version": trip.version, "date": day.date.isoformat(), "stops": scheduled,
        "conflicts": list(dict.fromkeys(conflicts)), "added_fen": added, "planned_fen": planned + added,
        "daily_budget_fen": trip.daily_budget_fen, "unknown_costs": sum(s["cost_fen"] is None for s in scheduled),
    }


async def confirm_import(db, owner, post_id, data: ConfirmImport, *, base_path=""):
    # Account retirement locks the same profile before its posts and trips.
    await member_profile(db, owner, lock=True)
    encoded = json.dumps({"post": str(post_id), **data.model_dump(mode="json")}, sort_keys=True)
    fingerprint = hashlib.sha256(encoded.encode()).hexdigest()
    existing = await db.get(CommunityImport, (owner, data.request_id))
    if existing is not None:
        return import_receipt(existing, fingerprint)
    day, trip = await owned_day(db, owner, data.day_id, lock=True)
    receipt = await db.scalar(insert(CommunityImport).values(
        owner_id=owner, request_id=data.request_id, fingerprint=fingerprint, result={},
    ).on_conflict_do_nothing(index_elements=["owner_id", "request_id"]).returning(CommunityImport))
    if receipt is None:
        return import_receipt(await db.get(CommunityImport, (owner, data.request_id)), fingerprint)
    if trip.version != data.expected_version:
        raise fail(409, "行程已变化，请重新预览。")
    post = await visible_post(db, post_id, lock=True)
    preview = await import_preview(db, post, day, trip, data)
    if preview["conflicts"]:
        raise fail(409, preview["conflicts"][0])

    activities = list((await db.scalars(select(Activity).where(Activity.day_plan_id == day.id))).all())
    positions = {a.id: a.position for a in activities}
    position = max(positions.values(), default=-1) + 1
    source = SourceRecord(trip_id=trip.id, title=f"RoamSync 发现 · {post.title}",
                          url=f"{base_path}/discover/{post.id}", provider="RoamSync community",
                          queried_at=datetime.now(UTC), confidence="medium")
    db.add(source)
    await db.flush()
    added = []
    for index, stop in enumerate(preview["stops"]):
        slug = stop_slug(stop)
        place = await db.scalar(select(PlaceCandidate).where(PlaceCandidate.trip_id == trip.id, PlaceCandidate.slug == slug))
        if place is None:
            place = PlaceCandidate(
                trip_id=trip.id, source_record_id=source.id, slug=slug, name=stop["name"], category=stop["category"],
                neighborhood=post.city, description="", longitude=Decimal(str(stop["longitude"])), latitude=Decimal(str(stop["latitude"])),
                suggested_duration_minutes=stop["duration_minutes"], estimated_cost_fen=stop["cost_fen"] or 0, rating=0,
            )
            db.add(place)
            await db.flush()
        activity = Activity(
            day_plan_id=day.id, place_candidate_id=place.id, scheduled_time=clock(stop["start_minute"]),
            duration_minutes=stop["duration_minutes"], estimated_cost_fen=stop["cost_fen"] or 0,
            position=position + index, schedule_locked=True,
            note=UNKNOWN_COST_NOTE if stop["cost_fen"] is None else None,
        )
        db.add(activity)
        added.append(activity)
    await db.flush()
    ordered = sorted(activities + added, key=lambda a: (a.scheduled_time, a.position))
    shift = position + len(added) + 1
    for activity in ordered:
        activity.position += shift
    await db.flush()
    for index, activity in enumerate(ordered):
        activity.position = index
        if activity.id in positions and positions[activity.id] != index:
            activity.version += 1
    # Previously computed legs describe the old stop order. Keep all user times.
    await db.execute(delete(RouteLeg).where(RouteLeg.day_plan_id == day.id))
    await db.flush()
    await validate_current_arrangement(db, trip.id)
    try:
        await validate_day_time_bounds(db, day.id)
    except MapProviderError as exc:
        raise fail(exc.status_code, str(exc)) from exc
    trip.version += 1
    receipt.result = {"trip_id": str(trip.id), "day_id": str(day.id), "count": len(added)}
    await db.commit()
    return receipt.result


def import_receipt(receipt, fingerprint):
    if receipt is None or receipt.fingerprint != fingerprint:
        raise fail(409, "这次确认已用于另一份安排，请重新预览。")
    return receipt.result
