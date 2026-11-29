import asyncio
from datetime import UTC, datetime
import pytest

from app.companion_facts import time_window,forecast_location_mentions,forecast_text
from test_forecast_city_resolution import city_tool

NOW=datetime(2026,11,11,0,tzinfo=UTC)

@pytest.mark.parametrize('clocks,start,end',[
    ('上午十点到下午四点',10,16),('09:00–17:00',9,17),('下午两点到四点',14,16),
    ('九点半到下午四点半',9,17),('九点三十分至十六点零五分',9,17),
    ('十点',10,11),('10:30',10,11),('20:00到24:00',20,24),
])
def test_literal_windows_cover_exact_provider_hours(clocks,start,end):
    window,message,clarify=time_window('南京明天'+clocks+'天气','Asia/Shanghai',NOW)
    assert window and not message and not clarify
    assert window[0].hour==start and window[1].hour==end%24
    assert (window[1]-window[0]).total_seconds()==(end-start)*3600

@pytest.mark.parametrize('clocks',['25点到27点','10:99到16:00','下午16点到上午9点','十点、十二点、十五点',
    '9点或16点','下午5点到上午9点','晚上12点','24:00','二〇点'])
def test_conflicting_invalid_or_multiple_clock_windows_need_clarification(clocks):
    window,message,clarify=time_window('南京明天'+clocks+'天气','Asia/Shanghai',NOW)
    assert window is None and message and clarify

def test_current_hour_cannot_become_a_future_forecast_or_whole_day():
    window,message,clarify=time_window('南京今天八点半到十点天气','Asia/Shanghai',NOW)
    assert window is None and clarify and '下一个整点' in message

def test_clock_words_do_not_pollute_city_and_half_hour_scope_is_visible():
    async def run():
        tool,_,_=city_tool()
        question='南京明天九点半到下午四点半天气，告诉我降雨概率和气温。'
        assert forecast_location_mentions(question,statement=True)==['南京']
        plan=await tool.plan_forecast(question,None,[])
        assert len(plan.requirements)==8 and plan.requested_clock_window=='09:30–16:30'
        results=await tool.resolve_facts(plan.requirements)
        answer=forecast_text(plan,results,question)
        assert '09:30–16:30' in answer and '不是分钟级预测' in answer and '降水概率' in answer
    asyncio.run(run())
