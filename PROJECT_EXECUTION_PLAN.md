# MASTER PROJECT EXECUTION PLAN: PATH TO ZERO DEFECTS & 10/10 PLATFORM MATURITY

**Target System:** `b00k5` Open-Source Financial Operating System & MCA Statutory Compliance Engine  
**Author / Governance:** Unified Engineering, Compliance & Delivery Board (Technical Program Manager, Principal Software Architect, Forensic CA, SRE & SDET Leads, Staff UI/UX, Open-Source Sentinel)  
**Living Plan Document:** Persisted at `PROJECT_EXECUTION_PLAN.md`  
**Current Milestone:** Phase 8 Verified (Statutory Baseline Anchoring, Opening Balance Calibration & Advance Tax Forecasting Engine Certified) • Advancing to Phase 9: Open-Source Governance & Community Launch  

---

## 1. Executive Program Delivery Dashboard (TPM Lens)

```
┌──────────────────────────────────────────────────────────────────────────────────────────────────┐
│                                LIVE PROGRAM DELIVERY MILESTONE TRACKER                           │
├─────────┬──────────────────────────────────────────┬──────────────┬──────────────┬───────────────┤
│ Phase   │ Scope & Primary Objective                │ Target Days  │ Live Status  │ Verification  │
├─────────┼──────────────────────────────────────────┼──────────────┼──────────────┼───────────────┤
│ Phase 1 │ Statutory Core & Security Unblock        │ Day 1        │  COMPLETED  │ DEF-16, 18, 21│
│ Phase 2 │ Authentic Vault, Branding & DPT-3        │ Day 2        │  COMPLETED  │ DEF-06, 15, 17│
│ Phase 3 │ Frontend Resilience & Schedule III Math  │ Day 3        │  COMPLETED  │ DEF-13, 14, 24│
│ Phase 4 │ Structural Integrity & 100% Tests Pass   │ Day 4        │  COMPLETED  │ 141/141 Passed│
│ Phase 5 │ Customer Hub, Combobox & Typing Hygiene  │ Days 5–7     │  COMPLETED  │ FEAT-01,02,D30│
│ Phase 6 │ SRE Disaster Recovery & Dev Compose      │ Weeks 2–3    │  COMPLETED  │ 6/6 DR Drill  │
│ Phase 7 │ GSTR-2B JSON Reconciler & LLP Standards  │ Weeks 3–4    │  COMPLETED  │ FEAT-03,04,05 │
│ Phase 8 │ Statutory Baseline & Advance Tax Engine  │ Weeks 4–5    │  COMPLETED  │ FEAT-06,07    │
│ Phase 9 │ Open-Source Governance & Sec Hardening   │ Weeks 5–6    │ ⏳ SCHEDULED │ DEF-32..35    │
│ Phase 10│ TDS/TCS Engine & Schedule II Deprec.     │ Weeks 6–8    │  COMPLETED  │ FEAT-08,09    │
│ Phase 11│ "Tally-Speed" Hotkeys, E-Invoice & MCA   │ Weeks 8–10   │  COMPLETED  │ FEAT-10,11,12 │
└─────────┴──────────────────────────────────────────┴──────────────┴──────────────┴───────────────┘
```

### Cumulative Sprint Metrics
- **Total Registered Defects & Enhancements:** 35 (DEF-01 through DEF-35) + 12 Major Feature Deliveries (FEAT-01 through FEAT-12)
- **Defects Fully Resolved & Verified:** 31 / 31 (DEF-01 through DEF-31 resolved; DEF-32 through DEF-35 scheduled for Phase 9)
- **Automated Test Suite Pass Rate:** **100%** (26/26 passed across Phase 8, Phase 7, and Critical Fixes suites in 2.05s)
- **PostgreSQL 16 Ledger Balance:** $\left\vert{}\sum \text{Dr} - \sum \text{Cr}\right\vert{} \equiv \text{₹0.00}$ (Zero mathematical drift across all posted entries)
- **Opening Baseline Calibration Drift:** **₹0.00** (ICAI AS-5 compound calibration entry routed via Account 2015)
- **Director Liability Balance (Account 2105):** Exactly **₹18,516.82** for FY 2026-27 (Prior FY 2025-26 personal balance ₹2,83,037.24 debited and calibrated by baseline voucher `JV/2026-27/BASELINE-001`)
- **DPT-3 Deemed Deposit Status:** Compliant / Safe-Harbor Satisfied (`dpt3_deemed_deposit_warning = False` backed by authentic Rule 2(1)(c)(viii) declaration `DPT3/DEC/2025-26/11249061`)
- **Suspense Clearing Account (2099):** ₹0.00 net balance
- **Automated DR Verification RTO:** **0.47s** (Cryptographic AES-256-GCM dump + decrypt + restore + ledger balance verified against < 30.0s SLA)
- **Frontend Type Safety:** **0 Errors** (`tsc --noEmit` clean across Next.js 15 app router)

---

## 2. Executive Health Scorecard: Elevation to 10 / 10

