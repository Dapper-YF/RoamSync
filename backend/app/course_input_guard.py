"""Validate untrusted text at the entry points used by the security lab."""

import html
import json
import logging
import re
import unicodedata
from urllib.parse import unquote
from uuid import uuid4

from starlette.requests import Request
from starlette.responses import JSONResponse

log = logging.getLogger("uvicorn.error")
MAX_JSON_BYTES = 64 * 1024
SECRET_FIELDS = {"password", "new_password", "token", "code"}
SQL_SYNTAX = re.compile(
    r"""(?:['"\x60]\s*\b(?:and|or)\b|\bunion\s+(?:all\s+)?select\b|"""
    r"""\b(?:select|execute|drop|alter)\b[^\r\n;]*;|\b(?:pg_sleep|sleep)\s*\()""", re.I,
)
ACTIVE_HTML = re.compile(
    r"""<\s*/?\s*(?:script|iframe|object|embed|style|link|meta)\b|"""
    r"""<[^<>]+\s(?:on[a-z]+|srcdoc)\s*=|\b(?:javascript|vbscript)\s*:""", re.I,
)


def rejection(text: str) -> str | None:
    text = unicodedata.normalize("NFKC", text)
    for _ in range(3):
        decoded = html.unescape(unquote(text))
        if decoded == text:
            break
        text = decoded
    if any(ord(character) < 32 and character not in "\t\n\r" for character in text):
        return "control_character"
    if SQL_SYNTAX.search(text):
        return "sql_syntax"
    if ACTIVE_HTML.search(text):
        return "active_html"
    return None


def json_text(value):
    if isinstance(value, dict):
        for name, item in value.items():
            if name not in SECRET_FIELDS:
                yield from json_text(item)
    elif isinstance(value, list):
        for item in value:
            yield from json_text(item)
    elif isinstance(value, str):
        yield value


def in_scope(path: str) -> bool:
    return path in {
        "/api/v1/auth/login", "/api/v1/auth/mobile/login", "/api/v1/auth/register",
        "/api/v1/auth/password/change", "/api/v1/community/share/preview",
        "/api/v1/community/posts", "/api/v1/admin/community/posts",
    } or path.startswith("/api/v1/community/posts/")


class CourseInputGuard:
    def __init__(self, app):
        self.app = app

    async def reject(self, scope, receive, send, source, reason, status=400):
        request_id = uuid4().hex
        log.warning("course_input_rejected request_id=%s source=%s reason=%s", request_id, source, reason)
        response = JSONResponse(
            {"detail": {"code": "input_rejected", "message": "输入未通过安全检查。",
                        "request_id": request_id, "source": source}},
            status_code=status, headers={"Cache-Control": "no-store", "X-Request-ID": request_id},
        )
        await response(scope, receive, send)

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        path = scope["path"]
        root = scope.get("root_path", "")
        if root and path.startswith(root + "/"):
            path = path[len(root):]
        if not in_scope(path):
            await self.app(scope, receive, send)
            return

        request = Request(scope)
        for source, values in (
            ("query", (value for _, value in request.query_params.multi_items())),
            ("cookie", request.headers.getlist("cookie")),
        ):
            for value in values:
                if reason := rejection(value):
                    return await self.reject(scope, receive, send, source, reason)

        media_type = request.headers.get("content-type", "").partition(";")[0].strip().lower()
        if request.method not in {"POST", "PUT", "PATCH"} or (
            media_type and media_type != "application/json" and not media_type.endswith("+json")
        ):
            await self.app(scope, receive, send)
            return

        body = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            body.extend(message.get("body", b""))
            if len(body) > MAX_JSON_BYTES:
                return await self.reject(scope, receive, send, "json", "body_too_large", status=413)
            if not message.get("more_body", False):
                break

        if body:
            try:
                data = json.loads(body)
                reason = next((reason for value in json_text(data) if (reason := rejection(value))), None)
            except (ValueError, RecursionError):
                return await self.reject(scope, receive, send, "json", "invalid_json")
            if reason:
                return await self.reject(scope, receive, send, "json", reason)

        pending = True

        async def receive_body():
            nonlocal pending
            if pending:
                pending = False
                return {"type": "http.request", "body": bytes(body), "more_body": False}
            return await receive()

        await self.app(scope, receive_body, send)
