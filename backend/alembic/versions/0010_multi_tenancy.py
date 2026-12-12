"""Multi-tenancy data model: schools, members, batches, school students,
nullable school_id on learner tables, school_id derivation triggers (ADR-015).

Additive only. NULL school_id = B2C, which is every pre-existing row.

Wraps database/migration_multi_tenancy.sql, which is idempotent.

Revision ID: 0010_multi_tenancy
Revises: 0009_security_advisor
Create Date: 2026-12-11
"""

from alembic import op

from alembic_helpers import execute_sql_script, sql_file

revision = "0010_multi_tenancy"
down_revision = "0009_security_advisor"
branch_labels = None
depends_on = None


def upgrade() -> None:
    execute_sql_script(sql_file("migration_multi_tenancy.sql"))


def downgrade() -> None:
    # Removes only what upgrade() added. Pre-existing B2C data is untouched.
    op.execute("DROP FUNCTION IF EXISTS school_grants_access(UUID)")
    op.execute("DROP TRIGGER IF EXISTS set_assignment_school_id_trigger ON exam_assignments")
    op.execute("DROP TRIGGER IF EXISTS set_attempt_school_id_trigger ON attempts")
    op.execute("DROP FUNCTION IF EXISTS set_assignment_school_id()")
    op.execute("DROP FUNCTION IF EXISTS set_attempt_school_id()")
    for table in ("exam_assignments", "attempts", "child_profiles", "user_profiles"):
        op.execute(f"ALTER TABLE {table} DROP COLUMN IF EXISTS school_id")
    op.execute("DROP TABLE IF EXISTS school_students")
    op.execute("DROP TABLE IF EXISTS school_batches")
    op.execute("DROP TABLE IF EXISTS school_members")
    op.execute("DROP TABLE IF EXISTS schools")
