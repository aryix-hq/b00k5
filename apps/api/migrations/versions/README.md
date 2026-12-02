# Database Migrations (`apps/api/migrations/versions`)

## Domain Responsibility
Versioned Alembic schema migration scripts for PostgreSQL 16 (tables, constraints, RLS policies, and composite performance indexes).

## Exported Interfaces & Contracts
- `0001_baseline_and_perf_indexes.py`: Composite performance indexes for `journal_entries`, `invoices`, `expenses`, `bank_statement_lines`, and `database_backup_logs`.

## Enforced Invariants
- All schema changes must be reversible (`upgrade()` and `downgrade()`) and idempotent (`IF NOT EXISTS`).
