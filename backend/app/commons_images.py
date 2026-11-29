"""Bounded Commons discovery. Metadata admission is not human/scene verification."""
import asyncio
import json
from collections import OrderedDict
from copy import deepcopy
from html import unescape
import re
import time
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit, parse_qs

import httpx

API = 'https://commons.wikimedia.org/w/api.php'
USER_AGENT = 'RoamSync/0.1 (travel reference viewer; https://github.com/Dapper-YF/RoamSync)'
_cache = OrderedDict()
_cooldown = 0.0
_active = 0
REVIEWED_SCENES = json.loads(Path(__file__).with_name('reviewed_commons_scenes.json').read_text(encoding='utf-8'))


def plain(value):
    return re.sub(r'\s+', ' ', unescape(re.sub(r'<[^>]*>', '', str(value or '')))).strip()[:1200]


def image_url(value):
    try:
        u = urlsplit(value)
        return (u.scheme == 'https' and u.hostname in {'upload.wikimedia.org','thumb.wikimedia.org'}
                and u.port in (None, 443) and not u.username and not u.password
                and u.path.startswith('/wikipedia/commons/') and not u.query and not u.fragment)
    except (ValueError, TypeError):
        return False


def source_url(value):
    try:
        u = urlsplit(value)
        return u.scheme == 'https' and u.hostname == 'commons.wikimedia.org' and not u.username and not u.password and u.port in (None,443) and u.path.startswith('/wiki/File:') and not u.query
    except (ValueError, TypeError):
        return False


def match_subject(subject, city, kind, title, description, *, reviewed_framing=False):
    evidence = plain(title + ' ' + description)
    # Exact names only. No fuzzy image confidence or dish-category substitution.
    if subject.casefold() not in evidence.casefold():
        return None
    if kind == 'architecture':
        # Naming the viewpoint does not make a city/river panorama a photo
        # OF that building. Reject this explicit metadata mismatch before
        # considering license/identity admission or caching the resource.
        label = re.escape(subject)
        if (re.search(label + r'(?:楼?上|顶部|顶上|楼顶|高处|内|外).{0,12}(?:看|望|眺|俯瞰|鸟瞰)', evidence)
            or re.search(r'(?:从|在)' + label + r'.{0,6}(?:看|望|眺|俯瞰|鸟瞰)', evidence)
            or re.search(r'\bview\s+from\b|\bpanorama\s+from\b', evidence.replace('_',' '), re.I)):
            return None
        # A generic place caption can also describe scenery photographed there.
        # Require metadata about the requested building's visible form. Missing
        # framing evidence yields no photo, rather than asserting scene identity.
        framing = (re.search(label + r'(?:的)?(?:正面|侧面|外观|全貌|楼体|楼身|建筑|屋顶|立面)', evidence)
            or re.search(r'(?:正面|外观|全貌|立面|仰望|仰拍|台阶下看)(?:的)?' + label, evidence)
            or re.search(r'\b(?:facade|façade|exterior|front\s+view)\b', evidence.replace('_',' '), re.I))
        if not framing and not reviewed_framing:
            return None
    if kind != 'food':
        city = city.removesuffix('市')
        if not city or city not in evidence:
            return None
    if re.search(r'\b(?:map|logo|diagram|drawing|painting|illustration)\b|示意图|地图|绘画', title, re.I):
        return None
    if kind != 'food' and not re.search(r'站|地铁|station|metro',subject,re.I) and re.search(r'地铁|站厅|站台|\bmetro\b|\bstation\b|前面的|附近的|nearby',evidence,re.I):
        return None
    if kind=='food' and re.search(r'店|餐厅|餐馆|门面|招牌|\brestaurant\b|\bshop\b|\bsign\b',title,re.I):
        return None
    if kind=='food' and not re.search(r'\b(?:food|dish|skewers?|ingredients?|cuisine)\b|菜品|食物|食材|竹签|锅中',evidence.replace(subject,''),re.I):
        return None
    return {'subject': subject, 'city': city if kind != 'food' else None,
            'basis': 'exact_subject_and_city' if kind != 'food' else 'exact_dish', 'text': evidence[:600]}


def admit(page, subject, city, kind, search_evidence=''):
    info = (page.get('imageinfo') or [{}])[0]
    ext = info.get('extmetadata') or {}
    get = lambda key: plain((ext.get(key) or {}).get('value'))
    reviewed = next((s for s in REVIEWED_SCENES if s['subject']==subject and s['city']==city.removesuffix('市')
        and s['kind']==kind and s['file_id']==page.get('pageid') and s['sha1']==info.get('sha1')), None)
    evidence = match_subject(subject, city, kind, page.get('title',''), get('ImageDescription') + ' ' + search_evidence,
        reviewed_framing=bool(reviewed))
    if evidence and reviewed:
        evidence.update(framing_basis='reviewed_scene_sha1', reviewed_at=reviewed['reviewed_at'])
    license_name, license_url = get('LicenseShortName'), get('LicenseUrl')
    if license_url.startswith('//'):
        license_url = 'https:' + license_url
    allowed = re.fullmatch(r'https://creativecommons\.org/(?:licenses/(by|by-sa)/(1\.0|2\.0|2\.5|3\.0|4\.0)|publicdomain/zero/1\.0)/?', license_url)
    expected = ('CC ' + allowed[1].upper() + ' ' + allowed[2]) if allowed and allowed[1] else 'CC0'
    author = get('Artist')
    thumb, source = info.get('thumburl',''), info.get('descriptionurl','')
    # Current Commons thumbnails may include its own UTM tags. Never forward
    # tracking parameters or accept an arbitrary query/redirect destination.
    parsed=urlsplit(thumb)
    if parsed.query and set(parse_qs(parsed.query)) <= {'utm_source','utm_campaign','utm_content'}:
        thumb=urlunsplit(parsed._replace(query=''))
    if (not evidence or not allowed or license_name != expected or not author
        or get('Restrictions') or get('Permission') and re.search(r'pending|disput|unknown|待确认', get('Permission'), re.I)
        or info.get('mime') not in {'image/jpeg','image/png','image/webp'}
        or info.get('mediatype') != 'BITMAP' or info.get('width',0) < 400 or info.get('height',0) < 240
        or not image_url(thumb) or not source_url(source)
        or not re.fullmatch(r'[a-z0-9]{31}|[a-f0-9]{40}', info.get('sha1',''))
        or not isinstance(page.get('pageid'), int)):
        return None
    return {'url':thumb, 'source_url':source, 'description':subject + ' · 参考照片', 'topic':subject,
            'provider':'wikimedia_commons', 'file_id':str(page['pageid']), 'file_title':page['title'],
            'sha1':info['sha1'], 'file_timestamp':info.get('timestamp'),
            'usage_basis':'commons_metadata_checked', 'license_url':license_url,
            'license_name':license_name, 'attribution':author,
            'changes':'使用 Commons 提供的缩略图，按原比例展示',
            'match_evidence':evidence, 'retrieved_at':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime())}


