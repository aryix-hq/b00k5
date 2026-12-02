"""Baseline schema & composite performance indexes (AUD-ARCH-01 / AUD-PERF-09)

Revision ID: 0001_baseline_schema
Revises:
Create Date: 2026-12-01
"""
from alembic import op

revision = "0001_baseline_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE invoice_items ADD COLUMN IF NOT EXISTS uqc VARCHAR(10) DEFAULT 'OTH'"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_journal_entries_tenant_status_date "
        "ON journal_entries(tenant_id, status, entry_date)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_journal_entries_tenant_ref "
        "ON journal_entries(tenant_id, reference_type, reference_id)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_invoices_tenant_issue_date "
        "ON invoices(tenant_id, issue_date)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_invoices_contact ON invoices(contact_id)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_expenses_tenant_date "
        "ON expenses(tenant_id, expense_date)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_expenses_tenant_employee "
        "ON expenses(tenant_id, employee_id)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_bank_lines_matched_je "
        "ON bank_statement_lines(matched_journal_entry_id)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_db_backup_logs_tenant_created "
        "ON database_backup_logs(tenant_id, created_at DESC)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_db_backup_logs_tenant_created")
    op.execute("DROP INDEX IF EXISTS idx_bank_lines_matched_je")
    op.execute("DROP INDEX IF EXISTS idx_expenses_tenant_employee")
    op.execute("DROP INDEX IF EXISTS idx_expenses_tenant_date")
    op.execute("DROP INDEX IF EXISTS idx_invoices_contact")
    op.execute("DROP INDEX IF EXISTS idx_invoices_tenant_issue_date")
    op.execute("DROP INDEX IF EXISTS idx_journal_entries_tenant_ref")
    op.execute("DROP INDEX IF EXISTS idx_journal_entries_tenant_status_date")
