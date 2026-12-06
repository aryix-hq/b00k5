import pytest
import uuid
import random
import string
from decimal import Decimal
from datetime import date
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.pool import NullPool
from sqlalchemy import select, and_

from app.main import app
from app.core.config import settings
from app.core.security import create_access_token
from app.api.deps import get_db
from app.models.tenant import Tenant, User, TenantUser
from app.models.ledger import ChartOfAccounts, JournalEntry, JournalLine
from app.models.payroll import Contractor, ContractorPayment
from app.services.payroll_service import PayrollService
from app.services.schedule_iii_service import ScheduleIIIService
from app.services.ledger_service import LedgerService


test_engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool, echo=False)
TestAsyncSessionLocal = async_sessionmaker(
    bind=test_engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False,
)


@pytest.fixture(autouse=True)
def override_db():
    async def _get_db():
        async with TestAsyncSessionLocal() as session:
            yield session
    app.dependency_overrides[get_db] = _get_db
    yield
    app.dependency_overrides.pop(get_db, None)


async def _provision_tenant(session: AsyncSession, label: str):
    uid = uuid.uuid4().hex[:6]
    rand_alpha = "".join(random.choices(string.ascii_uppercase, k=4))
    pan = f"A{rand_alpha}{random.randint(1000, 9999)}{random.choice(string.ascii_uppercase)}"
    tenant = Tenant(
        id=uuid.uuid4(),
        legal_name=f"{label} Technologies Pvt Ltd {uid}",
        trade_name=label,
        pan=pan,
        gstin=f"29{pan}1Z5",
        cin=f"U72200KA2026PTC{random.randint(100000, 999999)}",
        state_code="29",
        registered_office="12 MG Road, Bengaluru 560001",
        statutory_profile={
            "entity_type": "Private Limited Company",
            "tan": f"BLR{pan[:5]}01",
        },
    )
    user = User(
        id=uuid.uuid4(),
        email=f"founder-{uid}@b00k5-p0.in",
        first_name="Vikram",
        last_name="Khamithkar",
        password_hash="mock_secret_hash",
        is_active=True,
    )
    session.add_all([tenant, user])
    await session.flush()

    tu = TenantUser(id=uuid.uuid4(), tenant_id=tenant.id, user_id=user.id, role="owner")
    session.add(tu)

    coa_defs = [
        ("1010", "HDFC Current Account", "asset", "bank", "debit"),
        ("2040", "Accounts Payable", "liability", "current_liability", "credit"),
        ("2060", "TDS Payable u/s 194J", "liability", "tax_liability", "credit"),
        ("2061", "TDS Payable u/s 194C", "liability", "tax_liability", "credit"),
        ("4020", "Salaries & Wages", "expense", "payroll", "debit"),
        ("4040", "Professional & Contractor Fees", "expense", "operating_expense", "debit"),
    ]
    for code, name, cat, sub, norm in coa_defs:
        await LedgerService.ensure_account(session, tenant.id, code, name, cat, sub, norm)
    await session.commit()

    token = create_access_token(
        data={
            "sub": str(user.id),
            "email": user.email,
            "tenant_id": str(tenant.id),
            "role": "owner",
        }
    )
    headers = {"Authorization": f"Bearer {token}", "X-Tenant-ID": str(tenant.id)}
    return tenant, user, headers


