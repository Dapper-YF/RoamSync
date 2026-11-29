import asyncio
import hashlib
from datetime import UTC, datetime
from uuid import UUID, uuid4
from collections import OrderedDict

from app.map_transport import MapProviderError
from .contracts import Place, RouteQuery, RouteResult, SearchQuery, SearchResponse
from .provider import AMapContentProvider
from .repository import ContentRepository
from .images import project_images


class PlaceNotFoundError(Exception):
    pass


def project_freshness(place: Place) -> Place:
    place = project_images(place)
    return place.model_copy(update={"source": place.source.model_copy(update={
        "freshness": "stale" if place.source.freshness == "stale" or place.identity_status != "provider_identity" or place.source.expires_at <= datetime.now(UTC) else "fresh"
    })})


class PlaceContentService:
    def __init__(self, provider: AMapContentProvider, repository: ContentRepository, *, account_access=False):
        self.provider = provider
        self.repository = repository
        self.route_reads = OrderedDict()
        self.account_access = account_access

    async def search(self, query: SearchQuery) -> SearchResponse:
        result = await self.provider.search(query)
        for place in result.items:
            await asyncio.to_thread(self.repository.save, place)
        return result

    async def get_place(self, place_id: UUID, *, allow_stale: bool = True) -> Place:
        cached = await asyncio.to_thread(self.repository.get, place_id)
        if cached is None:
            raise PlaceNotFoundError(str(place_id))
        try:
            current = await self.provider.detail(cached.ref)
        except MapProviderError as exc:
            state = "uncertain" if exc.code == "place_identity_uncertain" else "provider_unavailable"
            degraded = cached.model_copy(update={"identity_status": state, "source": cached.source.model_copy(update={"freshness": "stale"})})
            await asyncio.to_thread(self.repository.save, degraded)
            if not allow_stale:
                raise
            return project_images(degraded)
        if current is None:
            degraded = cached.model_copy(update={"identity_status": "provider_id_invalid", "source": cached.source.model_copy(update={"freshness": "stale"})})
            await asyncio.to_thread(self.repository.save, degraded)
            if not allow_stale:
                raise MapProviderError("高德地点身份已失效", code="place_provider_id_invalid", status_code=410)
            return project_images(degraded)
        await asyncio.to_thread(self.repository.save, current)
        return current

    @staticmethod
    def destination_fingerprint(longitude: float, latitude: float) -> str:
        return hashlib.sha256(f"{longitude:.5f},{latitude:.5f}".encode()).hexdigest()

    async def query_route(self, query: RouteQuery, *, owner: str | None = None) -> RouteResult:
        result = await self.provider.route(query)
        if self.account_access and owner is None:
            return result.model_copy(update={"reference_id": None})
        identity = uuid4()
        result = result.model_copy(update={"reference_id":identity})
        if self.account_access:
            data = result.model_dump(mode="json", include={"mode", "duration_seconds", "distance_meters", "source"})
            fingerprint = self.destination_fingerprint(result.destination.longitude, result.destination.latitude)
            self.route_reads[(owner, str(identity))] = (data, fingerprint)
        else:
            self.route_reads[str(identity)] = result.model_dump(mode="json", exclude={"path"})
        while len(self.route_reads)>512:
            self.route_reads.popitem(last=False)
        return result

    def read_route(self, reference, *, owner: str | None = None, destination=None):
        if self.account_access and owner is None:
            return None
        key = (owner, str(reference)) if self.account_access else str(reference)
        value = self.route_reads.get(key)
        if value is None:
            return None
        if self.account_access:
            value, fingerprint = value
            if destination is not None and self.destination_fingerprint(*destination) != fingerprint:
                return None
        captured=datetime.fromisoformat(value['source']['fetched_at'])
        if (datetime.now(UTC)-captured).total_seconds() > (600 if self.account_access else 86400):
            self.route_reads.pop(key, None)
            return None
        return value
