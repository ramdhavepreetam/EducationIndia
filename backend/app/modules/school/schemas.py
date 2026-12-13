from __future__ import annotations

from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, Field


class SchoolBrandingSchema(BaseModel):
    """Public branding — the ONLY fields exposed by GET /api/schools/by-slug."""
    name: str
    slug: str
    logo_url: str | None = None
    primary_color: str | None = None
    secondary_color: str | None = None


class SchoolMeSchema(BaseModel):
    school_id: UUID
    name: str
    slug: str
    status: str
    pilot_start: date | None = None
    pilot_end: date | None = None
    member_role: str


# ── Student login ─────────────────────────────────────────────────────────────

class StudentLoginRequest(BaseModel):
    roll_number: str = Field(..., min_length=1, max_length=30)
    pin: str = Field(..., pattern=r"^\d{4,6}$")


class StudentLoginResponse(BaseModel):
    access_token: str
    refresh_token: str
    expires_in: int | None = None


# ── CSV import ────────────────────────────────────────────────────────────────

class ImportRowError(BaseModel):
    row: int            # 1-based data row (header excluded)
    field: str | None = None
    message: str


class ImportPreviewRow(BaseModel):
    row: int
    name: str
    std_class: int
    roll_number: str
    batch: str
    parent_phone: str | None = None


class ImportPreviewResponse(BaseModel):
    valid: bool
    total_rows: int
    rows: list[ImportPreviewRow]
    errors: list[ImportRowError]


class ImportedCredential(BaseModel):
    name: str
    roll_number: str
    batch: str
    pin: str


class ImportResultResponse(BaseModel):
    created: int
    credentials: list[ImportedCredential]   # returned ONCE; PINs are never stored
    failed: list[ImportRowError] = []


class ResetPinResponse(BaseModel):
    roll_number: str
    pin: str


# ── Teacher dashboard ─────────────────────────────────────────────────────────

class BatchSchema(BaseModel):
    id: int
    name: str
    std_class: int
    student_count: int


class BatchStudentRow(BaseModel):
    user_id: UUID
    full_name: str
    roll_number: str
    tests_taken: int
    avg_percentage: float | None = None
    last_attempt_at: datetime | None = None


class WeakTopicRow(BaseModel):
    topic_id: int | None = None
    name: str
    name_mr: str | None = None
    correct: int
    total: int
    accuracy: float           # 0–100


class StudentWeakTopicsResponse(BaseModel):
    user_id: UUID
    full_name: str
    roll_number: str
    attempts_considered: int
    topics: list[WeakTopicRow]


class BatchWeakTopicsResponse(BaseModel):
    batch_id: int
    batch_name: str
    attempts_considered: int
    topics: list[WeakTopicRow]


class AttentionStudent(BaseModel):
    user_id: UUID
    full_name: str
    roll_number: str
    tests_this_week: int
    avg_percentage: float | None = None
    reason: str               # 'low_score' | 'inactive'


class ImprovedStudent(BaseModel):
    user_id: UUID
    full_name: str
    roll_number: str
    avg_this_week: float
    avg_last_week: float
    delta: float


class WeeklySummaryResponse(BaseModel):
    school_name: str
    batch_id: int
    batch_name: str
    std_class: int
    week_start: date
    week_end: date
    student_count: int
    active_students: int
    tests_taken: int
    avg_percentage: float | None = None
    prev_avg_percentage: float | None = None
    weak_topics: list[WeakTopicRow]
    needs_attention: list[AttentionStudent]
    most_improved: list[ImprovedStudent]


# ── Pilot readiness: student / staff management, batch assignments ──────────

class StudentRow(BaseModel):
    user_id: UUID
    full_name: str
    roll_number: str
    std_class: int | None = None
    batch_id: int | None = None
    batch_name: str | None = None
    parent_phone: str | None = None
    is_active: bool
    is_locked: bool = False
    tests_taken: int = 0
    avg_percentage: float | None = None
    last_attempt_at: datetime | None = None


class AddStudentRequest(BaseModel):
    full_name: str = Field(..., min_length=1, max_length=100)
    std_class: int
    roll_number: str = Field(..., min_length=1, max_length=30)
    batch: str | None = Field(None, max_length=60)
    parent_phone: str | None = None


class UpdateStudentRequest(BaseModel):
    """Roll number can't change: it is part of the student's login."""
    full_name: str | None = Field(None, min_length=1, max_length=100)
    std_class: int | None = None
    batch: str | None = Field(None, min_length=1, max_length=60)
    parent_phone: str | None = None


class StaffRow(BaseModel):
    user_id: UUID
    full_name: str
    email: str | None = None
    role: str
    created_at: datetime | None = None


class AddTeacherRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    full_name: str = Field(..., min_length=1, max_length=100)


class AddTeacherResponse(BaseModel):
    user_id: UUID
    email: str
    full_name: str
    temp_password: str | None = None   # only when a new login was created; shown once


class ExamOption(BaseModel):
    id: int
    paper_code: str
    title_en: str
    title_mr: str | None = None
    std_class: int
    year: int | None = None


class AssignExamRequest(BaseModel):
    exam_id: int
    due_date: date | None = None


class AssignExamResponse(BaseModel):
    exam_id: int
    assigned: int


class BatchAssignmentRow(BaseModel):
    exam_id: int
    paper_code: str | None = None
    title_en: str | None = None
    title_mr: str | None = None
    due_at: datetime | None = None
    assigned_at: datetime | None = None
    assigned: int
    completed: int


class AssignmentStudentRow(BaseModel):
    user_id: UUID
    full_name: str
    roll_number: str
    completed: bool
    best_percentage: float | None = None
    submitted_at: datetime | None = None


class MyAssignmentRow(BaseModel):
    exam_id: int
    paper_code: str | None = None
    title_en: str | None = None
    title_mr: str | None = None
    due_at: datetime | None = None
    assigned_at: datetime | None = None
    completed: bool
    overdue: bool = False
