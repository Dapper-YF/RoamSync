"""Prepare the local Compose account database alongside the historical database."""

import asyncio
import os
import sys

import psycopg
from alembic import command
from alembic.config import Config
from psycopg import sql
from sqlalchemy.engine import make_url

from app.auth.__main__ import PRIVATE_TABLES, initialize
from app.auth.config import AuthConfig
from app.config import get_settings
from app.init_checkpoints import main as init_checkpoints


DATABASE_NAME = "roamsync_test_docker"


def prepare_database(config: AuthConfig) -> None:
    database = make_url(os.environ["DATABASE_URL"])
    legacy = os.environ["ROAMSYNC_LEGACY_DATABASE_NAME"]
    if (
        config.mode != "isolated_test" or config.base_path or not config.allows_database(DATABASE_NAME)
        or database.get_backend_name() != "postgresql" or database.host != "postgres"
        or database.database != DATABASE_NAME or database.query or legacy == DATABASE_NAME
        or get_settings().checkpoint_database_url
        != database.set(drivername="postgresql").render_as_string(hide_password=False)
    ):
        raise RuntimeError("The local account initializer requires the dedicated Docker database.")
    options = dict(database.translate_connect_args(username="user"))
    options["dbname"] = "postgres"
    options.pop("database")
    with psycopg.connect(**options, autocommit=True, connect_timeout=5) as admin:
        admin.execute("SELECT pg_advisory_lock(192272671)")
        if not admin.execute("SELECT 1 FROM pg_database WHERE datname=%s", (DATABASE_NAME,)).fetchone():
            admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(DATABASE_NAME)))
        options["dbname"] = DATABASE_NAME
        with psycopg.connect(**options, connect_timeout=5) as account:
            marker_table = account.execute("SELECT to_regclass('auth_environment')").fetchone()[0]
            marker = account.execute("SELECT mode, database_name FROM auth_environment WHERE id=1").fetchone() if marker_table else None
            if marker and marker != (config.mode, DATABASE_NAME):
                raise RuntimeError("The dedicated database belongs to a different account installation.")
            if not marker:
                for table in PRIVATE_TABLES:
                    exists = account.execute("SELECT to_regclass(%s)", (table,)).fetchone()[0]
                    if exists and account.execute(
                        sql.SQL("SELECT EXISTS (SELECT 1 FROM {})").format(sql.Identifier(table))
                    ).fetchone()[0]:
                        raise RuntimeError("The dedicated account database contains unmarked data.")
        command.upgrade(Config("alembic.ini"), "head")
        asyncio.run(finish(config))


async def finish(config: AuthConfig) -> None:
    await initialize(config)
    await init_checkpoints()


if __name__ == "__main__":
    try:
        prepare_database(AuthConfig.from_env())
    except (psycopg.Error, RuntimeError, ValueError, KeyError):
        sys.exit("Docker account database initialization failed. Check the dedicated database and Compose configuration.")