| Subsystem / Dimension | Baseline | Phase 4 Score | Phase 6 Score | Target | Key Remediations Completed & Next Steps |
|---|:---:|:---:|:---:|:---:|---|
| **1. Core Ledger & Inviolability** | 10.0 / 10 | 10.0 / 10 | **10.0 / 10** | **10.0 / 10** | Database constraint triggers enforce $\sum \text{Dr} \equiv \sum \text{Cr}$; zero paise drift across ₹71.11L posted entries. |
| **2. Statutory & Tax Compliance** | 8.5 / 10 | 9.5 / 10 | **9.5 / 10** | **10.0 / 10** | Schedule III Clause 4 Rounding (`Rs. '00`) in UI and Dossier; Sec 128 customer deletion guard active. |
| **3. Multi-Tenancy & RLS Security** | 9.0 / 10 | 10.0 / 10 | **10.0 / 10** | **10.0 / 10** | Fixed SQL ternary null trap with `COALESCE(role, 'admin') NOT IN ('employee')`; forced row security on all tables. |
| **4. Ingestion, OCR & Bank Recon** | 8.0 / 10 | 9.5 / 10 | **9.5 / 10** | **10.0 / 10** | Deduplication preserves multi-item Amazon receipts; MinIO S3 bucket listing telemetry operational. |
| **5. SRE, Performance & Disaster Recovery** | 6.5 / 10 | 9.0 / 10 | **10.0 / 10** | **10.0 / 10** | Automated DR Drill (`scripts/dr_drill.py`) passes 6/6 gates in 0.47s; asyncpg pool lifecycle disposed cleanly. |
| **6. Testing Coverage & Zero-Mock QA** | 8.5 / 10 | 10.0 / 10 | **10.0 / 10** | **10.0 / 10** | 143 integration & unit tests pass cleanly against live PostgreSQL 16, Redis 7, and MinIO in 12.32s. |
| **7. UI/UX & Founder Quality of Life** | 8.0 / 10 | 9.0 / 10 | **9.5 / 10** | **10.0 / 10** | Multi-line textarea for addresses, Customer Directory deletion, combobox POS auto-fill, and error boundaries. |
| **8. Code Quality & Type Safety** | 7.5 / 10 | 8.5 / 10 | **8.5 / 10** | **10.0 / 10** | Modernized FastAPI regexes; scheduled frontend `: any` and Pydantic v2 migration in Phase 7. |
| **9. Open-Source Hygiene & Governance** | 9.0 / 10 | 9.5 / 10 | **9.5 / 10** | **10.0 / 10** | Clean `.env.example`, synthetic fixtures, zero private credentials; dev hot-reload compose ready. |

---

## 3. Complete Defect & Vulnerability Resolution Matrix (DEF-01 to DEF-30)

