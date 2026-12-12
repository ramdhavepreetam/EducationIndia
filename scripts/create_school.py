#!/usr/bin/env python3
"""
Create a school tenant and its first school admin (ADR-015).

No super-admin panel yet — this CLI is how schools get onboarded.

Usage (from the repo root, with the backend .env in place):

    PYTHONPATH=backend backend/.venv/bin/python scripts/create_school.py \\
        --name "Jnana Prabodhini Prashala" --slug jnana-prabodhini \\
        --admin-email principal@example.org --admin-name "Asha Kulkarni" \\
        --primary-color "#7A1F2B" --secondary-color "#E0A526" \\
        --logo-url https://.../logo.png \\
        --contact-name "Asha Kulkarni" --contact-phone 9876543210 \\
        --status pilot --pilot-start 2027-01-05 --pilot-end 2027-03-31

    Add --dry-run to validate and print the plan without writing anything.
    Add --teacher-email/--teacher-name (repeatable pairs) to add teachers too.

What it does:
  1. Validates the slug (it becomes {slug}.<TENANT_ROOT_DOMAIN>).
  2. Finds each staff user by email in Supabase Auth, or creates them with a
     random temporary password (printed once — share it securely; they
     should change it under Profile → Password).
  3. In ONE transaction: inserts the school, sets the staff profiles to
     role='teacher' + onboarded, and adds school_members rows.
"""
from __future__ import annotations

import argparse
import asyncio
import re
import secrets
import string
import sys
from datetime import date
from uuid import UUID

SLUG_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{1,38}[a-z0-9])$")
RESERVED = {"www", "api", "app", "admin", "mail", "static", "staging", "dev"}
HEX_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")


def _slug(v: str) -> str:
    v = v.strip().lower()
    if not SLUG_RE.match(v) or v in RESERVED:
        raise argparse.ArgumentTypeError(
            "slug must be 3–40 chars of a-z, 0-9 and '-', not start/end with '-', and not reserved"
        )
    return v


def _hex(v: str) -> str:
    if not HEX_RE.match(v):
        raise argparse.ArgumentTypeError("colour must look like #1B3A6B")
    return v.upper()


def _date(v: str) -> date:
    return date.fromisoformat(v)


def parse_args(argv=None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Create a ScholarPath school tenant + first admin.")
    p.add_argument("--name", required=True)
    p.add_argument("--slug", required=True, type=_slug)
    p.add_argument("--admin-email", required=True)
    p.add_argument("--admin-name", required=True)
    p.add_argument("--teacher-email", action="append", default=[])
    p.add_argument("--teacher-name", action="append", default=[])
    p.add_argument("--logo-url")
    p.add_argument("--primary-color", type=_hex, default="#1B3A6B")
    p.add_argument("--secondary-color", type=_hex, default="#F59E0B")
    p.add_argument("--contact-name")
    p.add_argument("--contact-phone")
    p.add_argument("--status", choices=["pilot", "active", "inactive"], default="pilot")
    p.add_argument("--pilot-start", type=_date)
    p.add_argument("--pilot-end", type=_date)
    p.add_argument("--dry-run", action="store_true")
    a = p.parse_args(argv)
    if len(a.teacher_email) != len(a.teacher_name):
        p.error("--teacher-email and --teacher-name must be given in pairs")
    if a.pilot_start and a.pilot_end and a.pilot_end < a.pilot_start:
        p.error("--pilot-end is before --pilot-start")
    return a


def _temp_password() -> str:
    alphabet = string.ascii_letters + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(16))


