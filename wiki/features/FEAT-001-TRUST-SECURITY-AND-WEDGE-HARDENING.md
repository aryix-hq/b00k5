# FEAT-001: Trust Security and Wedge Hardening
<!-- INV-DOC-04: Project-scoped feature ID computed via bin/doc-numberer.py -->

> **Lifecycle Stage**: Stage 2 (Product Requirements & RICE Prioritization)  
> **Status**: Approved  
> **Author**: Product Manager (`@product-manager`)  
> **Target Branch**: `feat/trust-security-and-wedge-hardening`  
> **Source Research Note**: [`wiki/research/RES-007-TRUST-SECURITY-AND-WEDGE-HARDENING.md`](../research/RES-007-TRUST-SECURITY-AND-WEDGE-HARDENING.md)  
> **Phased Implementation Plan**: [`wiki/plans/PLAN-008-TRUST-SECURITY-AND-WEDGE-HARDENING.md`](../plans/PLAN-008-TRUST-SECURITY-AND-WEDGE-HARDENING.md)  

---

## 1. Executive Summary & Problem Statement
- **User Problem**: Independent external audit identified that public presentation of default administrative credentials (`admin@acme.corp / Admin@12345`) and unverified testing claims in the README undermine credibility. Furthermore, sprawling across 50 generic ERP modules distracts from the core competitive wedge: the **Accountant-Founder Bridge** (Double-Entry Ledger + 3-Tier Bank Reconciliation + 1-Click CA Auditor Dossier).
- **Proposed Solution**:
  1. Purge default credentials across all public documentation, installers, and seed scripts; implement a secure interactive admin creation CLI (`bin/create_admin.py`).
  2. Expand GitHub Actions CI workflow to publicly execute and attest the full zero-mock test suite (80+ integration tests).
  3. Implement request authentication token checks (`X-Bridge-Token`) on the USB DSC hardware signer bridge (`bridge/signer_service.py`).
  4. Implement an automated zero-mock BCDR restore verification test suite certifying disaster recovery viability.
  5. Publish CA firm collaboration playbooks and real-world ARYIX dogfooding documentation to anchor the product's market wedge.
- **Target User Personas**: Founders, Platform Administrators, Security Auditors, and Chartered Accountants.

---

## 2. RICE Prioritization & Scoring

$$\text{RICE Score} = \frac{\text{Reach (100)} \times \text{Impact (3.0)} \times \text{Confidence (1.0)}}{\text{Effort (1.0)}} = 300.0$$

| Factor | Value | Rationale |
| :--- | :---: | :--- |
| **Reach (R)** | `100` | Affects 100% of external evaluators, security reviewers, and new deployments |
| **Impact (I)** | `3.0` | Massive: removes fatal security red flags and establishes empirical trust |
| **Confidence (C)**| `100%` | High: directly addresses concrete findings raised in the external audit |
| **Effort (E)** | `1.0` | 1 person-week of focused engineering hardening |
| **TOTAL SCORE** | **`300.0`** | **Top Priority Execution Gate** |

---

## 3. User Acceptance Criteria (UAC)

- [ ] **UAC-01 (Zero Default Credentials in Public Surface)**: Given a new clone or public inspection of `b00k5`, when reviewing `README.md`, `install.sh`, and `docs/API_REFERENCE.md`, then zero hardcoded passwords (`Admin@12345`) or mock admin emails (`admin@acme.corp`) are present.
- [ ] **UAC-02 (Secure CLI Admin Provisioning)**: Given a fresh deployment, when running `bin/create_admin.py`, then the administrator interactively inputs their email, name, and strong password, which is securely salted and hashed with `bcrypt` into PostgreSQL.
- [ ] **UAC-03 (DSC Bridge Request Authorization)**: Given the localhost DSC Bridge on port 28045, when a request without valid `X-Bridge-Token` or from an unauthorized origin attempts to call `/sign-hash`, then the bridge rejects the request with HTTP 401 Unauthorized or HTTP 403 Forbidden.
- [ ] **UAC-04 (Automated BCDR Restore Attestation)**: Given a database backup dump, when executing the automated restore test, then the system restores the dump into an isolated database, validates row counts and ledger double-entry balances ($\left\vert\sum \text{Dr} - \sum \text{Cr}\right\vert \equiv 0.00$), and outputs a signed attestation JSON certificate.
- [ ] **UAC-05 (CI Transparency & Passing Badge)**: Given `.github/workflows/ci.yml`, when CI runs, then it executes all defect remediation and statutory regression tests with 100% pass rate.
- [ ] **UAC-06 (CA Distribution & Dogfooding Proof)**: Given `wiki/`, then comprehensive guides for CA firm collaboration and ARYIX dogfooding case studies are published.

---

## 4. Technical Scope & System Impact

- **Component Boundaries**:
  - `README.md`, `install.sh`, `docs/API_REFERENCE.md`
  - `bin/create_admin.py` (new secure admin provisioning CLI)
  - `bridge/signer_service.py` (request authentication & origin enforcement)
  - `.github/workflows/ci.yml` (expanded test coverage)
  - `tests/integration/test_bcdr_restore_attestation.py` (new automated restore drill test)
  - `wiki/CA_COLLABORATION_AND_DISTRIBUTION_GUIDE.md` & `wiki/DOGFOODING_CASE_STUDY_ARYIX.md`
- **Security Boundaries**: Zero plaintext credentials stored in repo; cryptographic loopback token required for USB hardware signing.

---

## 5. Definition of Done (DoD)

1. Zero occurrences of `admin@acme.corp` and `Admin@12345` in public docs and scripts.
2. `bin/create_admin.py` tested and functional in container.
3. DSC Bridge rejects unauthorized requests.
4. BCDR restore test suite passes with 100% exit code 0.
5. All CI workflows, TypeScript typechecks, and Keep a Changelog standards verified.
6. Formal review and approval from Engineering Manager (`@engineering-manager`).
- [ ] Stage 1 Research Note linked (`wiki/research/RES-XXX.md`)
- [ ] RICE score computed and prioritized against backlog
- [ ] Stage 3 Phased Implementation Plan co-authored with Planning Trio (`wiki/plans/PLAN-XXX.md`)
- [ ] Feature implemented phase-by-phase on branch `feat/FEAT-001`
- [ ] Zero-mock test suites and linter pass green
- [ ] Any test failures logged to `wiki/defects/DEF-XXX.md` and remediated
- [ ] Ephemeral preview test succeeds via `bin/deploy-preview.sh`
- [ ] Living Architecture (`wiki/ARCHITECTURE.md`) & Schema (`wiki/DATABASE_SCHEMA.md`) updated
- [ ] PR reviewed & approved by Engineering Manager (`@engineering-manager`)
- [ ] `CHANGELOG.md` updated
- [ ] Session context automatically reset via `ai-agents session reset --auto`
