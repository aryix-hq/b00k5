"""
Integration & Security Regression Suite for DEF-025 / PLAN-009 (360-Degree Audit Remediation).
Validates Security, Business Logic, Statutory Compliance, Performance, and Schema Invariants.
"""

import uuid
from datetime import date
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException, Response

from app.core.security import encrypt_secret, decrypt_secret, validate_external_s3_endpoint
from app.core.security_scanner import validate_file_header, validate_uploaded_document_safety
from app.services.ledger_service import LedgerService
from app.services.einvoice_service import EInvoiceService
from app.services.payroll_service import PayrollService
from app.services.fixed_assets_engine import FixedAssetsEngine
from app.api.v1.auth import google_login
from app.api.v1.setup import run_setup_wizard
from app.api.v1.system import get_optional_tenant
from app.api.v1.storage import get_presigned_url_endpoint
from app.schemas.auth import GoogleLoginRequest


@pytest.mark.asyncio
async def test_sec01_google_login_requires_verified_id_token():
    """AUD-SEC-01: google_login must reject missing or invalid id_token."""
    db = AsyncMock()
    resp = Response()
    payload = GoogleLoginRequest(email="founder@aryix.in", name="Founder", id_token=None)
    with pytest.raises(HTTPException) as exc:
        await google_login(payload=payload, response=resp, db=db)
    assert exc.value.status_code == 401


@pytest.mark.asyncio
async def test_sec02_setup_wizard_locked_after_first_user():
    """AUD-SEC-02: /setup/wizard must return 403 once any User exists."""
    db = AsyncMock()
    mock_res = MagicMock()
    mock_res.scalar.return_value = 1
    db.execute.return_value = mock_res

    payload = MagicMock()
    with pytest.raises(HTTPException) as exc:
        await run_setup_wizard(payload=payload, db=db)
    assert exc.value.status_code == 403


@pytest.mark.asyncio
async def test_sec05_get_optional_tenant_never_falls_back_unauthenticated():
    """AUD-SEC-05: get_optional_tenant must return None when token is missing."""
    db = AsyncMock()
    res = await get_optional_tenant(request=None, token=None, x_tenant_id=str(uuid.uuid4()), db=db)
    assert res is None
    db.execute.assert_not_called()


@pytest.mark.asyncio
async def test_sec12_presigned_url_rejects_restricted_bucket_and_substring_trick():
    """AUD-SEC-12: /presigned-url must reject b00k5-backups and non-prefix tenant paths."""
    t_id = uuid.uuid4()
    tenant = SimpleNamespace(id=t_id)
    user = SimpleNamespace(id=uuid.uuid4(), is_super_admin=False)

    with pytest.raises(HTTPException) as exc_b:
        await get_presigned_url_endpoint(
            bucket="b00k5-backups",
            object_name=f"{t_id}/secret.sql.gz.enc",
            tenant=tenant,
            current_user=user,
        )
    assert exc_b.value.status_code == 403

    other_id = uuid.uuid4()
    with pytest.raises(HTTPException) as exc_p:
        await get_presigned_url_endpoint(
            bucket="b00k5-vault",
            object_name=f"{other_id}/{t_id}/file.pdf",
            tenant=tenant,
            current_user=user,
        )
    assert exc_p.value.status_code == 403


def test_sec13_secret_encryption_and_ssrf_guard():
    """AUD-SEC-13: Cloud credentials encrypt/decrypt cleanly and SSRF endpoints are blocked."""
    raw_val = "r2_payload_value_998877"
    enc = encrypt_secret(raw_val)
    assert enc.startswith("enc:v1:")
    assert enc != raw_val
    assert decrypt_secret(enc) == raw_val

    for bad_url in (
        "http://127.0.0.1:9000",
        "http://localhost:9000",
        "http://169.254.169.254/latest/meta-data/",
        "http://minio:9000",
        "ftp://r2.cloudflarestorage.com",
    ):
        with pytest.raises(ValueError):
            validate_external_s3_endpoint(bad_url)


def test_sec15_security_scanner_rejects_spoofed_pdf_and_js():
    """AUD-SEC-15: Spoofed %%EOF or /JavaScript anywhere in PDF must be rejected."""
    assert validate_file_header(b"<html><script>alert(1)</script></html>%%EOF", "evil.pdf") is False
    bad_pdf = b"%PDF-1.4\n" + (b"0" * 600_000) + b"\n/JavaScript (app.alert(1))\n%%EOF"
    res = validate_uploaded_document_safety("doc.pdf", bad_pdf)
    assert res["is_safe"] is False


