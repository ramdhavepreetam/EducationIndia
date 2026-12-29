"""
Tenant resolution and school-scoped auth — the public interface of the school
module for other modules and main.py (ADR-015).

Tenant = the school portal the request came from, identified by its slug:
  1. X-Tenant-Slug header (sent by the frontend's apiClient), else
  2. the Origin header's hostname: {slug}.{TENANT_ROOT_DOMAIN}.

The tenant only says *which portal* the request came from. The caller's school
always comes from the database (school_members / school_students). A mismatch
is a 403 — the frontend is never trusted for authorization.
"""
from __future__ import annotations

import re
from collections.abc import AsyncGenerator
from dataclasses import dataclass
from typing import Callable
from urllib.parse import urlparse
from uuid import UUID

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import AsyncSessionLocal, apply_rls_identity, get_db
from app.modules.auth.dependencies import UserIdentity, verify_token
from app.shared.exceptions import BadRequest, Forbidden, Unauthorized

from .repository import school_repository

SLUG_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{1,38}[a-z0-9])$")
RESERVED_SUBDOMAINS = frozenset({"www", "api", "app", "admin", "mail", "static", "staging", "dev"})
PLATFORM_ADMIN_ROLES = frozenset({"exam_admin", "super_admin"})
PUBLIC_PREFIX = "/api/schools/"


def normalize_slug(raw: str | None) -> str | None:
    if raw is None:
        return None
    slug = raw.strip().lower()
    if not slug:
        return None
    if not SLUG_RE.match(slug) or slug in RESERVED_SUBDOMAINS:
        raise BadRequest("Invalid school code")
    return slug


def slug_from_host(host: str | None, root_domain: str) -> str | None:
    """`{slug}.{root}` → slug. Root domain, www, nested or foreign hosts → None."""
    if not host or not root_domain:
        return None
    host = host.split(":", 1)[0].lower().rstrip(".")
    root = root_domain.lower().strip(".")
    suffix = "." + root
    if not host.endswith(suffix):
        return None
    sub = host[: -len(suffix)]
    if not sub or "." in sub or sub in RESERVED_SUBDOMAINS or not SLUG_RE.match(sub):
        return None
    return sub


def resolve_tenant_slug(request: Request) -> str | None:
    header = request.headers.get("x-tenant-slug")
    if header and header.strip():
        return normalize_slug(header)
    origin = request.headers.get("origin")
    if origin:
        return slug_from_host(urlparse(origin).hostname, settings.TENANT_ROOT_DOMAIN)
    return None


@dataclass(frozen=True)
class SchoolContext:
    school_id: UUID
    slug: str
    user_id: UUID
    member_role: str   # 'school_admin' | 'teacher' | 'student'


def require_school_context(*member_roles: str) -> Callable[..., SchoolContext]:
    """
    Dependency factory for school-scoped endpoints.

    Requires: a tenant slug on the request, the caller to belong to that school
    (by DB lookup), the school not to be inactive, and — if given — one of
    member_roles.
    """
    allowed = frozenset(member_roles)

    async def dependency(
        request: Request,
        identity: UserIdentity = Depends(verify_token),
        db: AsyncSession = Depends(get_db),
    ) -> SchoolContext:
        slug = resolve_tenant_slug(request)
        if not slug:
            raise Forbidden("This endpoint is only available on a school portal")
        membership = await school_repository.get_membership(db, identity.id)
        if membership is None or membership["slug"] != slug:
            raise Forbidden("Your account does not belong to this school")
        if membership["status"] == "inactive":
            raise Forbidden("This school's access is inactive")
        if allowed and membership["member_role"] not in allowed:
            raise Forbidden("Insufficient school permissions")
        return SchoolContext(
            school_id=membership["school_id"],
            slug=slug,
            user_id=identity.id,
            member_role=membership["member_role"],
        )

    return dependency


require_school_staff = require_school_context("school_admin", "teacher")
require_school_admin = require_school_context("school_admin")


async def get_tenant_db(
    identity: UserIdentity = Depends(verify_token),
) -> AsyncGenerator[AsyncSession, None]:
    """A session whose transaction runs as the caller under RLS.

    School read endpoints use this so isolation is enforced by Postgres, not
    only by WHERE clauses. Repositories still filter by school_id as well.
    """
    async with AsyncSessionLocal() as session:
        try:
            await apply_rls_identity(session, identity.id)
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


def _bearer(request: Request) -> str | None:
    auth = request.headers.get("authorization", "")
    scheme, _, token = auth.partition(" ")
    return token.strip() if scheme.lower() == "bearer" and token.strip() else None


async def tenant_guard(request: Request, db: AsyncSession = Depends(get_db)) -> None:
    """
    App-wide dependency: on a school portal, an authenticated caller must
    belong to that school (platform admins excepted). This also covers the
    shared endpoints a school student uses on the portal (/api/attempts …).

    No tenant on the request (root B2C domain) or no token → no-op, zero cost.
    Public school endpoints (/api/schools/*: branding, student login) are
    exempt so a stale session from another account can't block them.
    """
    if request.url.path.startswith(PUBLIC_PREFIX):
        return
    slug = resolve_tenant_slug(request)
    if not slug:
        return
    token = _bearer(request)
    if not token:
        return
    try:
        identity = await verify_token(token, db)
    except Unauthorized:
        return  # let the endpoint's own auth decide (public endpoints stay public)
    if identity.role in PLATFORM_ADMIN_ROLES:
        return
    membership = await school_repository.get_membership(db, identity.id)
    if membership is None or membership["slug"] != slug:
        raise Forbidden("Your account does not belong to this school")
    if membership["status"] == "inactive":
        raise Forbidden("This school's access is inactive")
