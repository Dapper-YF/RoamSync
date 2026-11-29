import asyncio
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

from app.answer_presentation import prepare, text_blocks, display_text, attach, with_rich_content
from app.commons_images import admit, image_url, match_subject, plain


def file_page(**overrides):
    ext={k:{'value':v} for k,v in {
        'Artist':'<a href="//example.org">Photo Author</a>', 'LicenseShortName':'CC BY-SA 4.0',
        'LicenseUrl':'https://creativecommons.org/licenses/by-sa/4.0/',
        'ImageDescription':'苏州拙政园园内的园林景观','Restrictions':''}.items()}
    info={'mime':'image/jpeg','mediatype':'BITMAP','width':1600,'height':1000,
        'thumburl':'https://upload.wikimedia.org/wikipedia/commons/thumb/a/ab/Garden.jpg/800px-Garden.jpg',
        'descriptionurl':'https://commons.wikimedia.org/wiki/File:Garden.jpg','sha1':'a'*40,'extmetadata':ext}
    info.update(overrides)
    return {'pageid':42,'title':'File:苏州拙政园.jpg','imageinfo':[info]}


def turn(text='拙政园的园林值得慢慢看。\n\n可以留些时间休息。'):
    return {'id':str(uuid4()),'user':'介绍苏州拙政园的景观', 'assistant':text,
        'context':{'browsing_city':'苏州'},'companion_result':{'response_text':text,
        'visual_subjects':[{'subject':'拙政园','kind':'attraction'}]}}


def test_commons_identity_license_and_untrusted_html():
    photo=admit(file_page(),'拙政园','苏州','attraction')
    assert photo and photo['attribution']=='Photo Author'
    assert photo['usage_basis']=='commons_metadata_checked'
    for overrides in [{'mime':'image/svg+xml'},{'mediatype':'DRAWING'},{'width':100},
                      {'thumburl':'https://upload.wikimedia.org.evil.org/Garden.jpg'},
                      {'sha1':''},{'descriptionurl':'https://example.org/File:Garden.jpg'}]:
        assert admit(file_page(**overrides),'拙政园','苏州','attraction') is None
    p=file_page();p['imageinfo'][0]['extmetadata']['LicenseUrl']['value']='https://example.org/license'
    assert admit(p,'拙政园','苏州','attraction') is None
    assert not image_url('https://user:secret@upload.wikimedia.org/wikipedia/commons/a.jpg')
    assert plain('<script>x</script><b>Author</b>')=='xAuthor'


def test_specific_subject_city_and_false_positive_rejection():
    assert not match_subject('拙政园','杭州','attraction','苏州拙政园.jpg','')
    assert not match_subject('牛油火锅','成都','food','火锅.jpg','成都火锅')
    assert not match_subject('拙政园','苏州','attraction','Suzhou Metro Station.jpg','苏州拙政园地铁站')
    assert match_subject('串串香','成都','food','串串香.jpg','菜品参考')
    assert not match_subject('串串香','成都','food','六婆串串香.jpg','六婆串串香')


def test_final_text_flat_blocks_keep_markdown_boundaries():
    text='## 园林\n\n- 一\n- 二\n\n- 三\n\n| 项目 | 值 |\n| --- | --- |\n| A | B |\n\n> 引用\n> 第二行\n\n```text\n一\n\n二\n```'
    blocks=text_blocks(text)
    assert len(blocks)==5
    assert '- 三' in blocks[1]['markdown']
    assert '| A | B |' in blocks[2]['markdown']
    assert '\n\n二' in blocks[4]['markdown']
    assert display_text('正文\n\n\n资料限制：旧诊断')=='正文'


def test_prepare_local_priority_and_stable_saved_order():
    photo=admit(file_page(),'拙政园','苏州','attraction')
    mock=AsyncMock(return_value=photo)
    p=asyncio.run(prepare(turn(),discover=mock))
    assert p['inserts']==[{'after':'b0','type':'image','ref':'image-0'}]
    assert p['resources']['image-0']['file_id']=='42'
    assert p==asyncio.run(prepare(turn(),discover=mock))


def test_local_reviewed_image_never_discovers(monkeypatch):
    local=admit(file_page(),'拙政园','苏州','attraction')
    async def enrich(settings,bundle,message,envelope):
        bundle['read_tools']={'visuals':{'images':[local]}}
    monkeypatch.setattr('app.assistant_images.enrich_images',enrich)
    search=AsyncMock(side_effect=AssertionError('network must not run'))
    p=asyncio.run(prepare(turn(),discover=search))
    assert p['inserts']
    search.assert_not_called()


