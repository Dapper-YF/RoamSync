from datetime import UTC, datetime
from uuid import uuid4
from app.assistant_places import PlaceView
from app.assistant_research import destination_matches


def place(kind, city='苏州'):
    return PlaceView(place_id=uuid4(),name='示例古街',city=city,source='https://www.amap.com',
        provider_type=kind,retrieved_at=datetime.now(UTC).isoformat())


def test_real_destination_beats_geographic_label_independent_of_rank():
    street=place('地名地址信息;交通地名;道路名')
    destination=place('风景名胜;风景名胜;国家级景点')
    wrong_city=place('风景名胜;风景名胜;国家级景点',city='泉州')
    for rows in ([street,destination,wrong_city],[wrong_city,destination,street]):
        assert destination_matches(rows,'示例古街','苏州')==[destination]


def test_two_real_venues_or_untyped_records_remain_ambiguous():
    rows=[place('风景名胜;风景名胜;国家级景点') for _ in range(2)]
    assert len(destination_matches(rows,'示例古街','苏州'))==2
    assert len(destination_matches([rows[0],place(None)],'示例古街','苏州'))==2
