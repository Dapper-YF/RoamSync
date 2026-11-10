"""One fallback rule for formal per-day availability."""


def effective_day_window(day, preferences):
    start = getattr(day, 'available_start_time', None)
    end = getattr(day, 'available_end_time', None)
    if start is not None and end is not None:
        return start, end
    return preferences.daily_start_time, preferences.daily_end_time
