"""Classify community API routes by registered method and path."""
from uuid import UUID

from fastapi import HTTPException, Request

from app.account_scope import account_id

PUBLIC = {
    "/posts", "/posts/{post_id}", "/covers", "/media/{media_id}",
}
MEMBER = {
    "GET": {"/me", "/me/posts", "/me/reports", "/me/notifications"},
    "POST": {"/share/preview", "/posts", "/posts/{post_id}/reports", "/posts/{post_id}/import-preview",
             "/posts/{post_id}/imports", "/notifications/{notice_id}/read", "/actions/{action_id}/appeals", "/media"},
    "PUT": {"/bookmarks/{post_id}", "/me/profile", "/posts/{post_id}"},
    "DELETE": {"/posts/{post_id}", "/bookmarks/{post_id}", "/media/{media_id}"},
}
ADMIN = {
    "GET": {"/posts", "/cases", "/cases/{case_id}", "/appeals", "/users", "/audit", "/stats", "/settings", "/media/{media_id}"},
    "POST": {"/posts/{post_id}/decision", "/cases/{case_id}/decision", "/appeals/{appeal_id}/decision"},
    "PUT": {"/users/{owner_id}/restriction", "/settings"},
}


def signed_owner(request: Request) -> UUID:
    owner = account_id(request)
    if owner is None:
        raise HTTPException(403, detail="请在账号版中登录后使用此功能。")
    return owner


def optional_owner(request: Request) -> UUID | None:
    if not getattr(request.app.state, "account_access", False):
        return None
    value = getattr(request.state, "authenticated_owner", None)
    return UUID(value) if value else None


async def enforce_community_route(request: Request, template: str) -> None:
    method = request.method
    if template.startswith("/api/v1/admin/community/"):
        if template.removeprefix("/api/v1/admin/community") in ADMIN.get(method, ()):
            signed_owner(request)
            return  # The matching management handler checks the required staff role.
    else:
        leaf = template.removeprefix("/api/v1/community")
        if method == "GET" and leaf in PUBLIC:
            if not request.app.state.account_access:
                return
            key = request.client.host if request.client else "unknown"
            request.app.state.product_quota.check("community_read", key, per_key=300, total=1500)
            return
        if leaf in MEMBER.get(method, ()):
            signed_owner(request)
            return
    raise HTTPException(404, detail="页面不存在")
