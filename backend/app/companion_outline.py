"""Read-only day outlines: proposed places, no dates, routes or save authority."""
import re


def requested_days(message, assistant_context=None):
    if not re.search(r'怎么玩|怎么安排|大致.{0,3}安排|粗略.{0,3}安排|行程轮廓',message):
        return None
    from app.assistant_memory import literal_conditions
    declared=next((item.value for item in literal_conditions(message) if item.field=='duration_days'),None)
    slots=((assistant_context or {}).get('conversation_memory') or {}).get('slots') or {}
    value=declared or (slots.get('duration_days') or {}).get('value')
    try:
        count=int(value)
    except (ValueError,TypeError):return None
    return count if 1<=count<=14 else None


def validate_days(days, expected):
    if [day.day_index for day in days]!=list(range(1,expected+1)):
        raise ValueError('outline_days_incomplete_or_duplicate')
    return days
