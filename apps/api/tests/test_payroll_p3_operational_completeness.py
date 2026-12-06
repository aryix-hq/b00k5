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


@pytest.mark.asyncio
async def test_p3_offcycle_fnf_gratuity_leave_lop_and_salary_advance():
    uid = uuid.uuid4().hex[:6]
    rand_alpha = "".join(random.choices(string.ascii_uppercase, k=4))
    pan = f"A{rand_alpha}{random.randint(1000, 9999)}{random.choice(string.ascii_uppercase)}"

    async with TestAsyncSessionLocal() as session:
        tenant = Tenant(
            id=uuid.uuid4(),
            legal_name=f"OpsComplete Tech Pvt Ltd {uid}",
            trade_name="OpsComplete",
            pan=pan,
            gstin=f"29{pan}1Z5",
            cin=f"U72200KA2026PTC{random.randint(100000, 999999)}",
            state_code="29",
            registered_office="Koramangala, Bengaluru 560034",
            statutory_profile={"entity_type": "Private Limited Company", "tan": f"BLR{pan[:5]}01"},
        )
        user = User(
            id=uuid.uuid4(),
            email=f"founder-{uid}@opscomplete.in",
            first_name="Dev",
            last_name="Kapoor",
            password_hash="mock_secret_hash",
            is_active=True,
        )
        session.add_all([tenant, user])
        await session.flush()
        session.add(TenantUser(id=uuid.uuid4(), tenant_id=tenant.id, user_id=user.id, role="owner"))

        for code, name, cat, sub, norm in [
            ("1010", "HDFC Current Account", "asset", "bank", "debit"),
            ("1045", "Employee Salary Advances", "asset", "current_asset", "debit"),
            ("2070", "Salaries Payable", "liability", "current_liability", "credit"),
            ("2071", "EPF Employee Payable", "liability", "tax_liability", "credit"),
            ("2072", "EPF Employer Payable", "liability", "tax_liability", "credit"),
            ("2075", "PT Payable", "liability", "tax_liability", "credit"),
            ("2076", "TDS 192 Payable", "liability", "tax_liability", "credit"),
            ("4020", "Salaries & Wages", "expense", "payroll", "debit"),
            ("4021", "Employer PF", "expense", "payroll", "debit"),
        ]:
            await LedgerService.ensure_account(session, tenant.id, code, name, cat, sub, norm)
        await session.commit()

        token = create_access_token(
            data={"sub": str(user.id), "email": user.email, "tenant_id": str(tenant.id), "role": "owner"}
        )
        headers = {"Authorization": f"Bearer {token}", "X-Tenant-ID": str(tenant.id)}

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # Employee with 6+ years service (eligible for Gratuity 15/26)
        emp_res = await client.post(
            "/api/v1/payroll/employees",
            json={
                "employee_code": "EMP-P3-01",
                "first_name": "Priya",
                "last_name": "Nambiar",
                "email": user.email,
                "date_of_birth": "1990-02-14",
                "date_of_joining": "2020-01-01",
                "designation": "Engineering Manager",
                "pan_number": "EFGHI5678K",
                "bank_account_number": "91002003006666",
                "bank_ifsc_code": "HDFC0000123",
                "bank_name": "HDFC Bank",
                "tax_regime": "new_115bac",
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
                "effective_from": "2020-01-01",
                "annual_ctc": 1200000,
                "monthly_basic": 52000,
                "monthly_hra": 20000,
                "monthly_special_allowance": 28000,
            },
            headers=headers,
        )
        assert sal_res.status_code == 201, sal_res.text

        # 1. Issue Salary Advance (Rs 20,000 principal, Rs 5,000 monthly EMI)
        adv_res = await client.post(
            "/api/v1/payroll/advances",
            json={"employee_id": emp_id, "principal_amount": 20000, "monthly_emi": 5000},
            headers=headers,
        )
        assert adv_res.status_code == 201, adv_res.text
        adv_id = adv_res.json()["id"]

        # 2. Submit & Approve LOP Leave Request (2 days in Nov 2026)
        lv_res = await client.post(
            "/api/v1/payroll/ess/leave-requests",
            json={
                "employee_id": emp_id,
                "leave_type": "lop",
                "start_date": "2026-11-10",
                "end_date": "2026-11-11",
                "days": 2,
                "is_lop": True,
                "reason": "Personal travel",
            },
            headers=headers,
        )
        assert lv_res.status_code == 201, lv_res.text
        lv_id = lv_res.json()["id"]
        assert (await client.patch(f"/api/v1/payroll/leave-requests/{lv_id}/decide?decision=approved", headers=headers)).status_code == 200

        # 3. F&F Preview: 2020-01-01 to 2026-11-30 = 6 yrs 11 mos (>= 240 days -> rounds to 7 yrs under Sec 4(2)) * 30,000 = 2,10,000 gratuity
        fnf_res = await client.post(
            f"/api/v1/payroll/employees/{emp_id}/fnf-preview",
            json={"exit_date": "2026-11-30", "unavailed_leave_days": 13, "notice_recovery_days": 0},
            headers=headers,
        )
        assert fnf_res.status_code == 200, fnf_res.text
        fnf_data = fnf_res.json()
        assert fnf_data["completed_years_service"] == 7
        assert float(fnf_data["gratuity_amount"]) == 210000.0
        assert float(fnf_data["leave_encashment_amount"]) == 26000.0
        assert float(fnf_data["outstanding_advance_balance"]) == 20000.0

        # 4. Create regular Nov 2026 run AND an off_cycle run in the SAME month/year!
        reg_run = await client.post("/api/v1/payroll/runs", json={"month": 11, "year": 2026, "run_type": "regular"}, headers=headers)
        assert reg_run.status_code == 201, reg_run.text
        reg_id = reg_run.json()["id"]

        off_run = await client.post("/api/v1/payroll/runs", json={"month": 11, "year": 2026, "run_type": "off_cycle"}, headers=headers)
        assert off_run.status_code == 201, off_run.text
        assert off_run.json()["run_type"] == "off_cycle"

        reg_detail = (await client.get(f"/api/v1/payroll/runs/{reg_id}", headers=headers)).json()
        slip = reg_detail["payslips"][0]
        assert float(slip["loss_of_pay_days"]) == 2.0
        assert float(slip["paid_days"]) == 28.0
        assert float(slip["advance_emi_deducted"]) == 5000.0

        # 5. Lock regular run -> GL balances & SalaryAdvance remaining_balance drops 20,000 -> 15,000
        assert (await client.post(f"/api/v1/payroll/runs/{reg_id}/submit-approval", headers=headers)).status_code == 200
        assert (await client.post(f"/api/v1/payroll/runs/{reg_id}/approve", headers=headers)).status_code == 200
        assert (await client.post(f"/api/v1/payroll/runs/{reg_id}/lock-and-post-accrual", headers=headers)).status_code == 200

        adv_list = (await client.get("/api/v1/payroll/advances", headers=headers)).json()
        matched_adv = next(a for a in adv_list if a["id"] == adv_id)
        assert float(matched_adv["remaining_balance"]) == 15000.0
