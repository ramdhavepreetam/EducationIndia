# ScholarPath — Operations, Development & Deployment Runbook

This runbook covers everything an engineer or product operator needs to run ScholarPath locally, manage database migrations, onboard schools, and deploy to production.

---

## 1. System Architecture

```text
Frontend:  React 18 + Vite + Tailwind CSS + Zustand + react-i18next
           Hosted on Firebase Hosting (https://scholarpath-app.web.app)
           (Cloudflare Worker config ready in frontend/wrangler.example.jsonc for wildcard *.domain school portals)

Backend:   Python 3.11 + FastAPI + SQLAlchemy 2.0 (asyncpg) + Alembic
           Hosted on Google Cloud Run (us-central1, service: scholarpath-backend)
           URL: https://scholarpath-backend-aceranzi2a-uc.a.run.app

Database:  PostgreSQL + Auth on Supabase
           Alembic migration ledger (currently at 0012_security_hardening)

Payments:  Razorpay (Orders, Client HMAC Verify, Webhook backup)
Media:     Provider pattern via MEDIA_PROVIDER (local | cloudinary | r2)
```

### Backend Module Map (`backend/app/modules/`)
- `auth/` — Supabase JWT verification (ES256 via JWKS with cooldown-protected lazy refresh + HS256 fallback); loads trusted `role` and `is_active` from `user_profiles`.
- `user/` — User profiles, onboarding, avatar upload, password change, parent-owned child profiles (`ADR-013`), and Parent Dashboard APIs.
- `catalog/` — 4-level exam hierarchy (`exam_boards` → `exam_categories` → `exam_events` → `exams` → `sections` → `topics`) and paper health QA publishing.
- `question/` — Question bank, safe delivery (`v_exam_questions`), post-submit review (`v_exam_answers`), JSON/CSV bulk import, and PDF exam importer (`pdf_importer.py`).
- `attempt/` — Exam session lifecycle (`ongoing` → `submitted` | `expired` | `abandoned`), atomic response upserts (`ON CONFLICT DO UPDATE`), and `SELECT ... FOR UPDATE SKIP LOCKED` submission locking.
- `analysis/` — Pure-function scoring (`scorer.py`), topic/section/time breakdowns, recommendations (`recommender.py`), and wrong-answer summaries.
- `payment/` — Scoped subscription plans, Razorpay orders, HMAC verification (strictly `status = 'pending'`), webhook handler (capture, fail, refund cancellation).
- `media/` — Provider-agnostic image upload/delete (`LocalProvider`, `CloudinaryProvider`, `R2Provider`) with magic-byte and path-containment checks.
- `school/` — Multi-tenancy (`ADR-015`): tenant resolution (`X-Tenant-Slug` / subdomain), `tenant_guard`, RLS-enforced reads (`get_tenant_db`), CSV student import, roll+PIN auth, batch management, and weekly summaries.
- `teacher/` — Legacy B2C independent-teacher assignments (strictly isolated from school staff and school students).
- `admin/` — Platform admin dashboards, publishing, settings, and subscription management.

---

## 2. Environment Variables

### Backend (`.env` at repo root or Cloud Run env vars)
```bash
# Database & Supabase
DATABASE_URL=postgresql+asyncpg://postgres.<ref>:<password>@<host>:5432/postgres
SUPABASE_URL=https://<ref>.supabase.co
SUPABASE_JWT_SECRET=<jwt-secret>
SUPABASE_SERVICE_KEY=<service-role-key>

# App & CORS
DEBUG=false                                       # true locally, false in prod
FRONTEND_URL=https://scholarpath-app.web.app      # required in prod (no localhost)
TENANT_ROOT_DOMAIN=                               # e.g. scholarpath.in when custom domain is active
SECRET_KEY=<min-32-char-random-secret>

# School Multi-Tenancy (ADR-015)
STUDENT_PIN_PEPPER=<64-hex-chars>                 # NEVER rotate casually — invalidates all student PINs
STUDENT_EMAIL_DOMAIN=students.scholarpath.internal

# Media (ADR-007)
MEDIA_PROVIDER=r2                                 # local | cloudinary | r2
CLOUDINARY_URL=                                   # required if MEDIA_PROVIDER=cloudinary
R2_ACCOUNT_ID=                                    # required if MEDIA_PROVIDER=r2
R2_ACCESS_KEY_ID=
R2_SECRET_ACCESS_KEY=
R2_BUCKET_NAME=scolarpath
R2_PUBLIC_URL=

# Razorpay (ADR-014)
RAZORPAY_KEY_ID=rzp_live_xxx
RAZORPAY_KEY_SECRET=xxx
RAZORPAY_WEBHOOK_SECRET=xxx
```

### Frontend (`frontend/.env.local` for dev, `frontend/.env.production` for prod)
```bash
VITE_API_URL=http://localhost:8000                # prod: https://scholarpath-backend-aceranzi2a-uc.a.run.app
VITE_SUPABASE_URL=https://<ref>.supabase.co
VITE_SUPABASE_ANON_KEY=<publishable-anon-key>
VITE_APP_NAME=ScholarPath
VITE_DEFAULT_LANGUAGE=en
VITE_RAZORPAY_KEY_ID=rzp_xxx
VITE_TENANT_ROOT_DOMAIN=                          # optional: custom root domain for *.domain portals
VITE_TENANT_OVERRIDE=                             # optional dev helper: force a school slug locally
```

---

## 3. Local Development

### Start the Backend
```bash
DEBUG=true PYTHONPATH=backend backend/.venv/bin/uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```
- Swagger UI is available at `http://localhost:8000/docs` when `DEBUG=true` (disabled in production).

