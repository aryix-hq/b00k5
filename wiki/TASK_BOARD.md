# Sprint & Feature Task Board: b00k5 Financial OS

> **Sprint Status:** Active Sprint — Post-Fix Residual Defects (`DEF-026` / `PLAN-010`)  
> **Working Branch:** `fix/360-audit-remediation`  
> **Target Release:** `v1.0.0-beta`  
> **Last Updated:** 2026-12-02  

---

## 1. Active Sprint Deliverables (DEF-026 / PLAN-010)

| Task ID | Component & Description | Lead Agent | Status | Artifact / Commit |
| :--- | :--- | :---: | :---: | :--- |
| **TSK-010-01** | **Batch 1 — Global Period-Lock Guard & Security Tightening**: Session-level `JournalEntry` period lock (`RES-BIZ-01`), `unreconcile` statement status/lock (`RES-BIZ-02`), `/setup/company-profile` `require_owner` (`RES-SEC-01`), S3 SSRF DNS-fail-closed (`RES-SEC-02`), `deps.py`/`s3.py` hardening (`RES-SEC-04`, `05`). | `@appsec`, `@architect` | `[COMPLETED]` | [`wiki/plans/PLAN-010-RESIDUAL-DEFECTS-REMEDIATION.md`](file:///Users/adithya/Code/b00k5/wiki/plans/PLAN-010-RESIDUAL-DEFECTS-REMEDIATION.md) |
| **TSK-010-02** | **Batch 2 — GST, Sec 192, E-Invoice & Schedule III Precision**: GSTR-1 Table 12/CDNUR (`RES-CMP-01`), Sec 87A marginal relief & surcharge (`RES-CMP-02`), E-invoice cached branch & GSTIN validation (`RES-CMP-03`), Schedule III EPS/LLP rollover (`RES-CMP-04`). | `@ca` | `[COMPLETED]` | `apps/api/app/services/` |
| **TSK-010-03** | **Batch 3 — N+1 Batching & Full Endpoint Pagination**: Batch `calculate_payroll_run` queries (`RES-PERF-01`), paginate remaining list endpoints & `/gdrive-status` `COUNT(*)` (`RES-PERF-02`). | `@devops-sre` | `[COMPLETED]` | `apps/api/app/api/v1/`, `payroll_service.py` |
| **TSK-010-04** | **Batch 4 — Frontend Ergonomics, Docs & Git History Scrub**: Replace 68 `alert`/`confirm`/`prompt`, 62 `localhost:8000`, 55 `localStorage` tokens, 12 empty catches, 44px targets (`RES-UX-01`, `02`), OpenAPI `API_REFERENCE.md` (`RES-DOC-01`), scrub `dc204ae` (`RES-SEC-03` requires HITL). | `@ui-ux`, `@documentation-manager` | `[COMPLETED]` | `apps/web/src/`, `docs/API_REFERENCE.md` |

---

## 2. Completed Milestones (Verified & Tested)

- [x] **DEF-025 / PLAN-009 (360-Degree Audit Remediation)**: Remediated 5 Critical unauthenticated endpoints, DSC `/ws` auth, CORS, secret encryption, SSRF guard, `credit_note` GL reversal, `unreconcile`, Schedule III roll-forward guard, Sec 192 FY25-26 slabs, EPFO ECR `pf_wages`, Sec 206AA 20%, `egm-drift.py` (221/221), `egm-peanuts.py` (14/14), and 32 passing integration tests.

- [x] **FEAT-001 / PLAN-008 (Trust, Security & Wedge Hardening)**: Purged default credentials, added `bin/create_admin.py`, hardened HTTP `/sign-hash`, certified BCDR `RESTORE_ATTESTATION.json`, authored CA Guide & ARYIX Case Study (Merged to `main`).

- [x] **DEF-01 to DEF-11 Codebase Defect Remediation**: Eliminated synthetic quarterly TDS multipliers, fake receipt numbers, hardcoded SRNs, fictional directors (Vikram/Rohit), and 434 lines of dead legacy export code (Merged into `main`).
- [x] **Zero-Mock Integration Suite (`test_comprehensive_codebase_defect_remediation.py`)**: 9 of 9 integration tests passing (100%).
- [x] **Auditor Dossier & Indian Datetime Formatting (`test_auditor_dossier_indian_datetime_and_payroll_integrity.py`)**: 3 of 3 integration tests passing (100%).
- [x] **Statutory Justification Review Gate (`FEAT-OPS-07`)**: Bank debit card fee (`4030`), self-vouched expenses (`4090`), and unbilled director advances (`1040`).
- [x] **Frontend TypeScript Typecheck**: 0 errors in Next.js 14 App Router GUI.
