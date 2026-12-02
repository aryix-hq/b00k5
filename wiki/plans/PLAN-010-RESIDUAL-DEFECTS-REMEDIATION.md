# PLAN-010: Post-Fix Residual Defects Remediation Plan
<!-- INV-DOC-04: Project-scoped plan ID computed via bin/doc-numberer.py -->

> **Lifecycle Stage:** Stage 3 (Phased Project Planning)  
> **Status:** PLANNED  
> **Target Branch:** `fix/residual-defects-plan-010` (branched from `fix/360-audit-remediation` or `main` after merge)  
> **Created:** 2026-12-02  
> **Defect Register:** [`wiki/defects/DEF-026-POST-FIX-RESIDUAL-DEFECTS.md`](../defects/DEF-026-POST-FIX-RESIDUAL-DEFECTS.md)

---

## 1. Execution Batches & Priorities

| Batch | Focus | Defect IDs | Lead | Target |
| :---: | :--- | :--- | :---: | :--- |
| **Batch 1** | **Global Period-Lock Guard & Security Tightening** | `RES-BIZ-01`, `RES-BIZ-02`, `RES-SEC-01`, `RES-SEC-02`, `RES-SEC-04`, `RES-SEC-05` | `@appsec`, `@architect` | `[COMPLETED]` |
| **Batch 2** | **GST, Sec 192, E-Invoice & Schedule III Precision** | `RES-CMP-01`, `RES-CMP-02`, `RES-CMP-03`, `RES-CMP-04` | `@ca` | `[COMPLETED]` |
| **Batch 3** | **N+1 Batching & Full Endpoint Pagination** | `RES-PERF-01`, `RES-PERF-02` | `@devops-sre` | `[COMPLETED]` |
| **Batch 4** | **Frontend Ergonomics, Docs & Git History Scrub** | `RES-UX-01`, `RES-UX-02`, `RES-DOC-01`, `RES-SEC-03` | `@ui-ux`, `@documentation-manager` | `[COMPLETED — excl. HITL git filter-repo]` |

---

## 2. Detailed Technical Approach per Batch

### Batch 1: Global Period-Lock Guard & Security Tightening
1. **`RES-BIZ-01` (Eliminate Direct `JournalEntry` Period-Lock Bypass)**:
   - Rather than patching 30+ individual call sites, attach a centralized SQLAlchemy session guard (or async `before_flush` / `LedgerService.enforce_period_locks(session)` hook) that inspects all newly added `JournalEntry` instances in `session.new` and verifies `PeriodCloseEngine.verify_period_is_open` + `FiscalYear.is_closed == False` for `(entry.tenant_id, entry.entry_date)` before commit.
2. **`RES-BIZ-02` (`unreconcile_statement_line`)**:
   - Enforce period-lock check on `orig_je.entry_date` / `date.today()` and recompute parent `BankStatement.status` (`partially_reconciled` / `pending`) after unreconciling a line.
3. **`RES-SEC-01` (`/setup/company-profile`)**:
   - Restrict `PUT /setup/company-profile` to `Depends(require_owner)` and validate input via a typed Pydantic `CompanyProfileUpdate` schema.
4. **`RES-SEC-02` (`validate_external_s3_endpoint`)**:
   - Fail closed on DNS resolution failure (`except socket.gaierror` -> raise `ValueError`), block `ip_obj.is_unspecified` (`0.0.0.0`), and pin resolved IP or re-validate before `S3RemoteMirrorClient` request.
5. **`RES-SEC-04` & `RES-SEC-05` (`deps.py` & `s3.py`)**:
   - Catch `ValueError` on `uuid.UUID(user_id_str)` in `deps.py:54` and raise `HTTPException(401)`; block `finance_manager` on `/api/v1/tenants` mutations; reject `..` / `\` inside `StorageManager` (`s3.py`) for all `object_name` inputs.

### Batch 2: GST, Sec 192, E-Invoice & Schedule III Precision
1. **`RES-CMP-01` (`gstr1_service.py`)**:
   - Subtract `credit_note` item values (or net them) in Table 12 `hsn_map`; move unregistered credit/debit notes <= ₹2.5L out of `cdnur` and net them into `b2cs`.
2. **`RES-CMP-02` (`payroll_service.py`)**:
   - Implement Section 87A marginal relief for `new_115bac` just above ₹12,00,000 (`tax = min(computed_tax, taxable_income - 1200000)`) and add statutory surcharge tiers above ₹50L.
3. **`RES-CMP-03` (`einvoice_service.py`)**:
   - Compute `document_type` and `fiscal_year` dynamically in the cached branch; align DB `irn_status` (`SANDBOX_SIMULATED`) with return payload; raise `ValueError` when `tenant.gstin` is missing instead of falling back to `"29AABCV1234F1Z5"`.
4. **`RES-CMP-04` (`schedule_iii_service.py` & `compliance.py`)**:
   - Use `paid_up_shares` for EPS denominator and blank `Note_No` on section headers; auto-mark `llp_form_8` / `llp_form_11` completed when matching vault filings exist.

### Batch 3: N+1 Batching & Full Endpoint Pagination
1. **`RES-PERF-01` (`payroll_service.py:291-312`)**:
   - Batch-load `SalaryStructure` and `EmployeeTaxDeclaration` for all `emp_ids` in two `.in_(emp_ids)` queries before iterating over employees.
2. **`RES-PERF-02` (Pagination & Count Queries)**:
   - Add `limit: int = Query(100, ge=1, le=500)` and `offset: int = Query(0, ge=0)` to remaining list endpoints in `payroll.py`, `iam.py`, `tenant_iam.py`, `invoices.py`, `ledger.py`, and `compliance.py`; replace full-row loads in `storage.py:243-265` with `SELECT COUNT(*)` SQL aggregates.

### Batch 4: Frontend Ergonomics, Docs & Git History Scrub
1. **`RES-UX-01` & `RES-UX-02`**:
   - Create an accessible `ConfirmDialog` component (`apps/web/src/components/ConfirmDialog.tsx`) and migrate all remaining 68 `alert()`/`confirm()`/`prompt()` calls to `showToast` / `ConfirmDialog`.
   - Replace all 62 `localhost:8000` fallbacks with `getApiBase()`, remove the 55 `localStorage` token reads/writes in favor of `HttpOnly` cookies, handle all 12 empty `catch` blocks + `dashboard`/`compliance` load errors, enforce `min-h-[44px]` on interactive buttons/links, and replace the indigo gradient on `login/page.tsx:116`.
2. **`RES-DOC-01`**:
   - Auto-generate complete `docs/API_REFERENCE.md` coverage from FastAPI's live OpenAPI schema (`/openapi.json`) covering all 221 endpoints.
3. **`RES-SEC-03`**:
   - Rotate any exposed credentials from commit `dc204ae` and scrub Git history with `git filter-repo` before public push.

---

## 3. Verification Gate
- Zero-mock regression tests covering Batch 1–3 fixes (`pytest tests/integration/`).
- `cd apps/web && npx tsc --noEmit` (0 errors).
- `python3 bin/local-code-reviewer.py --strict`, `python3 bin/egm-drift.py`, `python3 bin/egm-peanuts.py`, and `bash bin/audit-secrets.sh` all passing with exit code 0.
