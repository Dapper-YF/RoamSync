"""Opt-in HTTP/DB auth tests for explicitly migrated and initialized fixture databases."""

import asyncio
import os
import secrets
import sys
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import httpx
import pytest
from fastapi import FastAPI, Request
from sqlalchemy import select
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.auth.config import AuthConfig
from app.auth.http import install_auth
from app.auth.models import AuthAccount, AuthChallenge, AuthSession

pytestmark = pytest.mark.skipif(os.environ.get("ROAMSYNC_AUTH_PG_TEST") != "1", reason="dedicated auth fixture required")
AUTH = "/api/v1/auth"
PASSWORD = "November-Meadow-72!"
NEW_PASSWORD = "Blue-Mountain-83!"


def run(task):
    with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop if sys.platform == "win32" else None) as runner:
        runner.run(task)


def new_account(kind="email"):
    identifier = f"test-{uuid4().hex}@example.test" if kind == "email" else "+86139" + f"{secrets.randbelow(10**8):08d}"
    return {"kind": kind, "identifier": identifier}


def fixture_app(*, public=False, now=None, registration_enabled=True, database=None):
    config = AuthConfig(
        "public_demo" if public else "isolated_test",
        "https://203.0.113.10" if public else "http://127.0.0.1:4173",
        "/roamsync" if public else "",
        secrets.token_bytes(32),
        registration_enabled,
    )
    if database is None:
        key = "ROAMSYNC_AUTH_DEMO_TEST_DATABASE_URL" if public else "DATABASE_URL"
        database = os.environ.get(key)
        if public and not database:
            pytest.skip("isolated public-mode test fixture required")
        destination = make_url(database)
        assert config.allows_database(destination.database)
        assert "test" in destination.database.split("_") and not destination.query
    engine = create_async_engine(database, hide_parameters=True)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    app = FastAPI()
    service = install_auth(app, config=config, sessions=sessions, now=now)

    @app.post("/api/v1/test-write")
    async def private_write(request: Request):
        return {"account_id": request.state.authenticated_owner}

    return app, engine, service


def client(app, service, *, origin=None, source_ip=None):
    source_ip = source_ip or f"2001:db8::{secrets.token_hex(2)}"
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app, client=(source_ip, 12345)),
        base_url=origin or service.config.origin,
        headers={"origin": service.config.origin},
    )


async def registration_payload(browser, account, **fields):
    challenge = await browser.post(AUTH + "/challenges", json=account)
    assert challenge.status_code == 201
    assert set(challenge.json()) == {"challenge_id", "expires_in"}
    return {
        **account, "challenge_id": challenge.json()["challenge_id"], "code": "111111",
        "password": PASSWORD, "accepted_terms": True, **fields,
    }


def test_web_cookie_and_mobile_bearer_are_separate_and_revocable():
    async def body():
        app, engine, service = fixture_app()
        try:
            account = new_account()
            async with client(app, service) as browser, client(app, service) as second:
                guest = await browser.get(AUTH + "/me")
                assert guest.json()["user"] is None
                payload = await registration_payload(browser, account)
                result = await browser.post(AUTH + "/register", json=payload)
                assert result.status_code == 200
                assert "HttpOnly" in result.headers["set-cookie"] and "SameSite=lax" in result.headers["set-cookie"]
                assert result.headers["cache-control"] == "no-store"
                assert "access_token" not in result.json()
                signed = result.json()["user"]
                assert signed["verified"] is False and signed["test_account"] is True
                assert (await browser.get(AUTH + "/me")).json()["user"] == signed
                denied = await browser.post("/api/v1/test-write")
                assert denied.status_code == 403
                csrf = {"X-CSRF-Token": result.json()["csrf_token"]}
                assert (await browser.post("/api/v1/test-write", headers=csrf)).json()["account_id"] == signed["id"]
                assert (await browser.post("/api/v1/test-write", headers={**csrf, "origin": "https://example.test"})).status_code == 403
                assert (await second.post(AUTH + "/login", json={**account, "password": PASSWORD}, headers={"origin": ""})).status_code == 403
                mobile = await second.post(AUTH + "/mobile/login", json={**account, "password": PASSWORD})
                assert mobile.status_code == 200 and mobile.json()["user"] == signed
                assert "Set-Cookie" not in mobile.headers
                bearer = {"Authorization": "Bearer " + mobile.json()["access_token"]}
                assert (await second.get(AUTH + "/me", headers=bearer)).json()["user"] == signed
                web_cookie = browser.cookies.get(service.config.cookie_name)
                assert (await second.get(AUTH + "/me", headers={"Authorization": "Bearer " + web_cookie})).json()["user"] is None
                phone = new_account("phone")
                phone_payload = await registration_payload(second, phone, channel="mobile")
                phone_payload["identifier"] = phone["identifier"][3:]
                phone_result = await second.post(AUTH + "/register", json=phone_payload)
                assert phone_result.json()["user"]["identifier"] == phone["identifier"]
                assert (await browser.post(AUTH + "/logout", headers=csrf)).status_code == 204
                assert (await browser.get(AUTH + "/me")).json()["user"] is None
                assert (await second.get(AUTH + "/me", headers=bearer)).json()["user"] == signed
                assert (await second.post(AUTH + "/logout", headers=bearer)).status_code == 204
                assert (await second.get(AUTH + "/me", headers=bearer)).json()["expired"] is True
            async with service.sessions() as db:
                stored_hashes = (await db.scalars(select(AuthAccount.password_hash).where(
                    AuthAccount.identifier.in_([account["identifier"], phone["identifier"]]),
                ))).all()
                assert len(set(stored_hashes)) == 2
                assert all(encoded.startswith("$argon2id$") and PASSWORD not in encoded for encoded in stored_hashes)
                assert not await db.get(AuthSession, web_cookie)
        finally:
            await engine.dispose()

    run(body())


