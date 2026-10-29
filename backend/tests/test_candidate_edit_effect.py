import pytest
from app.drafts.contracts import DraftPlan
from app.conversation_candidate.edit_effect import reconcile_edit, validate_edit_effect, added_count


def plan(names):
    return DraftPlan.model_validate({'schema_version':2,'schedule_constraints':{
        'start_date':'2026-11-01','daily_start_time':'09:00','daily_end_time':'18:00','transport_mode':'transit'},
        'days':[{'day_index':n,'title':'一天','items':[{'item_ref':f'd{n}_{k}', 'name':name,
            'duration_minutes':60,'selection_origin':'assistant_proposal'} for k,name in enumerate(day)]}
            for n,day in enumerate(names,1)]})


def test_add_restores_omitted_old_stops_and_does_not_touch_other_day():
    old=plan([['花果山'],['连岛','公园']]); new=plan([['花果山'],['博物馆']])
    new.days[1].items[0].item_ref='new_visit'
    result=reconcile_edit(old,new,'第二天再加一个景点，第一天保持不变',{2})
    assert result.days[0]==old.days[0]
    assert [i.name for i in result.days[1].items]==['连岛','公园','博物馆']
    validate_edit_effect(old,result,'第二天再加一个景点，第一天保持不变',{2})


def test_noop_cannot_claim_add_completed():
    old=plan([['花果山'],['连岛']])
    with pytest.raises(ValueError,match='没有补齐'):
        validate_edit_effect(old,old,'能不能在第二天再加一个景点？第一天保持不变',{2})


@pytest.mark.parametrize('text',['不要再加一个景点','如果再加一个景点','朋友说再加一个景点'])
def test_negation_and_noncurrent_sources_do_not_create_count(text):
    assert added_count(text) is None


def test_named_replacement_must_remove_old_and_add_target():
    old=plan([['海州古城']]); new=plan([['在海一方公园']])
    validate_edit_effect(old,new,'把海州古城换成在海一方公园',{1})
    with pytest.raises(ValueError,match='尚未把'):
        validate_edit_effect(old,old,'把海州古城换成在海一方公园',{1})


def test_whole_trip_add_one_is_not_one_per_day():
    old=plan([['花果山'],['连岛']]); new=plan([['花果山','公园'],['连岛']])
    validate_edit_effect(old,new,'再加一个景点',{1,2})


def test_each_day_add_cannot_be_pooled_into_one_day():
    old=plan([['花果山'],['连岛']]); new=plan([['花果山','公园','古城'],['连岛']])
    with pytest.raises(ValueError,match='第1天'):
        validate_edit_effect(old,new,'每天再加一个景点',{1,2})


def test_negative_removal_does_not_cancel_add_protection():
    old=plan([['公园']]); new=plan([['古城']]); new.days[0].items[0].item_ref='new'
    result=reconcile_edit(old,new,'不要删除公园，再加一个景点',{1})
    assert [i.name for i in result.days[0].items]==['公园','古城']


def test_provider_canonical_suffix_is_not_new_stop():
    old=plan([['孔望山风景区']]); new=plan([['孔望山']])
    with pytest.raises(ValueError,match='没有补齐'):
        validate_edit_effect(old,new,'再加一个景点',{1})


def test_new_stop_keeps_model_relative_insertion_before_existing_stop():
    old=plan([['公园','古城']]); new=plan([['公园','博物馆','古城']])
    new.days[0].items[1].item_ref='addition'
    new.days[0].items[2].item_ref='d1_1'
    result=reconcile_edit(old,new,'再加一个景点',{1})
    assert [i.name for i in result.days[0].items]==['公园','博物馆','古城']


def test_negative_daily_clause_does_not_expand_whole_trip_add():
    old=plan([['花果山'],['连岛']]); new=plan([['花果山','公园'],['连岛']])
    validate_edit_effect(old,new,'不要每天加一个景点，整趟再加一个景点',{1,2})


def test_full_scenic_suffix_in_replacement():
    old=plan([['孔望山风景名胜区']]); new=plan([['连岛']])
    validate_edit_effect(old,new,'把孔望山换成连岛',{1})
    with pytest.raises(ValueError,match='尚未把'):
        validate_edit_effect(old,old,'把孔望山换成连岛',{1})