async def main(argv=None) -> int:
    args = parse_args(argv)

    # Imported late so --help works without a configured .env
    from sqlalchemy import text
    from supabase import create_client

    from app.config import settings
    from app.database import AsyncSessionLocal, engine

    staff = [(args.admin_email.strip().lower(), args.admin_name, "school_admin")] + [
        (e.strip().lower(), n, "teacher") for e, n in zip(args.teacher_email, args.teacher_name)
    ]
    if len({e for e, _, _ in staff}) != len(staff):
        print("error: the same email is listed twice", file=sys.stderr)
        return 2

    portal = f"https://{args.slug}.{settings.TENANT_ROOT_DOMAIN}" if settings.TENANT_ROOT_DOMAIN \
        else f"<frontend>/?school={args.slug}"

    async with AsyncSessionLocal() as db:
        if (await db.execute(text("SELECT 1 FROM schools WHERE slug = :s"), {"s": args.slug})).first():
            print(f"error: a school with slug '{args.slug}' already exists", file=sys.stderr)
            return 1
        existing = {}
        for email, _, _ in staff:
            row = (await db.execute(
                text("""
                    SELECT u.id, sm.school_id
                    FROM auth.users u LEFT JOIN school_members sm ON sm.user_id = u.id
                    WHERE lower(u.email) = :e
                """),
                {"e": email},
            )).first()
            if row and row.school_id:
                print(f"error: {email} already belongs to another school", file=sys.stderr)
                return 1
            if row:
                existing[email] = UUID(str(row.id))

        print(f"School   : {args.name}  [{args.slug}]  status={args.status}")
        print(f"Portal   : {portal}")
        for email, name, role in staff:
            print(f"{role:<13}: {name} <{email}>  ({'existing user' if email in existing else 'new user'})")
        if args.dry_run:
            print("\n--dry-run: nothing written.")
            await engine.dispose()
            return 0

        # Auth users first (outside the DB transaction — Supabase Admin API).
        sb = create_client(settings.SUPABASE_URL, settings.SUPABASE_SERVICE_KEY)
        temp_passwords: dict[str, str] = {}
        created_ids: list[UUID] = []
        user_ids: dict[str, UUID] = dict(existing)
        try:
            for email, name, _ in staff:
                if email in user_ids:
                    continue
                pw = _temp_password()
                resp = sb.auth.admin.create_user({
                    "email": email, "password": pw, "email_confirm": True,
                    "user_metadata": {"full_name": name},
                })
                uid = UUID(str(resp.user.id))
                user_ids[email] = uid
                created_ids.append(uid)
                temp_passwords[email] = pw

            school_id = (await db.execute(
                text("""
                    INSERT INTO schools (name, slug, logo_url, primary_color, secondary_color,
                                         contact_name, contact_phone, status, pilot_start, pilot_end)
                    VALUES (:name, :slug, :logo, :p, :s, :cn, :cp, :status, :ps, :pe)
                    RETURNING id
                """),
                {"name": args.name, "slug": args.slug, "logo": args.logo_url,
                 "p": args.primary_color, "s": args.secondary_color,
                 "cn": args.contact_name, "cp": args.contact_phone, "status": args.status,
                 "ps": args.pilot_start, "pe": args.pilot_end},
            )).scalar_one()
            for email, name, role in staff:
                uid = str(user_ids[email])
                await db.execute(
                    text("INSERT INTO user_profiles (id, full_name) VALUES (:id, :n) ON CONFLICT (id) DO NOTHING"),
                    {"id": uid, "n": name},
                )
                await db.execute(
                    text("""
                        UPDATE user_profiles
                        SET role = 'teacher', full_name = :n, is_onboarded = true
                        WHERE id = :id
                    """),
                    {"id": uid, "n": name},
                )
                await db.execute(
                    text("INSERT INTO school_members (school_id, user_id, role) VALUES (:sid, :uid, :r)"),
                    {"sid": str(school_id), "uid": uid, "r": role},
                )
            await db.commit()
        except Exception:
            await db.rollback()
            for uid in created_ids:   # don't leave orphan auth users behind
                try:
                    sb.auth.admin.delete_user(str(uid))
                except Exception:   # noqa: BLE001
                    print(f"warning: could not delete auth user {uid}; remove it in Supabase", file=sys.stderr)
            raise

    await engine.dispose()
    print(f"\n✓ Created school {school_id}")
    if temp_passwords:
        print("\nTemporary passwords (shown once — share securely, ask them to change it):")
        for email, pw in temp_passwords.items():
            print(f"  {email}  {pw}")
    print(f"\nStaff log in at {portal}/login → 'Teacher / admin login'.")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
