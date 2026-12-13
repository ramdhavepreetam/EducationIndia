"""Student/staff management and batch exam assignment (school pilot readiness)."""
from __future__ import annotations

from datetime import date, timedelta
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.modules.school import service as svc_mod
from app.modules.school import student_auth as sa
from app.modules.school.dependencies import SchoolContext
from app.modules.school.reports import IST
from app.modules.school.schemas import AddStudentRequest, UpdateStudentRequest
from app.modules.school.service import school_service
from app.shared.exceptions import BadRequest, Conflict, NotFound

SCHOOL = uuid4()
ADMIN = SchoolContext(school_id=SCHOOL, slug="school-a", user_id=uuid4(), member_role="school_admin")
STUDENT_CTX = SchoolContext(school_id=SCHOOL, slug="school-a", user_id=uuid4(), member_role="student")


@pytest.fixture(autouse=True)
def pepper(monkeypatch):
    monkeypatch.setattr(sa.settings, "STUDENT_PIN_PEPPER", "p" * 40)


@pytest.fixture
def repo(monkeypatch):
    r = svc_mod.school_repository
    defaults = {
        "get_existing_rolls": set(), "get_batches_by_name": {}, "create_batch": 7, "enrol_student": None,
        "get_student_detail": None, "update_student": None, "get_school_student": None,
        "set_student_active": None, "reset_login_state": None,
        "find_user_by_email": None, "add_member": None, "remove_teacher": True, "list_members": [],
        "get_batch": {"id": 3, "name": "5-A", "std_class": 5},
        "list_active_exams": [{"id": 36, "paper_code": "501", "title_en": "Paper I", "title_mr": None, "std_class": 5, "year": 2026}],
        "assign_exam_to_batch": 25, "unassign_exam_from_batch": 25,
        "batch_assignments": [], "assignment_progress": [], "my_assignments": [],
        "get_exams_by_ids": {36: {"id": 36, "paper_code": "501", "title_en": "Paper I", "title_mr": "पेपर १"}},
    }
    for name, value in defaults.items():
        monkeypatch.setattr(r, name, AsyncMock(return_value=value))
    return r


@pytest.fixture
def auth(monkeypatch):
    a = svc_mod.student_auth
    monkeypatch.setattr(a, "create_user", AsyncMock(side_effect=lambda *_: uuid4()))
    monkeypatch.setattr(a, "delete_user", AsyncMock())
    return a


def _student(**kw):
    return {"user_id": uuid4(), "full_name": "Aarav", "roll_number": "101", "std_class": 5,
            "is_active": True, "batch_id": 3, "batch_name": "5-A", "parent_phone": None, **kw}


# ── Add one student ──────────────────────────────────────────────────────────

async def test_add_student_reuses_import_validation_and_returns_pin(repo, auth):
    out = await school_service.add_student(AsyncMock(), ADMIN, AddStudentRequest(
        full_name="सई जाधव", std_class=5, roll_number="102", batch="5-A"))
    assert out["roll_number"] == "102" and len(out["pin"]) == 6 and out["batch"] == "5-A"
    assert repo.enrol_student.await_args.kwargs["school_id"] == SCHOOL


async def test_add_student_rejects_bad_std(repo, auth):
    with pytest.raises(HTTPException) as e:
        await school_service.add_student(AsyncMock(), ADMIN, AddStudentRequest(
            full_name="X", std_class=6, roll_number="1"))
    assert e.value.status_code == 422
    auth.create_user.assert_not_called()


async def test_add_student_rejects_duplicate_roll(repo, auth):
    repo.get_existing_rolls.return_value = {"101"}
    with pytest.raises(HTTPException):
        await school_service.add_student(AsyncMock(), ADMIN, AddStudentRequest(
            full_name="X", std_class=5, roll_number="101"))


# ── Edit / deactivate ────────────────────────────────────────────────────────

async def test_update_student_unknown_is_404(repo):
    with pytest.raises(NotFound):
        await school_service.update_student(AsyncMock(), ADMIN, uuid4(), UpdateStudentRequest(full_name="Y"))


