"""Operational completeness: off-cycle/F&F runs, LeaveRequest, SalaryAdvance, Gratuity & F&F (PLAN-012 Sprint P3)

Revision ID: 0005_payroll_ops_complete
Revises: 0004_payroll_razorpayx_parity
Create Date: 2026-12-06
"""
from alembic import op

revision = "0005_payroll_ops_complete"
down_revision = "0004_payroll_razorpayx_parity"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE payroll_runs ADD COLUMN IF NOT EXISTS run_type VARCHAR(20) NOT NULL DEFAULT 'regular'")
    op.execute("ALTER TABLE payroll_runs DROP CONSTRAINT IF EXISTS uq_tenant_payroll_period")
    op.execute("ALTER TABLE payroll_runs DROP CONSTRAINT IF EXISTS uq_payroll_runs_tenant_month_year")
    op.execute("DROP INDEX IF EXISTS uq_payroll_runs_tenant_month_year")
    op.execute("CREATE UNIQUE INDEX IF NOT EXISTS uq_payroll_runs_regular_month ON payroll_runs (tenant_id, month, year) WHERE run_type = 'regular'")

    op.execute("ALTER TABLE payslips ADD COLUMN IF NOT EXISTS gratuity_amount NUMERIC(15,2) NOT NULL DEFAULT 0.00")
    op.execute("ALTER TABLE payslips ADD COLUMN IF NOT EXISTS leave_encashment_amount NUMERIC(15,2) NOT NULL DEFAULT 0.00")
    op.execute("ALTER TABLE payslips ADD COLUMN IF NOT EXISTS advance_emi_deducted NUMERIC(15,2) NOT NULL DEFAULT 0.00")
    op.execute("ALTER TABLE payslips ADD COLUMN IF NOT EXISTS notice_recovery_amount NUMERIC(15,2) NOT NULL DEFAULT 0.00")

    op.execute("""
        CREATE TABLE IF NOT EXISTS leave_requests (
            id UUID PRIMARY KEY,
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            employee_id UUID NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
            leave_type VARCHAR(32) NOT NULL DEFAULT 'lop',
            start_date DATE NOT NULL,
            end_date DATE NOT NULL,
            days NUMERIC(5,2) NOT NULL,
            is_lop BOOLEAN NOT NULL DEFAULT TRUE,
            status VARCHAR(20) NOT NULL DEFAULT 'pending',
            reason TEXT,
            approved_by UUID REFERENCES users(id) ON DELETE SET NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )
    """)
    op.execute("CREATE INDEX IF NOT EXISTS ix_leave_requests_tenant_emp ON leave_requests (tenant_id, employee_id)")

    op.execute("""
        CREATE TABLE IF NOT EXISTS salary_advances (
            id UUID PRIMARY KEY,
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            employee_id UUID NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
            advance_number VARCHAR(64) NOT NULL,
            principal_amount NUMERIC(15,2) NOT NULL,
            monthly_emi NUMERIC(15,2) NOT NULL,
            remaining_balance NUMERIC(15,2) NOT NULL,
            status VARCHAR(20) NOT NULL DEFAULT 'active',
            disbursement_journal_id UUID REFERENCES journal_entries(id) ON DELETE SET NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )
    """)
    op.execute("CREATE INDEX IF NOT EXISTS ix_salary_advances_tenant_emp ON salary_advances (tenant_id, employee_id)")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS salary_advances")
    op.execute("DROP TABLE IF EXISTS leave_requests")
    op.execute("ALTER TABLE payslips DROP COLUMN IF EXISTS notice_recovery_amount")
    op.execute("ALTER TABLE payslips DROP COLUMN IF EXISTS advance_emi_deducted")
    op.execute("ALTER TABLE payslips DROP COLUMN IF EXISTS leave_encashment_amount")
    op.execute("ALTER TABLE payslips DROP COLUMN IF EXISTS gratuity_amount")
    op.execute("DROP INDEX IF EXISTS uq_payroll_runs_regular_month")
    op.execute("ALTER TABLE payroll_runs DROP COLUMN IF EXISTS run_type")
