import pytest
from app.conversation_candidate.commands import CandidateCommand, validate_command, candidate_assent
from app.travel_preferences.chat import interest_changes

@pytest.mark.parametrize("message",["确认","我确认","同意","我同意这份行程","确认当前行程","就按这份行程定了","可以，就按这个来","那就定这份方案吧"])
def test_assent(message):
    assert candidate_assent(message)
    validate_command(CandidateCommand(action="adopt",source_quote=message),message)

@pytest.mark.parametrize("message",["这样还不错","好的","可以","先别保存","这份行程不错，先别保存","确认日期","确认一下营业时间","我确认日期，行程先别定","如果我说确认会怎样","他说确认","确认？","就按这份行程定了，但是第二天要改"])
def test_not_assent(message):
    assert not candidate_assent(message)
    with pytest.raises(ValueError): validate_command(CandidateCommand(action="adopt",source_quote=message),message)

def test_personal_interests_only():
    assert interest_changes("我平时喜欢摄影和音乐。") == [("摄影",True),("音乐",True)]
    assert interest_changes("我不再喜欢摄影了，我喜欢建筑") == [("摄影",False),("建筑",True)]
    for text in ["她喜欢摄影","我朋友喜欢音乐","如果我喜欢摄影","我这次喜欢摄影","我喜欢摄影吗？","我喜欢摄影，但不要记录","他说我喜欢摄影","我喜欢摄影还是音乐","我想了解摄影"]:
        assert not interest_changes(text), text
