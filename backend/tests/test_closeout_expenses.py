from uuid import uuid4
from datetime import datetime, timedelta, time, UTC
from zoneinfo import ZoneInfo
from fastapi.testclient import TestClient
from app.main import app


def test_expense_list_void_retry_and_budget_are_consistent():
    with TestClient(app) as client:
        trip = client.post('/api/v1/trips', json={'title':'费用闭环测试', 'destination':'杭州',
            'start_date':'2026-12-01', 'end_date':'2026-12-02',
            'total_budget_fen':100000, 'daily_budget_fen':50000})
        assert trip.status_code == 201, trip.text
        trip_id = trip.json()['id']
        base = f'/api/v1/trips/{trip_id}'
        payload = {'idempotency_key':str(uuid4()), 'amount_fen':1234, 'category':'food', 'description':'测试午餐'}
        created = client.post(base+'/expenses', json=payload)
        assert created.status_code == 201, created.text
        expense_id = created.json()['id']
        assert client.post(base+'/expenses', json=payload).status_code == 200
        assert client.get(base+'/budget').json()['total_spent_fen'] == 1234
        assert len(client.get(base+'/expenses?limit=1').json()) == 1
        assert client.get(base+'/expenses?offset=1').json() == []
        voided = client.put(base+f'/expenses/{expense_id}/void', json={'reason':'重复手工记录'})
        assert voided.status_code == 200, voided.text
        assert voided.json()['amount_fen'] == 1234 and voided.json()['voided_at']
        again = client.put(base+f'/expenses/{expense_id}/void', json={'reason':'重复手工记录'})
        assert again.json()['voided_at'] == voided.json()['voided_at']
        assert client.put(base+f'/expenses/{expense_id}/void', json={'reason':'另一原因'}).status_code == 409
        assert client.get(base+'/budget').json()['total_spent_fen'] == 0
        assert client.get(base+'/budget').json()['total_remaining_fen'] == 100000
        assert client.get(base+'/expenses').json()[0]['void_reason'] == '重复手工记录'
        # A lost create response replay must not revive an already voided row.
        replay = client.post(base+'/expenses', json=payload)
        assert replay.status_code == 200 and replay.json()['voided_at']
        assert client.get(base+'/budget').json()['total_spent_fen'] == 0
        assert client.put(base+f'/expenses/{uuid4()}/void', json={'reason':'误记'}).status_code == 404


def test_expenses_respect_trip_local_day_and_reject_cross_trip_void():
    with TestClient(app) as client:
        base_payload = {'title': '时区账目测试', 'start_date': '2026-12-01', 'end_date': '2026-12-02',
                        'timezone': 'Asia/Shanghai', 'total_budget_fen': 100000, 'daily_budget_fen': 50000}
        first = client.post('/api/v1/trips', json=base_payload).json()['id']
        second = client.post('/api/v1/trips', json=base_payload).json()['id']
        base = f'/api/v1/trips/{first}'
        now = datetime.now(ZoneInfo('Asia/Shanghai'))
        midnight = datetime.combine(now.date(), time.min, tzinfo=now.tzinfo)
        previous = midnight - timedelta(seconds=1)
        amounts = [(previous, 29), (midnight, 101), (midnight + timedelta(hours=23), 500)]
        ids = []
        for spent_at, amount in amounts:
            result = client.post(base+'/expenses', json={'idempotency_key': str(uuid4()),
                'amount_fen': amount, 'category': 'food', 'description': '时区边界',
                'spent_at': spent_at.astimezone(UTC).isoformat()})
            assert result.status_code == 201, result.text
            ids.append(result.json()['id'])
        budget = client.get(base+'/budget').json()
        assert budget['total_spent_fen'] == 630
        assert budget['today_spent_fen'] == 601
        assert budget['today_remaining_fen'] == 49399
        assert client.put(f'/api/v1/trips/{second}/expenses/{ids[1]}/void', json={'reason': '跨旅行误操作'}).status_code == 404
        assert client.put(base+f'/expenses/{ids[1]}/void', json={'reason': '边界误记'}).status_code == 200
        assert client.get(base+'/budget').json()['today_spent_fen'] == 500
        pages = [client.get(base+f'/expenses?limit=1&offset={offset}').json()[0]['id'] for offset in range(3)]
        assert pages == list(reversed(ids))
