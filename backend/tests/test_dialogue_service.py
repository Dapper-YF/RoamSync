import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from app.assistant_context import ContextEnvelope
from app.assistant_capabilities import CapabilityDecision, validate_decision, select_capabilities
from app.dialogue_service import (Answer, Review, ReadPlan, dialogue_messages, answer_dialogue,
    validate_read_boundary, select_dialogue)


def decision(**updates):
    value=CapabilityDecision(intent='direct',reason_code='stable_knowledge',**updates)
    value._dialogue=True
    return value


def test_same_role_history_includes_correction_and_old_assistant_proposal():
    messages=dialogue_messages([{'user':'我喜欢水景','assistant':'建议拙政园'}],
        '只留一个，不要再加园林',{'user_conditions':{'budget':100}})
    assert [m['role'] for m in messages]==['user','user','assistant','user']
    assert messages[-2]['content']=='建议拙政园'
    assert messages[-1]['content']=='只留一个，不要再加园林'


def test_semantic_search_is_allowed_without_treating_it_as_an_entity_or_write():
    value=decision(capabilities=['poi','web'],query='粤菜',city='成都')
    value.intent='lookup'
    checked=validate_decision(value,'成都，不吃辣，想换种吃法',[],ContextEnvelope())
    assert checked.query=='粤菜' and checked._dialogue
    assert checked.candidate_command is None


@pytest.mark.parametrize('updates',[
    {'intent':'modify'}, {'intent':'route','capabilities':['route']},
    {'intent':'execution'}, {'authorization_quote':'保存'},
])
def test_read_boundary_never_grants_operation_authority(updates):
    value=decision().model_copy(update=updates)
    with pytest.raises(ValueError,match='boundary'):
        validate_read_boundary(value,'帮我保存',[],ContextEnvelope())


def test_unmentioned_city_is_not_invented_from_model_knowledge():
    value=validate_read_boundary(decision(city='成都'),'附近找地方喝茶',[],ContextEnvelope())
    assert value.city==''


def test_light_entry_gets_whole_dialogue_and_delegates_writes(monkeypatch):
    import app.dialogue_service as mod
    calls=[]
    async def model(settings,schema,instructions,messages,stage):
        calls.append(messages)
        return ReadPlan(mode='delegate')
    monkeypatch.setattr(mod,'model_json',model)
    assert asyncio.run(select_dialogue(None,'帮我保存行程',[{'assistant':'先看看候选'}],ContextEnvelope())) is None
    assert any(m['role']=='assistant' for m in calls[0])


def test_read_can_interrupt_a_blocked_preview_without_consuming_it(monkeypatch):
    pending={'message_id':'q','topic_id':'t','request':'请更新行程预览','kind':'candidate_adjustment',
             'draft_id':'d','draft_version':2,'blocker':{'kind':'execution_failed'}}
    history=[{'id':'q','user':pending['request']}]
    context=ContextEnvelope(topic_id='t',browsing_city='厦门',conversation_memory={'pending_generation':pending})
    read=decision(city='厦门',capabilities=['poi','web'],query='博物馆')
    read.intent='lookup'
    selector=AsyncMock(return_value=read)
    monkeypatch.setattr('app.dialogue_service.select_dialogue',selector)
    result=asyncio.run(select_capabilities(SimpleNamespace(assistant_dialogue_v2=True),'只推荐室内展馆，先不改行程。',
        history,context,{'candidate':{'draft_id':'d','version':2,'city':'厦门'}}))
    assert result.intent=='lookup' and result.candidate_command is None
    assert context.conversation_memory['pending_generation']==pending
    assert selector.await_args.kwargs['candidate']['pending_request']==pending['request']


@pytest.mark.parametrize('case',['root','same','conflict','no_plan','adopt'])
def test_source_references_bind_to_exactly_one_generated_plan(case):
    from app.assistant_selection_contract import unpack_preview_sources
    refs={'park':'user_0_span_1'}
    command={'action':'adopt' if case=='adopt' else 'generate','plan':{} if case=='no_plan' else {'days':[1]}}
    if case in {'same','conflict'}:
        command['source_refs']=refs if case=='same' else {'park':'user_1'}
    raw={'candidate_command':command,'source_refs':refs}
    if case in {'root','same'}:
        unpack_preview_sources(raw)
        assert 'source_refs' not in raw and command['source_refs']==refs
    else:
        with pytest.raises(ValueError):
            unpack_preview_sources(raw)


