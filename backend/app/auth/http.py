import secrets
from collections import OrderedDict
from threading import Lock
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, FastAPI, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator
from sqlalchemy import select
from starlette.responses import JSONResponse

from app.auth.config import AuthConfig
from app.auth.community_access import StaffRole, require_system_admin, roles_for, set_staff_role, staff_snapshot, verify_staff
from app.auth.credentials import Channel, Kind, error, normalize_identifier, validate_new_password
from app.auth.mail import AccountMail
from app.auth.models import AuthAccount, AuthStaffEvent, AuthStaffFactor, AuthStaffGrant
from app.auth.service import ABSOLUTE_AGE, CHALLENGE_AGE, TOKEN_PATTERN, AuthService, Identity

AUTH_PATH = "/api/v1/auth"
BOOTSTRAP_WEB_REQUESTS = frozenset({
    AUTH_PATH + "/login", AUTH_PATH + "/register", AUTH_PATH + "/challenges",
    AUTH_PATH + "/password/forgot", AUTH_PATH + "/password/reset", AUTH_PATH + "/password/change",
})
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
KNOWN_FIELDS = {"kind", "identifier", "password", "new_password", "challenge_id", "code", "accepted_terms", "channel", "token"}


class AuthRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()

        async def redact_validation_errors(request: Request):
            try:
                return await handler(request)
            except RequestValidationError as exc:
                location = next(iter(exc.errors()), {}).get("loc", ())
                field = location[1] if len(location) > 1 and location[1] in KNOWN_FIELDS else None
                messages = {
                    "identifier": "请输入有效的邮箱地址或手机号。",
                    "password": "请输入有效的密码。",
                    "new_password": "请输入有效的新密码。",
                    "code": "请输入六位验证码。",
                    "challenge_id": "请重新获取验证码。",
                    "accepted_terms": "请先阅读并同意用户协议和隐私说明。",
                    "token": "请输入有效的重置凭据。",
                }
                raise error(422, "invalid_input", messages.get(field, "请检查填写的信息。"), field) from None

        return redact_validation_errors


class AccountInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Kind
    identifier: str = Field(min_length=1, max_length=254)


class PasswordInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    password: SecretStr

    @field_validator("password")
    @classmethod
    def check_size(cls, value: SecretStr) -> SecretStr:
        if not 1 <= len(value.get_secret_value()) <= 256:
            raise ValueError("Invalid password field length")
        return value


class LoginInput(AccountInput, PasswordInput):
    pass


class RegisterInput(LoginInput):
    challenge_id: UUID
    code: str = Field(pattern=r"^[0-9]{6}$")
    accepted_terms: bool = Field(strict=True)
    channel: Channel = "web"


class ResetInput(LoginInput):
    token: SecretStr


class ChangePasswordInput(LoginInput):
    new_password: SecretStr
    channel: Channel = "web"


class StaffVerificationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: SecretStr

    @field_validator("code")
    @classmethod
    def check_code(cls, code: SecretStr) -> SecretStr:
        if not (len(code.get_secret_value()) == 6 and code.get_secret_value().isascii() and code.get_secret_value().isdigit()):
            raise ValueError("Six ASCII digits required")
        return code


class StaffGrantInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    account_id: UUID
    role: StaffRole
    enabled: bool = Field(strict=True)
    reason: str = Field(min_length=3, max_length=240)


class TestResetOutbox:
    """Private in-process fixture. There is no HTTP route for viewing it."""

    def __init__(self):
        self._messages: OrderedDict[tuple[Kind, str], str] = OrderedDict()
        self._lock = Lock()

    async def deliver(self, kind: Kind, identifier: str, token: str):
        with self._lock:
            self._messages[(kind, identifier)] = token
            self._messages.move_to_end((kind, identifier))
            if len(self._messages) > 100:
                self._messages.popitem(last=False)

    def take(self, kind: Kind, identifier: str) -> str | None:
        with self._lock:
            return self._messages.pop((kind, identifier), None)