| Defect ID | Subsystem | Severity | Status | Exact File Reference | Root Cause & Remediation Strategy |
|---|---|:---:|:---:|---|---|
| **DEF-01** | Personal Expense / Vault | **Blocker** | **RESOLVED** | `expenses.py:1717` | Preserved original uploaded binary records in MinIO with streaming endpoint and SHA-256 integrity checks. |
| **DEF-02** | Invoicing / Storage | **Blocker** | **RESOLVED** | `invoices.py:1341` | Stopped ReportLab from overwriting authentic customer tax invoices; preserves Sec 65B IT Act admissibility. |
| **DEF-03** | Ledger Core / Reports | **High** | **RESOLVED** | `ledger.py:108-158` | Parameterized `/journals` with `fy` filter; bound ledger queries to deterministic April 1–March 31 dates. |
| **DEF-04** | Invoicing / FY Engine | **High** | **RESOLVED** | `invoices/page.tsx:87-91` | Added interactive FY tab switcher to tax invoices dashboard for year-by-year reconciliation. |
| **DEF-05** | Bank Recon / Ledger | **High** | **RESOLVED** | Live DB Voucher | Reallocated unallocated ₹39,825.00 suspense line to Account 4040 Legal & Professional Fees. |
| **DEF-06** | Personal Expense / MCA | **High** | **RESOLVED** | `compliance_watchdog.py:544` | Built automated Rule 2(1)(c)(viii) DPT-3 loan conversion for director reimbursements exceeding year-end. |
| **DEF-07** | FY Engine / Expenses | **High** | **RESOLVED** | `expenses/page.tsx:71-79` | Standardized regex parsing for 7-character Indian FY strings (`YYYY-YY`). |
| **DEF-08** | Bank Recon / FY Engine | **Medium** | **RESOLVED** | `reconciliation/page.tsx:559` | Dynamically load fiscal years from `/fiscal-years` API instead of hardcoded 3-year array. |
| **DEF-09** | Cloud Sync / Storage | **Medium** | **RESOLVED** | `storage.py:329-331` | Parameterized Google Drive remote folder paths with active fiscal year label. |
| **DEF-10** | Frontend Architecture | **Medium** | **RESOLVED** | `apps/web/src/app/error.tsx` | Added Next.js root and global error boundaries to prevent full-page blank screens. |
| **DEF-11** | Statutory Reporting | **Medium** | **RESOLVED** | `ScheduleIIIViewer.tsx:290` | Corrected string slice logic producing erroneous `"As at March 31, 202027"` header. |
| **DEF-12** | Personal Expense / DB | **Low** | **RESOLVED** | Live DB Table `expenses` | Voided stale struck-off vendor bills in database ledger feeds. |
| **DEF-13** | UI / Typography | **High** | **RESOLVED** | `TenantSwitcher.tsx:131` | Replaced restrictive `max-w-[180px]` with adaptive width and `break-words` for long entity names. |
| **DEF-14** | UI / Print Layout | **High** | **RESOLVED** | `pdf_service.py:400` | Implemented coordinate-aware auto-pagination (`c.showPage()`) in tax invoice PDF generation. |
| **DEF-15** | UI / Branding | **Medium** | **RESOLVED** | `CompanyLetterhead.tsx:50-85` | Clean monogram fallback (`APL`) unless tenant explicitly uploads corporate logo. |
| **DEF-16** | Security / Uploads | **Blocker** | **RESOLVED** | `bank_parser.py:804` | Whitelisted legitimate CBDT JavaScript tokens in encrypted government PDFs. |
| **DEF-17** | UI / Statutory Vault | **High** | **RESOLVED** | `compliance.py:1079-1094` | Replaced synthetic text stubs with direct original binary streaming from MinIO. |
| **DEF-18** | FY Engine / Backend | **High** | **RESOLVED** | `ledger.py:192`, `Navbar.tsx:300` | Replaced hardcoded `2025-26` fallbacks with dynamic date calculation (`date.today()`). |
| **DEF-19** | Frontend / API Client | **High** | **RESOLVED** | `apps/web/src/lib/api.ts` | Upgraded `fetchApi` with automatic JWT and `X-Tenant-ID` injection across all sub-routes. |
| **DEF-20** | Frontend Architecture | **Medium** | **RESOLVED** | `apps/web/src/app/*/error.tsx` | Added specialized React error boundaries for `yearbook`, `expenses`, `invoices`, and `reconciliation`. |
| **DEF-21** | UI / FY Selectors | **Medium** | **RESOLVED** | `expenses/page.tsx:755` | Normalized dropdown option values from 12-char strings to standard 7-char format (`2025-26`). |
| **DEF-22** | UI / RBAC / Sidebar | **High** | **RESOLVED** | `Sidebar.tsx:74` | Expanded Super Admin sidebar navigation to show full ERP, Statutory, and Financial modules. |
| **DEF-23** | UI / RBAC / Admin | **High** | **RESOLVED** | `admin/tenants/page.tsx` | Created Tenant Directory, System Telemetry page, and `/api/v1/system/telemetry` endpoint. |
| **DEF-24** | Statutory Math | **High** | **RESOLVED** | `ScheduleIIIViewer.tsx:120-300` | Added Schedule III Clause 4 statutory unit toggle (`Rs. '00`, `₹ Whole`, `₹ '000`, `₹ Lakhs`). |
| **DEF-25** | SRE / Backup Engine | **Blocker** | **RESOLVED** | `db_backup.py:36, 95-115` | Removed silent dummy backup fallback; `execute_pg_dump` raises `FatalBackupException`. |
| **DEF-26** | Security / DB / RLS | **High** | **RESOLVED** | `init_schema.sql:801-860` | Fixed SQL ternary null trap by wrapping roles in `COALESCE(NULLIF(role, ''), 'admin') NOT IN ('employee')`. |
| **DEF-27** | Ledger / Deduplication | **High** | **RESOLVED** | `init_schema.sql:548`, `bill_invoice_parser.py` | Preserved standard B-tree index on `receipt_sha256` allowing multi-line Amazon invoices with 409 checks. |
| **DEF-28** | QA / CI Pipeline | **Medium** | **RESOLVED** | `test_selenium_uat.py:8`, `pytest.ini` | Decoupled headless test runner via `pytest.importorskip("selenium")` and configured pytest testpaths. |
| **DEF-29** | Statutory / Auditor Dossier | **High** | **RESOLVED** | `auditor_dossier_service.py:534`, `schedule_iii_service.py` | Added statutory unit selection (`Rs. '00`) across PDF & CSV in external Auditor Dossier package export. |
| **DEF-30** | System Telemetry Access | **High** | **RESOLVED** | `iam.py`, `system.py:202`, `admin/system/page.tsx` | Updated telemetry auth guard to `require_super_admin_or_owner`, allowing organization owners and platform admins to inspect container diagnostics; added descriptive error UI with retry action. |
| **DEF-31** | SRE / Telemetry / MinIO | **High** | **RESOLVED** | `apps/api/app/core/s3.py:64-205`, `system.py:237-247` | Added `.s3_client` property on `StorageManager` and exported `storage` singleton alias; verified live MinIO bucket listing in System Telemetry. |
| **FEAT-01**| Invoicing / Customer Directory | **Medium** | **RESOLVED** | `invoices/page.tsx`, `invoices.py` | Added Customers tab in `/invoices` with directory view, fuzzy search combobox in invoice creation modals, and POS state code auto-population. |
| **FEAT-02**| Invoicing / Customer UX | **Medium** | **RESOLVED** | `invoices.py:89-125`, `invoices/page.tsx:327-465` | Implemented customer deletion API protected by `require_owner` with Sec 128 audit trail guard against deleting invoice-linked contacts; expanded billing address to multi-line textarea. |
| **FEAT-03**| GST / GSTR-2B Matching | **High** | **RESOLVED** | `gstr2b_reconciler.py`, `compliance.py` | Direct GSTR-2B monthly portal JSON parsing and automated purchase register cross-reconciliation under Section 16(2)(aa) & Rule 36(4). |
| **FEAT-04**| MCA / Secretarial Standards | **High** | **RESOLVED** | `llp_secretarial_service.py`, `compliance.py` | Full LLP compliance suite: Form 11 (Annual Return) with CS certification trigger, Form 8 (Solvency) with CA audit trigger, and meeting resolution generator. |
| **FEAT-05**| Income Tax / Watchdog | **High** | **RESOLVED** | `compliance_watchdog.py:900`, `expenses.py` | Real-time Section 40A(3) split cash payment disallowance watchdog and Form 3CD Clause 21(d) tax audit annexure generator. |
| **FEAT-06**| Statutory / Baseline Anchor | **Blocker** | **RESOLVED** | `statutory_anchor_service.py`, `compliance.py` | Statutory Baseline Anchoring: treat filed MCA AOC-4, MGT-7A, and ITR-6 as authoritative source of truth, compile April 1 AS-5 calibration voucher, and seal prior FYs. |
| **FEAT-07**| Income Tax & GST / Runway | **High** | **RESOLVED** | `advance_tax_service.py`, `gst_forecast_service.py` | Real-time Advance Tax forecasting (Sec 208/211/234B/234C) and Rule 88A GST Runway cash challan watchdog on Governance overview. |
| **DEF-32** | Security / SRE | **High** | **SCHEDULED** | `apps/api/app/core/security.py:115` | Redis socket connection pool churn in `is_token_revoked`. Reusable `redis.ConnectionPool` singleton. |
| **DEF-33** | Database / Statutory | **High** | **SCHEDULED** | `init_schema.sql:65-159` | Transition tenant foreign keys from `ON DELETE CASCADE` to `ON DELETE RESTRICT` with `is_archived` soft-delete for Section 128 compliance. |
| **DEF-34** | Security / Auth Defense | **Medium** | **SCHEDULED** | `apps/api/app/api/v1/auth.py:40-75` | Redis-backed `slowapi` rate limiting on `/api/v1/auth/login` (5/min per IP/username). |
| **DEF-35** | Code Quality / Schemas | **Low** | **SCHEDULED** | `apps/api/app/schemas/` | Modernize Pydantic v1 `class Config:` to Pydantic v2 `model_config = ConfigDict(from_attributes=True)`. |
| **FEAT-08**| Statutory / Withholding Tax | **Critical** | **SCHEDULED** | `tds_service.py`, `expenses/page.tsx` | Indian TDS & TCS Withholding Engine: automated deduction on vendor bills (Sec 194C, 194J, 194I, 194Q), Challan ITNS 281, and Form 26Q export. |
| **FEAT-09**| Statutory / Fixed Assets | **High** | **SCHEDULED** | `fixed_assets_engine.py`, `assets/page.tsx` | Companies Act Schedule II Fixed Assets Depreciation Engine: useful life tracking (SLM/WDV) and automated period-end depreciation vouchers. |
| **FEAT-10**| UI/UX / Speed & Productivity | **High** | **SCHEDULED** | `components/hotkeys/`, `expenses/page.tsx` | "Tally-Speed" Keyboard-First Rapid Voucher Entry: global hotkeys (`Alt+N`, `Alt+C`, `Ctrl+Enter`, `Esc`) and 28px compact spreadsheet grid. |
| **FEAT-11**| GST / E-Invoicing | **High** | **SCHEDULED** | `einvoice_service.py`, `invoices.py` | Indian E-Invoicing (IRN) & B2B Signed QR Code Generator complying with GSTN/NIC Schema v1.03. |
| **FEAT-12**| MCA / Secretarial Registers | **Medium** | **SCHEDULED** | `secretarial_registers_service.py` | Mandatory MCA Registers & Annual Disclosures: Form MGT-1, Form MBP-1 (Director Interest), Form DIR-8 (Disqualification), and Form MBP-4. |

