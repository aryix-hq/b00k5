# Package: apps/api/app/core

- **Domain Responsibility**: Encapsulates core business logic and state management for `core`.
- **Source Files**: `config.py`, `iam.py`, `celery_app.py`, `database.py`, `security.py`

## 1. Exported Interfaces & API Contracts
- Public types and functions exported by this package.
- Document versioned API routes (e.g. `/api/v1/core/...`).

## 2. Enforced Invariants
- Stateless compute: externalize state to relational database / distributed cache.
- Input validation: All ingress DTOs validated before execution.
- Domain integrity: Adhere to the 20 Anti-Vibe failure gates and universal dummy name ban.

## 3. External Side Effects
- Database reads/writes.
- Network calls or event broker publishing.
