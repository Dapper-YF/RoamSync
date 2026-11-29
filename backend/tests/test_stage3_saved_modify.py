from app.assistant_capabilities import CapabilityDecision
from app.assistant_operation import approved_draft
from test_formal_write_protection import sample


def test_saved_duration_command_and_preview_question_have_separate_scope():
    from app.assistant_capabilities import validate_decision
    from app.assistant_context import ContextEnvelope
    from app.saved_operation_bindings import saved_duration_draft
    from app.saved_trip_reads import SavedTripReadSnapshot

    museum, beach = '厦门市博物馆', '白城沙滩'
    day = '2026-11-26'
    snapshot = SavedTripReadSnapshot(
        trip={'version': 2}, days=({'day_id': 'day', 'date': day, 'position': 0},),
        activities=tuple({'name': name, 'date': day, 'time': time, 'activity_id': name}
            for name, time in [(museum, '09:00'), (beach, '13:21')]),
        items=({'label': '午餐', 'day_date': day, 'start': '12:00', 'id': 'meal'},),
        counts_by_date={day: 2}, item_count=1, captured_at='', selected_day_id='day')
    directive = f'把{museum}的停留时间改成75分钟'
    message = f'{directive}，{beach}和午餐照旧。先给我看看怎么改。'
    draft = saved_duration_draft(message, snapshot)
    assert draft and draft.operations[0].raw_text == directive
    assert draft.operations[0].activity_mentions == [museum]
    proposed = CapabilityDecision(intent='modify', reason_code='explicit_write',
        authorization_quote=directive, planning_draft=draft)
    decision = validate_decision(proposed, message, [], ContextEnvelope())
    assert decision.intent == 'modify'
    assert approved_draft(decision, message).operations[0] == draft.operations[0]
    for consulted in [
        f'如果{directive}会怎样？', '先给我看看怎么改。',
        f'{directive}，{museum}照旧。', f'{directive}，然后删除午餐。',
        f'{directive}，再查一下票价。', f'{message}保存这份安排。',
    ]:
        assert saved_duration_draft(consulted, snapshot) is None


def test_supported_duration_edit_reuses_existing_rules_after_model_unsupported():
    text = '请把第一天人民公园的停留改为60分钟，其他活动与午餐保持不变。先给修改候选，等我明确采用再保存。'
    decision = CapabilityDecision(intent='modify', reason_code='explicit_write', authorization_quote=text,
        planning_draft={'primary_intent':'unsupported', 'operations':[{'operation':'unsupported','raw_text':text}],
            'confidence':.5, 'parser':'model', 'parser_version':'v1'})
    draft = approved_draft(decision, text)
    assert draft.primary_intent == 'replan_trip'
    assert draft.operations[0].activity_mentions
    assert not draft.operations[0].place_mentions


def test_redundant_malformed_saved_wrapper_is_repairable_only_without_new_semantics():
    from app.assistant_capabilities import _repairable_saved_wrapper
    text = '把人民公园改为60分钟，午餐不变'
    raw = dict(intent='modify', reason_code='explicit_write', authorization_quote=text,
        planning_draft={'primary_intent':'replan_trip','operations':[{'operation':'replan_trip',
            'raw_text':text,'activity_mentions':['人民公园']}],'confidence':.9,'parser':'model','parser_version':'v1'},
        candidate_command={'action':'modify','patches':[{'item_ref':'人民公园',
            'duration_minutes':60,'source_quote':'把人民公园改为60分钟'}],'source_refs':[]})
    assert not _repairable_saved_wrapper(raw, {'id':'saved'})
    empty = {**raw, 'candidate_command':{'action':'modify','plan':None,'patches':[],'source_refs':[]}}
    assert _repairable_saved_wrapper(empty, {'id':'saved'})
    raw['candidate_command']['patches'][0]['duration_minutes'] = 90
    assert not _repairable_saved_wrapper(raw, {'id':'saved'})


def test_wrapper_cannot_drop_contradictory_quote_or_borrow_peer_operation():
    from app.assistant_capabilities import _repairable_saved_wrapper
    raw = dict(intent='modify', reason_code='explicit_write', planning_draft={
        'primary_intent':'replan_trip','operations':[{'operation':'replan_trip',
        'raw_text':'甲园60分钟','activity_mentions':['甲园']}, {'operation':'replan_trip',
        'raw_text':'乙馆90分钟','activity_mentions':['乙馆']}], 'confidence':.9,'parser':'model','parser_version':'v1'},
        candidate_command={'action':'modify','source_quote':'不要修改'})
    assert not _repairable_saved_wrapper(raw, {'id':'saved'})
    raw['candidate_command'] = {'action':'modify','patches':[{'item_ref':'甲园','source_quote':'乙馆90分钟','duration_minutes':90}]}
    assert not _repairable_saved_wrapper(raw, {'id':'saved'})
    raw['candidate_command']['patches'] = None
    assert not _repairable_saved_wrapper(raw, {'id':'saved'})


def test_accept_only_target_changes_unchanged_peer_row_is_identical(sample):
    import asyncio
    from sqlalchemy import select
    from app.database import Activity, PlanRevision
    from app.plan_revision_service import accept_plan_revision
    from test_formal_write_protection import pending_revision
    async def run():
        rid = await pending_revision(sample)
        async with sample.sessions() as db:
            before = [dict(row) for row in (await db.execute(select(Activity.__table__).where(
                Activity.id.in_([a.id for a in sample.activities])).order_by(Activity.position))).mappings()]
            revision = await db.get(PlanRevision, rid)
            snapshot = dict(revision.proposed_snapshot)
            snapshot['activities'] = [dict(a) for a in snapshot['activities']]
            snapshot['activities'][0]['duration_minutes'] = 20
            revision.proposed_snapshot = snapshot
            await db.commit()
            await accept_plan_revision(db, rid)
            after = [dict(row) for row in (await db.execute(select(Activity.__table__).where(
                Activity.id.in_([a.id for a in sample.activities])).order_by(Activity.position))).mappings()]
            assert after[1] == before[1]
            assert after[0]['duration_minutes'] == 20 and after[0]['version'] == before[0]['version'] + 1
    asyncio.run(run())