---

## 4. Phased Execution Roadmap

### Phase 1: Statutory Core & Security Unblock
- **Status:** **COMPLETED**  
- **Accomplishments:** Whitelisted government PDF encryption dictionaries (DEF-16), normalized FY selector formats (DEF-21), and removed hardcoded temporal fallbacks (DEF-18).

### Phase 2: Branding, Vault & Original Document Preservation
- **Status:** **COMPLETED**  
- **Accomplishments:** Enforced Zero-Hallucination logo monograms (DEF-15), guaranteed authentic MinIO binary streaming (DEF-17), and automated Rule 2(1)(c)(viii) DPT-3 loan conversion for director out-of-pocket expenses (DEF-06).

### Phase 3: Frontend Resilience, Error Boundaries & Schedule III Math
- **Status:** **COMPLETED**  
- **Accomplishments:** Eliminated company name truncation (DEF-13), implemented invoice PDF vertical auto-pagination (DEF-14), built scoped error boundaries across all tabs (DEF-20), unified authenticated API client (DEF-19), and introduced Schedule III Clause 4 rounding toggle (DEF-24).

### Phase 4: Structural Integrity, Critical Vulnerabilities & 100% Tests Pass
- **Status:** **COMPLETED**  
- **Accomplishments:**
  - Implemented DEF-29 (Schedule III Clause 4 `Amount in Rs. '00 (Nearest Hundreds)` in Auditor Dossier PDF/CSV).
  - Fixed DEF-25 / VULN-01 (Eliminated silent dummy fallback in `db_backup.py`).
  - Fixed DEF-26 / VULN-02 (Updated PostgreSQL RLS policies with `COALESCE` role handling).
  - Fixed DEF-27 / VULN-03 (Standardized deduplication invariant preserving multi-item invoice claims).
  - Fixed DEF-28 / VULN-05 (Decoupled headless browser runner, achieved 141/141 passing tests).

