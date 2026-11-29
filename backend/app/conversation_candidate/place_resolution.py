"""Match provider venue titles and distinguish them from homonymous map labels."""
import re
from datetime import UTC, datetime


_TITLE_SUFFIX = re.compile(r'(.+?)[（(]([^（）()]+)[）)]')
_ADDRESS_MARKER = re.compile(r'\d+\s*(?:号|栋|层|室|单元)|(?:路|街|巷|弄|大道)$')


def literal_provider_title(name, source):
    """Recover a user-written title while preserving the full branch qualifier."""
    if name and name in source:
        return name
    suffix = _TITLE_SUFFIX.fullmatch(name)
    if suffix is None:
        return None
    base, qualifier = (part.strip() for part in suffix.groups())
    if _ADDRESS_MARKER.search(qualifier):
        return None
    forms = (f'{base}{qualifier}', f'{base}（{qualifier}）', f'{base}({qualifier})')
    return next((literal for literal in forms if literal in source), None)


def address_qualified_title(name, source):
    """Separate address hints from an explicitly written qualified venue title."""
    suffix = _TITLE_SUFFIX.fullmatch(name)
    if suffix and (_ADDRESS_MARKER.search(suffix[2]) or not literal_provider_title(name, source)):
        return suffix.groups()
    return None


def provider_title_matches(name, reference, city):
    """Ignore display punctuation, keeping all title and branch characters."""
    city = city.removesuffix('市')

    def normalized(title):
        title = title.removeprefix(city + '市').removeprefix(city)
        return re.sub(r'[\s（）()]', '', title)

    target = normalized(name)
    return bool(target) and any(
        normalized(title) == target
        for title in (reference.get('name') or '', *(reference.get('aliases') or ()))
    )


def prefer_visit_venues(candidates):
    """Discard only proven non-venue map labels when a matching venue exists.

    All inputs already passed city/name/address matching. An unknown category
    remains ambiguous; search order, popularity and a scenic suffix alone are
    never identity evidence. Explicit address selection happens before this.
    """
    now = datetime.now(UTC)

    def fresh(place):
        return (place.identity_status == 'provider_identity'
                and place.source.freshness == 'fresh' and place.source.expires_at > now)

    def map_label(place):
        return (place.category == 'other' and fresh(place)
                and any(term in (place.provider_type or '') for term in
                        ('地名地址信息', '行政区划', '道路名', '乡镇街道', '自然地名')))

    venues = [place for place in candidates.values()
              if place.category == 'attraction' and fresh(place)]
    if not venues:
        return candidates
    return {identity: place for identity, place in candidates.items() if not map_label(place)}