@pytest.mark.asyncio
async def test_biz01_and_cmp01_credit_note_reverses_gl_and_checks_period():
    """AUD-BIZ-01 & AUD-CMP-01: Credit notes must DR Revenue/GST and CR AR, and check period lock."""
    tenant_id = uuid.uuid4()
    invoice = SimpleNamespace(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        invoice_number="CN-2026-001",
        issue_date=date(2026, 5, 10),
        type="credit_note",
        is_interstate=True,
        subtotal=Decimal("1000.00"),
        cgst_total=Decimal("0.00"),
        sgst_total=Decimal("0.00"),
        igst_total=Decimal("180.00"),
        grand_total=Decimal("1180.00"),
    )
    mock_acc = SimpleNamespace(id=uuid.uuid4(), code="1020", name="AR")
    session = AsyncMock()
    session.add = MagicMock()
    session.add_all = MagicMock()

    with patch.object(LedgerService, "_assert_period_open", new=AsyncMock()) as mock_lock, \
         patch.object(LedgerService, "ensure_account", new=AsyncMock(return_value=mock_acc)):
        await LedgerService.post_invoice_journal(session, invoice)
        mock_lock.assert_awaited_once_with(session, tenant_id, date(2026, 5, 10))

    added_lines = session.add_all.call_args[0][0]
    total_dr = sum(l.debit_amount for l in added_lines)
    total_cr = sum(l.credit_amount for l in added_lines)
    assert total_dr == total_cr == Decimal("1180.00")
    # First line (AR) must be credited, Revenue & IGST debited
    assert added_lines[0].credit_amount == Decimal("1180.00")
    assert added_lines[1].debit_amount == Decimal("1000.00")
    assert added_lines[2].debit_amount == Decimal("180.00")


@pytest.mark.asyncio
async def test_biz03_einvoice_marks_sandbox_simulation_and_uses_tenant_city():
    """AUD-BIZ-03: E-invoice preview must declare SANDBOX_SIMULATED and use tenant/contact city."""
    tenant = SimpleNamespace(
        id=uuid.uuid4(),
        gstin="29AABCA1234F1Z5",
        legal_name="ARYIX Technologies",
        trade_name="ARYIX",
        registered_office="HSR Layout",
        state_code="29",
        statutory_profile={"city": "Hyderabad", "pincode": "500081"},
    )
    contact = SimpleNamespace(
        name="Kaveri Systems",
        gstin="27AABCK5678G1Z2",
        state_code="27",
        billing_address="BKC Mumbai",
        city="Mumbai",
        pincode="400051",
    )
    invoice = SimpleNamespace(
        id=uuid.uuid4(),
        invoice_number="INV-2026-01",
        issue_date=date(2026, 6, 1),
        type="tax_invoice",
        place_of_supply="27",
        is_interstate=True,
        is_reverse_charge=False,
        subtotal=Decimal("10000.00"),
        cgst_total=Decimal("0.00"),
        sgst_total=Decimal("0.00"),
        igst_total=Decimal("1800.00"),
        grand_total=Decimal("11800.00"),
    )
    items = [SimpleNamespace(
        item_description="Consulting",
        description="Consulting",
        hsn_sac_code="998311",
        quantity=Decimal("1"),
        unit_price=Decimal("10000.00"),
        taxable_value=Decimal("10000.00"),
        gst_rate=Decimal("18.00"),
        gst_rate_percent=Decimal("18.00"),
        cgst_amount=Decimal("0.00"),
        sgst_amount=Decimal("0.00"),
        igst_amount=Decimal("1800.00"),
        total_amount=Decimal("11800.00"),
    )]
    nic_payload = EInvoiceService.build_nic_schema_v103(
        invoice=invoice,
        tenant=tenant,
        contact=contact,
        items=items,
        irn="a" * 64,
    )
    assert nic_payload["SellerDtls"]["Loc"] == "Hyderabad"
    assert nic_payload["SellerDtls"]["Pin"] == 500081
    assert nic_payload["BuyerDtls"]["Loc"] == "Mumbai"
    assert nic_payload["BuyerDtls"]["Pin"] == 400051


def test_cmp02_sec192_finance_act_2025_slabs():
    """AUD-CMP-02: Section 192 new_115bac must apply Rs 75k std ded and Rs 12L 87A rebate."""
    tax_at_1275k = PayrollService.calculate_statutory_tds_192(Decimal("1275000.00"), regime="new_115bac")
    assert tax_at_1275k == Decimal("0.00")
    tax_at_1575k = PayrollService.calculate_statutory_tds_192(Decimal("1575000.00"), regime="new_115bac")
    assert tax_at_1575k > Decimal("0.00")


def test_perf09_composite_indexes_present_in_schema_and_migration():
    """AUD-PERF-09 & AUD-ARCH-01: Composite indexes must exist in init_schema.sql and Alembic migration."""
    root = Path(__file__).resolve().parent.parent.parent
    if not (root / "init_schema.sql").exists():
        pytest.skip("init_schema.sql not mounted inside container /app")
    init_sql = (root / "init_schema.sql").read_text(encoding="utf-8")
    mig_file = (root / "apps/api/migrations/versions/0001_baseline_and_perf_indexes.py").read_text(encoding="utf-8")

    for idx_name in (
        "idx_journal_entries_tenant_status_date",
        "idx_journal_entries_tenant_ref",
        "idx_invoices_tenant_issue_date",
        "idx_expenses_tenant_date",
        "idx_bank_lines_matched_je",
    ):
        assert idx_name in init_sql
        assert idx_name in mig_file


