"""Teacher dashboard computations + service wiring (ADR-015)."""
from datetime import date, datetime
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from app.modules.school import service as svc_mod
from app.modules.school.dependencies import SchoolContext
from app.modules.school.reports import IST, build_weekly_summary, week_bounds
from app.modules.school.service import school_service
from app.shared.exceptions import NotFound


def _row(roll, n_this, avg_this, n_last=0, avg_last=None):
    return {"user_id": uuid4(), "full_name": f"S{roll}", "roll_number": str(roll),
            "tests_this_week": n_this, "avg_this_week": avg_this,
            "tests_last_week": n_last, "avg_last_week": avg_last}


def test_week_bounds_monday_based_ist():
    monday, sunday, prev, start, end = week_bounds(date(2026, 12, 10))   # Thursday
    assert (monday, sunday) == (date(2026, 12, 7), date(2026, 12, 13))
    assert start == datetime(2026, 12, 7, tzinfo=IST)
    assert (end - start).days == 7 and (start - prev).days == 7


def test_week_bounds_defaults_to_current_week():
    monday, *_ = week_bounds(None, today=date(2026, 12, 13))   # Sunday
    assert monday == date(2026, 12, 7)


def test_weekly_summary_numbers():
    rows = [
        _row(1, 2, 80.0, 1, 60.0),     # improved +20
        _row(2, 1, 30.0, 1, 50.0),     # low score
        _row(3, 0, None, 2, 70.0),     # inactive
        _row(4, 1, 55.0, 1, 50.0),     # improved +5
    ]
    out = build_weekly_summary(rows)
    assert out["student_count"] == 4
    assert out["active_students"] == 3
    assert out["tests_taken"] == 4
    assert out["avg_percentage"] == round((80 * 2 + 30 + 55) / 4, 1)    # weighted by tests
    assert out["prev_avg_percentage"] == round((60 + 50 + 70 * 2 + 50) / 5, 1)
    assert [(a["roll_number"], a["reason"]) for a in out["needs_attention"]] == [("2", "low_score"), ("3", "inactive")]
    assert [(i["roll_number"], i["delta"]) for i in out["most_improved"]] == [("1", 20.0), ("4", 5.0)]


def test_weekly_summary_empty_batch():
    out = build_weekly_summary([])
    assert out["avg_percentage"] is None and out["needs_attention"] == [] and out["tests_taken"] == 0


# ── Service: scoping ─────────────────────────────────────────────────────────

CTX = SchoolContext(school_id=uuid4(), slug="school-a", user_id=uuid4(), member_role="teacher")


@pytest.fixture
def repo(monkeypatch):
    r = svc_mod.school_repository
    monkeypatch.setattr(r, "get_batch", AsyncMock(return_value=None))
    monkeypatch.setattr(r, "get_school_student", AsyncMock(return_value=None))
    monkeypatch.setattr(r, "list_batch_students", AsyncMock(return_value=[]))
    monkeypatch.setattr(r, "weak_topics", AsyncMock(return_value=(0, [])))
    monkeypatch.setattr(r, "weekly_student_stats", AsyncMock(return_value=[]))
    monkeypatch.setattr(r, "get_school_summary", AsyncMock(return_value={"name": "School A"}))
    return r


async def test_other_school_batch_is_404(repo):
    for call in (school_service.list_batch_students(AsyncMock(), CTX, 9),
                 school_service.batch_weak_topics(AsyncMock(), CTX, 9),
                 school_service.weekly_summary(AsyncMock(), CTX, 9, None)):
        with pytest.raises(NotFound):
            await call
    # every lookup was scoped to the caller's school
    assert all(c.args[1] == CTX.school_id for c in repo.get_batch.await_args_list)


async def test_other_school_student_is_404(repo):
    with pytest.raises(NotFound):
        await school_service.student_weak_topics(AsyncMock(), CTX, uuid4())


async def test_weekly_summary_shape(repo):
    repo.get_batch.return_value = {"id": 3, "name": "5-A", "std_class": 5}
    repo.weekly_student_stats.return_value = [_row(1, 1, 50.0)]
    repo.weak_topics.return_value = (1, [{"topic_id": 1, "name": "Fractions", "name_mr": "अपूर्णांक",
                                          "correct": 1, "total": 4, "accuracy": 25.0}])
    out = await school_service.weekly_summary(AsyncMock(), CTX, 3, date(2026, 12, 10))
    assert out["week_start"] == date(2026, 12, 7)
    assert out["school_name"] == "School A" and out["batch_name"] == "5-A"
    assert out["weak_topics"][0]["name_mr"] == "अपूर्णांक"
    kwargs = repo.weak_topics.await_args.kwargs
    assert kwargs["batch_id"] == 3 and kwargs["limit"] == 5
    assert repo.weak_topics.await_args.args[1] == CTX.school_id