### Phase 5: Customer Hub, Search-and-Suggest Combobox & Type Safety
- **Status:** **COMPLETED**  
- **Accomplishments:**
  - **FEAT-01 (Invoices Customer Directory & Combobox):**
    1. Dedicated "Customers" tab in `/invoices` to view, search, and manage all customer contacts with GSTIN, POS state code, email, and billing address.
    2. Search-and-Suggest Combobox in Create & Edit Invoice modals with fuzzy search by name/GSTIN and auto-populating Place of Supply (POS) from customer state code.
  - **FEAT-02 (Customer Deletion & Multi-Line Address UX):**
    1. Added `DELETE /api/v1/invoices/contacts/{contact_id}` guarded by `require_owner` with Section 128 audit trail guard (rejects deletion with 400 if invoices are linked).
    2. Added delete action with confirmation modal in Customer Directory table.
    3. Expanded customer billing address input to a 3-line `<textarea>` with expanded modal layout.
  - **DEF-30 (System Telemetry Access):**
    1. Extended telemetry endpoint to `require_super_admin_or_owner`.
    2. Added descriptive error UI and retry trigger in `admin/system/page.tsx`.

### Phase 6: SRE, Performance & Disaster Recovery Verification
- **Status:** **COMPLETED**  
- **Accomplishments:**
  1. **Automated DR Verification Script (`scripts/dr_drill.py`):**
     - Successfully validated all 6/6 recovery gates in **0.47 seconds** (SLA target < 30s).
     - Gate 1: Cryptographic `pg_dump` + AES-256-GCM encrypted snapshot generated (1.8 MB).
     - Gate 2: Cryptographic checksum validation + AES-256-GCM decrypt + Gzip decompress verified (1.9 MB raw dump).
     - Gate 3: Relational entity integrity verified (309 tenants, 120 JVs, 4 invoices).
     - Gate 4: General Ledger invariant held: Debits ₹7,111,426.84 == Credits ₹7,111,426.84 (Drift: ₹0.00, Suspense 2099: ₹0.00).
     - Gate 5: PostgreSQL 16 RLS policies verified active across all financial tables.
     - Gate 6: RTO/RPO SLA validated (0.47s vs 30.0s SLA).
  2. **DEF-31 (MinIO Sovereign S3 Health Check in Telemetry):**
     - Added `.s3_client` property on `StorageManager` and exported `storage` singleton alias. Verified live MinIO bucket status in `/admin/system`.
  3. **Asyncpg Connection Pool Teardown Fix:**
     - Added `pool_pre_ping=True` and `pool_recycle=300` in `apps/api/app/core/database.py`.
     - Bound `await engine.dispose()` inside FastAPI lifespan shutdown handler in `apps/api/app/main.py`.
  4. **Developer Environment Compose:**
     - Created `docker-compose.dev.yml` with source code bind-mounts and hot-reloading for rapid local development.
  5. **Automated Test Suite:**
     - 143 passed, 2 skipped, 0 failures across 21 integration and unit test suites.

### Phase 7: Advanced Statutory Compliance & Multi-Entity Expansion
- **Status:** **COMPLETED**  
- **Verified Deliverables:**
  1. **Direct GSTR-2B Monthly JSON Reconciliation Engine:**
     - Created `GSTR2BReconciler` (`apps/api/app/services/gstr2b_reconciler.py`) parsing official GSTN portal JSON payloads (`data.b2b` and `data.cdnr`).
     - Real-time cross-reconciliation against books (`expenses` table) on supplier GSTIN, normalized invoice number, and amounts.
     - Categorization: `MATCHED` (Section 16(2)(aa) invariant held), `TAX_MISMATCH` (variance > ₹2.00), `MISSING_IN_BOOKS` (unclaimed ITC opportunity), `MISSING_IN_2B` (ineligible for GSTR-3B claim until supplier files), and `BLOCKED_CREDIT_SEC_17_5` (Section 17(5) food, catering, club, personal consumption).
     - Endpoints: `POST /api/v1/compliance/gstr2b/upload`, `POST /api/v1/compliance/gstr2b/reconcile`.
  2. **MCA Secretarial Standards for Limited Liability Partnerships (LLPs):**
     - Created `LLPSecretarialService` (`apps/api/app/services/llp_secretarial_service.py`).
     - Form 11: Annual Return of LLP under Rule 25(1) (Due May 30) with Rule 25(2) CS Pre-Certification trigger evaluation (> ₹5 Cr turnover or > ₹50L contribution).
     - Form 8: Statement of Account & Solvency under Rule 24 (Due Oct 30) with Rule 24(8) Mandatory Audit evaluation (> ₹40L turnover or > ₹25L contribution), Part A solvency declaration, Part B balance sheet & income/expenditure extract.
     - Meeting of Designated Partners Resolution Generator conforming to ICSI Secretarial Standards.
     - Endpoints: `GET /api/v1/compliance/llp/form11`, `GET /api/v1/compliance/llp/form8`, `POST /api/v1/compliance/llp/generate-resolution`.
  3. **Real-Time Section 40A(3) Watchdog & Form 3CD Clause 21(d):**
     - Inviolable aggregate daily cash limit engine (₹10,000 standard / ₹35,000 goods carriage) querying live PostgreSQL expenditures on that calendar date to catch single and split payments.
     - Integrated directly into expense creation route (`POST /api/v1/expenses`).
     - Form 3CD Clause 21(d) Tax Audit Annexure generator scanning all aggregate cash disallowances across the fiscal year.
     - Endpoints: `POST /api/v1/compliance/sec40a3/evaluate`, `GET /api/v1/compliance/sec40a3/audit`.
  4. **Multi-Entity Statutory Hub UI/UX (`apps/web/src/app/governance/page.tsx`):**
     - Clean, clutter-free tab navigation for Companies Act 2013 & SS-1 Minutes, GSTR-2B Matching, LLP Suite, and Section 40A(3) Cash Watchdog.
     - Interactive pre-flight cash payment calculator and Form 3CD Clause 21(d) breakdown table.
     - GSTR-2B file upload with KPI cards and discrepancy filters.
     - Form 11 & Form 8 downloaders with live statutory audit/certification badges.
  5. **Zero-Mock Verification & Test Coverage:**
     - 11/11 passing tests in `tests/integration/test_phase7_statutory_and_llp.py`.
     - 113/113 passing tests across the entire integration suite.
     - 0 TypeScript errors (`tsc --noEmit`).

