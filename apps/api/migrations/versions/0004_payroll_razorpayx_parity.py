"""RazorpayX money-movement parity schema extensions (PLAN-012 Sprint P2)

Revision ID: 0004_payroll_razorpayx_parity
Revises: 0003_payroll_ux_ess
Create Date: 2026-12-06
"""
from alembic import op

revision = "0004_payroll_razorpayx_parity"
down_revision = "0003_payroll_ux_ess"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE employees ADD COLUMN IF NOT EXISTS bank_verified BOOLEAN NOT NULL DEFAULT FALSE")
    op.execute("ALTER TABLE employees ADD COLUMN IF NOT EXISTS bank_verified_name VARCHAR(150)")
    op.execute("ALTER TABLE employees ADD COLUMN IF NOT EXISTS razorpayx_contact_id VARCHAR(64)")
    op.execute("ALTER TABLE employees ADD COLUMN IF NOT EXISTS razorpayx_fund_account_id VARCHAR(64)")

    op.execute("ALTER TABLE contractors ADD COLUMN IF NOT EXISTS bank_verified BOOLEAN NOT NULL DEFAULT FALSE")
    op.execute("ALTER TABLE contractors ADD COLUMN IF NOT EXISTS bank_verified_name VARCHAR(150)")
    op.execute("ALTER TABLE contractors ADD COLUMN IF NOT EXISTS razorpayx_contact_id VARCHAR(64)")
    op.execute("ALTER TABLE contractors ADD COLUMN IF NOT EXISTS razorpayx_fund_account_id VARCHAR(64)")

    op.execute("ALTER TABLE payslips ADD COLUMN IF NOT EXISTS payout_link_id VARCHAR(64)")
    op.execute("ALTER TABLE payslips ADD COLUMN IF NOT EXISTS payout_link_url VARCHAR(512)")


def downgrade() -> None:
    op.execute("ALTER TABLE payslips DROP COLUMN IF EXISTS payout_link_url")
    op.execute("ALTER TABLE payslips DROP COLUMN IF EXISTS payout_link_id")
    op.execute("ALTER TABLE contractors DROP COLUMN IF EXISTS razorpayx_fund_account_id")
    op.execute("ALTER TABLE contractors DROP COLUMN IF EXISTS razorpayx_contact_id")
    op.execute("ALTER TABLE contractors DROP COLUMN IF EXISTS bank_verified_name")
    op.execute("ALTER TABLE contractors DROP COLUMN IF EXISTS bank_verified")
    op.execute("ALTER TABLE employees DROP COLUMN IF EXISTS razorpayx_fund_account_id")
    op.execute("ALTER TABLE employees DROP COLUMN IF EXISTS razorpayx_contact_id")
    op.execute("ALTER TABLE employees DROP COLUMN IF EXISTS bank_verified_name")
    op.execute("ALTER TABLE employees DROP COLUMN IF EXISTS bank_verified")
