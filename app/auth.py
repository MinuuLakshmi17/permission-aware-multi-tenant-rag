"""Caller identity from request headers.

Every protected request carries X-User-Id and X-Tenant-Id. The user id
is resolved against the seeded user directory in SQLite. A request
with no user id, an unknown user id, or no tenant id is unauthenticated
(401). A request whose tenant id does not match the user's own tenant
is a cross tenant attempt (403). This is demo grade header auth, not
production authentication: there is no password, no token, and no
signature on these headers, so anyone who knows a user id can claim
that identity. It exists to make permission filtering demonstrable,
not to secure a real deployment.
"""

from fastapi import Header, HTTPException

from .store import get_store

ROLES = ("admin", "member", "viewer")


def resolve_identity(
    x_user_id: str | None = Header(default=None, alias="X-User-Id"),
    x_tenant_id: str | None = Header(default=None, alias="X-Tenant-Id"),
) -> dict:
    """Resolve the caller from headers or raise 401 / 403."""
    if not x_user_id or not x_tenant_id:
        raise HTTPException(
            status_code=401,
            detail="missing identity headers X-User-Id and X-Tenant-Id",
        )
    user = get_store().get_user(x_user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="unknown user id")
    if user["tenant_id"] != x_tenant_id:
        raise HTTPException(
            status_code=403,
            detail="tenant id does not match the user's tenant",
        )
    return user


def require_role(user: dict, *roles: str) -> dict:
    """Raise 403 unless the caller holds one of the given roles."""
    if user["role"] not in roles:
        raise HTTPException(
            status_code=403,
            detail=f"role {user['role']} may not perform this action",
        )
    return user
