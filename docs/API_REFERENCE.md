# b00k5 REST API Reference Specification (OpenAPI 3.1)

## 1. Global Request & Authentication Architecture

* **Base URL:** `http://localhost:8000/api/v1`
* **Content Type:** `application/json` (except document uploads which use `multipart/form-data`)
* **Interactive Documentation (Swagger):** `http://localhost:8000/docs`
* **Machine-Readable OpenAPI Spec:** `http://localhost:8000/openapi.json`

### 1.1 Authentication & Multi-Tenant Headers

All protected endpoints require a valid JSON Web Token (JWT) in the HTTP `Authorization` header and support explicit tenant scoping:

| Header | Format | Description |
| :--- | :--- | :--- |
| `Authorization` | `Bearer <JWT_TOKEN>` | HS256-signed JWT carrying `sub` (User ID), `email`, and `tenant_id`. |
| `X-Tenant-ID` | `<UUID>` | Optional tenant override for multi-organization users. |

```bash
# Example Authenticated Request
curl -X GET http://localhost:8000/api/v1/compliance/dashboard \
  -H "Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6..." \
  -H "X-Tenant-ID: 11111111-1111-1111-1111-111111111111"
```

### 1.2 Rate Limiting Architecture

The authentication endpoints (`/auth/login`) enforce a **Leaky-Bucket Rate Limiter** backed by the Redis connection pool singleton:
* **Max Attempts:** 5 login requests per minute per IP / username key.
* **Exceeded Behavior:** Returns `HTTP 429 Too Many Requests` with a `Retry-After: <seconds>` response header.
* **Brute-Force Protection:** Automatically locks out suspect IPs after consecutive failures.

---

## 2. API Endpoints by Domain Router

### 2.1 Authentication Router (`/auth`)

#### `POST /api/v1/auth/login`
Authenticates credentials, enforces token-bucket rate limiting, and issues a JWT token.
* **Rate Limit:** 5 requests/min.
* **Request Body:**
  ```json
  {
    "email": "founder@yourcompany.in",
    "password": "<your-secure-password>"
  }
  ```
* **Response (200 OK):**
  ```json
  {
    "access_token": "eyJhbGciOi...",
    "token_type": "bearer",
    "user_id": "33333333-3333-3333-3333-333333333333",
    "email": "founder@yourcompany.in",
    "tenant_id": "11111111-1111-1111-1111-111111111111",
    "role": "owner"
  }
  ```
* **Error Response (429 Too Many Requests):**
  ```json
  {
    "detail": "Rate limit exceeded. Maximum 5 login attempts per minute allowed.",
    "retry_after_seconds": 48
  }
  ```

#### `POST /api/v1/auth/google/login`
1-click Google OAuth / Gmail sign-in with automatic user provisioning.
* **Request Body:**
  ```json
  {
    "email": "founder@yourstartup.com",
    "name": "Raghavendra Rao",
    "google_id": "1049281729481928"
  }
  ```

#### `POST /api/v1/auth/refresh`
Refreshes an active session token prior to expiry.

---

### 2.2 General Ledger Router (`/ledger`)

#### `GET /api/v1/ledger/accounts`
Retrieves the Schedule III Division I Chart of Accounts for the authenticated tenant.
* **Response (200 OK):**
  ```json
  [
    {
      "id": "a1111111-1111-1111-1111-111111111111",
      "code": "1001",
      "name": "Equity Share Capital",
      "classification": "EQUITY",
      "schedule_iii_head": "Share Capital",
      "current_balance": 100000.00
    },
    {
      "id": "a2222222-2222-2222-2222-222222222222",
      "code": "2105",
      "name": "Director Reimbursements Payable",
      "classification": "LIABILITY",
      "schedule_iii_head": "Other Current Liabilities",
      "current_balance": 301554.06
    }
  ]
  ```

#### `POST /api/v1/ledger/journal-entries`
Creates a double-entry voucher. Enforces $\sum \text{Debits} \equiv \sum \text{Credits}$.
* **Request Body:**
  ```json
  {
    "date": "2026-10-15",
    "entry_type": "STANDARD",
    "narration": "Founder seed working capital injection under Rule 2(1)(c)(viii)",
    "lines": [
      {
        "account_id": "3102-bank-account-uuid",
        "debit": 500000.00,
        "credit": 0.00,
        "narration": "HDFC Current Account receipt"
      },
      {
        "account_id": "2105-director-loan-uuid",
        "debit": 0.00,
        "credit": 500000.00,
        "narration": "Founder loan from personal funds"
      }
    ]
  }
  ```

#### `POST /api/v1/ledger/journal-entries/{id}/post`
Posts a draft voucher to the General Ledger. Engages the `enforce_journal_immutability` trigger.

#### `GET /api/v1/ledger/trial-balance`
Generates real-time Trial Balance verifying $\left\vert{}\sum \text{Dr} - \sum \text{Cr}\right\vert{} \equiv 0.00$.
* **Query Parameters:** `fiscal_year` (string), `as_of_date` (date).