def test_ambiguous_repeated_subject_and_no_pictures_do_not_search():
    for t in [turn('拙政园值得看。\n\n拙政园可以慢慢逛。'),{**turn(),'user':'介绍苏州拙政园，不要图片'}]:
        search=AsyncMock(side_effect=AssertionError('must skip'))
        assert not asyncio.run(prepare(t,discover=search))['inserts']
        search.assert_not_called()


def test_one_subject_led_explanation_wins_over_later_mentions():
    from app.answer_presentation import unique_block
    blocks=text_blocks('**牛油火锅**：解释锅底和吃法。\n\n串串香：解释穿签食材。\n\n可以尝试牛油火锅或串串香。')
    assert unique_block(blocks,'牛油火锅')=='b0'
    assert unique_block(blocks,'串串香')=='b1'
    assert unique_block(text_blocks('牛油火锅：第一种。\n\n牛油火锅：另一种。'),'牛油火锅') is None


def test_optional_failure_and_empty_results_keep_text():
    for mock in [AsyncMock(side_effect=ValueError('offline')),AsyncMock(return_value=None)]:
        p=asyncio.run(prepare(turn(),discover=mock))
        assert not p['inserts'] and '拙政园' in p['text_blocks'][0]['markdown']


def test_spatial_trigger_is_separate_from_recommendation_cards():
    card={'place':{'place_id':str(uuid4()),'name':'拙政园','source':'amap','coordinate_system':'gcj02','longitude':120.63,'latitude':31.32}}
    t={**turn(),'place_cards':[card]}
    assert not any(i['type']=='map' for i in asyncio.run(prepare(t,discover=AsyncMock(return_value=None)))['inserts'])
    t['user']='拙政园在哪里？'
    p=asyncio.run(prepare(t,discover=AsyncMock(return_value=None)))
    assert any(i['type']=='map' for i in p['inserts'])
    assert p['resources']['map-0']['semantics']=='positions_only'


def test_mood_turn_does_not_display_model_selected_illustrations():
    t={**turn(),'user':'我最近有点犹豫要不要去苏州，不太想赶路。'}
    search=AsyncMock(side_effect=AssertionError('mood is not a photo request'))
    p=asyncio.run(prepare(t,discover=search))
    assert not p['inserts'] and p['suppress_suggestions']
    search.assert_not_called()


def test_combined_map_follows_the_last_unique_place_block():
    cards=[{'place':{'place_id':str(uuid4()),'name':name,'source':'amap','coordinate_system':'gcj02','longitude':120.63,'latitude':31.32}} for name in ['拙政园','平江路']]
    t={**turn('高德标注：拙政园。\n\n高德标注：平江路。'),'user':'位置分布怎样？','place_cards':cards}
    p=asyncio.run(prepare(t,discover=AsyncMock(return_value=None)))
    assert {'after':'b1','type':'map','ref':'map-0'} in p['inserts']


def test_media_has_no_transaction_and_stale_binding_cannot_write(monkeypatch):
    async def run(change):
        t=turn();row=SimpleNamespace(id=uuid4(),messages=[t],pending_action={'version':1})
        fresh=deepcopy(row)
        if change=='message': fresh.messages[-1]['id']=str(uuid4())
        if change=='body': fresh.messages[-1]['assistant']='new body'
        if change=='candidate': fresh.pending_action={'version':2}
        if change=='cancel': fresh.messages[-1]['status']='cancelled'
        if change=='session': fresh.id=uuid4()
        db=SimpleNamespace(rollback=AsyncMock(),scalar=AsyncMock(return_value=fresh),commit=AsyncMock(),refresh=AsyncMock())
        async def media(value):
            db.rollback.assert_awaited_once();db.scalar.assert_not_called()
            return {'version':1}
        monkeypatch.setattr('app.answer_presentation.prepare',media)
        await attach(db,row,t['id'])
        assert db.commit.await_count==(0 if change else 1)
    for change in ['message','body','candidate','cancel','session',None]:
        asyncio.run(run(change))


def test_cancel_propagates_before_optional_write(monkeypatch):
    async def run():
        row=SimpleNamespace(messages=[])
        db=SimpleNamespace(rollback=AsyncMock())
        async def media(*args): raise asyncio.CancelledError()
        monkeypatch.setattr('app.answer_presentation.attach',media)
        wrapped=with_rich_content(AsyncMock(return_value=row))
        try: await wrapped(db,uuid4(),'question',uuid4())
        except asyncio.CancelledError: pass
        else: raise AssertionError('cancellation swallowed')
        db.rollback.assert_awaited_once()
    asyncio.run(run())


