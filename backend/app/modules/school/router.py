"""
School module routers (ADR-015).

public_router → /api/schools   (no auth: branding, student login)
router        → /api/school    (school-scoped: tenant must match caller's school)
"""
from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, File, Query, Request, Response, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.modules.auth.dependencies import UserIdentity, verify_token

from app.shared.exceptions import BadRequest
from app.shared.rate_limit import limiter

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
    AddStudentRequest,
    AddTeacherRequest,
    AddTeacherResponse,
    AssignExamRequest,
    AssignExamResponse,
    AssignmentStudentRow,
    BatchAssignmentRow,
    ExamOption,
    ImportedCredential,
    MyAssignmentRow,
    StaffRow,
    StudentRow,
    UpdateStudentRequest,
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
@limiter.limit("30/minute")
async def student_login(
    request: Request,
    slug: str,
    body: StudentLoginRequest,
    db: AsyncSession = Depends(get_db),
):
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


# ── Student management ───────────────────────────────────────────────────────

@router.get("/students", response_model=list[StudentRow])
async def list_students(
    batch_id: int | None = Query(None),
    search: str | None = Query(None, max_length=100),
    include_inactive: bool = Query(False),
    ctx: SchoolContext = Depends(require_school_staff),
    tdb: AsyncSession = Depends(get_tenant_db),
):
    return await school_service.list_students(
        tdb, ctx, batch_id=batch_id, search=search, include_inactive=include_inactive,
    )


@router.post("/students", response_model=ImportedCredential, status_code=201)
async def add_student(
    body: AddStudentRequest,
    ctx: SchoolContext = Depends(require_school_admin),
    db: AsyncSession = Depends(get_db),
):
    """Creates one student login. The PIN is returned once and never stored."""
    return await school_service.add_student(db, ctx, body)


@router.patch("/students/{user_id}")
async def update_student(
    user_id: UUID,
    body: UpdateStudentRequest,
    ctx: SchoolContext = Depends(require_school_admin),
    db: AsyncSession = Depends(get_db),
):
    return await school_service.update_student(db, ctx, user_id, body)


@router.post("/students/{user_id}/deactivate")
async def deactivate_student(
    user_id: UUID,
    ctx: SchoolContext = Depends(require_school_admin),
    db: AsyncSession = Depends(get_db),
):
    """Blocks login and hides the student from lists; data is kept."""
    return await school_service.set_student_active(db, ctx, user_id, False)


@router.post("/students/{user_id}/reactivate")
async def reactivate_student(
    user_id: UUID,
    ctx: SchoolContext = Depends(require_school_admin),
    db: AsyncSession = Depends(get_db),
):
    return await school_service.set_student_active(db, ctx, user_id, True)


# ── Staff management (school admin) ──────────────────────────────────────────

@router.get("/staff", response_model=list[StaffRow])
async def list_staff(
    ctx: SchoolContext = Depends(require_school_admin),
    db: AsyncSession = Depends(get_db),
):
    return await school_service.list_staff(db, ctx)


@router.post("/staff", response_model=AddTeacherResponse, status_code=201)
async def add_teacher(
    body: AddTeacherRequest,
    ctx: SchoolContext = Depends(require_school_admin),
    db: AsyncSession = Depends(get_db),
):
    """Adds a teacher. A new login gets a temporary password, returned once."""
    return await school_service.add_teacher(db, ctx, body.email, body.full_name)


@router.delete("/staff/{user_id}")
async def remove_teacher(
    user_id: UUID,
    ctx: SchoolContext = Depends(require_school_admin),
    db: AsyncSession = Depends(get_db),
):
    return await school_service.remove_teacher(db, ctx, user_id)


# ── Exams + batch assignments ─────────────────────────────────────────────────

@router.get("/exams", response_model=list[ExamOption])
async def list_exams(
    batch_id: int | None = Query(None, description="Only tests for this batch's Std"),
    ctx: SchoolContext = Depends(require_school_staff),
    db: AsyncSession = Depends(get_db),
):
    return await school_service.list_exams_for_batch(db, ctx, batch_id)


@router.get("/batches/{batch_id}/assignments", response_model=list[BatchAssignmentRow])
async def batch_assignments(
    batch_id: int,
    ctx: SchoolContext = Depends(require_school_staff),
    db: AsyncSession = Depends(get_db),
    tdb: AsyncSession = Depends(get_tenant_db),
):
    return await school_service.batch_assignments(db, tdb, ctx, batch_id)


@router.post("/batches/{batch_id}/assignments", response_model=AssignExamResponse, status_code=201)
async def assign_exam(
    batch_id: int,
    body: AssignExamRequest,
    ctx: SchoolContext = Depends(require_school_staff),
    db: AsyncSession = Depends(get_db),
):
    return await school_service.assign_exam(db, ctx, batch_id, body.exam_id, body.due_date)


@router.get("/batches/{batch_id}/assignments/{exam_id}", response_model=list[AssignmentStudentRow])
async def assignment_progress(
    batch_id: int,
    exam_id: int,
    ctx: SchoolContext = Depends(require_school_staff),
    tdb: AsyncSession = Depends(get_tenant_db),
):
    return await school_service.assignment_progress(tdb, ctx, batch_id, exam_id)


@router.delete("/batches/{batch_id}/assignments/{exam_id}")
async def unassign_exam(
    batch_id: int,
    exam_id: int,
    ctx: SchoolContext = Depends(require_school_staff),
    db: AsyncSession = Depends(get_db),
):
    return await school_service.unassign_exam(db, ctx, batch_id, exam_id)


@router.get("/my-assignments", response_model=list[MyAssignmentRow])
async def my_assignments(
    ctx: SchoolContext = Depends(require_school_context("student")),
    db: AsyncSession = Depends(get_db),
    tdb: AsyncSession = Depends(get_tenant_db),
):
    """Tests a school student's teachers have assigned, with due dates."""
    return await school_service.my_assignments(db, tdb, ctx)
