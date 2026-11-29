"""One optional post-commit boundary for all chat replies; no execution authority."""
import asyncio
from copy import deepcopy
from functools import wraps
import hashlib
import json
import logging
import re

MEDIA_SECONDS = 6


def display_text(text, *, media_reply=False):
    # Same legacy cleanup previously performed by companionAnswer in the Web.
    text = text.split('资料限制：')[0]
    text = re.sub(r'\s*\[knowledge_[^\]]+\]', '', text)
    text = re.sub(r'^(?:资料支持：|助手的推断与建议（不是来源事实）：|基于资料的策展解读（不是来源原文或官方建议）：|可讨论的建议（尚未加入正式行程）：)\s*$', '', text, flags=re.M)
    # Narrow known delivery guesses only, before freezing text/anchors/hash.
    # This is not a general prose rewrite or a second model review.
    bad_delivery=('你在界面上看下有没有配图','你看看界面上有没有配图',
        '图片应该已经显示','照片应该已经显示','如果有配图就不用',
        '如果有我就不重复描述','照片如下','图片如下','已为你提供照片','已经提供了照片',
        '程序会去检索','以界面实际显示的为准','如果这次拿到的图还是')
    def delivery_guess(sentence):
        return any(phrase in sentence for phrase in bad_delivery) or bool(
            re.search(r'(?:图片|照片|配图).{0,16}(?:不能|没法|无法|不支持).{0,8}(?:生成|提供|显示|展示)',sentence)
            or re.search(r'(?:不能|没法|无法).{0,8}(?:生成|提供|显示|展示).{0,8}(?:图片|照片|配图)',sentence)
            or re.search(r'(?:照片|图片|配图).{0,12}(?:这就|马上|稍后).{0,12}(?:查|找|提供|展示|发)',sentence)
            or re.search(r'(?:这就|马上|稍后)(?:帮你|为你)?.{0,8}(?:查|找).{0,16}(?:照片|图片|配图)',sentence)
            or re.search(r'图片|照片|配图|参考图|实拍图|实景图|显示效果',sentence) and re.search(r'界面|系统|实际显示|实际呈现|检索到的|自行搜图',sentence))
    if media_reply:
        text=re.sub(r'[^。！？!?\n]+[。！？!?]?',lambda m: '' if delivery_guess(m[0]) else m[0],text)
    return re.sub(r'\n{3,}', '\n\n', text.replace('\r\n','\n')).strip()


def text_blocks(text):
    """Flat blank-line blocks; fenced code, lists and quotes stay contiguous."""
    groups, lines, fence = [], [], None
    for line in text.split('\n'):
        marker = re.match(r'^\s*(`{3,}|~{3,})',line)
        if marker:
            if fence is None:
                fence = marker[1][0]
            elif marker[1][0] == fence:
                fence = None
        if not line.strip() and not fence:
            if lines:
                groups.append('\n'.join(lines)); lines=[]
        else:
            lines.append(line)
    if lines:
        groups.append('\n'.join(lines))
    # Blank lines inside a list/quote must not split its top-level Markdown block.
    merged=[]
    for group in groups:
        if merged and re.match(r'^\s*(?:[-*+] |\d+[.)、] |>)',group) and re.match(r'^\s*(?:[-*+] |\d+[.)、] |>)',merged[-1]):
            merged[-1] += '\n\n' + group
        else:
            merged.append(group)
    return [{'id':f'b{i}','markdown':g} for i,g in enumerate(merged)]


def unique_block(blocks, subject):
    matches=[b['id'] for b in blocks if subject in b['markdown'] and not b['markdown'].lstrip().startswith(('```','~~~'))]
    if len(matches)==1:
        return matches[0]
    # An explicit subject-led explanation is stronger than a later passing
    # mention/recommendation. Require exactly one such block; never guess ties.
    led=[b['id'] for b in blocks if re.match(r'^\s*(?:#{1,6}\s+|[-*+]\s+|\d+[.、)]\s+)?(?:\*\*)?'+re.escape(subject)+r'(?:\*\*)?(?:[：:，,的是与和在\s]|$)',b['markdown'])]
    return led[0] if len(led)==1 and led[0] in matches else None


