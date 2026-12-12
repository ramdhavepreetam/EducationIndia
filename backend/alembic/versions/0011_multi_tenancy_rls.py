"""Multi-tenancy RLS: school helper functions and school-scoped policies (ADR-015).

Every policy added to an existing table requires a non-NULL school_id match,
so B2C rows can never become visible to school staff.

Wraps database/migration_multi_tenancy_rls.sql, which is idempotent.

Revision ID: 0011_multi_tenancy_rls
Revises: 0010_multi_tenancy
Create Date: 2026-12-11
"""

from alembic import op

from alembic_helpers import execute_sql_script, sql_file

revision = "0011_multi_tenancy_rls"
down_revision = "0010_multi_tenancy"
branch_labels = None
depends_on = None

_POLICIES = [
    ("School staff read school assignments", "exam_assignments"),
    ("School staff read school responses", "responses"),
    ("School staff read school attempts", "attempts"),
    ("School staff read school child profiles", "child_profiles"),
    ("School staff read school profiles", "user_profiles"),
    ("Staff read own school students", "school_students"),
    ("Staff read own school batches", "school_batches"),
    ("Staff read own school members", "school_members"),
    ("School members read own school", "schools"),
]


def upgrade() -> None:
    execute_sql_script(sql_file("migration_multi_tenancy_rls.sql"))


def downgrade() -> None:
    for name, table in _POLICIES:
        op.execute(f'DROP POLICY IF EXISTS "{name}" ON {table}')
    # RLS stays enabled on the new tables (0010's downgrade drops them);
    # never re-open access in a downgrade.
    op.execute("DROP FUNCTION IF EXISTS is_school_admin(UUID)")
    op.execute("DROP FUNCTION IF EXISTS is_school_staff(UUID)")
    op.execute("DROP FUNCTION IF EXISTS current_school_id()")
