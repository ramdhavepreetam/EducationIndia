-- ============================================================================
-- Security hardening — 2026-12-29
--
-- Closes critical PostgREST privilege escalation & tampering vectors and
-- restores search_path hardening regressed by migration 0007:
--
--   1. Revoke direct PostgREST DML (INSERT/UPDATE/DELETE/TRUNCATE) on all
--      application tables from `anon` and `authenticated`, and drop unsafe
--      client-side write RLS policies (`"Users update own profile"`,
--      `"Parents manage their own links"`, `"Students update own ongoing attempts"`,
--      `"Students manage own responses"`).
--      Background: the frontend uses supabase-js ONLY for Auth and routes all
--      data through FastAPI (which connects as table owner `postgres`, or uses
--      `get_tenant_db` strictly for SELECT queries under RLS). Leaving UPDATE on
--      `user_profiles` open allowed any authenticated user with the public anon
--      key to self-escalate `role = 'super_admin'` or spoof `school_id`.
--
--   2. Restore `SET search_path = public, pg_temp` on `public.sync_correct_option()`
--      which was wiped when migration 0007 ran CREATE OR REPLACE FUNCTION
--      without SET search_path.
--
--   3. Repair any `options.is_correct` rows left `false` by bulk/PDF imports
--      (where `sync_correct_option_trigger` fired on Question insert before
--      Option rows existed).
--
-- Idempotent: safe to re-run.
-- ============================================================================

-- ---------------------------------------------------------------------------
-- 1. Lock down direct PostgREST writes (and anon reads of private tables)
-- ---------------------------------------------------------------------------
REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON TABLE
    public.user_profiles,
    public.child_profiles,
    public.parent_student_links,
    public.attempts,
    public.responses,
    public.exam_assignments,
    public.notifications,
    public.subscriptions,
    public.payments,
    public.subscription_plans,
    public.subscription_plan_entitlements,
    public.app_settings,
    public.media_files,
    public.enquiries,
    public.question_stats,
    public.exam_stats
FROM anon, authenticated;

REVOKE SELECT ON TABLE
    public.user_profiles,
    public.child_profiles,
    public.parent_student_links,
    public.attempts,
    public.responses,
    public.exam_assignments,
    public.notifications,
    public.subscriptions,
    public.payments,
    public.media_files,
    public.enquiries
FROM anon;

-- Drop unsafe write policies as defense-in-depth (all writes go through FastAPI).
DROP POLICY IF EXISTS "Users update own profile" ON public.user_profiles;
DROP POLICY IF EXISTS "Parents manage their own links" ON public.parent_student_links;
DROP POLICY IF EXISTS "Students update own ongoing attempts" ON public.attempts;
DROP POLICY IF EXISTS "Students manage own responses" ON public.responses;

-- Preserve read-only parent access to own legacy links if queried under RLS.
DROP POLICY IF EXISTS "Parents read their own links" ON public.parent_student_links;
CREATE POLICY "Parents read their own links"
ON public.parent_student_links
FOR SELECT
USING (parent_id = (SELECT auth.uid()) AND is_parent());

-- ---------------------------------------------------------------------------
-- 2. Restore search_path hardening on sync_correct_option() (0007 regression)
-- ---------------------------------------------------------------------------
ALTER FUNCTION public.sync_correct_option() SET search_path = public, pg_temp;

-- ---------------------------------------------------------------------------
-- 3. Repair options.is_correct for any previously bulk/PDF-imported questions
-- ---------------------------------------------------------------------------
UPDATE public.options o
SET is_correct = CASE
    WHEN COALESCE(q.is_cancelled, false) THEN false
    WHEN q.is_multi_select THEN (o.option_no = ANY(COALESCE(q.correct_options, ARRAY[]::smallint[])))
    ELSE (o.option_no = q.correct_option)
END
FROM public.questions q
WHERE o.question_id = q.id
  AND o.is_correct IS DISTINCT FROM (
      CASE
          WHEN COALESCE(q.is_cancelled, false) THEN false
          WHEN q.is_multi_select THEN (o.option_no = ANY(COALESCE(q.correct_options, ARRAY[]::smallint[])))
          ELSE (o.option_no = q.correct_option)
      END
  );
