"""Tenant resolution + school-scope enforcement (ADR-015)."""
from __future__ import annotations

from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from app.database import get_db
from app.modules.auth.dependencies import UserIdentity, verify_token
from app.modules.school import dependencies as deps
from app.modules.school.dependencies import (
    SchoolContext,
    normalize_slug,
    require_school_admin,
    require_school_staff,
    slug_from_host,
    tenant_guard,
)
from app.shared.exceptions import (
    BadRequest,
    ScholarPathException,
    Unauthorized,
    scholarpath_exception_handler,
)

ROOT = "scholarpath.in"
SCHOOL_A = uuid4()


# ── Pure resolution ───────────────────────────────────────────────────────────

@pytest.mark.parametrize("host,expected", [
    ("abc-school.scholarpath.in", "abc-school"),
    ("ABC-School.ScholarPath.in", "abc-school"),
    ("abc-school.scholarpath.in:443", "abc-school"),
    ("scholarpath.in", None),                 # root = B2C
    ("www.scholarpath.in", None),             # reserved
    ("api.scholarpath.in", None),             # reserved
    ("a.b.scholarpath.in", None),             # nested
    ("abc-school.evil.com", None),            # foreign
    ("abc-school.scholarpath.in.evil.com", None),
    ("evilscholarpath.in", None),             # suffix without dot
    ("", None),
    (None, None),
])
def test_slug_from_host(host, expected):
    assert slug_from_host(host, ROOT) == expected


def test_slug_from_host_disabled_without_root_domain():
    assert slug_from_host("abc.scholarpath.in", "") is None


@pytest.mark.parametrize("raw,expected", [("abc", "abc"), (" ABC ", "abc"), ("", None), (None, None)])
def test_normalize_slug_ok(raw, expected):
    assert normalize_slug(raw) == expected


@pytest.mark.parametrize("raw", ["ab", "-abc", "abc-", "a_b_c", "www", "a" * 41, "abc/../x"])
def test_normalize_slug_rejects(raw):
    with pytest.raises(BadRequest):
        normalize_slug(raw)


# ── HTTP-level enforcement ────────────────────────────────────────────────────

def _identity(role="teacher"):
    return UserIdentity(id=uuid4(), role=role, email="t@example.com")


def _app(identity: UserIdentity, membership: dict | None):
    app = FastAPI(dependencies=[Depends(tenant_guard)])
    app.add_exception_handler(ScholarPathException, scholarpath_exception_handler)

    @app.get("/staff")
    async def staff(ctx: SchoolContext = Depends(require_school_staff)):
        return {"school_id": str(ctx.school_id), "role": ctx.member_role}

    @app.get("/admin-only")
    async def admin_only(ctx: SchoolContext = Depends(require_school_admin)):
        return {"ok": True}

    @app.get("/shared")
    async def shared(identity: UserIdentity = Depends(verify_token)):
        return {"ok": True}

    @app.get("/public")
    async def public():
        return {"ok": True}

    @app.get("/api/schools/by-slug/x")
    async def public_school():
        return {"ok": True}

    app.dependency_overrides[verify_token] = lambda: identity
    app.dependency_overrides[get_db] = lambda: AsyncMock()
    return app


def _membership(slug="school-a", role="teacher", status="active"):
    return {"school_id": SCHOOL_A, "slug": slug, "status": status, "member_role": role}


@pytest.fixture
def patched(monkeypatch):
    """Patch DB-touching collaborators; tenant_guard calls verify_token directly."""
    monkeypatch.setattr(deps.settings, "TENANT_ROOT_DOMAIN", ROOT)

    def _set(identity, membership):
        monkeypatch.setattr(deps, "verify_token", AsyncMock(return_value=identity))
        monkeypatch.setattr(deps.school_repository, "get_membership", AsyncMock(return_value=membership))
    return _set


def _client(identity, membership, patched):
    patched(identity, membership)
    return TestClient(_app(identity, membership))


AUTH = {"Authorization": "Bearer x"}


def test_staff_on_own_portal_via_header(patched):
    c = _client(_identity(), _membership(), patched)
    r = c.get("/staff", headers={**AUTH, "X-Tenant-Slug": "school-a"})
    assert r.status_code == 200
    assert r.json() == {"school_id": str(SCHOOL_A), "role": "teacher"}


def test_staff_on_own_portal_via_origin(patched):
    c = _client(_identity(), _membership(), patched)
    r = c.get("/staff", headers={**AUTH, "Origin": "https://school-a.scholarpath.in"})
    assert r.status_code == 200


def test_staff_on_other_school_portal_is_403(patched):
    c = _client(_identity(), _membership(slug="school-a"), patched)
    r = c.get("/staff", headers={**AUTH, "X-Tenant-Slug": "school-b"})
    assert r.status_code == 403


def test_header_cannot_override_db_membership(patched):
    """Spoofing the header to your own school's slug doesn't help a B2C user."""
    c = _client(_identity(role="parent"), None, patched)
    r = c.get("/staff", headers={**AUTH, "X-Tenant-Slug": "school-a"})
    assert r.status_code == 403


