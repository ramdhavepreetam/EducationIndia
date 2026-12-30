# ScholarPath — Agent Rules & Project Knowledge
# Keep this file lean (~6 KB) so every prompt stays token-efficient.
# Detailed guides live in docs/ — read them only when working on that area.

## What This Project Is

Bilingual (**English + Marathi**, Hindi-ready) online exam-prep portal for **Maharashtra MSCE Scholarship Exams (Std 5 & 8)** serving:
- **B2C families:** Parent accounts, up to 2 child profiles (`child_profiles`, ADR-013), Razorpay Season Pass (`ADR-014`).
- **B2B schools:** Multi-tenant branded portals (`<slug>.domain` or `?school=<slug>`), bulk CSV onboarding, roll-number + 6-digit PIN login, batch assignments, weekly EN/MR summaries (`ADR-015`).

**Stack:** Python 3.11 + FastAPI + SQLAlchemy 2.0 async + Alembic (Google Cloud Run) · PostgreSQL + Supabase Auth (ES256 JWKS) · React 18 + Vite + Tailwind 3 + Zustand + react-i18next (Firebase Hosting) · Razorpay · R2/Cloudinary/Local media · Pytest + Vitest + Playwright E2E + GitHub Actions CI.

---

## Architecture & Hard Boundaries (ADR-002)

### Backend Modules (`/backend/app/modules/`)

| Module | Owns | Hard Rules |
|---|---|---|
| `auth` | Auth verification only (no tables) | JWT proves identity (`sub`) only; load trusted `role` & `is_active` from `user_profiles`, NEVER `user_metadata`. Lazy JWKS refresh via `refresh_jwks_keys()`. |
| `user` | `user_profiles`, `child_profiles`, `parent_student_links` | Parent access verifies `child_profiles` ownership. Max 2 active children per parent. |
| `catalog` | `exam_boards`, `exam_categories`, `exam_events`, `exams`, `sections`, `topics` | Use `get_active_exam()` for student exam start. Block publish if `v_paper_health` has blockers unless `force=true`. |
| `question` | `questions`, `options`, `question_contexts` | **ADR-012 SECURITY BOUNDARY:** Active exam delivery MUST query `v_exam_questions` + `QuestionDeliverySchema` (never `correct_option`, `correct_options`, `is_correct`, explanations, hints). Review MUST verify ownership + `status == 'submitted'` + `question.exam_id == attempt.exam_id`. Set `Option.is_correct` explicitly in `bulk_insert`. |
| `attempt` | `attempts`, `responses`, `exam_assignments` | Raw storage & state machine only — NO scoring logic. Verify `question.exam_id == attempt.exam_id` on save and `assignment.exam_id == request.exam_id` on start. Use `SELECT ... FOR UPDATE SKIP LOCKED` on submit. |
| `analysis` | No tables (read-only) | Pure functions in `scorer.py` / `recommender.py` — NO DB writes. Skip `is_cancelled` in score AND time analysis. Never rely on `responses.is_correct` (may be NULL); compare against `v_exam_answers`. Gate both `parent` and B2C `student` via `shared/access_control.py` (`school_access` passes). |
| `media` | `media_files` | Swap providers via `MEDIA_PROVIDER` (`r2`/`cloudinary`/`local`). Enforce magic-byte MIME check & `realpath` containment. |
| `payment` | `subscription_plans`, `subscription_plan_entitlements`, `subscriptions`, `payments`, `app_settings` | Verify Razorpay HMAC with `hmac.compare_digest`. `activate_subscription` MUST guard `status = 'pending'` (blocks replay). `refund.created` webhook MUST cancel linked subscription. |
| `school` | `schools`, `school_members`, `school_batches`, `school_students` | **ADR-015:** `tenant_guard` enforces membership & blocks `inactive` schools. School reads use `get_tenant_db` (Postgres RLS as caller) AND filter `school_id`. `school_id` on `attempts`/`exam_assignments` is set by DB trigger, never app code. Rate-limit `student-login`. |
| `teacher` | Legacy B2C independent teachers | Block `school_members` (`require_independent_teacher`). Scope strictly to B2C students (`school_id IS NULL`). Never hijack another teacher's or school's assignment. |
| `admin` | No tables | Orchestrator only — zero business logic; delegate to module services. |

