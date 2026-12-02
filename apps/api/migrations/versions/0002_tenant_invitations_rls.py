"""Enforce FORCE ROW LEVEL SECURITY on tenant_invitations

Revision ID: 0002_tenant_invitations_rls
Revises: 0001_baseline_schema
Create Date: 2026-12-02
"""
from alembic import op

revision = "0002_tenant_invitations_rls"
down_revision = "0001_baseline_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE tenant_invitations ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE tenant_invitations FORCE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation_tenant_invitations ON tenant_invitations")
    op.execute(
        "CREATE POLICY tenant_isolation_tenant_invitations ON tenant_invitations "
        "FOR ALL "
        "USING (tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid) "
        "WITH CHECK (tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid)"
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS tenant_isolation_tenant_invitations ON tenant_invitations")
    op.execute("ALTER TABLE tenant_invitations NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE tenant_invitations DISABLE ROW LEVEL SECURITY")
