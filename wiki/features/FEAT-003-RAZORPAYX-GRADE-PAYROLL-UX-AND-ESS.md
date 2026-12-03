# FEAT-003: RazorpayX-Grade Payroll UX, Employee Self-Service & Maker-Checker Execution

<!-- INV-DOC-04: Project-scoped feature ID computed via bin/doc-numberer.py -->

> **Lifecycle Stage**: Stage 2 (Product Requirements & RICE Prioritization)  
> **Status**: Proposed (Ready for Stage 3 Planning)  
> **Author**: Product Manager (`@product-manager`)  
> **Target Branch**: `feat/FEAT-003-payroll-ux-ess`  
> **Source Research Note**: [`wiki/research/RES-008-RAZORPAYX-DEEP-DIVE-AND-PAYROLL-BENCHMARK.md`](../research/RES-008-RAZORPAYX-DEEP-DIVE-AND-PAYROLL-BENCHMARK.md)

---

## 1. Executive Summary & Problem Statement

- **User Problem**: While `b00k5` has a strong statutory and double-entry accounting core for payroll (Sec 192 FY25–26 slabs, EPFO ECR, ESIC, PT, Form 16/16A PDF, Bank CMS CSV, and accrual/disbursement JVs), its user experience and operational completeness lag behind RazorpayX Payroll (`RES-008`):
  1. **Monolithic, Jargon-Heavy UI**: `apps/web/src/app/payroll/page.tsx` is a 2,819-line single-file page exposing 5 dense tabs and accounting jargon (*"Lock & Post Accrual"*, *"Post Disbursement"*) as primary CTAs.
  2. **Manual Admin Data Entry**: Founders/admins must manually enter every employee's PAN, bank account/IFSC, and tax declaration (`POST /employees`), with no invite-link self-onboarding or Employee Self-Service (ESS) portal beyond `GET /my-payslips`.
  3. **Missing Monthly Execution Inputs**: `PayrollRun` / `Payslip` lacks Loss of Pay (LOP) days, variable pay/bonus adjustments, and linked reimbursement payouts.
  4. **Single-Step Approval & CSV-Only Disbursal**: No Maker-Checker approval state (`pending_approval`) before locking payroll, and no penny-drop / live payout adapter for teams that want automated bank transfers instead of manual Bank CMS CSV uploads.
- **Proposed Solution**: Deliver a 3-track upgrade preserving `b00k5`'s local-first Schedule III GL sovereignty while adopting RazorpayX's outcome-first UX:
  1. **Track A — 3-Step Guided Payroll Wizard & Unified People Directory**: Decompose `payroll/page.tsx` into modular components, replace accounting jargon with a 3-step stepper (*Review & Adjust → Approve & Lock → Pay & File*), and unify Employees + Contractors under a single *People* view.
  2. **Track B — Employee Self-Service (ESS) & Invite-Link Onboarding**: Tokenized invite links (`tenant_invitations` / employee invite) allowing hires to self-enter PAN, bank details, tax regime, and Sec 80C/80D/HRA declarations + proof uploads, and view/download payslips & Form 16 PDFs.
  3. **Track C — LOP/Variable Pay, Maker-Checker & Optional Payout Rail Adapter**: Add `working_days`, `lop_days`, `bonus`, and `reimbursement_amount` inputs per payslip; add `pending_approval` maker-checker state; and introduce a pluggable `PayoutAdapter` interface (default: Bank CMS CSV; optional: RazorpayX `Contacts → Fund Accounts → Payouts` + Penny-Drop + Webhook reconciliation).
- **Target User Personas**: Startup Founders (Approvers), Finance Admins / HR (Makers), Employees & Contractors (ESS Self-Onboarding), and Chartered Accountants (Audit & Statutory Filings).

---

## 1.1 Benchmark Gap-to-Requirement Traceability Matrix (`b00k5` vs. RazorpayX)

> Derived from [`RES-008`](../research/RES-008-RAZORPAYX-DEEP-DIVE-AND-PAYROLL-BENCHMARK.md). Every Critical, High, and Medium gap is explicitly mapped below so zero gaps are dropped.