#### `GET /api/v1/ledger/balance-sheet`
Generates Schedule III Non-Ind AS (Division I) Balance Sheet with automatic statutory rounding.
* **Query Parameters:** `as_of_date` (date), `rounding` (`auto` | `hundreds` | `lakhs` | `crores`).
* **Auto-Rounding Logic:** Evaluates turnover and automatically scales figures to `Rs. '00 (Nearest Hundreds)` for startups ($< ₹100\text{ Cr}$) per MCA Schedule III General Instructions Clause 4.

---

### 2.3 Invoices & Sales Router (`/invoices`)

#### `POST /api/v1/invoices`
Creates a GST-compliant tax invoice with automatic Place of Supply (POS) and auto-posts to the GL.
* **Request Body:**
  ```json
  {
    "customer_id": "contact-uuid",
    "invoice_number": "INV-2026-0042",
    "invoice_date": "2026-10-15",
    "due_date": "2026-11-14",
    "place_of_supply": "27",
    "items": [
      {
        "description": "Annual Enterprise SaaS Platform Subscription",
        "hsn_sac": "998313",
        "quantity": 1,
        "unit_price": 250000.00,
        "tax_rate": 18.0
      }
    ]
  }
  ```
* **Dynamic Place of Supply Evaluation:**
  * If customer state code (`27` MH) $\ne$ company state code (`29` KA): Evaluated as **Inter-State**. Applies **IGST 18%** (₹45,000.00). Total: ₹295,000.00.
  * If customer state code matches company: Evaluated as **Intra-State**. Applies **CGST 9%** + **SGST 9%**.

#### `GET /api/v1/invoices/contacts/search`
Typeahead combobox search for customer contacts with automated GSTIN state extraction.
* **Query Parameters:** `q` (string query).

---

### 2.4 Expenses & Bill OCR Router (`/expenses`)

#### `POST /api/v1/expenses/upload`
Uploads a scanned vendor bill or expense receipt (`multipart/form-data`) for asynchronous OCR.
* **Form Data:** `file` (PDF, PNG, JPEG).
* **Processing:** Celery `ocr_queue` extracts Vendor Name, Date, GSTIN, Line Items, and Total.

#### `POST /api/v1/expenses`
Records an approved expense voucher with director loan and Section 40A(3) checks.
* **Request Body:**
  ```json
  {
    "expense_date": "2026-10-15",
    "vendor_name": "Amazon Web Services India",
    "total_amount": 14500.00,
    "payment_mode": "DIRECTOR_PERSONAL",
    "is_director_loan": true,
    "dpt3_declaration_signed": true,
    "category": "Cloud Hosting & Infrastructure"
  }
  ```
* **Statutory Checks Executed:**
  * If `payment_mode == "PETTY_CASH"` and `total_amount > 10000.00`: Flags `sec40a3_violation = true` (Disallowance under Section 40A(3) of Income Tax Act).
  * If `is_director_loan == true`: Credits `Account 2105 (Director Reimbursements Payable)` and verifies Rule 2(1)(c)(viii) non-borrowed fund declaration.

---

### 2.5 Banking & 3-Tier Reconciliation Router (`/bank`)

#### `GET /api/v1/bank/statements`
Retrieves imported bank statements with multi-year fiscal year filtering.
* **Query Parameters:** `period_fy` (e.g., `FY 2026-27`, `LAST_5_YEARS`, or `ALL`).

#### `POST /api/v1/bank/statements/upload`
Uploads raw bank statement (PDF / CSV) into sovereign MinIO bucket and parses transaction lines.

#### `POST /api/v1/bank/statements/{id}/reconcile`
Executes the **3-Tier Reconciliation Cascade**:
* **Tier 1:** Deterministic exact UTR / Cheque reference match.
* **Tier 2:** Heuristic fuzzy match (exact amount, $[-2, +5]$ days date window, $>85\%$ narrative similarity).
* **Tier 3:** Routes unmatched records to `Account 2099 (Suspense)`.

---

### 2.6 Corporate Governance & Statutory Anchors (`/compliance`)

#### `GET /api/v1/compliance/dashboard`
Returns live countdowns and compounding penalty calculations for statutory MCA filings:
* `INC-20A` (Commencement of Business within 180 days).
* `DIR-3 KYC` (Annual Director KYC due 30 September; ₹5,000 late fee).
* `AOC-4` (Annual Financial Statements within 30 days of AGM; ₹100/day compounding fine).
* `MGT-7/7A` (Annual Return within 60 days of AGM; ₹100/day compounding fine).
* Section 173 Board Meeting interval watchdog (Max 120 days between consecutive meetings).

#### `GET /api/v1/compliance/fiscal-years`
Returns the status of all financial years (`active_operating`, `audit_closing_window`, `statutory_frozen`).

#### `POST /api/v1/compliance/statutory-anchors`
Ingests filed statutory returns (**MGT-7**, **AOC-4**, **ITR-6**) as certified sources of truth:
* **Request Body:**
  ```json
  {
    "fiscal_year": "FY 2025-26",
    "assessment_year": "AY 2026-27",
    "form_type": "AOC_4",
    "srn_or_ack_number": "F12345678",
    "filing_date": "2026-10-15",
    "schedule_iii_payload": {
      "share_capital": 100000.00,
      "reserves_and_surplus": -450000.00,
      "director_loans_2105": 301554.06
    }
  }
  ```