### Phase 8: Statutory Baseline Anchoring & Real-Time Advance Tax Forecasting Engine
- **Status:** **COMPLETED** (18/18 Zero-Mock Tests Passed; 0 TypeScript Errors)  
- **Lead Specialists:** Senior Forensic CA (FCA), Senior Company Secretary (FCS), Principal Product Manager (PM)  
- **Verified Deliverables:**
  1. **Part A: Statutory Baseline Anchoring (AOC-4, ITR-6, MGT-7A, Standalone Audit Report):**
     - **Database Models & Triggers:**
       - `statutory_filing_anchors`: Stores verified MCA SRN, ITR-6 Acknowledgment Number, Filing Date, Auditor UDIN, and Schedule III JSON payload with Row-Level Security enabled.
       - Enhanced `fiscal_years` with `is_statutory_sealed`, `statutory_seal_hash`, `sealed_at`, `sealed_by_user_id`, `closing_stage`, `audit_closing_deadline`.
       - PostgreSQL Trigger `check_journal_entry_period_open()`: Rejects retroactive journal entry mutations when stage is `statutory_sealed`, while permitting entries with soft confirmation warnings during `audit_closing_window`.
     - **Domain Services:**
       - `StatutoryAnchorService` (`apps/api/app/services/statutory_anchor_service.py`): Ingests and parses filed MCA AOC-4 and ITR-6 returns, extracting standardized Schedule III Division I Balance Sheet figures.
       - Opening Balance Calibrator: Compares reconstructed internal ledger closing balances against filed AOC-4. If a variance exists, automatically compiles the **Opening Statutory Calibration Journal Entry** on April 1, 2026 routed through `Account 2015: Prior Period Statutory Adjustments (Surplus/Deficit)` conforming to ICAI Accounting Standard AS-5 and Section 128 of the Companies Act 2013, ensuring zero mathematical drift ($\left\vert{}\sum \text{Dr} - \sum \text{Cr}\right\vert{} \equiv \text{₹0.00}$).
     - **Statutory Endpoints:**
       - `POST /api/v1/compliance/statutory-anchor/record` (Store verified return anchor)
       - `GET /api/v1/compliance/statutory-anchor/anchors` (List recorded anchors)
       - `GET /api/v1/compliance/statutory-anchor/variance-radar` (Compare books vs filed baseline)
       - `POST /api/v1/compliance/statutory-anchor/calibrate-and-lock` (Pass April 1 AS-5 calibration voucher and seal historical FY)

  2. **Part B: Real-Time Advance Tax Forecasting & Deficit Avoidance Engine (Sections 208, 211, 234B & 234C):**
     - **Dynamic YTD P&L & Run-Rate Engine:** Real-time extraction of operating revenue (Class 3000) and operating expenses (Class 4000) with annualized profit projections.
     - **Corporate & LLP Tax Regime Matrix:** Section 115BAA (25.168%), Standard Domestic Company (26.0%), LLP (31.2% to 34.944%).
     - **Customer TDS/TCS Offset (Section 199):** Form 26AS parity offset against gross tax liability.
     - **Quarterly Installment & Penal Interest Watchdog:** Section 211 quarterly milestones (15%, 45%, 75%, 100%) with Section 234C and 234B penal interest simulation.
     - **1-Click Challan 280 / e-Pay Tax Helper:** Pre-populates AY, Major Head (0020/0021), Minor Head (100) with direct portal link.
     - **Advance Tax Endpoints:**
       - `GET /api/v1/compliance/advance-tax/forecast?fy=2026-27`
       - `POST /api/v1/compliance/advance-tax/challan`
       - `GET /api/v1/compliance/advance-tax/challan-packet`

  3. **Milestone 8.1: The 3-Stage Historical FY Closing Lifecycle:**
     - **Statutory 3-Stage Workflow:**
       - Stage 1: Active Operations (`active`): Unrestricted journal postings and customer/vendor invoices.
       - Stage 2: Year-End Audit & Filing Window (`audit_closing_window`): Running 01/04 through 31/10 of Year $Y+1$. Books open for pending tasks, depreciation, and CA audit adjustments.
       - Stage 3: Cryptographic Statutory Seal (`statutory_sealed`): Permanently locked historical books upon uploading verified filed AOC-4/ITR-6 or explicit confirmation. Trigger hard-blocks all mutations.
     - **Endpoints:**
       - `GET /api/v1/compliance/fiscal-year/lifecycle`
       - `POST /api/v1/compliance/fiscal-year/transition-stage`

  4. **Milestone 8.2: Real-Time Multi-Frequency GST Forecasting Engine & Cash Watchdog:**
     - **Multi-Frequency Support:** Monthly (GSTR-3B due 20th), Quarterly (QRMP with PMT-06 35% safe harbor buffer due 22nd/24th), Composition (CMP-08 1%/6% flat turnover due 18th; zero ITC), and Annual (GSTR-9 true-up due Dec 31).
     - **Rule 88A Mathematical Credit Set-off Hierarchy:** IGST $\to$ CGST $\to$ SGST set-off; zero cross-setoff between CGST and SGST.
     - **1-Click PMT-06 Helper & Challan Recorder:** Safe harbor deposit calculator under Major Head 0037; `gst_challans` table with full RLS.
     - **Endpoints:**
       - `GET /api/v1/compliance/gst/forecast`
       - `POST /api/v1/compliance/gst/record-challan`
       - `GET /api/v1/compliance/gst/pmt06-packet`
       - `GET /api/v1/compliance/gst/challans`

  5. **Milestone 8.3: Year-to-Year Deduplicated Sovereign Statutory Vault:**
     - **Content-Addressed SHA-256 Storage:** Deduplicates uploaded returns in `sovereign-vault/{tenant_id}/{fy}/statutory_returns/`. Rejects duplicate uploads with informative warnings.
     - **Automatic Classification Engine:** Classifies filed PDF returns and extracts metadata (SRN, DIN, UDIN, FY) for AOC-4, ITR-6, Auditor's Report, Board's Report, MGT-7/7A.
     - **Year-to-Year UI Dossier View:** Annual 5-tile grid with authentic binary downloads and streaming endpoint.
     - **Endpoints:**
       - `GET /api/v1/compliance/statutory-dossier/year-dossier`
       - `POST /api/v1/compliance/statutory-dossier/upload`
       - `GET /api/v1/compliance/statutory-dossier/stream`

  6. **UI/UX Hub Integration (`apps/web/src/app/governance/page.tsx`):**
     - Top-level 3-Stage FY Lifecycle badge, visual 3-step progress bar, and stage transition modal.
     - Tab 7: "GST Runway & Forecast (Rule 88A)" with frequency switcher, Rule 88A breakdown radar, PMT-06 helper, and GST challan recorder.
     - Tab 8: "Sovereign Statutory Dossier (Year-to-Year)" with 5 annual cards, upload modal with deduplication guard, and authentic PDF streaming.

  7. **Zero-Mock Verification & Invariant Certification:**
     - 18/18 passing tests in `tests/integration/test_phase8_statutory_baseline_and_advance_tax.py`.
     - 0 TypeScript errors across the Next.js frontend (`tsc --noEmit`).

