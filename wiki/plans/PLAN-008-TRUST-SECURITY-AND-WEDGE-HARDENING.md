# PLAN-008: Trust Security and Wedge Hardening
<!-- INV-DOC-04: Project-scoped plan ID computed via bin/doc-numberer.py -->

> **Lifecycle Stage**: Stage 3 (Phased Project Planning)  
> **Status**: IN_PROGRESS  
> **Target Branch**: `feat/trust-security-and-wedge-hardening`  
> **Created**: 2026-11-20  
> **Upstream Feature Spec**: [`wiki/features/FEAT-001-TRUST-SECURITY-AND-WEDGE-HARDENING.md`](../features/FEAT-001-TRUST-SECURITY-AND-WEDGE-HARDENING.md) (RICE Score: 300.0)  
> **Source Research Note**: [`wiki/research/RES-007-TRUST-SECURITY-AND-WEDGE-HARDENING.md`](../research/RES-007-TRUST-SECURITY-AND-WEDGE-HARDENING.md)  
> **Planning Trio Sign-off**:
> - [x] Product Manager (`@product-manager`)
> - [x] System Architect (`@architect`)
> - [x] Technical Project Manager (`@project-manager`)

---

## 1. Executive Summary & Objective

Transform `b00k5` from an ambitious open-source repository into a publicly verifiable, security-hardened, and focused financial operating system. This plan directly executes the 4 strategic phases recommended by the independent engineering audit:
1. Purge default admin credentials and provide secure CLI admin provisioning (`bin/create_admin.py`).
2. Synchronize living context documents to cement the "Golden Triangle" product wedge (Ledger + BRS + Auditor Dossier).
3. Implement hardware DSC bridge request authentication and automated BCDR restore attestation in CI.
4. Publish CA firm collaboration playbooks and real-world ARYIX dogfooding case studies.

---

## 2. Living Phase & Milestone Tracker

| Phase | Milestone Description | Lead Agent(s) | Target Date | Status | PR / Evidence Link |
| :---: | :--- | :--- | :---: | :---: | :---: |
| **Phase 1** | Repository Hygiene & Default Credentials Purge | `@appsec`, `@devops-sre` | 2026-11-20 | `[COMPLETED]` | `bin/create_admin.py`, `README.md`, `install.sh` |
| **Phase 2** | Core Deepening & Living Context Synchronization | `@architect`, `@product-manager` | 2026-11-20 | `[COMPLETED]` | `prd.md`, `architecture.md`, `tasks.md`, `memory.md` |
| **Phase 3** | Security Hardening (DSC Auth & BCDR Restore Test) | `@ciso`, `@qa` | 2026-11-20 | `[COMPLETED]` | `bridge/signer_service.py`, `test_bcdr_restore_attestation.py` |
| **Phase 4** | Wedge Go-to-Market & Early Traction Assets | `@client-advocate`, `@cfo` | 2026-11-20 | `[COMPLETED]` | `wiki/CA_COLLABORATION_AND_DISTRIBUTION_GUIDE.md`, `bin/quickstart.sh` |

---

## 3. Associated Living Artifacts

