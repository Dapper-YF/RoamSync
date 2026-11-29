"""Initialize an account database, manage staff second factors, or prune expired sessions."""
import argparse
import asyncio
import os
import sys
from datetime import UTC, datetime, timedelta
from getpass import getpass
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import delete, or_, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError

from app.auth.config import AuthConfig
from app.auth.community_access import enroll_staff
from app.auth.credentials import Kind, normalize_identifier, validate_new_password
from app.auth.models import AuthAccount, AuthChallenge, AuthEnvironment, AuthRateBucket, AuthSession
from app.auth.service import IDLE_AGE, AuthService
from app.database import session_factory

PRIVATE_TABLES = (
    "trips", "assistant_sessions", "saved_intentions", "v2_travel_drafts",
    "v2_draft_prepared_plans", "v2_draft_promotions", "v2_content_favorites", "v2_travel_preferences",
    "auth_accounts", "auth_challenges", "auth_sessions",
)


def require_explicit_database(config: AuthConfig):
    raw = os.environ.get("DATABASE_URL")
    if not raw:
        raise RuntimeError("Set DATABASE_URL explicitly to the dedicated account database.")
    try:
        url = make_url(raw)
        if (
            url.get_backend_name() != "postgresql" or not url.host or not url.username or url.query
            or not config.allows_database(url.database or "")
        ):
            raise ValueError
    except Exception:
        raise RuntimeError("DATABASE_URL does not match the selected dedicated account database mode.") from None


async def initialize(config: AuthConfig, *, sessions=session_factory) -> bool:
    async with sessions.begin() as db:
        name = await db.scalar(text("SELECT current_database()"))
        if not config.allows_database(name):
            raise RuntimeError("The connected database is outside the selected account mode.")
        await db.execute(text("LOCK TABLE auth_environment IN EXCLUSIVE MODE"))
        existing = await db.get(AuthEnvironment, 1)
        if existing:
            if existing.mode != config.mode or existing.database_name != name:
                raise RuntimeError("The database marker does not match this installation.")
            return False
        for table in PRIVATE_TABLES:
            has_rows = await db.scalar(text(f"SELECT EXISTS (SELECT 1 FROM {table})"))
            if has_rows:
                raise RuntimeError(f"The account database contains existing private rows in {table}.")
        db.add(AuthEnvironment(id=1, mode=config.mode, database_name=name))
    return True


async def prune(config: AuthConfig):
    service = AuthService(config)
    await service.ensure_environment()
    now = datetime.now(UTC)
    async with session_factory.begin() as db:
        await db.execute(delete(AuthSession).where(
            or_(AuthSession.expires_at <= now, AuthSession.last_seen_at <= now - IDLE_AGE),
        ))
        await db.execute(delete(AuthChallenge).where(AuthChallenge.expires_at <= now))
        await db.execute(delete(AuthRateBucket).where(AuthRateBucket.started_at <= now - timedelta(days=1)))


async def provision_test_account(service: AuthService, kind: Kind, identifier: str, password: str) -> UUID:
    if service.config.mode != "isolated_test":
        raise RuntimeError("Invited test accounts must use the isolated test mode.")
    await service.ensure_environment()
    identifier = normalize_identifier(kind, identifier)
    password = validate_new_password(password, identifier)
    async with service.sessions.begin() as db:
        existing = await db.scalar(select(AuthAccount.id).where(
            AuthAccount.kind == kind, AuthAccount.identifier == identifier,
        ))
        if existing is not None:
            raise RuntimeError("An account already exists for this identifier.")
        now = service.now()
        account = AuthAccount(kind=kind, identifier=identifier, password_hash=await service.password_hash(password),
                              verified=False, test_account=True, created_at=now, terms_accepted_at=now,
                              password_changed_at=now)
        db.add(account)
        await db.flush()
        return account.id


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init-db")
    commands.add_parser("prune")
    bootstrap = commands.add_parser("bootstrap-staff")
    bootstrap.add_argument("--account-id", required=True, type=UUID)
    enroll = commands.add_parser("enroll-staff")
    enroll.add_argument("--account-id", required=True, type=UUID)
    enroll.add_argument("--rotate", action="store_true")
    invite = commands.add_parser("provision-test-account")
    invite.add_argument("--kind", choices=("email", "phone"), default="email")
    invite.add_argument("--identifier", required=True)
    args = parser.parse_args()
    try:
        config = AuthConfig.from_env()
        require_explicit_database(config)
        # Psycopg's async interface requires a selector event loop on Windows.
        loop_factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
        with asyncio.Runner(loop_factory=loop_factory) as runner:
            if args.command == "init-db":
                created = runner.run(initialize(config))
                print("Dedicated account database initialized." if created else "Dedicated account database already initialized.")
            elif args.command == "prune":
                runner.run(prune(config))
                print("Expired authentication state pruned.")
            elif args.command == "provision-test-account":
                if config.mode != "isolated_test":
                    raise RuntimeError("Invited test accounts must use the isolated test mode.")
                password = getpass("Set a password you can provide to this invited tester privately: ")
                if password != getpass("Repeat password: "):
                    raise RuntimeError("Passwords do not match.")
                account_id = runner.run(provision_test_account(AuthService(config), args.kind, args.identifier, password))
                print(account_id)
            else:
                seed = runner.run(enroll_staff(AuthService(config), args.account_id,
                    bootstrap=args.command == "bootstrap-staff", rotate=getattr(args, "rotate", False)))
                print("Use this one-time setup key in the named account's authenticator. Keep it private.")
                print(seed)
    except SQLAlchemyError:
        parser.exit(status=1, message="Cannot access the dedicated account database. Check connectivity and migrations.\n")
    except HTTPException as exc:
        parser.exit(status=1, message=exc.detail["message"] + "\n")
    except RuntimeError as exc:
        parser.exit(status=1, message=f"{exc}\n")


if __name__ == "__main__":
    main()
