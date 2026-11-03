from app.read_references import literal_search_subject, argument_in_read_scope, subject_matches_place


def test_possessive_search_phrase_preserves_literal_city_and_feature():
    source='泉州开元寺的东西塔有什么特别之处？'
    assert literal_search_subject('开元寺东西塔',source)
    assert argument_in_read_scope('开元寺东西塔',source,[],capabilities=['poi'])
    assert not literal_search_subject('苏州开元寺东西塔',source)
    assert not literal_search_subject('开元寺南北塔',source)
    assert not argument_in_read_scope('开元寺东西塔','不要查开元寺的东西塔',[],capabilities=['poi'])
    assert not subject_matches_place('开元寺东西塔',{'name':'开元寺','aliases':[]})


def test_named_web_lookup_does_not_validate_an_unused_model_query():
    from app.assistant_capabilities import CapabilityDecision, ReadTask, validate_decision
    from app.assistant_context import ContextEnvelope
    message='请查苏州留园的地址和官方介绍'
    task=ReadTask(source_quote=message,city='苏州',names=['留园'],query='苏州 留园 官方介绍',capabilities=['poi','web'])
    decision=CapabilityDecision(intent='lookup',city='苏州',read_tasks=[task],reason_code='place_identity')
    result=validate_decision(decision,message,[],ContextEnvelope(browsing_city='苏州'),[])
    assert result.read_tasks and not result.read_tasks[0]._clarification
    assert result.read_tasks[0].query==''
