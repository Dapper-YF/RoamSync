from datetime import date, time

import pytest

from app.assistant_memory import anchored_date, literal_date_update
from app.conversation_candidate.place_choices import selected_place_ref
from app.conversation_candidate.schedule_evidence import trip_window
from app.conversation_candidate.sources import shared_visit_duration


REQUEST = '12月12日我一个人在成都玩一天，上午十点到下午五点，只去人民公园和宽窄巷子，每处一个小时，中间留午餐。'


def test_trip_declaration_binds_date_window_and_each_visit():
    from app.assistant_memory import literal_destination_update
    assert literal_destination_update(REQUEST + '暂时别保存。').value == '成都'
    assert not literal_destination_update('就选小南街那家。')
    start = literal_date_update(REQUEST)
    assert anchored_date(start.value, date(2026, 11, 5)) == '2026-12-12'
    assert start.source_quote in REQUEST
    assert trip_window('年份是2026年。', [{'user': REQUEST}], continuing=True)[0] == ((10, 0), (17, 0))
    for place in ('人民公园', '宽窄巷子'):
        quote, minutes = shared_visit_duration(place, [{'user': REQUEST}], '按刚才的安排')
        assert quote in REQUEST and place in quote and minutes == 60
    assert not shared_visit_duration('午餐', [], REQUEST)
    assert shared_visit_duration('人民公园', [{'user':REQUEST}], '人民公园选青羊区小南街那家。')[1] == 60
    assert shared_visit_duration('甲园', [], '只去甲园，逛两小时。') == ('只去甲园，逛两小时', 120)
    assert not shared_visit_duration('乙园', [], '去甲园和乙园，逛两小时。')


@pytest.mark.parametrize('message', [
    '如果12月12日我一个人在成都玩一天', '朋友说12月12日我一个人在成都玩一天',
    '12月12日博物馆开放一天', '12月12日我一个人在成都玩一天或者12月14日再去',
])
def test_date_in_another_role_is_not_a_trip_declaration(message):
    assert not literal_date_update(message)


@pytest.mark.parametrize('message', [
    '如果去甲园和乙园，每处一个小时', '不去甲园和乙园，每处一个小时',
    '只去甲园和乙园，每处一个小时？', '只去甲园和乙园，每处一个小时，甲园改半小时',
    '只去甲园和乙园，附近两家餐厅每处一个小时', '只去甲园和乙园，每处一个小时，时长要求取消',
])
def test_group_duration_needs_an_affirmative_current_target(message):
    assert not shared_visit_duration('甲园', [], message)


def test_ambiguous_places_bind_to_displayed_question_and_unique_answer():
    question = '「人民公园」'
    places = [{'name':'人民公园', 'city':'成都市', 'district':d,'address':a,'place_id':i}
              for i,d,a in [('a','青羊区','小南街8号'),('b','简阳市','公园后街')]]
    turn = {'task_outcome':{'code':'PlaceChoiceRequired','detail':question},'assistant':question,
            'place_cards':[{'place':p,'selection_question':'选择'} for p in places]}
    choose = lambda reply: selected_place_ref('人民公园','成都',[turn],reply)
    assert choose('对，选青羊区小南街的那个。') == places[0]
    assert choose('第二个') == places[1]
    for reply in ('人民公园','不要第二个','第二个吗？','两个都行','选第三个','如果选小南街'):
        assert choose(reply) is None
    assert selected_place_ref('人民公园','南昌',[turn],'第一个') is None
    assert selected_place_ref('其他公园','成都',[turn],'第一个') is None


def test_duplicate_ai_visit_is_removed_only_for_exclusive_user_selection():
    from app.conversation_candidate.repair import remove_duplicate_suggestions
    from types import SimpleNamespace
    def stop(origin):
        return SimpleNamespace(place_id='one', name='甲园', kind='visit', identity_status='provider_confirmed',
                               selection_origin=origin, duration_source='planning_allocation', start_time=None)
    user, extra = stop('user_explicit'), stop('assistant_proposal')
    day = SimpleNamespace(items=[extra, user])
    plan = SimpleNamespace(days=[day])
    remove_duplicate_suggestions(plan, '只去甲园，下午还要再去一次')
    assert day.items == [extra, user]
    remove_duplicate_suggestions(plan, '只去甲园，逛两小时')
    assert day.items == [user]


def test_single_day_wire_adapter_preserves_each_item_and_rejects_mixed_shapes():
    from app.assistant_selection_contract import unpack_single_day
    day = {'items':[{'name':'甲园'}, {'name':'午餐'}], 'day_index':1}
    plan = {'day':day, 'days':[]}
    raw = {'candidate_command':{'action':'generate', 'plan':plan}}
    unpack_single_day(raw)
    assert plan == {'day':day, 'days':[]}
    del plan['days']
    unpack_single_day(raw)
    assert plan == {'days':[day]}


def test_missing_visit_minutes_are_bound_only_to_user_chosen_places():
    from app.assistant_selection_contract import bind_missing_visit_minutes
    item = {'kind':'visit', 'name':'人民公园', 'selection_origin':'user_explicit'}
    others = [dict(item, name='别家公园'), dict(item, selection_origin='assistant_proposal'), dict(item, kind='meal')]
    bind_missing_visit_minutes({'days':[{'items':[item, *others]}]}, [{'user':REQUEST}], '继续安排吧')
    assert item['duration_minutes'] == 60 and item['source_quote'] in REQUEST
    assert all('duration_minutes' not in other for other in others)
