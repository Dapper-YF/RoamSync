"""Use provider venue types to distinguish visits from homonymous map labels."""
from datetime import UTC, datetime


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
