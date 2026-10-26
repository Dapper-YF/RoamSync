from app.companion_outline import requested_days,validate_days
from app.companion_contracts import CompanionDraft,OutlineDay
from app.companion_answer_reliability import control_draft
import pytest


def test_requested_outline_uses_current_or_effective_days_without_treating_date_ack_as_a_request():
    context={'conversation_memory':{'slots':{'duration_days':{'value':'3'}}}}
    assert requested_days('泉州三天的大致安排')==3
    assert requested_days('先帮我想想怎么玩',context)==3
    assert requested_days('明天开始',context) is None
    assert requested_days('请介绍泉州的茶文化',context) is None


def test_every_requested_day_keeps_proposals_when_an_unsupported_terrain_claim_is_removed():
    days=[OutlineDay(day_index=i,places=[place],focus='可以围绕老街和当地小吃选择体验。')
        for i,place in enumerate(['开元寺','天后宫','文庙'],1)]
    draft=CompanionDraft(response_text='基本是平路。',outline_days=days)
    controlled,issues=control_draft(draft,'泉州三天的大致安排')
    assert all(f'第{i}天' in controlled.response_text for i in range(1,4))
    assert all(place in controlled.response_text for place in ['开元寺','天后宫','文庙'])
    assert '平路' not in controlled.response_text and '具体路段' in controlled.response_text
    assert 'output_unverified_route_or_effort' in issues
    assert validate_days(days,3)==days
    with pytest.raises(ValueError):validate_days(days[:2],3)
    with pytest.raises(ValueError):validate_days([days[0],days[0],days[2]],3)
