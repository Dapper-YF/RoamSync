import asyncio
from types import SimpleNamespace
from uuid import uuid4
from unittest.mock import AsyncMock
from app.assistant_context import ContextEnvelope
from app.assistant_images import enrich_images


def test_only_reviewed_catalog_images_are_used_without_search(monkeypatch):
    photo=SimpleNamespace(url='/api/v1/media/place-images/park-960.jpg',source_url='https://commons.wikimedia.org/wiki/File:park.jpg',
        title='人民公园',usage_basis='reviewed_commons_license',license_url='https://creativecommons.org/licenses/by-sa/4.0/',
        license_name='CC BY-SA 4.0',attribution='Author',changes='resized')
    monkeypatch.setattr('app.place_content.images.reviewed_illustrations',lambda city:[{'ref':SimpleNamespace(place_id=uuid4()),'name':'人民公园','city':'成都市','images':[photo]}] if city=='成都' else [])
    search=AsyncMock(side_effect=AssertionError('Unreviewed search is disabled'))
    async def run():
        bundle={'assistant':'人民公园可以先了解。','place_cards':[{'place':{'name':'人民公园'}}]}
        await enrich_images(None,bundle,'给我看看人民公园照片',ContextEnvelope(browsing_city='成都'),search=search)
        assert bundle['read_tools']['visuals']['images'][0]['usage_basis']=='reviewed_commons_license'
        other={'assistant':'人民公园可以先了解。','place_cards':[{'place':{'name':'人民公园'}}]}
        await enrich_images(None,other,'给我看看人民公园照片',ContextEnvelope(browsing_city='其他城市'),search=search)
        assert other['read_tools']['visuals']['status']=='unavailable'
        search.assert_not_called()
    asyncio.run(run())