def test_media_timeout_does_not_remove_text_or_continue_work(monkeypatch):
    monkeypatch.setattr('app.answer_presentation.MEDIA_SECONDS',0.02)
    cancelled=[]
    async def slow(*args):
        try: await asyncio.sleep(10)
        finally: cancelled.append(True)
    p=asyncio.run(prepare(turn(),discover=slow))
    assert p['media_status']=='timeout' and not p['inserts']
    assert p['text_blocks'][0]['markdown'].startswith('拙政园') and cancelled


def test_completed_candidate_reply_keeps_media_without_exposing_draft_suggestions(monkeypatch):
    from app import shared_answer
    from app.companion_contracts import CompanionDraft,VisualSubject,SuggestionDraft
    mid=str(uuid4())
    row=SimpleNamespace(id=uuid4(),pending_action={'presentation':{'prepared_id':'p','presentation_hash':'h','stops':[]}},
                        messages=[{'id':mid,'assistant':'已发布候选'}])
    draft=CompanionDraft(response_text='拙政园可以慢慢看。',visual_subjects=[VisualSubject(subject='拙政园',kind='attraction')],
        suggestions=[SuggestionDraft(title='建议',summary='尚无正式建议身份')])
    monkeypatch.setattr(shared_answer,'ModelCompanionProvider',lambda:SimpleNamespace(generate=AsyncMock(return_value=draft)))
    monkeypatch.setattr(shared_answer,'memory_prompt',lambda env:{})
    db=SimpleNamespace(rollback=AsyncMock(),scalar=AsyncMock(return_value=row),commit=AsyncMock(),refresh=AsyncMock())
    result=asyncio.run(shared_answer.complete_candidate_answer(db,row,message_id=mid,message='生成候选',envelope=None))
    assert result.messages[-1]['visual_subjects']==[{'subject':'拙政园','kind':'attraction','city':''}]
    assert 'companion_result' not in result.messages[-1]
    assert result.pending_action['presentation']['presentation_hash']=='h'


def test_commons_single_query_cache_and_tracking_removal(monkeypatch):
    import httpx
    from app import commons_images as module
    module._cache.clear();module._cooldown=0
    original=httpx.AsyncClient
    queries=[]
    def respond(request):
        params=dict(request.url.params);queries.append(params)
        p=file_page(thumburl='https://thumb.wikimedia.org/wikipedia/commons/thumb/a/ab/Garden.jpg/960px-Garden.jpg?utm_source=commons.wikimedia.org')
        return httpx.Response(200,json={'query':{'pages':{'42':p}}})
    monkeypatch.setattr(module.httpx,'AsyncClient',lambda **kwargs:original(**kwargs,transport=httpx.MockTransport(respond)))
    async def run():
        first=await module.discover('拙政园','苏州','attraction')
        second=await module.discover('拙政园','苏州','attraction')
        assert first==second and first and '?' not in first['url']
    asyncio.run(run())
    assert len(queries)==1 and queries[0]['generator']=='search' and queries[0]['gsrlimit']=='6'
    assert 'extmetadata' in queries[0]['iiprop'] and queries[0]['maxlag']=='5'
    module._cache.clear()


def test_explicit_photo_request_can_retry_a_cached_network_failure(monkeypatch):
    import httpx
    import time
    from app import commons_images as module
    module._cache.clear(); module._cooldown = 0
    module._cache[('远香堂','苏州','architecture')] = (time.monotonic()+60, None, 'timeout')
    original = httpx.AsyncClient
    queries = []
    def respond(request):
        queries.append(request)
        page = file_page()
        page['title'] = 'File:苏州远香堂.jpg'
        page['imageinfo'][0]['extmetadata']['ImageDescription']['value'] = '苏州远香堂正面'
        return httpx.Response(200,json={'query':{'pages':{'42':page}}})
    monkeypatch.setattr(module.httpx,'AsyncClient',lambda **kwargs: original(**kwargs,transport=httpx.MockTransport(respond)))
    async def run():
        assert await module.discover('远香堂','苏州','architecture') is None
        assert not queries
        assert await module.discover('远香堂','苏州','architecture',retry_failed=True)
        assert len(queries) == 1
        assert await module.discover('远香堂','苏州','architecture',retry_failed=True)
        assert len(queries) == 1  # Successful media still uses its cache.
    try:
        asyncio.run(run())
    finally:
        module._cache.clear()
