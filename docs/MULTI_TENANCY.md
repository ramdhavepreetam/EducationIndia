# Multi-tenancy (school portals) — setup & operations

Design rationale: [ADR-015](adr/ADR-015-multi-tenancy-schools.md).
Throughout, `scholarpath.example` stands for your real root domain.

```
scholarpath.example              → B2C site (parents), unchanged
jnana-prabodhini.scholarpath.example → that school's branded portal
api: your Cloud Run / Render URL → one backend for everyone
```

---

## 1. How a tenant resolves

Frontend (`frontend/src/config/tenant.js`), first match wins:

1. `?school=<slug>` in the URL. Remembered for the browser tab, so local dev
   only needs it once. `?school=` (empty) clears it.
2. `VITE_TENANT_OVERRIDE=<slug>` in `frontend/.env.local`.
3. Subdomain `<slug>.<VITE_TENANT_ROOT_DOMAIN>`.
4. Otherwise: root B2C site.

On a portal the app loads `GET /api/schools/by-slug/<slug>` (name, logo, two
colours — nothing else) **before first paint**, applies the colours, and sends
`X-Tenant-Slug: <slug>` on every API call.

Backend (`backend/app/modules/school/dependencies.py`):

- Tenant = `X-Tenant-Slug` header, else the `Origin` header's subdomain of
  `TENANT_ROOT_DOMAIN`.
- `/api/school/*` endpoints require a tenant **and** that the caller belongs to
  that school (looked up in `school_members` / `school_students`) → else 403.
- `tenant_guard` (app-wide): on any portal request carrying a token, the caller
  must belong to that school (platform admins excepted). Root-domain requests are
  untouched.
- School reads run under Postgres RLS as the caller (`get_tenant_db`).

---

## 2. Local development

```bash
# backend/.env (or repo-root .env) — add:
STUDENT_PIN_PEPPER=<python -c "import secrets; print(secrets.token_hex(32))">
TENANT_ROOT_DOMAIN=            # empty is fine locally
```

Then open `http://localhost:5173/?school=<slug>`, or set
`VITE_TENANT_OVERRIDE=<slug>` in `frontend/.env.local`. Open
`http://localhost:5173/?school=` to go back to the B2C site.

---

## 3. Create a school (manual, no admin panel)

**Apply migrations first** (once per environment):

```bash
cd backend && .venv/bin/alembic upgrade head      # 0010_multi_tenancy, 0011_multi_tenancy_rls
```

