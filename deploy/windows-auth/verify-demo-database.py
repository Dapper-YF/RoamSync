"""Verify the public demo database and LangGraph connection before each deploy step."""
import os
import sys
from pathlib import Path

import psycopg
from psycopg import sql
from sqlalchemy.engine import make_url

from app.auth.__main__ import PRIVATE_TABLES, require_explicit_database
from app.auth.config import AuthConfig
from app.config import get_settings

database, port, must_be_active = sys.argv[1], int(sys.argv[2]), sys.argv[3] == "yes"

try:
    config = AuthConfig.from_env()
    require_explicit_database(config)
    if config.mode != "public_demo" or os.environ.get("APP_ENV") != "production":
        raise RuntimeError("The public Windows test must use APP_ENV=production and public_demo mode.")
    if any(os.environ.get(name, "0") != "0" for name in ("ROAMSYNC_LOCAL_PRODUCT", "ROAMSYNC_ISOLATED_INTEGRATION")):
        raise RuntimeError("Legacy local and isolated integration modes must be off.")
    if any(name.startswith("PG") for name in os.environ):
        raise RuntimeError("Connection overrides using PG environment variables are forbidden.")
    settings = get_settings()
    selected = make_url(settings.database_url)
    checkpoint = make_url(settings.checkpoint_database_url)
    def destination(url):
        return url.host, url.port or 5432, url.database, url.username
    if (selected.host, selected.port or 5432, selected.database) != ("127.0.0.1", port, database):
        raise RuntimeError("DATABASE_URL must point to the named, dedicated loopback demo database.")
    if checkpoint.get_backend_name() != "postgresql" or checkpoint.query or destination(checkpoint) != destination(selected):
        raise RuntimeError("The checkpoint connection must use the same local database and role.")
    with psycopg.connect(settings.checkpoint_database_url, connect_timeout=5) as checkpointer:
        if checkpointer.execute("SELECT current_database(), current_user").fetchone() != (database, selected.username):
            raise RuntimeError("The checkpoint connection answered for a different database or role.")
    dsn = selected.set(drivername="postgresql").render_as_string(hide_password=False)
    with psycopg.connect(dsn, connect_timeout=5) as connection:
        result = connection.execute(
            """SELECT current_database(), current_user, current_schema(), rol.rolsuper, rol.rolcreatedb, rol.rolcreaterole
               FROM pg_roles AS rol WHERE rol.rolname = current_user"""
        ).fetchone()
        if result[:3] != (database, selected.username, "public") or any(result[3:]):
            raise RuntimeError("Connect using the dedicated unprivileged demo service role.")
        marker_table = connection.execute("SELECT to_regclass('public.auth_environment')").fetchone()[0]
        marker = None
        if marker_table:
            marker = connection.execute("SELECT mode, database_name FROM public.auth_environment WHERE id=1").fetchone()
        if marker and marker != ("public_demo", database):
            raise RuntimeError("The database is already bound to a different account mode.")
        if not marker:
            if must_be_active:
                raise RuntimeError("Run the Prepare or Init step before starting a service.")
            for table in PRIVATE_TABLES + ("checkpoints", "checkpoint_blobs", "checkpoint_writes"):
                exists = connection.execute("SELECT to_regclass(%s)", ("public." + table,)).fetchone()[0]
                if exists and connection.execute(sql.SQL("SELECT EXISTS (SELECT 1 FROM public.{})").format(
                    sql.Identifier(table)
                )).fetchone()[0]:
                    raise RuntimeError("The uninitialized test database contains existing private data.")
    print("Verified dedicated demo database and checkpoint target:", database)
except RuntimeError as exc:
    sys.exit(str(exc))
except Exception:
    sys.exit("Cannot verify database connections. Check account.env, credentials, and PostgreSQL.")

if len(sys.argv) == 5:
    from alembic import command
    from alembic.config import Config

    source = Path(sys.argv[4])
    migration = Config(str(source / "alembic.ini"))
    migration.set_main_option("script_location", str(source / "migrations"))
    migration.set_main_option("prepend_sys_path", str(source))
    command.upgrade(migration, "head")
