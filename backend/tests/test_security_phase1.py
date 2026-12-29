"""Security & regression tests for Phase 1 fixes:
- Independent teacher isolation from school tenants & assignment hijacking
- ParentService.get_children (previously missing → HTTP 500)
- LocalProvider path traversal protection
- QuestionRepository.bulk_insert setting options.is_correct
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.database import get_db
from app.modules.auth.dependencies import UserIdentity, verify_token
from app.modules.media.providers.local import LocalProvider
from app.modules.question.models import Option
from app.modules.question.repository import QuestionRepository
from app.modules.question.schemas import BulkImportSchema, OptionImportItem, QuestionImportItem
from app.modules.school import service as school_svc_mod
from app.modules.school.service import school_service
from app.modules.teacher.router import router as teacher_router
from app.modules.teacher.schemas import AssignExamRequest
from app.modules.teacher.service import TeacherService
from app.modules.user.parent_service import ParentService
from app.shared.exceptions import (
    BadRequest,
    Conflict,
    Forbidden,
    NotFound,
    ScholarPathException,
    Unauthorized,
    scholarpath_exception_handler,
)


def _teacher_app(identity: UserIdentity):
    app = FastAPI()
    app.add_exception_handler(ScholarPathException, scholarpath_exception_handler)
    app.include_router(teacher_router, prefix="/api/teacher")
    app.dependency_overrides[verify_token] = lambda: identity
    app.dependency_overrides[get_db] = lambda: AsyncMock()
    return app


def test_school_staff_blocked_from_independent_teacher_routes():
    identity = UserIdentity(id=uuid4(), role="teacher", email="staff@school.edu")
    with patch(
        "app.modules.teacher.router.teacher_repository.is_school_member",
        AsyncMock(return_value=True),
    ):
        client = TestClient(_teacher_app(identity))
        resp = client.get("/api/teacher/dashboard")
        assert resp.status_code == 403


async def test_independent_teacher_cannot_assign_school_student():
    svc = TeacherService()
    db = AsyncMock()
    with patch("app.modules.teacher.service.catalog_service.get_exam", AsyncMock()), \
         patch("app.modules.teacher.service.teacher_repository.get_b2c_student", AsyncMock(return_value=None)):
        with pytest.raises(NotFound):
            await svc.assign_exam(
                db, uuid4(), AssignExamRequest(student_id=uuid4(), exam_id=1, max_attempts=3)
            )


async def test_independent_teacher_cannot_hijack_other_teachers_assignment():
    svc = TeacherService()
    db = AsyncMock()
    teacher_a = uuid4()
    teacher_b = uuid4()
    with patch("app.modules.teacher.service.catalog_service.get_exam", AsyncMock()), \
         patch("app.modules.teacher.service.teacher_repository.get_b2c_student", AsyncMock(return_value={"id": uuid4()})), \
         patch(
             "app.modules.teacher.service.teacher_repository.get_assignment_owner",
             AsyncMock(return_value={"id": 10, "assigned_by": teacher_a, "school_id": None}),
         ):
        with pytest.raises(Conflict):
            await svc.assign_exam(
                db, teacher_b, AssignExamRequest(student_id=uuid4(), exam_id=1, max_attempts=3)
            )


async def test_parent_service_get_children_returns_profiles():
    svc = ParentService()
    parent_id = uuid4()
    child_id = uuid4()
    fake_child = SimpleNamespace(
        id=child_id,
        parent_id=parent_id,
        name="Aarav",
        std_class=5,
        medium="english",
        school_name="Test School",
        district="Pune",
        avatar_color="#3B82F6",
        created_at=datetime.now(timezone.utc),
        is_active=True,
    )
    svc.child_repo = AsyncMock()
    svc.child_repo.get_children.return_value = [fake_child]

    children = await svc.get_children(AsyncMock(), parent_id)
    assert len(children) == 1
    assert children[0].id == child_id
    assert children[0].name == "Aarav"


async def test_local_media_provider_blocks_path_traversal():
    provider = LocalProvider()
    with pytest.raises(BadRequest):
        await provider.delete("../../etc/passwd")


async def test_bulk_insert_sets_options_is_correct():
    repo = QuestionRepository()
    added: list = []

    db = AsyncMock()
    db.add = MagicMock(side_effect=lambda obj: added.append(obj))
    db.flush = AsyncMock(side_effect=lambda: setattr(added[-1], "id", 42) if added and getattr(added[-1], "id", None) is None else None)

    import_data = BulkImportSchema(
        exam_id=1,
        questions=[
            QuestionImportItem(
                section_id=1,
                topic_id=1,
                question_no=1,
                question_type="text",
                text_en="2 + 2 = ?",
                correct_option=3,
                options=[
                    OptionImportItem(option_no=i, text_en=str(i + 1))
                    for i in range(1, 5)
                ],
            )
        ],
    )
    inserted, errors = await repo.bulk_insert(db, import_data)
    assert inserted == 1
    assert errors == []
    opts = [o for o in added if isinstance(o, Option)]
    assert len(opts) == 4
    assert [o.is_correct for o in opts] == [False, False, True, False]


async def test_school_student_login_rejects_expired_pilot(monkeypatch):
    monkeypatch.setattr(
        school_svc_mod.school_repository,
        "get_school_by_slug",
        AsyncMock(return_value={
            "id": uuid4(),
            "status": "pilot",
            "pilot_start": date.today() - timedelta(days=30),
            "pilot_end": date.today() - timedelta(days=1),
        }),
    )
    with pytest.raises(Unauthorized):
        await school_service.student_login(AsyncMock(), "old-pilot", "101", "123456")
