import asyncio
from types import SimpleNamespace
from uuid import uuid4
from unittest.mock import AsyncMock

from fastapi import FastAPI
from fastapi.testclient import TestClient
from app.config import Settings
from app.place_content.images import CATALOG
from app.place_content.provider import stable_place_id
from app.place_content.reference_images import PlaceReferenceImages
from app.place_content.routes import create_router


def test_reviewed_identity_uses_local_asset_and_license_without_network():
    provider=SimpleNamespace(detail=AsyncMock(side_effect=AssertionError('No network for pictures')))
    search=AsyncMock(side_effect=AssertionError('Unreviewed image search is disabled'))
    service=PlaceReferenceImages(provider,Settings(_env_file=None),search=search)
    entry=CATALOG[0]
    async def run():
        result=await service.lookup(stable_place_id(entry['provider_place_id']),entry['provider_place_id'])
        assert result['status']=='available'
        image=result['images'][0]
        assert image['url'].startswith('/api/v1/media/place-images/')
        assert image['usage_basis']=='reviewed_commons_license'
        assert image['license_name'] and image['source_url'] and image['attribution']
        assert (await service.lookup(uuid4(),entry['provider_place_id']))['images']==[]
        assert (await service.lookup(stable_place_id('UNKNOWN'),'UNKNOWN'))['images']==[]
        provider.detail.assert_not_called()
        search.assert_not_called()
    asyncio.run(run())


def test_read_endpoint_validates_both_ids_and_never_accepts_arbitrary_query():
    calls=[]
    async def lookup(*args):calls.append(args);return {'status':'unavailable','images':[]}
    app=FastAPI();app.include_router(create_router(SimpleNamespace(),reference_images=SimpleNamespace(lookup=lookup)))
    identity=stable_place_id('B020001R2Q')
    with TestClient(app) as client:
        path=f'/api/v1/places/{identity}/reference-images'
        assert client.get(path).status_code==422
        assert client.get(path,params={'provider_place_id':'https://private.invalid/'}).status_code==422
        assert client.get(path,params={'provider_place_id':'B020001R2Q'}).status_code==200
    assert calls==[(identity,'B020001R2Q')]
