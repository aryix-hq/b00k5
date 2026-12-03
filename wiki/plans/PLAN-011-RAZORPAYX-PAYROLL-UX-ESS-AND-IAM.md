# PLAN-011: RazorpayX-Grade Payroll UX, ESS, Maker-Checker & Strict IAM

> **Lifecycle Stage:** Stage 3 (Implementation Plan)  
> **Feature Spec:** [`wiki/features/FEAT-003-RAZORPAYX-GRADE-PAYROLL-UX-AND-ESS.md`](../features/FEAT-003-RAZORPAYX-GRADE-PAYROLL-UX-AND-ESS.md)  
> **Target Branch:** `feat/FEAT-003-payroll-ux-ess`  
> **Date:** 2026-12-02

---

## Phase 1: Backend Schema, LOP/F&F, Maker-Checker, ESS & IAM Hardening
1. **Migration & Model (`0003_payroll_ux_ess_maker_checker.py`, `models/payroll.py`, `init_schema.sql`)**:
   - Add `'pending_approval'` to `payroll_status_enum`.
   - Add `reimbursement_amount` (`Numeric(15,2)`) and `is_final_settlement` (`Boolean`) to `payslips`.
   - Add `approval_submitted_by`, `approval_submitted_at`, `approved_by`, `approved_at`, `rejection_reason` to `payroll_runs`.
2. **IAM & RBAC Hardening (`apps/api/app/api/deps.py`, `apps/api/app/api/v1/payroll.py`)**:
   - Fix `employee` IDOR/cross-employee exposure in `enforce_rbac_policy`: `employee` role can only access `/api/v1/payroll/my-*` and `/api/v1/payroll/ess/*`, and any `/payslips/{id}` or `/employees/{id}/form-16` lookup must enforce ownership (`employee.email == current_user.email`).
   - Block `employee` and `auditor_ca` from all payroll admin mutations, invites, LOP edits, approvals, and payouts (`403`).
   - Enforce Maker-Checker (`FR-4`): `finance_manager` can submit (`POST /runs/{run_id}/submit-approval`), but `owner` / `company_owner` / `super_admin` must approve (`POST /runs/{run_id}/approve`) or reject (`POST /runs/{run_id}/reject`) before locking/disbursal.
3. **ESS & Tokenized Onboarding (`apps/api/app/api/v1/payroll.py`, `apps/api/app/services/payroll_service.py`)**:
   - `POST /api/v1/payroll/employees/invite` (and bulk CSV invite) using `TenantInvitation` (`FORCE ROW LEVEL SECURITY`).
   - `GET /api/v1/payroll/onboarding/{token}` & `POST /api/v1/payroll/onboarding/{token}/complete` (single-use, expiry-checked, derives `tenant_id` strictly from token).
   - `GET /api/v1/payroll/ess/me`, `PUT /api/v1/payroll/ess/me`, `POST /api/v1/payroll/ess/tax-declarations`.
4. **LOP, Bonus, Reimbursement & F&F (`payroll.py`, `payroll_service.py`)**:
   - `PATCH /api/v1/payroll/runs/{run_id}/payslips/{payslip_id}` & `POST /api/v1/payroll/runs/{run_id}/import-adjustments` (CSV/JSON) with live recalculation and $0.00$ GL balance preservation.
5. **Pluggable PayoutAdapter (`apps/api/app/services/payout_adapter.py`)**:
   - `BankCMSAdapter` (default) + `RazorpayXPayoutAdapter` (opt-in encrypted credentials, Penny-Drop, Payout Links, deterministic idempotency key, HMAC-SHA256 webhook `POST /api/v1/payroll/webhooks/razorpayx`).

## Phase 2: Frontend Decomposition & 5 Ergonomic Rules
1. Decompose `apps/web/src/app/payroll/page.tsx` (2,819 lines) into modular components under `apps/web/src/components/payroll/`:
   - `PayrollRunWizard.tsx` (3-step stepper + Next Action hero card + Pre-flight readiness checklist + inline LOP/Bonus/Reimbursement grid + slide-over payslip breakdown drawer).
   - `PeopleDirectory.tsx` (unified Employees & Contractors + CSV import + invite modal + guided zero-state).
   - `StatutoryExportsPanel.tsx` (EPFO ECR, ESIC, PT, Form 16/16A, Bank CMS).
   - `EmployeeSelfServicePortal.tsx` & mobile-first routes `/payroll/me` and `/onboarding/employee/[token]`.
2. Enforce `4px/8px` tokens, `44x44px` touch targets, skeletons, and `ToastContainer`/`ConfirmDialog`.

## Phase 3: Rigorous Testing (IAM, Security, Accounting & UI)
1. Dedicated zero-mock integration suite `tests/integration/test_feat003_payroll_ux_ess_and_iam.py` covering:
   - Full RBAC matrix (`owner`, `finance_manager`, `auditor_ca`, `employee`, cross-tenant user) across admin, Maker-Checker, ESS, and IDOR vectors.
   - Tokenized onboarding security (expired, reused, invalid token, cross-tenant isolation).
   - LOP proration, reimbursement pass-through, F&F, and GL double-entry balance.
   - RazorpayX webhook HMAC-SHA256 verification (valid, invalid, missing signature).
2. Run full `pytest tests/integration/`, `tsc --noEmit`, `local-code-reviewer.py --strict --llm`, `egm-drift.py`, `egm-peanuts.py`, and `deploy-staging.sh --qa --test-and-exit`.
