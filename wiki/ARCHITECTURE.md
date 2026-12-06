# Living System Architecture: b00k5 Financial OS

> **Custodian**: System Architect & Staff Engineer (`@architect`)  
> **Status**: Living Architectural Specification (Post-Audit Hardening)  
> **Last Synchronized**: 2026-12-02  

This document serves as the single source of truth for `b00k5` system topology, domain boundaries, data pipelines, API contracts, and security perimeters.

---

## 1. System Topology Overview

```mermaid
flowchart TD
    subgraph Client_Layer["Client & UI Tier"]
        Browser["Next.js 14 App Router GUI (Port 3000)"]
        CA_Portal["Auditor & Yearbook Review Views"]
    end

    subgraph Service_Perimeter["Application & Compute Tier"]
        API["FastAPI Core Engine (Port 8000, Uvicorn)"]
        OCR_Worker["Celery Worker: Tesseract OCR (b00k5_worker_ocr)"]
        Sync_Worker["Celery Worker: R2 / Drive Sync (b00k5_worker_sync)"]
        Rec_Worker["Celery Worker: BRS Reconciler (b00k5_worker_reconcile)"]
    end

    subgraph Hardware_Perimeter["Director Workstation / Local Loopback"]
        Bridge["HYP 2003 PKCS#11 Daemon (Port 28045)"]
        USBToken["Class-3 Hardware USB Crypto Dongle"]
    end

    subgraph Persistence_Perimeter["Sovereign Persistence Tier"]
        DB[("PostgreSQL 16 (RLS + Balanced Journal Trigger)")]
        Redis[("Redis 7 (Celery Broker & Rate Limiting)")]
        MinIO[("MinIO Sovereign Object Storage (S3 API: 9000, Web: 9001)")]
    end

    subgraph Cloud_Mirror["Off-Site Sovereign Vault (Optional)"]
        R2["Cloudflare R2 Sovereign Mirror"]
        GDrive["Google Drive Encrypted Vault"]
    end

    Browser -->|JWT Bearer Token / HTTPS| API
    CA_Portal -->|Session-Bound Role: auditor_ca| API
    Browser -->|X-Bridge-Token + Pinned Origin| Bridge
    Bridge -->|Native C PKCS#11| USBToken

    API -->|Async Session + RLS Tenant ID| DB
    API -->|Task Dispatch| Redis
    API -->|Presigned S3 Streaming| MinIO

    Redis --> OCR_Worker
    Redis --> Sync_Worker
    Redis --> Rec_Worker

    OCR_Worker -->|Tesseract Text Extraction| MinIO
    Sync_Worker -->|Periodic Encrypted Push| R2
    Sync_Worker -->|Encrypted Snapshot| GDrive
```

---

## 2. Architectural Invariants & Data Flow Contracts

1. **Mathematical Inviolability & Currency Precision**:
   - Double-entry equality: $\left\vert\sum \text{Debits} - \sum \text{Credits}\right\vert \equiv 0.00$ enforced at the PostgreSQL transaction level.
   - IEEE 754 floating-point numbers are strictly forbidden for currency. All monetary fields use `Numeric(15, 2)` mapped to Python `Decimal` with Banker's Rounding (`ROUND_HALF_EVEN`).
2. **Tenant Isolation via PostgreSQL RLS**:
   - Every database connection sets session-bound tenant contexts:
     ```sql
     SET LOCAL app.current_tenant = :tenant_id;
     SET LOCAL app.current_user_role = :role;
     ```
   - Row-Level Security policies prevent Tenant A from querying or mutating Tenant B's journals, contacts, or documents.
3. **Statutory Bank Reconciliation (BRS) Query Model**:
   - The Bank Reconciliation Statement never assumes statement balance equals book balance.
   - BRS directly aggregates General Ledger Account `1010` (Bank Current Account) up to `fy_end`, comparing it with verified statement closing balances to compute true unreconciled variance.
4. **Hardware USB DSC Loopback Security**:
   - Class-3 cryptographic signing executes strictly on director localhost (`127.0.0.1:28045`). Private keys never transit network boundaries.
   - Loopback daemon enforces CORS origin pinning (`http://localhost:3000`) and requires a shared `X-Bridge-Token` header.
5. **Zero Fictional Data Policy**:
   - All models, fixtures, documentation, and seeded records strictly use authentic Indian corporate identifiers. Absolute ban on `Acme`, `Dummy`, `John Doe`, and synthetic estimation multipliers (`* 0.25`).

---

## 3. Storage Hierarchy & S3 Bucket Taxonomy