def test_challenge_limits_expiry_and_error_redaction():
    async def body():
        now = datetime.now(UTC)
        app, engine, service = fixture_app(now=lambda: now)
        try:
            account = new_account()
            async with client(app, service) as browser:
                payload = await registration_payload(browser, account)
                for _ in range(5):
                    failed = await browser.post(AUTH + "/register", json={**payload, "code": "000000"})
                    assert failed.status_code == 422 and failed.json()["detail"]["field"] == "code"
                assert (await browser.post(AUTH + "/register", json=payload)).status_code == 422
                fresh = await registration_payload(browser, account)
                now += timedelta(minutes=10)
                assert (await browser.post(AUTH + "/register", json=fresh)).status_code == 422
                sensitive = "generated test marker in a wrong payload"
                malformed = await browser.post(AUTH + "/login", json={**account, "password": {"bad": sensitive}})
                assert malformed.status_code == 422 and sensitive not in malformed.text
                malformed = await browser.post(AUTH + "/login", json={**account, "password": sensitive * 30})
                assert malformed.status_code == 422 and sensitive not in malformed.text
                supplied = "a masked token shouldn't appear in output"
                malformed = await browser.post(AUTH + "/password/reset", json={**account, "password": PASSWORD, "token": supplied})
                assert malformed.status_code == 422 and supplied not in malformed.text
        finally:
            await engine.dispose()

    run(body())


def test_concurrent_registration_exactly_one_account_and_consumes_challenge():
    async def body():
        app, engine, service = fixture_app()
        try:
            account = new_account()
            async with client(app, service) as first, client(app, service) as second:
                body = await registration_payload(first, account)
                status_codes = [r.status_code for r in await asyncio.gather(
                    first.post(AUTH + "/register", json=body), second.post(AUTH + "/register", json=body),
                )]
                assert sorted(status_codes) == [200, 422]
                new_challenge = await registration_payload(second, account)
                assert (await second.post(AUTH + "/register", json=new_challenge)).status_code == 409
            async with service.sessions() as db:
                assert len((await db.scalars(select(AuthAccount.id).where(AuthAccount.identifier == account["identifier"]))).all()) == 1
                challenge = await db.scalar(select(AuthChallenge).where(AuthChallenge.id == UUID(body["challenge_id"])))
                assert challenge.consumed_at is not None
                assert challenge.secret_digest != "111111"
        finally:
            await engine.dispose()

    run(body())


def test_isolated_password_reset_invalidates_every_session_and_cannot_be_replayed():
    async def body():
        app, engine, service = fixture_app()
        try:
            account, unknown = new_account(), new_account()
            async with client(app, service) as browser, client(app, service) as device:
                opened = await registration_payload(browser, account)
                assert (await browser.post(AUTH + "/register", json=opened)).status_code == 200
                mobile = await device.post(AUTH + "/mobile/login", json={**account, "password": PASSWORD})
                bearer = {"Authorization": "Bearer " + mobile.json()["access_token"]}
                assert (await browser.get(AUTH + "/me")).json()["recovery_enabled"] is True
                known_result = await browser.post(AUTH + "/password/forgot", json=account)
                unknown_result = await browser.post(AUTH + "/password/forgot", json=unknown)
                assert known_result.status_code == unknown_result.status_code == 202
                assert known_result.json() == unknown_result.json()
                assert app.state.auth_test_outbox.take(unknown["kind"], unknown["identifier"]) is None
                token = app.state.auth_test_outbox.take(account["kind"], account["identifier"])
                assert token and token not in known_result.text
                reset = {**account, "token": token, "password": NEW_PASSWORD}
                assert (await browser.post(AUTH + "/password/reset", json=reset)).status_code == 204
                assert (await browser.post(AUTH + "/password/reset", json=reset)).status_code == 422
                assert (await browser.get(AUTH + "/me")).json()["expired"] is True
                assert (await device.get(AUTH + "/me", headers=bearer)).json()["user"] is None
                bad = await browser.post(AUTH + "/login", json={**account, "password": PASSWORD})
                missing = await browser.post(AUTH + "/login", json={**unknown, "password": PASSWORD})
                assert bad.status_code == missing.status_code == 401 and bad.json() == missing.json()
                assert (await browser.post(AUTH + "/login", json={**account, "password": NEW_PASSWORD})).status_code == 200
        finally:
            await engine.dispose()

    run(body())


