import pytest
import uuid
import random
import string
from decimal import Decimal
from datetime import date
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.pool import NullPool

from app.main import app
from app.core.config import settings
from app.core.security import create_access_token
from app.api.deps import get_db
from app.models.tenant import Tenant, User, TenantUser
from app.models.payroll import Employee, SalaryStructure, EmployeeTaxDeclaration
from app.services.ledger_service import LedgerService
from app.services.payroll_service import PayrollService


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


async def _provision_p1_tenant(session: AsyncSession):
    uid = uuid.uuid4().hex[:6]
    rand_alpha = "".join(random.choices(string.ascii_uppercase, k=4))
    pan = f"A{rand_alpha}{random.randint(1000, 9999)}{random.choice(string.ascii_uppercase)}"
    tenant = Tenant(
        id=uuid.uuid4(),
        legal_name=f"StatutoryPay Systems Pvt Ltd {uid}",
        trade_name="StatutoryPay",
        pan=pan,
        gstin=f"29{pan}1Z5",
        cin=f"U72200KA2026PTC{random.randint(100000, 999999)}",
        state_code="29",
        registered_office="100 Feet Road, Indiranagar, Bengaluru 560038",
        statutory_profile={"entity_type": "Private Limited Company", "tan": f"BLR{pan[:5]}01"},
    )
    user = User(
        id=uuid.uuid4(),
        email=f"owner-{uid}@statutorypay.in",
        first_name="Meera",
        last_name="Iyer",
        password_hash="mock_secret_hash",
        is_active=True,
    )
    session.add_all([tenant, user])
    await session.flush()
    session.add(TenantUser(id=uuid.uuid4(), tenant_id=tenant.id, user_id=user.id, role="owner"))

    for code, name, cat, sub, norm in [
        ("1010", "HDFC Current Account", "asset", "bank", "debit"),
        ("2070", "Salaries Payable", "liability", "current_liability", "credit"),
        ("2071", "EPF Employee Payable", "liability", "tax_liability", "credit"),
        ("2072", "EPF Employer Payable", "liability", "tax_liability", "credit"),
        ("2073", "ESIC Employee Payable", "liability", "tax_liability", "credit"),
        ("2074", "ESIC Employer Payable", "liability", "tax_liability", "credit"),
        ("2075", "PT Payable", "liability", "tax_liability", "credit"),
        ("2076", "TDS 192 Payable", "liability", "tax_liability", "credit"),
        ("4020", "Salaries & Wages", "expense", "payroll", "debit"),
        ("4021", "Employer PF", "expense", "payroll", "debit"),
        ("4022", "Employer ESIC", "expense", "payroll", "debit"),
    ]:
        await LedgerService.ensure_account(session, tenant.id, code, name, cat, sub, norm)

    await session.commit()
    token = create_access_token(
        data={"sub": str(user.id), "email": user.email, "tenant_id": str(tenant.id), "role": "owner"}
    )
    return tenant, user, {"Authorization": f"Bearer {token}", "X-Tenant-ID": str(tenant.id)}


