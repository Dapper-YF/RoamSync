"""Snapshot/read/revalidate/persist boundary for semantic assistant turns."""
import asyncio
import re
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import select

from app.assistant_capabilities import (CapabilityDecision, answer_with_capabilities,
    decision_goal, failure_bundle, select_capabilities, validate_decision)
from app.assistant_context import ContextEnvelope, restore_context, capture_effective_requirements
from app.assistant_reliability import TurnDiagnostics, active_turn, bounded_call
from app.assistant_research import snapshot_signature
from app.database import AssistantSession
from app.travel_goal_router import route_travel_goal
from app.draft_promotion.contracts import PromotionError
from app.conversation_candidate.binding import conditions_hash
from app.assistant_operation import OperationSourceError


def checked_planning_draft(decision, message, envelope, diagnostics):
    from app.assistant_operation import approved_draft
    try:
        return approved_draft(decision, message)
    except OperationSourceError as exc:
        target = envelope.action_target
        bound = (getattr(decision, '_initial_generation_target', None) ==
            (str(target.trip_id), target.expected_version) if target else False)
        diagnostics.record('operation_source', 'blocked', code=exc.code,
            operation_types=[op.operation for op in decision.planning_draft.operations] if decision.planning_draft else [],
            server_empty_target=bool(bound))
        raise


async def load_saved_preferences(db, envelope, port):
    """Read the existing owner row in this turn's DB; no cache or write path."""
    from app.travel_preferences.service import preferences
    from app.travel_preferences.contracts import TravelPreferences
    from pydantic import ValidationError
    envelope._saved_preferences = {}
    owner = getattr(port, "owner", None)
    if not isinstance(owner, str) or not owner.strip() or len(owner) > 200:
        return envelope
    payload = await db.scalar(select(preferences.c.payload).where(preferences.c.owner_id == owner))
    try:
        envelope._saved_preferences = TravelPreferences.model_validate(payload or {}).model_dump(mode="json")
    except (ValidationError, TypeError):
        # Corrupt/legacy stored preferences cannot supply model instructions.
        envelope._saved_preferences = {}
    return envelope


