# Living System Architecture: b00k5 Financial OS

> **Custodian**: System Architect & Staff Engineer (`@architect`)  
> **Status**: Living Architectural Specification (Post-Audit Hardening)  
> **Last Synchronized**: 2026-11-20  

This document serves as the single source of truth for `b00k5` system topology, domain boundaries, data pipelines, API contracts, and security perimeters.

---

## 1. System Topology Overview

```mermaid
flowchart TD
    subgraph Client_Layer["Client & UI Tier"]
        Browser["Next.js 15 App Router GUI (Port 3000)"]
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
