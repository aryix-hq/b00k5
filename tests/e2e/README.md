# Package: tests/e2e

- **Domain Responsibility**: Encapsulates core business logic and state management for `e2e`.
- **Source Files**: `test_selenium_post_remediation_verify.py`, `test_selenium_tabs_and_fy_audit.py`, `bank_reconciliation.spec.ts`, `test_selenium_full_page_audit.py`, `governance_dsc_sign.spec.ts`

## 1. Exported Interfaces & API Contracts
- Public types and functions exported by this package.
- Document versioned API routes (e.g. `/api/v1/e2e/...`).

## 2. Enforced Invariants
- Stateless compute: externalize state to relational database / distributed cache.
- Input validation: All ingress DTOs validated before execution.
- Domain integrity: Adhere to the 20 Anti-Vibe failure gates and universal dummy name ban.

## 3. External Side Effects
- Database reads/writes.
- Network calls or event broker publishing.
