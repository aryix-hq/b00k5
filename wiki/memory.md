# Project Context & Decision Memory: b00k5 Financial OS

- **Project**: `b00k5` (Sovereign Financial Operating System & Statutory Engine)
- **Repository**: `github.com/aryix-hq/b00k5`
- **Active Release**: `v1.0.0-beta`
- **Curator**: Agent Scribe & Memory Specialist (`@documentation-manager`, `@architect`)

---

## 1. Verified Technology Stack & Runtime Bounds

| Component | Choice | Exact Version | Configuration Details |
| :--- | :--- | :--- | :--- |
| **API Framework** | FastAPI / Uvicorn | 0.110+ (Python 3.11) | Async REST API, OpenAPI 3.1, JWT auth |
| **Frontend Framework** | Next.js 14 App Router | 14.1.4 (React 18.2) | TypeScript, Tailwind CSS, Lucide icons, SSR |
| **Primary Relational DB** | PostgreSQL | 16-alpine | Row-Level Security, balanced journal DB triggers |
| **Cache & Task Broker** | Redis | 7-alpine | Celery task queues (`ocr_queue`, `sync_queue`, `reconcile_queue`) |
| **Object Storage** | MinIO | S3-Compatible API | Buckets: `b00k5-vault`, `b00k5-receipts`, `b00k5-statements`, `b00k5-signed`, `b00k5-statutory` |
| **OCR Engine** | Tesseract OCR | 5.3+ via pytesseract | Preprocessed via OpenCV & Poppler pdftoppm |
| **PDF Generation & Sign**| ReportLab / PyHanko | 4.1+ / 0.25+ | PAdES-B-B cryptographic PDF digital signatures |
| **Hardware DSC Bridge** | Python FastAPI / PKCS#11 | Localhost Loopback | Port 28045, HyperPKI HYP 2003 USB token interface |

---

## 2. Key Architectural Decisions (ADR Index)

- **ADR-001 (Inviolable Double-Entry Ledger)**: $\left\vert\sum \text{Dr} - \sum \text{Cr}\right\vert \equiv 0.00$ enforced at the PostgreSQL trigger level. No unbalanced journal voucher can ever commit to the database.
- **ADR-002 (Arbitrary-Precision Decimal Arithmetic)**: Absolute ban on binary floating-point calculations for monetary values (`Numeric(15, 2)` mapped to Python `Decimal` with `ROUND_HALF_EVEN`).
- **ADR-003 (True Variance BRS Query Model)**: Bank reconciliation compares statement closing balances against live ledger Account `1010` (Bank) as of `fy_end`. Never assumes artificial zero-variance equality.
- **ADR-004 (Statutory Section 43B(h) Creditors Ageing)**: Section 43B(h) 45-day review is applied strictly to verified MSME vendors. Standard vendors use standard ageing bands (`< 30 Days`, `31-60 Days`, `61-90 Days`, `> 90 Days`).
- **ADR-005 (Zero Default Credentials Policy)**: No default passwords in documentation or installers. Administrative accounts provisioned securely via `bin/create_admin.py`.
- **ADR-006 (Universal Dummy Name Ban)**: Complete prohibition of fictional placeholders (`Acme`, `Dummy`, `John Doe`) across all models, fixtures, documentation, and UI templates.

---

## 3. Discovered Anti-Patterns & Invariants
- **FlateDecode PDF Streams**: ReportLab compresses dynamic text streams using FlateDecode zlib compression. Binary substring assertions (`b"..." in pdf_bytes`) fail for dynamic fields; tests must extract plain text via `pypdf.PdfReader`.
- **AsyncPG NotNull & Regex Constraints**: PostgreSQL schema enforces strict check constraints on `employees` (IFSC regex `^[A-Z]{4}0[A-Z0-9]{6}$`, PAN regex `^[A-Z]{5}[0-9]{4}[A-Z]{1}$`) and `tenants` (`state_code` NOT NULL, `registered_office` NOT NULL, `pan` UNIQUE).
- **PostgreSQL Recovery Crash Loop (ENOSPC)**: Unpruned Docker VM BuildKit caches can consume host disk and cause PostgreSQL crash recovery loops (`pg_is_in_recovery = true`). Guarded by `bin/disk-guard.sh` and log rotation limits.
