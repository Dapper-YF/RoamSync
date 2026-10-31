import pytest
from app.conversation_candidate.commands import CandidateCommand,bind_generation_source,validate_command
from test_candidate_commands import plan

@pytest.mark.parametrize('text',[
 '请生成可编辑候选，我想看看怎么安排，暂时不要正式保存。',
 '按刚才的条件帮我安排候选吧，先让我看看具体怎么走，不要保存。',
 '我想看看具体怎么安排。请生成一份候选，先不保存。',
])
def test_compound_preview_uses_complete_affirmative_clause(text):
 c=CandidateCommand(action='generate',source_quote=text,plan=plan().model_dump())
 bound=bind_generation_source(c,text,text)
 validate_command(bound,text)
 assert bound.source_quote in text
 assert bound.action=='generate' and bound.plan==c.plan

@pytest.mark.parametrize('text',[
 '如果我让你生成候选，会怎样？',
 '朋友说请生成候选，我只是转述。',
 '请解释“帮我生成候选”是什么意思。',
 '不要生成候选，只介绍一下。',
 '请生成候选。先别生成了。',
 '我想看看你会怎么安排。暂时不要正式保存。',
])
def test_compound_evidence_cannot_invent_preview_authority(text):
 c=CandidateCommand(action='generate',source_quote=text,plan=plan().model_dump())
 bound=bind_generation_source(c,text,text)
 with pytest.raises(ValueError):validate_command(bound,text)

@pytest.mark.parametrize('action',['modify','adopt','discard'])
def test_generation_clause_binding_cannot_grant_other_actions(action):
 text='请生成一份候选，先不要保存，也不要修改或删除已有方案。'
 c=CandidateCommand(action=action,source_quote=text)
 assert bind_generation_source(c,text,text)==c
 with pytest.raises(ValueError):validate_command(c,text)

def test_proven_origin_legacy_slot_recovers_only_prior_user_destination():
 from app.assistant_context import ContextEnvelope
 from app.assistant_memory import recover_origin_destination
 prior={'value':'苏州','source_quote':'苏州','message_id':'a'}
 history=[{'id':'a','user':'我想去苏州','context':{'conversation_memory':{'slots':{'city':prior}}}},
  {'id':'b','user':'两个人，从上海出发。'}]
 env=ContextEnvelope(topic_id='t',conversation_memory={'version':1,'slots':{'city':{'value':'上海','message_id':'b','source_quote':'上海'}},'preferences':[],'requirements':[]})
 fixed=recover_origin_destination(env,history)
 assert fixed.conversation_memory['slots']['city']==prior
 assert env.conversation_memory['slots']['city']['value']=='上海'
 assert recover_origin_destination(env,history[1:]) is env


def test_model_quoting_only_read_tail_cannot_erase_current_preview_directive():
 text='请生成一份可编辑候选，我想看看具体怎么安排，暂时不要正式保存。'
 c=CandidateCommand(action='generate',source_quote='我想看看具体怎么安排',plan=plan().model_dump())
 bound=bind_generation_source(c,c.source_quote,text)
 assert bound.source_quote=='请生成一份可编辑候选'
 validate_command(bound,text)


def test_edit_permission_is_separate_from_save_prohibition():
 from app.planning_continuation import candidate_adjustment_requested
 assert candidate_adjustment_requested('请去掉第一天的拙政园，其他地点不动，先不要正式保存。')
 assert not candidate_adjustment_requested('请去掉第一天的拙政园并保存。')
 assert not candidate_adjustment_requested('不要调整，只告诉我怎么保存。')


@pytest.mark.parametrize('quote',['安排','历史中不存在于本轮的引用'])
def test_invalid_model_span_does_not_erase_unique_current_user_directive(quote):
 text='请帮我安排一份候选，我想看看具体怎么安排，暂不保存。'
 c=CandidateCommand(action='generate',source_quote=quote,plan=plan().model_dump())
 bound=bind_generation_source(c,quote,text)
 assert bound.source_quote=='请帮我安排一份候选'
 validate_command(bound,text)
