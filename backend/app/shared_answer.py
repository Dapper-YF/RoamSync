"""Shared answer boundary: no execution ports; publication precedes generation."""
from copy import deepcopy
import asyncio
from sqlalchemy import select
from app.database import AssistantSession
from app.companion_provider import ModelCompanionProvider
from app.companion_contracts import CompanionContext, InformationNeed
from app.schemas import TravelGoalRouting
from app.assistant_reliability import bounded_call, record_failure
from app.assistant_memory import memory_prompt

async def generate_answer(provider, context, need):
    if context.read_tool_context.get('completed_execution'):
        from app.assistant_stream import public_work
        async with public_work('candidate_answer'):
            return await bounded_call(lambda: provider.generate(context, need), stage="shared_answer")
    return await bounded_call(lambda: provider.generate(context, need), stage="shared_answer")


def candidate_media_context(view):
    return {'city':view.get('city',''),'subjects':[s.get('name') for s in view.get('stops',[])],
        'prepared_id':view.get('prepared_id'),'presentation_hash':view.get('presentation_hash')}

def candidate_context(message,messages,envelope):
    from app.conversation_candidate.dialogue import read_facts,evidence_question,evidence_answer_aspects
    facts=read_facts(envelope._candidate_view)
    facts['verify_evidence_only']=evidence_question(message)
    return CompanionContext(current_message=message,
        travel_goal=TravelGoalRouting(goal_type='travel_chat',confidence=1,target_runtime='companion',
            mutation_requested=False,trip_context_required=False,knowledge_required=False,live_fact_likely_required=False),
        recent_turns=[{'user':m.get('user',''),'assistant':m.get('assistant','')} for m in messages[-8:]],
        assistant_context={'browsing_city':envelope.browsing_city},
        read_tool_context={'candidate_read':facts,'candidate_consultation':True,'answer_aspects':evidence_answer_aspects(message),'user_conditions':memory_prompt(envelope),
            'user_requirement_records':[deepcopy(r) for r in envelope.requirement_records
                if r.get('status')=='active' and r.get('source',{}).get('kind')=='user_explicit']})

def completed_context(message, messages, conditions, view):
    # Keep full measured facts available, with explicit provenance. No authority.
    facts = {k: deepcopy(view.get(k)) for k in (
        'city','stage','constraint_checks','warnings','blockers','change_summary')}
    facts['days'] = {}
    for stop in view.get('stops', []):
        facts['days'].setdefault(stop.get('day_date', 'unknown'), []).append(stop.get('name'))
    facts['retained_windows'] = [{k:w.get(k) for k in ('day_date','kind','label','start_time','end_time')}
        for w in view.get('windows',[])]
    from app.conversation_candidate.dialogue import read_facts
    evidence = read_facts({**view, 'stops': view.get('stops', [])})
    for key in ('operation_executed_this_turn', 'background_retry_available', 'routes'):
        evidence.pop(key)
    facts.update(evidence)
    names = {stop.get('ref'): stop.get('name') for stop in view.get('stops', [])}
    facts['route_evidence'] = {
        'scope':'Only measured travel between scheduled stops; excludes all walking inside venues and hotel access.',
        'legs':[
            {'day_date': leg.get('day_date'), 'from': names.get(leg.get('from_ref')),
             'to': names.get(leg.get('to_ref')), 'mode': leg.get('mode'),
             'duration_minutes': leg.get('duration_minutes'),
             'distance_km': round(leg['distance_meters'] / 1000, 1) if leg.get('distance_meters') is not None else None,
             'provider': leg.get('provider')}
            for leg in view.get('routes', [])
        ],
        'total_walking_and_effort':'unknown', 'venue_effort_comparison':'not_verified'}
    facts.update(saved=False, operation_completed=True, actual_result='itinerary_preview_published',
        original_selection_rationale=None)
    return CompanionContext(current_message=message,
        travel_goal=TravelGoalRouting(goal_type='travel_chat', confidence=1, target_runtime='companion',
            mutation_requested=False, trip_context_required=False, knowledge_required=False, live_fact_likely_required=False),
        read_tool_context={'completed_execution': {
            'facts':facts, 'user_original_request_already_executed':message, 'user_conditions':conditions,
            'history':[{'user_statement':m.get('user','')} for m in messages[-8:]],
            'historical_assistant_claims_are_not_execution_evidence':True,
            'answer_task': (
                '用一小段口语化中文回应这轮用户关心的事。首次排程可以说安排的思路，调整时直接说改了哪一处以及实际影响。'
                '时间轴就在下方，不逐项复述，不例行播报保存状态、预算或核验清单。'
                '有冲突时说清具体卡在哪里、怎样可以调整。能影响用户决定的提醒，挑最相关的一项自然带过。'
                '只在确有帮助时提路程，分钟和公里须分别取自 duration_minutes 和 distance_km；若不需要距离，省略即可。'
            ),
            'phase':'answer_only_after_commit'}})

