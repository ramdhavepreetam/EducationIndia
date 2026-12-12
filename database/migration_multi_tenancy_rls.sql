-- ============================================================================
-- Multi-tenancy RLS — ADR-015
--
-- Every policy added to an EXISTING table requires a non-NULL school_id match
-- against the caller's own school. Permissive policies are OR'd together, so
-- these can only ever grant school staff access to school rows — they cannot
-- widen access to any B2C row (school_id IS NULL). Existing student / parent /
-- admin policies are not modified.
--
-- Helper functions are SECURITY DEFINER so policies on school_members can call
-- them without recursing into school_members' own RLS.
-- Idempotent: safe to re-run.
-- ============================================================================

-- ---------------------------------------------------------------------------
-- Helpers
-- ---------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION current_school_id() RETURNS UUID AS $$
    SELECT COALESCE(
        (SELECT school_id FROM school_members WHERE user_id = auth.uid()),
        (SELECT school_id FROM user_profiles  WHERE id      = auth.uid())
    );
$$ LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, auth, pg_temp;

CREATE OR REPLACE FUNCTION is_school_staff(p_school_id UUID) RETURNS BOOLEAN AS $$
    SELECT p_school_id IS NOT NULL AND EXISTS (
        SELECT 1 FROM school_members
        WHERE user_id = auth.uid() AND school_id = p_school_id
    );
$$ LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, auth, pg_temp;

CREATE OR REPLACE FUNCTION is_school_admin(p_school_id UUID) RETURNS BOOLEAN AS $$
    SELECT p_school_id IS NOT NULL AND EXISTS (
        SELECT 1 FROM school_members
        WHERE user_id = auth.uid() AND school_id = p_school_id AND role = 'school_admin'
    );
$$ LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, auth, pg_temp;

REVOKE ALL ON FUNCTION current_school_id()       FROM anon;
REVOKE ALL ON FUNCTION is_school_staff(UUID)     FROM anon;
REVOKE ALL ON FUNCTION is_school_admin(UUID)     FROM anon;
REVOKE ALL ON FUNCTION school_grants_access(UUID) FROM anon, authenticated;

-- ---------------------------------------------------------------------------
-- New tables: RLS on, anon closed, authenticated read-only via policies.
-- All writes go through the FastAPI backend after app-layer role checks.
-- ---------------------------------------------------------------------------
ALTER TABLE schools         ENABLE ROW LEVEL SECURITY;
ALTER TABLE school_members  ENABLE ROW LEVEL SECURITY;
ALTER TABLE school_batches  ENABLE ROW LEVEL SECURITY;
ALTER TABLE school_students ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON schools, school_members, school_batches, school_students FROM anon;
REVOKE ALL ON schools, school_members, school_batches, school_students FROM authenticated;
GRANT SELECT ON schools, school_members, school_batches, school_students TO authenticated;

DROP POLICY IF EXISTS "School members read own school" ON schools;
CREATE POLICY "School members read own school" ON schools FOR SELECT
    USING (id = current_school_id() OR is_admin());

DROP POLICY IF EXISTS "Staff read own school members" ON school_members;
CREATE POLICY "Staff read own school members" ON school_members FOR SELECT
    USING (is_school_staff(school_id) OR is_admin());

DROP POLICY IF EXISTS "Staff read own school batches" ON school_batches;
CREATE POLICY "Staff read own school batches" ON school_batches FOR SELECT
    USING (is_school_staff(school_id) OR is_admin());

DROP POLICY IF EXISTS "Staff read own school students" ON school_students;
CREATE POLICY "Staff read own school students" ON school_students FOR SELECT
    USING (is_school_staff(school_id) OR user_id = auth.uid() OR is_admin());

-- ---------------------------------------------------------------------------
-- Existing tables: additive staff-read policies scoped to the caller's school.
-- ---------------------------------------------------------------------------
DROP POLICY IF EXISTS "School staff read school profiles" ON user_profiles;
CREATE POLICY "School staff read school profiles" ON user_profiles FOR SELECT
    USING (school_id IS NOT NULL AND is_school_staff(school_id));

DROP POLICY IF EXISTS "School staff read school child profiles" ON child_profiles;
CREATE POLICY "School staff read school child profiles" ON child_profiles FOR SELECT
    USING (school_id IS NOT NULL AND is_school_staff(school_id));

DROP POLICY IF EXISTS "School staff read school attempts" ON attempts;
CREATE POLICY "School staff read school attempts" ON attempts FOR SELECT
    USING (school_id IS NOT NULL AND is_school_staff(school_id));

DROP POLICY IF EXISTS "School staff read school responses" ON responses;
CREATE POLICY "School staff read school responses" ON responses FOR SELECT
    USING (EXISTS (
        SELECT 1 FROM attempts a
        WHERE a.id = responses.attempt_id
          AND a.school_id IS NOT NULL
          AND is_school_staff(a.school_id)
    ));

DROP POLICY IF EXISTS "School staff read school assignments" ON exam_assignments;
CREATE POLICY "School staff read school assignments" ON exam_assignments FOR SELECT
    USING (school_id IS NOT NULL AND is_school_staff(school_id));
