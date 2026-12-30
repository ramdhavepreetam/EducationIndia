from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.config import settings

# ── Engine ────────────────────────────────────────────────────────────────────
# pool_pre_ping=True: test connection before using from pool (handles Supabase
# idle connection drops on free tier)
engine = create_async_engine(
    settings.DATABASE_URL,
    echo=settings.DEBUG,
    pool_pre_ping=True,
    pool_size=5,
    max_overflow=10,
    pool_recycle=1800,
    pool_timeout=30,
)

# ── Session factory ───────────────────────────────────────────────────────────
AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False,
)


# ── Declarative base ─────────────────────────────────────────────────────────
# All SQLAlchemy models inherit from this.
# Column names MUST match the Supabase schema exactly (see CLAUDE.md).
class Base(DeclarativeBase):
    pass


# ── FastAPI dependency ────────────────────────────────────────────────────────
async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """
    Yields a database session per request, rolls back on error,
    and always closes the session afterward.

    Usage in a router:
        @router.get("/")
        async def handler(db: AsyncSession = Depends(get_db)):
            ...
    """
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


# ── RLS-enforced sessions (ADR-015) ───────────────────────────────────────────
# The backend normally connects as `postgres`, which bypasses RLS. For
# school-scoped requests we drop to the Supabase `authenticated` role for the
# current transaction and publish the caller's id the same way PostgREST does,
# so auth.uid() — and therefore every RLS policy — applies to our queries too.
async def apply_rls_identity(session: AsyncSession, user_id) -> None:
    """Make the rest of this transaction run as `user_id` under RLS.

    Uses transaction-local settings only (SET LOCAL / set_config(..., true)),
    so nothing leaks to the next request that reuses the pooled connection.
    """
    import json

    from sqlalchemy import text

    claims = json.dumps({"sub": str(user_id), "role": "authenticated"})
    await session.execute(
        text(
            "SELECT set_config('request.jwt.claims', :claims, true), "
            "set_config('request.jwt.claim.sub', :sub, true)"
        ),
        {"claims": claims, "sub": str(user_id)},
    )
    await session.execute(text("SET LOCAL ROLE authenticated"))
