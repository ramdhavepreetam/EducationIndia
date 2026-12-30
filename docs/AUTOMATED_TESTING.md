# ScholarPath — Automated Testing Guide

ScholarPath uses a 4-layer automated testing strategy wired into GitHub Actions so every pull request, nightly schedule, and live production deployment is verified continuously.

---

## 1. Testing Layers & Local Commands

| Layer | Scope | Runtime | Runs In CI | Local Command |
|---|---|---|---|---|
| **1. Backend Unit & Security Tests** | FastAPI services, scoring engine, access control, auth/tenant guards, security regressions (mocked DB) | ~1.5s | Every PR & `main` push (`ci.yml`) | `PYTHONPATH=backend backend/.venv/bin/pytest backend/ -q --ignore=backend/tests/rls` |
| **2. Frontend Unit, Component & Build** | Vitest + React Testing Library + Vite production bundle check | ~10–20s | Every PR & `main` push (`ci.yml`) | `cd frontend && npm test -- --run && npm run build` |
| **3. PostgreSQL RLS Isolation Tests** | Real Postgres Row-Level Security enforcement across tenants, B2C users, and admins (`backend/tests/rls/`) | ~5–10s | Every PR & `main` push (`ci.yml`, when `RLS_TEST_DATABASE_URL` secret is set) | `RLS_TEST_DATABASE_URL="postgresql+asyncpg://..." PYTHONPATH=backend backend/.venv/bin/pytest backend/tests/rls -v` |
| **4. Playwright E2E + Production Smoke** | Full browser flows (Parent, Student, Admin, School Portal Roll+PIN, Teacher) + 6-hour prod keepalive | ~2–5m / ~10s | Nightly 02:00 IST (`e2e.yml`) & every 6h (`keepalive-smoke.yml`) | `cd frontend && npm run test:e2e` |

### Quick Local Verification

```bash
# Layer 1 — Backend offline suite
PYTHONPATH=backend backend/.venv/bin/pytest backend/ -q --ignore=backend/tests/rls

# Layer 2 — Frontend unit tests + production bundle
cd frontend
npm test -- --run
npm run build

# Layer 3 — Real PostgreSQL RLS tests (dedicated test Supabase DB only!)
RLS_TEST_DATABASE_URL="postgresql+asyncpg://postgres.<test-ref>:<pw>@<host>:5432/postgres" \
  PYTHONPATH=backend backend/.venv/bin/pytest backend/tests/rls -v

# Layer 4 — Playwright E2E against local or staging URL
cd frontend
npx playwright install chromium
E2E_BASE_URL="http://localhost:5173" npm run test:e2e
```

---

## 2. Option A Setup: Dedicated Free Test Supabase Project

Both **Layer 3 (RLS isolation tests)** and **Layer 4 (nightly Playwright E2E)** should run against a **separate, dedicated free Supabase project** — never production.