def test_whole_answer_rewrite_preserves_meaning_no_sentence_surgery(monkeypatch):
    import app.dialogue_service as mod
    outputs=iter([
        Answer(response_text='小园保证安静。'),
        Review(user_task='推荐依据',unsupported_assertions=[{'scope':'live_fact','text':'没有客流依据，不能保证安静。'}]),
        Answer(response_text='按你喜欢水景这一点，我会选拙政园。客流尚未查询。'),
        Review(user_task='推荐依据'),
    ])
    async def model(*args):return next(outputs)
    monkeypatch.setattr(mod,'model_json',model)
    result,status=asyncio.run(answer_dialogue(None,decision(),'为什么适合我？',[],ContextEnvelope(),None))
    assert status=='complete' and result['assistant']=='按你喜欢水景这一点，我会选拙政园。客流尚未查询。'
    assert len(result['read_tools']['dialogue']['review'])==2


def test_shared_wish_rewrites_an_unsolicited_task_without_fetching_places(monkeypatch):
    import app.dialogue_service as mod

    prompt = '忽然想去看海了。'
    first = '请提供预算和出发日期，我来规划路线。'
    revised = '刚好想看一眼海，是有什么让你想起它了吗？'
    outputs = iter([
        ReadPlan(mode='share', city='青岛'),
        Answer(response_text=first),
        mod.SharingReview(user_task='分享愿望', reply_focus='planning_intake', invented_user_detail=None, evidence_query='海滩'),
        Answer(response_text=revised),
        mod.SharingReview(user_task='分享愿望', reply_focus='conversation', invented_user_detail=None),
    ])
    async def model(settings, schema, instructions, messages, stage):
        if schema is Answer:
            assert instructions == mod.SOCIAL_WRITE
        return next(outputs)

    monkeypatch.setattr(mod, 'model_json', model)
    research = AsyncMock(side_effect=AssertionError('unexpected place research'))
    monkeypatch.setattr('app.assistant_research.research', research)
    envelope = ContextEnvelope(browsing_city='青岛')
    choice = asyncio.run(select_dialogue(None, prompt, [], envelope))
    checked = validate_read_boundary(choice, prompt, [], envelope)
    assert checked._sharing and checked.intent == 'direct' and not checked.capabilities
    bundle, status = asyncio.run(answer_dialogue(None, checked, prompt, [], envelope, None))
    assert status == 'complete' and bundle['assistant'] == revised
    assert bundle['read_tools']['dialogue']['sharing']
    assert [r['accepted'] for r in bundle['read_tools']['dialogue']['review']] == [False, True]
    research.assert_not_awaited()


def test_social_review_rewrites_an_invented_user_detail_even_in_a_conversational_draft():
    from app.dialogue_service import SharingReview

    review = SharingReview(user_task='分享通勤感受', reply_focus='conversation', invented_user_detail='挤了一天地铁')
    assert '挤了一天地铁' in review.scope_issue()


def test_second_rejection_cannot_be_published_as_success(monkeypatch):
    import app.dialogue_service as mod
    async def model(settings,schema,*args):
        return Answer(response_text='肯定适合') if schema is Answer else Review(user_task='选择',missed_requests=['没有处理忌口'])
    monkeypatch.setattr(mod,'model_json',model)
    result,status=asyncio.run(answer_dialogue(None,decision(),'不吃辣怎么选',[],ContextEnvelope(),None))
    assert status=='failed' and not result['read_tools']['dialogue']['published']
    assert '肯定适合' not in result['assistant']


def test_model_image_placeholders_are_revised_before_publication(monkeypatch):
    outputs = iter([
        Answer(response_text='可以看馆内实景。<image asset_id="not-a-media-ref"></image>'),
        Review(user_task='看图'),
        Answer(response_text='这次没有查到图片。'),
        Review(user_task='看图'),
    ])

    async def model(*args):
        return next(outputs)

    monkeypatch.setattr('app.dialogue_service.model_json', model)
    result, status = asyncio.run(answer_dialogue(None, decision(), '想看看照片', [], ContextEnvelope(), None))
    assert status == 'complete'
    assert result['assistant'] == '这次没有查到图片。'


