"""Run the native account deployment with a psycopg-compatible Windows loop."""

import argparse
import asyncio
import os
import sys


def validate_configuration() -> None:
    from sqlalchemy.engine import make_url

    from app.auth.__main__ import require_explicit_database
    from app.auth.config import AuthConfig
    from app.config import get_settings

    require_explicit_database(AuthConfig.from_env())
    settings = get_settings()
    account = make_url(settings.database_url)
    checkpoint = make_url(settings.checkpoint_database_url)

    def identity(url):
        return url.get_backend_name(), url.host, url.port or 5432, url.database

    if checkpoint.query or identity(account) != identity(checkpoint):
        raise RuntimeError("The account API and planning checkpoints must use the same dedicated database.")


async def run(component: str, port: int) -> None:
    if component == "api":
        import uvicorn

        server = uvicorn.Server(uvicorn.Config(
            "app.main:app", host="127.0.0.1", port=port, loop="none",
            access_log=False, proxy_headers=True, forwarded_allow_ips="127.0.0.1",
        ))
        await server.serve()
        if not server.started:
            raise SystemExit(1)
        return

    from app.auth.config import AuthConfig
    from app.auth.service import AuthService

    service = AuthService(AuthConfig.from_env())
    await service.ensure_environment()
    if component == "checkpoints":
        from app.init_checkpoints import main
    else:
        from app.agent_worker import main
    await main()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("component", choices=("preflight", "api", "worker", "checkpoints"))
    parser.add_argument("--port", type=int, default=8002)
    args = parser.parse_args()
    if not os.environ.get("ROAMSYNC_AUTH_MODE"):
        parser.error("Set ROAMSYNC_AUTH_MODE in the isolated account deployment profile.")
    try:
        validate_configuration()
    except (RuntimeError, ValueError):
        parser.error("Check account origin, dedicated database, checkpoint URL, and session-secret configuration.")
    if args.component == "preflight":
        print("Account runtime configuration points to a dedicated database.")
        return
    policy = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    with asyncio.Runner(loop_factory=policy) as runner:
        runner.run(run(args.component, args.port))


if __name__ == "__main__":
    main()
