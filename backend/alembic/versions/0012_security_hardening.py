"""Security hardening: revoke PostgREST DML, restore sync_correct_option search_path, repair options.is_correct.

Wraps database/migration_security_hardening_20261229.sql, which is idempotent.

Revision ID: 0012_security_hardening
Revises: 0011_multi_tenancy_rls
Create Date: 2026-12-29
"""

from alembic_helpers import execute_sql_script, sql_file

revision = "0012_security_hardening"
down_revision = "0011_multi_tenancy_rls"
branch_labels = None
depends_on = None


def upgrade() -> None:
    execute_sql_script(sql_file("migration_security_hardening_20261229.sql"))


def downgrade() -> None:
    # Security hardening (revoking unsafe PostgREST DML and fixing search_path)
    # intentionally does not re-open vulnerable permissions on downgrade.
    pass