def fingerprint(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,default=str).encode()).hexdigest()


def canonical_text(turn):
    from app.assistant_images import image_requested
    requested=image_requested(turn.get('user',''))
    media_reply=bool(requested or turn.get('visual_subjects') or (turn.get('companion_result') or {}).get('visual_subjects'))
    text=display_text((turn.get('companion_result') or {}).get('response_text') or turn.get('assistant',''),media_reply=media_reply)
    return text or ('照片请求' if image_requested(turn.get('user','')) else '')


def binding(row, turn):
    return fingerprint({'id':str(row.id),'turn':turn,'pending':row.pending_action,
                        'latest':row.messages[-1].get('id') if row.messages else None})


async def prepare(turn, *, discover=None):
    from app.assistant_context import ContextEnvelope
    from app.assistant_images import enrich_images, image_requested
    from app.commons_images import discover as commons_discover
    text = canonical_text(turn)
    blocks = text_blocks(text)
    presentation={'version':1,'text_blocks':blocks,'inserts':[],'resources':{},'text_sha256':fingerprint(text),'media_attempts':[]}
    requested=image_requested(turn.get('user',''))
    delivery={'requested':requested,'status':'subject_unclear' if requested else 'not_requested',
        'lookup_started':False,'admitted_count':0}
    presentation['image_delivery']=delivery
    if not text or turn.get('status')=='cancelled' or ((turn.get('execution_summary') or {}).get('answer_status')=='failed' and not requested):
        return presentation
    envelope=ContextEnvelope.model_validate(turn.get('context') or {})
    message=turn.get('user','')
    bundle=deepcopy(turn)
    bundle['assistant']=text
    await enrich_images(None,bundle,message,envelope)
    from app.assistant_images import subjects_for_answer, media_city, visual_exploration_subject
    subjects=subjects_for_answer(bundle,message,envelope)
    raw_subjects=(turn.get('companion_result') or {}).get('visual_subjects') or turn.get('visual_subjects',[])
    visual_focus = visual_exploration_subject(bundle, message, envelope) if subjects and not requested else None
    presentation['media_intent']={'selected_count':len(raw_subjects),'eligible_count':len(subjects),
        'status':'proactive_focus' if visual_focus else 'selected' if subjects else 'policy_or_subject_filtered' if raw_subjects else 'not_selected'}
    # Media-only policy: a hesitation/mood turn does not become a visual tour
    # merely because the model mentioned a place while offering reassurance.
    if not visual_focus and re.search(r'犹豫|纠结|心情|不太想|没心情|不想赶|不太想赶',message) and not re.search(r'图片|照片|配图|景观|样子|外观|看看',message):
        subjects=[]
        presentation['suppress_suggestions']=True
        presentation['media_intent']['status']='mood_suppressed'
    local=(bundle.get('read_tools',{}).get('visuals') or {}).get('images',[])
    async def resolve(item):
        subject=item['subject']
        city,city_source=media_city(item,message,envelope,bundle)
        if not city and item['kind']!='food':
            presentation['media_attempts'].append({'subject':subject,'status':'unknown_media_scope'})
            return None
        block=unique_block(blocks,subject)
        placement='inline'
        if not block and item == visual_focus:
            block = next((b['id'] for b in blocks if subject in b['markdown']
                and not b['markdown'].lstrip().startswith(('```','~~~'))
                and re.search(r'建筑|景色|风景|景观|外观|廊|亭|殿|园林|水面|屋顶|门窗', b['markdown'])), None)
        if not block and requested:
            # Explicit photo viewing has a known subject independent of prose.
            # Keep a labelled request display beside its first mention/opening,
            # rather than inventing a new introduction or stacking at the end.
            block=next((b['id'] for b in blocks if subject in b['markdown']),blocks[0]['id'])
            placement='request'
        if not block:
            presentation['media_attempts'].append({'subject':subject,'status':'ambiguous_position'})
            return None
        attempt={'subject':subject,'city':city,'city_source':city_source,'status':'started','lookup_started':True,'placement':placement}
        presentation['media_attempts'].append(attempt)
        delivery['lookup_started']=True
        photo=next((i for i in local if i.get('topic')==subject and i.get('scope_city',city)==city),None)
        try:
            if photo is not None:
                attempt['status']='local_available'
            else:
                diagnostics=[]
                async with asyncio.timeout(MEDIA_SECONDS):
                    photo=await discover(subject,city,item['kind']) if discover else await commons_discover(subject,city,item['kind'],diagnostics=diagnostics,retry_failed=requested)
                attempt.update(diagnostics[-1] if diagnostics else {'status':'available' if photo else 'no_admissible_resource'})
        except asyncio.CancelledError:
            attempt['status']='cancelled_or_budget_expired'
            raise
        except TimeoutError:
            attempt['status']='timeout'
            return None
        except Exception:
            attempt['status']='provider_unavailable'
            return None
        return (block,photo,placement) if photo else None
    results=await asyncio.gather(*(resolve(s) for s in subjects[:2]),return_exceptions=True)
    seen=set()
    for result in results:
        if not isinstance(result,tuple):
            continue
        block,photo,placement=result
        keys={photo.get('url'),photo.get('sha1'),photo.get('file_id')} - {None,''}
        if seen.intersection(keys) or any(i['after']==block for i in presentation['inserts']):
            presentation['media_attempts'].append({'subject':photo.get('topic'),'status':'duplicate_resource_or_block'})
            continue
        seen.update(keys)
        ref=f'image-{len(presentation["resources"])}'
        presentation['resources'][ref]=photo
        presentation['inserts'].append({'after':block,'type':'image','ref':ref,
            **({'placement':'request'} if placement=='request' else {})})
    delivery['admitted_count']=len(presentation['inserts'])
    statuses={a['status'] for a in presentation['media_attempts']}
    if 'timeout' in statuses and not delivery['admitted_count']:
        presentation['media_status']='timeout'
    if delivery['admitted_count']:
        delivery['status']='awaiting_browser'
    elif delivery['lookup_started']:
        delivery['status']='unavailable' if statuses & {'timeout','provider_unavailable','rate_limited','cancelled_or_budget_expired'} else 'no_resource'
    elif requested:
        delivery['status']='subject_unclear'
    logging.getLogger(__name__).info('answer_media %s',json.dumps({
        'intent':presentation['media_intent']['status'],
        'attempt_statuses':[a['status'] for a in presentation['media_attempts']],
        'image_count':len(presentation['inserts'])}))
    # Maps require a spatial question, never just the presence of recommendation cards.
    route = (turn.get('read_tools') or {}).get('route') or {}
    show_route_points = bool(route.get('request') and route.get('status') in {'needs_mode','available','unavailable'})
    if (show_route_points or re.search(r'位置|在哪(?:里|儿)?|位于何处|分布|远吗|多远|距离|顺路|路线|怎么走|地图',message)) and not re.search(r'不要地图|不用地图|不需要地图',message):
        cards=[]
        for card in turn.get('place_cards',[]):
            p=card.get('place',{})
            if (p.get('source') and p.get('coordinate_system')=='gcj02' and isinstance(p.get('name'),str) and p['name'] in text
                and re.fullmatch(r'[0-9a-fA-F-]{36}',str(p.get('place_id','')))
                and type(p.get('longitude')) in (int,float) and type(p.get('latitude')) in (int,float)
                and -180<=p['longitude']<=180 and -90<=p['latitude']<=90):
                if not any(c['place']['place_id']==p.get('place_id') for c in cards):
                    cards.append({**card,'reason_kind':'retrieved_reference'})
        if cards:
            target=next((b['id'] for b in blocks if re.search(r'位置|分布|距离|路线|顺路|公里|米|分钟',b['markdown'])),None)
            if target is None:
                targets=[unique_block(blocks,c['place']['name']) for c in cards]
                if targets and all(targets):
                    # A combined position map follows the last uniquely bound
                    # place paragraph; no claim about route ordering is added.
                    target=max(targets,key=lambda value:int(value[1:]))
            if target:
                presentation['resources']['map-0']={'cards':cards[:3],'semantics':'positions_only'}
                presentation['inserts'].append({'after':target,'type':'map','ref':'map-0'})
    return presentation


