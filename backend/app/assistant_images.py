"""Optional answer illustrations, separate from factual web research and writes."""
import re


def _request_text(message):
    # Quoted requests and reported speech are data, not this user's command.
    message = re.sub(r'[“「"]([^”」"\n]*)[”」"]',
        lambda m: '' if re.search(r'照片|图片|配图|长什么样',m[1]) else m[1], message)
    return '\n'.join(line for line in message.splitlines() if not line.lstrip().startswith('>'))


def _visual_clauses(message):
    return [part for part in re.split(r'[，,。；;!?！？\n]', _request_text(message))
        if re.search(r'图片|照片|配图|相片|(?:想|要|看看).{0,30}(?:长什么样|样子|外观)', part)]


def _operation_limit(clause):
    return bool(re.search(r'(?:不用|不要|无需|别|不必)(?:再|先)?(?:生成|制作|保存|下载)', clause))


def _display_denied(clause, subject=''):
    text = clause.replace(subject, '') if subject else clause
    return bool(re.search(r'(?:不用|不要|不需要|无需|别|不必|不想)(?:再|先|任何)?(?:展示|显示|提供|找|看)?(?:的)?(?:实景)?(?:配图|图片|照片|相片|图)', text)
        or re.search(r'(?:图片|照片|图)(?:先|暂时)?(?:不用|不要|别)(?:再)?(?:展示|显示|看)', text))


def image_requested(message):
    return any(_positive_request(clause) for clause in _visual_clauses(message))


def _positive_request(clause):
    if _operation_limit(clause) or _display_denied(clause):
        return False
    if re.search(r'(?:朋友|别人|有人|他|她|上次|刚才你).{0,6}(?:说|要求|让我|想看)',clause) and not re.search(r'我也|现在我|请你',clause):
        return False
    if re.search(r'为什么|是什么意思|版权|许可|加载失败|图片功能|照片功能|配图功能|配图机制|图片检索',clause) and not re.search(r'给我|我想看|帮我找|请.{0,8}(?:找|展示|提供)',clause):
        return False
    return bool(re.search(r'(?:给我|帮我|请|麻烦|能不能|能否|可不可以|可以|我想|我希望|我要).{0,24}(?:看|找|展示|提供|发|搜|配图)',clause)
        or re.search(r'^\s*(?:只|也|再)?(?:给.{1,30}(?:配图|照片|图片|相片)|配图|展示|提供|找|搜|发|来|看看|看一下|看)',clause)
        or re.search(r'(?:给我|我要|我想要).{0,30}(?:照片|图片|相片)|(?:照片|图片|相片).{0,3}有吗|有没有.{0,30}(?:照片|图片|相片)|有.{0,30}(?:照片|图片|相片)吗',clause))


def requested_visual_subjects(names, message):
    """Narrow existing subjects; never introduce a name or a place identity."""
    clauses = [part for part in _visual_clauses(message) if _positive_request(part)]
    display = {name: re.split(r'[（(]', name)[0] for name in names}
    named = {name for name, label in display.items() for part in clauses
        if label in part and not _display_denied(part, label)}
    broad = any(not any(label in part for label in display.values())
        and not _display_denied(part) for part in clauses)
    return [name for name, label in display.items() if (broad or name in named)
        and not any(label in part and _display_denied(part, label) for part in _visual_clauses(message))]


def recovered_subjects(bundle, message, envelope):
    """Recover only literal, source-bound targets; never invent place identity."""
    candidates=list(bundle.get('media_request_context',[]))
    scope=bundle.get('media_context') or {}
    if scope.get('prepared_id') and scope.get('presentation_hash'):
        candidates.extend({'subject':name,'kind':'attraction','city':scope.get('city','')}
            for name in scope.get('subjects',[]) if isinstance(name,str))
    # Old persisted candidate consultations lack media_context but contain a
    # server-owned bound read snapshot. This supports deterministic replay.
    read=(bundle.get('read_tools') or {}).get('candidate_read') or {}
    if (read.get('binding') or {}).get('prepared_id') and (read.get('binding') or {}).get('presentation_hash'):
        candidates.extend({'subject':name,'kind':'attraction','city':envelope.browsing_city or ''}
            for names in read.get('days',{}).values() for name in names)
    for card in bundle.get('place_cards',[]):
        p=card.get('place') or {}
        if p.get('place_id') and p.get('source'):
            candidates.append({'subject':p.get('name',''),'kind':'food' if p.get('category')=='food' else 'attraction','city':p.get('city','')})
    current_city=bundle.get('media_request_city','').removesuffix('市')
    if current_city:
        candidates=[s for s in candidates if not s.get('city') or s['city'].removesuffix('市')==current_city or s['city'].removesuffix('市') in message]
    positive=' '.join(c for c in _visual_clauses(message) if _positive_request(c))
    named=[s for s in candidates if s['subject'] and s['subject'] in positive]
    if not named and re.search(r'它|这里|那里|对应|这些|照片有吗|有没有照片|看看照片',positive):
        mentioned=[s for s in candidates if s['subject'] and s['subject'] in _request_text(message)]
        if len({s['subject'] for s in mentioned})==1 or re.search(r'对应|这些',positive):
            named=mentioned
        elif envelope.discussing_place_id:
            names={c['place']['name'] for c in bundle.get('place_cards',[])
                if str(c.get('place',{}).get('place_id'))==str(envelope.discussing_place_id)}
            named=[s for s in candidates if s['subject'] in names]
    allowed=requested_visual_subjects([s['subject'] for s in named],message)
    return [s for s in named if s['subject'] in allowed]


