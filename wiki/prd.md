# Product Requirements Document (PRD): b00k5 Sovereign Financial OS

- **Project**: `b00k5`
- **Status**: Living Master Specification (Post-Audit Hardening)
- **Target Release**: `v1.0.0-beta`
- **Owner**: Product Trio (`@product-manager`, `@architect`, `@cfo`, `@engineering-manager`)

---

## 1. Executive Summary & Problem Statement

Indian private limited startups, OPCs, and LLPs face a fragmented, expensive, and insecure financial administration workflow:
1. **Cloud SaaS Lock-in & Data Hostage**: Legacy cloud accounting tools charge steep per-user monthly subscription taxes while hosting sensitive financial ledgers on external third-party infrastructure (as demonstrated by Intuit QuickBooks pulling out of India in 2023).
2. **The "WhatsApp & Spreadsheet" Audit Nightmare**: Founders manage bank accounts, PDF bills, and WhatsApp receipts haphazardly, leaving Chartered Accountants (CAs) to spend months chasing bank statements, vendor TDS declarations, and reconciling unmatched bank debits for year-end statutory audits.
3. **Desktop ERP Isolation**: Desktop tools like TallyPrime lack modern web interfaces, automated OCR bill extraction, cloud backup mirrors, and seamless CA collaboration portals.

**b00k5** solves this by providing a sovereign, local-first, double-entry financial operating system engineered around the **Accountant-Founder Wedge (The Golden Triangle)**:
- **Pillar 1: Inviolable Double-Entry Ledger**: Kernel-level PostgreSQL checks enforcing balanced debits and credits ($\left\vert\sum \text{Dr} - \sum \text{Cr}\right\vert \equiv 0.00$), arbitrary-precision decimal arithmetic, and Schedule III Division I formatting.
- **Pillar 2: 3-Tier Bank Reconciliation with Statutory Justification Gate**: Exact reference matching, fuzzy vendor matching, and interactive statutory classification (Bank Fees `4030`, Self-Vouched Expenses `4090`, Director Loans `1040`, Suspense `2099`).
- **Pillar 3: The 1-Click CA Auditor Dossier**: Single-button compilation of a cryptographically sealed, 9-section audit ZIP package containing Schedule III Balance Sheet, real BRS variance against Account `1010`, Form 26Q/16A registers, and statutory declarations.

---

## 2. Target Personas & Core Workflows

| Persona | Role in b00k5 | Key Workflows & Invariants |
| :--- | :--- | :--- |
| **Startup Founder / Director** | Business Operations & Billing | Outward GST invoicing, smart bill/expense upload, bank statement import, and 1-click auditor package handoff. |
| **Chartered Accountant (CA)** | Statutory Audit & Tax Filing | Reviewing BRS Summary, verifying MSME Section 43B(h) creditor ageing, approving Year-End adjustments, and exporting MCA Schedule III financial statements. |
| **Finance Admin / Bookkeeper** | Routine Transactions & Payouts | Running monthly salaried payroll, generating HDFC/ICICI/SBI bulk bank CMS payout files, and allocating unbilled bank debits. |

---

## 3. Core Architectural Modules

1. **General Ledger & Chart of Accounts**: 4-digit Indian standard COA (1000s Assets, 2000s Liabilities, 3000s Revenue, 4000s Expenses) with permanent balance sheet accounts roll-forward.
2. **GST Invoicing & Returns**: Intra-state (CGST+SGST) vs. Inter-state (IGST) calculation based on 2-digit Indian State Codes. Clean separation between GSTR-1 JSON export preparation and government portal submission.
3. **Bank Reconciliation Statement (BRS)**: Compares live bank statements with General Ledger Bank Account `1010` as of fiscal year end, calculating true variances without synthetic assumptions.
4. **Expense Management & Vouchering**: OCR extraction, ITC eligibility tagging (Section 17(5) blocking), and vendor bill archiving in MinIO.
5. **Auditor Dossier & Sovereign Vault**: Generates 9-section audit ZIP with SHA-256 cryptographic manifests, statutory labor declarations, and Cloudflare R2 / S3 mirrors.
6. **Sovereign Payroll & People Operations (`FEAT-003`)**: 3-step guided payroll wizard, Employee Self-Service (ESS) invite-link onboarding, LOP/variable pay, Maker-Checker approval, EPFO/ESIC/PT/Form 16/16A exports, and pluggable payout adapters (Bank CMS CSV default + optional RazorpayX).

---

## 4. Key Performance & Quality Indicators
- **Ledger Invariant**: $0.00$ mathematical drift across all posted journal entries.
- **Test Integrity**: 100% zero-mock integration test pass rate across all database and statutory modules.
- **Zero Placeholder Policy**: Complete absence of fictional placeholder entities (`Acme`, `Dummy`, `John Doe`) or hardcoded test identifiers across all production and demonstration paths.
- **Security Baseline**: Zero default admin credentials in public documentation; secure interactive provisioning via `bin/create_admin.py`.