| Dimension | RazorpayX Benchmark | `b00k5` Current State | Gap Severity | Mapped Requirement |
| :--- | :--- | :--- | :---: | :---: |
| **Money Movement / Disbursal** | Live NEFT/IMPS/RTGS/UPI + auto-retries + webhooks | Bank CMS CSV export only (`export/bank-cms`) | **CRITICAL** | `FR-5` (`PayoutAdapter` + RazorpayX webhooks) |
| **Bank Account Verification** | Automated Penny-Drop before payout | Raw `bank_account_number` & `bank_ifsc_code` stored unverified | **HIGH** | `FR-1` (pre-flight IFSC/PAN check) & `FR-5` (Penny-Drop) |
| **Employee Self-Service (ESS)** | Invite-link onboarding, IT declarations, FBP proofs, payslips, Form 16 | Only `GET /my-payslips` exists | **HIGH** | `FR-2` (ESS portal + invite-link onboarding) |
| **Attendance, Leaves & LOP** | Leave/attendance sync auto-feeding LOP into payroll | No LOP or working-days proration in `payroll.py` | **HIGH** | `FR-3` (`total_working_days`, `lop_days`, CSV import) |
| **UI/UX Complexity & Ergonomics** | 3-click guided stepper, progressive disclosure, mobile ESS | 2,819-line single-file `payroll/page.tsx` with accounting jargon | **HIGH UX** | `FR-1` (decomposition + 5 ergonomic rules) |
| **Reimbursements & Advances** | Employee bill claims bundled into monthly salary or off-cycle | Expenses module disconnected from payroll runs | **MEDIUM-HIGH** | `FR-3` (`reimbursement_amount` pass-through) |
| **Variable Pay, Bonuses & F&F** | Off-cycle runs, bonuses, Full & Final (F&F) settlement | No bonus/F&F workflow | **MEDIUM** | `FR-3` (`bonus_amount` & F&F settlement flag) |
| **Maker-Checker Approval** | Configurable multi-level approval before disbursal | Single-step RBAC (`owner` / `finance_manager`) | **MEDIUM** | `FR-4` (`pending_approval` state machine) |
| **Bulk Import & Payout Links** | CSV bulk import + invite links + Payout Links | Single-employee form only | **MEDIUM** | `FR-2` (CSV bulk import/invite) & `FR-5` (Payout Links) |
| **Native Schedule III GL & Sovereignty** | External 24h Tally/Zoho sync; SaaS-locked | Native Postgres double-entry GL, Schedule III, local-first | **`b00k5` Advantage** | Preserved across `FR-1`..`FR-5` |

---

## 2. RICE Prioritization & Scoring

$$\text{RICE Score} = \frac{\text{Reach (90)} \times \text{Impact (2.5)} \times \text{Confidence (0.9)}}{\text{Effort (2.0)}} = 101.25$$

| Factor | Value | Rationale |
| :--- | :---: | :--- |
| **Reach (R)** | `90` | Impacts every startup running monthly payroll, onboarding hires/contractors, or reviewing payslips |
| **Impact (I)** | `2.5` | High: cuts monthly payroll admin time and eliminates manual PAN/bank/tax data entry errors |
| **Confidence (C)** | `90%` | High: directly grounded in `RES-008` benchmark and verified codebase inspection |
| **Effort (E)** | `2.0` | ~2 person-weeks across frontend decomposition, ESS endpoints, LOP/Maker-Checker, and optional PayoutAdapter |
| **TOTAL SCORE** | **`101.25`** | **Prioritized for Next Feature Sprint** |

---

## 3. Functional Requirements

### FR-1: Modular 3-Step Payroll Run Wizard & People Directory (UI/UX)
- Split `apps/web/src/app/payroll/page.tsx` (2,819 lines) into focused, lazy-loaded components under `apps/web/src/components/payroll/`:
  - `PayrollRunWizard.tsx` (3 steps: **1. Review & Adjust** → **2. Approve & Lock** → **3. Pay & File**).
  - `PeopleDirectory.tsx` (unified Employees & Contractors list with filter pills, CSV bulk import, and invite trigger).
  - `StatutoryExportsPanel.tsx` (EPFO ECR, ESIC, PT, Form 16/16A, Bank CMS CSV).
  - `EmployeeSelfServicePortal.tsx` (dedicated `/ess` or `/payroll/me` view for non-admin employees).
- Plain-English labels for primary actions (*"Calculate & Review"*, *"Submit for Approval"*, *"Approve & Lock Payroll"*, *"Download Bank File / Disburse"*), with GL journal links surfaced cleanly as secondary audit references.
- **5 Mandatory Ergonomic & Cognitive-Load Rules**:
  1. **Single Context-Aware "Next Action" Hero Card**: Surface one primary state-driven CTA at the top (e.g., *"December Payroll Ready: 12 employees · Review & Run"* or *"Waiting for Founder Approval"*) instead of 10+ competing buttons.
  2. **Pre-Flight Readiness Guardrails in Step 1**: Flag blockers inline before calculation/payout (e.g., *"2 employees missing Bank IFSC or PAN — Send Reminder / Fix"*), preventing late failures at Bank CMS export.
  3. **Inline Tabular Editing + Slide-Over Drawers (Zero Modal Fatigue)**: Edit `LOP Days`, `Bonus`, and `Reimbursement` in a keyboard-navigable inline grid (`Tab`/`Enter` with live Net Pay recalculation) and inspect individual payslip breakdowns in a slide-over drawer rather than opening 20+ modals.
  4. **Guided First-Run Empty State**: When `employees.length === 0`, display a 2-path onboarding card (*"Send Self-Onboarding Invites"* or *"Import CSV / Add Employee"*) instead of an empty table.
  5. **Mobile-First ESS & Plain-English Payslip Explainers**: Design `/onboarding/employee/[token]` and `/payroll/me` mobile-first, include plain-English deduction breakdowns on payslips (e.g., *"New Regime FY 2025–26: ₹0 TDS after Sec 87A rebate"*), and enforce strict `4px/8px` spacing tokens (zero magic `text-[11px]`/`p-[17px]` classes), `44x44px` touch targets, loading skeletons, and `ToastContainer`/`ConfirmDialog`.