* **Effect:** Locks the anchor with SHA-256 integrity, establishes baseline opening balances for FY 2026-27, and auto-triggers statutory freezing of FY 2025-26.

---

### 2.7 Statutory Tax & GST Forecasting (`/compliance/tax`, `/compliance/gst`)

#### `GET /api/v1/compliance/tax/advance-tax-forecast`
Calculates mandatory quarterly Advance Tax installments and Section 234B/234C interest.
* **Query Parameters:** `fiscal_year` (string).
* **Response (200 OK):**
  ```json
  {
    "fiscal_year": "FY 2026-27",
    "assessment_year": "AY 2027-28",
    "tax_regime": "SECTION_115BAA",
    "effective_tax_rate": 25.168,
    "projected_annual_profit": 1200000.00,
    "gross_projected_tax": 302016.00,
    "tds_credits_claimed": 15000.00,
    "net_advance_tax_payable": 287016.00,
    "installments": [
      { "quarter": "Q1", "due_date": "2026-06-15", "pct": 15, "cumulative_due": 43052.40, "paid": 45000.00, "status": "COMPLIED" },
      { "quarter": "Q2", "due_date": "2026-09-15", "pct": 45, "cumulative_due": 129157.20, "paid": 130000.00, "status": "COMPLIED" },
      { "quarter": "Q3", "due_date": "2026-12-15", "pct": 75, "cumulative_due": 215262.00, "paid": 0.00, "status": "UPCOMING" },
      { "quarter": "Q4", "due_date": "2027-03-15", "pct": 100, "cumulative_due": 287016.00, "paid": 0.00, "status": "UPCOMING" }
    ],
    "interest_234c_penal": 0.00,
    "interest_234b_penal": 0.00
  }
  ```

#### `GET /api/v1/compliance/gst/forecast`
Forecasts quarterly, half-yearly, and annual GST liability applying Rule 88A ITC netting order.
* **Query Parameters:** `period_fy` (string), `frequency` (`monthly` | `quarterly`).

---

### 2.8 Document Vault & Auditor Dossier (`/vault`)

#### `GET /api/v1/vault/export-dossier`
Generates a complete, cryptographically verified Auditor Export Dossier (ZIP).
* **Query Parameters:** `fiscal_year` (string).
* **Package Contents:**
  1. `Schedule_III_Balance_Sheet.pdf` (Division I Non-Ind AS with Clause 4 auto-rounding).
  2. `Schedule_III_Profit_Loss.pdf`.
  3. `General_Ledger_Trial_Balance.xlsx`.
  4. `Statutory_Anchors_Verification.json`.
  5. `Bank_Reconciliation_Summary.pdf`.
  6. `manifest.sha256` (Cryptographic checksum of all dossier artifacts).

---

### 2.9 System Telemetry & SRE DR Drill (`/system`)

#### `POST /api/v1/system/dr-drill`
Executes the live 6-gate Disaster Recovery Drill verifying RTO SLA ($< 30\text{s}$) and zero ledger drift.
* **Response (200 OK):**
  ```json
  {
    "status": "PASS",
    "execution_time_seconds": 0.58,
    "gates_evaluated": 6,
    "gates_passed": 6,
    "source_ledger_balance": 74694900.38,
    "recovered_ledger_balance": 74694900.38,
    "ledger_drift": 0.00,
    "rto_sla_met": true
  }
  ```

---

## Complete Auto-Generated OpenAPI Endpoint Catalog