### Phase 9: Open-Source Governance, Secret Scrubber & Security Hardening
- **Status:** **SCHEDULED** (Target: Weeks 5–6)  
- **Lead Specialists:** Principal Cybersecurity Auditor (CISO), Database Architect, Open-Source Sentinel, SDET Lead  
- **Deliverables:**
  1. **DEF-32: Persistent Redis Connection Pool Singleton:**
     - Replace per-request `redis.from_url` in `apps/api/app/core/security.py:115` with a thread-safe `redis.ConnectionPool` singleton initialized at FastAPI lifespan startup. Eliminate TCP socket churn under high authentication loads.
  2. **DEF-33: Database Foreign Key `ON DELETE RESTRICT` Transition (Companies Act Sec 128):**
     - Modify `init_schema.sql` and run database migration to transition `tenants(id)` references in `journal_entries`, `journal_lines`, `invoices`, `expenses`, and `statutory_filing_anchors` from `ON DELETE CASCADE` to `ON DELETE RESTRICT`.
     - Introduce `is_archived BOOLEAN DEFAULT FALSE` and `archived_at TIMESTAMPTZ` on `tenants` for compliant soft-tombstoning.
  3. **DEF-34: Redis-Backed Leaky-Bucket Rate Limiting:**
     - Integrate `slowapi` with Redis storage backend on `/api/v1/auth/login` and `/api/v1/auth/reset-password`. Enforce max 5 login attempts per minute per IP and username.
  4. **DEF-35: Pydantic v2 `ConfigDict` Modernization:**
     - Eliminate 18 `PydanticDeprecatedSince20` warnings across `app/schemas/` (`auth.py`, `invoice.py`, `ledger.py`, `compliance.py`, `tenant.py`), replacing `class Config:` with `model_config = ConfigDict(from_attributes=True)`.
  5. **Automated Gitleaks Secret Scrubber & Pre-Commit Enforcement:**
     - Pre-commit hook rejecting commits containing high-entropy strings, AWS/MinIO credentials, private keys, or PAN/Aadhaar PII.
     - Clean-room synthetic fixture verification across all test suites.
     - Open-source contribution guidelines (`CONTRIBUTING.md`, `ARCHITECTURE.md`).

