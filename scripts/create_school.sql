-- ============================================================================
-- Create a school + attach an EXISTING auth user as its first school admin.
-- (ADR-015) Run in the Supabase SQL Editor.
--
-- Prefer scripts/create_school.py — it also creates the admin's login.
-- Use this file when the admin already has an account (e.g. they signed up on
-- the main site, or you created them under Authentication → Users).
--
-- Edit the values in the DECLARE section, then run. It is a single statement:
-- if anything fails (slug taken, email not found, user already in a school)
-- it raises and nothing is written.
-- ============================================================================
DO $$
DECLARE
    v_name            text := 'Jnana Prabodhini Prashala';
    v_slug            text := 'jnana-prabodhini';       -- becomes the subdomain
    v_logo_url        text := NULL;
    v_primary_color   text := '#1B3A6B';
    v_secondary_color text := '#F59E0B';
    v_contact_name    text := 'Asha Kulkarni';
    v_contact_phone   text := '9876543210';
    v_status          text := 'pilot';                  -- pilot | active | inactive
    v_pilot_start     date := DATE '2027-01-05';
    v_pilot_end       date := DATE '2027-03-31';
    v_admin_email     text := 'principal@example.org';
    v_admin_name      text := 'Asha Kulkarni';

    v_admin_id  uuid;
    v_school_id uuid;
BEGIN
    SELECT id INTO v_admin_id FROM auth.users WHERE lower(email) = lower(v_admin_email);
    IF v_admin_id IS NULL THEN
        RAISE EXCEPTION 'No auth user with email %. Create the user first (or use create_school.py).', v_admin_email;
    END IF;
    IF EXISTS (SELECT 1 FROM school_members WHERE user_id = v_admin_id) THEN
        RAISE EXCEPTION '% already belongs to a school', v_admin_email;
    END IF;

    INSERT INTO schools (name, slug, logo_url, primary_color, secondary_color,
                         contact_name, contact_phone, status, pilot_start, pilot_end)
    VALUES (v_name, v_slug, v_logo_url, v_primary_color, v_secondary_color,
            v_contact_name, v_contact_phone, v_status, v_pilot_start, v_pilot_end)
    RETURNING id INTO v_school_id;

    INSERT INTO user_profiles (id, full_name) VALUES (v_admin_id, v_admin_name)
    ON CONFLICT (id) DO NOTHING;
    UPDATE user_profiles
    SET role = 'teacher', full_name = v_admin_name, is_onboarded = true
    WHERE id = v_admin_id;

    INSERT INTO school_members (school_id, user_id, role)
    VALUES (v_school_id, v_admin_id, 'school_admin');

    RAISE NOTICE 'Created school % (%) with admin %', v_slug, v_school_id, v_admin_email;
END $$;
