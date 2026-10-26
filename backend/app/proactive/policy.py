"""Pure scope and automatic-adoption policy, independent of model prose."""
import hashlib
import json
import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo


def fingerprint(trip_version, kind, conditions):
    # Retrieval timestamps and record IDs are audit data, not material changes.
    return hashlib.sha256(json.dumps([trip_version, kind, conditions], sort_keys=True,
        ensure_ascii=False, separators=(",", ":"), default=str).encode()).hexdigest()


def activity_start(item, day_date, timezone):
    return datetime.fromisoformat(f"{day_date}T{str(item['scheduled_time'])[:8]}").replace(tzinfo=ZoneInfo(timezone))


def protected(item, day_date, timezone, now, execution_ids=()):
    return (str(item["id"]) in set(execution_ids) or item.get("schedule_locked")
        or item.get("status") != "planned" or item.get("importance") == "must_do"
        or item.get("can_skip") is False or activity_start(item, day_date, timezone) <= now
        # The legacy model has no structured reservation field; positive or
        # ambiguous reservation notes stay protected, never inferred as free.
        or bool(re.search(r"预约|预订|訂|reservation|booking|ticket", str(item.get("note") or ""), re.I)))


def scope_errors(review, affected, current, timezone, now, execution_ids=(), *, undo=False):
    errors = []
    allowed = {str(item["id"]): item for item in affected}
    if not review.get("complete"):
        return ["修改前后信息不完整，请重新生成预览"]
    for change in review.get("changes", []):
        before, after = change.get("before"), change.get("after")
        key = str((before or {}).get("activity_id") or "")
        if not before or key not in allowed or key not in current:
            errors.append("建议超出已核实的活动范围")
            continue
        row = current[key]
        if protected(row, row["date"], timezone, now, execution_ids):
            errors.append("活动已开始、已保护或含预约信息，不能主动调整")
        if after and (after["date"] != before["date"] or
            datetime.fromisoformat(f"{after['date']}T{after['time']}").replace(tzinfo=ZoneInfo(timezone)) <= now):
            errors.append("建议改变日期或移到了已开始的时段")
    return sorted(set(errors))


def automatic_blockers(review, affected, current, timezone, now, execution_ids=(), *, approved_places=(), verified=None):
    errors = scope_errors(review, affected, current, timezone, now, execution_ids)
    if not review.get("changes"):
        errors.append("没有可采用的实质变化")
    for change in review.get("changes", []):
        before, after = change.get("before"), change.get("after")
        if not before or not after:
            errors.append("新增或删除活动需要手动确认")
            continue
        if (before["date"] != after["date"] or before["duration_minutes"] != after["duration_minutes"]
            or before["estimated_cost_fen"] != after["estimated_cost_fen"] or before["locked"] != after["locked"]):
            errors.append("自动授权仅包含同日排序或已认可备选替换")
        if before["place_id"] != after["place_id"] and after["place_id"] not in set(approved_places):
            errors.append("替代地点尚未经你明确认可")
    # A schedule estimate is not a verified ticket price or final route cost.
    # Only a server-created receipt, never a model/body boolean, may certify it.
    proof = verified or {}
    for key, label in (("cost", "费用"), ("opening", "开放时间"), ("constraints", "旅行约束")):
        receipt = proof.get(key) or {}
        try:
            expires = datetime.fromisoformat(receipt["expires_at"])
            valid = receipt.get("verified") is True and expires > now and expires.tzinfo is not None
        except (KeyError, TypeError, ValueError):
            valid = False
        if not valid:
            errors.append(f"{label}尚未核实，保留人工预览")
    return sorted(set(errors))


def zero_cost_reorder(review, before_snapshot, proposed_snapshot):
    """A permutation of existing visits has no new ticket purchase.

    Provider-backed walking legs carry no transport fare. This certifies only
    zero incremental expenditure, never that baseline estimates are actuals.
    """
    changes = review.get("changes") or []
    if not changes:
        return False
    for change in changes:
        a, b = change.get("before"), change.get("after")
        if not a or not b or any(a[key] != b[key] for key in
            ("activity_id", "place_id", "date", "duration_minutes", "estimated_cost_fen", "locked")):
            return False
    # Moving one existing visit past an unchanged peer is also reordering;
    # its new clock time need not be an old slot. Pure shifts without a change
    # of visit order do not gain automatic authority.
    old_days = {day["date"]: {str(item["id"]): str(item["scheduled_time"])[:5]
        for item in day.get("activities", [])} for day in before_snapshot.get("days", [])}
    new_days = {day: dict(items) for day, items in old_days.items()}
    for change in changes:
        new_days.get(change["after"]["date"], {})[str(change["after"]["activity_id"])] = change["after"]["time"]
    if not any(sorted(items, key=lambda key:(items[key], key)) != sorted(new_days[day], key=lambda key:(new_days[day][key], key))
        for day, items in old_days.items()):
        return False
    if any(day.get("route_mode") != "walk" for day in before_snapshot.get("days", []) if day["date"] in {c["before"]["date"] for c in changes}):
        return False
    legs = proposed_snapshot.get("route_legs") or []
    return bool(legs) and all(leg.get("mode") == "walk" and leg.get("is_estimated") is False
        and leg.get("provider") in {"amap", "AMap Route 2.0"} for leg in legs)


def forecast_condition(results):
    """Mirror the existing >=60% hourly rain rule without promising rain."""
    if not results or any(not r.usable_as_current or r.resolution_status != "resolved"
        or r.freshness_status != "fresh" or not r.selected_fact
        or r.selected_fact.nature != "provider_prediction" for r in results):
        return None
    probabilities = [r.value.precipitation_probability_percent for r in results]
    # Same _candidate_rain_risk fixed-window decision: at least one wet hour.
    return {"rain_risk": "elevated" if any(p >= 60 for p in probabilities) else "low",
        "hours": [r.requirement.time_scope.start.isoformat() for r in results],
        "rain_bands": ["elevated" if p >= 60 else "low" for p in probabilities],
        "max_probability": max(probabilities)}
