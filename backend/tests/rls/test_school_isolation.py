"""
RLS isolation tests — ADR-015.

Run against a SEPARATE Supabase test project (never production):

    RLS_TEST_DATABASE_URL=postgresql+asyncpg://postgres.<ref>:<pw>@<host>:5432/postgres \
        backend/.venv/bin/pytest backend/tests/rls -v

The test project must have the baseline schema + `alembic upgrade head` applied,
or set RLS_APPLY_MIGRATIONS=1 to apply the multi-tenancy migrations inside each
test's (rolled-back) transaction — useful to verify them before upgrading.
Every test runs in one transaction that is rolled back, so nothing persists.

Identities are switched with app.database.apply_rls_identity — the same
function the school endpoints use — so these tests exercise the real path.
"""
from __future__ import annotations

import os
import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from app.config import settings
from app.database import apply_rls_identity

RLS_URL = os.environ.get("RLS_TEST_DATABASE_URL", "")

pytestmark = pytest.mark.skipif(
    not RLS_URL, reason="RLS_TEST_DATABASE_URL not set (needs a dedicated Supabase test project)"
)


def _same_db(a: str, b: str) -> bool:
    strip = lambda u: u.split("://", 1)[-1].rstrip("/")
    return strip(a) == strip(b)


@pytest.fixture
async def conn():
    if _same_db(RLS_URL, settings.DATABASE_URL):
        pytest.fail("RLS_TEST_DATABASE_URL points at the app DATABASE_URL — refusing to run.")
    engine = create_async_engine(RLS_URL, poolclass=NullPool)
    async with engine.connect() as c:
        trans = await c.begin()
        if os.environ.get("RLS_APPLY_MIGRATIONS") == "1":
            # Verify not-yet-applied migrations: run them inside this test's
            # transaction (rolled back below, so nothing persists).
            from alembic_helpers import split_sql_statements, sql_file
            await c.execute(text("SET LOCAL lock_timeout = '5s'"))
            for name in (
                "migration_multi_tenancy.sql",
                "migration_multi_tenancy_rls.sql",
                "migration_security_hardening_20261229.sql",
            ):
                for stmt in split_sql_statements(sql_file(name)):
                    await c.exec_driver_sql(stmt)
        has_schools = (await c.execute(text("SELECT to_regclass('public.schools')"))).scalar()
        if not has_schools:
            await trans.rollback()
            await engine.dispose()
            pytest.skip("Test DB lacks the multi-tenancy migration — run `alembic upgrade head` on it.")
        try:
            yield c
        finally:
            await trans.rollback()
    await engine.dispose()


async def _as(conn, user_id) -> None:
    await conn.execute(text("RESET ROLE"))
    await apply_rls_identity(conn, user_id)


async def _as_superuser(conn) -> None:
    await conn.execute(text("RESET ROLE"))


async def _ids(conn, sql: str, **params) -> set[str]:
    return {str(r[0]) for r in (await conn.execute(text(sql), params)).all()}


async def _user(conn, *, role: str, school_id=None, name="t") -> str:
    uid = str(uuid.uuid4())
    await conn.execute(
        text("""
            INSERT INTO auth.users (id, email, aud, role, raw_user_meta_data)
            VALUES (:id, :email, 'authenticated', 'authenticated',
                    jsonb_build_object('full_name', CAST(:name AS text)))
        """),
        {"id": uid, "email": f"rls-{uid}@test.invalid", "name": name},
    )
    # on_auth_user_created creates the profile; set role + school explicitly.
    await conn.execute(
        text("""
            INSERT INTO user_profiles (id, full_name) VALUES (:id, :name)
            ON CONFLICT (id) DO NOTHING
        """),
        {"id": uid, "name": name},
    )
    await conn.execute(
        text("UPDATE user_profiles SET role = CAST(:role AS user_role), school_id = :sid WHERE id = :id"),
        {"id": uid, "role": role, "sid": school_id},
    )
    return uid


async def _school(conn, slug: str) -> str:
    return str((await conn.execute(
        text("INSERT INTO schools (name, slug, status) VALUES (:n, :s, 'active') RETURNING id"),
        {"n": slug.upper(), "s": slug},
    )).scalar())


