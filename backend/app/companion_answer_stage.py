"""Shared model answer boundary. No execution tools or persistence authority."""
async def generate_answer(provider, context, need):
    from app.assistant_reliability import bounded_call
    return await bounded_call(lambda: provider.generate(context, need), stage="shared_answer",
        limit=20 if context.read_tool_context.get("completed_execution") else None)


def recent_turns(messages):
    """The production Companion history projection, shared with execution replies."""
    return [{"id": str(m.get("id", "legacy")), "user": str(m.get("user", ""))[:4000],
             "assistant": str(m.get("assistant", ""))[:3000]} for m in messages[-12:]]



def completed_context(message, history, conditions, view):
    from app.companion_contracts import CompanionContext
    from app.schemas import TravelGoalRouting
    days = {}
    for stop in view.get('stops', []):
        days.setdefault(stop['day_date'], []).append(stop['name'])
    turns = recent_turns(history)
    user = {key:conditions.get(key) for key in ('slots','preferences','requirements','saved_preferences','withdrawn') if conditions.get(key)}
    handoff = {
        'phase':'after_execution', 'original_request_already_executed':message,
        'actual_result':'candidate_published_not_saved',
        'user_explicit_conditions':user,
        'previous_assistant_suggestions_not_user_decisions': [t['assistant'] for t in turns if t['assistant']],
        'user_statements': [t['user'] for t in turns if t['user']],
        'actual_days':[{'day_index':i+1,'places':places} for i,places in enumerate(days.values())],
        'actual_changes':view.get('change_summary',[]),
        'constraint_checks':[{'requirement':c.get('source_quote'), 'status':c.get('status')}
                             for c in view.get('constraint_checks',[])],
        'warnings':view.get('warnings',[]),
        'original_selection_rationale':None,
        'scope':'Names and day membership are actual. Prior assistant venue attributes are not verified. Preferences are requests, not satisfaction. Card owns detailed times, routes, costs and save status.',
    }
    return CompanionContext(current_message='候选操作已完成。请承接用户的旅行需求，讨论当前安排与此前建议的差异和下一步取舍。无需重述卡片，也不要再次执行原请求。',
        travel_goal=TravelGoalRouting(goal_type='travel_chat',confidence=1,target_runtime='companion',mutation_requested=False,trip_context_required=False,knowledge_required=False,live_fact_likely_required=False),
        read_tool_context={'completed_execution':handoff})