def test_school_endpoint_on_root_domain_is_403(patched):
    c = _client(_identity(), _membership(), patched)
    r = c.get("/staff", headers={**AUTH, "Origin": "https://scholarpath.in"})
    assert r.status_code == 403


def test_inactive_school_is_403(patched):
    c = _client(_identity(), _membership(status="inactive"), patched)
    r = c.get("/staff", headers={**AUTH, "X-Tenant-Slug": "school-a"})
    assert r.status_code == 403


def test_teacher_cannot_use_admin_endpoint(patched):
    c = _client(_identity(), _membership(role="teacher"), patched)
    r = c.get("/admin-only", headers={**AUTH, "X-Tenant-Slug": "school-a"})
    assert r.status_code == 403


def test_student_cannot_use_staff_endpoint(patched):
    c = _client(_identity(role="student"), _membership(role="student"), patched)
    r = c.get("/staff", headers={**AUTH, "X-Tenant-Slug": "school-a"})
    assert r.status_code == 403


def test_school_admin_can_use_admin_endpoint(patched):
    c = _client(_identity(), _membership(role="school_admin"), patched)
    r = c.get("/admin-only", headers={**AUTH, "X-Tenant-Slug": "school-a"})
    assert r.status_code == 200


# tenant_guard on shared (non-school) endpoints

def test_guard_blocks_other_school_student_on_shared_endpoint(patched):
    c = _client(_identity(role="student"), _membership(slug="school-b", role="student"), patched)
    r = c.get("/shared", headers={**AUTH, "X-Tenant-Slug": "school-a"})
    assert r.status_code == 403


def test_guard_blocks_b2c_parent_on_school_portal(patched):
    c = _client(_identity(role="parent"), None, patched)
    r = c.get("/shared", headers={**AUTH, "Origin": "https://school-a.scholarpath.in"})
    assert r.status_code == 403


def test_guard_blocks_inactive_school_on_shared_endpoint(patched):
    c = _client(_identity(role="student"), _membership(slug="school-a", role="student", status="inactive"), patched)
    r = c.get("/shared", headers={**AUTH, "X-Tenant-Slug": "school-a"})
    assert r.status_code == 403


def test_guard_noop_on_root_domain_for_b2c(patched):
    c = _client(_identity(role="parent"), None, patched)
    r = c.get("/shared", headers={**AUTH, "Origin": "https://scholarpath.in"})
    assert r.status_code == 200
    deps.school_repository.get_membership.assert_not_called()


def test_guard_allows_platform_admin_on_any_portal(patched):
    c = _client(_identity(role="super_admin"), None, patched)
    r = c.get("/shared", headers={**AUTH, "X-Tenant-Slug": "school-a"})
    assert r.status_code == 200


def test_guard_noop_without_token(patched):
    c = _client(_identity(), None, patched)
    assert c.get("/public", headers={"X-Tenant-Slug": "school-a"}).status_code == 200


def test_guard_ignores_invalid_token_on_public_endpoint(patched, monkeypatch):
    c = _client(_identity(), None, patched)
    monkeypatch.setattr(deps, "verify_token", AsyncMock(side_effect=Unauthorized()))
    assert c.get("/public", headers={**AUTH, "X-Tenant-Slug": "school-a"}).status_code == 200


def test_bad_tenant_header_is_400(patched):
    c = _client(_identity(), _membership(), patched)
    assert c.get("/public", headers={**AUTH, "X-Tenant-Slug": "Bad_Slug!"}).status_code == 400


# ── Public branding endpoint ──────────────────────────────────────────────────

def test_branding_endpoint_returns_only_branding_fields():
    from app.modules.school.router import public_router

    app = FastAPI()
    app.add_exception_handler(ScholarPathException, scholarpath_exception_handler)
    app.include_router(public_router, prefix="/api/schools")
    app.dependency_overrides[get_db] = lambda: AsyncMock()
    leaky = {"name": "A", "slug": "school-a", "logo_url": None, "primary_color": "#112233",
             "secondary_color": "#445566", "contact_phone": "999", "status": "pilot"}
    with patch("app.modules.school.service.school_repository.get_branding_by_slug",
               AsyncMock(return_value=leaky)):
        r = TestClient(app).get("/api/schools/by-slug/school-a")
    assert r.status_code == 200
    assert set(r.json()) == {"name", "slug", "logo_url", "primary_color", "secondary_color"}


def test_branding_endpoint_404_for_unknown():
    from app.modules.school.router import public_router

    app = FastAPI()
    app.add_exception_handler(ScholarPathException, scholarpath_exception_handler)
    app.include_router(public_router, prefix="/api/schools")
    app.dependency_overrides[get_db] = lambda: AsyncMock()
    with patch("app.modules.school.service.school_repository.get_branding_by_slug",
               AsyncMock(return_value=None)):
        assert TestClient(app).get("/api/schools/by-slug/nope-school").status_code == 404


def test_guard_exempts_public_school_endpoints(patched):
    """A logged-in B2C parent can still load a school's branding / login page."""
    c = _client(_identity(role="parent"), None, patched)
    r = c.get("/api/schools/by-slug/x", headers={**AUTH, "X-Tenant-Slug": "school-a"})
    assert r.status_code == 200
