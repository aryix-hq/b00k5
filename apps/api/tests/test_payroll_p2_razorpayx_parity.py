import pytest
import uuid
import json
import hmac
import hashlib
import random
import string
from decimal import Decimal
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.pool import NullPool

from app.main import app
from app.core.config import settings
from app.core.security import create_access_token, encrypt_secret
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
async def test_p2_traces_form16_csv_import_penny_drop_and_webhook_gl():
    uid = uuid.uuid4().hex[:6]
    rand_alpha = "".join(random.choices(string.ascii_uppercase, k=4))
    pan = f"A{rand_alpha}{random.randint(1000, 9999)}{random.choice(string.ascii_uppercase)}"
    webhook_secret = f"rzp_whsec_{uid}"

    async with TestAsyncSessionLocal() as session:
        tenant = Tenant(
            id=uuid.uuid4(),
            legal_name=f"RazorParity Tech Pvt Ltd {uid}",
            trade_name="RazorParity",
            pan=pan,
            gstin=f"29{pan}1Z5",
            cin=f"U72200KA2026PTC{random.randint(100000, 999999)}",
            state_code="29",
            registered_office="HSR Layout, Bengaluru 560102",
            statutory_profile={
                "entity_type": "Private Limited Company",
                "tan": f"BLR{pan[:5]}01",
                "razorpayx_webhook_secret_enc": encrypt_secret(webhook_secret),
            },
        )
        user = User(
            id=uuid.uuid4(),
            email=f"founder-{uid}@razorparity.in",
            first_name="Ananya",
            last_name="Rao",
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
        emp_res = await client.post(
            "/api/v1/payroll/employees",
            json={
                "employee_code": "EMP-P2-01",
                "first_name": "Karan",
                "last_name": "Malhotra",
                "email": "karan@razorparity.in",
                "date_of_birth": "1992-03-10",
                "date_of_joining": "2025-04-01",
                "designation": "Staff Engineer",
                "pan_number": "DEFGH4567J",
                "bank_account_number": "91002003005555",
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
                "effective_from": "2025-04-01",
                "annual_ctc": 1500000,
                "monthly_basic": 62500,
                "monthly_hra": 25000,
                "monthly_special_allowance": 37500,
            },
            headers=headers,
        )
        assert sal_res.status_code == 201, sal_res.text

        # 1. TRACES Form 16 JSON portable export
        traces_res = await client.get(f"/api/v1/payroll/employees/{emp_id}/form-16/traces-json?fiscal_year=2026-27", headers=headers)
        assert traces_res.status_code == 200, traces_res.text
        traces_json = traces_res.json()
        assert traces_json["schema"] == "TRACES-FORM16-2025.1"
        assert "part_a" in traces_json and "part_b" in traces_json
        assert traces_json["part_a"]["employee"]["pan"] == "DEFGH4567J"

        # 2. Penny-Drop webhook updates Employee.bank_verified + registered_name
        pd_payload = json.dumps({
            "event": "fund_account.validation.completed",
            "payload": {
                "fund_account.validation": {
                    "entity": {
                        "id": "fav_test_001",
                        "notes": {"reference_id": emp_id},
                        "results": {"account_status": "active", "registered_name": "KARAN MALHOTRA"},
                    }
                }
            },
        }).encode("utf-8")
        pd_sig = hmac.new(webhook_secret.encode("utf-8"), pd_payload, hashlib.sha256).hexdigest()
        pd_res = await client.post(
            "/api/v1/payroll/webhooks/razorpayx",
            content=pd_payload,
            headers={"X-Razorpay-Signature": pd_sig, "Content-Type": "application/json"},
        )
        assert pd_res.status_code == 200, pd_res.text
        assert pd_res.json()["bank_verified"] is True
        assert pd_res.json()["registered_name"] == "KARAN MALHOTRA"

        # 3. Create Run -> Calculate -> Bulk CSV Import -> Approve -> Lock
        run_res = await client.post("/api/v1/payroll/runs", json={"month": 11, "year": 2026}, headers=headers)
        assert run_res.status_code == 201
        run_id = run_res.json()["id"]
        assert (await client.post(f"/api/v1/payroll/runs/{run_id}/calculate", headers=headers)).status_code == 200

        csv_body = "employee_code,loss_of_pay_days,bonus_or_arrears,reimbursement_amount\nEMP-P2-01,1,10000,2500\n"
        csv_res = await client.post(
            f"/api/v1/payroll/runs/{run_id}/import-adjustments-csv",
            files={"file": ("adjustments.csv", csv_body.encode("utf-8"), "text/csv")},
            headers=headers,
        )
        assert csv_res.status_code == 200, csv_res.text
        assert csv_res.json()["updated_count"] == 1

        assert (await client.post(f"/api/v1/payroll/runs/{run_id}/submit-approval", headers=headers)).status_code == 200
        assert (await client.post(f"/api/v1/payroll/runs/{run_id}/approve", headers=headers)).status_code == 200
        assert (await client.post(f"/api/v1/payroll/runs/{run_id}/lock-and-post-accrual", headers=headers)).status_code == 200

        run_detail = (await client.get(f"/api/v1/payroll/runs/{run_id}", headers=headers)).json()
        slip_id = run_detail["payslips"][0]["id"]

        # 4. FS-PAY-04: payout.processed webhook auto-posts GL disbursement & transitions run -> disbursed
        pay_payload = json.dumps({
            "event": "payout.processed",
            "payload": {
                "payout": {
                    "entity": {
                        "id": "pout_test_001",
                        "reference_id": slip_id,
                        "utr": "RZP-UTR-20261206-99",
                    }
                }
            },
        }).encode("utf-8")
        pay_sig = hmac.new(webhook_secret.encode("utf-8"), pay_payload, hashlib.sha256).hexdigest()
        wh_res = await client.post(
            "/api/v1/payroll/webhooks/razorpayx",
            content=pay_payload,
            headers={"X-Razorpay-Signature": pay_sig, "Content-Type": "application/json"},
        )
        assert wh_res.status_code == 200, wh_res.text
        assert wh_res.json()["payout_status"] == "paid"

        final_run = (await client.get(f"/api/v1/payroll/runs/{run_id}", headers=headers)).json()
        assert final_run["status"] == "disbursed"
        assert final_run["disbursement_journal_id"] is not None
