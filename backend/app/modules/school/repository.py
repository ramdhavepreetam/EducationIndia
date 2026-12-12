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


school_repository = SchoolRepository()
