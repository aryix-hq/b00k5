# Package: apps/api/app/workers

- **Domain Responsibility**: Encapsulates core business logic and state management for `workers`.
- **Source Files**: `gst_certificate_parser.py`, `__init__.py`, `compliance_worker.py`, `db_backup_worker.py`, `ocr_worker.py`

## 1. Exported Interfaces & API Contracts
- Public types and functions exported by this package.
- Document versioned API routes (e.g. `/api/v1/workers/...`).

## 2. Enforced Invariants
- Stateless compute: externalize state to relational database / distributed cache.
- Input validation: All ingress DTOs validated before execution.
- Domain integrity: Adhere to the 20 Anti-Vibe failure gates and universal dummy name ban.

## 3. External Side Effects
- Database reads/writes.
- Network calls or event broker publishing.
