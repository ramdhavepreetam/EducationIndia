"""School module service — business logic for tenants, onboarding, reports."""
from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.shared.exceptions import NotFound

from .dependencies import SchoolContext
from .repository import school_repository


class SchoolService:
    async def get_branding(self, db: AsyncSession, slug: str) -> dict:
        branding = await school_repository.get_branding_by_slug(db, slug) if slug else None
        if branding is None:
            raise NotFound("School not found")
        return branding

    async def get_my_portal(self, db: AsyncSession, user_id) -> dict:
        membership = await school_repository.get_membership(db, user_id)
        if membership is None or membership["status"] == "inactive":
            return {"slug": None}
        return {"slug": membership["slug"]}

    async def get_me(self, db: AsyncSession, ctx: SchoolContext) -> dict:
        school = await school_repository.get_school_summary(db, ctx.school_id)
        if school is None:
            raise NotFound("School not found")
        return {
            "school_id": school["id"],
            "name": school["name"],
            "slug": school["slug"],
            "status": school["status"],
            "pilot_start": school["pilot_start"],
            "pilot_end": school["pilot_end"],
            "member_role": ctx.member_role,
        }


school_service = SchoolService()