def test_res_sec02_ssrf_fails_closed_on_unresolvable_and_unspecified():
    """RES-SEC-02: SSRF guard must fail closed on DNS error and block 0.0.0.0."""
    for bad_url in (
        "https://0.0.0.0:9000",
        "https://nonexistent.invalid.b00k5.internal:9000",
    ):
        with pytest.raises(ValueError):
            validate_external_s3_endpoint(bad_url)


def test_res_sec05_storage_manager_blocks_dotdot_traversal():
    """RES-SEC-05: StorageManager must reject '..' even when MinIO is disabled."""
    from app.core.s3 import StorageManager
    sm = StorageManager()
    with patch.object(StorageManager, "client", new=None):
        with pytest.raises(ValueError):
            sm.save_document("b00k5-vault", "tenant-a/../tenant-b/secret.pdf", b"data")
        with pytest.raises(ValueError):
            sm.get_document_bytes("b00k5-vault", "tenant-a/../tenant-b/secret.pdf")


@pytest.mark.asyncio
async def test_res_sec04_deps_malformed_sub_returns_401_and_tenants_rbac():
    """RES-SEC-04: Malformed JWT sub raises HTTP 401 (not 500), and finance_manager blocked on /api/v1/tenants."""
    from app.api.deps import get_current_user, enforce_rbac_policy
    with patch("app.api.deps.is_token_revoked_async", new=AsyncMock(return_value=False)), \
         patch("app.api.deps.decode_access_token", return_value={"sub": "not-a-uuid"}):
        with pytest.raises(HTTPException) as exc:
            await get_current_user(request=None, token="fake.jwt.tok", db=AsyncMock())
        assert exc.value.status_code == 401

    with pytest.raises(HTTPException) as exc_rbac:
        enforce_rbac_policy("finance_manager", "POST", "/api/v1/tenants/invite")
    assert exc_rbac.value.status_code == 403


def test_res_biz01_global_journal_entry_period_lock_listener():
    """RES-BIZ-01: SQLAlchemy before_flush listener must block direct JournalEntry insert into closed period."""
    from app.core.database import _enforce_journal_entry_period_lock
    from app.models.ledger import JournalEntry

    tid = uuid.uuid4()
    closed_tenant = SimpleNamespace(
        id=tid,
        statutory_profile={"closed_periods": ["2024-25"], "closed_until_2024-25": "2025-03-31"},
    )
    je = JournalEntry(
        tenant_id=tid,
        entry_number="JV-BACKDATE-001",
        entry_date=date(2025, 2, 15),
        reference_type="expense",
        narration="Backdated test",
        status="posted",
        is_posted=True,
    )
    mock_session = MagicMock()
    mock_session.new = {je}
    mock_res = MagicMock()
    mock_res.scalar_one_or_none.return_value = closed_tenant
    mock_session.execute.return_value = mock_res

    with pytest.raises(PermissionError):
        _enforce_journal_entry_period_lock(mock_session, None, None)


def test_res_cmp02_sec192_marginal_relief_and_surcharge():
    """RES-CMP-02: Section 192 new_115bac must apply 87A marginal relief just above Rs 12L and surcharge > Rs 50L."""
    # Gross = 12,85,000 -> std ded 75k -> taxable = 12,10,000 -> marginal relief caps tax before cess at 10,000 (+4% cess = 10,400)
    tax_1210k = PayrollService.calculate_statutory_tds_192(Decimal("1285000.00"), regime="new_115bac")
    assert tax_1210k == Decimal("10400.00")

    # Gross = 60,75,000 -> taxable = 60,00,000 -> base tax 13,80,000 + 10% surcharge + 4% cess = 15,78,720.00
    tax_60l = PayrollService.calculate_statutory_tds_192(Decimal("6075000.00"), regime="new_115bac")
    assert tax_60l == Decimal("1578720.00")


def test_res_cmp03_einvoice_rejects_missing_tenant_gstin():
    """RES-CMP-03: build_nic_schema_v103 must raise ValueError when tenant.gstin is missing."""
    tenant = SimpleNamespace(id=uuid.uuid4(), gstin=None, legal_name="Test Co", state_code="29")
    contact = SimpleNamespace(name="Client", gstin="27AABCK5678G1Z2", state_code="27", billing_address="Mumbai")
    invoice = SimpleNamespace(
        invoice_number="INV-1", issue_date=date(2026, 6, 1), type="tax_invoice",
        place_of_supply="27", is_reverse_charge=False, subtotal=Decimal("100"),
        cgst_total=Decimal("0"), sgst_total=Decimal("0"), igst_total=Decimal("18"), grand_total=Decimal("118"),
    )
    with pytest.raises(ValueError, match="Tenant GSTIN"):
        EInvoiceService.build_nic_schema_v103(invoice=invoice, tenant=tenant, contact=contact, items=[], irn="a" * 64)