async def test_update_student_moves_to_new_batch(repo):
    s = _student()
    repo.get_student_detail.return_value = s
    await school_service.update_student(AsyncMock(), ADMIN, s["user_id"], UpdateStudentRequest(batch="5-B"))
    repo.create_batch.assert_awaited_once_with(repo.create_batch.await_args.args[0], SCHOOL, "5-B", 5)
    assert repo.update_student.await_args.kwargs["batch_id"] == 7


async def test_update_student_rejects_batch_of_other_std(repo):
    s = _student()
    repo.get_student_detail.return_value = s
    repo.get_batches_by_name.return_value = {"8-b": {"id": 9, "name": "8-B", "std_class": 8}}
    with pytest.raises(BadRequest):
        await school_service.update_student(AsyncMock(), ADMIN, s["user_id"], UpdateStudentRequest(batch="8-B"))


async def test_update_student_std_change_needs_matching_batch(repo):
    s = _student()
    repo.get_student_detail.return_value = s
    with pytest.raises(BadRequest):
        await school_service.update_student(AsyncMock(), ADMIN, s["user_id"], UpdateStudentRequest(std_class=8))
    # with a batch for the new Std it works
    await school_service.update_student(AsyncMock(), ADMIN, s["user_id"], UpdateStudentRequest(std_class=8, batch="8-A"))
    assert repo.update_student.await_args.kwargs["std_class"] == 8


async def test_update_student_validates_phone(repo):
    s = _student()
    repo.get_student_detail.return_value = s
    with pytest.raises(BadRequest):
        await school_service.update_student(AsyncMock(), ADMIN, s["user_id"], UpdateStudentRequest(parent_phone="123"))
    await school_service.update_student(AsyncMock(), ADMIN, s["user_id"], UpdateStudentRequest(parent_phone="+91 98765 43210"))
    kw = repo.update_student.await_args.kwargs
    assert kw["parent_phone"] == "9876543210" and kw["set_phone"] is True


async def test_deactivate_and_reactivate(repo):
    with pytest.raises(NotFound):
        await school_service.set_student_active(AsyncMock(), ADMIN, uuid4(), False)
    repo.get_school_student.return_value = {"user_id": uuid4(), "roll_number": "1", "full_name": "A"}
    uid = uuid4()
    await school_service.set_student_active(AsyncMock(), ADMIN, uid, False)
    repo.set_student_active.assert_awaited_with(repo.set_student_active.await_args.args[0], SCHOOL, uid, False)
    repo.reset_login_state.assert_not_called()
    await school_service.set_student_active(AsyncMock(), ADMIN, uid, True)
    repo.reset_login_state.assert_awaited_once()     # reactivation also clears a PIN lockout


# ── Teachers ─────────────────────────────────────────────────────────────────

async def test_add_teacher_new_login_gets_temp_password(repo, auth):
    out = await school_service.add_teacher(AsyncMock(), ADMIN, " New.Teacher@Example.com ", "Meera  Joshi")
    assert out["email"] == "new.teacher@example.com" and out["full_name"] == "Meera Joshi"
    assert out["temp_password"] and len(out["temp_password"]) == 12
    assert repo.add_member.await_args.args[4] == "teacher"


async def test_add_teacher_existing_teacher_account_is_reused(repo, auth):
    uid = uuid4()
    repo.find_user_by_email.return_value = {"id": uid, "role": "teacher", "school_id": None, "member_school_id": None}
    out = await school_service.add_teacher(AsyncMock(), ADMIN, "t@example.com", "T")
    assert out["user_id"] == uid and out["temp_password"] is None
    auth.create_user.assert_not_called()


@pytest.mark.parametrize("existing", [
    {"role": "parent", "member_school_id": None},          # never convert a B2C parent
    {"role": "student", "member_school_id": None},
    {"role": "teacher", "member_school_id": uuid4()},      # already at a school
])
async def test_add_teacher_conflicts(repo, auth, existing):
    repo.find_user_by_email.return_value = {"id": uuid4(), "school_id": None, **existing}
    with pytest.raises(Conflict):
        await school_service.add_teacher(AsyncMock(), ADMIN, "x@example.com", "X")
    repo.add_member.assert_not_called()