def same_origin(request: Request, config: AuthConfig) -> bool:
    return request.headers.get("origin") == config.origin and request.headers.get("sec-fetch-site") != "cross-site"


def require_web_origin(request: Request, config: AuthConfig):
    if not same_origin(request, config):
        raise error(403, "origin_denied", "请在 RoamSync 当前页面继续。")


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def account_response(account: AuthAccount | None) -> dict | None:
    if account is None:
        return None
    return {
        "id": str(account.id),
        "kind": account.kind,
        "identifier": account.identifier,
        "verified": account.verified,
        "test_account": account.test_account,
    }


def capabilities(app: FastAPI, config: AuthConfig):
    return {
        "registration_enabled": config.registration_enabled,
        "recovery_enabled": config.recovery_enabled,
        "clear_data_enabled": callable(getattr(app.state, "clear_account_data", None)),
        "verification_mode": "email" if config.production else "test",
    }


async def session_response(service: AuthService, app: FastAPI, account: AuthAccount, token: str, channel: Channel):
    content = {"user": account_response(account), **capabilities(app, service.config)}
    if channel == "mobile":
        return {"access_token": token, "token_type": "bearer", "expires_in": int(ABSOLUTE_AGE.total_seconds()), **content}
    async with service.sessions() as db:
        content.update(staff_roles=await roles_for(db, account.id), staff_verified=False)
    content["csrf_token"] = service.digest("csrf", token)
    response = JSONResponse(content)
    response.set_cookie(
        service.config.cookie_name, token, max_age=int(ABSOLUTE_AGE.total_seconds()),
        path=service.config.cookie_path, secure=service.config.secure_cookie, httponly=True, samesite="lax",
    )
    return response


def identity(request: Request) -> Identity | None:
    return getattr(request.state, "auth_session", None)