### Step 1: Create the Test Supabase Project
1. Open the [Supabase Dashboard](https://supabase.com/dashboard) and create a new free project (e.g. `scholarpath-test`).
2. Save the following values from **Project Settings → Database** and **Project Settings → API**:
   - Direct / session pooler Postgres URI (`postgresql+asyncpg://postgres.<ref>:<password>@<host>:5432/postgres`)
   - Project URL (`https://<test-ref>.supabase.co`)
   - Publishable `anon` key
   - `service_role` secret key
   - JWT secret

### Step 2: Apply Baseline Schema + Alembic Migrations
1. Open the **SQL Editor** in your test Supabase project and execute the executable schema from `database/scholarpath_migration.sql`.
2. From your local machine, point `DATABASE_URL` at the **test** Supabase database, stamp the baseline, and upgrade to `head`:

```bash
cd backend
DATABASE_URL="postgresql+asyncpg://postgres.<test-ref>:<pw>@<host>:5432/postgres" \
  .venv/bin/alembic stamp 0001_baseline

DATABASE_URL="postgresql+asyncpg://postgres.<test-ref>:<pw>@<host>:5432/postgres" \
  .venv/bin/alembic upgrade head
```

See [DATABASE_MIGRATIONS.md](DATABASE_MIGRATIONS.md) for the complete `0001` → `0012` migration chain.

### Step 3: Verify RLS Tests Against the Test Project
```bash
RLS_TEST_DATABASE_URL="postgresql+asyncpg://postgres.<test-ref>:<pw>@<host>:5432/postgres" \
  PYTHONPATH=backend backend/.venv/bin/pytest backend/tests/rls -v
```
Every RLS test wraps its fixtures in a single rolled-back transaction, leaving the database clean.

### Step 4: Seed Deterministic E2E Accounts (`scripts/e2e_seed.py`)
`scripts/e2e_seed.py` deterministically creates or resets all accounts required by the Playwright suite and cleans up stale attempts and `E2E Temp%` child profiles from prior runs.

It includes a built-in **production safety guard**: it refuses to execute if `E2E_DATABASE_URL` or `E2E_SUPABASE_URL` matches `DATABASE_URL` / `SUPABASE_URL` in your environment or `.env` files (unless `--allow-same-db` is explicitly passed).

```bash
# Preview the plan without writing anything
E2E_DATABASE_URL="postgresql+asyncpg://postgres.<test-ref>:<pw>@<host>:5432/postgres" \
E2E_SUPABASE_URL="https://<test-ref>.supabase.co" \
E2E_SUPABASE_SERVICE_KEY="<test-service-role-key>" \
E2E_STUDENT_PIN_PEPPER="<same-32+-char-pepper-as-e2e-backend>" \
  backend/.venv/bin/python scripts/e2e_seed.py --dry-run

# Apply the deterministic seed / reset
E2E_DATABASE_URL="postgresql+asyncpg://postgres.<test-ref>:<pw>@<host>:5432/postgres" \
E2E_SUPABASE_URL="https://<test-ref>.supabase.co" \
E2E_SUPABASE_SERVICE_KEY="<test-service-role-key>" \
E2E_STUDENT_PIN_PEPPER="<same-32+-char-pepper-as-e2e-backend>" \
  backend/.venv/bin/python scripts/e2e_seed.py
```

#### Accounts Created / Reset by `scripts/e2e_seed.py`

| Persona | Default Identifier | Default Secret | Notes |
|---|---|---|---|
| **Parent** | `e2e-parent@test.scholarpath.local` | `ScholarPathE2E!2026` | Active child profile: `E2E Aarav` (Std 5) |
| **Direct B2C Student** | `e2e-student@test.scholarpath.local` | `ScholarPathE2E!2026` | Std 5, English medium |
| **Exam Admin** | `e2e-admin@test.scholarpath.local` | `ScholarPathE2E!2026` | `user_profiles.role = 'exam_admin'` |
| **Test School** | Slug: `e2e-school` | — | `schools.status = 'active'`, Batch `5-A` (Std 5) |
| **School Admin** | `e2e-school-admin@test.scholarpath.local` | `ScholarPathE2E!2026` | `school_members.role = 'school_admin'` |
| **School Teacher** | `e2e-school-teacher@test.scholarpath.local` | `ScholarPathE2E!2026` | `school_members.role = 'teacher'` |
| **School Student** | Roll `101` (at `e2e-school`) | PIN `123456` | Derived via HMAC-SHA256 matching `student_auth.py`; lockouts cleared |

> **Important:** `E2E_STUDENT_PIN_PEPPER` must match the `STUDENT_PIN_PEPPER` configured on the backend serving `E2E_API_URL`, otherwise Roll+PIN login will derive a different HMAC password.

---

## 3. GitHub Actions Workflows & Secrets

### Workflows in `.github/workflows/`
- **`ci.yml`** — Runs on every PR and push to `main`:
  - `backend-tests` (Python 3.11)
  - `frontend-tests-and-build` (Node 20; uses safe dummy `VITE_*` fallbacks if secrets are unset)
  - `rls-isolation` (runs automatically when `RLS_TEST_DATABASE_URL` is configured, skips cleanly otherwise)
- **`e2e.yml`** — Runs nightly at **02:00 IST (`30 20 * * *` UTC)** and via manual **Run workflow** (`workflow_dispatch`, with optional `base_url` override):
  - Optionally runs `scripts/e2e_seed.py` first whenever `E2E_SEED_DATABASE_URL` is set
  - Runs `npm run test:e2e` with Chromium and uploads HTML report + traces/screenshots for 14 days
- **`keepalive-smoke.yml`** — Runs every **6 hours (`0 */6 * * *`)** and on demand:
  - Verifies HTTP 200 and JSON `status == "ok"` on production `/health`, HTTP 200 on `/api/catalog/boards` (keeps Supabase free-tier DB warm), `/api/schools/by-slug/demo-school`, and `https://scholarpath-app.web.app`

### GitHub Actions Secrets Table

Configure these under **GitHub Repository → Settings → Secrets and variables → Actions → Repository secrets**:

| Secret Name | Used By | Required? | Description |
|---|---|---|---|
| `RLS_TEST_DATABASE_URL` | `ci.yml` | Recommended | `postgresql+asyncpg://...` URI for the dedicated Option A test Supabase DB. If omitted, `rls-isolation` skips cleanly. |
| `E2E_BASE_URL` | `e2e.yml` | Yes (for E2E) | Target frontend URL for Playwright (e.g. staging Firebase URL). Can be overridden via `workflow_dispatch` `base_url` input. |
| `E2E_API_URL` | `e2e.yml` | Yes (for E2E) | Target backend API URL paired with `E2E_BASE_URL`. |
| `E2E_SEED_DATABASE_URL` | `e2e.yml` | Recommended | Dedicated Option A test DB URI passed to `scripts/e2e_seed.py` before Playwright runs. If omitted, seeding step is skipped. |
| `E2E_SUPABASE_URL` | `e2e.yml` | If seeding | Test Supabase project URL (`https://<test-ref>.supabase.co`). |
| `E2E_SUPABASE_SERVICE_KEY` | `e2e.yml` | If seeding | Test Supabase `service_role` key for Auth admin user resets. |
| `E2E_STUDENT_PIN_PEPPER` | `e2e.yml` | If seeding | `>= 32`-char pepper matching the E2E backend's `STUDENT_PIN_PEPPER`. |
| `E2E_PARENT_EMAIL` | `e2e.yml` | Yes (for E2E) | Test parent email (default: `e2e-parent@test.scholarpath.local`). |
| `E2E_PARENT_PASSWORD` | `e2e.yml` | Yes (for E2E) | Test parent password. |
| `E2E_STUDENT_EMAIL` | `e2e.yml` | Yes (for E2E) | Direct B2C student email (default: `e2e-student@test.scholarpath.local`). |
| `E2E_STUDENT_PASSWORD` | `e2e.yml` | Yes (for E2E) | Direct B2C student password. |
| `E2E_ADMIN_EMAIL` | `e2e.yml` | Yes (for E2E) | Exam admin email (default: `e2e-admin@test.scholarpath.local`). |
| `E2E_ADMIN_PASSWORD` | `e2e.yml` | Yes (for E2E) | Exam admin password. |
| `E2E_SCHOOL_SLUG` | `e2e.yml` | Yes (for E2E) | Test school slug (default: `e2e-school`). |
| `E2E_SCHOOL_ADMIN_EMAIL` | `e2e.yml` | Yes (for E2E) | School admin email (default: `e2e-school-admin@test.scholarpath.local`). |
| `E2E_SCHOOL_ADMIN_PASSWORD` | `e2e.yml` | Yes (for E2E) | School admin password. |
| `E2E_SCHOOL_TEACHER_EMAIL` | `e2e.yml` | Yes (for E2E) | School teacher email (default: `e2e-school-teacher@test.scholarpath.local`). |
| `E2E_SCHOOL_TEACHER_PASSWORD` | `e2e.yml` | Yes (for E2E) | School teacher password. |
| `E2E_SCHOOL_STUDENT_ROLL` | `e2e.yml` | Yes (for E2E) | School student roll number (default: `101`). |
| `E2E_SCHOOL_STUDENT_PIN` | `e2e.yml` | Yes (for E2E) | School student 6-digit PIN (default: `123456`). |
| `VITE_API_URL` | `ci.yml` | Optional | Optional build-time API URL; CI falls back to a dummy URL on PRs. |
| `VITE_SUPABASE_URL` | `ci.yml` | Optional | Optional build-time Supabase URL; CI falls back to a dummy URL on PRs. |
| `VITE_SUPABASE_ANON_KEY` | `ci.yml` | Optional | Optional build-time Supabase anon key; CI falls back to a dummy key on PRs. |

---

## 4. Inspecting Playwright Reports, Screenshots & Traces

Every run of `e2e.yml` (whether it passes or fails, via `if: always()`) uploads two artifacts retained for **14 days**:

1. **`playwright-report`** (`frontend/playwright-report/`) — Interactive HTML test report.
2. **`playwright-test-results`** (`frontend/test-results/`) — Raw failure screenshots, video recordings, and `.zip` Playwright trace files.

### Viewing a Report Locally
1. Open the failed or completed run in **GitHub → Actions → E2E (Playwright)**.
2. Scroll to the **Artifacts** section at the bottom of the run summary and download `playwright-report` (and `playwright-test-results` if needed).
3. Unzip the archive and open it with Playwright's built-in viewer:

```bash
# View the interactive HTML report
unzip playwright-report.zip -d /tmp/pw-report
npx --prefix frontend playwright show-report /tmp/pw-report

# Or open an individual failure trace directly (step-by-step DOM snapshots, console & network logs)
unzip playwright-test-results.zip -d /tmp/pw-results
npx --prefix frontend playwright show-trace /tmp/pw-results/<test-folder>/trace.zip
```

You can also open any `trace.zip` directly in your browser at [trace.playwright.dev](https://trace.playwright.dev) (processed locally in the browser; nothing is uploaded).