### FR-2: Employee Self-Service (ESS), Bulk Import & Invite-Link Onboarding
- `POST /api/v1/payroll/employees/invite` & bulk CSV employee import/invite: generates single-use, time-bounded onboarding tokens (`tenant_invitations` with `FORCE ROW LEVEL SECURITY`).
- Self-onboarding form (`/onboarding/employee/[token]`): employee sets password (if new user) and submits PAN, bank account number, IFSC, bank name, tax regime (`new`/`old`), and Sec 80C/80D/HRA declarations + optional proof uploads to MinIO (`document_vault`).
- ESS Dashboard (`/payroll/me`): employees view/download monthly Payslip PDFs and Form 16 PDFs, update tax declarations within open windows, and track reimbursement status.

### FR-3: LOP, Proration, Variable Pay, F&F & Reimbursements Link
- Extend `Payslip` and `POST /api/v1/payroll/runs/{run_id}/calculate` (and `PATCH /api/v1/payroll/runs/{run_id}/payslips/{payslip_id}`) to accept:
  - `total_working_days` & `lop_days` (prorating `basic`, `hra`, `da`, `conveyance`, `special_allowance` and statutory PF/ESIC ceilings accordingly).
  - `bonus_amount`, `reimbursement_amount` (tax-exempt reimbursement pass-through vs. taxable bonus), and `is_final_settlement` (F&F settlement with leave encashment / notice-period recovery adjustments).
- Support CSV bulk upload of monthly LOP/bonus overrides before locking a run.

### FR-4: Maker-Checker Approval Workflow
- Extend `PayrollRun.status` state machine: `draft` → `calculated` → `pending_approval` → `locked` → `disbursed`.
- `finance_manager` (Maker) can create, adjust, calculate, and submit (`POST /runs/{run_id}/submit-approval`), but cannot self-approve/lock when maker-checker is enabled; `owner` / `super_admin` (Checker) approves (`POST /runs/{run_id}/lock-and-post-accrual`) or rejects back to `calculated` with a reason.

### FR-5: Pluggable Payout Rail Adapter (Optional RazorpayX Integration)
- Define a `PayoutAdapter` protocol in `apps/api/app/services/payout_adapter.py`:
  - `BankCMSAdapter` (default, zero-dependency): generates HDFC/ICICI/SBI Bank CMS CSV.
  - `RazorpayXPayoutAdapter` (optional, configured via encrypted tenant integration credentials): maps Employee/Contractor → RazorpayX `Contact` → `Fund Account` (with optional Penny-Drop validation) → `Payout` (or `Payout Link` when bank details are missing) with deterministic idempotency key (`b00k5:{tenant_id}:{run_id}:{payslip_id}`) and signed webhook handler (`POST /api/v1/payroll/webhooks/razorpayx`) updating disbursement status and posting GL settlement.

---

## 4. Non-Functional & Security Invariants
- **Tenant Isolation (`INV-SEC-02`)**: All ESS, invitation, LOP, and payout webhook mutations must enforce `tenant_id` scoping and Postgres `FORCE ROW LEVEL SECURITY`.
- **Ledger Invariant**: LOP proration, bonuses, and reimbursements must maintain $\left\vert\sum \text{Dr} - \sum \text{Cr}\right\vert \equiv 0.00$ in `post_accrual_journal` and `post_disbursement_journal`.
- **Webhook & Secret Security (`INV-SEC-01`, `INV-SEC-04`)**: RazorpayX API keys stored encrypted at rest via `Fernet`/`secret_encryption`; webhook endpoint verifies HMAC-SHA256 signature (`X-Razorpay-Signature`) before mutating payout state; zero plaintext secrets in logs or frontend bundles.
- **Zero-Mock Testing (`INV-TEST-01`)**: Every new endpoint, LOP calculation, maker-checker transition, and webhook signature check must have integration tests with 100% pass rate.

---

## 5. Acceptance Criteria
1. `apps/web/src/app/payroll/page.tsx` is decomposed into modular components under `apps/web/src/components/payroll/` with 0 TypeScript errors (`tsc --noEmit`).
2. A Finance Admin can invite an employee via token link, the employee can self-onboard PAN/bank/tax regime, and the admin can run payroll in a 3-step wizard with LOP + bonus adjustments and Maker-Checker approval.
3. `BankCMSAdapter` continues to work with zero external credentials; `RazorpayXPayoutAdapter` is strictly opt-in and verifies webhook HMAC signatures.
4. `egm-drift.py`, `egm-peanuts.py`, `local-code-reviewer.py --strict --llm`, and `pytest tests/integration/` pass 100%.