def test_p1_statutory_math_hra_bonus_pt_esic_epf_age58():
    # 1. HRA u/s 10(13A): Basic 6,00,000/yr, HRA 2,40,000/yr, Rent 3,00,000/yr, Metro=True
    # min(240k, 300k - 60k = 240k, 50% of 600k = 300k) = 240,000
    hra_ex = PayrollService.calculate_hra_exemption(
        annual_basic=Decimal("600000"),
        annual_hra_received=Decimal("240000"),
        annual_rent_paid=Decimal("300000"),
        is_metro_city=True,
    )
    assert hra_ex == Decimal("240000.00")

    # 2. Bonus should NOT be multiplied by 12x in Sec 192 projection
    emp = Employee(
        id=uuid.uuid4(),
        tenant_id=uuid.uuid4(),
        employee_code="EMP-MATH-1",
        first_name="Siddharth",
        last_name="Verma",
        email="siddharth@statutorypay.in",
        date_of_birth=date(1965, 1, 10),  # Age > 58 -> EPS must be 0
        date_of_joining=date(2024, 1, 1),
        designation="Principal Advisor",
        pan_number="ABCDE1234F",
        bank_account_number="1234567890",
        bank_ifsc_code="HDFC0000001",
        bank_name="HDFC Bank",
        tax_regime="new_115bac",
        pt_state="Maharashtra",
        gender="female",
        pf_opt_out=False,
        is_pf_capped=True,
        is_esi_eligible=True,
    )
    struct = SalaryStructure(
        id=uuid.uuid4(),
        tenant_id=emp.tenant_id,
        employee_id=emp.id,
        effective_from=date(2024, 1, 1),
        annual_ctc=Decimal("1200000.00"),
        monthly_basic=Decimal("50000.00"),
        monthly_hra=Decimal("20000.00"),
        monthly_special_allowance=Decimal("30000.00"),
        is_active=True,
    )
    comp = PayrollService.calculate_employee_payslip(
        employee=emp,
        structure=struct,
        total_days=30,
        paid_days=Decimal("30"),
        month=4,
        year=2026,
        bonus_or_arrears=Decimal("200000.00"),
    )
    # Age >= 58: EPS must be 0 and Employer PF must equal full 1800
    assert comp["employer_eps"] == Decimal("0.00")
    assert comp["employer_pf"] == Decimal("1800.00")
    # Recurring 100k/mo = 12L (0 tax via 87A), plus 2L one-time bonus -> 14L gross (13.25L taxable) -> 100% of bonus incremental tax withheld in bonus month
    assert comp["tds_deducted"] == Decimal("81900.00")

    # 3. PT: Maharashtra female <= 25,000 is Rs 0; unmapped state is Rs 0 (not KA 200)
    assert PayrollService.calculate_professional_tax(Decimal("24000.00"), "Maharashtra", 4, gender="female") == Decimal("0.00")
    assert PayrollService.calculate_professional_tax(Decimal("40000.00"), "Assam", 4) == Decimal("0.00")

    # 4. ESIC next-rupee ceil rounding & 6-month contribution lock
    emp_esi = Employee(
        id=uuid.uuid4(),
        tenant_id=emp.tenant_id,
        employee_code="EMP-ESI-1",
        first_name="Neha",
        last_name="Kulkarni",
        email="neha@statutorypay.in",
        date_of_birth=date(1998, 5, 5),
        date_of_joining=date(2025, 4, 1),
        designation="Operations Associate",
        pan_number="BCDEF2345G",
        bank_account_number="1234567891",
        bank_ifsc_code="HDFC0000001",
        bank_name="HDFC Bank",
        tax_regime="new_115bac",
        pt_state="Karnataka",
        is_esi_eligible=True,
    )
    struct_esi = SalaryStructure(
        id=uuid.uuid4(),
        tenant_id=emp.tenant_id,
        employee_id=emp_esi.id,
        effective_from=date(2025, 4, 1),
        annual_ctc=Decimal("240000.00"),
        monthly_basic=Decimal("12000.00"),
        monthly_hra=Decimal("4000.00"),
        monthly_special_allowance=Decimal("4000.00"),
        is_active=True,
    )
    comp_esi = PayrollService.calculate_employee_payslip(
        employee=emp_esi,
        structure=struct_esi,
        total_days=30,
        paid_days=Decimal("30"),
        month=5,
        year=2026,
        bonus_or_arrears=Decimal("2500.00"),  # pushes gross to 22,500 > 21k, but base <= 21k so stays covered!
    )
    # 22,500 * 0.0075 = 168.75 -> ceil = 169
    assert comp_esi["employee_esi"] == Decimal("169")


