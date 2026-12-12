import os
import re
from contextlib import asynccontextmanager

import httpx
from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from app.config import settings
from app.database import engine
from app.modules.auth.dependencies import set_jwks_keys
from app.modules.school.dependencies import tenant_guard
from app.shared.exceptions import (
    ScholarPathException,
    generic_exception_handler,
    scholarpath_exception_handler,
)

# Global rate limiter instance — imported by routers that need it.
# Keyed by client IP address. Uses in-memory store (suitable for single-process Render deploy).
limiter = Limiter(key_func=get_remote_address)

# ── Lifespan ──────────────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Fetch Supabase JWKS on startup so verify_token can validate ES256 tokens.
    # New Supabase projects sign user JWTs with ES256 (elliptic curve), not HS256.
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(
                f"{settings.SUPABASE_URL}/auth/v1/.well-known/jwks.json"
            )
            keys = resp.json().get("keys", [])
            set_jwks_keys(keys)
            print(f"[startup] Loaded {len(keys)} Supabase JWKS key(s)")
    except Exception as e:
        print(f"[startup] WARNING: Could not fetch JWKS: {e} — ES256 tokens will fail")

    yield

    # shutdown — release all pooled DB connections
    await engine.dispose()


# ── App ───────────────────────────────────────────────────────────────────────

app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="MSCE Scholarship Exam Preparation Portal — multilingual (EN + MR)",
    lifespan=lifespan,
    # ADR-015: on a school portal, the caller must belong to that school.
    dependencies=[Depends(tenant_guard)],
    # Disable default /docs in production
    docs_url="/docs" if settings.DEBUG else None,
    redoc_url="/redoc" if settings.DEBUG else None,
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)


# ── CORS ──────────────────────────────────────────────────────────────────────
# In production, replace with the deployed Firebase Hosting frontend URL.

_origins = [settings.FRONTEND_URL]
if settings.DEBUG:
    _origins.extend([
        "http://localhost:5173",   # Vite dev server (default)
        "http://localhost:5174",   # Vite dev server (fallback port)
        "http://localhost:3000",   # alternative dev port
    ])

# ADR-015: school portals live on {slug}.{TENANT_ROOT_DOMAIN}.
_origin_regex = (
    r"https://([a-z0-9-]+\.)?" + re.escape(settings.TENANT_ROOT_DOMAIN.strip(".").lower())
    if settings.TENANT_ROOT_DOMAIN
    else None
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins,
    allow_origin_regex=_origin_regex,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Exception handlers ────────────────────────────────────────────────────────

app.add_exception_handler(ScholarPathException, scholarpath_exception_handler)
app.add_exception_handler(Exception, generic_exception_handler)


# ── Health check ──────────────────────────────────────────────────────────────

@app.get("/health", tags=["health"])
async def health():
    return {"status": "ok", "version": settings.APP_VERSION}


# ── Module routers ───────────────────────────────────────────────────────────
# Follow ADR-002: each module registers its own router here — one line per module.
# (auth is a dependency-only module — Supabase handles login, so it has no router.)
from app.modules.user.router import router as user_router
from app.modules.user.parent_router import router as parent_router
from app.modules.user.child_router import router as child_router
from app.modules.catalog.router import router as catalog_router
from app.modules.question.router import router as question_router, admin_router as question_admin_router
from app.modules.attempt.router import router as attempt_router
from app.modules.analysis.router import router as analysis_router
from app.modules.media.router import router as media_router
from app.modules.admin.router import router as admin_router
from app.modules.payment.router import router as payment_router
from app.modules.teacher.router import router as teacher_router
from app.modules.school.router import router as school_router, public_router as school_public_router

app.include_router(user_router,            prefix="/api/users",           tags=["users"])
app.include_router(parent_router,          prefix="/api/parent",          tags=["parent"])
app.include_router(child_router)
app.include_router(catalog_router,         prefix="/api/catalog",         tags=["catalog"])
app.include_router(question_router,        prefix="/api/questions",       tags=["questions"])
app.include_router(question_admin_router,  prefix="/api/admin/questions", tags=["admin-questions"])
app.include_router(attempt_router,         prefix="/api/attempts",        tags=["attempts"])
app.include_router(analysis_router,        prefix="/api/analysis",        tags=["analysis"])
app.include_router(media_router,           prefix="/api/media",           tags=["media"])
app.include_router(admin_router,           prefix="/api/admin",           tags=["admin"])
app.include_router(payment_router,         prefix="/api/payment",         tags=["payment"])
app.include_router(teacher_router,         prefix="/api/teacher",         tags=["teacher"])
app.include_router(school_public_router,   prefix="/api/schools",         tags=["schools"])
app.include_router(school_router,          prefix="/api/school",          tags=["school"])

# ── Static file serving (local media provider) ────────────────────────────────
# In production with Cloudinary, this mount is still harmless (empty dir).
_uploads_dir = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "uploads")
)
os.makedirs(_uploads_dir, exist_ok=True)
app.mount("/static", StaticFiles(directory=_uploads_dir), name="static")
