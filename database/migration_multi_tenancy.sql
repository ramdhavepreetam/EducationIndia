-- ============================================================================
-- Multi-tenancy: schools, school staff, school students — ADR-015
--
-- Additive and idempotent. Safe on existing data:
--   * new tables only;
--   * new NULLABLE school_id columns with no default (metadata-only change,
--     no table rewrite); NULL = B2C user, which is every existing row;
--   * no backfill, no column drops, no changes to existing columns.
--
-- RLS policies for these tables live in migration_multi_tenancy_rls.sql.
-- ============================================================================

-- ---------------------------------------------------------------------------
-- 1. schools — one row per tenant. slug is the subdomain.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS schools (
    id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name             TEXT NOT NULL,
    slug             VARCHAR(40) NOT NULL UNIQUE
                     CHECK (slug ~ '^[a-z0-9](?:[a-z0-9-]{1,38}[a-z0-9])$')
                     CHECK (slug NOT IN ('www', 'api', 'app', 'admin', 'mail', 'static', 'staging', 'dev')),
    logo_url         TEXT,
    primary_color    VARCHAR(7) DEFAULT '#1B3A6B'
                     CHECK (primary_color IS NULL OR primary_color ~ '^#[0-9A-Fa-f]{6}$'),
    secondary_color  VARCHAR(7) DEFAULT '#F59E0B'
                     CHECK (secondary_color IS NULL OR secondary_color ~ '^#[0-9A-Fa-f]{6}$'),
    contact_name     TEXT,
    contact_phone    TEXT,
    status           VARCHAR(10) NOT NULL DEFAULT 'pilot'
                     CHECK (status IN ('pilot', 'active', 'inactive')),
    pilot_start      DATE,
    pilot_end        DATE,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (pilot_end IS NULL OR pilot_start IS NULL OR pilot_end >= pilot_start)
);

-- ---------------------------------------------------------------------------
-- 2. school_members — staff (auth users) attached to exactly one school.
--    user_profiles.role stays 'teacher' for all staff; the school-level role
--    lives here. This avoids ALTER TYPE user_role ADD VALUE, which Postgres
--    cannot reverse.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS school_members (
    id          SERIAL PRIMARY KEY,
    school_id   UUID NOT NULL REFERENCES schools(id) ON DELETE CASCADE,
    user_id     UUID NOT NULL UNIQUE REFERENCES user_profiles(id) ON DELETE CASCADE,
    role        VARCHAR(20) NOT NULL CHECK (role IN ('school_admin', 'teacher')),
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_school_members_school ON school_members(school_id);

-- ---------------------------------------------------------------------------
-- 3. school_batches — grouping for the teacher dashboard.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS school_batches (
    id          SERIAL PRIMARY KEY,
    school_id   UUID NOT NULL REFERENCES schools(id) ON DELETE CASCADE,
    name        TEXT NOT NULL,
    std_class   SMALLINT NOT NULL CHECK (std_class IN (5, 8)),
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (school_id, name)
);

-- ---------------------------------------------------------------------------
-- 4. school_students — roll numbers + login lockout state.
--    The PIN is never stored here (or anywhere readable); see ADR-015.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS school_students (
    user_id        UUID PRIMARY KEY REFERENCES user_profiles(id) ON DELETE CASCADE,
    school_id      UUID NOT NULL REFERENCES schools(id) ON DELETE CASCADE,
    batch_id       INT REFERENCES school_batches(id) ON DELETE SET NULL,
    roll_number    VARCHAR(30) NOT NULL,
    parent_phone   TEXT,
    failed_logins  SMALLINT NOT NULL DEFAULT 0,
    locked_until   TIMESTAMPTZ,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (school_id, roll_number)
);
CREATE INDEX IF NOT EXISTS idx_school_students_batch ON school_students(batch_id);

-- ---------------------------------------------------------------------------
-- 5. Nullable school_id on tables holding learner data. NULL = B2C.
--    responses has no column: its RLS goes through the parent attempt.
--    Results live on attempts (JSONB); question_stats / exam_stats are
--    global aggregates with no learner data.
-- ---------------------------------------------------------------------------
ALTER TABLE user_profiles    ADD COLUMN IF NOT EXISTS school_id UUID REFERENCES schools(id);
ALTER TABLE child_profiles   ADD COLUMN IF NOT EXISTS school_id UUID REFERENCES schools(id);
ALTER TABLE attempts         ADD COLUMN IF NOT EXISTS school_id UUID REFERENCES schools(id);
ALTER TABLE exam_assignments ADD COLUMN IF NOT EXISTS school_id UUID REFERENCES schools(id);

-- Partial indexes: B2C rows (school_id NULL) are not indexed at all.
CREATE INDEX IF NOT EXISTS idx_user_profiles_school    ON user_profiles(school_id)    WHERE school_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_child_profiles_school   ON child_profiles(school_id)   WHERE school_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_attempts_school         ON attempts(school_id, submitted_at DESC) WHERE school_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_exam_assignments_school ON exam_assignments(school_id) WHERE school_id IS NOT NULL;

-- ---------------------------------------------------------------------------
-- 6. Derive school_id on insert from the learner, so application code can't
--    forget it or set it wrongly. B2C learners have NULL → row stays NULL.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION set_attempt_school_id() RETURNS TRIGGER AS $$
BEGIN
    IF NEW.student_id IS NOT NULL THEN
        SELECT school_id INTO NEW.school_id FROM user_profiles WHERE id = NEW.student_id;
    ELSIF NEW.child_profile_id IS NOT NULL THEN
        SELECT school_id INTO NEW.school_id FROM child_profiles WHERE id = NEW.child_profile_id;
    ELSE
        NEW.school_id := NULL;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp;

DROP TRIGGER IF EXISTS set_attempt_school_id_trigger ON attempts;
CREATE TRIGGER set_attempt_school_id_trigger
    BEFORE INSERT ON attempts
    FOR EACH ROW EXECUTE FUNCTION set_attempt_school_id();

CREATE OR REPLACE FUNCTION set_assignment_school_id() RETURNS TRIGGER AS $$
BEGIN
    SELECT school_id INTO NEW.school_id FROM user_profiles WHERE id = NEW.student_id;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp;

DROP TRIGGER IF EXISTS set_assignment_school_id_trigger ON exam_assignments;
CREATE TRIGGER set_assignment_school_id_trigger
    BEFORE INSERT ON exam_assignments
    FOR EACH ROW EXECUTE FUNCTION set_assignment_school_id();

-- ---------------------------------------------------------------------------
-- 7. Entitlement: a school student has full access while the school is
--    active, or a pilot inside its pilot window. Used by access_control.py.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION school_grants_access(p_user_id UUID) RETURNS BOOLEAN AS $$
    SELECT EXISTS (
        SELECT 1
        FROM user_profiles up
        JOIN schools s ON s.id = up.school_id
        WHERE up.id = p_user_id
          AND up.is_active = true
          AND (
                s.status = 'active'
             OR (s.status = 'pilot'
                 AND (s.pilot_start IS NULL OR s.pilot_start <= current_date)
                 AND (s.pilot_end   IS NULL OR s.pilot_end   >= current_date))
          )
    );
$$ LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp;