**Create the school + first admin** (creates the admin's login if needed):

```bash
PYTHONPATH=backend backend/.venv/bin/python scripts/create_school.py \
  --name "Jnana Prabodhini Prashala" --slug jnana-prabodhini \
  --admin-email principal@example.org --admin-name "Asha Kulkarni" \
  --primary-color "#7A1F2B" --secondary-color "#E0A526" \
  --logo-url "https://…/logo.png" \
  --contact-name "Asha Kulkarni" --contact-phone 9876543210 \
  --status pilot --pilot-start 2027-01-05 --pilot-end 2027-03-31 \
  --dry-run          # remove to actually write
```

Add teachers with repeated `--teacher-email x --teacher-name "Y"` pairs. New
users get a temporary password printed once; they change it under
Profile → Password.

If the admin already has an account, you can instead edit and run
`scripts/create_school.sql` in the Supabase SQL Editor.

Change status / pilot dates later (manual invoicing):

```sql
UPDATE schools SET status = 'active', pilot_end = NULL WHERE slug = 'jnana-prabodhini';
UPDATE schools SET status = 'inactive' WHERE slug = 'jnana-prabodhini';   -- cuts access
```

Learners get full exam access while the school is `active`, or `pilot` within
`pilot_start..pilot_end`. `inactive` blocks the portal and its school endpoints.

**Add students:** the school admin signs in on the portal → **Add students** →
uploads a CSV (`name, std, roll_number, batch, parent_phone`; template on the
page) → checks the preview → creates logins → **downloads the PIN sheet** (shown
once). Lost PIN: batch page → **Reset PIN**.

---

## 4. Hosting: Cloudflare (wildcard subdomains)

Firebase Hosting can't serve wildcard subdomains, so the frontend moves to
Cloudflare. Recommended: deploy the built SPA as a **Worker with static assets**
(static asset requests are free on the Workers free plan; check current limits
on Cloudflare's pricing page before launch).

### 4.1 DNS (domain's nameservers on Cloudflare)

| Type | Name | Content | Proxy |
| --- | --- | --- | --- |
| `AAAA` | `@` | `100::` | Proxied (orange) |
| `AAAA` | `*` | `100::` | Proxied (orange) |
| `AAAA` | `www` | `100::` | Proxied (orange) |

`100::` is the standard placeholder for "handled by a Worker route". The `*`
record covers every school slug; the backend `api` host stays as its own record
if you use a custom API domain.

### 4.2 Worker config

`frontend/wrangler.jsonc` (copy from `frontend/wrangler.example.jsonc`, set
your domain):

```jsonc
{
  "name": "scholarpath-web",
  "compatibility_date": "2026-11-01",
  "assets": { "directory": "./dist", "not_found_handling": "single-page-application" },
  "routes": [
    { "pattern": "scholarpath.example/*",   "zone_name": "scholarpath.example" },
    { "pattern": "*.scholarpath.example/*", "zone_name": "scholarpath.example" }
  ]
}
```

Build + deploy:

```bash
cd frontend
VITE_API_URL=https://<backend-url> \
VITE_TENANT_ROOT_DOMAIN=scholarpath.example \
VITE_SUPABASE_URL=… VITE_SUPABASE_ANON_KEY=… \
npm run build
npx wrangler deploy
```

(Or connect the repo in the Cloudflare dashboard → Workers & Pages with build
command `npm run build`, root `frontend`, and the same env vars.)

*Alternative:* Cloudflare Pages for the apex + a tiny proxy Worker on
`*.scholarpath.example/*` that rewrites the hostname to `<project>.pages.dev`.
Works, but every portal request counts against Worker request limits.

### 4.3 Backend env (Cloud Run / Render)

```bash
FRONTEND_URL=https://scholarpath.example
TENANT_ROOT_DOMAIN=scholarpath.example          # enables CORS for *.scholarpath.example
STUDENT_PIN_PEPPER=<64 hex chars, secret>        # never change casually: invalidates all PINs
STUDENT_EMAIL_DOMAIN=students.scholarpath.internal
```

**Order matters:** run `alembic upgrade head` *before* deploying this backend
version — `access_control` calls `school_grants_access()` on every exam start.

### 4.4 Supabase Auth

Authentication → URL Configuration → add redirect URLs:

```
https://scholarpath.example/**
https://*.scholarpath.example/**
```

Email provider must stay enabled (school students sign in by email+password under
the hood). No SMTP is needed for students — their accounts are created confirmed.

---

## 5. Isolation tests (RLS)

They run against a **separate Supabase project** used only for tests — never
production. One-time setup of the test project:

1. Create a free Supabase project (e.g. `scholarpath-test`).
2. In its SQL Editor, apply `database/scholarpath_migration.sql` (baseline).
3. Point Alembic at it and upgrade:

```bash
cd backend
DATABASE_URL=postgresql+asyncpg://postgres.<test-ref>:<pw>@<host>:5432/postgres \
  .venv/bin/alembic stamp 0001_baseline
DATABASE_URL=… .venv/bin/alembic upgrade head
```

Run:

```bash
cd backend
RLS_TEST_DATABASE_URL=postgresql+asyncpg://postgres.<test-ref>:<pw>@<host>:5432/postgres \
  .venv/bin/pytest tests/rls -v
```

Each test builds two schools, staff, students and a B2C parent inside one
transaction and rolls it back. The suite refuses to run if
`RLS_TEST_DATABASE_URL` equals the app's `DATABASE_URL`, and skips (doesn't fail)
when the variable is unset, so the normal `pytest` run stays offline.

What it proves:

- school A staff can't read school B students, attempts, responses, batches,
  members, or the school row — and vice versa;
- school staff can't read B2C profiles, child profiles or attempts;
- a B2C parent sees no school data and still sees their own child;
- a school student sees only their own rows and can't write school tables;
- `school_id` is derived by trigger and can't be spoofed on insert;
- the dashboard SQL returns nothing for another school even if the app layer
  asked for it.
