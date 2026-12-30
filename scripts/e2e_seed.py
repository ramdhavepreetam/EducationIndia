#!/usr/bin/env python3
"""
Deterministic, idempotent E2E test-database seed & reset script (Option A).

Targets a DEDICATED test Supabase project (never production) and creates or
resets the deterministic accounts, school tenant, batch, and student PIN used
by the Playwright E2E suite:

  - Parent:          e2e-parent@test.scholarpath.local  (+ active child "E2E Aarav", Std 5)
  - Direct Student:  e2e-student@test.scholarpath.local (Std 5, B2C)
  - Exam Admin:      e2e-admin@test.scholarpath.local   (role='exam_admin')
  - Test School:     e2e-school                         (status='active')
    - School Admin:  e2e-school-admin@test.scholarpath.local
    - School Teacher:e2e-school-teacher@test.scholarpath.local
    - Batch:         5-A (Std 5)
    - School Student:Roll 101, PIN 123456 (derived via HMAC-SHA256 matching student_auth.py)

Also clears stale E2E attempts/responses for these accounts and removes any
temporary child profiles matching `E2E Temp%` so repeat runs stay clean.

Required environment variables (unless --dry-run is used without credentials):
  E2E_DATABASE_URL         (or E2E_SEED_DATABASE_URL) asyncpg/postgres URI for the test DB
  E2E_SUPABASE_URL         Supabase project URL for the test project
  E2E_SUPABASE_SERVICE_KEY Supabase service-role key for the test project
  E2E_STUDENT_PIN_PEPPER   Server pepper (>= 32 chars) matching the E2E backend's STUDENT_PIN_PEPPER

Optional overrides (defaults match docs/AUTOMATED_TESTING.md):
  E2E_PARENT_EMAIL, E2E_PARENT_PASSWORD
  E2E_STUDENT_EMAIL, E2E_STUDENT_PASSWORD
  E2E_ADMIN_EMAIL, E2E_ADMIN_PASSWORD
  E2E_SCHOOL_SLUG
  E2E_SCHOOL_ADMIN_EMAIL, E2E_SCHOOL_ADMIN_PASSWORD
  E2E_SCHOOL_TEACHER_EMAIL, E2E_SCHOOL_TEACHER_PASSWORD
  E2E_SCHOOL_STUDENT_ROLL, E2E_SCHOOL_STUDENT_PIN
  E2E_STUDENT_EMAIL_DOMAIN (default: students.scholarpath.internal)

Usage:
    backend/.venv/bin/python scripts/e2e_seed.py --dry-run
    backend/.venv/bin/python scripts/e2e_seed.py
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import hmac
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse
from uuid import UUID

REPO_ROOT = Path(__file__).resolve().parent.parent

DEFAULT_PASSWORD = "ScholarPathE2E!2026"
DEFAULT_PARENT_EMAIL = "e2e-parent@test.scholarpath.local"
DEFAULT_STUDENT_EMAIL = "e2e-student@test.scholarpath.local"
DEFAULT_ADMIN_EMAIL = "e2e-admin@test.scholarpath.local"
DEFAULT_SCHOOL_SLUG = "e2e-school"
DEFAULT_SCHOOL_NAME = "E2E Test School"
DEFAULT_SCHOOL_ADMIN_EMAIL = "e2e-school-admin@test.scholarpath.local"
DEFAULT_SCHOOL_TEACHER_EMAIL = "e2e-school-teacher@test.scholarpath.local"
DEFAULT_BATCH_NAME = "5-A"
DEFAULT_BATCH_STD = 5
DEFAULT_STUDENT_ROLL = "101"
DEFAULT_STUDENT_PIN = "123456"
DEFAULT_CHILD_NAME = "E2E Aarav"
DEFAULT_CHILD_STD = 5
DEFAULT_STUDENT_EMAIL_DOMAIN = "students.scholarpath.internal"


@dataclass(frozen=True)
class SeedConfig:
    database_url: str
    supabase_url: str
    supabase_service_key: str
    student_pin_pepper: str
    student_email_domain: str

    parent_email: str
    parent_password: str
    student_email: str
    student_password: str
    admin_email: str
    admin_password: str

    school_slug: str
    school_name: str
    school_admin_email: str
    school_admin_password: str
    school_teacher_email: str
    school_teacher_password: str
    batch_name: str
    batch_std: int
    student_roll: str
    student_pin: str


def _env(name: str, default: str = "") -> str:
    val = os.environ.get(name, "").strip()
    return val if val else default


def _read_dotenv_var(path: Path, key: str) -> str:
    if not path.is_file():
        return ""
    try:
        for raw_line in path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, _, v = line.partition("=")
            if k.strip() == key:
                return v.strip().strip('"').strip("'")
    except OSError:
        return ""
    return ""


def _normalize_db_identity(url: str) -> tuple[str, int | None, str, str]:
    """Return (host, port, db_path, username) ignoring driver prefix (asyncpg vs psycopg)."""
    raw = url.strip()
    if "://" in raw:
        _, rest = raw.split("://", 1)
        parsed = urlparse("postgresql://" + rest)
    else:
        parsed = urlparse("postgresql://" + raw)
    return (
        (parsed.hostname or "").lower(),
        parsed.port,
        parsed.path.rstrip("/"),
        (parsed.username or "").lower(),
    )


def _normalize_asyncpg_url(url: str) -> str:
    raw = url.strip()
    if raw.startswith("postgres://"):
        return "postgresql+asyncpg://" + raw[len("postgres://") :]
    if raw.startswith("postgresql://"):
        return "postgresql+asyncpg://" + raw[len("postgresql://") :]
    return raw


def _mask_db_url(url: str) -> str:
    if not url:
        return "<unset>"
    host, port, path, user = _normalize_db_identity(url)
    port_part = f":{port}" if port else ""
    user_part = f"{user}@" if user else ""
    return f"postgresql+asyncpg://{user_part}{host}{port_part}{path}"


def _synthetic_email(school_id: UUID, roll_number: str, domain: str) -> str:
    """Matches backend/app/modules/school/student_auth.py:synthetic_email."""
    roll_hash = hashlib.sha256(roll_number.strip().upper().encode()).hexdigest()[:16]
    return f"{UUID(str(school_id)).hex}.{roll_hash}@{domain}"


def _derive_password(school_id: UUID, roll_number: str, pin: str, pepper: str) -> str:
    """Matches backend/app/modules/school/student_auth.py:derive_password."""
    if not pepper or len(pepper) < 32:
        raise RuntimeError("E2E_STUDENT_PIN_PEPPER must be set (min 32 chars)")
    msg = f"{UUID(str(school_id))}:{roll_number.strip().upper()}:{pin}".encode()
    return hmac.new(pepper.encode(), msg, hashlib.sha256).hexdigest()


def load_config() -> SeedConfig:
    db_url = _env("E2E_DATABASE_URL") or _env("E2E_SEED_DATABASE_URL")
    return SeedConfig(
        database_url=db_url,
        supabase_url=_env("E2E_SUPABASE_URL"),
        supabase_service_key=_env("E2E_SUPABASE_SERVICE_KEY"),
        student_pin_pepper=_env("E2E_STUDENT_PIN_PEPPER"),
        student_email_domain=_env("E2E_STUDENT_EMAIL_DOMAIN", DEFAULT_STUDENT_EMAIL_DOMAIN),
        parent_email=_env("E2E_PARENT_EMAIL", DEFAULT_PARENT_EMAIL).lower(),
        parent_password=_env("E2E_PARENT_PASSWORD", DEFAULT_PASSWORD),
        student_email=_env("E2E_STUDENT_EMAIL", DEFAULT_STUDENT_EMAIL).lower(),
        student_password=_env("E2E_STUDENT_PASSWORD", DEFAULT_PASSWORD),
        admin_email=_env("E2E_ADMIN_EMAIL", DEFAULT_ADMIN_EMAIL).lower(),
        admin_password=_env("E2E_ADMIN_PASSWORD", DEFAULT_PASSWORD),
        school_slug=_env("E2E_SCHOOL_SLUG", DEFAULT_SCHOOL_SLUG).lower(),
        school_name=DEFAULT_SCHOOL_NAME,
        school_admin_email=_env("E2E_SCHOOL_ADMIN_EMAIL", DEFAULT_SCHOOL_ADMIN_EMAIL).lower(),
        school_admin_password=_env("E2E_SCHOOL_ADMIN_PASSWORD", DEFAULT_PASSWORD),
        school_teacher_email=_env("E2E_SCHOOL_TEACHER_EMAIL", DEFAULT_SCHOOL_TEACHER_EMAIL).lower(),
        school_teacher_password=_env("E2E_SCHOOL_TEACHER_PASSWORD", DEFAULT_PASSWORD),
        batch_name=DEFAULT_BATCH_NAME,
        batch_std=DEFAULT_BATCH_STD,
        student_roll=_env("E2E_SCHOOL_STUDENT_ROLL", DEFAULT_STUDENT_ROLL).strip().upper(),
        student_pin=_env("E2E_SCHOOL_STUDENT_PIN", DEFAULT_STUDENT_PIN).strip(),
    )


def check_safety_guard(cfg: SeedConfig, *, allow_same_db: bool) -> None:
    """Refuse to run if target DB or Supabase URL matches production DATABASE_URL/SUPABASE_URL."""
    if allow_same_db:
        return

    prod_db_candidates = [
        ("env:DATABASE_URL", os.environ.get("DATABASE_URL", "").strip()),
        (".env:DATABASE_URL", _read_dotenv_var(REPO_ROOT / ".env", "DATABASE_URL")),
        ("backend/.env:DATABASE_URL", _read_dotenv_var(REPO_ROOT / "backend" / ".env", "DATABASE_URL")),
    ]
    if cfg.database_url:
        target_id = _normalize_db_identity(cfg.database_url)
        for source, prod_url in prod_db_candidates:
            if prod_url and _normalize_db_identity(prod_url) == target_id:
                raise RuntimeError(
                    f"SAFETY GUARD: Target E2E_DATABASE_URL matches {source} "
                    f"({_mask_db_url(cfg.database_url)}). "
                    "Refusing to run against production DB. Use a dedicated Option A test "
                    "Supabase project or pass --allow-same-db explicitly."
                )

    prod_sb_candidates = [
        ("env:SUPABASE_URL", os.environ.get("SUPABASE_URL", "").strip()),
        (".env:SUPABASE_URL", _read_dotenv_var(REPO_ROOT / ".env", "SUPABASE_URL")),
        ("backend/.env:SUPABASE_URL", _read_dotenv_var(REPO_ROOT / "backend" / ".env", "SUPABASE_URL")),
    ]
    if cfg.supabase_url:
        target_sb = cfg.supabase_url.rstrip("/").lower()
        for source, prod_sb in prod_sb_candidates:
            if prod_sb and prod_sb.rstrip("/").lower() == target_sb:
                raise RuntimeError(
                    f"SAFETY GUARD: Target E2E_SUPABASE_URL matches {source} ({cfg.supabase_url}). "
                    "Refusing to run against production Supabase Auth. Pass --allow-same-db to override."
                )


def parse_args(argv=None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description=(
            "Deterministically seed and reset ScholarPath E2E accounts, test school, "
            "and stale test artifacts on an isolated Option A test Supabase project."
        )
    )
    p.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate configuration and print the seed/reset plan without writing anything.",
    )
    p.add_argument(
        "--allow-same-db",
        action="store_true",
        help="Bypass the production DATABASE_URL/SUPABASE_URL safety guard (use with extreme care).",
    )
    return p.parse_args(argv)


def _print_plan(cfg: SeedConfig, existing_map: dict[str, bool] | None = None) -> None:
    def _tag(key: str) -> str:
        if existing_map is None:
            return ""
        return " (existing -> reset)" if existing_map.get(key) else " (new -> create)"

    print("ScholarPath E2E Seed Plan")
    print("=========================")
    print(f"Target DB      : {_mask_db_url(cfg.database_url)}")
    print(f"Supabase URL   : {cfg.supabase_url or '<unset>'}")
    print(f"Parent         : {cfg.parent_email}{_tag(cfg.parent_email)}")
    print(f"  └ Child      : {DEFAULT_CHILD_NAME} (Std {DEFAULT_CHILD_STD}, active)")
    print(f"B2C Student    : {cfg.student_email}{_tag(cfg.student_email)} (Std 5)")
    print(f"Exam Admin     : {cfg.admin_email}{_tag(cfg.admin_email)} (role=exam_admin)")
    print(f"Test School    : {cfg.school_name} [{cfg.school_slug}] (status=active){_tag('school:' + cfg.school_slug)}")
    print(f"  ├ School Admin  : {cfg.school_admin_email}{_tag(cfg.school_admin_email)}")
    print(f"  ├ School Teacher: {cfg.school_teacher_email}{_tag(cfg.school_teacher_email)}")
    print(f"  ├ Batch         : {cfg.batch_name} (Std {cfg.batch_std})")
    print(f"  └ School Student: Roll {cfg.student_roll} (PIN {'*' * len(cfg.student_pin)}, len={len(cfg.student_pin)})")
    print("Cleanup        : delete stale responses/attempts for E2E accounts & child_profiles LIKE 'E2E Temp%'")


async def _upsert_auth_user(db, sb, *, email: str, password: str, full_name: str) -> tuple[UUID, bool]:
    """Ensure Supabase Auth user exists with the deterministic password and confirmed email."""
    from sqlalchemy import text

    row = (
        await db.execute(
            text("SELECT id FROM auth.users WHERE lower(email) = :e LIMIT 1"),
            {"e": email.lower()},
        )
    ).first()

    if row:
        uid = UUID(str(row.id))

        def _update():
            sb.auth.admin.update_user_by_id(
                str(uid),
                {
                    "password": password,
                    "email_confirm": True,
                    "user_metadata": {"full_name": full_name},
                },
            )

        await asyncio.to_thread(_update)
        return uid, False

    def _create():
        resp = sb.auth.admin.create_user(
            {
                "email": email.lower(),
                "password": password,
                "email_confirm": True,
                "user_metadata": {"full_name": full_name},
            }
        )
        return UUID(str(resp.user.id))

    uid = await asyncio.to_thread(_create)
    return uid, True


async def _ensure_profile(
    db,
    *,
    user_id: UUID,
    full_name: str,
    role: str,
    school_id: UUID | None = None,
    std_class: int | None = None,
    medium: str | None = None,
    auth_provider: str = "email",
) -> None:
    from sqlalchemy import text

    await db.execute(
        text("INSERT INTO user_profiles (id, full_name) VALUES (:id, :name) ON CONFLICT (id) DO NOTHING"),
        {"id": str(user_id), "name": full_name},
    )
    await db.execute(
        text(
            """
            UPDATE user_profiles
            SET full_name          = :name,
                role               = CAST(:role AS user_role),
                school_id          = :sid,
                std_class          = :std,
                medium             = CAST(:medium AS medium_type),
                auth_provider      = :provider,
                preferred_language = 'en',
                is_active          = true,
                is_onboarded       = true
            WHERE id = :id
            """
        ),
        {
            "id": str(user_id),
            "name": full_name,
            "role": role,
            "sid": str(school_id) if school_id else None,
            "std": std_class,
            "medium": medium,
            "provider": auth_provider,
        },
    )


async def run_seed(cfg: SeedConfig, *, dry_run: bool) -> int:
    if not dry_run:
        missing = [
            name
            for name, val in (
                ("E2E_DATABASE_URL (or E2E_SEED_DATABASE_URL)", cfg.database_url),
                ("E2E_SUPABASE_URL", cfg.supabase_url),
                ("E2E_SUPABASE_SERVICE_KEY", cfg.supabase_service_key),
                ("E2E_STUDENT_PIN_PEPPER", cfg.student_pin_pepper),
            )
            if not val
        ]
        if missing:
            print("error: missing required environment variable(s): " + ", ".join(missing), file=sys.stderr)
            return 2
        if len(cfg.student_pin_pepper) < 32:
            print("error: E2E_STUDENT_PIN_PEPPER must be at least 32 characters", file=sys.stderr)
            return 2
        if not (cfg.student_pin.isdigit() and len(cfg.student_pin) == 6):
            print("error: E2E_SCHOOL_STUDENT_PIN must be a 6-digit numeric string", file=sys.stderr)
            return 2

    if dry_run and not cfg.database_url:
        _print_plan(cfg)
        print("\n--dry-run (offline): E2E_DATABASE_URL not set; nothing queried or written.")
        return 0

    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
    from sqlalchemy.pool import NullPool

    engine = create_async_engine(_normalize_asyncpg_url(cfg.database_url), poolclass=NullPool)
    session_factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    try:
        async with session_factory() as db:
            if dry_run:
                existing: dict[str, bool] = {}
                for email in (
                    cfg.parent_email,
                    cfg.student_email,
                    cfg.admin_email,
                    cfg.school_admin_email,
                    cfg.school_teacher_email,
                ):
                    row = (
                        await db.execute(
                            text("SELECT 1 FROM auth.users WHERE lower(email) = :e LIMIT 1"),
                            {"e": email},
                        )
                    ).first()
                    existing[email] = bool(row)
                school_row = (
                    await db.execute(
                        text("SELECT 1 FROM schools WHERE slug = :s LIMIT 1"),
                        {"s": cfg.school_slug},
                    )
                ).first()
                existing["school:" + cfg.school_slug] = bool(school_row)
                _print_plan(cfg, existing_map=existing)
                print("\n--dry-run: nothing written.")
                return 0

            from supabase import create_client

            sb = create_client(cfg.supabase_url, cfg.supabase_service_key)

            _print_plan(cfg)
            print("\nApplying deterministic E2E seed/reset...")

            # 1. Upsert B2C & platform accounts in Supabase Auth
            parent_uid, _ = await _upsert_auth_user(
                db, sb, email=cfg.parent_email, password=cfg.parent_password, full_name="E2E Parent"
            )
            student_uid, _ = await _upsert_auth_user(
                db, sb, email=cfg.student_email, password=cfg.student_password, full_name="E2E Student"
            )
            admin_uid, _ = await _upsert_auth_user(
                db, sb, email=cfg.admin_email, password=cfg.admin_password, full_name="E2E Exam Admin"
            )
            school_admin_uid, _ = await _upsert_auth_user(
                db,
                sb,
                email=cfg.school_admin_email,
                password=cfg.school_admin_password,
                full_name="E2E School Admin",
            )
            school_teacher_uid, _ = await _upsert_auth_user(
                db,
                sb,
                email=cfg.school_teacher_email,
                password=cfg.school_teacher_password,
                full_name="E2E School Teacher",
            )

            # 2. Upsert test school (need school_id before deriving student synthetic email & password)
            school_id = UUID(
                str(
                    (
                        await db.execute(
                            text(
                                """
                                INSERT INTO schools (name, slug, primary_color, secondary_color, status)
                                VALUES (:name, :slug, '#1B3A6B', '#F59E0B', 'active')
                                ON CONFLICT (slug) DO UPDATE
                                SET name = EXCLUDED.name,
                                    status = 'active'
                                RETURNING id
                                """
                            ),
                            {"name": cfg.school_name, "slug": cfg.school_slug},
                        )
                    ).scalar_one()
                )
            )

            # 3. Upsert school student in Supabase Auth using exact student_auth.py formula
            student_synth_email = _synthetic_email(school_id, cfg.student_roll, cfg.student_email_domain)
            student_derived_pw = _derive_password(
                school_id, cfg.student_roll, cfg.student_pin, cfg.student_pin_pepper
            )
            school_student_uid, _ = await _upsert_auth_user(
                db,
                sb,
                email=student_synth_email,
                password=student_derived_pw,
                full_name="E2E School Student",
            )

            # 4. Sync user_profiles rows
            await _ensure_profile(db, user_id=parent_uid, full_name="E2E Parent", role="parent")
            await _ensure_profile(
                db,
                user_id=student_uid,
                full_name="E2E Student",
                role="student",
                std_class=5,
                medium="english",
            )
            await _ensure_profile(db, user_id=admin_uid, full_name="E2E Exam Admin", role="exam_admin")
            await _ensure_profile(
                db, user_id=school_admin_uid, full_name="E2E School Admin", role="teacher"
            )
            await _ensure_profile(
                db, user_id=school_teacher_uid, full_name="E2E School Teacher", role="teacher"
            )
            await _ensure_profile(
                db,
                user_id=school_student_uid,
                full_name="E2E School Student",
                role="student",
                school_id=school_id,
                std_class=cfg.batch_std,
                medium="english",
                auth_provider="school_pin",
            )

            # 5. Upsert school staff memberships
            for uid, mrole in (
                (school_admin_uid, "school_admin"),
                (school_teacher_uid, "teacher"),
            ):
                await db.execute(
                    text(
                        """
                        INSERT INTO school_members (school_id, user_id, role)
                        VALUES (:sid, :uid, :role)
                        ON CONFLICT (user_id) DO UPDATE
                        SET school_id = EXCLUDED.school_id,
                            role      = EXCLUDED.role
                        """
                    ),
                    {"sid": str(school_id), "uid": str(uid), "role": mrole},
                )

            # 6. Upsert Batch 5-A & enrol Roll 101 (clearing any failed login lockouts)
            batch_id = int(
                (
                    await db.execute(
                        text(
                            """
                            INSERT INTO school_batches (school_id, name, std_class)
                            VALUES (:sid, :name, :std)
                            ON CONFLICT (school_id, name) DO UPDATE
                            SET std_class = EXCLUDED.std_class
                            RETURNING id
                            """
                        ),
                        {"sid": str(school_id), "name": cfg.batch_name, "std": cfg.batch_std},
                    )
                ).scalar_one()
            )

            # Remove any conflicting stale roll_number row belonging to a different user_id
            await db.execute(
                text(
                    """
                    DELETE FROM school_students
                    WHERE school_id = :sid AND roll_number = :roll AND user_id <> :uid
                    """
                ),
                {"sid": str(school_id), "roll": cfg.student_roll, "uid": str(school_student_uid)},
            )
            await db.execute(
                text(
                    """
                    INSERT INTO school_students (user_id, school_id, batch_id, roll_number, failed_logins, locked_until)
                    VALUES (:uid, :sid, :bid, :roll, 0, NULL)
                    ON CONFLICT (user_id) DO UPDATE
                    SET school_id     = EXCLUDED.school_id,
                        batch_id      = EXCLUDED.batch_id,
                        roll_number   = EXCLUDED.roll_number,
                        failed_logins = 0,
                        locked_until  = NULL
                    """
                ),
                {
                    "uid": str(school_student_uid),
                    "sid": str(school_id),
                    "bid": batch_id,
                    "roll": cfg.student_roll,
                },
            )

            # 7. Clear stale E2E attempts/responses first (before touching child_profiles FK)
            e2e_user_ids = [
                str(parent_uid),
                str(student_uid),
                str(school_student_uid),
            ]
            deleted_responses = (
                await db.execute(
                    text(
                        """
                        DELETE FROM responses
                        WHERE attempt_id IN (
                            SELECT id FROM attempts
                            WHERE student_id = ANY(CAST(:uids AS uuid[]))
                               OR child_profile_id IN (
                                   SELECT id FROM child_profiles WHERE parent_id = :parent_id
                               )
                        )
                        """
                    ),
                    {"uids": e2e_user_ids, "parent_id": str(parent_uid)},
                )
            ).rowcount or 0

            deleted_attempts = (
                await db.execute(
                    text(
                        """
                        DELETE FROM attempts
                        WHERE student_id = ANY(CAST(:uids AS uuid[]))
                           OR child_profile_id IN (
                               SELECT id FROM child_profiles WHERE parent_id = :parent_id
                           )
                        """
                    ),
                    {"uids": e2e_user_ids, "parent_id": str(parent_uid)},
                )
            ).rowcount or 0

            # 8. Clear temporary child profiles (`E2E Temp%`) and ensure primary child (`E2E Aarav`)
            deleted_temp_children = (
                await db.execute(
                    text(
                        """
                        DELETE FROM child_profiles
                        WHERE parent_id = :parent_id
                          AND name LIKE 'E2E Temp%'
                        """
                    ),
                    {"parent_id": str(parent_uid)},
                )
            ).rowcount or 0

            existing_child = (
                await db.execute(
                    text(
                        """
                        SELECT id FROM child_profiles
                        WHERE parent_id = :parent_id AND name = :name
                        ORDER BY created_at ASC
                        LIMIT 1
                        """
                    ),
                    {"parent_id": str(parent_uid), "name": DEFAULT_CHILD_NAME},
                )
            ).first()

            if existing_child:
                child_id = existing_child.id
                await db.execute(
                    text(
                        """
                        UPDATE child_profiles
                        SET std_class   = :std,
                            medium      = 'english',
                            school_name = 'E2E Primary School',
                            district    = 'Pune',
                            avatar_color = '#3B82F6',
                            is_active   = true,
                            school_id   = NULL
                        WHERE id = :cid
                        """
                    ),
                    {"std": DEFAULT_CHILD_STD, "cid": str(child_id)},
                )
            else:
                child_id = (
                    await db.execute(
                        text(
                            """
                            INSERT INTO child_profiles (
                                parent_id, name, std_class, medium,
                                school_name, district, avatar_color, is_active
                            )
                            VALUES (
                                :parent_id, :name, :std, 'english',
                                'E2E Primary School', 'Pune', '#3B82F6', true
                            )
                            RETURNING id
                            """
                        ),
                        {
                            "parent_id": str(parent_uid),
                            "name": DEFAULT_CHILD_NAME,
                            "std": DEFAULT_CHILD_STD,
                        },
                    )
                ).scalar_one()

            await db.commit()

            print("\n✓ E2E seed/reset complete:")
            print(f"  Parent        : {parent_uid} ({cfg.parent_email}) -> Child {child_id} ({DEFAULT_CHILD_NAME})")
            print(f"  B2C Student   : {student_uid} ({cfg.student_email})")
            print(f"  Exam Admin    : {admin_uid} ({cfg.admin_email})")
            print(f"  School        : {school_id} ({cfg.school_slug}, status=active)")
            print(f"  School Admin  : {school_admin_uid} ({cfg.school_admin_email})")
            print(f"  School Teacher: {school_teacher_uid} ({cfg.school_teacher_email})")
            print(f"  Batch         : {batch_id} ({cfg.batch_name}, Std {cfg.batch_std})")
            print(f"  School Student: {school_student_uid} (Roll {cfg.student_roll}, email={student_synth_email})")
            print(
                f"  Cleaned up    : {deleted_attempts} attempt(s), {deleted_responses} response(s), "
                f"{deleted_temp_children} temp child profile(s)"
            )
            return 0
    finally:
        await engine.dispose()


def main(argv=None) -> int:
    args = parse_args(argv)
    cfg = load_config()
    try:
        check_safety_guard(cfg, allow_same_db=args.allow_same_db)
        return asyncio.run(run_seed(cfg, dry_run=args.dry_run))
    except RuntimeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
