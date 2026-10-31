"""Bounded Commons discovery. Metadata admission is not human/scene verification."""
import asyncio
from collections import OrderedDict
from copy import deepcopy
from html import unescape
import re
import time
from urllib.parse import urlsplit, urlunsplit, parse_qs

import httpx

API = 'https://commons.wikimedia.org/w/api.php'
USER_AGENT = 'RoamSync/0.1 (travel reference viewer; https://github.com/Dapper-YF/RoamSync)'
_cache = OrderedDict()
_cooldown = 0.0
_active = 0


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


def match_subject(subject, city, kind, title, description):
    evidence = plain(title + ' ' + description)
    # Exact names only. No fuzzy image confidence or dish-category substitution.
    if subject.casefold() not in evidence.casefold():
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
    evidence = match_subject(subject, city, kind, page.get('title',''), get('ImageDescription') + ' ' + search_evidence)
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


async def discover(subject, city, kind, *, diagnostics=None):
    global _active, _cooldown
    key = (subject,city,kind)
    now = time.monotonic()
    if key in _cache:
        until, value, status = _cache.pop(key)
        if until > now:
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
        async with asyncio.timeout(3.8):
            async with httpx.AsyncClient(timeout=3.6, follow_redirects=False,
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
                # Cheap search first; at most two candidates receive extmetadata.
                search = await query(list='search',srsearch=f'"{subject}" {city if kind != "food" else ""}',srnamespace=6,srlimit=6,srprop='snippet')
                candidates = [p for p in search.get('query',{}).get('search',[])
                    if match_subject(subject,city,kind,p.get('title',''),p.get('snippet',''))]
                candidates.sort(key=lambda p:subject not in p.get('title',''))
                candidates=candidates[:2]
                if candidates:
                    data = await query(pageids='|'.join(str(p['pageid']) for p in candidates),prop='imageinfo',
                        iiprop='url|size|mime|mediatype|sha1|timestamp|extmetadata',iiurlwidth=800,
                        iiextmetadatafilter='Artist|LicenseShortName|LicenseUrl|ImageDescription|Restrictions|Permission')
                    for page in data.get('query',{}).get('pages',{}).values():
                        supporting=next((p.get('snippet','') for p in candidates if p['pageid']==page.get('pageid')),'')
                        result = admit(page,subject,city,kind,supporting)
                        if result:
                            status='available'
                            break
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