def install_auth(app: FastAPI, *, config: AuthConfig | None = None, sessions=None, now=None) -> AuthService:
    config = config or AuthConfig.from_env()
    mail = AccountMail(config) if config.production else None
    outbox = TestResetOutbox() if config.mode == "isolated_test" else None
    session_option = {"sessions": sessions} if sessions is not None else {}
    service = AuthService(config, now=now, reset_delivery=mail.reset if mail else outbox.deliver if outbox else None,
                          registration_delivery=mail.registration if mail else None, **session_option)
    app.state.auth_service = service
    app.state.auth_test_outbox = outbox

    @app.middleware("http")
    async def account_authentication(request: Request, call_next):
        path = request.scope["path"]
        # ASGI root_path can be supplied by an authenticated local reverse proxy.
        root_path = request.scope.get("root_path", "")
        if root_path and path.startswith(root_path + "/"):
            path = path[len(root_path):]
        if not path.startswith("/api/"):
            return await call_next(request)
        if config.secure_cookie and f"{request.url.scheme}://{request.url.netloc}" != config.origin:
            denied = error(403, "https_required", "请通过 RoamSync 的 HTTPS 地址访问。")
            return JSONResponse({"detail": denied.detail}, status_code=403, headers={"Cache-Control": "no-store"})
        if not service.environment_ready:
            await service.ensure_environment()
        raw_auth = request.headers.get("authorization")
        channel: Channel = "mobile" if raw_auth is not None else "web"
        token = raw_auth.removeprefix("Bearer ") if raw_auth is not None else request.cookies.get(config.cookie_name)
        if channel == "mobile" and raw_auth and not raw_auth.startswith("Bearer "):
            token = None
        current = await service.resolve(channel, token) if token else None
        request.state.auth_session = current
        request.state.auth_expired = bool((token or raw_auth) and not current)
        request.state.authenticated_owner = str(current.account.id) if current else None
        origin = request.headers.get("origin")
        if request.method not in SAFE_METHODS and origin and not same_origin(request, config):
            denied = error(403, "origin_denied", "请在 RoamSync 当前页面继续。")
            resp = JSONResponse({"detail": denied.detail}, status_code=403, headers={"Cache-Control": "no-store"})
            return resp
        if current and current.channel == "web" and request.method not in SAFE_METHODS and path not in BOOTSTRAP_WEB_REQUESTS:
            provided = request.headers.get("X-CSRF-Token", "")
            if not same_origin(request, config) or not secrets.compare_digest(provided.encode(), current.csrf_token.encode()):
                denied = error(403, "csrf_denied", "页面验证已失效，请刷新后再试。")
                return JSONResponse({"detail": denied.detail}, status_code=403, headers={"Cache-Control": "no-store"})
        response = await call_next(request)
        if path.startswith(AUTH_PATH + "/") or current or token or raw_auth:
            response.headers["Cache-Control"] = "no-store"
        return response

    router = APIRouter(prefix=AUTH_PATH, tags=["account authentication"], route_class=AuthRoute, include_in_schema=False)

    @router.get("/me")
    async def me(request: Request):
        current = identity(request)
        snapshot = {
            "user": account_response(current.account if current else None),
            "expired": getattr(request.state, "auth_expired", False),
            **capabilities(app, config),
        }
        if current and current.channel == "web":
            snapshot["csrf_token"] = current.csrf_token
        async with service.sessions() as db:
            snapshot.update(await staff_snapshot(db, current, service.now()))
        return snapshot

    @router.post("/staff/verify")
    async def staff_verify(payload: StaffVerificationInput, request: Request):
        return await verify_staff(request, payload.code.get_secret_value(), client_ip(request))

    @router.get("/staff/roles", dependencies=[Depends(require_system_admin)])
    async def staff_roles(account_id: UUID | None = None, offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=100)):
        query = select(AuthStaffGrant, AuthStaffFactor.account_id.is_not(None)).outerjoin(
            AuthStaffFactor, AuthStaffFactor.account_id == AuthStaffGrant.account_id,
        )
        if account_id is not None:
            query = query.where(AuthStaffGrant.account_id == account_id)
        async with service.sessions() as db:
            rows = (await db.execute(query.order_by(AuthStaffGrant.account_id, AuthStaffGrant.role).offset(offset).limit(limit))).all()
        return {"items": [{"account_id": grant.account_id, "role": grant.role,
                           "granted_at": grant.granted_at, "totp_enrolled": enrolled} for grant, enrolled in rows]}

    @router.put("/staff/roles")
    async def update_staff_role(payload: StaffGrantInput, request: Request):
        return await set_staff_role(request, **payload.model_dump())

    @router.get("/staff/audit", dependencies=[Depends(require_system_admin)])
    async def staff_audit(offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=100)):
        async with service.sessions() as db:
            rows = list(await db.scalars(select(AuthStaffEvent).order_by(
                AuthStaffEvent.occurred_at.desc(), AuthStaffEvent.id.desc(),
            ).offset(offset).limit(limit)))
        return {"items": [{"id": row.id, "actor_id": row.actor_id, "account_id": row.account_id,
                           "action": row.action, "role": row.role, "reason": row.reason, "occurred_at": row.occurred_at}
                          for row in rows]}

    @router.post("/challenges", status_code=201)
    async def challenge(payload: AccountInput, request: Request):
        if config.production:
            require_web_origin(request, config)
        identifier = normalize_identifier(payload.kind, payload.identifier)
        issued = await service.registration_challenge(payload.kind, identifier, client_ip(request))
        return {"challenge_id": str(issued.id), "expires_in": int(CHALLENGE_AGE.total_seconds())}

    @router.post("/register")
    async def register(payload: RegisterInput, request: Request):
        if payload.channel == "web":
            require_web_origin(request, config)
        if not payload.accepted_terms:
            raise error(422, "terms_required", "请先阅读并同意用户协议和隐私说明。", "accepted_terms")
        identifier = normalize_identifier(payload.kind, payload.identifier)
        password = validate_new_password(payload.password.get_secret_value(), identifier)
        account, token = await service.register(
            kind=payload.kind, identifier=identifier, challenge_id=payload.challenge_id, code=payload.code,
            password=password, channel=payload.channel, ip=client_ip(request), replace=identity(request),
        )
        return await session_response(service, app, account, token, payload.channel)

    @router.post("/login")
    async def login(payload: LoginInput, request: Request):
        require_web_origin(request, config)
        identifier = normalize_identifier(payload.kind, payload.identifier)
        account, token = await service.login(
            payload.kind, identifier, payload.password.get_secret_value(), "web", client_ip(request), identity(request),
        )
        return await session_response(service, app, account, token, "web")

    @router.post("/mobile/login")
    async def mobile_login(payload: LoginInput, request: Request):
        identifier = normalize_identifier(payload.kind, payload.identifier)
        account, token = await service.login(
            payload.kind, identifier, payload.password.get_secret_value(), "mobile", client_ip(request), identity(request),
        )
        return await session_response(service, app, account, token, "mobile")

    @router.post("/password/change")
    async def change_password(payload: ChangePasswordInput, request: Request):
        if payload.channel == "web":
            require_web_origin(request, config)
        identifier = normalize_identifier(payload.kind, payload.identifier)
        account, token = await service.authenticate(
            payload.kind, identifier, payload.password.get_secret_value(), payload.channel,
            client_ip(request), identity(request), new_password=payload.new_password.get_secret_value(),
        )
        return await session_response(service, app, account, token, payload.channel)

    @router.post("/logout", status_code=204)
    async def logout(request: Request):
        current = identity(request)
        if current:
            await service.revoke(current.digest)
        response = Response(status_code=204)
        if not current or current.channel == "web":
            response.delete_cookie(
                config.cookie_name, path=config.cookie_path, secure=config.secure_cookie, httponly=True, samesite="lax",
            )
        return response

    @router.post("/password/forgot", status_code=202)
    async def forgot(payload: AccountInput, request: Request, background: BackgroundTasks):
        if config.production:
            require_web_origin(request, config)
        identifier = normalize_identifier(payload.kind, payload.identifier)
        await service.forgot(payload.kind, identifier, client_ip(request), background if config.production else None)
        return {"message": "如果账号存在，重置凭据将发送至邮箱。" if config.production else "如果该测试账号存在，重置凭据将送达测试投递器。"}

    @router.post("/password/reset", status_code=204)
    async def reset(payload: ResetInput, request: Request):
        if not config.recovery_enabled:
            raise error(403, "reset_unavailable", "公网测试账号暂不支持自助找回。")
        if config.production:
            require_web_origin(request, config)
        identifier = normalize_identifier(payload.kind, payload.identifier)
        password = validate_new_password(payload.password.get_secret_value(), identifier)
        raw_id, _, token = payload.token.get_secret_value().partition(".")
        try:
            challenge_id = UUID(raw_id)
        except ValueError:
            challenge_id = None
        if challenge_id is None or not TOKEN_PATTERN.fullmatch(token):
            raise error(422, "invalid_reset", "重置凭据无效或已过期。", "token")
        await service.reset(payload.kind, identifier, challenge_id, token, password, client_ip(request))
        return Response(status_code=204)

    @router.post("/clear-data", status_code=204)
    async def clear_data(payload: PasswordInput, request: Request):
        current = identity(request)
        if current is None:
            raise error(401, "authentication_required", "请先登录。")
        callback = getattr(app.state, "clear_account_data", None)
        if not callable(callback):
            raise error(503, "clear_data_unavailable", "暂时无法清空测试数据。")
        await service.rate("clear", client_ip(request), subject=str(current.account.id), ip_limit=20, subject_limit=4, seconds=600)
        async with service.sessions.begin() as db:
            account = await db.scalar(select(AuthAccount).where(AuthAccount.id == current.account.id).with_for_update(key_share=True))
            if account is None or not config.eligible_account(account):
                raise error(401, "authentication_required", "请先登录。")
            if not await service.matches_password(account.password_hash, payload.password.get_secret_value()):
                raise error(403, "invalid_password", "密码不正确。", "password")
            await callback(db, account.id)
        return Response(status_code=204)

    app.include_router(router)
    return service