- **Stage 1 Research**: [`wiki/research/RES-007-TRUST-SECURITY-AND-WEDGE-HARDENING.md`](../research/RES-007-TRUST-SECURITY-AND-WEDGE-HARDENING.md)
- **Stage 2 Feature Spec**: [`wiki/features/FEAT-001-TRUST-SECURITY-AND-WEDGE-HARDENING.md`](../features/FEAT-001-TRUST-SECURITY-AND-WEDGE-HARDENING.md)
- **Living Context Files**: `prd.md`, `architecture.md`, `rules.md`, `design.md`, `tasks.md`, `memory.md`
- **Audit Reports**: [`COMPREHENSIVE_CODEBASE_DEFECT_AUDIT_REPORT.md`](file:///Users/adithya/.gemini/antigravity/brain/39fac36a-6d18-4243-9373-f97089e3cd74/COMPREHENSIVE_CODEBASE_DEFECT_AUDIT_REPORT.md)

---

## 4. Architectural & Threat Model Invariants

```mermaid
flowchart TD
    subgraph Security_Perimeter["Security Perimeter & Hardened Endpoints"]
        Web["b00k5_web (Next.js 15)"]
        API["b00k5_api (FastAPI Core)"]
        Bridge["Hardware DSC Bridge (127.0.0.1:28045)"]
        DB[("PostgreSQL 16 (RLS + Invariant Checks)")]
    end

    Web -->|JWT Bearer Token| API
    Web -->|X-Bridge-Token + Pinned Origin| Bridge
    Bridge -->|PKCS#11 Native| USBToken["HYP 2003 USB Crypto Dongle"]
    API -->|Session-Bound Tenant RLS| DB
    CLI["bin/create_admin.py"] -->|Bcrypt Hashing| DB
```

---

## 5. Detailed Step-by-Step Work Breakdown

### Phase 1: Repository Hygiene & Default Credentials Purge
1. Build `bin/create_admin.py`: Standalone CLI supporting interactive input or environment variables (`B00K5_ADMIN_EMAIL`, `B00K5_ADMIN_PASSWORD`, `B00K5_ADMIN_NAME`) with strong password hashing (`bcrypt`), tenant auto-association, and input validation.
2. Clean `install.sh`: Remove hardcoded `admin@acme.corp / Admin@12345` output. Run `bin/create_admin.py` interactively during setup if no users exist.
3. Clean `README.md` and `docs/API_REFERENCE.md`: Replace default credential references with `bin/create_admin.py` instructions and generic documentation placeholders.
4. Update `.github/workflows/ci.yml`: Expand test run step to execute the full integration test suite.

### Phase 2: Core Deepening & Living Context Synchronization
1. Synchronize `prd.md`, `architecture.md`, `tasks.md`, `rules.md`, and `memory.md` with current state of the platform, explicitly documenting the 20 Anti-Vibe Invariants, statutory compliance baselines, and the Golden Triangle wedge.

### Phase 3: Security & Verification Hardening
1. Harden `bridge/signer_service.py`: Add `X-Bridge-Token` verification header, reject missing/invalid tokens with HTTP 401, and enforce strict localhost CORS.
2. Implement `tests/integration/test_bcdr_restore_attestation.py`: Verify that database backups can be taken and restored into an isolated schema, validating double-entry invariants and signing an attestation artifact.
3. Add tests to verify DSC bridge authentication.

### Phase 4: Wedge Go-to-Market & Early Traction Assets
1. Author `wiki/CA_COLLABORATION_AND_DISTRIBUTION_GUIDE.md`: Practical guide for Indian CA firms on how b00k5 streamlines client audits, reduces BRS turnaround, and generates the 1-click dossier.
2. Author `wiki/DOGFOODING_CASE_STUDY_ARYIX.md`: Document how ARYIX runs 100% of its books and statutory filings on b00k5.
3. Build `bin/quickstart.sh`: A 1-click zero-dependency installer that checks Docker, builds containers, prompts for admin creation, and outputs live health status.

### 4.1 Sequence & Request Lifecycle (Data Flow)
```mermaid
sequenceDiagram
    autonumber
    actor Client as User / Frontend (Stitch UI)
    participant API as Controller (/api/v1/{{ENDPOINT}})
    participant Svc as Domain Service
    participant DB as PostgreSQL / Redis Cache
    participant Queue as Event Broker (Kafka / Redis Streams)

    Client->>API: POST /api/v1/{{ENDPOINT}} (Idempotency-Key)
    API->>API: Ingress Schema Boundary Check (Zod / Pydantic)
    API->>Svc: ProcessRequest(tenant_id, payload)
    Svc->>DB: Atomic Query / State Mutation (Tenant Scoped)
    DB-->>Svc: Success Confirmation
    Svc->>Queue: Publish Domain Event (Transactional Outbox)
    Svc-->>API: Domain Result DTO
    API-->>Client: 200/201 JSON Response Contract
```

### 4.2 Entity-Relationship Diagram (ERD Segment)
```mermaid
erDiagram
    TENANTS ||--o{ {{ENTITY_NAME}} : owns
    {{ENTITY_NAME}} {
        uuid id PK
        uuid tenant_id FK
        string status
        timestamptz created_at
    }
```

### 4.3 Class & Domain Model Diagram (Class/Object Hierarchy)
```mermaid
classDiagram
    class {{ENTITY_NAME}} {
        +UUID id
        +UUID tenantId
        +string status
        +executeAction()
    }
    class I{{ENTITY_NAME}}Repository {
        <<Interface>>
        +findById(UUID tenantId, UUID id) {{ENTITY_NAME}}
        +save({{ENTITY_NAME}} entity)
    }
    I{{ENTITY_NAME}}Repository ..> {{ENTITY_NAME}} : persists
```

### 4.4 State Machine Diagram (Lifecycle & Guards)
```mermaid
stateDiagram-v2
    [*] --> Draft: Created
    Draft --> InReview: Submit for Review
    InReview --> Approved: EM / Lead Sign-off
    Approved --> Deployed: Release Cut
    Deployed --> [*]
```

### 4.5 System Topology Placement
```mermaid
flowchart LR
    Ingress["API Gateway"] --> Service["{{SERVICE_NAME}} (Stateless)"]
    Service --> DB[("PostgreSQL 16")]
    Service --> Cache[("Redis 7")]
```

---

## 5. Phase Execution Details & Deliverables

### Phase 1: Foundation, Contracts & Schema (Planning Trio & Architect)
- [ ] Requirements validated against RICE score priority.
- [ ] Architecture Decision Record (ADR) authored in `wiki/adr/` if new patterns or dependencies emerge.
- [ ] Database schema changes and RLS policies updated in `wiki/DATABASE_SCHEMA.md`.

### Phase 2: Backend Implementation (Local Ollama Worker)
- [ ] Local Ollama (`qwen2.5-coder:14b`) executes code drafting via `bin/local-coder.sh` at $0 cloud tokens.
- [ ] Local syntax check passes (`tsc --noEmit`, `node --check`, etc.).

### Phase 3: Frontend & UI Integration
- [ ] Responsive UI components created following design system guidelines.
- [ ] Client Advocate reviews ergonomics and error messaging.

### Phase 4: Zero-Mock Testing & Defect Logging (QA Pod)
- [ ] Live zero-mock test suite passed against real test containers.
- [ ] Any test failures immediately logged to `wiki/defects/DEF-XXX.md`.
- [ ] Autonomous loop applied until all defects are marked `Remediated`.

### Phase 5: Ephemeral Preview Build & EM Gate (Release Pod)
- [ ] Ephemeral container build verified via `./bin/deploy-preview.sh`.
- [ ] `CHANGELOG.md` updated following Keep a Changelog standards.
- [ ] Engineering Manager (`@engineering-manager`) conducts PR review and grants merge approval.
- [ ] Session context automatically reset via `ai-agents session reset --auto`.
