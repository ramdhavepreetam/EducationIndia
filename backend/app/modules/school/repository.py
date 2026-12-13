"""
School module repository — all SQL for schools, members, batches and school
students lives here (ADR-002: no queries in services or routers).

Cross-module tables (user_profiles, attempts, exams, topics) are read via
text() only — no model imports across module boundaries.

Every school-scoped query filters on school_id explicitly, even when the
session is RLS-enforced (get_tenant_db): defence in depth.
"""
from __future__ import annotations

from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


class SchoolRepository:
    # ── Tenant / branding ────────────────────────────────────────────────────

    async def get_branding_by_slug(self, db: AsyncSession, slug: str) -> dict | None:
        row = (await db.execute(
            text("""
                SELECT name, slug, logo_url, primary_color, secondary_color
                FROM schools
                WHERE slug = :slug AND status <> 'inactive'
            """),
            {"slug": slug},
        )).mappings().one_or_none()
        return dict(row) if row else None

    async def get_school_by_slug(self, db: AsyncSession, slug: str) -> dict | None:
        row = (await db.execute(
            text("SELECT id, name, slug, status, pilot_start, pilot_end FROM schools WHERE slug = :slug"),
            {"slug": slug},
        )).mappings().one_or_none()
        return dict(row) if row else None

    async def get_membership(self, db: AsyncSession, user_id: UUID) -> dict | None:
        """Staff membership first, then student enrolment. One school per user."""
        row = (await db.execute(
            text("""
                SELECT s.id AS school_id, s.slug, s.status, m.role AS member_role
                FROM school_members m JOIN schools s ON s.id = m.school_id
                WHERE m.user_id = :uid
                UNION ALL
                SELECT s.id, s.slug, s.status, 'student'
                FROM school_students ss JOIN schools s ON s.id = ss.school_id
                WHERE ss.user_id = :uid
                LIMIT 1
            """),
            {"uid": str(user_id)},
        )).mappings().one_or_none()
        return dict(row) if row else None

    async def get_school_summary(self, db: AsyncSession, school_id: UUID) -> dict | None:
        row = (await db.execute(
            text("""
                SELECT id, name, slug, logo_url, primary_color, secondary_color,
                       status, pilot_start, pilot_end
                FROM schools WHERE id = :sid
            """),
            {"sid": str(school_id)},
        )).mappings().one_or_none()
        return dict(row) if row else None

    # ── Onboarding (writes run on the privileged session, after
    #    require_school_admin has verified the caller) ─────────────────────────

    async def get_existing_rolls(self, db: AsyncSession, school_id: UUID, rolls: list[str]) -> set[str]:
        if not rolls:
            return set()
        rows = (await db.execute(
            text("""
                SELECT roll_number FROM school_students
                WHERE school_id = :sid AND roll_number = ANY(:rolls)
            """),
            {"sid": str(school_id), "rolls": rolls},
        )).all()
        return {r[0] for r in rows}

    async def get_batches_by_name(self, db: AsyncSession, school_id: UUID) -> dict[str, dict]:
        rows = (await db.execute(
            text("SELECT id, name, std_class FROM school_batches WHERE school_id = :sid"),
            {"sid": str(school_id)},
        )).mappings().all()
        return {r["name"].lower(): dict(r) for r in rows}

    async def create_batch(self, db: AsyncSession, school_id: UUID, name: str, std_class: int) -> int:
        row = (await db.execute(
            text("""
                INSERT INTO school_batches (school_id, name, std_class)
                VALUES (:sid, :name, :std)
                ON CONFLICT (school_id, name) DO UPDATE SET name = EXCLUDED.name
                RETURNING id
            """),
            {"sid": str(school_id), "name": name, "std": std_class},
        )).scalar_one()
        return int(row)

    async def enrol_student(
        self, db: AsyncSession, *, user_id: UUID, school_id: UUID, batch_id: int,
        roll_number: str, full_name: str, std_class: int, parent_phone: str | None,
    ) -> None:
        # The on_auth_user_created trigger already created the profile row.
        await db.execute(
            text("""
                UPDATE user_profiles
                SET full_name = :name, role = 'student', school_id = :sid,
                    std_class = :std, is_onboarded = true, auth_provider = 'school_pin'
                WHERE id = :uid
            """),
            {"uid": str(user_id), "name": full_name, "sid": str(school_id), "std": std_class},
        )
        await db.execute(
            text("""
                INSERT INTO school_students (user_id, school_id, batch_id, roll_number, parent_phone)
                VALUES (:uid, :sid, :bid, :roll, :phone)
            """),
            {"uid": str(user_id), "sid": str(school_id), "bid": batch_id,
             "roll": roll_number, "phone": parent_phone},
        )

    async def get_school_student(self, db: AsyncSession, school_id: UUID, user_id: UUID) -> dict | None:
        row = (await db.execute(
            text("""
                SELECT ss.user_id, ss.roll_number, up.full_name
                FROM school_students ss JOIN user_profiles up ON up.id = ss.user_id
                WHERE ss.school_id = :sid AND ss.user_id = :uid
            """),
            {"sid": str(school_id), "uid": str(user_id)},
        )).mappings().one_or_none()
        return dict(row) if row else None

    # ── Student login lockout ────────────────────────────────────────────────

    async def get_student_for_login(self, db: AsyncSession, school_id: UUID, roll_number: str) -> dict | None:
        row = (await db.execute(
            text("""
                SELECT ss.user_id, ss.roll_number, ss.failed_logins,
                       (ss.locked_until IS NOT NULL AND ss.locked_until > now()) AS is_locked,
                       up.is_active
                FROM school_students ss JOIN user_profiles up ON up.id = ss.user_id
                WHERE ss.school_id = :sid AND ss.roll_number = :roll
            """),
            {"sid": str(school_id), "roll": roll_number},
        )).mappings().one_or_none()
        return dict(row) if row else None

    async def record_login_failure(
        self, db: AsyncSession, user_id: UUID, max_failures: int, lock_minutes: int,
    ) -> bool:
        """Increment failures; lock (and reset the counter) at the limit. Returns locked."""
        locked = (await db.execute(
            text("""
                UPDATE school_students
                SET failed_logins = CASE WHEN failed_logins + 1 >= :max THEN 0 ELSE failed_logins + 1 END,
                    locked_until  = CASE WHEN failed_logins + 1 >= :max
                                         THEN now() + make_interval(mins => :mins)
                                         ELSE locked_until END
                WHERE user_id = :uid
                RETURNING locked_until IS NOT NULL AND locked_until > now()
            """),
            {"uid": str(user_id), "max": max_failures, "mins": lock_minutes},
        )).scalar()
        return bool(locked)

    async def reset_login_state(self, db: AsyncSession, user_id: UUID) -> None:
        await db.execute(
            text("UPDATE school_students SET failed_logins = 0, locked_until = NULL WHERE user_id = :uid"),
            {"uid": str(user_id)},
        )

    # ── Teacher dashboard (read on the RLS-enforced session) ─────────────────

    async def list_batches(self, db: AsyncSession, school_id: UUID) -> list[dict]:
        rows = (await db.execute(
            text("""
                SELECT b.id, b.name, b.std_class, COUNT(ss.user_id) AS student_count
                FROM school_batches b
                LEFT JOIN school_students ss ON ss.batch_id = b.id AND ss.school_id = b.school_id
                WHERE b.school_id = :sid
                GROUP BY b.id, b.name, b.std_class
                ORDER BY b.std_class, b.name
            """),
            {"sid": str(school_id)},
        )).mappings().all()
        return [dict(r) for r in rows]

    async def get_batch(self, db: AsyncSession, school_id: UUID, batch_id: int) -> dict | None:
        row = (await db.execute(
            text("SELECT id, name, std_class FROM school_batches WHERE id = :bid AND school_id = :sid"),
            {"bid": batch_id, "sid": str(school_id)},
        )).mappings().one_or_none()
        return dict(row) if row else None

    async def list_batch_students(self, db: AsyncSession, school_id: UUID, batch_id: int) -> list[dict]:
        rows = (await db.execute(
            text("""
                SELECT ss.user_id, up.full_name, ss.roll_number,
                       COUNT(a.id)          AS tests_taken,
                       AVG(a.percentage)    AS avg_percentage,
                       MAX(a.submitted_at)  AS last_attempt_at
                FROM school_students ss
                JOIN user_profiles up ON up.id = ss.user_id
                LEFT JOIN attempts a
                       ON a.student_id = ss.user_id
                      AND a.school_id  = ss.school_id
                      AND a.status     = 'submitted'
                WHERE ss.school_id = :sid AND ss.batch_id = :bid
                GROUP BY ss.user_id, up.full_name, ss.roll_number
                ORDER BY length(ss.roll_number), ss.roll_number
            """),
            {"sid": str(school_id), "bid": batch_id},
        )).mappings().all()
        return [dict(r) for r in rows]

    async def weak_topics(
        self, db: AsyncSession, school_id: UUID, *,
        student_id: UUID | None = None, batch_id: int | None = None,
        since=None, until=None, max_attempts: int | None = None,
        min_questions: int = 3, limit: int = 10,
    ) -> tuple[int, list[dict]]:
        """Lowest-accuracy topics across submitted attempts, from the per-attempt
        topic_scores computed once at submit (ADR-006). Returns (attempts, topics)."""
        where = ["a.school_id = :sid", "a.status = 'submitted'", "jsonb_typeof(a.topic_scores) = 'array'"]
        params: dict = {"sid": str(school_id), "min_q": min_questions, "lim": limit}
        if student_id is not None:
            where.append("a.student_id = :uid"); params["uid"] = str(student_id)
        if batch_id is not None:
            where.append("""a.student_id IN (SELECT user_id FROM school_students
                                             WHERE school_id = :sid AND batch_id = :bid)""")
            params["bid"] = batch_id
        if since is not None:
            where.append("a.submitted_at >= :since"); params["since"] = since
        if until is not None:
            where.append("a.submitted_at < :until"); params["until"] = until
        limit_sql = ""
        if max_attempts:
            limit_sql = "LIMIT :max_att"; params["max_att"] = max_attempts

        recent_sql = f"""
            SELECT a.id, a.topic_scores FROM attempts a
            WHERE {' AND '.join(where)}
            ORDER BY a.submitted_at DESC {limit_sql}
        """
        count = (await db.execute(
            text(f"SELECT COUNT(*) FROM ({recent_sql}) r"), params,
        )).scalar() or 0
        if not count:
            return 0, []
        rows = (await db.execute(
            text(f"""
                WITH recent AS ({recent_sql}),
                topic_rows AS (
                    SELECT NULLIF(t->>'topic_id', '')::int              AS topic_id,
                           COALESCE(t->>'name_en', t->>'name', 'Topic')  AS name,
                           t->>'name_mr'                                 AS name_mr,
                           COALESCE((t->>'correct')::int, 0)             AS correct,
                           COALESCE((t->>'total')::int, 0)               AS total
                    FROM recent, jsonb_array_elements(recent.topic_scores) t
                )
                SELECT topic_id, MAX(name) AS name, MAX(name_mr) AS name_mr,
                       SUM(correct) AS correct, SUM(total) AS total,
                       ROUND(100.0 * SUM(correct) / NULLIF(SUM(total), 0), 1) AS accuracy
                FROM topic_rows
                GROUP BY topic_id, CASE WHEN topic_id IS NULL THEN name END
                HAVING SUM(total) >= :min_q
                ORDER BY accuracy ASC, SUM(total) DESC
                LIMIT :lim
            """),
            params,
        )).mappings().all()
        return int(count), [dict(r) for r in rows]

    async def weekly_student_stats(
        self, db: AsyncSession, school_id: UUID, batch_id: int, prev_start, week_start, week_end,
    ) -> list[dict]:
        rows = (await db.execute(
            text("""
                SELECT ss.user_id, up.full_name, ss.roll_number,
                       COUNT(a.id)        FILTER (WHERE a.submitted_at >= :ws) AS tests_this_week,
                       AVG(a.percentage)  FILTER (WHERE a.submitted_at >= :ws) AS avg_this_week,
                       COUNT(a.id)        FILTER (WHERE a.submitted_at <  :ws) AS tests_last_week,
                       AVG(a.percentage)  FILTER (WHERE a.submitted_at <  :ws) AS avg_last_week
                FROM school_students ss
                JOIN user_profiles up ON up.id = ss.user_id
                LEFT JOIN attempts a
                       ON a.student_id = ss.user_id
                      AND a.school_id  = ss.school_id
                      AND a.status     = 'submitted'
                      AND a.submitted_at >= :ps AND a.submitted_at < :we
                WHERE ss.school_id = :sid AND ss.batch_id = :bid
                GROUP BY ss.user_id, up.full_name, ss.roll_number
                ORDER BY length(ss.roll_number), ss.roll_number
            """),
            {"sid": str(school_id), "bid": batch_id, "ps": prev_start, "ws": week_start, "we": week_end},
        )).mappings().all()
        return [dict(r) for r in rows]

    # ── Student management ───────────────────────────────────────────────────

    async def list_students(
        self, db: AsyncSession, school_id: UUID, *,
        batch_id: int | None = None, search: str | None = None, include_inactive: bool = False,
    ) -> list[dict]:
        where = ["ss.school_id = :sid"]
        params: dict = {"sid": str(school_id)}
        if batch_id is not None:
            where.append("ss.batch_id = :bid"); params["bid"] = batch_id
        if not include_inactive:
            where.append("up.is_active = true")
        if search:
            where.append("(up.full_name ILIKE :q OR ss.roll_number ILIKE :q)"); params["q"] = f"%{search.strip()}%"
        rows = (await db.execute(
            text(f"""
                SELECT ss.user_id, up.full_name, ss.roll_number, up.std_class, up.is_active,
                       ss.batch_id, b.name AS batch_name, ss.parent_phone,
                       (ss.locked_until IS NOT NULL AND ss.locked_until > now()) AS is_locked,
                       COUNT(a.id)         AS tests_taken,
                       AVG(a.percentage)   AS avg_percentage,
                       MAX(a.submitted_at) AS last_attempt_at
                FROM school_students ss
                JOIN user_profiles up ON up.id = ss.user_id
                LEFT JOIN school_batches b ON b.id = ss.batch_id
                LEFT JOIN attempts a
                       ON a.student_id = ss.user_id AND a.school_id = ss.school_id AND a.status = 'submitted'
                WHERE {' AND '.join(where)}
                GROUP BY ss.user_id, up.full_name, ss.roll_number, up.std_class, up.is_active,
                         ss.batch_id, b.name, ss.parent_phone, ss.locked_until
                ORDER BY b.name NULLS LAST, length(ss.roll_number), ss.roll_number
            """),
            params,
        )).mappings().all()
        return [dict(r) for r in rows]

    async def get_student_detail(self, db: AsyncSession, school_id: UUID, user_id: UUID) -> dict | None:
        row = (await db.execute(
            text("""
                SELECT ss.user_id, up.full_name, ss.roll_number, up.std_class, up.is_active,
                       ss.batch_id, b.name AS batch_name, ss.parent_phone
                FROM school_students ss
                JOIN user_profiles up ON up.id = ss.user_id
                LEFT JOIN school_batches b ON b.id = ss.batch_id
                WHERE ss.school_id = :sid AND ss.user_id = :uid
            """),
            {"sid": str(school_id), "uid": str(user_id)},
        )).mappings().one_or_none()
        return dict(row) if row else None

    async def update_student(
        self, db: AsyncSession, school_id: UUID, user_id: UUID, *,
        full_name: str | None = None, std_class: int | None = None,
        batch_id: int | None = None, parent_phone: str | None = None, set_phone: bool = False,
    ) -> None:
        profile_sets, params = [], {"sid": str(school_id), "uid": str(user_id)}
        if full_name is not None:
            profile_sets.append("full_name = :name"); params["name"] = full_name
        if std_class is not None:
            profile_sets.append("std_class = :std"); params["std"] = std_class
        if profile_sets:
            await db.execute(
                text(f"UPDATE user_profiles SET {', '.join(profile_sets)} WHERE id = :uid AND school_id = :sid"),
                params,
            )
        ss_sets = []
        if batch_id is not None:
            ss_sets.append("batch_id = :bid"); params["bid"] = batch_id
        if set_phone:
            ss_sets.append("parent_phone = :phone"); params["phone"] = parent_phone
        if ss_sets:
            await db.execute(
                text(f"UPDATE school_students SET {', '.join(ss_sets)} WHERE user_id = :uid AND school_id = :sid"),
                params,
            )

    async def set_student_active(self, db: AsyncSession, school_id: UUID, user_id: UUID, active: bool) -> None:
        await db.execute(
            text("UPDATE user_profiles SET is_active = :a WHERE id = :uid AND school_id = :sid"),
            {"a": active, "uid": str(user_id), "sid": str(school_id)},
        )

    # ── Staff management (privileged session: reads auth.users) ──────────────

    async def list_members(self, db: AsyncSession, school_id: UUID) -> list[dict]:
        rows = (await db.execute(
            text("""
                SELECT m.user_id, up.full_name, au.email, m.role, m.created_at
                FROM school_members m
                JOIN user_profiles up ON up.id = m.user_id
                LEFT JOIN auth.users au ON au.id = m.user_id
                WHERE m.school_id = :sid
                ORDER BY m.role, up.full_name
            """),
            {"sid": str(school_id)},
        )).mappings().all()
        return [dict(r) for r in rows]

    async def find_user_by_email(self, db: AsyncSession, email: str) -> dict | None:
        row = (await db.execute(
            text("""
                SELECT u.id, up.role::text AS role, up.school_id,
                       (SELECT school_id FROM school_members WHERE user_id = u.id) AS member_school_id
                FROM auth.users u LEFT JOIN user_profiles up ON up.id = u.id
                WHERE lower(u.email) = lower(:e)
            """),
            {"e": email.strip()},
        )).mappings().one_or_none()
        return dict(row) if row else None

    async def add_member(self, db: AsyncSession, school_id: UUID, user_id: UUID, full_name: str, role: str) -> None:
        await db.execute(
            text("INSERT INTO user_profiles (id, full_name) VALUES (:uid, :n) ON CONFLICT (id) DO NOTHING"),
            {"uid": str(user_id), "n": full_name},
        )
        await db.execute(
            text("UPDATE user_profiles SET role = 'teacher', full_name = :n, is_onboarded = true WHERE id = :uid"),
            {"uid": str(user_id), "n": full_name},
        )
        await db.execute(
            text("INSERT INTO school_members (school_id, user_id, role) VALUES (:sid, :uid, :r)"),
            {"sid": str(school_id), "uid": str(user_id), "r": role},
        )

    async def remove_teacher(self, db: AsyncSession, school_id: UUID, user_id: UUID) -> bool:
        removed = (await db.execute(
            text("""
                DELETE FROM school_members
                WHERE school_id = :sid AND user_id = :uid AND role = 'teacher'
                RETURNING user_id
            """),
            {"sid": str(school_id), "uid": str(user_id)},
        )).first()
        return removed is not None

    # ── Exams + batch assignments ────────────────────────────────────────────

    async def list_active_exams(self, db: AsyncSession, std_class: int | None = None) -> list[dict]:
        """Public catalog data — call on the privileged session (RLS hides
        exams whose event is inactive, which the catalog still serves)."""
        params: dict = {}
        cls = ""
        if std_class is not None:
            cls = "AND ev.std_class = :std"; params["std"] = std_class
        rows = (await db.execute(
            text(f"""
                SELECT e.id, e.paper_code, e.title_en, e.title_mr, ev.std_class, ev.year
                FROM exams e JOIN exam_events ev ON ev.id = e.event_id
                WHERE e.is_active = true {cls}
                ORDER BY ev.std_class, ev.year DESC, e.paper_code, e.id
            """),
            params,
        )).mappings().all()
        return [dict(r) for r in rows]

    async def assign_exam_to_batch(
        self, db: AsyncSession, school_id: UUID, batch_id: int, exam_id: int, teacher_id: UUID, due_at,
    ) -> int:
        """One exam_assignments row per active student in the batch. Re-assigning
        refreshes the due date and restarts completion tracking (valid_from)."""
        rows = (await db.execute(
            text("""
                INSERT INTO exam_assignments
                    (exam_id, student_id, assigned_by, assignment_type, max_attempts,
                     valid_from, valid_until, is_active)
                SELECT :eid, ss.user_id, :tid, 'assigned', 10, now(), :due, true
                FROM school_students ss JOIN user_profiles up ON up.id = ss.user_id
                WHERE ss.school_id = :sid AND ss.batch_id = :bid AND up.is_active = true
                ON CONFLICT (exam_id, student_id) DO UPDATE
                    SET assigned_by = EXCLUDED.assigned_by,
                        assignment_type = 'assigned',
                        valid_from = now(),
                        valid_until = EXCLUDED.valid_until,
                        is_active = true
                RETURNING student_id
            """),
            {"eid": exam_id, "tid": str(teacher_id), "due": due_at, "sid": str(school_id), "bid": batch_id},
        )).all()
        return len(rows)

    async def unassign_exam_from_batch(self, db: AsyncSession, school_id: UUID, batch_id: int, exam_id: int) -> int:
        rows = (await db.execute(
            text("""
                UPDATE exam_assignments ea SET is_active = false
                FROM school_students ss
                WHERE ea.student_id = ss.user_id AND ss.school_id = :sid AND ss.batch_id = :bid
                  AND ea.school_id = :sid AND ea.exam_id = :eid AND ea.assigned_by IS NOT NULL
                RETURNING ea.id
            """),
            {"sid": str(school_id), "bid": batch_id, "eid": exam_id},
        )).all()
        return len(rows)

    async def batch_assignments(self, db: AsyncSession, school_id: UUID, batch_id: int) -> list[dict]:
        rows = (await db.execute(
            text("""
                SELECT ea.exam_id,
                       MAX(ea.valid_until)                        AS due_at,
                       MIN(COALESCE(ea.valid_from, ea.created_at)) AS assigned_at,
                       COUNT(*)                                   AS assigned,
                       COUNT(*) FILTER (WHERE EXISTS (
                           SELECT 1 FROM attempts a
                           WHERE a.student_id = ea.student_id AND a.exam_id = ea.exam_id
                             AND a.status = 'submitted'
                             AND a.submitted_at >= COALESCE(ea.valid_from, ea.created_at)
                       ))                                         AS completed
                FROM exam_assignments ea
                JOIN school_students ss ON ss.user_id = ea.student_id AND ss.school_id = ea.school_id
                WHERE ea.school_id = :sid AND ss.batch_id = :bid
                  AND ea.assigned_by IS NOT NULL AND ea.is_active = true
                GROUP BY ea.exam_id
                ORDER BY MAX(ea.valid_until) NULLS LAST, ea.exam_id
            """),
            {"sid": str(school_id), "bid": batch_id},
        )).mappings().all()
        return [dict(r) for r in rows]

    async def assignment_progress(self, db: AsyncSession, school_id: UUID, batch_id: int, exam_id: int) -> list[dict]:
        rows = (await db.execute(
            text("""
                SELECT ss.user_id, up.full_name, ss.roll_number,
                       MAX(a.percentage)   AS best_percentage,
                       MAX(a.submitted_at) AS submitted_at
                FROM exam_assignments ea
                JOIN school_students ss ON ss.user_id = ea.student_id AND ss.school_id = ea.school_id
                JOIN user_profiles up ON up.id = ss.user_id
                LEFT JOIN attempts a
                       ON a.student_id = ea.student_id AND a.exam_id = ea.exam_id AND a.status = 'submitted'
                      AND a.submitted_at >= COALESCE(ea.valid_from, ea.created_at)
                WHERE ea.school_id = :sid AND ss.batch_id = :bid AND ea.exam_id = :eid
                  AND ea.assigned_by IS NOT NULL AND ea.is_active = true
                GROUP BY ss.user_id, up.full_name, ss.roll_number
                ORDER BY (MAX(a.submitted_at) IS NOT NULL), length(ss.roll_number), ss.roll_number
            """),
            {"sid": str(school_id), "bid": batch_id, "eid": exam_id},
        )).mappings().all()
        return [dict(r) for r in rows]

    async def my_assignments(self, db: AsyncSession, school_id: UUID, student_id: UUID) -> list[dict]:
        rows = (await db.execute(
            text("""
                SELECT ea.exam_id, ea.valid_until AS due_at,
                       COALESCE(ea.valid_from, ea.created_at) AS assigned_at,
                       EXISTS (
                           SELECT 1 FROM attempts a
                           WHERE a.student_id = ea.student_id AND a.exam_id = ea.exam_id
                             AND a.status = 'submitted'
                             AND a.submitted_at >= COALESCE(ea.valid_from, ea.created_at)
                       ) AS completed
                FROM exam_assignments ea
                WHERE ea.school_id = :sid AND ea.student_id = :uid
                  AND ea.assigned_by IS NOT NULL AND ea.is_active = true
                ORDER BY completed, ea.valid_until NULLS LAST
            """),
            {"sid": str(school_id), "uid": str(student_id)},
        )).mappings().all()
        return [dict(r) for r in rows]

    async def get_exams_by_ids(self, db: AsyncSession, exam_ids: list[int]) -> dict[int, dict]:
        if not exam_ids:
            return {}
        rows = (await db.execute(
            text("""
                SELECT e.id, e.paper_code, e.title_en, e.title_mr, e.is_active
                FROM exams e WHERE e.id = ANY(:ids)
            """),
            {"ids": exam_ids},
        )).mappings().all()
        return {r["id"]: dict(r) for r in rows}


school_repository = SchoolRepository()
