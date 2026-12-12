# ADR-015: Multi-tenancy via school_id + RLS + subdomain branding

**Status:** Accepted
**Date:** 2026-12-11
**Decider:** Preetam
**Modules Affected:** new `school` module, auth (consumed), attempt (trigger only),
shared/access_control, user (columns only), frontend shell
**Amends:** ADR-001 (review trigger: multi-tenant auth), ADR-013 (school students)

---

## Context

We want to sell ScholarPath to schools and coaching classes: one hosted system,
each school with its own branded portal, while the direct-to-parent (B2C) product
keeps working unchanged. Schools want a teacher view of their students — and above
all a weekly, printable summary.

Constraints: free/cheap hosting only (Supabase free tier, Cloud Run/Render, no new
paid services), schools are created by hand for now, no per-school billing yet.

---

## Decision

**1. One database, a nullable `school_id` tenant column.**
New tables `schools`, `school_members` (staff ↔ school, role `school_admin | teacher`),
`school_batches`, `school_students`. Nullable `school_id` on `user_profiles`,
`child_profiles`, `attempts`, `exam_assignments`. **NULL = B2C**, which is every
pre-existing row: no backfill, no destructive change. `responses` is scoped through
its attempt. `BEFORE INSERT` triggers derive `attempts.school_id` /
`exam_assignments.school_id` from the learner, so application code cannot set it
wrongly.

**2. RLS enforced for school reads — including from the backend.**
The backend connects as `postgres`, which bypasses RLS. School read endpoints use
`get_tenant_db`, which runs the transaction as `SET LOCAL ROLE authenticated` with
the caller's `sub` in `request.jwt.claims`, so `auth.uid()` and every policy apply.
Every new policy on an existing table requires a **non-NULL** `school_id` match via
`is_school_staff(school_id)`. Permissive policies are OR'd, so this can only grant
school staff access to their school's rows — never widen access to B2C rows.
Repositories also filter by `school_id` explicitly (defence in depth). Writes
(CSV import, PIN reset) run on the privileged session after an app-layer
`require_school_admin` check, because they also call the Supabase Admin API.

**3. Tenant = subdomain; authority = database.**
`{slug}.<root>` is a school portal; the root domain is B2C. The frontend resolves
the slug (`?school=` → `VITE_TENANT_OVERRIDE` → subdomain), loads public branding
from `GET /api/schools/by-slug/{slug}` (branding fields only) before first paint,
maps colours onto CSS variables behind Tailwind's `brand-*`/`accent-*` shades, and
sends `X-Tenant-Slug` on every API call. The backend never trusts that header for
authorization: `require_school_context` and an app-wide `tenant_guard` look up the
caller's school in `school_members` / `school_students` and 403 on mismatch.

**4. School students are real Supabase Auth users with roll number + PIN.**
Synthetic email `<school_uuid>.<sha256(roll)[:16]>@<STUDENT_EMAIL_DOMAIN>`; password
`HMAC-SHA256(STUDENT_PIN_PEPPER, school:ROLL:pin)`. The student logs in on the portal
with roll number + PIN; the backend derives the password, signs in to Supabase, and
returns the session for `supabase.auth.setSession()`. They then use the existing
**direct-student** path (`attempts.student_id`, `verify_token`) unchanged. A roll
number locks for 15 minutes after 5 failures. PINs (6 digits) are shown once after
import and never stored.

**5. Staff keep `user_profiles.role = 'teacher'`;** the school-level role lives in
`school_members`. This avoids `ALTER TYPE user_role ADD VALUE`, which Postgres
cannot reverse, keeping the migration fully reversible.

**6. Entitlement:** a learner in a school whose status is `active`, or `pilot`
within its pilot dates, gets full access (`school_grants_access()` in
`access_control`). Parent subscriptions are untouched.

---

## Alternatives Considered

**Schema-per-tenant / database-per-tenant.** Strong isolation, but migrations
multiply, the Supabase free tier allows one project, and cross-school content
(the shared question bank) would have to be duplicated or federated. Rejected.

**App-layer filtering only (no RLS on backend reads).** Simplest, but one missed
`WHERE school_id = …` leaks a school's data. Rejected as the *only* layer; kept as
the second layer.

**Phone OTP login for students.** Natural for parents, but Supabase phone auth
needs a paid SMS provider (Twilio/MSG91) — excluded by the cost constraint. Parent
phone numbers are stored so OTP can be added later.

**Student = parent-owned `child_profiles` row (ADR-013) with a school_id.** No
login of their own, so children couldn't practise at school without a parent
session. Rejected for schools; ADR-013 still governs B2C.

**Raw PIN as the Supabase password.** 4–6 digit passwords are below Supabase's
minimum, and anyone could brute-force them against Supabase's public endpoint,
bypassing our lockout. The HMAC pepper prevents that.

**Custom domains, per-school billing, super-admin UI.** Out of scope for the
pilot; `schools.status` and pilot dates are kept for manual invoicing.

---

## Consequences

**Positive**
- B2C is unchanged: existing rows have `school_id IS NULL`; B2C requests carry no
  tenant header and skip `tenant_guard` entirely.
- Isolation holds in two independent layers (Postgres RLS + repository filters),
  covered by `backend/tests/rls`.
- Adding a school is a data operation (`scripts/create_school.py`), no deploy.
- School students reuse the whole exam/attempt/analysis stack.

**Negative**
- Every school portal request with a token costs one extra profile + membership
  lookup in `tenant_guard`.
- `STUDENT_PIN_PEPPER` is a critical secret: leaking it lets PINs be brute-forced
  offline against Supabase; rotating it invalidates every student login (re-issue
  PINs via reset).
- CSV import of ~300 students makes ~300 Supabase Admin API calls (≈1 minute).
- Sessions are per-origin: a school user on the root site is signed out and sent
  to their portal to sign in again.
- Deploy order matters: apply migrations 0010/0011 before deploying the
  backend, because `access_control` calls `school_grants_access()` for every learner.

**Neutral**
- One user belongs to at most one school (`school_members.user_id` and
  `school_students.user_id` are unique).
- Platform admins (`exam_admin`, `super_admin`) can use any portal.

---

## Module Impact

```
database/migration_multi_tenancy.sql      → tables, columns, triggers, school_grants_access()
database/migration_multi_tenancy_rls.sql  → helper functions + policies
backend/alembic/versions/0010, 0011       → wrap the two SQL files (reversible)
backend/app/database.py                   → apply_rls_identity()
backend/app/modules/school/               → NEW: dependencies (tenant), repository, service,
                                            router (public + school-scoped), csv_import,
                                            student_auth, reports
backend/app/shared/access_control.py      → school_access short-circuit
backend/app/main.py                       → tenant_guard, CORS origin regex, routers
frontend/src/config/tenant.js             → slug resolution + branding CSS vars
frontend/src/modules/school/              → NEW: tenant/school stores, SchoolGate, login,
                                            import, batches, weekly summary
frontend/tailwind.config.js, index.css    → themable brand/accent shades, print CSS
scripts/create_school.py|.sql             → manual tenant onboarding
```

---

## Review Trigger

Revisit when: a user must belong to several schools; schools need custom domains;
per-school billing is introduced; a school needs teacher ↔ batch restrictions;
or SMS OTP becomes affordable/required.