| Method | Path | Summary |
| :--- | :--- | :--- |
| `GET` | `/` | Health Check |
| `GET` | `/api/v1/assets/depreciation-runs` | List Depreciation Runs |
| `POST` | `/api/v1/assets/register` | Register Fixed Asset |
| `GET` | `/api/v1/assets/registry` | List Fixed Assets |
| `POST` | `/api/v1/assets/run-depreciation` | Execute Depreciation Run |
| `GET` | `/api/v1/assets/schedule-ii-summary` | Get Schedule Ii Summary |
| `POST` | `/api/v1/auth/google/login` | Google Login |
| `POST` | `/api/v1/auth/login` | Login |
| `POST` | `/api/v1/auth/logout` | Logout |
| `GET` | `/api/v1/auth/me` | Get Me |
| `POST` | `/api/v1/auth/switch-tenant` | Auth Switch Tenant |
| `POST` | `/api/v1/backup/backup-database` | Backup Trigger Alias |
| `GET` | `/api/v1/backup/backup-logs` | Backup Logs Alias |
| `POST` | `/api/v1/backup/checkpoint` | Backup Checkpoint Alias |
| `GET` | `/api/v1/backup/logs` | Backup Logs Alias |
| `POST` | `/api/v1/backup/minio-checkpoint` | Backup Checkpoint Alias |
| `GET` | `/api/v1/backup/minio-snapshots` | Backup Snapshots Alias |
| `POST` | `/api/v1/backup/restore` | Backup Restore Alias |
| `GET` | `/api/v1/backup/snapshots` | Backup Snapshots Alias |
| `POST` | `/api/v1/backup/trigger` | Backup Trigger Alias |
| `POST` | `/api/v1/banking/batch-allocate` | Batch Allocate Lines |
| `POST` | `/api/v1/banking/lines/{line_id}/allocate-suspense` | Allocate Suspense |
| `POST` | `/api/v1/banking/lines/{line_id}/confirm-match` | Confirm Line Match |
| `POST` | `/api/v1/banking/lines/{line_id}/route-to-suspense` | Route Line To Suspense |
| `POST` | `/api/v1/banking/lines/{line_id}/unreconcile` | Unreconcile Statement Line |
| `GET` | `/api/v1/banking/pending-justifications` | Get Pending Justifications |
| `POST` | `/api/v1/banking/reconcile-all` | Reconcile All Statements |
| `GET` | `/api/v1/banking/statements` | List Statements |
| `GET` | `/api/v1/banking/statements/{statement_id}` | Get Statement Details |
| `POST` | `/api/v1/banking/statements/{statement_id}/file` | Upload Statement File |
| `POST` | `/api/v1/banking/statements/{statement_id}/reconcile` | Execute Reconciliation |
| `POST` | `/api/v1/banking/upload` | Upload Bank Statement |
| `POST` | `/api/v1/banking/upload-statement` | Upload Bank Statement |
| `POST` | `/api/v1/batch/expenses` | Upload Multiple Expenses |
| `POST` | `/api/v1/batch/statements` | Upload Multiple Statements |
| `POST` | `/api/v1/compliance/advance-tax/challan` | Record Advance Tax Challan Endpoint |
| `GET` | `/api/v1/compliance/advance-tax/challan-packet` | Get Advance Tax Challan Packet Endpoint |
| `GET` | `/api/v1/compliance/advance-tax/forecast` | Get Advance Tax Forecast Endpoint |
| `GET` | `/api/v1/compliance/dashboard` | Get Compliance Dashboard |
| `GET` | `/api/v1/compliance/directors` | Get Tenant Director Roster |
| `GET` | `/api/v1/compliance/download-document/{doc_code}` | Download Statutory Document |
| `POST` | `/api/v1/compliance/dpt3-declaration` | Generate Dpt3 Loan Declaration |
| `POST` | `/api/v1/compliance/evaluate-bm-cadence` | Evaluate Board Meeting Cadence |
| `POST` | `/api/v1/compliance/events` | Create Compliance Event |
| `GET` | `/api/v1/compliance/fiscal-year/lifecycle` | Get Fiscal Year Lifecycle Endpoint |
| `POST` | `/api/v1/compliance/fiscal-year/transition-stage` | Transition Fiscal Year Stage Endpoint |
| `POST` | `/api/v1/compliance/generate-document` | Generate Statutory Document |
| `POST` | `/api/v1/compliance/generate-letterhead` | Generate Company Letterhead |
| `GET` | `/api/v1/compliance/gst/challans` | List Gst Challans Endpoint |
| `GET` | `/api/v1/compliance/gst/forecast` | Get Gst Forecast Endpoint |
| `GET` | `/api/v1/compliance/gst/pmt06-packet` | Get Pmt06 Packet Endpoint |
| `POST` | `/api/v1/compliance/gst/record-challan` | Record Gst Challan Endpoint |
| `POST` | `/api/v1/compliance/gstr2b/reconcile` | Reconcile Gstr2B Payload Endpoint |
| `POST` | `/api/v1/compliance/gstr2b/upload` | Upload Gstr2B Json Endpoint |
| `GET` | `/api/v1/compliance/llp/form11` | Get Llp Form11 Packet Endpoint |
| `GET` | `/api/v1/compliance/llp/form8` | Get Llp Form8 Packet Endpoint |
| `POST` | `/api/v1/compliance/llp/generate-resolution` | Generate Llp Resolution Endpoint |
| `GET` | `/api/v1/compliance/meetings` | List Corporate Meetings |
| `POST` | `/api/v1/compliance/meetings/{id}/sign-dsc` | Sign Corporate Meeting Dsc |
| `GET` | `/api/v1/compliance/sec40a3/audit` | Audit Sec40A3 Fiscal Year Endpoint |
| `POST` | `/api/v1/compliance/sec40a3/evaluate` | Evaluate Candidate Cash Payment Endpoint |
| `POST` | `/api/v1/compliance/sign-document` | Sign Statutory Document |
| `GET` | `/api/v1/compliance/statutory-anchor/anchors` | Get Statutory Anchors Endpoint |
| `POST` | `/api/v1/compliance/statutory-anchor/calibrate-and-lock` | Calibrate And Lock Fy Endpoint |
| `POST` | `/api/v1/compliance/statutory-anchor/record` | Record Statutory Anchor Endpoint |
| `GET` | `/api/v1/compliance/statutory-anchor/variance-radar` | Get Statutory Variance Radar Endpoint |
| `GET` | `/api/v1/compliance/statutory-documents-status` | Get Statutory Documents Status |
| `GET` | `/api/v1/compliance/statutory-dossier/stream` | Stream Statutory Dossier Document Endpoint |
| `POST` | `/api/v1/compliance/statutory-dossier/upload` | Upload Statutory Dossier Document Endpoint |
| `GET` | `/api/v1/compliance/statutory-dossier/year-dossier` | Get Year Statutory Dossier Endpoint |
| `POST` | `/api/v1/compliance/update-company-profile` | Update Company Profile |
| `POST` | `/api/v1/compliance/verify-signature` | Verify Document Signature |
| `POST` | `/api/v1/compliance/{event_id}/complete` | Mark Event Complete |
| `GET` | `/api/v1/dsc/audit-log` | List Dsc Audit Trail |
| `POST` | `/api/v1/dsc/request-digest` | Request Document Digest |
| `POST` | `/api/v1/dsc/submit-signature` | Submit Dsc Signature |
| `GET` | `/api/v1/expenses` | List Expenses |
| `POST` | `/api/v1/expenses` | Create Expense |
| `GET` | `/api/v1/expenses/` | List Expenses |
| `POST` | `/api/v1/expenses/` | Create Expense |
| `GET` | `/api/v1/expenses/categories` | Get Expense Categories |
| `GET` | `/api/v1/expenses/export-auditor-package` | Export Auditor Package |
| `POST` | `/api/v1/expenses/scan-bill` | Scan Vendor Bill |
| `POST` | `/api/v1/expenses/settle-reimbursement` | Settle Director Reimbursement |
| `GET` | `/api/v1/expenses/summary` | Get Expenses Summary |
| `POST` | `/api/v1/expenses/sync-gl` | Trigger Expenses Gl Sync |
| `DELETE` | `/api/v1/expenses/{expense_id}` | Strike Off Expense |
| `PUT` | `/api/v1/expenses/{expense_id}` | Update Expense |
| `GET` | `/api/v1/expenses/{expense_id}/audit-logs` | Get Expense Audit Logs |
| `GET` | `/api/v1/expenses/{expense_id}/receipt` | Download Expense Receipt |
| `POST` | `/api/v1/expenses/{expense_id}/receipt` | Upload Expense Receipt |
| `GET` | `/api/v1/health` | Health Check |
| `GET` | `/api/v1/iam/roles-matrix` | Get Roles Permissions Matrix |
| `GET` | `/api/v1/iam/users` | List Organization Users |
| `POST` | `/api/v1/iam/users` | Invite User To Organization |
| `DELETE` | `/api/v1/iam/users/{membership_id}` | Revoke Member Access |
| `PUT` | `/api/v1/iam/users/{membership_id}` | Update Member Role |
| `GET` | `/api/v1/invoices/` | List Invoices |
| `POST` | `/api/v1/invoices/` | Create Invoice |
| `GET` | `/api/v1/invoices/contacts` | List Contacts |
| `POST` | `/api/v1/invoices/contacts` | Create Contact |
| `DELETE` | `/api/v1/invoices/contacts/{contact_id}` | Delete Contact |
| `PUT` | `/api/v1/invoices/contacts/{contact_id}` | Update Contact |
| `GET` | `/api/v1/invoices/export/gstr-1` | Export Gstr1 Json |
| `GET` | `/api/v1/invoices/gst-threshold-status` | Get Gst Threshold Status |
| `GET` | `/api/v1/invoices/hsn-catalog` | Get Hsn Catalog |
| `POST` | `/api/v1/invoices/import` | Import Razorpay Invoices |
| `POST` | `/api/v1/invoices/import/parse` | Parse Razorpay Invoice File |
| `GET` | `/api/v1/invoices/next-number` | Get Next Invoice Number |
| `POST` | `/api/v1/invoices/razorpay/import` | Import Razorpay Invoices |
| `POST` | `/api/v1/invoices/razorpay/parse` | Parse Razorpay Invoice File |
| `POST` | `/api/v1/invoices/scan-invoice` | Scan Customer Invoice |
| `GET` | `/api/v1/invoices/uqc-catalog` | Get Uqc Catalog |
| `GET` | `/api/v1/invoices/{invoice_id}` | Get Invoice |
| `PUT` | `/api/v1/invoices/{invoice_id}` | Update Invoice |
| `GET` | `/api/v1/invoices/{invoice_id}/download` | Download Invoice Pdf |
| `GET` | `/api/v1/invoices/{invoice_id}/einvoice` | Get Invoice Einvoice |
| `POST` | `/api/v1/invoices/{invoice_id}/generate-irn` | Generate Invoice Irn |
| `GET` | `/api/v1/invoices/{invoice_id}/pdf` | Download Invoice Pdf |
| `POST` | `/api/v1/invoices/{invoice_id}/pdf` | Upload Invoice Pdf |
| `POST` | `/api/v1/invoices/{invoice_id}/strike-off` | Strike Off Invoice |
| `GET` | `/api/v1/ledger/accounts` | List Accounts |
| `POST` | `/api/v1/ledger/accounts` | Create Account |
| `POST` | `/api/v1/ledger/entries` | Create Journal Entry |
| `POST` | `/api/v1/ledger/entries/audit-adjustment` | Create Audit Adjustment Entry |
| `GET` | `/api/v1/ledger/fiscal-years` | List Fiscal Years |
| `GET` | `/api/v1/ledger/journals` | List Journal Entries |
| `GET` | `/api/v1/ledger/reports/schedule-iii-balance-sheet` | Get Ledger Schedule Iii Report |
| `GET` | `/api/v1/ledger/trial-balance` | Get Trial Balance |
| `POST` | `/api/v1/ledger/year-end-close` | Run Year End Close |
| `GET` | `/api/v1/payroll/contractor-payments` | List Contractor Payments |
| `POST` | `/api/v1/payroll/contractor-payments` | Create Contractor Payment |
| `GET` | `/api/v1/payroll/contractor-payments/export/bank-cms` | Export Contractor Bank Cms |
| `POST` | `/api/v1/payroll/contractor-payments/quick-pay` | Quick Pay Contractor |
| `POST` | `/api/v1/payroll/contractor-payments/{payment_id}/accrue` | Accrue Contractor Payment |
| `POST` | `/api/v1/payroll/contractor-payments/{payment_id}/disburse` | Disburse Contractor Payment |
| `POST` | `/api/v1/payroll/contractor-payments/{payment_id}/strike-off` | Strike Off Contractor Payment |
| `GET` | `/api/v1/payroll/contractors` | List Contractors |
| `POST` | `/api/v1/payroll/contractors` | Create Contractor |
| `GET` | `/api/v1/payroll/contractors/{contractor_id}` | Get Contractor |
| `GET` | `/api/v1/payroll/contractors/{contractor_id}/form-16a` | Get Form 16A |
| `GET` | `/api/v1/payroll/contractors/{contractor_id}/form-16a/pdf` | Download Form 16A Pdf |
| `GET` | `/api/v1/payroll/employees` | List Employees |
| `POST` | `/api/v1/payroll/employees` | Create Employee |
| `GET` | `/api/v1/payroll/employees/{employee_id}` | Get Employee |
| `PUT` | `/api/v1/payroll/employees/{employee_id}` | Update Employee |
| `GET` | `/api/v1/payroll/employees/{employee_id}/form-16` | Get Form 16 |
| `GET` | `/api/v1/payroll/employees/{employee_id}/form-16/pdf` | Download Form 16 Pdf |
| `POST` | `/api/v1/payroll/employees/{employee_id}/salary-structure` | Add Salary Structure |
| `GET` | `/api/v1/payroll/my-payslips` | Get My Payslips |
| `GET` | `/api/v1/payroll/payslips/{payslip_id}` | Get Payslip |
| `GET` | `/api/v1/payroll/runs` | List Payroll Runs |
| `POST` | `/api/v1/payroll/runs` | Initialize Payroll Run |
| `GET` | `/api/v1/payroll/runs/{run_id}` | Get Payroll Run Detail |
| `POST` | `/api/v1/payroll/runs/{run_id}/calculate` | Recalculate Payroll Run |
| `PATCH` | `/api/v1/payroll/runs/{run_id}/payslips/{payslip_id}` | Inline Adjust LOP, Bonus, Reimbursement & F&F |
| `POST` | `/api/v1/payroll/runs/{run_id}/submit-approval` | Maker Submit Payroll Run for Approval |
| `POST` | `/api/v1/payroll/runs/{run_id}/approve` | Checker Approve Payroll Run |
| `POST` | `/api/v1/payroll/runs/{run_id}/reject` | Checker Reject Payroll Run Back to Calculated |
| `POST` | `/api/v1/payroll/employees/invite` | Invite Employee for Tokenized Self-Onboarding |
| `POST` | `/api/v1/payroll/employees/bulk-invite` | Bulk Invite Employees via CSV/JSON |
| `GET` | `/api/v1/payroll/integrations/razorpayx` | Check RazorpayX Payout Integration Status |
| `POST` | `/api/v1/payroll/integrations/razorpayx` | Save Encrypted RazorpayX Payout Credentials |
| `POST` | `/api/v1/payroll/runs/{run_id}/disburse-payouts` | Initiate Payouts via RazorpayX or Bank CMS Adapter |
| `GET` | `/api/v1/payroll/onboarding/{token}` | Validate Employee Self-Onboarding Token |
| `POST` | `/api/v1/payroll/onboarding/{token}/complete` | Complete Employee Self-Onboarding |
| `GET` | `/api/v1/payroll/ess/me` | Employee Self-Service Profile & Declarations |
| `PUT` | `/api/v1/payroll/ess/me` | Update Employee Self-Service Bank & Tax Regime |
| `POST` | `/api/v1/payroll/ess/tax-declarations` | Submit Employee Chapter VI-A Tax Declaration |
| `POST` | `/api/v1/payroll/webhooks/razorpayx` | HMAC-Verified RazorpayX Payout Status Webhook |
| `GET` | `/api/v1/payroll/runs/{run_id}/export/bank-cms` | Export Payroll Bank Cms |
| `GET` | `/api/v1/payroll/runs/{run_id}/export/epfo-ecr` | Export Epfo Ecr |
| `GET` | `/api/v1/payroll/runs/{run_id}/export/esic` | Export Esic Return |
| `GET` | `/api/v1/payroll/runs/{run_id}/export/pt` | Export Pt Return |
| `POST` | `/api/v1/payroll/runs/{run_id}/lock-and-post-accrual` | Lock And Post Accrual |
| `GET` | `/api/v1/payroll/runs/{run_id}/payslips` | List Payslips For Run |
| `POST` | `/api/v1/payroll/runs/{run_id}/post-disbursement` | Post Disbursement |
| `POST` | `/api/v1/payroll/salary-structures` | Create Salary Structure |
| `POST` | `/api/v1/payroll/tax-declarations` | Submit Tax Declaration |
| `GET` | `/api/v1/payroll/yearbook-summary` | Get Yearbook Compensation Summary |
| `POST` | `/api/v1/pricing/calculate` | Calculate Pricing |
| `POST` | `/api/v1/pricing/reverse-calculate` | Reverse Calculate Pricing |
| `POST` | `/api/v1/reconciliation/batch-allocate` | Batch Allocate Lines |
| `POST` | `/api/v1/reconciliation/lines/{line_id}/allocate-suspense` | Allocate Suspense |
| `POST` | `/api/v1/reconciliation/lines/{line_id}/confirm-match` | Confirm Line Match |
| `POST` | `/api/v1/reconciliation/lines/{line_id}/route-to-suspense` | Route Line To Suspense |
| `POST` | `/api/v1/reconciliation/lines/{line_id}/unreconcile` | Unreconcile Statement Line |
| `GET` | `/api/v1/reconciliation/pending-justifications` | Get Pending Justifications |
| `POST` | `/api/v1/reconciliation/reconcile-all` | Reconcile All Statements |
| `GET` | `/api/v1/reconciliation/statements` | List Statements |
| `GET` | `/api/v1/reconciliation/statements/{statement_id}` | Get Statement Details |
| `POST` | `/api/v1/reconciliation/statements/{statement_id}/file` | Upload Statement File |
| `POST` | `/api/v1/reconciliation/statements/{statement_id}/reconcile` | Execute Reconciliation |
| `POST` | `/api/v1/reconciliation/upload` | Upload Bank Statement |
| `POST` | `/api/v1/reconciliation/upload-statement` | Upload Bank Statement |
| `GET` | `/api/v1/registers/contracts` | List Contracts |
| `POST` | `/api/v1/registers/contracts` | Record Contract |
| `GET` | `/api/v1/registers/disclosures` | List Director Disclosures |
| `POST` | `/api/v1/registers/disclosures` | Record Director Disclosure |
| `GET` | `/api/v1/registers/loans` | List Loans Guarantees |
| `POST` | `/api/v1/registers/loans` | Record Loan Guarantee |
| `GET` | `/api/v1/registers/members` | List Members |
| `POST` | `/api/v1/registers/members` | Register Member |
| `GET` | `/api/v1/registers/share-certificates` | List Share Certificates |
| `POST` | `/api/v1/registers/share-certificates` | Issue Share Certificate |
| `GET` | `/api/v1/reports/balance-sheet` | Get Balance Sheet Report |
| `GET` | `/api/v1/reports/cash-flow` | Get Cash Flow Report |
| `GET` | `/api/v1/reports/profit-and-loss` | Get Profit And Loss Report |
| `GET` | `/api/v1/reports/schedule-iii-balance-sheet` | Get Schedule Iii Report |
| `GET` | `/api/v1/reports/trial-balance` | Get Trial Balance Report |
| `POST` | `/api/v1/setup/auto-inspect-document` | Verify Document Endpoint |
| `GET` | `/api/v1/setup/company-profile` | Get Company Profile |
| `PUT` | `/api/v1/setup/company-profile` | Update Company Profile |
| `GET` | `/api/v1/setup/inspect-identifier` | Inspect Identifier Endpoint |
| `GET` | `/api/v1/setup/logo` | Get Company Logo |
| `GET` | `/api/v1/setup/lookup-cin/{cin}` | Lookup Cin |
| `DELETE` | `/api/v1/setup/remove-logo` | Remove Company Logo |
| `POST` | `/api/v1/setup/upload-logo` | Upload Company Logo |
| `POST` | `/api/v1/setup/verify-document` | Verify Document Endpoint |
| `POST` | `/api/v1/setup/wizard` | Run Setup Wizard |
| `GET` | `/api/v1/storage/gdrive-config` | Get Gdrive Config |
| `POST` | `/api/v1/storage/gdrive-config` | Save Gdrive Config |
| `POST` | `/api/v1/storage/gdrive-connect-google` | Connect Gdrive With Google |
| `POST` | `/api/v1/storage/gdrive-disconnect` | Disconnect Gdrive |
| `GET` | `/api/v1/storage/gdrive-download-archive` | Download Gdrive Archive |
| `GET` | `/api/v1/storage/gdrive-files` | List Gdrive Files |
| `GET` | `/api/v1/storage/gdrive-status` | Get Gdrive Sync Dashboard |
| `POST` | `/api/v1/storage/gdrive-sync-all` | Trigger Full Gdrive Sync |
| `POST` | `/api/v1/storage/gdrive-test-connection` | Test Gdrive Connection |
| `POST` | `/api/v1/storage/gdrive-upload` | Gdrive Direct Upload |
| `GET` | `/api/v1/storage/presigned-url` | Get Presigned Url Endpoint |
| `GET` | `/api/v1/storage/s3-config` | Get S3 Mirror Config |
| `POST` | `/api/v1/storage/s3-config` | Save S3 Mirror Config |
| `POST` | `/api/v1/storage/s3-disconnect` | Disconnect S3 Mirror |
| `POST` | `/api/v1/storage/s3-prune-backups` | Trigger Manual Backup Pruning |
| `POST` | `/api/v1/storage/s3-retention-policy` | Update S3 Retention Policy |
| `POST` | `/api/v1/storage/s3-sync-all` | Trigger Full S3 Mirror Sync |
| `POST` | `/api/v1/storage/s3-test-connection` | Test S3 Mirror Connection |
| `GET` | `/api/v1/storage/s3-usage` | Get S3 Storage Usage |
| `GET` | `/api/v1/storage/sync-status/{sync_id}` | Get Sync Status |
| `POST` | `/api/v1/storage/upload` | Upload Document Endpoint |
| `POST` | `/api/v1/system/backup-database` | Trigger Database Backup |
| `GET` | `/api/v1/system/backup-logs` | List Database Backup Logs |
| `POST` | `/api/v1/system/backup/checkpoint` | Create Minio Checkpoint |
| `POST` | `/api/v1/system/backup/restore` | Restore Minio Checkpoint |
| `GET` | `/api/v1/system/backup/snapshots` | List Backup Snapshots |
| `GET` | `/api/v1/system/fiscal-calendar` | Get Fiscal Calendar |
| `GET` | `/api/v1/system/health` | System Health |
| `GET` | `/api/v1/system/telemetry` | Get System Telemetry |
| `POST` | `/api/v1/tds/calculate` | Calculate Tds |
| `GET` | `/api/v1/tds/challans` | List Tds Challans |
| `GET` | `/api/v1/tds/deductions` | List Tds Deductions |
| `POST` | `/api/v1/tds/deductions` | Create Tds Deduction |
| `GET` | `/api/v1/tds/form26q-export` | Export Form26Q |
| `POST` | `/api/v1/tds/record-challan` | Record Tds Challan |
| `GET` | `/api/v1/tds/summary` | Get Tds Summary |
| `POST` | `/api/v1/tenants/accept-invite` | Accept Invitation |
| `POST` | `/api/v1/tenants/admin/create-tenant` | Create Tenant As Admin |
| `DELETE` | `/api/v1/tenants/admin/{tenant_id}` | Delete Tenant As Admin |
| `POST` | `/api/v1/tenants/admin/{tenant_id}/archive` | Toggle Tenant Archive As Admin |
| `POST` | `/api/v1/tenants/invite` | Invite Member |
| `GET` | `/api/v1/tenants/members` | List Company Members |
| `DELETE` | `/api/v1/tenants/members/{membership_id}` | Revoke Company Membership |
| `GET` | `/api/v1/tenants/my-companies` | List My Companies |
| `POST` | `/api/v1/tenants/switch-tenant` | Switch Tenant Context |
| `GET` | `/api/v1/vault` | List Vault Documents |
| `GET` | `/api/v1/vault/` | List Vault Documents |
| `GET` | `/api/v1/vault/annual-statutory-filings` | Get Annual Statutory Filings |
| `POST` | `/api/v1/vault/annual-statutory-filings/upload` | Upload Annual Statutory Filing |
| `GET` | `/api/v1/vault/documents` | List Vault Documents |
| `GET` | `/api/v1/vault/export-auditor-pack` | Export Auditor Pack |
| `GET` | `/api/v1/vault/export-auditor-pack/download` | Export Auditor Pack |
| `POST` | `/api/v1/vault/smart-ingest` | Smart Ingest Document |
| `GET` | `/api/v1/vault/statutory-profile` | Get Statutory Profile |
| `PATCH` | `/api/v1/vault/statutory-profile` | Update Statutory Profile |
| `PUT` | `/api/v1/vault/statutory-profile` | Update Statutory Profile |
| `POST` | `/api/v1/vault/upload` | Upload Vault Document |
| `GET` | `/api/v1/vault/{document_id}` | Get Vault Document |
| `GET` | `/api/v1/vault/{document_id}/download` | Download Vault Document File |
| `GET` | `/health` | Health Check |
| `GET` | `/healthz` | Health Check |