async def _attempt(conn, *, exam_id: int, student_id=None, child_id=None, school_id=None) -> str:
    return str((await conn.execute(
        text("""
            INSERT INTO attempts (student_id, child_profile_id, exam_id, status, school_id)
            VALUES (:sid, :cid, :eid, 'submitted', :school)
            RETURNING id
        """),
        {"sid": student_id, "cid": child_id, "eid": exam_id, "school": school_id},
    )).scalar())


@pytest.fixture
async def world(conn):
    """Two schools (A, B) with staff + students, and one B2C parent with a child."""
    exam_id = (await conn.execute(text("SELECT id FROM exams ORDER BY id LIMIT 1"))).scalar()
    if exam_id is None:
        pytest.skip("Test DB has no exams seeded")

    suffix = uuid.uuid4().hex[:8]
    a = await _school(conn, f"rls-a-{suffix}")
    b = await _school(conn, f"rls-b-{suffix}")

    w = {"exam_id": exam_id, "school_a": a, "school_b": b}
    w["admin_a"] = await _user(conn, role="teacher")
    w["teacher_b"] = await _user(conn, role="teacher")
    await conn.execute(
        text("INSERT INTO school_members (school_id, user_id, role) VALUES (:a, :ua, 'school_admin'), (:b, :ub, 'teacher')"),
        {"a": a, "ua": w["admin_a"], "b": b, "ub": w["teacher_b"]},
    )
    w["student_a1"] = await _user(conn, role="student", school_id=a)
    w["student_a2"] = await _user(conn, role="student", school_id=a)
    w["student_b1"] = await _user(conn, role="student", school_id=b)
    batch_a = (await conn.execute(
        text("INSERT INTO school_batches (school_id, name, std_class) VALUES (:a, 'A-5', 5) RETURNING id"), {"a": a},
    )).scalar()
    await conn.execute(
        text("INSERT INTO school_batches (school_id, name, std_class) VALUES (:b, 'B-5', 5)"), {"b": b},
    )
    for uid, sid, roll in ((w["student_a1"], a, "1"), (w["student_a2"], a, "2"), (w["student_b1"], b, "1")):
        await conn.execute(
            text("INSERT INTO school_students (user_id, school_id, roll_number, batch_id) VALUES (:u, :s, :r, :bt)"),
            {"u": uid, "s": sid, "r": roll, "bt": batch_a if sid == a else None},
        )

    w["batch_a"] = batch_a
    w["parent"] = await _user(conn, role="parent")
    w["child"] = str((await conn.execute(
        text("INSERT INTO child_profiles (parent_id, name, std_class) VALUES (:p, 'Kid', 5) RETURNING id"),
        {"p": w["parent"]},
    )).scalar())

    w["att_a1"] = await _attempt(conn, exam_id=exam_id, student_id=w["student_a1"])
    w["att_a2"] = await _attempt(conn, exam_id=exam_id, student_id=w["student_a2"])
    w["att_b1"] = await _attempt(conn, exam_id=exam_id, student_id=w["student_b1"])
    w["att_b2c"] = await _attempt(conn, exam_id=exam_id, child_id=w["child"])
    return w


# ── school_id derivation trigger ──────────────────────────────────────────────

async def test_trigger_derives_school_id_from_learner(conn, world):
    rows = dict((await conn.execute(text(
        "SELECT id::text, school_id::text FROM attempts WHERE id = ANY(CAST(:ids AS uuid[]))"
    ), {"ids": [world["att_a1"], world["att_b1"], world["att_b2c"]]})).all())
    assert rows[world["att_a1"]] == world["school_a"]
    assert rows[world["att_b1"]] == world["school_b"]
    assert rows[world["att_b2c"]] is None


async def test_trigger_ignores_spoofed_school_id_on_b2c_attempt(conn, world):
    spoofed = await _attempt(conn, exam_id=world["exam_id"], child_id=world["child"], school_id=world["school_a"])
    sid = (await conn.execute(text("SELECT school_id FROM attempts WHERE id = :i"), {"i": spoofed})).scalar()
    assert sid is None


# ── School A cannot read school B ─────────────────────────────────────────────

async def test_staff_sees_only_own_school_students(conn, world):
    await _as(conn, world["admin_a"])
    visible = await _ids(conn, "SELECT id FROM user_profiles WHERE school_id IS NOT NULL")
    assert visible == {world["student_a1"], world["student_a2"]}