async def test_add_teacher_cleans_up_login_if_db_fails(repo, auth):
    repo.add_member.side_effect = RuntimeError("db")
    with pytest.raises(RuntimeError):
        await school_service.add_teacher(AsyncMock(), ADMIN, "x@example.com", "X")
    auth.delete_user.assert_awaited_once()


async def test_remove_teacher_rules(repo):
    with pytest.raises(BadRequest):
        await school_service.remove_teacher(AsyncMock(), ADMIN, ADMIN.user_id)
    repo.remove_teacher.return_value = False
    with pytest.raises(NotFound):
        await school_service.remove_teacher(AsyncMock(), ADMIN, uuid4())


# ── Batch assignments ────────────────────────────────────────────────────────

async def test_assign_exam_to_batch(repo):
    due = date.today() + timedelta(days=7)
    out = await school_service.assign_exam(AsyncMock(), ADMIN, 3, 36, due)
    assert out == {"exam_id": 36, "assigned": 25}
    args = repo.assign_exam_to_batch.await_args.args
    assert args[1:5] == (SCHOOL, 3, 36, ADMIN.user_id)
    assert args[5].tzinfo is IST and args[5].date() == due and args[5].hour == 23
    repo.list_active_exams.assert_awaited_with(repo.list_active_exams.await_args.args[0], 5)


async def test_assign_exam_rejects_wrong_std_past_due_and_empty_batch(repo):
    with pytest.raises(BadRequest):
        await school_service.assign_exam(AsyncMock(), ADMIN, 3, 39, None)          # Std 8 paper
    with pytest.raises(BadRequest):
        await school_service.assign_exam(AsyncMock(), ADMIN, 3, 36, date(2020, 1, 1))
    repo.assign_exam_to_batch.return_value = 0
    with pytest.raises(BadRequest):
        await school_service.assign_exam(AsyncMock(), ADMIN, 3, 36, None)


async def test_assign_exam_other_school_batch_is_404(repo):
    repo.get_batch.return_value = None
    with pytest.raises(NotFound):
        await school_service.assign_exam(AsyncMock(), ADMIN, 99, 36, None)


async def test_batch_assignments_get_exam_titles(repo):
    repo.batch_assignments.return_value = [{"exam_id": 36, "due_at": None, "assigned_at": None, "assigned": 3, "completed": 1}]
    rows = await school_service.batch_assignments(AsyncMock(), AsyncMock(), ADMIN, 3)
    assert rows[0]["title_en"] == "Paper I" and rows[0]["paper_code"] == "501"


async def test_assignment_progress_marks_completion(repo):
    from datetime import datetime
    repo.assignment_progress.return_value = [
        {"user_id": uuid4(), "full_name": "A", "roll_number": "1", "best_percentage": 72.456, "submitted_at": datetime.now(IST)},
        {"user_id": uuid4(), "full_name": "B", "roll_number": "2", "best_percentage": None, "submitted_at": None},
    ]
    rows = await school_service.assignment_progress(AsyncMock(), ADMIN, 3, 36)
    assert [(r["completed"], r["best_percentage"]) for r in rows] == [(True, 72.5), (False, None)]


async def test_my_assignments_flags_overdue(repo):
    from datetime import datetime
    past = datetime.now(IST) - timedelta(days=1)
    future = datetime.now(IST) + timedelta(days=1)
    repo.my_assignments.return_value = [
        {"exam_id": 36, "due_at": past, "assigned_at": past, "completed": False},
        {"exam_id": 36, "due_at": past, "assigned_at": past, "completed": True},
        {"exam_id": 36, "due_at": future, "assigned_at": past, "completed": False},
        {"exam_id": 36, "due_at": None, "assigned_at": past, "completed": False},
    ]
    rows = await school_service.my_assignments(AsyncMock(), AsyncMock(), STUDENT_CTX)
    assert [r["overdue"] for r in rows] == [True, False, False, False]
    assert repo.my_assignments.await_args.args[1:] == (SCHOOL, STUDENT_CTX.user_id)
