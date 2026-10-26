"""Compatibility read for approved local photographs, with no provider search."""
from .images import CATALOG, reviewed_illustrations
from .provider import stable_place_id


class PlaceReferenceImages:
    def __init__(self, provider, settings, *, search=None):
        pass

    async def lookup(self, place_id, provider_place_id):
        empty = {"status": "unavailable", "images": [],
            "semantics": "reviewed_local_illustrations_not_live_facts"}
        if stable_place_id(provider_place_id) != place_id:
            return empty
        entry = next((row for row in CATALOG if row['provider_place_id'] == provider_place_id), None)
        if not entry:
            return empty
        place = next((row for row in reviewed_illustrations(entry['city'])
            if row['ref'].place_id == place_id), None)
        if not place or not place['images']:
            return empty
        images = [{"url": photo.url, "source_url": photo.source_url, "description": photo.title,
            "topic": place['name'], "usage_basis": photo.usage_basis,
            "license_url": photo.license_url, "license_name": photo.license_name,
            "attribution": photo.attribution, "changes": photo.changes} for photo in place['images']]
        return {**empty, "status": "available", "images": images[:2],
            "place": {"ref": place['ref'].model_dump(mode='json'), "name": place['name'],
                "city": place['city'], "location": place['location'].model_dump(mode='json')}}