async def test_staff_cannot_read_other_school_attempts(conn, world):
    await _as(conn, world["admin_a"])
    visible = await _ids(conn, "SELECT id FROM attempts")
    assert world["att_a1"] in visible and world["att_a2"] in visible
    assert world["att_b1"] not in visible


async def test_other_school_staff_cannot_read_school_a(conn, world):
    await _as(conn, world["teacher_b"])
    assert await _ids(conn, "SELECT id FROM attempts") == {world["att_b1"]}
    assert await _ids(conn, "SELECT user_id FROM school_students") == {world["student_b1"]}
    assert await _ids(conn, "SELECT id FROM schools") == {world["school_b"]}
    assert await _ids(conn, "SELECT school_id FROM school_batches") == {world["school_b"]}
    assert await _ids(conn, "SELECT user_id FROM school_members") == {world["teacher_b"]}


async def test_staff_cannot_read_other_school_responses(conn, world):
    q = (await conn.execute(text("SELECT id FROM questions WHERE exam_id = :e LIMIT 1"), {"e": world["exam_id"]})).scalar()
    if q is None:
        pytest.skip("No questions on seeded exam")
    await conn.execute(text("""
        INSERT INTO responses (attempt_id, question_id, question_no, selected_option)
        VALUES (:b, :q, 1, 1), (:a, :q, 1, 1)
    """), {"a": world["att_a1"], "b": world["att_b1"], "q": q})
    await _as(conn, world["admin_a"])
    visible = await _ids(conn, "SELECT attempt_id FROM responses")
    assert world["att_b1"] not in visible
    assert world["att_a1"] in visible


# ── School staff cannot read B2C data ─────────────────────────────────────────

async def test_staff_cannot_read_b2c_rows(conn, world):
    await _as(conn, world["admin_a"])
    assert world["att_b2c"] not in await _ids(conn, "SELECT id FROM attempts")
    assert await _ids(conn, "SELECT id FROM child_profiles") == set()
    assert world["parent"] not in await _ids(conn, "SELECT id FROM user_profiles")


# ── B2C parents cannot read school data ───────────────────────────────────────

async def test_b2c_parent_sees_no_school_data(conn, world):
    await _as(conn, world["parent"])
    assert await _ids(conn, "SELECT id FROM schools") == set()
    assert await _ids(conn, "SELECT user_id FROM school_students") == set()
    assert await _ids(conn, "SELECT id FROM school_batches") == set()
    assert await _ids(conn, "SELECT user_id FROM school_members") == set()
    assert await _ids(conn, "SELECT id FROM user_profiles WHERE school_id IS NOT NULL") == set()
    visible_attempts = await _ids(conn, "SELECT id FROM attempts")
    assert not visible_attempts & {world["att_a1"], world["att_a2"], world["att_b1"]}


async def test_b2c_parent_still_sees_own_child(conn, world):
    await _as(conn, world["parent"])
    assert await _ids(conn, "SELECT id FROM child_profiles") == {world["child"]}


# ── Students in a school cannot see each other ────────────────────────────────

async def test_school_student_sees_only_self(conn, world):
    await _as(conn, world["student_a1"])
    assert await _ids(conn, "SELECT id FROM attempts") == {world["att_a1"]}
    assert await _ids(conn, "SELECT id FROM user_profiles") == {world["student_a1"]}
    assert await _ids(conn, "SELECT user_id FROM school_students") == {world["student_a1"]}
    assert await _ids(conn, "SELECT user_id FROM school_members") == set()


async def test_school_student_cannot_write_school_tables(conn, world):
    await _as(conn, world["student_a1"])
    with pytest.raises(Exception):
        await conn.execute(text("UPDATE school_students SET roll_number = 'x' WHERE user_id = :u"),
                           {"u": world["student_a1"]})


async def test_authenticated_user_cannot_escalate_role_or_school_via_rls(conn, world):
    """PostgREST hardening: users cannot UPDATE user_profiles directly."""
    await _as(conn, world["parent"])
    with pytest.raises(Exception):
        await conn.execute(
            text("UPDATE user_profiles SET role = 'super_admin' WHERE id = :u"),
            {"u": world["parent"]},
        )
    await conn.rollback()


# ── School repository queries under RLS (real SQL, real policies) ────────────

