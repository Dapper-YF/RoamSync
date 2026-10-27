"""A terminal municipal suffix is spelling, never cross-city authority."""
from uuid import uuid4

import pytest

from app.assistant_context import ContextEnvelope, restore_context


def saved(city,*,epoch="same"):
    context=ContextEnvelope(topic_id="city-suffix",browsing_city=city,conversation_memory={
        "version":1,"epoch":epoch,"slots":{"city":{"value":"景德镇","source_quote":"去景德镇"}},
        "preferences":[],"requirements":[],"pending_generation":{"request":"准备景德镇旅行","topic_id":"city-suffix"}})
    return {"id":str(uuid4()),"user":"当前条件","assistant":"继续","context":context.model_dump(mode="json")}


@pytest.mark.parametrize("before,after",[("景德镇","景德镇市"),("景德镇市","景德镇")])
def test_same_city_suffix_preserves_memory_pending_request_and_history(before,after):
    history=[saved(before)]
    context,retained=restore_context(ContextEnvelope(topic_id="city-suffix",browsing_city=after),history)
    assert retained==history
    assert context.conversation_memory==history[-1]['context']['conversation_memory']
    assert context.browsing_city==after  # equality check does not rewrite user UI data


def test_historical_suffix_variation_does_not_truncate_same_city_prefix():
    history=[saved("景德镇市"),saved("景德镇")]
    _,retained=restore_context(ContextEnvelope(topic_id="city-suffix",browsing_city="景德镇市"),history)
    assert retained==history


@pytest.mark.parametrize("after",[None,"南京市","景德镇县","昌江区","瓷都",""])
def test_explicit_clear_different_city_county_district_and_alias_still_clear_local_scope(after):
    context,retained=restore_context(ContextEnvelope(topic_id="city-suffix",browsing_city=after),[saved("景德镇")])
    assert not retained and not context.conversation_memory


def test_suffix_equivalence_does_not_bridge_a_real_city_or_epoch_transition():
    old=saved("南京市");current=saved("景德镇")
    _,retained=restore_context(ContextEnvelope(topic_id="city-suffix",browsing_city="景德镇市"),[old,current])
    assert retained==[current]
    old=saved("景德镇市",epoch="older")
    _,retained=restore_context(ContextEnvelope(topic_id="city-suffix",browsing_city="景德镇市"),[old,current])
    assert retained==[current]