async def complete_candidate_answer(db, published, *, message_id, message, envelope):
    session_id = published.id
    view = deepcopy((published.pending_action or {}).get('presentation', {}))
    binding = (view.get('prepared_id'),view.get('presentation_hash'))
    context = completed_context(message, [m for m in published.messages if m.get('id') != str(message_id)],
                                memory_prompt(envelope), view)
    context.read_tool_context['completed_execution']['facts']['activity_counts'] = next(
        ((m.get('task_outcome') or {}).get('activity_counts') for m in published.messages if m.get('id')==str(message_id)),None)
    from app.conversation_candidate.place_choices import confirmed_choice_reply
    previous = published.messages[-2] if len(published.messages) >= 2 else None
    choice_reply = confirmed_choice_reply(previous, message, view)
    # End the ORM read transaction before waiting on a model.
    await db.rollback()
    answer, failure, answer_result = None, None, None
    try:
        if choice_reply:
            answer, answer_result = choice_reply, []
        else:
            draft = await generate_answer(ModelCompanionProvider(), context,
                InformationNeed(general_knowledge_allowed=True))
            answer = draft.response_text
            answer_result = [s.model_dump(mode='json') for s in draft.visual_subjects]
    except asyncio.CancelledError:
        # Publication is durable. Settle only this pending explanation, even
        # when a newer conversation message has since been appended.
        await db.rollback()
        fresh = await db.scalar(select(AssistantSession).where(AssistantSession.id == session_id)
            .with_for_update().execution_options(populate_existing=True))
        if fresh:
            from app.assistant_stream import public_steps
            fresh.messages = [{**m, 'dialogue_status':'cancelled', 'status':'cancelled',
                'assistant':'候选已提交，尚未正式保存；结果说明已停止。', 'public_progress':public_steps('cancelled')}
                if m.get('id') == str(message_id) and m.get('dialogue_status') == 'pending' else m for m in fresh.messages]
            await db.commit()
        raise
    except Exception as exc:
        failure = record_failure('candidate_answer', exc, str(message_id))
    try:
        fresh = await db.scalar(select(AssistantSession).where(AssistantSession.id == session_id)
            .with_for_update().execution_options(populate_existing=True))
        current = (fresh.pending_action or {}).get('presentation', {}) if fresh else {}
        if (not fresh or (current.get('prepared_id'),current.get('presentation_hash')) != binding
            or not fresh.messages or fresh.messages[-1].get('id') != str(message_id)
            or fresh.messages[-1].get('dialogue_status') in {'complete','cancelled'}):
            if fresh:
                fresh.messages = [{**m, 'dialogue_status':'failed',
                    'assistant':'这次候选说明未完成；对话或候选版本已变化，请查看当前候选。'}
                    if m.get('id') == str(message_id) and m.get('dialogue_status') == 'pending' else m
                    for m in fresh.messages]
            await db.commit()
            return fresh or published
        fresh.messages = [{**m, **({'assistant':answer,'dialogue_status':'complete', 'visual_subjects':answer_result} if answer else
            {'assistant':'候选已提交，尚未正式保存；这次对话回答未完成，候选仍可查看和修改。','dialogue_status':'failed','dialogue_failure':failure}),
            'media_context':candidate_media_context(view)} if m.get('id') == str(message_id) else m
            for m in fresh.messages]
        from app.assistant_reliability import active_turn
        turn = active_turn.get()
        if turn:
            fresh.messages = [{**m, 'execution_summary':turn.summary('complete' if answer else 'partial')}
                if m.get('id')==str(message_id) else m for m in fresh.messages]
        await db.commit()
        return fresh
    except Exception as exc:
        record_failure('candidate_answer_delivery', exc, str(message_id))
        await db.rollback()
        # A recoverable delivery failure must not return a permanent pending
        # receipt as if the explanation succeeded. Preserve publication.
        fresh = await db.scalar(select(AssistantSession).where(AssistantSession.id == session_id)
            .with_for_update().execution_options(populate_existing=True))
        if fresh:
            from app.assistant_stream import public_steps
            fresh.messages = [{**m, 'dialogue_status':'failed',
                'assistant':'候选已提交，尚未正式保存；结果说明未完成。',
                'public_progress':public_steps('failed')}
                if m.get('id') == str(message_id) and m.get('dialogue_status') == 'pending' else m for m in fresh.messages]
            await db.commit()
            return fresh
        raise
