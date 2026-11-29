"""Product authorization for the account deployment.

Legacy local routes retain their existing runtime policy. In account mode every
API route is classified by its registered method and path, with private
resource references resolved against the authenticated account.
"""

import os
from collections import OrderedDict, deque
from time import monotonic
from uuid import UUID

from fastapi import HTTPException, Request
from sqlalchemy import select

from app.database import (
    Activity,
    ActivityExecution,
    AssistantSession,
    DayPlan,
    NavigationSession,
    PlanRevision,
    PlanningRun,
    Trip,
    TripExecution,
    session_factory,
)


def account_mode_enabled() -> bool:
    return bool(os.environ.get("ROAMSYNC_AUTH_MODE"))


def account_id(request: Request) -> UUID | None:
    if not getattr(request.app.state, "account_access", False):
        return None
    value = getattr(request.state, "authenticated_owner", None)
    if value is None:
        raise HTTPException(401, detail={"code": "login_required", "message": "请先登录"})
    return UUID(value)


PUBLIC = {
    ("GET", "/api/v1/community/posts"),
    ("GET", "/api/v1/community/posts/{post_id}"),
    ("GET", "/api/v1/community/covers"),
    ("GET", "/api/v1/locations/cities"),
    ("GET", "/api/v1/locations/pois"),
    ("GET", "/api/v1/places/search"),
    ("GET", "/api/v1/places/{place_id}"),
    ("GET", "/api/v1/places/{place_id}/reference-images"),
    ("GET", "/api/v1/media/place-images"),
    ("GET", "/api/v1/media/place-images/{filename}"),
    ("POST", "/api/v1/routes/query"),
    ("POST", "/api/v1/places/discover"),
}

PRIVATE_COLLECTIONS = {
    "/api/v1/community/posts",
    "/api/v1/community/posts/{post_id}",
    "/api/v1/community/posts/{post_id}/import-preview",
    "/api/v1/community/posts/{post_id}/imports",
    "/api/v1/community/share/preview",
    "/api/v1/community/bookmarks/{post_id}",
    "/api/v1/trips",
    "/api/v1/navigation-observations",
    "/api/v1/assistant/sessions",
    "/api/v1/saved-intentions",
    "/api/v1/drafts",
    "/api/v1/draft-promotions",
    "/api/v1/me/favorites",
    "/api/v1/me/favorites/{place_id}",
    "/api/v1/me/travel-preferences",
}

# These routers check ownership using the authenticated owner in their own
# repository queries. The collection checks above handle their root endpoints.
OWNER_SCOPED_PREFIXES = (
    "/api/v1/drafts/{draft_id}",
    "/api/v1/draft-promotions/{operation_id}",
    "/api/v1/assistant/candidate-drafts/{draft_id}/",
    "/api/v1/saved-intentions/{intention_id}/",
)

TRIP_REFERENCES = {
    "trip_id": lambda value: select(Trip.id).where(Trip.id == value),
    "day_plan_id": lambda value: select(DayPlan.trip_id).where(DayPlan.id == value),
    "activity_id": lambda value: select(DayPlan.trip_id).join(Activity).where(Activity.id == value),
    "run_id": lambda value: select(PlanningRun.trip_id).where(PlanningRun.id == value),
    "revision_id": lambda value: select(PlanRevision.trip_id).where(PlanRevision.id == value),
    "navigation_session_id": lambda value: select(NavigationSession.trip_id).where(NavigationSession.id == value),
    "execution_id": lambda value: select(TripExecution.trip_id).where(TripExecution.id == value),
    "activity_execution_id": lambda value: select(TripExecution.trip_id).join(ActivityExecution).where(ActivityExecution.id == value),
}

AI_OPERATIONS = {
    "/api/v1/assistant/sessions/{session_id}/messages",
    "/api/v1/assistant/sessions/{session_id}/messages/stream",
    "/api/v1/assistant/sessions/{session_id}/candidate-refresh",
    "/api/v1/trips/{trip_id}/planning-intent/resolve",
    "/api/v1/trips/{trip_id}/planning-runs",
    "/api/v1/planning-runs/{run_id}/decision",
    "/api/v1/trips/{trip_id}/execution/replan",
    "/api/v1/trips/{trip_id}/updates/check",
    "/api/v1/drafts/{draft_id}/runs",
}