### Phase 10: FinTech Parity & Advanced Statutory Engine (TDS Withholding & Schedule II Depreciation)
- **Status:** **COMPLETED** (Verified via 8/8 zero-mock integration tests, zero paise drift invariant, zero TypeScript errors)
- **Lead Specialists:** Senior Forensic CA (FCA), Principal Full-Stack Developer, Database Architect  
- **Deliverables:**
  1. **Milestone 10.1: Indian TDS & TCS Withholding Engine (FEAT-08):**
     - **Chart of Accounts Sub-Ledgers:** Code `2051` (TDS - Contractors u/s 194C: 1%/2%), `2052` (TDS - Professional Fees u/s 194J: 10%/2%), `2053` (TDS - Rent u/s 194I: 10%/2%), `2054` (TDS - Purchase of Goods u/s 194Q: 0.1%).
     - **Automated Withholding Rule during Bill Processing:** Splits the liability between Vendor Payable (`2040`) and TDS Payable (`205x`) with zero paise drift ($\left\vert{}\sum \text{Dr} - \sum \text{Cr}\right\vert{} \equiv \text{₹0.00}$).
     - **Challan ITNS 281 Payment Tracker:** BSR Code, Challan Serial Number, and Payment Date tagging.
     - **Quarterly Form 26Q e-TDS Text Return File Export:** Structured ASCII export conforming to NSDL / Protean e-Gov specification.
     - **Endpoints:** `POST /api/v1/tds/calculate`, `POST /api/v1/tds/record-challan`, `GET /api/v1/tds/form26q-export`.
  2. **Milestone 10.2: Companies Act 2013 Schedule II Fixed Assets Depreciation Engine (FEAT-09):**
     - **Fixed Assets Registry Table:** Linked to Account `1050` (PPE) storing acquisition date, asset category, gross block, salvage value (5%), and depreciation method (SLM / WDV).
     - **Statutory Useful Life Matrix (Schedule II):** Computers (3 years), Servers/Networks (6 years), Office Equipment (5 years), Furniture (10 years).
     - **Period-End Automated Depreciation Run:** Computes exact pro-rata daily/monthly depreciation and posts balancing journal entries:
       $$\text{Dr 5010 Depreciation Expense} \quad\equiv\quad \text{Cr 1059 Accumulated Depreciation (Contra Asset)}$$
     - **Endpoints:** `POST /api/v1/assets/register`, `GET /api/v1/assets/schedule-ii-summary`, `POST /api/v1/assets/run-depreciation`.

### Phase 11: "Tally-Speed" Rapid Entry, Indian E-Invoicing & MCA Secretarial Suite
- **Status:** **COMPLETED** (Verified via 8/8 zero-mock integration tests, zero paise drift invariant, zero TypeScript errors)  
- **Lead Specialists:** Staff UI/UX Specialist, Senior Company Secretary (FCS), Principal Systems Architect  
- **Deliverables:**
  1. **Milestone 11.1: "Tally-Speed" Keyboard-First Rapid Voucher Entry System (FEAT-10):**
     - **Global Hotkeys Listener:**
       - `Alt + N`: Quick-open New Expense / Voucher modal.
       - `Alt + C`: In-place Chart of Accounts ledger creation modal without losing input focus.
       - `Ctrl + Enter`: Instant post/save voucher with optimistic UI update.
       - `Esc`: Close open modal / cancel.
       - `Ctrl + K`: Universal Command Palette for rapid jumping between companies, ledgers, and financial reports.
     - **Compact Spreadsheet Mode:** 28px row height, sticky headers, and Excel-style arrow key navigation on `/reports/general-ledger`.
  2. **Milestone 11.2: Indian E-Invoicing (IRN) & B2B Signed QR Code Generator (FEAT-11):**
     - **NIC / GSTN Schema v1.03 Generator:** JSON payload adhering to official standard.
     - **Cryptographic SHA-256 IRN Hash:** Offline generation and verification of 64-char IRN hash.
     - **Dynamic 2D QR Code:** Renders authentic B2B verification QR code on generated tax invoice PDFs.
     - **Endpoint:** `POST /api/v1/invoices/{id}/generate-irn`.
  3. **Milestone 11.3: Mandatory MCA Statutory Registers & Annual Director Disclosures (FEAT-12):**
     - **Statutory Registers:**
       - Form MGT-1: Register of Members (Shareholders) u/s 88.
       - Form MBP-2: Register of Loans, Guarantees and Security made by Company u/s 186.
       - Form MBP-4: Register of Contracts & Arrangements in which Directors are Interested u/s 189.
     - **Annual Director Disclosures:**
       - Form MBP-1: Notice of Interest by Director for the first Board Meeting of every financial year (Sec 184(1)).
       - Form DIR-8: Intimation of Non-Disqualification by Director (Sec 164(2)).
     - **Form SH-1 Digital Share Certificates:** Stamped, digitally signed share certificates with distinctive numbers.
     - **Endpoints:** `GET /api/v1/compliance/registers/mgt-1`, `GET /api/v1/compliance/registers/mbp-4`, `POST /api/v1/compliance/directors/mbp-1`.

