"""School module service — business logic for tenants, onboarding, reports."""
from __future__ import annotations

import asyncio
import logging
from datetime import date, timedelta
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.shared.exceptions import NotFound, Unauthorized

from .csv_import import ParsedRow, parse_students_csv
from .dependencies import SchoolContext
from .reports import build_weekly_summary, week_bounds
from .repository import school_repository
from .student_auth import (
    LOCKOUT_MINUTES,
    MAX_FAILED_LOGINS,
    derive_password,
    generate_pin,
    student_auth,
    synthetic_email,
)

log = logging.getLogger(__name__)

# Concurrent Supabase admin calls during import. Small: free-tier friendly.
_AUTH_CONCURRENCY = 5
_LOGIN_FAILED = "loginFailed"
_LOGIN_LOCKED = "loginLocked"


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

    # ── CSV import ───────────────────────────────────────────────────────────

    async def _validate_import(self, db: AsyncSession, school_id: UUID, content: bytes):
        parsed = parse_students_csv(content)
        errors = list(parsed.errors)
        rows = parsed.rows

        existing = await school_repository.get_existing_rolls(db, school_id, [r.roll_number for r in rows])
        batches = await school_repository.get_batches_by_name(db, school_id)
        file_batch_std: dict[str, tuple[int, int]] = {}
        ok_rows: list[ParsedRow] = []
        for r in rows:
            row_ok = True
            if r.roll_number in existing:
                errors.append({"row": r.row, "field": "roll_number",
                               "message": f"Roll number {r.roll_number} already exists in this school"})
                row_ok = False
            key = r.batch.lower()
            known = batches.get(key)
            if known and known["std_class"] != r.std_class:
                errors.append({"row": r.row, "field": "batch",
                               "message": f"Batch '{known['name']}' is Std {known['std_class']}, not Std {r.std_class}"})
                row_ok = False
            elif key in file_batch_std and file_batch_std[key][0] != r.std_class:
                errors.append({"row": r.row, "field": "batch",
                               "message": f"Batch '{r.batch}' has mixed Std values (see row {file_batch_std[key][1]})"})
                row_ok = False
            else:
                file_batch_std.setdefault(key, (r.std_class, r.row))
            if row_ok:
                ok_rows.append(r)
        errors.sort(key=lambda e: (e["row"], e.get("field") or ""))
        return ok_rows, errors, batches

    async def preview_import(self, db: AsyncSession, ctx: SchoolContext, content: bytes) -> dict:
        rows, errors, _ = await self._validate_import(db, ctx.school_id, content)
        return {
            "valid": not errors and bool(rows),
            "total_rows": len(rows) + len({e["row"] for e in errors if e["row"] > 0}),
            "rows": [r.__dict__ for r in rows],
            "errors": errors,
        }

    async def commit_import(self, db: AsyncSession, ctx: SchoolContext, content: bytes) -> dict:
        """All-or-nothing validation, then per-student creation.

        Validation errors → 422 and nothing is created. During creation a
        student whose auth account or DB row fails is reported in `failed`;
        the others are kept (each is committed on its own).
        """
        rows, errors, batches = await self._validate_import(db, ctx.school_id, content)
        if errors or not rows:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                                detail={"message": "CSV has errors", "errors": errors})
        derive_password(ctx.school_id, "probe", "000000")   # fail fast if pepper missing

        # Batches first (get-or-create), keyed case-insensitively.
        batch_ids: dict[str, int] = {k: v["id"] for k, v in batches.items()}
        for r in rows:
            key = r.batch.lower()
            if key not in batch_ids:
                batch_ids[key] = await school_repository.create_batch(db, ctx.school_id, r.batch, r.std_class)
        await db.commit()

        # Create auth users concurrently (network-bound), then DB rows sequentially
        # (one AsyncSession is not concurrency-safe).
        sem = asyncio.Semaphore(_AUTH_CONCURRENCY)
        pins = {r.row: generate_pin() for r in rows}

        async def create(r: ParsedRow):
            async with sem:
                try:
                    uid = await student_auth.create_user(
                        synthetic_email(ctx.school_id, r.roll_number),
                        derive_password(ctx.school_id, r.roll_number, pins[r.row]),
                        r.name,
                    )
                    return r, uid, None
                except Exception as exc:   # noqa: BLE001 — reported per row
                    log.warning("school import: auth create failed row=%s: %s", r.row, exc)
                    return r, None, "Could not create login (it may already exist)"

        created = await asyncio.gather(*(create(r) for r in rows))

        credentials, failed = [], []
        for r, uid, error in created:
            if uid is None:
                failed.append({"row": r.row, "field": None, "message": error})
                continue
            try:
                await school_repository.enrol_student(
                    db, user_id=uid, school_id=ctx.school_id, batch_id=batch_ids[r.batch.lower()],
                    roll_number=r.roll_number, full_name=r.name, std_class=r.std_class,
                    parent_phone=r.parent_phone,
                )
                await db.commit()
            except Exception as exc:   # noqa: BLE001
                await db.rollback()
                log.warning("school import: enrol failed row=%s: %s", r.row, exc)
                try:
                    await student_auth.delete_user(uid)
                except Exception:      # noqa: BLE001
                    log.error("school import: orphan auth user %s (delete failed)", uid)
                failed.append({"row": r.row, "field": None, "message": "Could not save student"})
                continue
            credentials.append({"name": r.name, "roll_number": r.roll_number,
                                "batch": r.batch, "pin": pins[r.row]})

        return {"created": len(credentials), "credentials": credentials, "failed": failed}

    async def reset_pin(self, db: AsyncSession, ctx: SchoolContext, user_id: UUID) -> dict:
        student = await school_repository.get_school_student(db, ctx.school_id, user_id)
        if student is None:
            raise NotFound("Student not found")
        pin = generate_pin()
        await student_auth.set_password(user_id, derive_password(ctx.school_id, student["roll_number"], pin))
        await school_repository.reset_login_state(db, user_id)
        return {"roll_number": student["roll_number"], "pin": pin}

    # ── Student login ────────────────────────────────────────────────────────

    async def student_login(self, db: AsyncSession, slug: str, roll_number: str, pin: str) -> dict:
        """Roll number + PIN → Supabase session. Same 401 for every unknown /
        wrong case so roll numbers can't be enumerated."""
        school = await school_repository.get_school_by_slug(db, slug)
        if school is None or school["status"] == "inactive":
            raise Unauthorized(_LOGIN_FAILED)
        roll = roll_number.strip().upper()
        student = await school_repository.get_student_for_login(db, school["id"], roll)
        if student is None or not student["is_active"]:
            raise Unauthorized(_LOGIN_FAILED)
        if student["is_locked"]:
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, detail=_LOGIN_LOCKED)

        session = await student_auth.sign_in(
            synthetic_email(school["id"], roll), derive_password(school["id"], roll, pin),
        )
        if session is None:
            locked = await school_repository.record_login_failure(
                db, student["user_id"], MAX_FAILED_LOGINS, LOCKOUT_MINUTES,
            )
            await db.commit()   # persist the failure: get_db rolls back on raise
            if locked:
                raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, detail=_LOGIN_LOCKED)
            raise Unauthorized(_LOGIN_FAILED)

        if student["failed_logins"]:
            await school_repository.reset_login_state(db, student["user_id"])
        return session

    # ── Teacher dashboard (db = RLS-enforced tenant session) ─────────────────

    WEAK_TOPIC_DAYS = 30
    WEAK_TOPIC_MAX_ATTEMPTS_STUDENT = 10

    async def _batch_or_404(self, db: AsyncSession, ctx: SchoolContext, batch_id: int) -> dict:
        batch = await school_repository.get_batch(db, ctx.school_id, batch_id)
        if batch is None:
            raise NotFound("Batch not found")
        return batch

    async def list_batches(self, db: AsyncSession, ctx: SchoolContext) -> list[dict]:
        return await school_repository.list_batches(db, ctx.school_id)

    async def list_batch_students(self, db: AsyncSession, ctx: SchoolContext, batch_id: int) -> list[dict]:
        await self._batch_or_404(db, ctx, batch_id)
        rows = await school_repository.list_batch_students(db, ctx.school_id, batch_id)
        for r in rows:
            r["avg_percentage"] = None if r["avg_percentage"] is None else round(float(r["avg_percentage"]), 1)
        return rows

    @staticmethod
    def _topics(rows: list[dict]) -> list[dict]:
        return [{**r, "accuracy": float(r["accuracy"] or 0)} for r in rows]

    async def batch_weak_topics(self, db: AsyncSession, ctx: SchoolContext, batch_id: int) -> dict:
        batch = await self._batch_or_404(db, ctx, batch_id)
        _, _, _, start, _ = week_bounds(None)
        since = start - timedelta(days=self.WEAK_TOPIC_DAYS)
        n, topics = await school_repository.weak_topics(db, ctx.school_id, batch_id=batch_id, since=since)
        return {"batch_id": batch["id"], "batch_name": batch["name"],
                "attempts_considered": n, "topics": self._topics(topics)}

    async def student_weak_topics(self, db: AsyncSession, ctx: SchoolContext, user_id: UUID) -> dict:
        student = await school_repository.get_school_student(db, ctx.school_id, user_id)
        if student is None:
            raise NotFound("Student not found")
        n, topics = await school_repository.weak_topics(
            db, ctx.school_id, student_id=user_id, max_attempts=self.WEAK_TOPIC_MAX_ATTEMPTS_STUDENT,
        )
        return {"user_id": user_id, "full_name": student["full_name"], "roll_number": student["roll_number"],
                "attempts_considered": n, "topics": self._topics(topics)}

    async def weekly_summary(
        self, db: AsyncSession, ctx: SchoolContext, batch_id: int, week_start: date | None,
    ) -> dict:
        batch = await self._batch_or_404(db, ctx, batch_id)
        school = await school_repository.get_school_summary(db, ctx.school_id)
        monday, sunday, prev_start, start, end = week_bounds(week_start)
        stats = await school_repository.weekly_student_stats(db, ctx.school_id, batch_id, prev_start, start, end)
        _, topics = await school_repository.weak_topics(
            db, ctx.school_id, batch_id=batch_id, since=start, until=end, limit=5,
        )
        return {
            "school_name": school["name"] if school else "",
            "batch_id": batch["id"], "batch_name": batch["name"], "std_class": batch["std_class"],
            "week_start": monday, "week_end": sunday,
            "weak_topics": self._topics(topics),
            **build_weekly_summary(stats),
        }


school_service = SchoolService()
