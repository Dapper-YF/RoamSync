"""Opt-in staff and real-email acceptance that only uses dedicated fixture databases."""
import base64
import os
import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from fastapi import Depends, FastAPI
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.auth.__main__ import initialize, provision_test_account
from app.auth.community_access import _code, enroll_staff, require_staff
from app.auth.config import AuthConfig, MailConfig
from app.auth.http import install_auth
from test_auth_core_pg import AUTH, NEW_PASSWORD, PASSWORD, client, fixture_app, new_account, run


def test_totp_matches_six_digit_reference_vector():
    assert _code(b"12345678901234567890", 1) == "287082"


def test_staff_isolation_expiry_and_guardrails():
    source = os.environ.get("ROAMSYNC_STAFF_PG_TEST_URL")
    if not source:
        pytest.skip("dedicated staff fixture required")
    assert make_url(source).database.startswith("roamsync_test_staff_")

    async def body():
        now = datetime.now(UTC)
        app, engine, service = fixture_app(now=lambda: now, registration_enabled=False, database=source)
        try:
            @app.get("/api/v1/admin/simulated-moderation")
            async def moderation(actor: UUID = Depends(require_staff)):
                return {"actor": str(actor)}

            await initialize(service.config, sessions=service.sessions)
            staff = new_account()
            member = new_account()
            staff_id = await provision_test_account(service, **staff, password=PASSWORD)
            member_id = await provision_test_account(service, **member, password=PASSWORD)
            seed = base64.b32decode(await enroll_staff(service, staff_id, bootstrap=True))
            async with client(app, service) as owner, client(app, service) as other:
                assert (await owner.post(AUTH + "/challenges", json=staff)).status_code == 503
                await other.post(AUTH + "/login", json={**member, "password": PASSWORD})
                assert (await other.get(AUTH + "/staff/roles")).status_code == 403
                launch = await owner.post(AUTH + "/login", json={**staff, "password": PASSWORD})
                assert launch.status_code == 200
                assert launch.json()["staff_roles"] == ["system_admin"]
                csrf = {"X-CSRF-Token": launch.json()["csrf_token"]}
                assert (await owner.get(AUTH + "/staff/roles")).json()["detail"]["code"] == "staff_verification_required"
                code = {"code": _code(seed, int(now.timestamp()) // 30)}
                assert (await owner.post(AUTH + "/staff/verify", json=code)).status_code == 403
                assert (await owner.post(AUTH + "/staff/verify", json=code, headers=csrf)).json() == {"staff_verified": True}
                assert (await owner.post(AUTH + "/staff/verify", json=code, headers=csrf)).status_code == 422
                assert not (await other.get(AUTH + "/me")).json()["staff_verified"]
                assert (await owner.get("/api/v1/admin/simulated-moderation?allow_system_admin=true")).status_code == 403
                invite = {"account_id": str(member_id), "role": "community_moderator", "enabled": True, "reason": "fixture onboarding"}
                assert (await owner.put(AUTH + "/staff/roles", json=invite, headers=csrf)).status_code == 200
                assert (await other.get(AUTH + "/me")).json()["staff_roles"] == ["community_moderator"]
                member_seed = base64.b32decode(await enroll_staff(service, member_id))
                member_csrf = {"X-CSRF-Token": (await other.get(AUTH + "/me")).json()["csrf_token"]}
                member_code = {"code": _code(member_seed, int(now.timestamp()) // 30)}
                assert (await other.post(AUTH + "/staff/verify", json=member_code, headers=member_csrf)).status_code == 200
                assert (await other.get("/api/v1/admin/simulated-moderation")).json() == {"actor": str(member_id)}
                assert (await other.get(AUTH + "/staff/audit")).status_code == 403
                last_admin = {"account_id": str(staff_id), "role": "system_admin", "enabled": False, "reason": "fixture removal"}
                denied = await owner.put(AUTH + "/staff/roles", json=last_admin, headers=csrf)
                assert denied.status_code == 409 and denied.json()["detail"]["code"] == "staff_last_admin"
                assert (await owner.put(AUTH + "/staff/roles", json={**invite, "enabled": False}, headers=csrf)).status_code == 200
                assert (await other.get("/api/v1/admin/simulated-moderation")).status_code == 403
                assert (await other.get(AUTH + "/me")).json()["user"]["id"] == str(member_id)
                assert {record["action"] for record in (await owner.get(AUTH + "/staff/audit")).json()["items"]} == {
                    "bootstrap", "grant", "enroll", "revoke",
                }
                now += timedelta(minutes=16)
                assert (await owner.get(AUTH + "/staff/audit")).status_code == 403
                assert not (await owner.get(AUTH + "/me")).json()["staff_verified"]
            with pytest.raises(DBAPIError):
                async with service.sessions.begin() as db:
                    await db.execute(text("DELETE FROM auth_staff_events"))
        finally:
            await engine.dispose()

    run(body())


def test_production_email_registration_and_recovery():
    source = os.environ.get("ROAMSYNC_PRODUCTION_AUTH_TEST_URL")
    if not source:
        pytest.skip("dedicated production-auth test fixture required")
    assert make_url(source).database.startswith("roamsync_prod_test_")

    async def body():
        config = AuthConfig("production", "https://example.test", "", secrets.token_bytes(32),
                            mail=MailConfig("localhost", 465, "fixture", "fixture", "fixtures@example.test"))
        engine = create_async_engine(source, hide_parameters=True)
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        app = FastAPI()
        service = install_auth(app, config=config, sessions=sessions)
        codes, resets = {}, {}

        async def registration(kind, identifier, code):
            codes[identifier] = code

        async def reset(kind, identifier, token):
            resets[identifier] = token

        service.registration_delivery = registration
        service.reset_delivery = reset
        try:
            await initialize(config, sessions=sessions)
            account = new_account()
            async with client(app, service) as browser:
                assert (await browser.get(AUTH + "/me")).json()["verification_mode"] == "email"
                assert (await browser.post(AUTH + "/challenges", json=new_account("phone"))).status_code == 422
                challenge = await browser.post(AUTH + "/challenges", json=account)
                assert challenge.status_code == 201
                assert codes[account["identifier"]] != "111111"
                payload = {**account, "challenge_id": challenge.json()["challenge_id"], "password": PASSWORD, "accepted_terms": True}
                rejected = await browser.post(AUTH + "/register", json={**payload, "code": "111111"})
                assert rejected.status_code == 422
                joined = await browser.post(AUTH + "/register", json={**payload, "code": codes[account["identifier"]]})
                assert joined.status_code == 200
                assert joined.json()["user"]["verified"] and not joined.json()["user"]["test_account"]
                assert "Secure" in joined.headers["set-cookie"]
                assert (await browser.post(AUTH + "/password/forgot", json=account)).status_code == 202
                assert (await browser.post(AUTH + "/password/reset", json={**account, "token": resets[account["identifier"]],
                                                                         "password": NEW_PASSWORD})).status_code == 204
                assert (await browser.get(AUTH + "/me")).json()["user"] is None
                assert (await browser.post(AUTH + "/login", json={**account, "password": NEW_PASSWORD})).status_code == 200
        finally:
            await engine.dispose()

    run(body())