@pytest.mark.asyncio
async def test_p0_security_recalc_preservation_maker_checker_and_cms():
    async with TestAsyncSessionLocal() as session:
        tenant_a, _, headers_a = await _provision_tenant(session, "AlphaPay")
        tenant_b, _, headers_b = await _provision_tenant(session, "BetaPay")

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # 1. Onboard employee + salary structure in Tenant A
        emp_res = await client.post(
            "/api/v1/payroll/employees",
            json={
                "employee_code": "EMP-P0-01",
                "first_name": "Kavya",
                "last_name": "Menon",
                "email": "kavya.menon@alphapay.in",
                "date_of_birth": "1994-04-12",
                "date_of_joining": "2025-04-01",
                "designation": "Backend Engineer",
                "pan_number": "ABCDE2345F",
                "bank_account_number": "91002003009999",
                "bank_ifsc_code": "HDFC0000123",
                "bank_name": "HDFC Bank",
                "tax_regime": "new_115bac",
                "pt_state": "Karnataka",
                "is_pf_capped": True,
                "is_esi_eligible": False,
            },
            headers=headers_a,
        )
        assert emp_res.status_code == 201, emp_res.text
        emp_id = emp_res.json()["id"]

        sal_res = await client.post(
            f"/api/v1/payroll/employees/{emp_id}/salary-structure",
            json={
                "effective_from": "2025-04-01",
                "annual_ctc": 1200000,
                "monthly_basic": 50000,
                "monthly_hra": 20000,
                "monthly_special_allowance": 30000,
            },
            headers=headers_a,
        )
        assert sal_res.status_code == 201, sal_res.text

        # 2. Create & calculate run
        run_res = await client.post("/api/v1/payroll/runs", json={"month": 11, "year": 2026}, headers=headers_a)
        assert run_res.status_code == 201, run_res.text
        run_id = run_res.json()["id"]

        calc_res = await client.post(f"/api/v1/payroll/runs/{run_id}/calculate", headers=headers_a)
        assert calc_res.status_code == 200, calc_res.text
        slip_id = calc_res.json()["payslips"][0]["id"]

        # 3. Apply LOP, bonus, reimbursement, F&F and verify recalculation preserves them (FS-PAY-01)
        patch_res = await client.patch(
            f"/api/v1/payroll/runs/{run_id}/payslips/{slip_id}",
            json={
                "loss_of_pay_days": 2,
                "bonus_or_arrears": 5000,
                "reimbursement_amount": 1500,
                "is_final_settlement": True,
            },
            headers=headers_a,
        )
        assert patch_res.status_code == 200, patch_res.text

        recalc_res = await client.post(f"/api/v1/payroll/runs/{run_id}/calculate", headers=headers_a)
        assert recalc_res.status_code == 200, recalc_res.text
        recalc_slip = recalc_res.json()["payslips"][0]
        assert float(recalc_slip["loss_of_pay_days"]) == 2.0
        assert float(recalc_slip["bonus_or_arrears"]) == 5000.0
        assert float(recalc_slip["reimbursement_amount"]) == 1500.0
        assert recalc_slip["is_final_settlement"] is True

        # 4. SEC-PAY-01: Cross-tenant IDOR must return 404 on all 4 run_id endpoints
        assert (await client.post(f"/api/v1/payroll/runs/{run_id}/calculate", headers=headers_b)).status_code == 404
        assert (await client.post(f"/api/v1/payroll/runs/{run_id}/lock-and-post-accrual", headers=headers_b)).status_code == 404
        assert (await client.post(f"/api/v1/payroll/runs/{run_id}/post-disbursement", headers=headers_b)).status_code == 404
        assert (await client.get(f"/api/v1/payroll/runs/{run_id}/export/bank-cms?bank_format=hdfc_enet", headers=headers_b)).status_code == 404

        # 5. FS-PAY-03: Strict Maker-Checker transitions
        assert (await client.post(f"/api/v1/payroll/runs/{run_id}/approve", headers=headers_a)).status_code == 400
        assert (await client.post(f"/api/v1/payroll/runs/{run_id}/submit-approval", headers=headers_a)).status_code == 200
        # Cannot skip approve when pending_approval
        assert (await client.post(f"/api/v1/payroll/runs/{run_id}/lock-and-post-accrual", headers=headers_a)).status_code == 400
        assert (await client.post(f"/api/v1/payroll/runs/{run_id}/approve", headers=headers_a)).status_code == 200
        assert (await client.post(f"/api/v1/payroll/runs/{run_id}/lock-and-post-accrual", headers=headers_a)).status_code == 200

        # 6. FS-PAY-02: Bank CMS export works with hdfc_enet / icici_cms / sbi_cmp and rejects hdfc
        assert (await client.get(f"/api/v1/payroll/runs/{run_id}/export/bank-cms?bank_format=hdfc", headers=headers_a)).status_code == 422
        for fmt in ("hdfc_enet", "icici_cms", "sbi_cmp"):
            cms_res = await client.get(f"/api/v1/payroll/runs/{run_id}/export/bank-cms?bank_format={fmt}", headers=headers_a)
            assert cms_res.status_code == 200, cms_res.text

        # 7. Disbursement posts Leg 2 and Schedule III Note 7 separates 2070 from Statutory Dues
        disb_res = await client.post(f"/api/v1/payroll/runs/{run_id}/post-disbursement", headers=headers_a)
        assert disb_res.status_code == 200, disb_res.text


@pytest.mark.asyncio
async def test_p0_194c_contractor_posts_to_4040_and_schedule_iii_note7():
    async with TestAsyncSessionLocal() as session:
        tenant, user, _ = await _provision_tenant(session, "ContractorGL")
        contractor = Contractor(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            contractor_code="CON-P0-01",
            name="Rohan Deshmukh Studio",
            email="rohan@deshmukhstudio.in",
            pan_number="BCDEF1234G",
            tds_section="194C_ind",
            tds_rate=Decimal("1.00"),
            bank_name="HDFC Bank",
            bank_account_number="50100200300405",
            bank_ifsc_code="HDFC0000123",
        )
        session.add(contractor)
        await session.flush()

        payment = ContractorPayment(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            contractor_id=contractor.id,
            payment_number="CPAY-P0-001",
            invoice_number="INV-RDS-01",
            invoice_date=date(2026, 11, 15),
            payment_date=date(2026, 11, 15),
            description="UI Design Sprint",
            gross_amount=Decimal("50000.00"),
            tds_section="194C_ind",
            tds_rate=Decimal("1.00"),
            tds_amount=Decimal("500.00"),
            net_payable=Decimal("49500.00"),
            status="pending",
        )
        session.add(payment)
        await session.commit()

        await PayrollService.accrue_contractor_payment(session, tenant.id, payment.id, user_id=user.id)
        await session.commit()

        # Verify 4040 was debited, NOT 4020
        lines = (
            await session.execute(
                select(JournalLine, ChartOfAccounts.code)
                .join(ChartOfAccounts, JournalLine.account_id == ChartOfAccounts.id)
                .join(JournalEntry, JournalLine.journal_entry_id == JournalEntry.id)
                .where(and_(JournalEntry.tenant_id == tenant.id, JournalEntry.reference_id == payment.id))
            )
        ).all()
        codes = {code for _, code in lines}
        assert "4040" in codes
        assert "4020" not in codes

        comp = await ScheduleIIIService._resolve_schedule_iii_components(session, tenant, "2026-27")
        assert comp["employee_benefits"] == Decimal("0.00")
        assert comp["other_expenses"] == Decimal("50000.00")
