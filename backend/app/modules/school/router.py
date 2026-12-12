"""
School module routers (ADR-015).

public_router → /api/schools   (no auth: branding, student login)
router        → /api/school    (school-scoped: tenant must match caller's school)
"""
from __future__ import annotations

from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, File, Query, Response, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.modules.auth.dependencies import UserIdentity, verify_token

from app.shared.exceptions import BadRequest

from .csv_import import MAX_BYTES
from .dependencies import (
    SchoolContext,
    get_tenant_db,
    normalize_slug,
    require_school_admin,
    require_school_context,
    require_school_staff,
)
from .schemas import (
    BatchSchema,
    BatchStudentRow,
    BatchWeakTopicsResponse,
    StudentWeakTopicsResponse,
    WeeklySummaryResponse,
    ImportPreviewResponse,
    ImportResultResponse,
    ResetPinResponse,
    SchoolBrandingSchema,
    SchoolMeSchema,
    StudentLoginRequest,
    StudentLoginResponse,
)
from .service import school_service

public_router = APIRouter(tags=["schools"])
router = APIRouter(tags=["school"])


@public_router.get("/by-slug/{slug}", response_model=SchoolBrandingSchema)
async def get_branding(slug: str, response: Response, db: AsyncSession = Depends(get_db)):
    """Branding fields only. 404 for unknown or inactive schools."""
    response.headers["Cache-Control"] = "public, max-age=300"
    return await school_service.get_branding(db, normalize_slug(slug) or "")


@public_router.get("/my-portal")
async def get_my_portal(
    identity: UserIdentity = Depends(verify_token),
    db: AsyncSession = Depends(get_db),
):
    """Slug of the caller's school portal, or null for B2C users.
    Lets the root site send school users to their own subdomain."""
    return await school_service.get_my_portal(db, identity.id)


@public_router.post("/{slug}/student-login", response_model=StudentLoginResponse)
async def student_login(slug: str, body: StudentLoginRequest, db: AsyncSession = Depends(get_db)):
    """School code (the portal slug) + roll number + PIN → Supabase session.
    The frontend hands the tokens to supabase.auth.setSession()."""
    return await school_service.student_login(db, normalize_slug(slug) or "", body.roll_number, body.pin)


async def _read_csv(file: UploadFile) -> bytes:
    content = await file.read(MAX_BYTES + 1)
    if not content:
        raise BadRequest("Upload a CSV file")
    return content


@router.post("/students/import/preview", response_model=ImportPreviewResponse)
async def preview_import(
    file: UploadFile = File(...),
    ctx: SchoolContext = Depends(require_school_admin),
    db: AsyncSession = Depends(get_db),
):
    return await school_service.preview_import(db, ctx, await _read_csv(file))


@router.post("/students/import", response_model=ImportResultResponse)
async def commit_import(
    file: UploadFile = File(...),
    ctx: SchoolContext = Depends(require_school_admin),
    db: AsyncSession = Depends(get_db),
):
    """Creates student logins. PINs are returned once in the response and
    never stored; the admin must download them."""
    return await school_service.commit_import(db, ctx, await _read_csv(file))


@router.post("/students/{user_id}/reset-pin", response_model=ResetPinResponse)
async def reset_pin(
    user_id: UUID,
    ctx: SchoolContext = Depends(require_school_admin),
    db: AsyncSession = Depends(get_db),
):
    return await school_service.reset_pin(db, ctx, user_id)


@router.get("/me", response_model=SchoolMeSchema)
async def get_my_school(
    ctx: SchoolContext = Depends(require_school_context()),
    db: AsyncSession = Depends(get_db),
):
    return await school_service.get_me(db, ctx)


# ── Teacher dashboard — reads run on the RLS-enforced tenant session ─────────

@router.get("/batches", response_model=list[BatchSchema])
async def list_batches(
    ctx: SchoolContext = Depends(require_school_staff),
    db: AsyncSession = Depends(get_tenant_db),
):
    return await school_service.list_batches(db, ctx)


@router.get("/batches/{batch_id}/students", response_model=list[BatchStudentRow])
async def list_batch_students(
    batch_id: int,
    ctx: SchoolContext = Depends(require_school_staff),
    db: AsyncSession = Depends(get_tenant_db),
):
    return await school_service.list_batch_students(db, ctx, batch_id)


@router.get("/batches/{batch_id}/weak-topics", response_model=BatchWeakTopicsResponse)
async def batch_weak_topics(
    batch_id: int,
    ctx: SchoolContext = Depends(require_school_staff),
    db: AsyncSession = Depends(get_tenant_db),
):
    return await school_service.batch_weak_topics(db, ctx, batch_id)


@router.get("/students/{user_id}/weak-topics", response_model=StudentWeakTopicsResponse)
async def student_weak_topics(
    user_id: UUID,
    ctx: SchoolContext = Depends(require_school_staff),
    db: AsyncSession = Depends(get_tenant_db),
):
    return await school_service.student_weak_topics(db, ctx, user_id)


@router.get("/batches/{batch_id}/weekly-summary", response_model=WeeklySummaryResponse)
async def weekly_summary(
    batch_id: int,
    week_start: date | None = Query(None, description="Any date in the week (Mon–Sun, IST); default this week"),
    ctx: SchoolContext = Depends(require_school_staff),
    db: AsyncSession = Depends(get_tenant_db),
):
    return await school_service.weekly_summary(db, ctx, batch_id, week_start)
