"""Optional answer illustrations, separate from factual web research and writes."""
import re


def _visual_clauses(message):
    return [part for part in re.split(r'[，,。；;!?！？\n]', message)
        if re.search(r'图片|照片|配图|看看.{0,10}(?:样子|外观)', part)]


def _operation_limit(clause):
    return bool(re.search(r'(?:不用|不要|无需|别|不必)(?:再|先)?(?:生成|制作|保存|下载)', clause))


def _display_denied(clause, subject=''):
    text = clause.replace(subject, '') if subject else clause
    return bool(re.search(r'(?:不用|不要|无需|别|不必)(?:再|先|任何)?(?:展示|显示|提供|看)?(?:的)?(?:实景)?(?:配图|图片|照片|图)', text)
        or re.search(r'(?:图片|照片|图)(?:先|暂时)?(?:不用|不要|别)(?:再)?(?:展示|显示|看)', text))


def image_requested(message):
    return any(not _operation_limit(clause) and not _display_denied(clause)
        for clause in _visual_clauses(message))


def requested_visual_subjects(names, message):
    """Narrow existing subjects; never introduce a name or a place identity."""
    clauses = [part for part in _visual_clauses(message) if not _operation_limit(part)]
    display = {name: re.split(r'[（(]', name)[0] for name in names}
    named = {name for name, label in display.items() for part in clauses
        if label in part and not _display_denied(part, label)}
    broad = any(not any(label in part for label in display.values())
        and not _display_denied(part) for part in clauses)
    return [name for name, label in display.items() if (broad or name in named)
        and not any(label in part and _display_denied(part, label) for part in clauses)]


def subjects_for_answer(bundle, message, envelope):
    preference = envelope.conversation_memory.get("slots", {}).get("images", {}).get("value", "")
    if any(_display_denied(clause) for clause in _visual_clauses(message)) or _display_denied(str(preference)):
        return []
    answer = bundle.get("assistant", "")
    subjects = (bundle.get("companion_result") or {}).get("visual_subjects", []) or bundle.get('visual_subjects', [])
    requested = image_requested(message)
    # Explicit visuals are an independent read goal. Aggregated text tasks can
    # omit visual_subjects; negative planning clauses must not cancel this goal.
    if not subjects and (requested or (re.search(r"介绍|样子|外观|建筑|园林|美食|景色|风景|图片|照片|看看", message)
        and not re.search(r"路线|怎么走|天气|营业|地址|预约|来源|规划|安排", message))):
        cards = bundle.get("place_cards", [])
        if cards:
            subjects = [{"subject": card["place"]["name"], "kind": "attraction"}
                for card in cards if card.get("place", {}).get("name") and card['place']['name'] in answer]
    if requested:
        allowed = requested_visual_subjects([item['subject'] for item in subjects], message)
        subjects = [item for item in subjects if item['subject'] in allowed]
    result = []
    for item in subjects:
        subject = item.get("subject", "")
        if item.get("kind") not in {"food", "attraction", "architecture"}:
            continue
        # A selector cannot smuggle a URL, instruction or a subject omitted by
        # final validation into a provider query. No current-user text is copied.
        if (subject not in answer or not re.fullmatch(r"[\w·（）()\-\s]{2,80}", subject)
            or subject in [i["subject"] for i in result]):
            continue
        result.append(item)
    return result[:2]


def media_city(item, message, envelope, bundle):
    """Read-only image scope, not a destination update or a POI resolution.

    Model-proposed cities need literal current-user or relevant server context
    support. Commons still independently requires subject AND city evidence.
    """
    city = str(item.get('city') or '').strip()
    subject = item['subject']
    canonical = lambda value: str(value or '').removesuffix('市')
    if city and canonical(city) in message:
        return city, 'current_user'
    places = [c.get('place',{}) for c in bundle.get('place_cards',[])]
    confirmed = {p.get('city') for p in places if p.get('name') == subject
        and p.get('place_id') and p.get('source') and p.get('city')}
    if len(confirmed)==1:
        resolved = next(iter(confirmed))
        if not city or canonical(city)==canonical(resolved):
            return resolved, 'confirmed_place'
    contextual = envelope.browsing_city or (envelope.conversation_memory.get('slots',{}).get('city') or {}).get('value','')
    if contextual and not city:
        from app.place_content.images import reviewed_illustrations
        exact=[p for p in reviewed_illustrations(contextual) if p['name']==subject]
        if len(exact)==1:
            return contextual, 'reviewed_local_identity'
    # A literal city in this question also supports older drafts without city.
    if contextual and canonical(contextual) in message and (not city or canonical(city)==canonical(contextual)):
        return contextual, 'current_user'
    view = envelope._candidate_view or {}
    relevant = (any(s.get('name')==subject for s in view.get('stops',[]))
        and canonical(view.get('city'))==canonical(contextual))
    saved_scope=bundle.get('media_context') or {}
    relevant = relevant or (subject in saved_scope.get('subjects',[])
        and saved_scope.get('prepared_id') and saved_scope.get('presentation_hash')
        and canonical(saved_scope.get('city'))==canonical(contextual))
    # A model may use relevant conversational scope, but cannot introduce a
    # different unsupported city. Unknown scope skips architecture/attractions.
    if contextual and canonical(city)==canonical(contextual) and relevant:
        return contextual, 'related_context'
    return '', 'unknown'


async def enrich_images(settings, bundle, message, envelope, *, search=None):
    """Use only reviewed local assets; optional pictures never wait on search."""
    from app.place_content.images import reviewed_illustrations
    subjects = subjects_for_answer(bundle, message, envelope)
    if not subjects:
        return
    images = []
    for subject in subjects:
        city, _ = media_city(subject,message,envelope,bundle)
        catalog = reviewed_illustrations(city) if city else []
        name = subject["subject"].removeprefix(city.removesuffix("市")).removesuffix("景区")
        entry = next((place for place in catalog if place["name"].removesuffix("景区") == name), None)
        if not entry or not entry["images"]:
            continue
        photo = entry["images"][0]
        images.append({"url": photo.url, "source_url": photo.source_url, "description": photo.title,
            "topic": subject["subject"], "scope_city":city, "place_id": str(entry["ref"].place_id),
            "usage_basis": photo.usage_basis, "license_url": photo.license_url,
            "license_name": photo.license_name, "attribution": photo.attribution, "changes": photo.changes})
    bundle.setdefault("read_tools", {})["visuals"] = {"status": "available" if images else "unavailable",
        "images": images[:2], "requested": image_requested(message),
        "semantics": "reviewed_local_illustrations_not_live_facts"}
