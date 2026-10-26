from typing import Callable
from fastapi import APIRouter, Depends, HTTPException
from app.map_transport import MapProviderError
from app.place_content.routes import unavailable_owner
from .contracts import DiscoveryQuery, DiscoveryResponse, TravelPreferences
from .service import PreferenceService

def create_router(service: PreferenceService, owner_dependency: Callable = unavailable_owner, *, sessions=None) -> APIRouter:
    router = APIRouter(prefix="/api/v1", tags=["travel-preferences"])
    def owner(value=Depends(owner_dependency)):
        if not isinstance(value, str) or not value.strip() or len(value) > 200:
            raise HTTPException(503, detail={"code": "owner_boundary_not_configured"})
        return value

    @router.get("/me/travel-preferences", response_model=TravelPreferences)
    def get_preferences(value: str = Depends(owner)):
        return service.get(value)

    @router.put("/me/travel-preferences", response_model=TravelPreferences)
    async def put_preferences(body: TravelPreferences, value: str = Depends(owner)):
        if sessions is None:
            return service.save(value, body)
        # Persist the explicit preference edit and its impacts atomically.
        # A failed impact queue must not silently lose the previous values.
        from datetime import UTC, datetime
        from sqlalchemy import select, update
        from app.travel_preferences.service import preferences
        from app.proactive.service import queue_preference_impacts
        async with sessions() as session:
            now=datetime.now(UTC)
            await session.execute(service.insert(preferences).values(owner_id=value,
                payload=TravelPreferences().model_dump(mode='json'),updated_at=now)
                .on_conflict_do_nothing(index_elements=[preferences.c.owner_id]))
            before=await session.scalar(select(preferences.c.payload).where(preferences.c.owner_id==value).with_for_update())
            await session.execute(update(preferences).where(preferences.c.owner_id==value)
                .values(payload=body.model_dump(mode='json'),updated_at=now))
            await queue_preference_impacts(session,value,before,body)
            await session.commit()
        return body

    @router.post("/places/discover", response_model=DiscoveryResponse)
    async def discover(body: DiscoveryQuery, value: str = Depends(owner)):
        try:
            return await service.discover(value, body)
        except MapProviderError as exc:
            raise HTTPException(exc.status_code, detail={"code": exc.code, "message": "地点发现服务暂不可用，请重试"}) from None
    return router
