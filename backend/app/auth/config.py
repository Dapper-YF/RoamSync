import os
import re
from dataclasses import dataclass, field
from urllib.parse import urlsplit


@dataclass(frozen=True)
class MailConfig:
    host: str
    port: int
    user: str
    password: str = field(repr=False)
    sender: str

    @classmethod
    def from_env(cls) -> "MailConfig":
        host = os.environ.get("ROAMSYNC_AUTH_SMTP_HOST", "")
        user = os.environ.get("ROAMSYNC_AUTH_SMTP_USER", "")
        password = os.environ.get("ROAMSYNC_AUTH_SMTP_PASSWORD", "")
        sender = os.environ.get("ROAMSYNC_AUTH_SMTP_FROM", "")
        try:
            port = int(os.environ.get("ROAMSYNC_AUTH_SMTP_PORT", "465"))
        except ValueError:
            port = 0
        from app.auth.credentials import normalize_identifier
        from fastapi import HTTPException

        try:
            if not host or any(ch.isspace() for ch in host) or not user or not password or not 0 < port <= 65535:
                raise ValueError
            sender = normalize_identifier("email", sender)
        except (ValueError, HTTPException):
            raise RuntimeError("Configure SMTP-over-TLS host, port, credentials, and sender for production accounts.") from None
        return cls(host, port, user, password, sender)


@dataclass(frozen=True)
class AuthConfig:
    mode: str
    origin: str
    base_path: str
    secret: bytes = field(repr=False)
    registration_enabled: bool = True
    mail: MailConfig | None = field(default=None, repr=False)

    @property
    def secure_cookie(self) -> bool:
        return self.origin.startswith("https://")

    @property
    def cookie_name(self) -> str:
        if self.production:
            return "__Secure-roamsync-production-session"
        return "__Secure-roamsync-session" if self.secure_cookie else "roamsync-test-session"

    @property
    def cookie_path(self) -> str:
        return self.base_path + "/"

    @property
    def recovery_enabled(self) -> bool:
        return self.mode in {"isolated_test", "production"}

    @property
    def production(self) -> bool:
        return self.mode == "production"

    def eligible_account(self, account) -> bool:
        if self.production:
            return not account.test_account and account.verified and account.kind == "email"
        return account.test_account

    def allows_database(self, name: str) -> bool:
        prefix = {"production": "roamsync_prod_", "public_demo": "roamsync_demo_",
                  "isolated_test": "roamsync_test_"}[self.mode]
        return bool(len(name) <= 63 and re.fullmatch(prefix + r"[a-z0-9_]+", name))

    @classmethod
    def from_env(cls) -> "AuthConfig":
        mode = os.environ.get("ROAMSYNC_AUTH_MODE")
        if mode not in {"public_demo", "isolated_test", "production"}:
            raise RuntimeError("ROAMSYNC_AUTH_MODE must be public_demo, isolated_test or production")
        origin = os.environ.get("ROAMSYNC_AUTH_PUBLIC_ORIGIN", "").rstrip("/")
        parsed = urlsplit(origin)
        if (
            not parsed.hostname or parsed.path or parsed.query or parsed.fragment or parsed.username or parsed.password
            or parsed.scheme not in {"https", "http"}
            or (mode in {"public_demo", "production"} and parsed.scheme != "https")
            or (mode == "isolated_test" and parsed.hostname not in {"localhost", "127.0.0.1", "::1"})
        ):
            raise RuntimeError("Configure a valid HTTPS origin or an isolated loopback origin, without an application path")
        try:
            _ = parsed.port
        except ValueError:
            raise RuntimeError("Configure a valid authentication origin port") from None
        if parsed.netloc != parsed.netloc.lower() or any(c.isspace() for c in origin) or "@" in parsed.netloc:
            raise RuntimeError("Configure a canonical lowercase authentication origin")
        base_path = os.environ.get("ROAMSYNC_AUTH_BASE_PATH", "/roamsync" if mode != "isolated_test" else "").rstrip("/")
        if base_path not in {"", "/roamsync"} or (mode == "public_demo" and base_path != "/roamsync"):
            raise RuntimeError("ROAMSYNC_AUTH_BASE_PATH must be /roamsync or empty for isolated root testing")
        secret = os.environ.get("ROAMSYNC_AUTH_SECRET", "").encode()
        if len(secret) < 32:
            raise RuntimeError("ROAMSYNC_AUTH_SECRET must be independently generated and at least 32 bytes")
        setting = os.environ.get("ROAMSYNC_AUTH_REGISTRATION_ENABLED", "0" if mode == "production" else "1")
        if setting not in {"0", "1"}:
            raise RuntimeError("ROAMSYNC_AUTH_REGISTRATION_ENABLED must be 0 or 1")
        mail = MailConfig.from_env() if mode == "production" else None
        return cls(mode, origin, base_path, secret, setting == "1", mail)