| Bucket Identifier | Purpose & Access Model | Encryption & Lifecycle |
| :--- | :--- | :--- |
| `b00k5-vault` | MCA filings (AOC-4, MGT-7), COI, MOA/AOA, DIN approvals | AES-256 server-side, 8-year retention (Sec 128) |
| `b00k5-receipts` | Inward vendor bills, tax invoices, POS vouchers | SHA-256 deduplicated, OCR-indexed |
| `b00k5-statements` | Monthly bank statement PDFs, CSVs, and ASCII feeds | Immutable once verified & reconciled |
| `b00k5-signed` | Digitally signed Board Minutes, Secretarial resolutions | PKCS#7 / PAdES-B-B cryptographic signatures |
| `b00k5-statutory` | Compiled 1-Click Auditor Dossier ZIP packages | SHA-256 manifest sealed, Cloudflare R2 mirrored |


---

## API Route Inventory (INV-DOC-03 Verified)

- `GET /accept-invite`
- `GET /accounts`
- `GET /admin/create-tenant`
- `GET /admin/{tenant_id}`
- `GET /admin/{tenant_id}/archive`
- `GET /advance-tax/challan`
- `GET /advance-tax/challan-packet`
- `GET /advance-tax/forecast`
- `GET /annual-statutory-filings`
- `GET /annual-statutory-filings/upload`
- `GET /api/v1/auth/login`
- `GET /api/v1/invoices`
- `GET /api/v1/users`
- `GET /api/v1/users/{id}`
- `GET /audit-log`
- `GET /auto-inspect-document`
- `GET /backup-database`
- `GET /backup-logs`
- `GET /backup/checkpoint`
- `GET /backup/restore`
- `GET /backup/snapshots`
- `GET /balance-sheet`
- `GET /batch-allocate`
- `GET /calculate`
- `GET /cash-flow`
- `GET /categories`
- `GET /challans`
- `GET /checkpoint`
- `GET /company-profile`
- `GET /contacts`
- `GET /contacts/{contact_id}`
- `GET /contractor-payments`
- `GET /contractor-payments/export/bank-cms`
- `GET /contractor-payments/quick-pay`
- `GET /contractor-payments/{payment_id}/accrue`
- `GET /contractor-payments/{payment_id}/disburse`
- `GET /contractor-payments/{payment_id}/strike-off`
- `GET /contractors`
- `GET /contractors/{contractor_id}`
- `GET /contractors/{contractor_id}/form-16a`
- `GET /contractors/{contractor_id}/form-16a/pdf`
- `GET /contracts`
- `GET /dashboard`
- `GET /deductions`
- `GET /delete`
- `GET /depreciation-runs`
- `GET /directors`
- `GET /disclosures`
- `GET /documents`
- `GET /download-document/{doc_code}`
- `GET /dpt3-declaration`
- `GET /employees`
- `GET /employees/{employee_id}`
- `GET /employees/{employee_id}/form-16`
- `GET /employees/{employee_id}/form-16/pdf`
- `GET /employees/{employee_id}/salary-structure`
- `GET /entries`
- `GET /entries/audit-adjustment`
- `GET /evaluate-bm-cadence`
- `GET /events`
- `GET /expenses`
- `GET /export-auditor-pack`
- `GET /export-auditor-pack/download`
- `GET /export-auditor-package`
- `GET /export/gstr-1`
- `GET /files`
- `GET /fiscal-calendar`
- `GET /fiscal-year/lifecycle`
- `GET /fiscal-year/transition-stage`
- `GET /fiscal-years`
- `GET /form26q-export`
- `GET /gdrive-config`
- `GET /gdrive-connect-google`
- `GET /gdrive-disconnect`
- `GET /gdrive-download-archive`
- `GET /gdrive-files`
- `GET /gdrive-status`
- `GET /gdrive-sync-all`
- `GET /gdrive-test-connection`
- `GET /gdrive-upload`
- `GET /generate-document`
- `GET /generate-letterhead`
- `GET /google/login`
- `GET /gst-threshold-status`
- `GET /gst/challans`
- `GET /gst/forecast`
- `GET /gst/pmt06-packet`
- `GET /gst/record-challan`
- `GET /gstr2b/reconcile`
- `GET /gstr2b/upload`
- `GET /health`
- `GET /healthz`
- `GET /hsn-catalog`
- `GET /import`
- `GET /import/parse`
- `GET /inspect-identifier`
- `GET /invite`
- `GET /items`
- `GET /items/{item_id}`
- `GET /journals`
- `GET /lines/{line_id}/allocate-suspense`
- `GET /lines/{line_id}/confirm-match`
- `GET /lines/{line_id}/route-to-suspense`
- `GET /lines/{line_id}/unreconcile`
- `GET /llp/form11`
- `GET /llp/form8`
- `GET /llp/generate-resolution`
- `GET /loans`
- `GET /login`
- `GET /logo`
- `GET /logout`
- `GET /logs`
- `GET /lookup-cin/{cin}`
- `GET /me`
- `GET /meetings`
- `GET /meetings/{id}/sign-dsc`
- `GET /members`
- `GET /members/{membership_id}`
- `GET /minio-checkpoint`
- `GET /minio-snapshots`
- `GET /my-companies`
- `GET /my-payslips`
- `GET /next-number`
- `GET /payslips/{payslip_id}`
- `GET /pending-justifications`
- `GET /presigned-url`
- `GET /profit-and-loss`
- `GET /razorpay/import`
- `GET /razorpay/parse`
- `GET /reconcile-all`
- `GET /record-challan`
- `GET /register`
- `GET /registry`
- `GET /remove-logo`
- `GET /reports/schedule-iii-balance-sheet`
- `GET /request-digest`
- `GET /restore`
- `GET /reverse-calculate`
- `GET /roles-matrix`
- `GET /run-depreciation`
- `GET /runs`
- `GET /runs/{run_id}`
- `GET /runs/{run_id}/calculate`
- `PATCH /runs/{run_id}/payslips/{payslip_id}`
- `POST /runs/{run_id}/submit-approval`
- `POST /runs/{run_id}/approve`
- `POST /runs/{run_id}/reject`
- `POST /employees/invite`
- `POST /employees/bulk-invite`
- `GET /integrations/razorpayx`
- `POST /runs/{run_id}/disburse-payouts`
- `GET /onboarding/{token}`
- `POST /onboarding/{token}/complete`
- `GET /ess/me`
- `POST /ess/tax-declarations`
- `POST /ess/tax-declarations/proofs`
- `GET /tax-declarations`
- `PATCH /employees/{employee_id}/tax-declarations/{decl_id}/verify`
- `GET /payslips/{payslip_id}/pdf`
- `GET /statutory/form-24q`
- `POST /statutory/remit-challan`
- `GET /employees/{employee_id}/form-16/traces-json`
- `POST /employees/{employee_id}/verify-bank`
- `POST /contractors/{contractor_id}/verify-bank`
- `POST /runs/{run_id}/import-adjustments-csv`
- `POST /ess/leave-requests`
- `GET /leave-requests`
- `PATCH /leave-requests/{leave_id}/decide`
- `POST /advances`
- `POST /employees/{employee_id}/fnf-preview`
- `POST /webhooks/razorpayx`
- `GET /runs/{run_id}/export/bank-cms`
- `GET /runs/{run_id}/export/epfo-ecr`
- `GET /runs/{run_id}/export/esic`
- `GET /runs/{run_id}/export/pt`
- `GET /runs/{run_id}/lock-and-post-accrual`
- `GET /runs/{run_id}/payslips`
- `GET /runs/{run_id}/post-disbursement`
- `GET /s3-config`
- `GET /s3-disconnect`
- `GET /s3-prune-backups`
- `GET /s3-retention-policy`
- `GET /s3-sync-all`
- `GET /s3-test-connection`
- `GET /s3-usage`
- `GET /salary-structures`
- `GET /scan-bill`
- `GET /scan-invoice`
- `GET /schedule-ii-summary`
- `GET /schedule-iii-balance-sheet`
- `GET /sec40a3/audit`
- `GET /sec40a3/evaluate`
- `GET /send-notification/{email}`
- `GET /settle-reimbursement`
- `GET /share-certificates`
- `GET /sign-document`
- `GET /sign-hash`
- `GET /smart-ingest`
- `GET /snapshots`
- `GET /statements`
- `GET /statements/{statement_id}`
- `GET /statements/{statement_id}/file`
- `GET /statements/{statement_id}/reconcile`
- `GET /status`
- `GET /statutory-anchor/anchors`
- `GET /statutory-anchor/calibrate-and-lock`
- `GET /statutory-anchor/record`
- `GET /statutory-anchor/variance-radar`
- `GET /statutory-documents-status`
- `GET /statutory-dossier/stream`
- `GET /statutory-dossier/upload`
- `GET /statutory-dossier/year-dossier`
- `GET /statutory-profile`
- `GET /submit-signature`
- `GET /summary`
- `GET /switch-tenant`
- `GET /sync-gl`
- `GET /sync-status/{sync_id}`
- `GET /tax-declarations`
- `GET /telemetry`
- `GET /trial-balance`
- `GET /trigger`
- `GET /update-company-profile`
- `GET /upload`
- `GET /upload-logo`
- `GET /upload-statement`
- `GET /uploadfile`
- `GET /uqc-catalog`
- `GET /users`
- `GET /users/me`
- `GET /users/me/items`
- `GET /users/{membership_id}`
- `GET /verify-document`
- `GET /verify-signature`
- `GET /wizard`
- `GET /year-end-close`
- `GET /yearbook-summary`
- `GET /{document_id}`
- `GET /{document_id}/download`
- `GET /{event_id}/complete`
- `GET /{expense_id}`
- `GET /{expense_id}/audit-logs`
- `GET /{expense_id}/receipt`
- `GET /{invoice_id}`
- `GET /{invoice_id}/download`
- `GET /{invoice_id}/einvoice`
- `GET /{invoice_id}/generate-irn`
- `GET /{invoice_id}/pdf`
- `GET /{invoice_id}/strike-off`