@pytest.mark.asyncio
async def test_p1_proration_pdf_ess_proofs_form24q_and_challan_remit():
    async with TestAsyncSessionLocal() as session:
        tenant, owner_user, headers = await _provision_p1_tenant(session)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # 1. Onboard employee joining on 16 Nov 2026 (15 eligible days out of 30)
        emp_res = await client.post(
            "/api/v1/payroll/employees",
            json={
                "employee_code": "EMP-P1-01",
                "first_name": "Meera",
                "last_name": "Iyer",
                "email": owner_user.email,  # same email so owner can also test ESS /me endpoints
                "date_of_birth": "1993-08-20",
                "date_of_joining": "2026-11-16",
                "designation": "Product Lead",
                "pan_number": "CDEFG3456H",
                "uan_number": "101234567890",
                "bank_account_number": "91002003007777",
                "bank_ifsc_code": "HDFC0000123",
                "bank_name": "HDFC Bank",
                "tax_regime": "old_regime",
                "pt_state": "Karnataka",
                "is_pf_capped": True,
                "is_esi_eligible": False,
            },
            headers=headers,
        )
        assert emp_res.status_code == 201, emp_res.text
        emp_id = emp_res.json()["id"]

        sal_res = await client.post(
            f"/api/v1/payroll/employees/{emp_id}/salary-structure",
            json={
                "effective_from": "2026-11-16",
                "annual_ctc": 1800000,
                "monthly_basic": 75000,
                "monthly_hra": 30000,
                "monthly_special_allowance": 45000,
            },
            headers=headers,
        )
        assert sal_res.status_code == 201, sal_res.text

        # 2. ESS Tax Declaration Upsert + Proof Upload + HR Verify
        dec1 = await client.post(
            "/api/v1/payroll/ess/tax-declarations",
            json={
                "fiscal_year": "2026-27",
                "regime": "old_regime",
                "sec_80c_lic": 50000,
                "sec_80c_ppf": 50000,
                "annual_rent_paid": 240000,
                "landlord_pan": "ABCDE1234F",
                "is_metro_city": True,
            },
            headers=headers,
        )
        assert dec1.status_code == 201, dec1.text
        decl_id = dec1.json()["id"]

        # Upsert second submission -> must return same declaration ID
        dec2 = await client.post(
            "/api/v1/payroll/ess/tax-declarations",
            json={
                "fiscal_year": "2026-27",
                "regime": "old_regime",
                "sec_80c_lic": 60000,
                "sec_80c_ppf": 60000,
                "annual_rent_paid": 240000,
                "landlord_pan": "ABCDE1234F",
                "is_metro_city": True,
            },
            headers=headers,
        )
        assert dec2.status_code == 201
        assert dec2.json()["id"] == decl_id
        assert float(dec2.json()["sec_80c_total_claimed"]) == 120000.0

        proof_res = await client.post(
            "/api/v1/payroll/ess/tax-declarations/proofs?fiscal_year=2026-27",
            files={"file": ("rent_receipt.pdf", b"%PDF-1.4\n%rent-proof", "application/pdf")},
            headers=headers,
        )
        assert proof_res.status_code == 200, proof_res.text

        verify_res = await client.patch(
            f"/api/v1/payroll/employees/{emp_id}/tax-declarations/{decl_id}/verify?verification_status=verified",
            headers=headers,
        )
        assert verify_res.status_code == 200, verify_res.text
        assert float(verify_res.json()["sec_80c_total_verified"]) == 120000.0

        # 3. Run Nov 2026 Payroll -> verify 15/30 joiner proration + Payslip PDF + Form 24Q + ITNS 281 Remit
        run_res = await client.post("/api/v1/payroll/runs", json={"month": 11, "year": 2026}, headers=headers)
        assert run_res.status_code == 201
        run_id = run_res.json()["id"]

        calc_res = await client.post(f"/api/v1/payroll/runs/{run_id}/calculate", headers=headers)
        assert calc_res.status_code == 200, calc_res.text
        slip = calc_res.json()["payslips"][0]
        assert float(slip["paid_days"]) == 15.0
        assert float(slip["tds_deducted"]) > 0.0

        pdf_res = await client.get(f"/api/v1/payroll/payslips/{slip['id']}/pdf", headers=headers)
        assert pdf_res.status_code == 200, pdf_res.text
        assert pdf_res.content[:4] == b"%PDF"

        assert (await client.post(f"/api/v1/payroll/runs/{run_id}/submit-approval", headers=headers)).status_code == 200
        assert (await client.post(f"/api/v1/payroll/runs/{run_id}/approve", headers=headers)).status_code == 200
        assert (await client.post(f"/api/v1/payroll/runs/{run_id}/lock-and-post-accrual", headers=headers)).status_code == 200

        # Nov 2026 is Q3 (Oct-Dec)
        f24q_res = await client.get("/api/v1/payroll/statutory/form-24q?fiscal_year=2026-27&quarter=Q3", headers=headers)
        assert f24q_res.status_code == 200, f24q_res.text
        assert len(f24q_res.json()["deductees"]) == 1

        remit_res = await client.post(
            "/api/v1/payroll/statutory/remit-challan",
            params={
                "liability_type": "TDS_192",
                "fiscal_year": "2026-27",
                "quarter": "Q3",
                "payment_date": "2026-12-07",
                "amount": slip["tds_deducted"],
                "challan_ref": "00142",
                "bsr_code": "0510002",
            },
            headers=headers,
        )
        assert remit_res.status_code == 200, remit_res.text
        assert remit_res.json()["status"] == "remitted"