### Start the Frontend
```bash
cd frontend
npm install
npm run dev
```
- B2C site: `http://localhost:5173`
- School portal locally: `http://localhost:5173/?school=demo-school` (clear with `/?school=`).

### Run Tests
```bash
# Backend unit & security tests (offline, ~1-2s)
PYTHONPATH=backend backend/.venv/bin/pytest backend/ -q --ignore=backend/tests/rls

# Frontend unit & component tests
cd frontend && npm test -- --run

# Production frontend bundle check
cd frontend && npm run build

# Multi-tenant PostgreSQL RLS isolation tests (requires a SEPARATE test Supabase project)
RLS_TEST_DATABASE_URL="postgresql+asyncpg://..." backend/.venv/bin/pytest backend/tests/rls -v
```

---

## 4. Database Migrations (Alembic)

Alembic is the single migration ledger (`backend/alembic/versions/`). Always run migrations **before** deploying backend code that depends on new columns or functions.

```bash
cd backend

# Check current DB revision
.venv/bin/alembic current

# Apply all pending migrations
.venv/bin/alembic upgrade head
```

See [DATABASE_MIGRATIONS.md](DATABASE_MIGRATIONS.md) for the full `0001` → `0012` chain and fresh-database bootstrap instructions.

---

## 5. Production Deployment

### 5.1 Deploy Backend (Google Cloud Run)
`backend/.gcloudignore` excludes `.venv/` and test files so source uploads stay ~4 MB. `backend/Dockerfile` runs Uvicorn with `--proxy-headers --forwarded-allow-ips='*'` for Cloud Run's load balancer.

```bash
gcloud run deploy scholarpath-backend --source backend --region us-central1 --quiet
```
This builds the image in Google Cloud Build, creates a new Cloud Run revision, and preserves existing Cloud Run environment variables.

### 5.2 Deploy Frontend (Firebase Hosting)
```bash
cd frontend
npm run build
# Sanity-check that production API URL (not localhost) is baked into dist/
grep -o "localhost:8000\|scholarpath-backend" dist/assets/*.js | head -n 5
firebase deploy --only hosting
```

*(For wildcard school subdomains `*.yourdomain`, see [MULTI_TENANCY.md](MULTI_TENANCY.md#4-hosting-cloudflare-wildcard-subdomains) for Cloudflare Worker static asset deployment.)*

### 5.3 Post-Deploy Smoke Check
```bash
BASE="https://scholarpath-backend-aceranzi2a-uc.a.run.app"
curl -sS "$BASE/health"                                        # {"status":"ok","version":"1.0.0"}
curl -sS -o /dev/null -w "%{http_code}\n" "$BASE/api/catalog/boards"              # 200
curl -sS -o /dev/null -w "%{http_code}\n" "https://scholarpath-app.web.app"       # 200
```

### 5.4 Update Project Tracker
After merging and deploying changes:
1. Update `project-tracker/features.json` and `project-tracker/events.json`.
2. Rebuild the dashboard: `python3 project-tracker/build.py`.

---

## 6. Onboarding & Managing a School

Full multi-tenancy details live in [MULTI_TENANCY.md](MULTI_TENANCY.md). Quick commands:

```bash
# Dry-run first (remove --dry-run to write)
PYTHONPATH=backend backend/.venv/bin/python scripts/create_school.py \
  --name "School Name" --slug school-slug \
  --admin-email principal@school.org --admin-name "Principal Name" \
  --primary-color "#1B3A6B" --secondary-color "#FF6B35" \
  --status pilot --pilot-start 2027-01-05 --pilot-end 2027-03-31 \
  --dry-run
```

Update status later in Supabase SQL Editor:
```sql
UPDATE schools SET status = 'active', pilot_end = NULL WHERE slug = 'school-slug';
UPDATE schools SET status = 'inactive' WHERE slug = 'school-slug';
```

---

## 7. Security Architecture Summary

| Layer | Protection |
|---|---|
| **Answer Key Boundary (ADR-012)** | Active exam delivery reads `v_exam_questions` + `QuestionDeliverySchema` (never `correct_option`). Review requires attempt ownership + `status = 'submitted'` + `question.exam_id == attempt.exam_id`. |
| **PostgREST Hardening (`0009` + `0012`)** | Direct `anon`/`authenticated` DML (`INSERT/UPDATE/DELETE`) is revoked across private tables; `questions`/`options`/`question_contexts`/`v_exam_answers` have all grants revoked. Prevents direct client role escalation (`user_profiles.role`) or score tampering. |
| **School Multi-Tenancy (`ADR-015`)** | `tenant_guard` validates portal slug against DB membership and blocks `inactive` schools. School reads run under Postgres RLS (`get_tenant_db`). Legacy `/api/teacher/*` blocks school staff and scopes strictly to B2C students (`school_id IS NULL`). |
| **Auth & Tokens** | ES256 JWTs verified via Supabase JWKS with 60s-cooldown lazy refresh on key rotation/cold start; roles loaded from `user_profiles`, never JWT `user_metadata`. School PIN login is IP rate-limited (`30/min`) plus 5-attempt / 15-min lockout. |
| **Payments** | Razorpay HMAC-SHA256 verified with `hmac.compare_digest`; subscription activation requires `status = 'pending'` (blocks replay); `refund.created` webhook revokes active subscriptions. |
| **Media & Exports** | Magic-byte MIME verification, `realpath` path-traversal checks on local storage, allowlisted extensions on R2, and CSV formula-injection neutralization on exported PIN sheets. |