async def attach(db, row, message_id):
    """No network transaction; recheck exact turn/candidate before optional write."""
    from sqlalchemy import select
    from app.database import AssistantSession
    session_id=row.id
    if not row.messages or row.messages[-1].get('id')!=str(message_id):
        return row
    turn=deepcopy(row.messages[-1])
    if turn.get('presentation'):
        return row
    expected=binding(row,turn)
    await db.rollback()
    presentation=await prepare(turn)
    fresh=await db.scalar(select(AssistantSession).where(AssistantSession.id==session_id)
        .with_for_update().execution_options(populate_existing=True))
    if (not fresh or not fresh.messages or fresh.messages[-1].get('id')!=str(message_id)
        or fresh.messages[-1].get('status')=='cancelled' or binding(fresh,fresh.messages[-1])!=expected):
        await db.rollback()
        if fresh:
            await db.refresh(fresh)
        return fresh or row
    updated={**fresh.messages[-1], 'presentation':presentation}
    text=canonical_text(turn)
    updated['assistant']=text
    if updated.get('companion_result'):
        updated['companion_result']={**updated['companion_result'],'response_text':text}
    fresh.messages=[*fresh.messages[:-1],updated]
    await db.commit()
    return fresh


async def freeze_text(db, row, message_id):
    """Persist canonical prose before optional network media, without bypassing
    any answer/candidate validation. The same text anchors the final resources.
    """
    from sqlalchemy import select
    from app.database import AssistantSession
    from app.assistant_stream import public_steps
    if not row.messages or row.messages[-1].get('id') != str(message_id):
        return row
    session_id, expected = row.id, binding(row, row.messages[-1])
    await db.rollback()
    fresh = await db.scalar(select(AssistantSession).where(AssistantSession.id == session_id)
        .with_for_update().execution_options(populate_existing=True))
    if not fresh or not fresh.messages or binding(fresh, fresh.messages[-1]) != expected:
        await db.rollback()
        if fresh:
            await db.refresh(fresh)
        return fresh or row
    turn = fresh.messages[-1]
    if not turn.get('presentation') and turn.get('dialogue_status') != 'pending':
        text = canonical_text(turn)
        terminal = 'cancelled' if turn.get('status') == 'cancelled' else 'failed' if (
            turn.get('dialogue_status') == 'failed' or turn.get('execution_summary', {}).get('answer_status') == 'failed') else 'completed'
        updated = {**turn, 'assistant':text, 'dialogue_status':turn.get('dialogue_status') or (
            'complete' if terminal == 'completed' else terminal),
            'public_progress':public_steps(terminal) or turn.get('public_progress', [])}
        if turn.get('companion_result'):
            updated['companion_result'] = {**turn['companion_result'], 'response_text':text}
        fresh.messages = [*fresh.messages[:-1], updated]
    await db.commit()
    return fresh


def with_rich_content(operation):
    @wraps(operation)
    async def wrapped(db, session_id, message, message_id, **kwargs):
        row=await operation(db,session_id,message,message_id,**kwargs)
        row=await freeze_text(db,row,message_id)
        from app.assistant_stream import committed_session, record_timing
        if row.messages and row.messages[-1].get('id') == str(message_id) and row.messages[-1].get('dialogue_status') != 'pending':
            record_timing('body_persisted')
        committed_session(row, 'answer')
        try:
            result = await attach(db,row,message_id)
            record_timing('media_finished', attached=bool(result.messages and result.messages[-1].get('presentation')))
            return result
        except asyncio.CancelledError:
            await db.rollback()
            raise
        except Exception:
            logging.getLogger(__name__).warning('Optional answer presentation omitted',exc_info=False)
            await db.rollback()
            await db.refresh(row)
            return row
    return wrapped
