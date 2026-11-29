import pytest
from types import SimpleNamespace
from app.companion_answer_stage import recent_turns, completed_context
from app.companion_contracts import CompanionDraft
from app.companion_answer_reliability import control_draft

def test_history_projection_is_detached_and_bounded():
    messages=[{'id':str(i),'user':'x'*5000,'assistant':'y'*4000,'context':{'secret_metadata':True}} for i in range(15)]
    result=recent_turns(messages)
    assert len(result)==12 and result[0]['id']=='3'
    assert set(result[0])=={'id','user','assistant'}
    assert len(result[0]['user'])==4000 and len(result[0]['assistant'])==3000



def test_handoff_separates_sources():
    c=completed_context('生成两天', [{'user':'少走路','assistant':'建议甲园'}], {'preferences':['少走路']},
        {'stops':[{'day_date':'2026-11-07','name':'乙园'}]})
    h=c.read_tool_context['completed_execution']
    assert h['user_statements']==['少走路']
    assert h['previous_assistant_suggestions_not_user_decisions']==['建议甲园']
    assert h['actual_days'][0]['places']==['乙园']
    assert not c.travel_goal.mutation_requested

@pytest.mark.parametrize('text,issue',[
    ('预算足够。','output_unverified_final_bill'),
    ('我已经为你保存行程。','unexecuted_formal_write_claim'),
    ('这里游客很少。','output_unverified_crowding'),
    ('步行21分钟。','output_unverified_travel_measurement'),
    ('这里不需要门票。','output_unverified_price'),
])
def test_completed_context_cannot_certify_model_claims(text,issue):
    c=SimpleNamespace(read_tool_context={'completed_execution':{'phase':'after_execution'}})
    draft=CompanionDraft(response_text=text+'建议核对步行安排。')
    result,issues=control_draft(draft,'行程',c)
    assert issue in issues and text not in result.response_text
    assert result.response_text=='建议核对步行安排。'
    assert draft.response_text==text+'建议核对步行安排。'
