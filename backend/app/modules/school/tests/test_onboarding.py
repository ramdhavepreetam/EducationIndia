"""Student import commit, PIN reset and roll+PIN login (ADR-015)."""
from __future__ import annotations

from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.modules.school import service as svc_mod
from app.modules.school import student_auth as sa
from app.modules.school.dependencies import SchoolContext
from app.modules.school.service import school_service
from app.shared.exceptions import NotFound, Unauthorized

PEPPER = "p" * 40
SCHOOL = uuid4()


@pytest.fixture(autouse=True)
def pepper(monkeypatch):
    monkeypatch.setattr(sa.settings, "STUDENT_PIN_PEPPER", PEPPER)


@pytest.fixture
def repo(monkeypatch):
    r = svc_mod.school_repository
    for name, value in {
        "get_existing_rolls": set(),
        "get_batches_by_name": {},
        "create_batch": 11,
        "enrol_student": None,
        "get_school_student": None,
        "get_school_by_slug": {"id": SCHOOL, "status": "active"},
        "get_student_for_login": None,
        "record_login_failure": False,
        "reset_login_state": None,
    }.items():
        monkeypatch.setattr(r, name, AsyncMock(return_value=value))
    return r


@pytest.fixture
def auth(monkeypatch):
    a = svc_mod.student_auth
    monkeypatch.setattr(a, "create_user", AsyncMock(side_effect=lambda *_: uuid4()))
    monkeypatch.setattr(a, "delete_user", AsyncMock())
    monkeypatch.setattr(a, "set_password", AsyncMock())
    monkeypatch.setattr(a, "sign_in", AsyncMock(return_value=None))
    return a


def _ctx():
    return SchoolContext(school_id=SCHOOL, slug="school-a", user_id=uuid4(), member_role="school_admin")


def _db():
    db = AsyncMock()
    return db


CSV = b"name,std,roll_number,batch\nAarav,5,1,5-A\nSai,5,2,5-A\nRiya,8,3,\n"


# ── Credential derivation ────────────────────────────────────────────────────

def test_password_is_not_the_pin_and_depends_on_every_input():
    base = sa.derive_password(SCHOOL, "1", "123456")
    assert "123456" not in base and len(base) == 64
    assert base == sa.derive_password(SCHOOL, " 1 ", "123456")              # normalised roll
    assert base != sa.derive_password(SCHOOL, "2", "123456")
    assert base != sa.derive_password(uuid4(), "1", "123456")
    assert base != sa.derive_password(SCHOOL, "1", "123457")
    assert base != sa.derive_password(SCHOOL, "1", "123456", pepper="q" * 40)


def test_missing_pepper_fails_closed(monkeypatch):
    monkeypatch.setattr(sa.settings, "STUDENT_PIN_PEPPER", "")
    with pytest.raises(sa.StudentAuthConfigError):
        sa.derive_password(SCHOOL, "1", "123456")


def test_pin_and_email_shape():
    pin = sa.generate_pin()
    assert len(pin) == 6 and pin.isdigit()
    email = sa.synthetic_email(SCHOOL, "8b-12")
    assert email.endswith("@" + sa.settings.STUDENT_EMAIL_DOMAIN)
    assert "8b-12" not in email.lower()  # roll is hashed, not exposed
    assert email == sa.synthetic_email(SCHOOL, "8B-12")


# ── Preview / commit ─────────────────────────────────────────────────────────

async def test_preview_flags_existing_rolls(repo, auth):
    repo.get_existing_rolls.return_value = {"2"}
    out = await school_service.preview_import(_db(), _ctx(), CSV)
    assert out["valid"] is False
    assert [e["row"] for e in out["errors"]] == [2]
    assert [r["roll_number"] for r in out["rows"]] == ["1", "3"]
    auth.create_user.assert_not_called()


async def test_preview_flags_batch_std_mismatch(repo, auth):
    repo.get_batches_by_name.return_value = {"5-a": {"id": 1, "name": "5-A", "std_class": 8}}
    out = await school_service.preview_import(_db(), _ctx(), CSV)
    assert {e["row"] for e in out["errors"]} == {1, 2}


async def test_commit_rejects_invalid_file_and_creates_nothing(repo, auth):
    with pytest.raises(HTTPException) as exc:
        await school_service.commit_import(_db(), _ctx(), b"name,std,roll_number\nA,6,1\n")
    assert exc.value.status_code == 422
    auth.create_user.assert_not_called()
    repo.enrol_student.assert_not_called()


