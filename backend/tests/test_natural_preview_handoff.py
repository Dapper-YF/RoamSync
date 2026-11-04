"""Boundaries found by real fixed-image development regressions, plus negatives."""
from datetime import date
from types import SimpleNamespace
import pytest
from app.assistant_memory import literal_conditions, apply_memory
from app.assistant_context import ContextEnvelope
from app.conversation_candidate.commands import CandidateCommand, validate_command, preview_request_source
from app.conversation_candidate.walking_evidence import bind_walking_limit
from app.drafts.contracts import DraftPlan

@pytest.mark.parametrize('text',[
    '帮我先看看怎么安排，不用保存。',
    '先帮我们做个能改的版本，不要保存。',
    '请给我做一份可以改的草稿。',
])
def test_actual_delegation_has_preview_authority(text):
    assert preview_request_source(text)
    validate_command(CandidateCommand(action='generate',source_quote=text),text)

@pytest.mark.parametrize('text',[
    '你能不能做一份草稿？', '先别给我做个能改的版本。',
    '告诉我怎么安排日程，不用实际操作。','如果帮我看看怎么安排会怎样？',
])
def test_discussion_does_not_gain_authority(text):
    assert not preview_request_source(text)

def test_failed_plan_retains_dates_despite_unrelated_excluded_island():
    text='我们两个人12月4号到6号去厦门，住中山路附近。不去鼓浪屿，别安排爬山，每天十点后出门。'
    env,_,_=apply_memory(ContextEnvelope(),[],text,'example',literal_conditions(text),today=date(2026,11,4))
    assert env.conversation_memory['slots']['start_date']['value']=='2026-12-04'
    assert env.conversation_memory['slots']['duration_days']['value']==3
    facts=[x['value'] for x in env.conversation_memory['requirements']]
    assert '不去鼓浪屿' in facts and '住中山路附近' in facts

def walking_plan():
    return DraftPlan.model_validate({'schema_version':2,'schedule_constraints':{'start_date':'2026-11-28',
        'daily_start_time':'10:00','daily_end_time':'20:00','transport_mode':'walk',
        'max_walking_minutes':20,'walking_scope':'continuous'},'days':[{'day_index':1,'title':'一天','items':[]}]})

def test_soft_effort_does_not_mint_verified_hard_limit():
    original=walking_plan()
    assert bind_walking_limit(original,'连续走路尽量别超过二十分钟').schedule_constraints.max_walking_minutes is None
    assert original.schedule_constraints.max_walking_minutes==20

def test_hard_continuous_limit_retained_for_preparer_blocking():
    assert bind_walking_limit(walking_plan(),'连续走路不超过20分钟').schedule_constraints.max_walking_minutes==20
    with pytest.raises(ValueError): bind_walking_limit(walking_plan(),'每天步行不超过20分钟')

def test_empty_duplicate_day_repair_preserves_valid_fact_proposals():
    from app.assistant_capabilities import CapabilityDecision
    from app.assistant_selection_repair import representation_repair
    raw={'intent':'create','reason_code':'explicit_write','memory_updates':[{'field':'party_size','value':'2','source_quote':'两个人'}],
      'candidate_command':{'action':'generate','source_quote':'安排两天','plan':{'schema_version':2,
        'schedule_constraints':{'start_date':'2026-11-28','daily_start_time':'10:00','daily_end_time':'20:00','transport_mode':'walk'},
        'days':[{'day_index':1,'title':'一天','items':[]},{'day_index':2,'title':'两天','items':[]},{'day_index':2,'title':'两天','items':[]}]}}}
    with pytest.raises(ValueError) as caught: CapabilityDecision.model_validate(raw)
    result=representation_repair(raw,caught.value.errors(include_input=False),'两个人，安排两天',ContextEnvelope())
    assert result and len(result[0]['candidate_command']['plan']['days'])==2
    assert result[0]['memory_updates']==raw['memory_updates']
