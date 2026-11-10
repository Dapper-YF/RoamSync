"""One deterministic projection; no model, identity guesses or business writes."""
from datetime import datetime, timedelta
import math

from app.draft_promotion.preparation import digest
from app.place_content.images import project_images


def clock(value):
    return value.isoformat(timespec="minutes") if value is not None else None


def presentation_digest(value):
    # Status and saved-object navigation are server state, not candidate content.
    return digest({k: v for k, v in value.items() if k not in {
        "presentation_hash", "stage", "trip_id", "operation_id", "media_reuse"}})


def candidate_reply(view):
    """The card owns the full itinerary; chat gives its honest current status."""
    days=(datetime.fromisoformat(view['end_date'])-datetime.fromisoformat(view['start_date'])).days+1
    count=len(view['stops'])
    if view.get('blockers') or view.get('stage') != 'ready':
        text=f"已整理{view['city']}{days}天的调整草案，共{count}个地点。还有待解决的安排，暂不能保存；请查看行程卡中的提示继续调整。"
    else:
        text=f"已更新{view['city']}{days}天的行程，共{count}个地点，具体安排在行程卡中。尚未保存。"
    if view['change_summary']:
        text+='\n\n'+'；'.join(view['change_summary'])+'。'
    return text


def candidate_presentation(plan):
    stops = []
    for item in plan.activities:
        place = project_images(item.place) if item.place else None
        end = item.end_time or (datetime.combine(item.day_date, item.planned_start_time)
            + timedelta(minutes=item.duration_minutes)).time()
        # Unverified model prose is not promoted into a venue fact or promise.
        from app.draft_promotion.public_content import activity_description
        note = activity_description(place)
        stops.append({"ref": item.ref, "name": place.name if place else item.name,
            "address": place.address if place else None, "day_date": item.day_date.isoformat(),
            "start_time": clock(item.planned_start_time), "end_time": clock(end),
            "duration_minutes": item.duration_minutes, "note": note, "selection_origin": item.selection_origin,
            "estimated_cost_fen": item.estimated_cost_fen, "cost_nature": item.cost_nature,
            "place_ref": place.ref.model_dump(mode="json") if place else None,
            "images": [image.model_dump(mode="json") for image in place.images] if place else []})
    windows = [{"ref": w.ref, "kind": w.kind, "label": w.label,
        "day_date": w.day_date.isoformat(), "start_time": clock(w.start_time),
        "end_time": clock(w.end_time)} for w in plan.windows]
    from app.draft_promotion.optional_places import optional_reference
    for window, prepared in zip(windows, plan.windows):
        if prepared.kind == 'optional':
            window.update(duration_minutes=prepared.duration_minutes, note=prepared.note,
                place_ref=prepared.place.ref.model_dump(mode='json') if prepared.place else None,
                address=prepared.place.address if prepared.place else None)
            if prepared.place:
                window.update(optional_reference(prepared, plan.constraints))
    routes = [{"from_ref": leg.from_ref, "to_ref": leg.to_ref, "day_date": leg.day_date.isoformat(),
        "mode": leg.route.mode, "distance_meters": leg.route.distance_meters,
        "duration_minutes": math.ceil(leg.route.duration_seconds / 60),
        "provider": leg.route.source.provider} for leg in plan.routes]
    narrative = [(s["day_date"], s["start_time"], f"{s['start_time']}去{s['name']}，留{s['duration_minutes']}分钟") for s in stops]
    narrative += [(w["day_date"], w["start_time"] or "", f"{w['start_time']}—{w['end_time']}留作{w['label']}")
        for w in windows if w['kind'] != 'optional' and w["start_time"] and w["end_time"]]
    dates=sorted({row[0] for row in narrative})
    summary = "\n\n".join(f"{day}：" + "；".join(row[2] for row in sorted(narrative) if row[0]==day) + "。"
        for day in dates) if narrative else "这份安排保留了指定的空闲时段。"
    summary += '\n\n时间按这次候选分配，' + ('交通采用地图估计' if plan.routes else '尚未获得可用路线') + '；实时营业和现场条件仍需核对。'
    if plan.coverage.blockers:
        summary += '当前候选还不能采用：' + '；'.join(plan.coverage.blockers)
    result = {"protocol_version": 2, "draft_id": str(plan.draft_id), "draft_version": plan.draft_version,
        "prepared_id": str(plan.id), "prepared_hash": plan.prepared_hash, "evidence_expires_at":plan.expires_at.isoformat(),
        "stage": "needs_input" if plan.coverage.blockers else "ready",
        "title": plan.title, "city": plan.city, "start_date": plan.constraints.start_date.isoformat(),
        "constraints": plan.schedule_constraints.model_dump(mode="json") if plan.schedule_constraints else None,
        "constraint_checks": [check.model_dump(mode="json") for check in plan.constraint_checks],
        "end_date": plan.end_date.isoformat(), "summary": summary, "stops": stops, "windows": windows,
        "routes": routes, "warnings": list(plan.coverage.missing), "blockers": list(plan.coverage.blockers),
        "change_summary": list(plan.change_summary), "trip_id": None, "operation_id": None}
    if plan.day_constraints:
        result['day_constraints'] = [{
            'day_index': d.day_index, 'day_date': d.day_date.isoformat(),
            'start_time': clock(d.start_time), 'end_time': clock(d.end_time),
            'transport_mode': d.transport_mode or plan.constraints.transport_mode,
        } for d in plan.day_constraints]
    result["presentation_hash"] = presentation_digest(result)
    return result
