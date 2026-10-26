from datetime import date, datetime, timedelta, UTC
from types import SimpleNamespace
from uuid import uuid4
import asyncio
import pytest

from app.assistant_context import ContextEnvelope
from app.assistant_memory import apply_memory, literal_conditions
from app.planning_continuation import remember_request, continuation_source, generation_authorization
from app.conversation_candidate.commands import CandidateCommand
from app.conversation_candidate.service import resolve_plan
from app.drafts.contracts import DraftPlan
from app.place_content.contracts import Place, SearchResponse


def pending():
    text="帮我规划成都三日游"
    envelope=remember_request(ContextEnvelope(topic_id="travel"),[],text,"request")
    return envelope,[{"id":"request","user":text,"context":{"topic_id":"travel"}}]


def test_tomorrow_continues_only_the_pending_preview_not_save_authority():
    envelope,history=pending()
    assert literal_conditions("帮我规划成都三日游")[0].field == 'duration_days'
    envelope,history,_=apply_memory(envelope,history,"明天开始","answer",literal_conditions("明天开始"),today=date(2026,10,26))
    source=continuation_source(envelope,history,"明天开始")
    assert source=="帮我规划成都三日游"
    assert generation_authorization(CandidateCommand(action="generate",source_quote=source),"明天开始",envelope,history)==source
    assert continuation_source(envelope,history,"明天有雨吗？") is None
    assert continuation_source(envelope,history,"明天开始，先别规划") is None
    with pytest.raises(ValueError):
        generation_authorization(CandidateCommand(action="adopt",source_quote="明天开始"),"明天开始",envelope,history)


def test_cancelled_or_cross_topic_request_cannot_resume():
    envelope,history=pending()
    assert continuation_source(envelope.model_copy(update={"topic_id":"other"}),history,"明天开始") is None
    envelope=remember_request(envelope,history,"取消规划","cancel")
    assert continuation_source(envelope,history,"明天开始") is None
    assert not remember_request(ContextEnvelope(topic_id="t"),[],"如果帮我规划成都三日游会怎样","q").conversation_memory.get("pending_generation")


def test_preview_workflow_does_not_change_travel_requirements():
    from app.requirement_language import is_context_only_statement
    for text in ['先给候选不要保存', '先预览不要保存', '请先给我方案但不要直接采用']:
        assert is_context_only_statement(text)
    for text in ['不要安排人民公园', '先预览适合老人且步行不超过20分钟的行程', '预算不要超过1200元']:
        assert not is_context_only_statement(text)


def test_delegated_recommendation_is_distinct_from_user_selection_and_resolves_real_identity():
    now=datetime.now(UTC);identity=uuid4()
    place=Place(ref={"place_id":identity,"external_ref":{"provider_place_id":"real"}},name="开元寺",city="泉州市",category="attraction",
        location={"longitude":118.58,"latitude":24.91},source={"source_url":"https://amap.com","fetched_at":now,"expires_at":now+timedelta(hours=1)})
    class Service:
        async def search(self, query): return SearchResponse(status="ok",items=[place],total=1,page=1,page_size=12)
    value=DraftPlan.model_validate({"schema_version":2,"schedule_constraints":{"start_date":"2026-11-01","daily_start_time":"09:00","daily_end_time":"18:00","transport_mode":"walk"},
        "days":[{"day_index":1,"title":"泉州","items":[{"item_ref":"temple","name":"开元寺","duration_minutes":90,"selection_origin":"assistant_proposal","source_quote":"帮我规划泉州一天"}]}]})
    async def run():
        with pytest.raises(ValueError): await resolve_plan(value,"泉州",SimpleNamespace(service=Service()),[],"帮我规划泉州一天")
        resolved=await resolve_plan(value,"泉州",SimpleNamespace(service=Service()),[],"帮我规划泉州一天",allow_suggestions=True)
        assert resolved.days[0].items[0].place_id==identity
        assert resolved.days[0].items[0].selection_origin=="assistant_proposal"
        with pytest.raises(ValueError): await resolve_plan(value,"泉州",SimpleNamespace(service=Service()),[],"帮我规划泉州一天，不去开元寺",allow_suggestions=True)
    asyncio.run(run())
