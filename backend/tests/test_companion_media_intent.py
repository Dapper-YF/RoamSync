"""Shared answer schemas must preserve optional media without granting actions."""
import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.companion_contracts import CompanionContext, InformationNeed
from app.companion_provider import ModelCompanionProvider
from app.assistant_reliability import active_turn, TurnDiagnostics
from app.config import Settings
from app.travel_goal_router import route_travel_goal


@pytest.mark.parametrize('mode', ['ordinary', 'candidate', 'completed', 'aspects'])
@pytest.mark.parametrize('visuals', [[], [{'subject':'古塔','kind':'architecture','city':'泉州'}], None, [{'subject':'古塔','kind':'invalid'}]])
def test_one_answer_preserves_media_and_optional_failures(monkeypatch,mode,visuals):
    import app.companion_provider as module
    reads={'candidate_consultation':True} if mode in {'candidate','aspects'} else {'completed_execution':{'facts':{}}} if mode=='completed' else {}
    if mode=='aspects': reads['answer_aspects']=['budget','walking']
    question='这座古塔的建筑细节是什么？'
    context=CompanionContext(current_message=question,travel_goal=route_travel_goal(question),read_tool_context=reads)
    payload={'budget':'预算尚未完整核实。','walking':'古塔的建筑细节。'} if mode=='aspects' else {'response_text':'古塔的建筑细节值得细看。'}
    if visuals is not None: payload['visual_subjects']=visuals
    calls=[]
    async def response(*args,**kwargs):
        calls.append(kwargs)
        schema=kwargs['text_format']['schema']
        assert 'visual_subjects' in schema['properties']
        if mode!='ordinary':
            assert schema['additionalProperties'] is False
            assert 'visual_subjects' in schema['required']
            assert not {'suggestions','planning_handoff','candidate_command'} & schema['properties'].keys()
        return SimpleNamespace(status='completed',output_text=json.dumps(payload),finish_reason='stop')
    monkeypatch.setattr(module,'get_settings',lambda:Settings(planner_api_key='test',planner_model='test'))
    monkeypatch.setattr(module,'build_model_client',lambda s:SimpleNamespace(close=AsyncMock()))
    monkeypatch.setattr(module,'create_model_response',response)
    async def run():
        diagnostics=TurnDiagnostics('media-intent-test');token=active_turn.set(diagnostics)
        try:
            draft=await ModelCompanionProvider().generate(context,InformationNeed(general_knowledge_allowed=True))
            assert bool(draft.visual_subjects)==bool(visuals and visuals[0]['kind']=='architecture')
            if draft.visual_subjects: assert draft.visual_subjects[0].city=='泉州'
            assert draft.response_text and not draft.suggestions and 'planning_handoff' not in draft.model_dump()
            assert diagnostics.events[-1]['stage']=='media_intent'
            assert diagnostics.events[-1]['status']==('schema_field_omitted' if visuals is None else 'invalid_media_field' if visuals and visuals[0]['kind']=='invalid' else 'selected' if visuals else 'not_selected')
        finally: active_turn.reset(token)
    asyncio.run(run())
    assert len(calls)==1


def test_scope_is_literal_or_relevant_server_context_not_old_candidate():
    from app.assistant_context import ContextEnvelope
    from app.assistant_images import media_city
    env=ContextEnvelope(browsing_city='苏州')
    before=env.model_dump()
    item={'subject':'开元寺','kind':'architecture','city':'泉州'}
    assert media_city(item,'泉州开元寺有什么特色？',env,{})==('泉州','current_user')
    assert media_city(item,'开元寺有什么特色？',env,{})==('','unknown')
    assert media_city({**item,'city':'苏州'},'泉州开元寺有什么特色？',env,{})==('','unknown')
    assert media_city({**item,'city':''},'开元寺有什么特色？',env,{})==('','unknown')
    assert media_city({'subject':'留园','city':'苏州'},'留园有什么景色？',env,
        {'media_context':{'city':'苏州','subjects':['留园'],'prepared_id':'p','presentation_hash':'h'}})==('苏州','related_context')
    assert env.model_dump()==before


def test_bad_optional_card_does_not_discard_valid_explanation_or_photo_hint():
    from app.companion_provider import drop_invalid_optional_suggestion_types
    from app.companion_contracts import CompanionDraft

    payload = {'response_text':'古塔的轮廓值得看。', 'visual_subjects':[{'subject':'古塔','kind':'architecture'}],
        'suggestions':[{'title':'古塔','summary':'参考建议','reasons':'模型错误地输出了一个字符串'}]}
    result = CompanionDraft.model_validate(drop_invalid_optional_suggestion_types(payload))
    assert result.response_text == payload['response_text']
    assert result.visual_subjects[0].subject == '古塔'
    assert result.suggestions == []


def test_visual_pronoun_after_current_named_focus_does_not_require_a_saved_suggestion():
    from app.companion_state import ConversationState, resolve_suggestions

    text = '苏州拙政园有什么值得看的地方？尤其是远香堂，我想了解一下它的建筑和景色。'
    assert resolve_suggestions(text, ConversationState()) == ([], [])
    assert resolve_suggestions('我想了解一下它的建筑和景色。', ConversationState())[1]


def test_placement_accepts_unique_subject_location_but_rejects_two_explanations():
    from app.answer_presentation import text_blocks,unique_block
    assert unique_block(text_blocks('先聊古塔。\n\n古塔在院落中央，建筑细节可细看。\n\n从古塔出发可以慢慢走。'),'古塔')=='b1'
    assert unique_block(text_blocks('古塔在南侧。\n\n古塔在北侧。'),'古塔') is None
    assert unique_block(text_blocks('古塔建筑特点。\n\n谈到古塔，另有一种看法。'),'古塔') is None


def test_scope_and_position_omissions_are_distinct_and_keep_body():
    from app.answer_presentation import prepare
    base={'user':'古塔有什么特色？','assistant':'古塔在南侧。\n\n古塔在北侧。','context':{'browsing_city':'苏州'},
        'visual_subjects':[{'subject':'古塔','kind':'architecture','city':'泉州'}]}
    discover=AsyncMock(side_effect=AssertionError('must not search'))
    p=asyncio.run(prepare(base,discover=discover))
    assert p['media_attempts'][0]['status']=='unknown_media_scope'
    p=asyncio.run(prepare({**base,'user':'泉州古塔有什么特色？'},discover=discover))
    assert p['media_attempts'][0]['status']=='ambiguous_position'
    assert not p['inserts'] and len(p['text_blocks'])==2
    discover.assert_not_called()


def test_explicit_request_does_not_replace_model_subject_scope_with_broad_cards():
    from app.assistant_context import ContextEnvelope
    from app.assistant_images import subjects_for_answer
    model_subject={'subject':'古塔','kind':'architecture','city':'泉州'}
    bundle={'assistant':'古塔是开元寺中的建筑。','visual_subjects':[model_subject],
        'place_cards':[{'place':{'name':'开元寺'}}]}
    assert subjects_for_answer(bundle,'泉州古塔的建筑有什么特色？可以配图。',ContextEnvelope(browsing_city='苏州'))==[model_subject]
