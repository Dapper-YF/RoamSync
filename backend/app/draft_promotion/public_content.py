"""The same reviewed description is shown before and after adoption."""
from .contracts import PromotionError


def activity_description(place):
    return place.experience.summary if place and place.experience else ""


def require_visible_activity_notes(plan):
    # Never silently rewrite an already hashed/published legacy candidate.
    if any(activity.note != activity_description(activity.place) for activity in plan.activities):
        raise PromotionError("candidate_content_refresh_required",
            "请先更新这份候选再保存，确保保存的内容与行程卡一致。")
