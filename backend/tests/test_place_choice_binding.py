"""UI choices carry identity, never new generation or save authority."""
from copy import deepcopy
from uuid import uuid4

import pytest

from app.assistant_context import ContextEnvelope, PlaceChoiceBinding, restore_context
from app.conversation_candidate.place_choices import bound_place_choice, selected_place_ref, resume_place_question
from app.planning_continuation import remember_request, bind_followup
from test_candidate_input_authority import plan


def fixture():
    mid, first, second = uuid4(), uuid4(), uuid4()
    request = '请生成苏州一天候选，去山塘街，暂时不要保存。'
    reply = request + '。选择山塘街（姑苏区）'
    places = [{'place_id':str(pid),'name':'山塘街','city':'苏州市','address':'姑苏区'} for pid in (first, second)]
    command = {'action':'generate','source_quote':request,'plan':plan({
        'item_ref':'street','name':'山塘街','duration_minutes':60,'source_quote':request}).model_dump(mode='json')}
    pending = {'message_id':str(mid),'request':request,'topic_id':'test',
        'blocker':{'code':'PlaceChoiceRequired','kind':'needs_input','message_id':str(mid)},
        'place_question':{'query':'山塘街','city':'苏州市','resolved':{},'command':command,'spans':{}}}
    context = ContextEnvelope(topic_id='test', browsing_city='苏州', conversation_memory={'pending_generation':pending})
    turn = {'id':str(mid),'user':request,'assistant':'「山塘街」有几个匹配',
        'task_outcome':{'code':'PlaceChoiceRequired','detail':'「山塘街」有几个匹配'},
        'context':context.model_dump(mode='json'),
        'place_cards':[{'place':place,'selection_question':reply} for place in places]}
    binding = PlaceChoiceBinding(question_message_id=mid, place_id=second)
    return [turn], reply, binding, context


def test_same_label_selects_exact_second_identity_and_resumes_original_preview():
    history, reply, binding, context = fixture()
    context = context.model_copy(update={'place_choice':binding})
    original = deepcopy(context.conversation_memory)
    context = remember_request(context, history, reply, uuid4())
    assert context.conversation_memory == original
    selected = selected_place_ref('山塘街','苏州',history,reply,binding)
    assert selected['place_id'] == str(binding.place_id)
    decision = resume_place_question(context,history,reply)
    assert decision is not None
    bind_followup(context,history,reply,decision)
    assert context._continuation_request == history[0]['user']
    assert decision.candidate_command.action == 'generate'
    assert decision.candidate_command.source_quote == history[0]['user']
    assert selected_place_ref('山塘街','杭州',history,reply,binding) is None


@pytest.mark.parametrize('change',['question','place','reply','later_turn','outcome','no_history'])
def test_stale_forged_and_modified_choices_are_rejected(change):
    history, reply, binding, _ = fixture()
    if change == 'question': binding = binding.model_copy(update={'question_message_id':uuid4()})
    if change == 'place': binding = binding.model_copy(update={'place_id':uuid4()})
    if change == 'reply': reply += '现在确认保存'
    if change == 'later_turn': history.append({'id':str(uuid4()),'user':'取消'})
    if change == 'outcome': history[0]['task_outcome']['code'] = 'Other'
    if change == 'no_history': history = []
    assert bound_place_choice(history,reply,binding) is None


def test_choice_is_not_inherited_or_accepted_across_city_or_topic():
    history, reply, binding, context = fixture()
    history[0]['context']['place_choice'] = binding.model_dump(mode='json')
    restored, _ = restore_context(ContextEnvelope(topic_id='test'), history)
    assert restored.place_choice is None
    for incoming in (ContextEnvelope(topic_id='other',place_choice=binding),
                     ContextEnvelope(topic_id='test',browsing_city='杭州',place_choice=binding)):
        restored, scoped = restore_context(incoming,history)
        assert bound_place_choice(scoped,reply,restored.place_choice) is None


def test_invalid_binding_stops_before_model_or_preference_capture(monkeypatch):
    import asyncio
    from types import SimpleNamespace
    from unittest.mock import AsyncMock
    from app.assistant_turn import semantic_turn
    from app.assistant_service import AssistantToolError
    history, reply, binding, _ = fixture()
    row = SimpleNamespace(id=uuid4(),messages=history,applied_actions={})
    db = SimpleNamespace(scalar=AsyncMock(return_value=row),commit=AsyncMock())
    selector, capture = AsyncMock(), AsyncMock()
    monkeypatch.setattr('app.travel_preferences.chat.capture_chat_interests',capture)
    incoming = ContextEnvelope(topic_id='test',place_choice=binding.model_copy(update={'place_id':uuid4()}))
    with pytest.raises(AssistantToolError,match='地点选择已失效'):
        asyncio.run(semantic_turn(db,row.id,reply,uuid4(),incoming.model_dump(mode='json'),SimpleNamespace(),None,selector))
    selector.assert_not_awaited()
    capture.assert_not_awaited()
    db.commit.assert_not_awaited()
    # A response-lost retry of an already committed ID returns its original row.
    result = asyncio.run(semantic_turn(db,row.id,reply,history[0]['id'],incoming.model_dump(mode='json'),SimpleNamespace(),None,selector))
    assert result[0] is row


@pytest.mark.parametrize('changed',['none','city','identity','name'])
def test_exact_choice_is_refreshed_without_substituting_a_search_result(changed):
    import asyncio
    from datetime import UTC, datetime, timedelta
    from types import SimpleNamespace
    from unittest.mock import AsyncMock
    from app.place_content.contracts import Place
    from app.conversation_candidate.service import resolve_plan
    history, reply, binding, _ = fixture()
    now = datetime.now(UTC)
    place = Place(ref={'place_id':uuid4() if changed == 'identity' else binding.place_id,
        'external_ref':{'provider_place_id':'fixture'}},name='另一条街' if changed == 'name' else '山塘街',
        city='杭州' if changed == 'city' else '苏州市',category='other',address='姑苏区',
        location={'longitude':120.59,'latitude':31.32},
        source={'source_url':'https://fixture.invalid','fetched_at':now,'expires_at':now+timedelta(hours=1)})
    service = SimpleNamespace(get_place=AsyncMock(return_value=place),search=AsyncMock())
    value = plan({'item_ref':'street','name':'山塘街','duration_minutes':60,'source_quote':history[0]['user']})
    call = resolve_plan(value,'苏州',SimpleNamespace(service=service),history,reply,choice_binding=binding)
    if changed == 'none':
        result = asyncio.run(call)
        assert result.days[0].items[0].place_id == binding.place_id
    else:
        with pytest.raises(ValueError,match='所选地点已无法核实'):
            asyncio.run(call)
    service.search.assert_not_awaited()
