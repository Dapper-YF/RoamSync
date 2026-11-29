"""Opt-in account smoke through the real Windows API and a prefixed Web proxy."""

import os
import secrets
import uuid
from urllib.parse import urlsplit

import httpx
import pytest


@pytest.fixture
def prefixed_api():
    configured = os.environ.get("ROAMSYNC_SCOPE_TEST_URL")
    if not configured:
        pytest.skip("Start the isolated account deployment and set ROAMSYNC_SCOPE_TEST_URL.")
    url = urlsplit(configured)
    assert url.hostname == "127.0.0.1" and url.path in {"/", "/roamsync/"}
    origin = f"{url.scheme}://{url.netloc}"
    return origin, configured + "api/v1/"


def register(client, kind, identifier, *, csrf=True):
    base = {"kind": kind, "identifier": identifier}
    challenge = client.post("auth/challenges", json=base).raise_for_status().json()
    password = "Qa1!" + secrets.token_urlsafe(24)
    result = client.post("auth/register", json={**base, "challenge_id": challenge["challenge_id"],
        "code": "111111", "password": password, "accepted_terms": True,
        "channel": "web" if csrf else "mobile"})
    result.raise_for_status()
    session = result.json()
    assert session["user"]["test_account"] is True
    assert session["user"]["verified"] is False
    if csrf:
        client.headers["X-CSRF-Token"] = session["csrf_token"]
    else:
        client.headers["Authorization"] = "Bearer " + session["access_token"]
    return session["user"]["id"], password


def test_public_same_origin_and_two_account_ownership(prefixed_api):
    origin, api = prefixed_api
    headers = {"Origin": origin}
    with (httpx.Client(base_url=api) as guest, httpx.Client(base_url=api, headers=headers) as web,
          httpx.Client(base_url=api) as mobile):
        assert guest.get("auth/me").json()["user"] is None
        assert guest.get("media/place-images", params={"city": "杭州"}).status_code == 200
        assert guest.get("trips", headers={"X-RoamSync-Access": "legacy-fixture"}).status_code == 401
        assert guest.post("device-sessions", json={"pairing_code": "test"}).status_code == 404
        user_a, password = register(web, "email", f"{uuid.uuid4().hex}@example.test")
        user_b, _ = register(mobile, "phone", "139" + f"{secrets.randbelow(100_000_000):08d}", csrf=False)
        assert user_a != user_b
        cookie = next(iter(web.cookies.jar))
        assert cookie.path == urlsplit(api).path.removesuffix("api/v1/") and cookie.has_nonstandard_attr("HttpOnly")
        assert web.get("auth/me").json()["user"]["id"] == user_a
        assert web.post("trips", headers={"X-CSRF-Token": "incorrect"}, json={}).status_code == 403

        trip = web.post("trips", json={"title": "隔离验收示例", "destination": "杭州",
            "start_date": "2030-06-01", "end_date": "2030-06-02"}).raise_for_status().json()
        trip_id = trip["id"]
        assert [item["id"] for item in web.get("trips").raise_for_status().json()] == [trip_id]
        assert mobile.get("trips").json() == []
        assert mobile.get(f"trips/{trip_id}").status_code == 404
        assert mobile.delete(f"trips/{trip_id}").status_code == 404
        days = web.get(f"trips/{trip_id}/days").raise_for_status().json()
        assert mobile.get(f"day-plans/{days[0]['id']}/route").status_code == 404
        assert mobile.post("assistant/sessions", json={"trip_id": trip_id}).status_code == 404

        session = web.post("assistant/sessions", json={"trip_id": trip_id}).raise_for_status().json()
        session_id = session["id"]
        assert mobile.get(f"assistant/sessions/{session_id}").status_code == 404
        assert mobile.post(f"assistant/sessions/{session_id}/messages/stream", json={
            "message": "测试消息", "message_id": str(uuid.uuid4()),
        }).status_code == 404
        own_session = mobile.post("assistant/sessions", json={"new_session": True}).raise_for_status().json()
        assert mobile.post(f"assistant/sessions/{own_session['id']}/messages", json={
            "message": "读取另一账号的行程", "message_id": str(uuid.uuid4()),
            "context": {"topic_id": "scope-test", "read_trip_id": trip_id},
        }).status_code == 404
        expense = {"amount_fen": 100, "category": "food", "description": "合成记录",
                   "idempotency_key": str(uuid.uuid4())}
        assert web.post(f"trips/{trip_id}/expenses", json=expense).status_code == 201
        assert mobile.get(f"trips/{trip_id}/expenses").status_code == 404

        identifier = web.get("auth/me").json()["user"]["identifier"]
        with httpx.Client(base_url=api) as second_device:
            result = second_device.post("auth/mobile/login", json={
                "kind": "email", "identifier": identifier, "password": password,
            }).raise_for_status().json()
            second_device.headers["Authorization"] = "Bearer " + result["access_token"]
            assert second_device.get(f"trips/{trip_id}").json()["id"] == trip_id
            assert second_device.get(f"assistant/sessions/{session_id}").json()["id"] == session_id

        assert web.post("auth/logout").status_code == 204
        assert web.get(f"trips/{trip_id}").status_code == 401
        assert web.get(f"assistant/sessions/{session_id}").status_code == 401
        login = web.post("auth/login", json={"kind": "email", "identifier": identifier,
            "password": password}).raise_for_status().json()
        web.headers["X-CSRF-Token"] = login["csrf_token"]
        assert web.post("auth/clear-data", json={"password": password}).status_code == 204
        assert web.get("trips").json() == []
        assert web.get(f"assistant/sessions/{session_id}").status_code == 404
        assert mobile.get("auth/me").json()["user"]["id"] == user_b
