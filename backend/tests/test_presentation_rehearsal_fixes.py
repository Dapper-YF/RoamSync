import asyncio
from datetime import UTC, date, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest
from openai import APIConnectionError, APITimeoutError

from app.conversation_candidate.schedule_evidence import trip_window
from app.conversation_candidate.place_choices import PlaceChoiceRequired
from app.drafts.service import _safe_failure, _failure_message, _draft_model_schema
from app.assistant_context import ContextEnvelope
from app.assistant_images import photo_followup_context
from app.answer_presentation import prepare
from app.proactive.service import weather_date_scope, check_weather

ORIGINAL = '2026年12月5日我一个人去苏州玩一天，想上午去拙政园，下午逛平江路。9点到17点，市内步行，总预算500元。帮我排个一日行程，先给我看看。'


@pytest.mark.parametrize('text,answering', [(ORIGINAL, False),
    ('确认，09:00–17:00。', True), ('游玩时间是上午九点到下午五点。', True),
    ('我去苏州玩一天。上午9点到下午5点，步行。', False),
    ('就按9点到17点。', True)])
def test_literal_travel_windows(text, answering):
    assert trip_window(text, answering_window=answering)[0] == ((9, 0), (17, 0))


@pytest.mark.parametrize('text', [
    '去苏州玩一天。拙政园开放9点到17点。',
    '去苏州玩一天。预约9点到17点。',
    '如果9点到17点游玩可以吗？', '别按9点到17点安排。',
    '朋友说“9点到17点”，我还没定。', '9点到17点开会。', '9点到17点，10点到18点。'])
def test_other_clock_roles_do_not_authorize_window(text):
    assert trip_window(text, answering_window=True) is None


def test_continuation_retains_the_original_supplied_window():
    assert trip_window('地点选第一个，继续。', [{'user': ORIGINAL}], continuing=True)[0] == ((9, 0), (17, 0))


def test_place_count_matches_displayed_options():
    places = [SimpleNamespace(name='拙政园', district='姑苏区', city='苏州', address=f'白塔东路{i}号') for i in range(6)]
    assert '找到一个匹配' in str(PlaceChoiceRequired('拙政园', places[:1], None))
    question = str(PlaceChoiceRequired('拙政园', places, None))
    assert '找到6个匹配' in question
    assert '6. 拙政园（姑苏区，白塔东路5号）' in question


def test_connection_cause_is_safe_and_user_can_retry():
    request = httpx.Request('POST', 'https://secret.invalid/?token=SECRET')
    exc = APIConnectionError(request=request)
    exc.__cause__ = ConnectionRefusedError(111, 'SECRET network details')
    diagnostic = _safe_failure(exc)
    assert diagnostic['causes'][-1] == {'type': 'ConnectionRefusedError', 'errno': 111}
    assert 'SECRET' not in str(diagnostic) + _failure_message(exc)
    assert '代理' in _failure_message(exc)
    assert '超时' in _failure_message(APITimeoutError(request))
    assert 'schedule_constraints' not in str(_draft_model_schema())


def test_two_advice_tasks_generate_one_complete_reply(monkeypatch):
    from app import assistant_capabilities as module
    decision = module.CapabilityDecision(intent='direct', reason_code='stable_knowledge', read_tasks=[
        module.ReadTask(source_quote='拙政园有什么值得看', city='苏州', names=['拙政园']),
        module.ReadTask(source_quote='平江路有什么值得看', city='苏州', names=['平江路'])])
    leaf = AsyncMock(return_value=({'assistant':'一段完整建议'}, 'complete'))
    monkeypatch.setattr(module, '_answer_leaf', leaf)
    goal = SimpleNamespace(mutation_requested=False)
    question = '我喜欢园林、老街，拙政园和平江路分别有什么值得慢慢看的？'
    result = asyncio.run(module.answer_with_capabilities(None, decision, question, [],
        ContextEnvelope(browsing_city='苏州'), None, None, None, 'session', 'message', goal))
    assert result[0]['assistant'] == '一段完整建议'
    leaf.assert_awaited_once()
    assert leaf.call_args.args[2] == question
    assert leaf.call_args.args[1].names == ['拙政园','平江路']


def test_generic_photo_followup_is_bound_to_latest_user_focus_and_current_message():
    env = ContextEnvelope(browsing_city='苏州')
    history = [{'user':'介绍苏州拙政园的建筑，尤其是远香堂。', 'assistant':'远香堂面向水池。'}]
    question = '可以给我一张真实的照片看看吗？'
    context = photo_followup_context(history, env, question)
    assert context == [{'subject':'远香堂','city':'苏州','kind':'architecture'}]
    lookup = AsyncMock(return_value={'url':'test-resource','topic':'远香堂','file_id':'42'})
    turn = {'user': question, 'assistant':'好的。', 'context':env.model_dump(mode='json'),
        'media_request_context': context}
    result = asyncio.run(prepare(turn, discover=lookup))
    lookup.assert_awaited_once_with('远香堂', '苏州', 'architecture')
    assert result['image_delivery']['status'] == 'awaiting_browser'
    assert result['resources']['image-0']['topic'] == '远香堂'
    assert not photo_followup_context(history, env, '给我平江路的照片')
    assert not photo_followup_context(history + [{'user':'换个话题聊小吃','assistant':'好。'}], env, question)
    assert not photo_followup_context(history, ContextEnvelope(browsing_city='南京'), question)


def test_resolved_photo_followup_does_not_ask_for_the_subject_again(monkeypatch):
    from app import assistant_capabilities as module
    decision = module.CapabilityDecision(intent='clarify',reason_code='missing_arguments',clarification='想看哪里的照片？')
    leaf = AsyncMock(side_effect=AssertionError('Pure media request needs no prose model'))
    monkeypatch.setattr(module, '_answer_leaf', leaf)
    history = [{'user':'介绍苏州拙政园的建筑，尤其是远香堂。','assistant':'远香堂面向水池。'}]
    bundle, status = asyncio.run(module.answer_with_capabilities(None,decision,'可以给我一张真实的照片看看吗？',
        history,ContextEnvelope(browsing_city='苏州'),None,None,None,'session','message',SimpleNamespace(mutation_requested=False)))
    assert status == 'complete' and bundle['assistant'] == '远香堂 · 参考照片'
    assert bundle['visual_subjects'][0]['subject'] == '远香堂'
    leaf.assert_not_awaited()


@pytest.mark.parametrize('start,end,status', [
    ('2026-11-01','2026-11-10','not_applicable'),
    ('2026-11-18','2026-11-19','outside_forecast'),
    ('2026-11-17','2026-11-18',None),
    ('2026-11-11','2026-11-11',None)])
def test_weather_scope_uses_trip_timezone_and_skips_inapplicable_network(start,end,status):
    now = datetime(2026,11,10,16,1,tzinfo=UTC)  # Nov 11 in Shanghai
    trip = SimpleNamespace(start_date=date.fromisoformat(start), end_date=date.fromisoformat(end),
        timezone='Asia/Shanghai', version=1, archived_at=None)
    result = weather_date_scope(trip, now)
    assert (result[0] if result else None) == status
    if result:
        assert asyncio.run(check_weather(None, trip, 'owner', now=now)) == result