async def discover(subject, city, kind, *, diagnostics=None, retry_failed=False):
    global _active, _cooldown
    key = (subject,city,kind)
    now = time.monotonic()
    if key in _cache:
        until, value, status = _cache.pop(key)
        if until > now and not (retry_failed and value is None and status in {'timeout', 'provider_unavailable'}):
            _cache[key] = (until,value,status)
            if diagnostics is not None:
                diagnostics.append({'subject':subject,'status':status,'cache':True})
            return deepcopy(value)
    if now < _cooldown or _active >= 2:
        if diagnostics is not None:
            diagnostics.append({'subject':subject,'status':'rate_limited'})
        return None
    _active += 1
    result, status = None, 'no_admissible_resource'
    try:
        async with asyncio.timeout(5.5):
            async with httpx.AsyncClient(timeout=5, follow_redirects=False,
                    headers={'User-Agent':USER_AGENT}, limits=httpx.Limits(max_connections=2)) as client:
                async def query(**params):
                    global _cooldown
                    response = await client.get(API,params={'action':'query','format':'json','maxlag':5,**params})
                    if response.status_code in (429,503):
                        _cooldown = time.monotonic() + 60
                    response.raise_for_status()
                    payload = response.json()
                    if payload.get('error'):
                        _cooldown = time.monotonic() + 60
                        raise ValueError('commons_api_unavailable')
                    return payload
                term = f'"{subject}" {city if kind != "food" else ""}'
                if kind == 'architecture':
                    # Keep the bounded search focused on the building, rather
                    # than filling all six slots with photographs taken from it.
                    term = f'intitle:"{subject}" -intitle:楼上 -intitle:外望 -intitle:from'
                metadata = {'prop':'imageinfo', 'iiprop':'url|size|mime|mediatype|sha1|timestamp|extmetadata',
                    'iiurlwidth':800, 'iiextmetadatafilter':'Artist|LicenseShortName|LicenseUrl|ImageDescription|Restrictions|Permission'}
                # Search and metadata normally arrive together, saving an
                # outbound round trip. Preserve the same admission checks.
                reviewed = [s for s in REVIEWED_SCENES if s['subject']==subject and s['city']==city.removesuffix('市') and s['kind']==kind][:2]
                if reviewed:
                    data = await query(pageids='|'.join(str(s['file_id']) for s in reviewed), **metadata)
                    for page in data.get('query',{}).get('pages',{}).values():
                        result = admit(page,subject,city,kind)
                        if result:
                            break
                if not result:
                    data = await query(generator='search', gsrsearch=term, gsrnamespace=6, gsrlimit=6, **metadata)
                    pages = data.get('query',{}).get('pages',{}).values()
                    for page in sorted(pages, key=lambda p: (subject not in p.get('title', ''), p.get('index', 100))):
                        result = admit(page,subject,city,kind)
                        if result:
                            break
                if not result:
                    # Some older files carry place scope only in the search
                    # snippet. Keep the previous checked path as a fallback.
                    search = await query(list='search',srsearch=term,srnamespace=6,srlimit=6,srprop='snippet')
                    candidates = [p for p in search.get('query',{}).get('search',[])
                        if match_subject(subject,city,kind,p.get('title',''),p.get('snippet',''))]
                    candidates.sort(key=lambda p:subject not in p.get('title',''))
                    candidates = candidates[:2]
                    if candidates:
                        data = await query(pageids='|'.join(str(p['pageid']) for p in candidates), **metadata)
                        for page in data.get('query',{}).get('pages',{}).values():
                            supporting = next((p.get('snippet','') for p in candidates if p['pageid']==page.get('pageid')),'')
                            result = admit(page,subject,city,kind,supporting)
                            if result:
                                break
                if result:
                    status = 'available'
    except (httpx.HTTPError, ValueError, TypeError, TimeoutError, KeyError) as exc:
        status='timeout' if isinstance(exc,(TimeoutError,httpx.TimeoutException)) else 'provider_unavailable'
    finally:
        _active -= 1
    if diagnostics is not None:
        diagnostics.append({'subject':subject,'status':status,'cache':False})
    _cache[key] = (time.monotonic() + (86400 if result else 60), deepcopy(result),status)
    while len(_cache) > 128:
        _cache.popitem(last=False)
    return result