class MinuteQuota:
    """Bounded process-local budget for the single account API service."""

    def __init__(self):
        self._buckets: OrderedDict[tuple[str, str], deque[float]] = OrderedDict()
        self._totals: dict[str, deque[float]] = {}

    @staticmethod
    def _prune(bucket: deque[float], now: float):
        while bucket and bucket[0] <= now - 60:
            bucket.popleft()

    def check(self, group: str, key: str, *, per_key: int, total: int) -> None:
        now = monotonic()
        all_calls = self._totals.setdefault(group, deque())
        self._prune(all_calls, now)
        if len(all_calls) >= total:
            raise self._limited()
        bucket_key = (group, key)
        bucket = self._buckets.get(bucket_key)
        if bucket is None:
            if len(self._buckets) >= 4096:
                oldest = next(iter(self._buckets))
                self._prune(self._buckets[oldest], now)
                if self._buckets[oldest]:
                    raise self._limited()
                del self._buckets[oldest]
            bucket = self._buckets.setdefault(bucket_key, deque())
        self._prune(bucket, now)
        if len(bucket) >= per_key:
            raise self._limited()
        self._buckets.move_to_end(bucket_key)
        all_calls.append(now)
        bucket.append(now)

    @staticmethod
    def _limited() -> HTTPException:
        return HTTPException(429, detail={"code": "rate_limited", "message": "请求过多，请稍后再试。"},
                             headers={"Retry-After": "60"})


async def require_owned_trip(db, owner: UUID | None, trip_id: UUID, *, reference: str = "trip_id") -> None:
    if owner is None:
        return
    query = TRIP_REFERENCES[reference](trip_id)
    match = await db.scalar(select(Trip.id).where(Trip.id.in_(query), Trip.owner_id == owner))
    if match is None:
        raise HTTPException(404, detail="旅行记录不存在")


async def require_owned_conversation(db, owner: UUID | None, session_id: UUID) -> None:
    if owner is None:
        return
    match = await db.scalar(select(AssistantSession.id).where(
        AssistantSession.id == session_id,
        AssistantSession.owner_id == owner,
        (AssistantSession.trip_id.is_(None) | AssistantSession.trip_id.in_(
            select(Trip.id).where(Trip.owner_id == owner)
        )),
    ))
    if match is None:
        raise HTTPException(404, detail="对话不存在")


async def authorize_account_route(request: Request) -> None:
    if not getattr(request.app.state, "account_access", False):
        return
    route = request.scope.get("route")
    template = getattr(route, "path", "")
    if template.startswith("/api/v1/auth/"):
        return  # Each auth endpoint implements its session and mode policy.
    if not template.startswith("/api/"):
        return

    if template.startswith(("/api/v1/community/", "/api/v1/admin/community/")):
        from app.community.access import enforce_community_route
        return await enforce_community_route(request, template)

    method = request.method
    if (method, template) in PUBLIC:
        if template not in {"/api/v1/media/place-images/{filename}", "/api/v1/media/place-images"}:
            address = request.client.host if request.client else "unknown"
            request.app.state.product_quota.check("public_map", address, per_key=60, total=300)
        return

    params = request.path_params
    refs = {name: value for name, value in params.items() if name in TRIP_REFERENCES}
    session_id = params.get("session_id")
    if (
        template.startswith(("/api/v1/agent-monitor/", "/api/v1/demo/"))
        or not (template in PRIVATE_COLLECTIONS or refs or session_id or template.startswith(OWNER_SCOPED_PREFIXES))
    ):
        raise HTTPException(404, detail="页面不存在")

    owner = account_id(request)
    if method == "POST" and template in AI_OPERATIONS:
        if not request.app.state.public_ai_enabled:
            raise HTTPException(503, detail={"code": "ai_unavailable", "message": "测试环境的 AI 功能暂未开放"})
        request.app.state.product_quota.check("ai", str(owner), per_key=6, total=24)
    if refs or session_id:
        try:
            identifiers = {key: UUID(str(value)) for key, value in refs.items()}
            conversation = UUID(str(session_id)) if session_id else None
        except ValueError:
            raise HTTPException(404, detail="记录不存在") from None
        async with session_factory() as db:
            for key, value in identifiers.items():
                await require_owned_trip(db, owner, value, reference=key)
            if conversation:
                await require_owned_conversation(db, owner, conversation)