def test_public_mode_requires_dedicated_database_https_and_never_enables_recovery():
    async def body():
        app, engine, service = fixture_app(public=True)
        public_web = FastAPI()
        public_web.mount("/roamsync", app)
        prefixed_auth = "/roamsync" + AUTH
        try:
            async with client(public_web, service) as browser, client(public_web, service, origin="http://203.0.113.10") as http:
                assert (await http.get(prefixed_auth + "/me")).json()["detail"]["code"] == "https_required"
                account = new_account()
                challenge = await browser.post(prefixed_auth + "/challenges", json=account)
                assert challenge.status_code == 201
                payload = {**account, "challenge_id": challenge.json()["challenge_id"], "code": "111111",
                           "password": PASSWORD, "accepted_terms": True}
                registered = await browser.post(prefixed_auth + "/register", json=payload)
                cookie = registered.headers["set-cookie"]
                assert all(value in cookie for value in ("__Secure-roamsync-session", "Secure", "HttpOnly", "Path=/roamsync/"))
                assert (await browser.get(prefixed_auth + "/me")).json()["user"] == registered.json()["user"]
                assert registered.json()["recovery_enabled"] is False and app.state.auth_test_outbox is None
                assert (await browser.post(prefixed_auth + "/password/forgot", json=account)).status_code == 403
                assert (await browser.post(
                    prefixed_auth + "/password/reset", json={**account, "token": "111111", "password": NEW_PASSWORD},
                )).status_code == 403
            wrong_app, wrong_engine, wrong_service = fixture_app(public=True, database=os.environ["DATABASE_URL"])
            try:
                with pytest.raises(RuntimeError, match="outside the selected test mode"):
                    await wrong_service.ensure_environment()
            finally:
                await wrong_engine.dispose()
        finally:
            await engine.dispose()

    run(body())


def test_clear_data_requires_current_account_password_and_session_idle_expiry():
    async def body():
        now = datetime.now(UTC)
        app, engine, service = fixture_app(now=lambda: now)
        cleared = []

        async def record_clear(_db, account_id):
            cleared.append(str(account_id))

        app.state.clear_account_data = record_clear
        try:
            async with client(app, service) as browser:
                account = new_account()
                payload = await registration_payload(browser, account)
                rejected = await browser.post(AUTH + "/register", json={**payload, "accepted_terms": False})
                assert rejected.status_code == 422 and rejected.json()["detail"]["field"] == "accepted_terms"
                signed = (await browser.post(AUTH + "/register", json=payload)).json()
                csrf = {"X-CSRF-Token": signed["csrf_token"]}
                assert signed["clear_data_enabled"] is True
                assert (await browser.post(AUTH + "/clear-data", json={"password": PASSWORD})).status_code == 403
                denied = await browser.post(AUTH + "/clear-data", json={"password": NEW_PASSWORD}, headers=csrf)
                assert denied.status_code == 403 and denied.json()["detail"]["field"] == "password"
                assert cleared == []
                accepted = await browser.post(AUTH + "/clear-data", json={"password": PASSWORD}, headers=csrf)
                assert accepted.status_code == 204 and cleared == [signed["user"]["id"]]
                now += timedelta(minutes=15)
                expired = (await browser.get(AUTH + "/me")).json()
                assert expired["user"] is None and expired["expired"] is True
        finally:
            await engine.dispose()

    run(body())


def test_registration_can_pause_and_identifiers_have_independent_rate_limits():
    async def body():
        paused_app, paused_engine, paused = fixture_app(registration_enabled=False)
        app, engine, service = fixture_app()
        try:
            account = new_account()
            async with client(paused_app, paused) as browser:
                assert (await browser.get(AUTH + "/me")).json()["registration_enabled"] is False
                assert (await browser.post(AUTH + "/challenges", json=account)).status_code == 503
            async with client(app, service) as browser:
                for _ in range(6):
                    assert (await browser.post(AUTH + "/challenges", json=account)).status_code == 201
                limited = await browser.post(AUTH + "/challenges", json=account)
                assert limited.status_code == 429 and limited.headers["retry-after"] == "600"
                assert (await browser.post(AUTH + "/challenges", json=new_account())).status_code == 201
        finally:
            await engine.dispose()
            await paused_engine.dispose()

    run(body())
