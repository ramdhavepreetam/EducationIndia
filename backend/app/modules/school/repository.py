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


school_repository = SchoolRepository()