def test_failed_fit_retrieves_again_and_returns_only_relevant_verified_cards(monkeypatch):
    import app.dialogue_service as mod
    requests = []
    async def read(settings, decision, *args, **kwargs):
        requests.append(decision.query)
        cards = [{'place':{'name':name}} for name in (['海滩'] if len(requests)==1 else ['海洋展馆','商场'])]
        return cards, {'dialogue_reads':[{'query':decision.query}]}, {'places':[], 'sources':[]}
    reviews = iter([Review(user_task='室内看展',missed_requests=['没有展馆'],evidence_query='海洋展馆'),
                    Review(user_task='室内看展',unsupported_assertions=[{'scope':'live_fact','text':'无法核实营业'}],
                           relevant_alternatives=[1,9])])
    async def model(settings,schema,*args):
        return Answer(response_text='今天肯定营业') if schema is Answer else next(reviews)
    monkeypatch.setattr(mod,'collect_dialogue_places',read)
    monkeypatch.setattr(mod,'model_json',model)
    choice=decision(city='青岛',query='海洋')
    result,status=asyncio.run(answer_dialogue(None,choice,'想改看室内海洋展',[],ContextEnvelope(),None))
    assert requests==['海洋','海洋展馆'] and status=='partial'
    assert result['place_cards']==[{'place':{'name':'海洋展馆'}}]
    assert '肯定营业' not in result['assistant'] and not result['read_tools']['dialogue']['published']


def test_style_preferences_cannot_veto_a_complete_reliable_reply_forever(monkeypatch):
    import app.dialogue_service as mod
    async def model(settings,schema,*args):
        return Answer(response_text='更喜欢历史就选博物院。') if schema is Answer else Review(user_task='二选一',issues=['可以更简短'])
    monkeypatch.setattr(mod,'model_json',model)
    result,status=asyncio.run(answer_dialogue(None,decision(),'爱历史，选哪个？',[],ContextEnvelope(),None))
    assert status=='complete' and result['assistant']=='更喜欢历史就选博物院。'
    assert len(result['read_tools']['dialogue']['review'])==1


def test_general_knowledge_discussion_is_not_treated_as_a_live_tool_claim(monkeypatch):
    import app.dialogue_service as mod
    async def model(settings,schema,*args):
        return Answer(response_text='偏爱建筑和山石，可以考虑留园。') if schema is Answer else Review(
            user_task='解释偏好变化',unsupported_assertions=[{'scope':'general_knowledge','text':'景观比较是一般知识，没有本轮查询'}])
    monkeypatch.setattr(mod,'model_json',model)
    result,status=asyncio.run(answer_dialogue(None,decision(),'更喜欢石头建筑呢？',[],ContextEnvelope(),None))
    assert status=='complete' and '留园' in result['assistant']


def test_model_cannot_invent_source_or_place_references(monkeypatch):
    import app.dialogue_service as mod
    async def model(settings,schema,*args):
        return Answer(response_text='找到了一家店',place_indices=[1],source_ids=['fake']) if schema is Answer else Review(user_task='查店')
    monkeypatch.setattr(mod,'model_json',model)
    result,status=asyncio.run(answer_dialogue(None,decision(),'查店',[],ContextEnvelope(),None))
    assert status=='failed' and result['place_cards']==[]


def test_glm_adapter_receives_real_roles():
    from app.model_client import create_model_response
    create=AsyncMock(return_value=SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content='{}'))],model='test'))
    messages=[{'role':'user','content':'先前问题'},{'role':'assistant','content':'先前建议'},{'role':'user','content':'纠正'}]
    client=SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    asyncio.run(create_model_response(client,SimpleNamespace(planner_provider='glm'),model='test',
        instructions='system',input_text='',conversation_messages=messages))
    assert create.call_args.kwargs['messages'][1:]==messages


def test_protocol_repair_keeps_schema_and_full_role_context(monkeypatch):
    import app.dialogue_service as mod
    replies=iter(['{"additionalProperties":false}', '{"mode":"discuss"}'])
    calls=[]
    async def create(*args,**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(status='completed',output_text=next(replies))
    client=SimpleNamespace(close=AsyncMock())
    monkeypatch.setattr(mod,'build_model_client',lambda settings:client)
    monkeypatch.setattr(mod,'create_model_response',create)
    value=asyncio.run(mod.model_json(SimpleNamespace(planner_model='model'),ReadPlan,'instructions',
        [{'role':'user','content':'不聊去哪了'}],'dialogue_answer'))
    assert value.mode=='discuss'
    assert len(calls)==2 and calls[0]['text_format']==calls[1]['text_format']
    assert calls[1]['conversation_messages'][0]['content']=='不聊去哪了'


def test_natural_reply_does_not_depend_on_json_generation(monkeypatch):
    import app.dialogue_service as mod
    calls=[]
    async def create(*args,**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(status='completed',output_text='好，午安。')
    monkeypatch.setattr(mod,'build_model_client',lambda settings:SimpleNamespace(close=AsyncMock()))
    monkeypatch.setattr(mod,'create_model_response',create)
    result=asyncio.run(mod.model_json(SimpleNamespace(planner_model='model'),Answer,'instructions',
        [{'role':'user','content':'我去睡午觉了'}],'dialogue_answer'))
    assert result.response_text=='好，午安。' and calls[0]['text_format'] is None
