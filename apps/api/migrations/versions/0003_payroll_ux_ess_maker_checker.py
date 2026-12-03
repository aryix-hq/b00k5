"""Payroll UX, ESS & Maker-Checker schema extensions (FEAT-003 / PLAN-011)

Revision ID: 0003_payroll_ux_ess
Revises: 0002_tenant_invitations_rls
Create Date: 2026-12-02
"""
from alembic import op

revision = "0003_payroll_ux_ess"
down_revision = "0002_tenant_invitations_rls"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TYPE payroll_status_enum ADD VALUE IF NOT EXISTS 'pending_approval'")
    op.execute("ALTER TABLE payroll_runs ADD COLUMN IF NOT EXISTS approval_submitted_by UUID REFERENCES users(id) ON DELETE SET NULL")
    op.execute("ALTER TABLE payroll_runs ADD COLUMN IF NOT EXISTS approval_submitted_at TIMESTAMPTZ")
    op.execute("ALTER TABLE payroll_runs ADD COLUMN IF NOT EXISTS approved_by UUID REFERENCES users(id) ON DELETE SET NULL")
    op.execute("ALTER TABLE payroll_runs ADD COLUMN IF NOT EXISTS approved_at TIMESTAMPTZ")
    op.execute("ALTER TABLE payroll_runs ADD COLUMN IF NOT EXISTS rejection_reason TEXT")
    op.execute("ALTER TABLE payslips ADD COLUMN IF NOT EXISTS reimbursement_amount NUMERIC(15,2) NOT NULL DEFAULT 0.00")
    op.execute("ALTER TABLE payslips ADD COLUMN IF NOT EXISTS is_final_settlement BOOLEAN NOT NULL DEFAULT FALSE")


def downgrade() -> None:
    op.execute("ALTER TABLE payslips DROP COLUMN IF EXISTS is_final_settlement")
    op.execute("ALTER TABLE payslips DROP COLUMN IF EXISTS reimbursement_amount")
    op.execute("ALTER TABLE payroll_runs DROP COLUMN IF EXISTS rejection_reason")
    op.execute("ALTER TABLE payroll_runs DROP COLUMN IF EXISTS approved_at")
    op.execute("ALTER TABLE payroll_runs DROP COLUMN IF EXISTS approved_by")
    op.execute("ALTER TABLE payroll_runs DROP COLUMN IF EXISTS approval_submitted_at")
    op.execute("ALTER TABLE payroll_runs DROP COLUMN IF EXISTS approval_submitted_by")
