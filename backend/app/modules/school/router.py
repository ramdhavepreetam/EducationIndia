"""
School module routers (ADR-015).

public_router → /api/schools   (no auth: branding, student login)
router        → /api/school    (school-scoped: tenant must match caller's school)
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.modules.auth.dependencies import UserIdentity, verify_token

from .dependencies import SchoolContext, normalize_slug, require_school_context
from .schemas import SchoolBrandingSchema, SchoolMeSchema
from .service import school_service

public_router = APIRouter(tags=["schools"])
router = APIRouter(tags=["school"])


@public_router.get("/by-slug/{slug}", response_model=SchoolBrandingSchema)
async def get_branding(slug: str, response: Response, db: AsyncSession = Depends(get_db)):
    """Branding fields only. 404 for unknown or inactive schools."""
    response.headers["Cache-Control"] = "public, max-age=300"
    return await school_service.get_branding(db, normalize_slug(slug) or "")


@public_router.get("/my-portal")
async def get_my_portal(
    identity: UserIdentity = Depends(verify_token),
    db: AsyncSession = Depends(get_db),
):
    """Slug of the caller's school portal, or null for B2C users.
    Lets the root site send school users to their own subdomain."""
    return await school_service.get_my_portal(db, identity.id)


@router.get("/me", response_model=SchoolMeSchema)
async def get_my_school(
    ctx: SchoolContext = Depends(require_school_context()),
    db: AsyncSession = Depends(get_db),
):
    return await school_service.get_me(db, ctx)