async def test_commit_creates_students_batches_and_returns_pins_once(repo, auth):
    out = await school_service.commit_import(_db(), _ctx(), CSV)
    assert out["created"] == 3 and out["failed"] == []
    assert {c["roll_number"] for c in out["credentials"]} == {"1", "2", "3"}
    assert all(len(c["pin"]) == 6 for c in out["credentials"])
    # Batches: "5-A" + default "Std 8"
    assert sorted(c.args[2] for c in repo.create_batch.await_args_list) == ["5-A", "Std 8"]
    # Every student is enrolled into this school
    assert all(c.kwargs["school_id"] == SCHOOL for c in repo.enrol_student.await_args_list)
    # Supabase never receives the raw PIN as the password
    pins = {c["pin"] for c in out["credentials"]}
    assert not any(call.args[1] in pins for call in auth.create_user.await_args_list)


async def test_commit_reports_auth_failures_per_row(repo, auth):
    ok = uuid4()
    auth.create_user.side_effect = [ok, RuntimeError("exists"), uuid4()]
    out = await school_service.commit_import(_db(), _ctx(), CSV)
    assert out["created"] == 2
    assert len(out["failed"]) == 1


async def test_commit_cleans_up_auth_user_when_db_write_fails(repo, auth):
    repo.enrol_student.side_effect = [None, RuntimeError("db"), None]
    out = await school_service.commit_import(_db(), _ctx(), CSV)
    assert out["created"] == 2 and len(out["failed"]) == 1
    auth.delete_user.assert_awaited_once()


async def test_reset_pin_only_for_own_school_student(repo, auth):
    with pytest.raises(NotFound):
        await school_service.reset_pin(_db(), _ctx(), uuid4())
    uid = uuid4()
    repo.get_school_student.return_value = {"user_id": uid, "roll_number": "1", "full_name": "A"}
    out = await school_service.reset_pin(_db(), _ctx(), uid)
    assert out["roll_number"] == "1" and len(out["pin"]) == 6
    auth.set_password.assert_awaited_once()
    repo.reset_login_state.assert_awaited_once()


# ── Student login ────────────────────────────────────────────────────────────

def _student(**kw):
    return {"user_id": uuid4(), "roll_number": "1", "failed_logins": 0,
            "is_locked": False, "is_active": True, **kw}


async def test_login_unknown_school_or_roll_is_generic_401(repo, auth):
    repo.get_school_by_slug.return_value = None
    with pytest.raises(Unauthorized):
        await school_service.student_login(_db(), "nope", "1", "123456")
    repo.get_school_by_slug.return_value = {"id": SCHOOL, "status": "active"}
    with pytest.raises(Unauthorized):
        await school_service.student_login(_db(), "school-a", "1", "123456")


async def test_login_inactive_school_is_401(repo, auth):
    repo.get_school_by_slug.return_value = {"id": SCHOOL, "status": "inactive"}
    with pytest.raises(Unauthorized):
        await school_service.student_login(_db(), "school-a", "1", "123456")


async def test_login_success_returns_session(repo, auth):
    repo.get_student_for_login.return_value = _student(failed_logins=2)
    auth.sign_in.return_value = {"access_token": "a", "refresh_token": "r", "expires_in": 3600}
    out = await school_service.student_login(_db(), "school-a", " 1 ", "123456")
    assert out["access_token"] == "a"
    email, password = auth.sign_in.await_args.args
    assert email == sa.synthetic_email(SCHOOL, "1")
    assert password == sa.derive_password(SCHOOL, "1", "123456")
    repo.reset_login_state.assert_awaited_once()


async def test_login_wrong_pin_records_failure_and_commits(repo, auth):
    repo.get_student_for_login.return_value = _student()
    db = _db()
    with pytest.raises(Unauthorized):
        await school_service.student_login(db, "school-a", "1", "000000")
    repo.record_login_failure.assert_awaited_once()
    db.commit.assert_awaited()


async def test_login_locks_after_limit(repo, auth):
    repo.get_student_for_login.return_value = _student(failed_logins=4)
    repo.record_login_failure.return_value = True
    with pytest.raises(HTTPException) as exc:
        await school_service.student_login(_db(), "school-a", "1", "000000")
    assert exc.value.status_code == 429


async def test_locked_account_does_not_even_try_supabase(repo, auth):
    repo.get_student_for_login.return_value = _student(is_locked=True)
    with pytest.raises(HTTPException) as exc:
        await school_service.student_login(_db(), "school-a", "1", "123456")
    assert exc.value.status_code == 429
    auth.sign_in.assert_not_called()
