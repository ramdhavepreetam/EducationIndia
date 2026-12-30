# ScholarPath

ScholarPath is a bilingual (**English + Marathi**) online exam-preparation platform for **Maharashtra MSCE Scholarship Examinations (5th & 8th Standard)**, serving both **B2C families** (parents + child profiles + Razorpay) and **B2B multi-tenant school portals** (branded subdomains, bulk CSV onboarding, roll-number + PIN login, batch test assignments, and bilingual weekly reports).

- **Live B2C App:** https://scholarpath-app.web.app
- **Demo School Portal:** https://scholarpath-app.web.app/?school=demo-school
- **Backend API (Cloud Run):** https://scholarpath-backend-aceranzi2a-uc.a.run.app

---

## Documentation

All active documentation lives in `docs/` with one clear owner per topic:

| Document | Audience | What It Covers |
| --- | --- | --- |
| [docs/PRODUCT_GUIDE.md](docs/PRODUCT_GUIDE.md) | **Everyone** (parents, students, schools, admins, evaluators) | Product overview, MSCE Paper I & II format, B2C vs. School portals, role permissions, step-by-step user guides, access rules, troubleshooting & FAQ |
| [docs/OPERATIONS_AND_DEPLOYMENT.md](docs/OPERATIONS_AND_DEPLOYMENT.md) | Engineers & operators | System architecture, module map, env vars, local dev setup, Alembic workflow, Cloud Run & Firebase deploy runbook, school onboarding, security summary |
| [docs/AUTOMATED_TESTING.md](docs/AUTOMATED_TESTING.md) | QA & engineers | 4-layer automated testing (Pytest, Vitest, Playwright Desktop + Mobile E2E, PostgreSQL RLS), Option A test Supabase setup, `scripts/e2e_seed.py`, and GitHub Actions CI |
| [docs/MULTI_TENANCY.md](docs/MULTI_TENANCY.md) | School operators & engineers | Tenant resolution (`?school=` / subdomains), `scripts/create_school.py`, Cloudflare wildcard hosting, and RLS isolation tests |
| [docs/DATABASE_MIGRATIONS.md](docs/DATABASE_MIGRATIONS.md) | Backend engineers | Alembic migration workflow and full `0001`–`0012` revision chain |
| [docs/QUESTION_IMPORT.md](docs/QUESTION_IMPORT.md) | Exam admins & content engineers | Hybrid PDF question importer (`pdf_importer.py`), R2 image crop workflow, cancelled questions, and JSON bulk import |
| [docs/vendor/QUESTION_PAPER_SPEC.md](docs/vendor/QUESTION_PAPER_SPEC.md) | External content vendors | Standalone JSON specification and validator (`docs/vendor/check_paper.py`) for MSCE question papers |
| [docs/adr/](docs/adr/) | Architects & engineers | Architecture Decision Records (`ADR-001` through `ADR-015`) |

---

## Tech Stack

| Layer | Technology |
| --- | --- |
| **Backend** | Python 3.11, FastAPI, SQLAlchemy 2.0 (asyncpg), Pydantic v2, Alembic |
| **Database & Auth** | PostgreSQL + Supabase Auth (Google + Email/Password + School Roll/PIN, ES256 JWKS) |
| **Frontend** | React 18, Vite, Tailwind CSS 3, Zustand, react-i18next (EN + MR, Noto Sans Devanagari) |
| **Payments** | Razorpay (Orders, HMAC verify, Webhooks, manual admin grants) |
| **Media** | Provider pattern (`MEDIA_PROVIDER`: `r2` / `cloudinary` / `local`) |
| **Hosting** | Firebase Hosting (frontend) + Google Cloud Run (backend) |
| **Testing & CI** | Pytest (370), Vitest (55), Playwright Desktop + Mobile E2E (30), PostgreSQL RLS (13), GitHub Actions |

---

## Repository Structure

```text
scholarpath/
├── backend/              FastAPI app (vertical-slice modules), Alembic migrations, Dockerfile, pytest suite
├── frontend/             React/Vite SPA, Vitest unit tests, Playwright E2E suite, Firebase Hosting config
├── database/             SQL migrations & RLS/security hardening scripts
├── docs/                 Active product, operations, testing, multi-tenancy, import, vendor & ADR docs
├── scripts/              Operational CLIs (create_school.py, e2e_seed.py)
├── project-tracker/      Progress tracker data & dashboard builder (project-tracker/README.md)
├── archive/              Superseded one-off historical import scripts (archive/README.md)
└── .github/workflows/    CI (PR/main), Nightly E2E, and 6-hour Keepalive & Live Smoke workflows
```

---

## Quick Start (Local Development)

```bash
# 1. Backend API (http://localhost:8000, Swagger at /docs)
DEBUG=true PYTHONPATH=backend backend/.venv/bin/uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# 2. Frontend SPA (http://localhost:5173 | School portal: http://localhost:5173/?school=demo-school)
cd frontend && npm install && npm run dev
```

### Run Automated Tests

```bash
# Backend unit & security tests
PYTHONPATH=backend backend/.venv/bin/pytest backend/ -q --ignore=backend/tests/rls

# Frontend unit, component & i18n parity tests
cd frontend && npm test -- --run

# Playwright E2E smoke tests (Desktop Chrome + Mobile Pixel 5)
cd frontend && E2E_BASE_URL=https://scholarpath-app.web.app npm run test:e2e:smoke
```

See [docs/OPERATIONS_AND_DEPLOYMENT.md](docs/OPERATIONS_AND_DEPLOYMENT.md) for environment variables, Alembic migrations, and Cloud Run / Firebase deployment steps.
