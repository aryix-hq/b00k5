# Package: bin

- **Domain Responsibility**: Encapsulates core business logic and state management for `bin`.
- **Source Files**: `agent-handoff.py`, `candidate-ranker.py`, `invariant-fuzzer.py`, `resilience-guard.py`, `technical-seo-linter.py`

## 1. Exported Interfaces & API Contracts
- Public types and functions exported by this package.
- Document versioned API routes (e.g. `/api/v1/bin/...`).

## 2. Enforced Invariants
- Stateless compute: externalize state to relational database / distributed cache.
- Input validation: All ingress DTOs validated before execution.
- Domain integrity: Adhere to the 20 Anti-Vibe failure gates and universal dummy name ban.

## 3. External Side Effects
- Database reads/writes.
- Network calls or event broker publishing.