async def semantic_turn(db, session_id, message, message_id, incoming, port, settings, selector=None, *, city_search=None,
                        selected_day_id=None, selected_activity_id=None):
    from app.assistant_service import AssistantToolError
    captured_at = datetime.now(ZoneInfo("Asia/Shanghai"))
    intentions = []
    focused_name = None
    legacy = incoming is None
    envelope = ContextEnvelope.model_validate(incoming or {"topic_id": "legacy"})
    row = await db.scalar(select(AssistantSession).where(AssistantSession.id == session_id)
        .with_for_update().execution_options(populate_existing=True))
    if row is None:
        raise AssistantToolError("对话不存在，请重新打开助手。")
    if any(m.get("id") == str(message_id) for m in row.messages):
        return row, None, {}
    # Persist receipt time before network work. A failed attempt retried after
    # midnight with the same message ID must not move the user's "tomorrow".
    capture_key = f"message-capture:{message_id}"
    receipt = (row.applied_actions or {}).get(capture_key)
    if isinstance(receipt, str):
        captured_at = datetime.fromisoformat(receipt).astimezone(ZoneInfo("Asia/Shanghai"))
    else:
        row.applied_actions = {**(row.applied_actions or {}), capture_key: captured_at.isoformat()}
    source_messages = [m for m in row.messages if not m.get("context") or m["context"].get("topic_id") == "legacy"] if legacy else list(row.messages)
    envelope, history = restore_context(envelope, source_messages)
    if envelope.place_choice is not None:
        from app.conversation_candidate.place_choices import bound_place_choice
        if not bound_place_choice(history, message, envelope.place_choice):
            raise AssistantToolError("地点选择已失效，请重新读取会话并回答最新的地点问题。")
    from app.travel_preferences.chat import capture_chat_interests
    preference_receipt = f"preferences-capture:{message_id}"
    if not (row.applied_actions or {}).get(preference_receipt):
        await capture_chat_interests(db, getattr(port, "owner", None), message)
        row.applied_actions = {**(row.applied_actions or {}), preference_receipt: True}
    envelope = await load_saved_preferences(db, envelope, port)
    if legacy:
        if not envelope.conversation_memory.get("epoch"):
            history = source_messages
        envelope = envelope.model_copy(update={"read_trip_id": row.trip_id})
    from app.assistant_memory import apply_memory, reset_requested, bootstrap_memory, literal_conditions
    envelope = bootstrap_memory(envelope, history)
    conditions_before_turn = conditions_hash(envelope)
    if reset_requested(message):
        envelope, history, _ = apply_memory(envelope, history, message, message_id)
    envelope, history, literal_changed = apply_memory(envelope, history, message, message_id, literal_conditions(message), today=captured_at.date())
    signature = snapshot_signature(row)
    trip_id = envelope.read_trip_id or (None if envelope.conversation_memory.get("detached_trip") else row.trip_id)
    summary = None
    read_snapshot = None
    if trip_id:
        from app.account_scope import require_owned_trip
        await require_owned_trip(db, row.owner_id, trip_id)
        from app.saved_trip_reads import load_saved_trip_read
        try:
            read_snapshot = await load_saved_trip_read(db, trip_id, message,
                selected_day_id=selected_day_id, selected_activity_id=selected_activity_id,
                revision_ref={'id':envelope.action_target.revision_id,'hash':envelope.action_target.revision_hash,
                    'run_id':row.latest_run_id} if envelope.action_target and envelope.action_target.revision_id
                    and envelope.action_target.revision_hash and row.latest_run_id else None)
        except ValueError as exc:
            raise AssistantToolError(str(exc)) from exc
        summary = read_snapshot.selection_summary(message)
        if not sum(read_snapshot.counts_by_date.values()) and not read_snapshot.item_count:
            summary['content_state']='pending_generation'
    if not trip_id and not row.pending_action:
        from app.assistant_memory import recover_origin_destination
        envelope = recover_origin_destination(envelope, history)
    envelope = capture_effective_requirements(envelope, message, message_id=message_id)
    baseline = route_travel_goal(message, history[-12:], pending_action=row.pending_action)
    if not trip_id and not row.pending_action:
        from app.planning_continuation import remember_request
        envelope = remember_request(envelope, history, message, message_id)
    candidate_snapshot = None if reset_requested(message) else row.pending_action
    resumed_run_id = None
    if trip_id and row.latest_run_id and isinstance(row, AssistantSession):
        from app.database import PlanningRun
        from app.assistant_recovery import project_planning_outcome
        run = await db.get(PlanningRun, row.latest_run_id)
        if run is not None and run.trip_id == trip_id:
            envelope, outcome = project_planning_outcome(envelope, history, run, summary.get('version'))
            summary = {**summary, 'planning_outcome':outcome}
    await db.commit()
    from app.conversation_candidate.service import current_draft, candidate_action
    from app.planning_continuation import remember_candidate_adjustment, candidate_result_requested, candidate_adjustment_source
    candidate = None
    original_port = port
    class CachedReads:
        def __init__(self):
            self.places = {}
        def __getattr__(self, name):
            if name == "service":
                service = original_port.service
                class ObservedPlaces:
                    def __getattr__(self, key):
                        return getattr(service, key)
                    async def query_route(self, *args, **kwargs):
                        from app.assistant_stream import public_work
                        async with public_work("route"):
                            return await service.query_route(*args, **kwargs)
                return ObservedPlaces()
            return getattr(original_port, name)
        async def get_place(self, place_id):
            key = str(place_id)
            if key not in self.places:
                self.places[key] = await original_port.get_place(place_id)
            return self.places[key]
    port = CachedReads()
    diagnostics = TurnDiagnostics(str(message_id))
    token = active_turn.set(diagnostics)
    independent_read=None
    read_status=None
    try:
        try:
            async with asyncio.timeout(diagnostics.remaining()):
                if incoming is not None and 'displayed_candidate' in incoming:
                    from app.conversation_candidate.service import check_displayed_candidate
                    check_displayed_candidate(row.pending_action,
                        ContextEnvelope.model_validate(incoming).displayed_candidate,
                        getattr(port, 'owner', None), envelope.topic_id)
                from app.assistant_stream import public_work
                if candidate_snapshot and getattr(port, "draft_repository", None):
                    async with public_work("candidate_read"):
                        candidate = await current_draft(port, candidate_snapshot, envelope.topic_id)
                else:
                    candidate = None
                if candidate:
                    from app.conversation_candidate.dialogue import candidate_status
                    envelope._candidate_view = candidate_status(dict(candidate_snapshot.get('presentation') or {}))
                    if candidate_snapshot.get('conditions_hash') != conditions_hash(envelope):
                        envelope._candidate_view['stage']='needs_review' 
                    prior_candidate_memory = envelope.conversation_memory
                    envelope=remember_candidate_adjustment(envelope,candidate,message,message_id,history)
                    summary = {**(summary or {}), "candidate": {"draft_id": str(candidate.id), "version": candidate.version,
                        "city": candidate.city, "plan": candidate.plan.model_dump(mode="json")}}
                    pending = envelope.conversation_memory.get('pending_generation') or {}
                    if pending.get('blocker') and pending.get('draft_id') and (pending['draft_id'], pending.get('draft_version')) != (str(candidate.id), candidate.version):
                        # Stale authority blocks replay, not unrelated dialogue.
                        # The existing publication CAS still guards every write.
                        pending['blocker'] = {**pending['blocker'], 'kind':'version_conflict',
                            'detail':'未完成操作对应的方案版本已变化，需要核对当前方案后重新决定。'}
                # A persisted planning clarification may consume a field answer,
                # without minting new mutation authority from a date/budget.
                if ("planning_field_follow_up" in baseline.signals and history
                    and history[-1].get("goal_routing", {}).get("target_runtime") == "planning"
                    and not envelope.conversation_memory.get("pending_generation")):
                    diagnostics.selection = {"intent": "create", "capabilities": [],
                        "reason_code": "planning_field_follow_up", "argument_source": "saved_planning_dialogue"}
                    return None, baseline, {"execution_summary": diagnostics.summary("complete"), "_semantic_context": envelope.model_dump(mode="json"), "_semantic_history_ids": [str(m.get("id")) for m in history]}
                # Selected IDs are user scope; only the existing port's exact
                # readable Place identities establish their discussion city.
                # Do not trust frontend city text, search a catalog, or promote
                # this page context to a durable city/preference declaration.
                selected_clarification = ""
                if envelope.discussing_place_ids:
                    from app.assistant_places import load_places
                    selected_ids=set(envelope.discussing_place_ids)
                    try:
                        _, selected_places, _ = await bounded_call(lambda: load_places(port,
                            envelope.model_copy(update={"discussing_place_id":None}), message),
                            stage="selected_place_context",limit=8)
                    except Exception:
                        selected_places=[]
                    resolved_ids={place.place_id for place in selected_places}
                    cities={place.city.strip().removesuffix("市") for place in selected_places}
                    current_city=(envelope.conversation_memory.get("slots",{}).get("city") or {}).get("value")
                    withdrawn_city=("city" in envelope.conversation_memory.get("withdrawn",{}) and not current_city)
                    if (resolved_ids!=selected_ids or not selected_places or "" in cities
                        or any(place.city.strip()=="未知城市" for place in selected_places)):
                        selected_clarification="部分已选地点暂时无法通过服务端核实，请重新选择这些地点后再继续讨论；不会用其他地点替代。"
                    elif len(cities)!=1:
                        selected_clarification="所选地点分属不同城市，请先选择同一城市的地点，或明确这次要讨论哪座城市。"
                    elif withdrawn_city:
                        selected_clarification="目的地已撤销或待定，请先明确这次要讨论的城市；不会用已选地点自动恢复已撤销的目的地。"
                    elif current_city and str(current_city).removesuffix("市") not in cities:
                        selected_clarification="当前明确的目的地与所选地点城市不一致，请重新选择该城市的地点后继续。"
                    else:
                        if not current_city:
                            envelope=envelope.model_copy(update={"browsing_city":selected_places[0].city})
                        envelope._verified_selected_city=(selected_places[0].city,
                            tuple(sorted(selected_ids,key=str)))
                        history=[*history,{"user":"","place_cards":[{"place":place.model_dump(mode="json")} for place in selected_places]}]
                # A single focused UI place retains its original read path;
                # a multi-selection must never absorb an unrelated old focus.
                elif envelope.discussing_place_id:
                    place = await bounded_call(lambda: port.get_place(envelope.discussing_place_id), stage="place_context", limit=8)
                    if place:
                        focused_name = place.name
                        history = [*history, {"user": "", "place_cards": [{"place": place.model_dump(mode="json")}]}]
                changed = list(literal_changed)
                schedule_revision = None
                try:
                    from app.conversation_candidate.dialogue import ambiguity_question, evidence_question
                    from app.conversation_candidate.commands import candidate_assent
                    assent = candidate_assent(message)
                    last_turn = history[-1] if history else {}
                    pending_choice = bool(selected_clarification or envelope.conversation_memory.get("pending_generation")
                        or (last_turn.get("assistant") or "").rstrip().endswith(("？", "?")) and not
                        re.search(r"(?:保存|采用|确认).{0,10}(?:候选|行程|安排)|保存到我的安排", last_turn.get("assistant","")[-70:]))
                    offer_visible = bool(candidate and incoming and incoming.get("displayed_candidate") and not pending_choice)
                    from app.conversation_candidate.local_edits import compile_local_edits
                    local_preview = bool(candidate and not trip_id and selector is None
                        and not (envelope.place_choice or envelope.action_target or envelope.route_request or selected_clarification))
                    local_command = (compile_local_edits(candidate.plan, message)
                        if local_preview else None)
                    if (local_preview and not local_command
                            and candidate_snapshot.get('conditions_hash') == conditions_before_turn):
                        from app.conversation_candidate.schedule_evidence import compile_schedule_revision
                        schedule_revision = compile_schedule_revision(candidate.plan, message)
                    target = envelope.action_target
                    saved_edit = None
                    if (read_snapshot and selector is None and target and target.operation == 'plan_trip'
                        and str(target.trip_id) == read_snapshot.trip['id'] and target.expected_version == read_snapshot.trip['version']
                        and not (envelope.place_choice or envelope.route_request or selected_clarification
                            or envelope.conversation_memory.get('pending_generation'))):
                        from app.saved_operation_bindings import saved_duration_draft
                        saved_edit = saved_duration_draft(message, read_snapshot)
                    question = ambiguity_question(message,candidate) if not local_command else None
                    if schedule_revision:
                        from app.conversation_candidate.commands import CandidateCommand
                        decision = CapabilityDecision(intent='create', reason_code='explicit_write',
                            candidate_command=CandidateCommand(action='generate', source_quote=schedule_revision.authorization,
                                plan=schedule_revision.plan.model_dump(mode='json')))
                        diagnostics.record('candidate_timing_bound', 'completed', item_count=len(schedule_revision.changed_refs))
                    elif local_command:
                        decision = CapabilityDecision(intent='modify', reason_code='explicit_write', candidate_command=local_command)
                        diagnostics.record('candidate_edit_bound', 'completed', operations=[patch.operation for patch in local_command.patches])
                    elif saved_edit:
                        decision = CapabilityDecision(intent='modify', reason_code='explicit_write', planning_draft=saved_edit,
                            authorization_quote=saved_edit.operations[0].raw_text)
                        diagnostics.record('saved_duration_edit_bound', 'completed')
                    elif question:
                        decision=CapabilityDecision(intent='clarify',reason_code='missing_arguments',clarification=question)
                    elif assent and candidate:
                        decision = (CapabilityDecision(intent="direct", reason_code="stable_knowledge") if offer_visible else
                            CapabilityDecision(intent="clarify", reason_code="missing_arguments", clarification="你是想确认当前这份行程并保存到我的安排吗？请在当前候选旁确认。"))
                    elif candidate and evidence_question(message):
                        decision=CapabilityDecision(intent='direct',reason_code='stable_knowledge')
                    elif selected_clarification:
                        decision=CapabilityDecision(intent="clarify",reason_code="missing_arguments",clarification=selected_clarification)
                    elif envelope.route_request or (envelope.route_reference and re.search(r'刚(?:才|刚|在|查)|这(?:条|段)(?:步行)?路线',message)
                            and re.search(r'路线|分钟|多久|多远|距离|步行',message)
                            and not re.search(r'另外|换成|改成|重新查|不查|不用查',message)):
                        decision = CapabilityDecision(intent="route", capabilities=["route"], reason_code="route_requested")
                    elif candidate and candidate_result_requested(message) and not candidate_adjustment_source(envelope,history,message):
                        decision=CapabilityDecision(intent='direct',reason_code='stable_knowledge')
                    else:
                        from app.conversation_candidate.place_choices import resume_place_question
                        from app.assistant_capabilities import route_mode_followup
                        decision = route_mode_followup(message, history)
                        if decision is None and not trip_id:
                            decision = resume_place_question(envelope, history, message, candidate)
                        if decision is None and not candidate and not trip_id and not envelope.conversation_memory.get('pending_generation'):
                            from app.assistant_images import visual_exploration_subject
                            focus = visual_exploration_subject({}, message, envelope, require_answer=False)
                            if focus:
                                # One literal visual question, with its named
                                # focus and dependent pronouns kept together.
                                decision = CapabilityDecision(intent='direct', reason_code='stable_knowledge', city=focus['city'])
                        if decision is None:
                            decision = await (selector or select_capabilities)(settings, message, history, envelope, summary)
                    if candidate and decision._dialogue:
                        envelope = envelope.model_copy(update={'conversation_memory': prior_candidate_memory})
                    updates = list(decision.memory_updates)
                    from app.assistant_memory import candidate_scalar_updates
                    planning_updates = candidate_scalar_updates(decision, message, today=captured_at.date())
                    updates.extend(planning_updates)
                    literal_city = decision.city.removesuffix("市")
                    # A validated, explicitly mentioned conversational city must
                    # not disappear just because the selector omitted its duplicate
                    # memory patch. Comparisons, quoted and hypothetical cities
                    # still pass the same user-evidence guards below.
                    if (not candidate and literal_city and literal_city in message and not any(u.field == "city" for u in updates)
                        and not ("city" in literal_changed and "city" in envelope.conversation_memory.get("withdrawn", {}))
                        and not re.search(re.escape(literal_city) + r"(?:市)?(?:和|与|还是|或|、)|(?:和|与|还是|或|、)" + re.escape(literal_city), message)):
                        from app.assistant_memory import MemoryUpdate
                        updates.append(MemoryUpdate(field="city", value=literal_city, source_quote=literal_city))
                    if candidate and 'city' not in literal_changed:
                        # A read's city belongs to that read. Only a literal
                        # destination decision or authorized new-plan source
                        # can replace the destination of the active candidate.
                        updates = [u for u in updates if u.field != 'city' or u in planning_updates]
                    envelope, history, selected_changed = apply_memory(envelope, history, message, message_id, updates, today=captured_at.date())
                    changed = list(dict.fromkeys([*changed, *selected_changed]))
                    if changed:
                        diagnostics.record("context", "completed", fields=list(dict.fromkeys(changed)))
                    if envelope.conversation_memory.get("detached_trip") and not envelope.read_trip_id:
                        trip_id, summary, read_snapshot = None, None, None
                    # The corrected conversational city wins over an older UI city.
                    city = (envelope.conversation_memory.get("slots", {}).get("city") or {}).get("value")
                    if city and decision.city and decision.city not in message:
                        decision = decision.model_copy(update={"city": city})
                    decision = validate_decision(decision, message, history, envelope,
                        [*[c["place"] for m in history[-3:] for c in m.get("place_cards", [])],
                         *([{"city": summary["destination"]}] if summary and summary.get("destination") else [])])
                    if (candidate and decision.intent in {'direct','lookup'} and decision.read_tasks
                        and not decision.candidate_command and not decision.planning_draft and not decision.creation
                        and not any(t.capabilities or t.calculation or t._clarification for t in decision.read_tasks)):
                        # One candidate consultation needs one full answer, not
                        # duplicate advice leaves about the same snapshot.
                        decision=decision.model_copy(update={'intent':'direct','read_tasks':[], 'capabilities':[],
                            'names':[],'origin':'','destination':'','near_name':''})
                    if candidate and not decision._dialogue and decision.intent != 'clarify' and candidate_adjustment_source(envelope,history,message):
                        pending=envelope.conversation_memory.get('pending_generation') or {}
                        if (pending.get('draft_id')==str(candidate.id) and pending.get('draft_version')==candidate.version
                            and (decision.candidate_command is None or decision.candidate_command.action not in {'generate', 'modify'})):
                            raise ValueError('当前行程更新尚未生成，不能以聊天确认代替候选更新。')
                except Exception as exc:
                    extracted=getattr(exc,'condition_updates',())
                    if extracted:
                        envelope,history,recovered=apply_memory(envelope,history,message,message_id,
                            extracted,today=captured_at.date())
                        changed=list(dict.fromkeys([*changed,*recovered]))
                        if recovered:
                            diagnostics.record('context','completed',fields=recovered,source='verified_failed_selection_facts')
                    diagnostics.failure("selection", exc)
                    # This fail-closed whitelist cannot turn a failed decision
                    # into a fabricated live answer or a write request.
                    from app.companion_information import determine_information_need
                    from app.companion_contracts import CompanionContext
                    need = determine_information_need(CompanionContext(current_message=message, travel_goal=baseline), [])
                    safe = (baseline.target_runtime == "companion" and need.general_knowledge_allowed
                        and not envelope.discussing_place_id and not candidate and not trip_id)
                    unsafe = bool(envelope.conversation_memory.get('pending_generation') or re.search(r"查|搜|来源|官方|实时|天气|营业|票|预约|路线|多久到|修改|创建|生成|候选|保存|采用|安排|规划|地址|位置|附近|具体门店", message))
                    if safe and not unsafe:
                        decision = CapabilityDecision(intent="direct", reason_code="stable_knowledge")
                    else:
                        raise
                diagnostics.selection = {"intent": decision.intent, "capabilities": decision.capabilities,
                    "reason_code": decision.reason_code, "argument_source": "current_user_scoped_history_or_selected_place"}
                goal = decision_goal(decision, baseline)
                if candidate and not decision._dialogue and decision.candidate_command is None and (not assent or offer_visible):
                    # An explicit current literal decision uses the same strict
                    # command validator and displayed-version writer; a missing
                    # redundant model wrapper cannot turn adopt into Execution.
                    from app.conversation_candidate.commands import CandidateCommand, validate_command
                    for action in ('adopt', 'discard'):
                        literal = CandidateCommand(action=action, source_quote=message.strip())
                        try:
                            validate_command(literal, message)
                        except ValueError:
                            continue
                        decision = decision.model_copy(update={'intent':'modify', 'candidate_command':literal,
                            'authorization_quote':literal.source_quote})
                        goal = decision_goal(decision, baseline)
                        break
                command = decision.candidate_command if decision.intent in {"create", "modify"} else None
                pending_task = envelope.conversation_memory.get('pending_generation') or {}
                formal_continuation = (pending_task.get('kind') == 'formal_clarification'
                    and decision.task_followup == 'resume' and envelope._continuation_request)
                independent_read=None
                if decision.intent in {'create','modify','execution'} and decision.read_tasks:
                    reader=decision.model_copy(update={'intent':'lookup','candidate_command':None,
                        'planning_draft':None,'creation':None,'authorization_quote':'','memory_updates':[],
                        'saved_intentions':[],'capabilities':list(dict.fromkeys(c for t in decision.read_tasks for c in t.capabilities))})
                    independent_read,read_status=await answer_with_capabilities(settings,reader,message,history,
                        envelope,port,db,trip_id,session_id,message_id,decision_goal(reader,baseline),read_snapshot=read_snapshot)
                    diagnostics.record('independent_read',read_status)
                candidate_conditions_changed = bool(candidate and candidate_snapshot.get("conditions_hash") != conditions_hash(envelope))
                if formal_continuation:
                    from uuid import UUID
                    from app.planning_graph_runtime import execute_planning_run
                    from app.schemas import PlanningRunDecision
                    from app.database import PlanningRun
                    if str(trip_id) != pending_task['trip_id'] or summary.get('version') != pending_task['trip_version']:
                        from app.conversation_candidate.service import CandidateBindingError
                        raise CandidateBindingError('正式行程版本已变化，请先核对新版后再决定。')
                    resumed_run_id = UUID(pending_task['run_id'])
                    await db.rollback()
                    await execute_planning_run(resumed_run_id, decision=PlanningRunDecision(decision='clarify', answer=message))
                    run = await db.get(PlanningRun, resumed_run_id, populate_existing=True)
                    from app.assistant_recovery import project_planning_outcome
                    envelope, outcome = project_planning_outcome(envelope, history, run, summary.get('version'))
                    if run.status != 'awaiting_clarification':
                        envelope.conversation_memory.pop('pending_generation', None)
                    text = ('；'.join((run.pending_interrupt or {}).get('questions', [])) if run.status == 'awaiting_clarification'
                        else '补充信息已交给原规划任务继续处理。请查看候选状态；确认采用前不会保存修改。')
                    bundle, status = failure_bundle(envelope, text), 'failed' if run.status == 'failed' else 'complete'
                    bundle['task_outcome'] = outcome
                    goal = baseline.model_copy(update={'target_runtime':'companion','mutation_requested':False})
                elif command and not trip_id and getattr(port, "draft_repository", None) and getattr(port, "owner", None):
                    from app.conversation_candidate.service import build_candidate, publish_candidate, decide_candidate
                    from app.conversation_candidate.commands import validate_command
                    try:
                        from app.planning_continuation import generation_authorization
                        generation_authorization(command, message, envelope, history)
                        if candidate_conditions_changed and command.action != "generate":
                            raise ValueError("旅行条件已经变化，原候选尚未更新，不能保存或只应用部分修改。请按新条件重新生成候选。")
                        if command.action in {"generate", "modify"}:
                            if candidate:
                                from app.assistant_stream import emit
                                emit('status', message='正在更新行程候选…')
                            diagnostics.record("candidate_prepare", "running")
                            view = (candidate_snapshot or {}).get('presentation')
                            previous = None
                            if (command.action == 'modify' or schedule_revision) and view and view.get('prepared_id'):
                                from app.draft_promotion.repository import get_prepared
                                try:
                                    previous = await get_prepared(db, port.owner, view['prepared_id'])
                                except PromotionError as exc:
                                    if exc.code != 'prepared_not_found':
                                        raise
                                await db.rollback()
                            revised, prepared = await build_candidate(command, decision, message, history, envelope,
                                port, candidate, today=captured_at.date(),
                                base_presentation=view, previous_preparation=previous, schedule_revision=schedule_revision)
                            diagnostics.record("candidate_prepare", "completed")
                            from app.assistant_stream import progress
                            progress('candidate_checks', 'completed', blockers=bool(prepared.coverage.blockers))
                            memory = dict(envelope.conversation_memory)
                            if prepared.coverage.blockers and memory.get('pending_generation'):
                                memory['pending_generation'] = {**memory['pending_generation'],
                                    'draft_id':str(revised.id), 'draft_version':revised.version,
                                    'blocker':{'kind':'needs_input','code':'preview_constraints',
                                        'detail':'；'.join(prepared.coverage.blockers), 'write_result':'preview_published'}}
                            else:
                                memory.pop('pending_generation', None)
                            envelope = envelope.model_copy(update={'conversation_memory':memory})
                            published = await publish_candidate(db, owner=port.owner, session_id=session_id,
                                signature=signature, topic=envelope.topic_id, message_id=message_id, message=message,
                                envelope=envelope, draft=revised, prepared=prepared,
                                old=candidate if candidate is not None and (command.action == "modify" or revised.id==candidate.id) else None,read_bundle=independent_read)
                            diagnostics.record("candidate_publish", "completed", write_result="preview_published")
                            from app.assistant_stream import committed_session
                            committed_session(published, "candidate")
                            progress('candidate_published', 'completed')
                            from app.shared_answer import complete_candidate_answer
                            published = await complete_candidate_answer(db, published, message_id=message_id,
                                message=message, envelope=envelope)
                            return published, None, {}
                        if not candidate_action(candidate_snapshot, port.owner, envelope.topic_id):
                            raise ValueError("当前没有可采用的候选，请先生成并核对安排。")
                        from app.assistant_routes import CandidateDecisionInput
                        from app.draft_promotion.service import DraftPromotionService
                        from sqlalchemy.ext.asyncio import async_sessionmaker
                        view = candidate_snapshot["presentation"]
                        await db.rollback()
                        writer = DraftPromotionService(port.draft_repository,
                            async_sessionmaker(db.bind, expire_on_commit=False), port.service)
                        result = await decide_candidate(writer, port.owner, session_id, CandidateDecisionInput(
                            protocol_version=2, request_id=message_id, prepared_id=view["prepared_id"],
                            prepared_hash=view["prepared_hash"], presentation_hash=view["presentation_hash"],
                            accept=command.action == "adopt"), user_message=message)
                        return result, None, {}
                    except (ValueError, PromotionError) as exc:
                        from app.assistant_recovery import retain_outcome, recovery_reply
                        envelope, outcome = retain_outcome(envelope, message, message_id, exc, candidate=candidate)
                        from app.conversation_candidate.place_choices import PlaceChoiceRequired, remember_place_question
                        if isinstance(exc, PlaceChoiceRequired):
                            remember_place_question(envelope, history, message, decision, exc, message_id=message_id, candidate=candidate)
                        bundle, status = await recovery_reply(settings, envelope, message, outcome)
                        if isinstance(exc, PlaceChoiceRequired):
                            bundle['place_cards'] = [{
                                'place': {**place.model_dump(mode='json'), 'place_id': str(place.ref.place_id),
                                    'source': place.source.provider, 'retrieved_at': place.source.fetched_at.isoformat()},
                                'role': 'discussed', 'suggestion_ids': [],
                                'detail_path': f'/places/{place.ref.place_id}',
                                'reason_kind': 'assistant_advice_unverified',
                                'selection_question': f'{exc.request}。选择{place.name}（{place.address or place.district or place.city}）'
                            } for place in exc.choices]
                        goal = baseline.model_copy(update={"target_runtime": "companion", "mutation_requested": False})
                elif candidate and candidate_result_requested(message):
                    view=candidate_snapshot['presentation']
                    text=('这次调整还没完成，行程卡暂时保留上一版。' if candidate_conditions_changed
                        else '当前行程已显示在行程卡中，你可以继续告诉我想改哪里。')
                    bundle,status=failure_bundle(envelope,text),'partial' if candidate_conditions_changed else 'complete'
                    goal=baseline.model_copy(update={'target_runtime':'companion','mutation_requested':False})
                elif candidate and goal.target_runtime != "companion":
                    # A missing/unsupported edit command cannot create a new Trip
                    # from metadata or silently discard the current candidate.
                    bundle, status = failure_bundle(envelope, "这项调整还没有形成可核对的局部操作，原候选保持不变。请说明要调整的地点和停留时长。"), "complete"
                    goal = baseline.model_copy(update={"target_runtime": "companion", "mutation_requested": False})
                elif decision.intent == "create" and not trip_id and getattr(port, "draft_repository", None) and getattr(port, "owner", None):
                    from app.assistant_operation import approved_tool_decision
                    proposed = approved_tool_decision(decision, message, envelope, today=captured_at.date())
                    text = proposed.reply if proposed.tool == "reply" else "这次还没有生成可核对的地点、时段和路线候选，尚未创建旅行。请重试生成候选，确认保存前可以继续调整。"
                    from app.assistant_recovery import retain_outcome, recovery_reply
                    from app.planning_continuation import PreviewNeedsInput
                    error = PreviewNeedsInput(text) if proposed.tool == 'reply' else ValueError(text)
                    envelope, outcome = retain_outcome(envelope, message, message_id, error)
                    bundle, status = await recovery_reply(settings, envelope, message, outcome)
                    goal = baseline.model_copy(update={"target_runtime": "companion", "mutation_requested": False})
                elif baseline.mutation_requested and goal.target_runtime == 'companion' and (candidate or trip_id) and decision.intent == 'direct':
                    bundle, status = failure_bundle(envelope, '本次修改尚未形成可执行候选；当前候选和正式安排保持原样。请明确要修改的活动与内容。'), 'failed'
                else:
                    bundle = None
                if settings.saved_intentions_enabled:
                    from app.saved_intentions import validate_proposals
                    intentions = validate_proposals(decision.saved_intentions, message, focused_name)
                if intentions and decision.intent == "direct":
                    goal = baseline.model_copy(update={"target_runtime": "companion", "goal_type": "travel_chat", "mutation_requested": False})
                if goal.target_runtime != "companion":
                    from app.assistant_operation import approved_tool_decision
                    draft = checked_planning_draft(decision, message, envelope, diagnostics)
                    metadata = {"execution_summary": diagnostics.summary("complete" if read_status in {None,'complete'} else 'partial'),
                        "_semantic_context": envelope.model_dump(mode="json"),
                        "_semantic_history_ids": [str(m.get("id")) for m in history],
                        "_semantic_requested_places": [name for name in decision.names if name in message],
                        "_semantic_read_bundle":independent_read,
                        "_semantic_session_signature": signature}
                    if decision.intent in {"create", "modify"}:
                        tool = approved_tool_decision(decision, message, envelope, today=captured_at.date())
                        metadata["_semantic_tool_decision"] = tool.model_dump(mode="json")
                        if draft:
                            metadata["_semantic_draft"] = draft.model_dump(mode="json")
                        if tool.tool == "create_trip":
                            from app.assistant_service import prepare_action
                            kwargs = {"city_search": city_search} if city_search is not None else {}
                            try:
                                action = await prepare_action(db, tool, None, [], user_text=message, current_message=message, **kwargs)
                            except AssistantToolError as exc:
                                metadata["_semantic_tool_decision"] = {"tool":"reply", "reply":str(exc)}
                            else:
                                action["user_request"] = message
                                if draft:
                                    action["approved_draft"] = draft.model_dump(mode="json")
                                metadata["_semantic_prepared_action"] = action
                    return None, goal, metadata
                # Persisted conditions are context for a reply, not a completed
                # conversational act. The ordinary answer path remains active.
                if decision.intent == 'clarify' and envelope.conversation_memory.get('pending_generation') and bundle is None:
                    from app.assistant_recovery import retain_outcome, recovery_reply
                    from app.planning_continuation import PreviewNeedsInput
                    envelope, outcome = retain_outcome(envelope, message, message_id, PreviewNeedsInput(decision.clarification, fields=["target_activity"] if question else []))
                    # The selector already supplied the question; no second
                    # model is needed for this pre-execution clarification.
                    bundle = failure_bundle(envelope, decision.clarification, read_tools={'write_result':{'status':'not_applied'}})
                    bundle['task_outcome'] = {**outcome, 'next_step':'answer_question'}
                    status = 'complete'
                if bundle is not None:
                    pass
                elif intentions and decision.intent == "direct":
                    bundle, status = failure_bundle(envelope, "正在保存这项明确打算。"), "complete"
                elif decision.saved_intentions and not settings.saved_intentions_enabled:
                    bundle, status = failure_bundle(envelope, "独立打算保存尚未启用。原话保留在这次对话中，但还没有保存为可独立查看的事项。"), "complete"
                else:
                    bundle, status = await answer_with_capabilities(settings, decision, message, history,
                        envelope, port, db, trip_id, session_id, message_id, goal, read_snapshot=read_snapshot)
                from app.assistant_images import image_requested, request_context, photo_followup_context
                if image_requested(message):
                    bundle['media_request_context']=request_context(decision,message) or photo_followup_context(history,envelope,message)
                cities={t.city.removesuffix('市') for t in [decision,*decision.read_tasks]
                    if t.city and t.city.removesuffix('市') in message}
                if len(cities)==1:bundle['media_request_city']=next(iter(cities))
                if independent_read:
                    bundle['assistant']+='\n\n同时查询：\n'+independent_read['assistant']
                    if status=='failed' and read_status!='failed':
                        status='partial'
                    for key in ('read_tools','place_cards'):
                        if key in independent_read:
                            bundle[key]=independent_read[key]
                # The legacy conversation projector may return unresolved words
                # such as "哪里"; it is not a geographical identity authority.
                from app.companion_information import explicit_destination
                destination = explicit_destination(message)
                if ("city" not in envelope.conversation_memory.get("withdrawn", {})
                    and not envelope.conversation_memory.get("slots", {}).get("city") and isinstance(destination, str)
                    and 2 <= len(destination) <= 6 and destination in message):
                    from app.assistant_memory import MemoryUpdate
                    envelope, _, _ = apply_memory(envelope, history, message, message_id,
                        [MemoryUpdate(field="city", value=destination, source_quote=destination)])
                    bundle["context"] = envelope.model_dump(mode="json")
                # Optional media is resolved once, after正文 persistence, by the
                # shared send_message boundary. It cannot fail this business turn.
        except Exception as exc:
            diagnostics.failure("turn", exc)
            # Tool errors do not publish partial unvalidated model output.
            from app.assistant_stream import emit
            emit("reset")
            from app.saved_trip_reads import SavedTripReadStale
            from app.conversation_candidate.service import CandidateBindingError
            from app.assistant_reliability import failure_message, failure_explanation
            bundle, status = (failure_bundle(envelope, str(exc), read_tools={
                'itinerary_read': {'status': 'needs_retry', 'reason': 'saved_trip_changed'}})
                if isinstance(exc, SavedTripReadStale) else failure_bundle(envelope, failure_message(exc))), "failed"
            from app.assistant_reliability import error_details
            if error_details(exc).get('finish_reason') in {'sensitive','content_filter'}:
                bundle = failure_bundle(envelope, '这次回答无法提供。可以换个旅行问题继续聊。')
            if isinstance(exc, CandidateBindingError):
                from app.assistant_recovery import retain_outcome
                envelope, outcome = retain_outcome(envelope, message, message_id, exc, candidate=candidate)
                bundle = failure_bundle(envelope, str(exc), read_tools={
                    'write_result': {'status': 'not_applied', 'reason': exc.code}})
                bundle['task_outcome'] = {**outcome, 'next_step':'review_version'}
            if isinstance(exc, OperationSourceError):
                bundle = failure_bundle(envelope,
                    '这次没有形成可核对的规划请求，尚未开始生成；原安排保持不变。请重新发送要求。',
                    read_tools={'write_result': {'status': 'not_applied'}})
                status = 'partial'
            elif not isinstance(exc, (CandidateBindingError, SavedTripReadStale)) and envelope.conversation_memory.get('pending_generation'):
                from app.assistant_recovery import retain_outcome, recovery_reply
                envelope, outcome = retain_outcome(envelope, message, message_id, exc, candidate=candidate)
                bundle, status = await recovery_reply(settings, envelope, message, outcome)
            if not trip_id and re.search(r'生成|帮我安排|帮我规划', message) and not diagnostics.public_answer:
                phase = 'candidate_prepare' if any(e['stage']=='candidate_prepare' for e in diagnostics.events) else 'selection'
                published_ok = any(e['stage']=='candidate_publish' and e['status']=='completed' for e in diagnostics.events)
                if not published_ok:
                    bundle['assistant'] = ('这次候选尚未生成，也没有保存行程。'
                        if phase == 'selection' else '这次候选准备没有完成，未发布新候选，也没有正式保存。')
                    bundle['assistant'] += failure_message(exc)
                    bundle['task_outcome'] = {'kind':'execution_failed','stage':phase,'write_result':'not_applied',
                        'saved':False,'failure':diagnostics.failure('planning_request',exc)}
            if diagnostics.public_answer and not independent_read:
                bundle['assistant'] = diagnostics.public_answer.rstrip() + '\n\n' + failure_explanation(error_details(exc)) + '以上内容已保留，可以重新发送问题继续。'
                status = 'partial'
            if independent_read:
                bundle['assistant']='本次操作未形成有效修改候选，正式安排未改变。\n\n已执行的独立查询：\n'+independent_read['assistant']
                bundle['read_tools']={**independent_read.get('read_tools',{}),'write_result':{'status':'not_applied'}}
                bundle['place_cards']=independent_read.get('place_cards',[])
                status='partial' if read_status!='failed' else 'failed'
            goal = baseline.model_copy(update={"target_runtime": "companion", "goal_type": "travel_chat", "mutation_requested": False})
        bundle["execution_summary"] = diagnostics.summary(status)
        if status == "failed":
            # Do not leave a streamed partial answer visible after failure.
            from app.assistant_stream import emit
            emit("reset")
        # Reader SELECTs might have opened a transaction before failing.
        await db.rollback()
        fresh = await db.scalar(select(AssistantSession).where(AssistantSession.id == session_id)
            .with_for_update().execution_options(populate_existing=True))
        if fresh is None:
            raise AssistantToolError("对话已清除，请重新打开助手。")
        if any(m.get("id") == str(message_id) for m in fresh.messages):
            return fresh, None, {}
        if snapshot_signature(fresh) != signature:
            await db.rollback()
            raise AssistantToolError("对话已有新的决定，请重新读取当前状态后再查询。")
        pending = fresh.pending_action or {}
        current_city = (envelope.conversation_memory.get("slots", {}).get("city") or {}).get("value")
        if (pending.get("kind") == "itinerary_candidate_v2" and
            (reset_requested(message) or pending.get("topic_id") != envelope.topic_id or
             current_city and current_city.removesuffix("市") != pending.get("presentation", {}).get("city", "").removesuffix("市"))):
            fresh.pending_action = None
        elif pending.get("kind") == "itinerary_candidate_v2" and pending.get("conditions_hash") != conditions_hash(envelope):
            view = {**pending["presentation"], "stage": "needs_review", "status_reason":"已记录新的旅行条件，当前候选尚未按新条件更新；内容和版本仍保留。请继续明确调整后再保存。"}
            fresh.pending_action = {**pending, "presentation": view}
        if intentions and status != "failed" and decision.intent == "direct":
            from app.saved_intentions import persist_proposals
            city = (envelope.conversation_memory.get("slots", {}).get("city") or {}).get("value") or envelope.browsing_city
            saved = await persist_proposals(db, session_id, message_id, intentions, captured_at, city)
            text = "已记下：" + "；".join(f"{i['intended_date'] or '日期未定'} {i['time_period'] or '时间未定'} · {i['place_text']}" for i in saved)
            text += "。具体地点尚待核对；没有创建旅行或调整其他活动。可在我的安排查看或撤销。"
            bundle.update({"assistant": text, "saved_intentions": saved, "intention_write_result": "saved"})
        if status != "failed":
            from app.assistant_memory import attach_saved_preference_usage
            attach_saved_preference_usage(bundle, envelope)
        bundle['memory_update_receipt'] = envelope.conversation_memory.get('latest_receipt', {})
        fresh.messages = [*fresh.messages, {**bundle, "id": str(message_id), "user": message,
            "tool": "reply", "run_id": str(resumed_run_id) if resumed_run_id else None, "goal_routing": goal.model_dump(mode="json")}]
        await db.commit()
        return fresh, None, {}
    finally:
        active_turn.reset(token)
