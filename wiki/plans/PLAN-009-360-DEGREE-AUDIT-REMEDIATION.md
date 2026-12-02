# PLAN-009: 360-Degree Audit Remediation & Post-Fix Re-Audit
<!-- INV-DOC-04: Project-scoped plan ID computed via bin/doc-numberer.py -->

> **Lifecycle Stage:** Stage 3 / 4 (Planned Execution)  
> **Status:** IN_PROGRESS  
> **Target Branch:** `fix/360-audit-remediation`  
> **Created:** 2026-12-01  
> **Defect Inventory:** [`wiki/defects/DEF-025-360-DEGREE-AUDIT-REMEDIATION.md`](../defects/DEF-025-360-DEGREE-AUDIT-REMEDIATION.md)

---

## Phased Remediation Plan

1. **Phase A — Security & Access Control (`SEC-01`..`SEC-13`)**:
   - Enforce Google `id_token` verification in `auth.py`, first-run guard on `/setup/wizard`, auth + tenant scoping on `/storage/upload`, `/compliance/sign-document`, `/compliance/verify-signature`, and `/system/backup-logs`.
   - Add `TenantUser.is_active == True` in `deps.py`, restrict `/system/backup/*` & `/system/telemetry` to `require_super_admin`, authenticate `/ws` + fail-closed `BRIDGE_AUTH_TOKEN` on `bridge/signer_service.py`, tighten CORS & exception handler in `main.py`.
   - Canonicalize `StorageManager` paths, restrict `/presigned-url` buckets & prefix, encrypt cloud secrets + SSRF-guard `s3-config`, add `require_owner` & role allowlist in `iam.py`, enforce DSC signature verification & upload streaming size checks, remove `?token=` URL auth.
2. **Phase B — Business Logic & Statutory Compliance (`BIZ-01`..`BIZ-04`, `CMP-01`..`CMP-04`)**:
   - Enforce `verify_period_is_open` in `LedgerService` & unify `FiscalYear.is_closed` across `PeriodCloseEngine` and `run_year_end_close` (filtering `status == "posted"`).
   - Add date/ref corroboration to BRS Tier-1 GL matching, idempotency guards to `batch_allocate_lines` / `confirm_line_match`, prior-suspense check in `allocate_suspense`, and an `unreconcile` endpoint.
   - Fix `credit_note` GL reversal & `cdnur` routing, `ROUND_HALF_UP` in `gst_calculator.py`, GSTIN/state validation, RCM flag support, and clear sandbox labeling on `einvoice_service.py`.
   - Fix Schedule III Note 10/14 CSV double-counting & AOC-4 roll-forward; update Sec 192 slabs (FY 25-26), fix ESI `and` + PF wages + headcount thresholds, purge `Acme`/fake-TAN/`/4` from `calculate_form_16`, filter `calculate_form_16a` by FY, apply 206AA 20% when PAN missing; fix MSME 43B(h) 15/45-day & unsettled filter; fix `fixed_assets_engine.py` `Decimal` WDV + leap year + duplicate run guard; fix `gstr2b_reconciler.py` duplicate match; add LLP Form 8/11 rollover & real CARO/SS-1 queries.
3. **Phase C — Scalability, Performance & Architecture (`PERF-01`..`PERF-04`, `ARCH-01`)**:
   - Wrap `StorageManager`, `pg_dump`/`pg_restore`, ReportLab, and `pdfplumber`/`pytesseract` with `asyncio.to_thread` so FastAPI's event loop is never blocked.
   - Migrate `security.py` & `auth.py` to `redis.asyncio`.
   - Replace N+1 loops in `financial_reporting_service.py`, `ledger_service.py`, `payroll_service.py`, `reconciliation_engine.py`, `tds_service.py` with `GROUP BY` / `.in_()` batching.
   - Add `limit`/`offset` pagination to list endpoints (`invoices`, `expenses`, `ledger`, `reconciliation`, `dsc`, `vault`, `tds`, `payroll`) and remove mutating GL sync from `GET /expenses`.
   - Add composite DB indexes in `init_schema.sql` + SQLAlchemy models + baseline Alembic migration; fix `docker-compose.prod.yml` `APP_ENV=production`.
4. **Phase D — UI/UX & Documentation (`UX-01`, `UX-02`, `DOC-01`)**:
   - Replace `localStorage` + `?token=` downloads with `fetchRawApi` + `Blob` URLs and `HttpOnly` cookie support; eliminate hardcoded `localhost:8000` fallbacks; replace `alert`/`confirm`/`prompt` with toast/modal helper; fix empty `catch` blocks, loading/empty/error states, `44x44px` touch targets, `formatIndianDateTime`, and `INV-06` placeholders.
   - Sync `wiki/ARCHITECTURE.md` routes (pass `bin/egm-drift.py`), fix `docs/API_REFERENCE.md` phantom endpoints, fix Next.js `14.1.4` / React `18.2` docs, populate Apache 2.0 `LICENSE` & `NOTICE`, fix `README.md:228`, and add `<pkg>/README.md` Peanuts.
5. **Phase E — Verification & Second-Pass Audit**:
   - Write comprehensive pytest regression tests, run `python3 -m pytest`, `npx tsc --noEmit`, `bin/egm-drift.py`, `bin/egm-peanuts.py`, `bin/local-code-reviewer.py --strict`, and run a fresh post-fix 360-degree audit to catch any missed defects.
