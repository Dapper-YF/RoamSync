import pytest
from types import SimpleNamespace
from app.conversation_candidate.dialogue import ambiguity_question,evidence_question,read_facts
from app.conversation_candidate.edit_effect import validate_edit_effect
from app.planning_continuation import PreviewNeedsInput,candidate_adjustment_requested
from test_candidate_edit_effect import plan

def test_ambiguous_replace_and_remove_are_normal_clarifications():
 d=SimpleNamespace(plan=plan([['拙政园'],['留园','山塘街']]))
 for text in ['我想调整一下第二天，把第二天的一个景点换成更符合我偏好的园林，第一天的安排不要动。先给我看看修改后的版本，别保存。','我还是觉得第二天有点满。你帮我减少一站吧，尽量保留园林和吃东西的安排，第一天还是别动。']:
  assert candidate_adjustment_requested(text)
  assert '留园' in ambiguity_question(text,d) and '山塘街' in ambiguity_question(text,d)
 assert ambiguity_question('把第二天的山塘街换成艺圃，第一天别动。',d) is None
 assert ambiguity_question('你觉得会不会累？',d) is None

def test_optional_removal_is_not_one_less_scheduled_stop():
 old=plan([['拙政园'],['留园','山塘街']]);same=old.model_copy(deep=True)
 with pytest.raises(PreviewNeedsInput):validate_edit_effect(old,same,'第二天减少一站，第一天别动',{2})
 new=plan([['拙政园'],['留园']]);validate_edit_effect(old,new,'第二天减少一站，第一天别动',{2})
 with pytest.raises(PreviewNeedsInput):validate_edit_effect(old,same,'去掉第二天的山塘街，第一天别动',{2})

def test_candidate_budget_question_reads_evidence_not_places():
 assert evidence_question('现在这2000元预算真的够吗？住宿已经算进去了吗？少走路是不是已经核实过了？')
 assert not evidence_question('把预算改为3000元，重新规划')
 f=read_facts({'stops':[{'name':'留园','day_date':'2026-11-15','estimated_cost_fen':10000}], 'routes':[], 'constraints':{'total_budget_fen':200000}})
 assert f['operation_executed_this_turn'] is False and 'hotel quotation' in f['cost_scope']