def request_context(decision, message):
    """Carry already validated literal selector arguments for optional media only."""
    result=[]
    for task in [decision,*decision.read_tasks]:
        city=task.city or decision.city
        if 'category' not in task.model_fields_set or task.category not in {'food','attraction'}:
            continue  # Unknown type must not turn a dish into a venue photo.
        for name in task.names:
            if name in _request_text(message) and (not city or city.removesuffix('市') in message):
                result.append({'subject':name,'kind':'food' if task.category=='food' else 'attraction','city':city})
    return result[:2]


def subjects_for_answer(bundle, message, envelope):
    preference = envelope.conversation_memory.get("slots", {}).get("images", {}).get("value", "")
    if any(_display_denied(clause) for clause in _visual_clauses(message)) or _display_denied(str(preference)):
        return []
    answer = bundle.get("assistant", "")
    subjects = (bundle.get("companion_result") or {}).get("visual_subjects", []) or bundle.get('visual_subjects', [])
    requested = image_requested(message)
    if requested and not subjects:
        subjects = recovered_subjects(bundle,message,envelope)
    # Explicit visuals are an independent read goal. Aggregated text tasks can
    # omit visual_subjects; negative planning clauses must not cancel this goal.
    if not subjects and requested:
        cards = bundle.get("place_cards", [])
        if cards:
            subjects = [{"subject": card["place"]["name"], "kind": "attraction"}
                for card in cards if card.get("place", {}).get("name") and card['place']['name'] in answer]
    if requested:
        allowed = requested_visual_subjects([item['subject'] for item in subjects], message)
        positive=' '.join(c for c in _visual_clauses(message) if _positive_request(c))
        recovered={s['subject'] for s in recovered_subjects(bundle,message,envelope)}
        generic=bool(re.fullmatch(r'\s*(?:请|可以|也|给我|帮我|我想)?(?:看看|看|找|来|提供)?(?:几张|一张|些|对应的)?(?:实景|真实)?(?:照片|图片|配图|相片)(?:有吗|吗|呢|吧)?\s*',positive))
        subjects = [item for item in subjects if item['subject'] in allowed and
            (item['subject'] in positive or item['subject'] in recovered
             or generic and item['subject'] in _request_text(message)
             or re.search(r'对应|这些|各个|两个地方',positive) and item['subject'] in _request_text(message))]
    result = []
    for item in subjects:
        subject = item.get("subject", "")
        if item.get("kind") not in {"food", "attraction", "architecture"}:
            continue
        # A selector cannot smuggle a URL, instruction or a subject omitted by
        # final validation into a provider query. No current-user text is copied.
        if ((subject not in answer and not requested) or not re.fullmatch(r"[\w·（）()\-\s]{2,80}", subject)
            or subject in [i["subject"] for i in result]):
            continue
        result.append(item)
    if requested and not result:
        for item in recovered_subjects(bundle,message,envelope):
            if (item.get('kind') in {'food','attraction','architecture'}
                and re.fullmatch(r'[\w·（）()\-\s]{2,80}',item.get('subject',''))
                and item['subject'] not in [s['subject'] for s in result]):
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
    current_city=canonical(bundle.get('media_request_city'))
    if city and current_city and canonical(city)!=current_city and canonical(city) not in message:
        return '', 'unknown'
    if not city and current_city and subject in _request_text(message):
        return current_city, 'current_user'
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
    read=(bundle.get('read_tools') or {}).get('candidate_read') or {}
    relevant = relevant or (subject in [n for names in read.get('days',{}).values() for n in names]
        and (read.get('binding') or {}).get('prepared_id') and (read.get('binding') or {}).get('presentation_hash'))
    # A model may use relevant conversational scope, but cannot introduce a
    # different unsupported city. Unknown scope skips architecture/attractions.
    if contextual and (not current_city or canonical(contextual)==current_city) and (not city or canonical(city)==canonical(contextual)) and relevant:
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