async def test_dashboard_queries_run_and_are_rls_bounded(conn, world):
    from app.modules.school.repository import school_repository as repo

    await conn.execute(text("""
        UPDATE attempts SET submitted_at = now(), percentage = 25,
               topic_scores = '[{"topic_id": null, "name_en": "Fractions", "name_mr": "अपूर्णांक",
                                 "correct": 1, "total": 4}]'::jsonb
        WHERE id IN (:a1, :b1)
    """), {"a1": world["att_a1"], "b1": world["att_b1"]})

    await _as(conn, world["admin_a"])
    batches = await repo.list_batches(conn, world["school_a"])
    assert [(b["name"], b["student_count"]) for b in batches] == [("A-5", 2)]

    students = await repo.list_batch_students(conn, world["school_a"], world["batch_a"])
    assert {str(s["user_id"]) for s in students} == {world["student_a1"], world["student_a2"]}

    n, topics = await repo.weak_topics(conn, world["school_a"], batch_id=world["batch_a"])
    # Both submitted school-A attempts count; only one carries topic data.
    assert n == 2 and len(topics) == 1
    assert topics[0]["name"] == "Fractions" and float(topics[0]["accuracy"]) == 25.0

    # Even if the app layer were tricked into querying school B, RLS returns nothing.
    assert await repo.list_batches(conn, world["school_b"]) == []
    assert await repo.weak_topics(conn, world["school_b"]) == (0, [])


# ── Pilot readiness: student list, batch assignments (real SQL under RLS) ────

async def test_student_list_and_assignments_under_rls(conn, world):
    from app.modules.school.repository import school_repository as repo

    exam_id = world["exam_id"]
    # Privileged writes (as the backend does after require_school_staff):
    n = await repo.assign_exam_to_batch(conn, world["school_a"], world["batch_a"], exam_id, world["admin_a"], None)
    assert n == 2
    # Re-assigning is an upsert, not a duplicate.
    assert await repo.assign_exam_to_batch(conn, world["school_a"], world["batch_a"], exam_id, world["admin_a"], None) == 2
    # A submitted attempt AFTER assignment counts as completion.
    await conn.execute(text("""
        INSERT INTO attempts (student_id, exam_id, status, submitted_at, percentage)
        VALUES (:s, :e, 'submitted', now() + interval '1 second', 64)
    """), {"s": world["student_a1"], "e": exam_id})

    await _as(conn, world["admin_a"])
    students = await repo.list_students(conn, world["school_a"])
    assert {str(s["user_id"]) for s in students} == {world["student_a1"], world["student_a2"]}
    rows = await repo.batch_assignments(conn, world["school_a"], world["batch_a"])
    assert [(r["exam_id"], r["assigned"], r["completed"]) for r in rows] == [(exam_id, 2, 1)]
    progress = await repo.assignment_progress(conn, world["school_a"], world["batch_a"], exam_id)
    done = {str(p["user_id"]): p["submitted_at"] is not None for p in progress}
    assert done == {world["student_a1"]: True, world["student_a2"]: False}

    # School B staff see none of it, even when pointed at school A's ids.
    await _as(conn, world["teacher_b"])
    assert await repo.list_students(conn, world["school_a"]) == []
    assert await repo.batch_assignments(conn, world["school_a"], world["batch_a"]) == []

    # The student sees only their own assignment.
    await _as(conn, world["student_a2"])
    mine = await repo.my_assignments(conn, world["school_a"], world["student_a2"])
    assert [(m["exam_id"], m["completed"]) for m in mine] == [(exam_id, False)]
    assert await repo.my_assignments(conn, world["school_a"], world["student_a1"]) == []


async def test_deactivated_student_is_hidden_and_cannot_log_in(conn, world):
    from app.modules.school.repository import school_repository as repo

    await repo.set_student_active(conn, world["school_a"], world["student_a2"], False)
    # Wrong school id is a no-op.
    await repo.set_student_active(conn, world["school_b"], world["student_a1"], False)
    login = await repo.get_student_for_login(conn, world["school_a"], "2")
    assert login["is_active"] is False
    await _as(conn, world["admin_a"])
    active = await repo.list_students(conn, world["school_a"])
    assert {str(s["user_id"]) for s in active} == {world["student_a1"]}
    everyone = await repo.list_students(conn, world["school_a"], include_inactive=True)
    assert len(everyone) == 2
