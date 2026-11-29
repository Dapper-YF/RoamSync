"""UI choices carry identity, never new generation or save authority."""
from copy import deepcopy
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.assistant_context import ContextEnvelope, PlaceChoiceBinding, restore_context
from app.conversation_candidate.place_choices import PlaceChoiceRequired, bound_place_choice, selected_place_ref, resume_place_question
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


def test_numbered_question_distinguishes_equal_addresses_and_binds_only_displayed_numbers():
    history, reply, _, _ = fixture()
    turn = history[0]
    cards = turn['place_cards']
    for _ in range(4):
        cards.append({'place': {**cards[0]['place'], 'place_id': str(uuid4())}, 'selection_question': reply})
    places = [SimpleNamespace(district='姑苏区', **card['place']) for card in cards]
    question = str(PlaceChoiceRequired('山塘街', places, turn['user']))
    assert '1. 山塘街（姑苏区）\n2. 山塘街（姑苏区）' in question
    assert '查看地图核对位置' in question
    turn['assistant'] = turn['task_outcome']['detail'] = question
    choose = lambda reply: selected_place_ref('山塘街', '苏州', history, reply)
    assert choose('第2项') == cards[1]['place']
    assert choose('第六项') == cards[5]['place']
    assert choose('姑苏区') is None
    assert choose('第七项') is None
    turn['assistant'] = turn['task_outcome']['detail'] = str(PlaceChoiceRequired('山塘街', places[:5], turn['user']))
    assert choose('第六项') is None


def test_selected_place_read_observation_cannot_hide_the_latest_identity_question():
    history,reply,binding,context=fixture()
    history.append({'user':'','place_cards':[{'place':{'name':'拙政园','city':'苏州'}}]})
    context=context.model_copy(update={'place_choice':binding})
    assert bound_place_choice(history,reply,binding)['place_id']==str(binding.place_id)
    assert selected_place_ref('山塘街','苏州',history,reply,binding)['place_id']==str(binding.place_id)
    decision=resume_place_question(context,history,reply)
    assert decision is not None
    bind_followup(context,history,reply,decision)
    assert context._continuation_request==history[0]['user']


@pytest.mark.parametrize('change',['none','changed_text','different_id','outside_scope'])
def test_place_resume_rebases_source_refs_only_to_the_original_scoped_user_turn(change):
    from app.assistant_capabilities import CapabilityDecision
    from app.conversation_candidate.commands import CandidateCommand
    from app.conversation_candidate.place_choices import remember_place_question
    history, reply, binding, context = fixture()
    turn = history[0]
    command = CandidateCommand.model_validate(context.conversation_memory['pending_generation']['place_question']['command'])
    command = command.model_copy(update={'source_refs':{'street':'user_3_span_1'}})
    decision = CapabilityDecision(intent='create',reason_code='explicit_write',candidate_command=command)
    question = SimpleNamespace(query='山塘街',choices=[SimpleNamespace(city='苏州市')])
    preceding = [{'id':str(uuid4()),'user':'先聊聊旅行'} for _ in range(3)]
    remember_place_question(context,preceding,turn['user'],decision,question,message_id=turn['id'])
    context = context.model_copy(update={'place_choice':binding})
    # Earlier messages disappear at a legitimate scope boundary. The request
    # itself remains the latest server-owned question in this same topic.
    if change == 'changed_text':
        context.conversation_memory['pending_generation']['place_question']['source_turns']['user_3_span_1']['text'] += '更改'
    if change == 'different_id':
        context.conversation_memory['pending_generation']['place_question']['source_turns']['user_3_span_1']['message_id'] = str(uuid4())
    if change == 'outside_scope':
        history = []
    resumed = resume_place_question(context,history,reply)
    if change == 'none':
        assert resumed.candidate_command.source_refs == {'street':'user_0_span_1'}
        assert resumed.candidate_command.plan == command.plan
        bind_followup(context,history,reply,resumed)
        assert context._continuation_request == turn['user']
    else:
        assert resumed is None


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


@pytest.mark.parametrize('condition', ['current', 'new_version', 'other_draft', 'saved', 'absent'])
def test_interrupted_edit_resumes_only_on_its_unsaved_version(condition):
    history, reply, binding, context = fixture()
    identity = uuid4()
    pending = context.conversation_memory['pending_generation']
    pending.update(kind='candidate_adjustment', draft_id=str(identity), draft_version=3)
    context = context.model_copy(update={'place_choice':binding})
    candidate = SimpleNamespace(id=uuid4() if condition=='other_draft' else identity,
        version=4 if condition=='new_version' else 3, saved=condition=='saved')
    result = resume_place_question(context,history,reply,None if condition=='absent' else candidate)
    if condition == 'current':
        assert result.intent == 'modify' and result.candidate_command.action == 'generate'
    else:
        assert result is None


@pytest.mark.parametrize('case', ['confirmed', 'wrong_id', 'unconfirmed', 'old_retained', 'no_choice'])
def test_confirmed_replacement_checks_identity_instead_of_user_alias(case):
    from app.conversation_candidate.edit_effect import validate_edit_effect
    from app.planning_continuation import PreviewNeedsInput
    destination = uuid4()
    old = plan({'name':'白城沙滩','item_ref':'beach','duration_minutes':60,'source_quote':'去白城沙滩'})
    new = plan({'name':'厦门园林植物园','item_ref':'park','duration_minutes':60,'source_quote':'去厦门植物园'})
    stop = new.days[0].items[0]
    stop.place_id = uuid4() if case=='wrong_id' else destination
    stop.identity_status = 'unknown' if case=='unconfirmed' else 'provider_confirmed'
    if case=='old_retained':
        new.days[0].items.append(old.days[0].items[0])
    choices = {} if case=='no_choice' else {'厦门植物园':destination}
    if case == 'confirmed':
        validate_edit_effect(old,new,'把白城沙滩换成厦门植物园',{1},confirmed_choice_ids=choices)
    else:
        with pytest.raises(PreviewNeedsInput):
            validate_edit_effect(old,new,'把白城沙滩换成厦门植物园',{1},confirmed_choice_ids=choices)