### Frontend Modules (`/frontend/src/modules/`)
`auth`, `user`, `attempt`, `analysis`, `dashboard`, `parent`, `payment`, `school`, `teacher`, `admin`.
- Import cross-module exports via barrel `index.js` (ADR-010).
- All UI strings must exist in **both** `src/locales/en.json` and `src/locales/mr.json` (enforced by `i18nParity.test.js`).
- Keep `LandingPage`, `jsPDF`/`html2canvas`, and Razorpay SDK lazy-loaded (mobile performance).

---

## Non-Negotiable Engineering Rules

- **NEVER** query `correct_option` or `v_exam_answers` in active exam delivery endpoints.
- **NEVER** put DB queries in routers; keep SQL in `repository.py` and orchestration in `service.py`.
- **NEVER** share one SQLAlchemy `AsyncSession` across `asyncio.gather()` — run queries sequentially.
- **NEVER** re-open direct PostgREST DML (`INSERT/UPDATE/DELETE`) on private tables (`0009` & `0012` revoke them; FastAPI owns all writes).
- **NEVER** change `*_en` / `*_mr` multilingual column names (breaking API contract).
- **NEVER** update `question_stats`, `exam_assignments.attempts_used`, or `school_id` in app code — DB triggers own them.
- **Schema changes:** Always add an Alembic revision under `backend/alembic/versions/` wrapping an idempotent SQL file in `database/` (current head: `0012_security_hardening`). Run `alembic upgrade head` **before** deploying backend code.

---

## Token-Saving Workflow (Use NervaPack First for Broad Lookups)

This repo maintains an offline AST + vector knowledge graph in `.nervapack/`.
- Before reading 5+ files for broad *"where is X?"* or *"what depends on Y?"* questions, run:
  ```bash
  nervapack query "your question"
  nervapack dependencies <path>
  ```
- For exact line edits or single-symbol lookup, prefer `git grep` + `read_file` directly.
- After large multi-file commits, refresh the graph with `nervapack sync`.

---

## Quick Commands

```bash
# Backend dev & tests
DEBUG=true PYTHONPATH=backend backend/.venv/bin/uvicorn app.main:app --reload --port 8000
PYTHONPATH=backend backend/.venv/bin/pytest backend/ -q --ignore=backend/tests/rls

# Frontend dev, unit tests, build & E2E
cd frontend && npm run dev
cd frontend && npm test -- --run && npm run build
cd frontend && E2E_BASE_URL=https://scholarpath-app.web.app npm run test:e2e:smoke

# Migrations & Deploy
cd backend && .venv/bin/alembic upgrade head
gcloud run deploy scholarpath-backend --source backend --region us-central1 --quiet
cd frontend && firebase deploy --only hosting
```

---

## Project Tracker (Required After Shipped Changes)

After merging & deploying a feature (never mark `done` before deploy/verification):
1. Update `project-tracker/features.json` and `project-tracker/events.json`.
2. Run `python3 project-tracker/build.py`.

## Documentation Pointers (Read Only When Needed)

- Product & all user flows: `docs/PRODUCT_GUIDE.md`
- Architecture, env vars & deploy runbook: `docs/OPERATIONS_AND_DEPLOYMENT.md`
- Automated testing, Option A test DB & CI: `docs/AUTOMATED_TESTING.md`
- Multi-tenancy & Cloudflare subdomains: `docs/MULTI_TENANCY.md`
- Alembic migration ledger: `docs/DATABASE_MIGRATIONS.md`
- PDF/JSON question import: `docs/QUESTION_IMPORT.md` · Vendor spec: `docs/vendor/QUESTION_PAPER_SPEC.md`
- Architecture Decision Records: `docs/adr/ADR-001..ADR-015`
