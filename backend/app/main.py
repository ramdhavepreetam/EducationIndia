import logging
import os
import re
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from sqlalchemy import text

from app.config import settings
from app.database import AsyncSessionLocal, engine
from app.modules.auth.dependencies import has_jwks_keys, refresh_jwks_keys, set_jwks_keys
from app.modules.school.dependencies import tenant_guard
from app.shared.exceptions import (
    ScholarPathException,
    generic_exception_handler,
    scholarpath_exception_handler,
)
from app.shared.rate_limit import limiter

logging.basicConfig(
    level=logging.DEBUG if settings.DEBUG else logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger("scholarpath")

# ── Lifespan ──────────────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Fetch Supabase JWKS on startup so verify_token can validate ES256 tokens.
    # If startup fetch fails transiently, verify_token also refreshes lazily.
    keys = await refresh_jwks_keys(force=True)
    if keys:
        logger.info("Loaded %d Supabase JWKS key(s)", len(keys))
    else:
        logger.warning("Could not fetch JWKS at startup — will retry lazily on ES256 request")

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


# ── Request ID, latency logging & security headers middleware ─────────────────

@app.middleware("http")
async def security_and_logging_middleware(request: Request, call_next):
    request_id = request.headers.get("x-request-id") or uuid.uuid4().hex[:12]
    request.state.request_id = request_id
    start = time.monotonic()

    response = await call_next(request)

    duration_ms = round((time.monotonic() - start) * 1000, 1)
    response.headers["X-Request-ID"] = request_id
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")

    if not request.url.path.startswith("/static"):
        logger.info(
            "method=%s path=%s status=%d duration_ms=%.1f request_id=%s",
            request.method,
            request.url.path,
            response.status_code,
            duration_ms,
            request_id,
        )
    return response


# ── Exception handlers ────────────────────────────────────────────────────────

app.add_exception_handler(ScholarPathException, scholarpath_exception_handler)
app.add_exception_handler(Exception, generic_exception_handler)


# ── Health check ──────────────────────────────────────────────────────────────

@app.get("/health", tags=["health"])
async def health():
    db_ok = False
    try:
        async with AsyncSessionLocal() as session:
            await session.execute(text("SELECT 1"))
        db_ok = True
    except Exception as exc:
        logger.error("Health check DB ping failed: %s", exc)

    jwks_loaded = has_jwks_keys()
    payload = {
        "status": "ok" if db_ok else "degraded",
        "version": settings.APP_VERSION,
        "db": "ok" if db_ok else "error",
        "jwks_loaded": jwks_loaded,
    }
    if not db_ok:
        return JSONResponse(status_code=503, content=payload)
    return payload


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
