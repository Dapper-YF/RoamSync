"""Unscheduled POIs use existing PlaceCandidate storage, never an Activity."""
from types import SimpleNamespace
from .public_content import activity_description


def optional_reference(window, constraints):
    duration = window.duration_minutes
    if duration is None and window.start_time is not None and window.end_time is not None:
        duration = (window.end_time.hour-window.start_time.hour)*60 + window.end_time.minute-window.start_time.minute
    place = window.place
    reference = bool(place and place.price and place.price_status == 'provider_reference')
    return {'suggested_duration_minutes': duration or constraints.duration_minutes,
        'duration_is_default': duration is None,
        'estimated_cost_fen': round(place.price.amount*100) if reference else constraints.unknown_cost_estimate_fen,
        'cost_nature': 'provider_reference' if reference else 'planning_estimate'}


def formal_place_entries(plan):
    entries = list(plan.activities)
    for window in plan.windows:
        if window.kind != 'optional' or window.place is None:
            continue
        reference = optional_reference(window, plan.constraints)
        entries.append(SimpleNamespace(place=window.place, place_id=window.place_id,
            duration_minutes=reference['suggested_duration_minutes'], estimated_cost_fen=reference['estimated_cost_fen'],
            cost_nature=reference['cost_nature'], note=activity_description(window.place)))
    return entries
