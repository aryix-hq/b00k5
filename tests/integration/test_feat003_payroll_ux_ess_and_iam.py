import hashlib
import hmac
import json
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, text

from app.core.database import AsyncSessionLocal
from app.core.security import create_access_token, encrypt_secret, get_password_hash
from app.main import app
from app.models.ledger import JournalLine
from app.models.payroll import Employee, PayrollRun, Payslip, SalaryStructure
from app.models.tenant import Tenant, TenantInvitation, TenantUser, User


async def _provision_iam_fixture():
    uid = uuid.uuid4().hex[:6]
    async with AsyncSessionLocal() as db:
        tenant_a = Tenant(
            legal_name=f"Vanguard Payroll Tech {uid} Pvt Ltd",
            cin=f"U72900KA2026PTC{uid.upper()}",
            pan=f"AABCV{uid[:4].upper()}F",
            state_code="29",
            registered_office="Bengaluru, Karnataka",
            statutory_profile={
                "onboarding_status": "VERIFIED",
                "coi_verified": True,
                "pan_verified": True,
                "razorpayx_webhook_secret_enc": encrypt_secret(f"rzpx_whsec_{uid}"),
            },
        )
        tenant_b = Tenant(
            legal_name=f"Other Org {uid} Pvt Ltd",
            cin=f"U72900MH2026PTC{uid.upper()}",
            pan=f"AABCO{uid[:4].upper()}M",
            state_code="27",
            registered_office="Mumbai, Maharashtra",
            statutory_profile={"onboarding_status": "VERIFIED", "coi_verified": True, "pan_verified": True},
        )
        db.add_all([tenant_a, tenant_b])
        await db.flush()

        def mk_user(prefix: str):
            return User(
                email=f"{prefix}_{uid}@vanguard-test.in",
                password_hash=get_password_hash("StrongPass@123"),
                first_name=prefix.title(),
                last_name="Tester",
                is_active=True,
                is_super_admin=False,
            )

        u_owner = mk_user("owner")
        u_maker = mk_user("maker")
        u_ca = mk_user("ca")
        u_emp_a = mk_user("empa")
        u_emp_b = mk_user("empb")
        u_other = mk_user("other")
        db.add_all([u_owner, u_maker, u_ca, u_emp_a, u_emp_b, u_other])
        await db.flush()

        db.add_all([
            TenantUser(tenant_id=tenant_a.id, user_id=u_owner.id, role="owner", is_primary=True, is_active=True),
            TenantUser(tenant_id=tenant_a.id, user_id=u_maker.id, role="finance_manager", is_primary=True, is_active=True),
            TenantUser(tenant_id=tenant_a.id, user_id=u_ca.id, role="auditor_ca", is_primary=True, is_active=True),
            TenantUser(tenant_id=tenant_a.id, user_id=u_emp_a.id, role="employee", is_primary=True, is_active=True),
            TenantUser(tenant_id=tenant_a.id, user_id=u_emp_b.id, role="employee", is_primary=True, is_active=True),
            TenantUser(tenant_id=tenant_b.id, user_id=u_other.id, role="owner", is_primary=True, is_active=True),
        ])

        emp_a = Employee(
            tenant_id=tenant_a.id,
            employee_code=f"EMP-A-{uid}",
            first_name="Aarav",
            last_name="Nair",
            email=u_emp_a.email,
            date_of_birth=date(1994, 5, 10),
            date_of_joining=date(2025, 4, 1),
            designation="Senior Engineer",
            pan_number="ABCDE1234F",
            bank_name="HDFC Bank",
            bank_account_number="50100123456789",
            bank_ifsc_code="HDFC0000001",
            tax_regime="new_115bac",
            pt_state="Karnataka",
            status="active",
        )
        emp_b = Employee(
            tenant_id=tenant_a.id,
            employee_code=f"EMP-B-{uid}",
            first_name="Meera",
            last_name="Iyer",
            email=u_emp_b.email,
            date_of_birth=date(1993, 8, 14),
            date_of_joining=date(2025, 4, 1),
            designation="Product Lead",
            pan_number="FGHIJ5678K",
            bank_name="ICICI Bank",
            bank_account_number="000401234567",
            bank_ifsc_code="ICIC0000004",
            tax_regime="new_115bac",
            pt_state="Karnataka",
            status="active",
        )
        db.add_all([emp_a, emp_b])
        await db.flush()

        for emp in (emp_a, emp_b):
            db.add(SalaryStructure(
                tenant_id=tenant_a.id,
                employee_id=emp.id,
                effective_from=date(2025, 4, 1),
                annual_ctc=Decimal("1200000.00"),
                monthly_basic=Decimal("50000.00"),
                monthly_hra=Decimal("20000.00"),
                monthly_special_allowance=Decimal("30000.00"),
                is_active=True,
            ))

        await db.commit()
        return {
            "uid": uid,
            "tenant_a": tenant_a,
            "tenant_b": tenant_b,
            "owner": u_owner,
            "maker": u_maker,
            "ca": u_ca,
            "emp_a_user": u_emp_a,
            "emp_b_user": u_emp_b,
            "other_owner": u_other,
            "emp_a": emp_a,
            "emp_b": emp_b,
            "wh_secret": f"rzpx_whsec_{uid}",
        }


def _hdr(user: User, tenant: Tenant, role: str) -> dict:
    tok = create_access_token({"sub": str(user.id), "email": user.email, "tenant_id": str(tenant.id), "role": role})
    return {"Authorization": f"Bearer {tok}", "X-Tenant-ID": str(tenant.id)}


@pytest.mark.asyncio
async def test_iam_maker_checker_rbac_matrix_and_gl_balance():
    fx = await _provision_iam_fixture()
    ta = fx["tenant_a"]
    h_owner = _hdr(fx["owner"], ta, "owner")
    h_maker = _hdr(fx["maker"], ta, "finance_manager")
    h_ca = _hdr(fx["ca"], ta, "auditor_ca")
    h_emp = _hdr(fx["emp_a_user"], ta, "employee")
    h_cross = _hdr(fx["other_owner"], ta, "owner")  # Cross-tenant attempt into tenant_a

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Cross-tenant owner MUST be blocked (403)
        assert (await client.get("/api/v1/payroll/runs", headers=h_cross)).status_code == 403

        # 2. Employee & CA MUST be blocked from creating runs or inviting (403)
        assert (await client.post("/api/v1/payroll/runs", json={"month": 5, "year": 2026}, headers=h_emp)).status_code == 403
        assert (await client.post("/api/v1/payroll/runs", json={"month": 5, "year": 2026}, headers=h_ca)).status_code == 403
        assert (await client.post("/api/v1/payroll/employees/invite", json={"email": "new@vanguard-test.in"}, headers=h_emp)).status_code == 403

        # 3. Maker (finance_manager) initializes & calculates run
        r_create = await client.post("/api/v1/payroll/runs", json={"month": 5, "year": 2026}, headers=h_maker)
        assert r_create.status_code == 201, r_create.text
        run_id = r_create.json()["id"]

        r_calc = await client.post(f"/api/v1/payroll/runs/{run_id}/calculate", headers=h_maker)
        assert r_calc.status_code == 200, r_calc.text
        slips = r_calc.json()["payslips"]
        assert len(slips) == 2
        slip_id = slips[0]["id"]

        # 4. Maker adjusts LOP + Bonus + Reimbursement inline
        r_adj = await client.patch(
            f"/api/v1/payroll/runs/{run_id}/payslips/{slip_id}",
            json={"loss_of_pay_days": 3, "bonus_or_arrears": 5000, "reimbursement_amount": 2500},
            headers=h_maker,
        )
        assert r_adj.status_code == 200, r_adj.text
        assert Decimal(str(r_adj.json()["loss_of_pay_days"])) == Decimal("3")
        assert Decimal(str(r_adj.json()["reimbursement_amount"])) == Decimal("2500")

        # 5. Employee & CA cannot adjust payslips or submit approval (403)
        assert (await client.patch(f"/api/v1/payroll/runs/{run_id}/payslips/{slip_id}", json={"loss_of_pay_days": 0}, headers=h_emp)).status_code == 403
        assert (await client.post(f"/api/v1/payroll/runs/{run_id}/submit-approval", headers=h_ca)).status_code == 403

        # 6. Maker submits for approval -> pending_approval
        r_sub = await client.post(f"/api/v1/payroll/runs/{run_id}/submit-approval", headers=h_maker)
        assert r_sub.status_code == 200, r_sub.text
        assert r_sub.json()["status"] == "pending_approval"

        # 7. Maker CANNOT self-approve, reject, or lock/post accrual (403)
        assert (await client.post(f"/api/v1/payroll/runs/{run_id}/approve", headers=h_maker)).status_code == 403
        assert (await client.post(f"/api/v1/payroll/runs/{run_id}/reject", json={"reason": "test"}, headers=h_maker)).status_code == 403
        assert (await client.post(f"/api/v1/payroll/runs/{run_id}/lock-and-post-accrual", headers=h_maker)).status_code == 403

        # 8. Checker (owner) rejects back to calculated, Maker re-submits, Checker approves & locks
        r_rej = await client.post(f"/api/v1/payroll/runs/{run_id}/reject", json={"reason": "Verify bonus"}, headers=h_owner)
        assert r_rej.status_code == 200, r_rej.text
        assert r_rej.json()["status"] == "calculated"
        assert r_rej.json()["rejection_reason"] == "Verify bonus"

        assert (await client.post(f"/api/v1/payroll/runs/{run_id}/submit-approval", headers=h_maker)).status_code == 200
        r_app = await client.post(f"/api/v1/payroll/runs/{run_id}/approve", headers=h_owner)
        assert r_app.status_code == 200, r_app.text
        assert r_app.json()["status"] == "approved"

        r_lock = await client.post(f"/api/v1/payroll/runs/{run_id}/lock-and-post-accrual", headers=h_owner)
        assert r_lock.status_code == 200, r_lock.text
        journal_id = uuid.UUID(r_lock.json()["accrual_journal_id"])

        # 9. Verify GL Accrual Journal strictly balances (sum Dr == sum Cr)
        async with AsyncSessionLocal() as db:
            lines = (await db.execute(select(JournalLine).where(JournalLine.journal_entry_id == journal_id))).scalars().all()
            assert sum(l.debit_amount for l in lines) == sum(l.credit_amount for l in lines)


@pytest.mark.asyncio
async def test_iam_ess_self_only_and_idor_blocked():
    fx = await _provision_iam_fixture()
    ta = fx["tenant_a"]
    h_owner = _hdr(fx["owner"], ta, "owner")
    h_emp_a = _hdr(fx["emp_a_user"], ta, "employee")

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        r_create = await client.post("/api/v1/payroll/runs", json={"month": 6, "year": 2026}, headers=h_owner)
        run_id = r_create.json()["id"]
        r_calc = await client.post(f"/api/v1/payroll/runs/{run_id}/calculate", headers=h_owner)
        slips = r_calc.json()["payslips"]
        slip_a = next(s for s in slips if s["employee_id"] == str(fx["emp_a"].id))
        slip_b = next(s for s in slips if s["employee_id"] == str(fx["emp_b"].id))

        # Employee A can access own ESS profile, update bank/regime, submit tax declaration, view own payslip
        assert (await client.get("/api/v1/payroll/ess/me", headers=h_emp_a)).status_code == 200
        assert (await client.put("/api/v1/payroll/ess/me", json={"phone": "9876543210"}, headers=h_emp_a)).status_code == 200
        assert (await client.post("/api/v1/payroll/ess/tax-declarations", json={"fiscal_year": "2026-27", "regime": "old_regime", "sec_80c_ppf": 50000}, headers=h_emp_a)).status_code == 201
        assert (await client.get(f"/api/v1/payroll/payslips/{slip_a['id']}", headers=h_emp_a)).status_code == 200

        # IDOR: Employee A CANNOT view Employee B's payslip, Form 16, or admin lists (403)
        assert (await client.get(f"/api/v1/payroll/payslips/{slip_b['id']}", headers=h_emp_a)).status_code == 403
        assert (await client.get(f"/api/v1/payroll/employees/{fx['emp_b'].id}/form-16/pdf", headers=h_emp_a)).status_code == 403
        assert (await client.get("/api/v1/payroll/employees", headers=h_emp_a)).status_code == 403
        assert (await client.get("/api/v1/payroll/runs", headers=h_emp_a)).status_code == 403


@pytest.mark.asyncio
async def test_tokenized_onboarding_and_webhook_hmac_security():
    fx = await _provision_iam_fixture()
    ta = fx["tenant_a"]
    h_maker = _hdr(fx["maker"], ta, "finance_manager")

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Invalid token -> 404
        assert (await client.get("/api/v1/payroll/onboarding/nonexistent-token")).status_code == 404

        # 2. Maker sends invite -> Employee completes self-onboarding
        new_email = f"newhire_{fx['uid']}@vanguard-test.in"
        r_inv = await client.post(
            "/api/v1/payroll/employees/invite",
            json={"email": new_email, "first_name": "Kavya", "last_name": "Rao", "annual_ctc": 900000},
            headers=h_maker,
        )
        assert r_inv.status_code == 201, r_inv.text
        token = r_inv.json()["token"]

        assert (await client.get(f"/api/v1/payroll/onboarding/{token}")).status_code == 200
        r_comp = await client.post(
            f"/api/v1/payroll/onboarding/{token}/complete",
            json={
                "first_name": "Kavya",
                "last_name": "Rao",
                "pan_number": "KAVYA1234R",
                "bank_name": "Axis Bank",
                "bank_account_number": "918010012345678",
                "bank_ifsc_code": "UTIB0000001",
                "tax_regime": "new_115bac",
                "password": "NewHirePassword@123",
            },
        )
        assert r_comp.status_code == 201, r_comp.text

        # 3. Single-use replay MUST fail (404)
        assert (await client.get(f"/api/v1/payroll/onboarding/{token}")).status_code == 404
        assert (await client.post(f"/api/v1/payroll/onboarding/{token}/complete", json={
            "first_name": "Kavya", "last_name": "Rao", "pan_number": "KAVYA1234R",
            "bank_name": "Axis Bank", "bank_account_number": "918010012345678",
            "bank_ifsc_code": "UTIB0000001", "password": "NewHirePassword@123",
        })).status_code == 404

        # 4. RazorpayX Webhook HMAC verification
        r_create = await client.post("/api/v1/payroll/runs", json={"month": 7, "year": 2026}, headers=h_maker)
        run_id = r_create.json()["id"]
        r_calc = await client.post(f"/api/v1/payroll/runs/{run_id}/calculate", headers=h_maker)
        slip_id = r_calc.json()["payslips"][0]["id"]

        payload_bytes = json.dumps({
            "event": "payout.processed",
            "payload": {"payout": {"entity": {"id": "pout_123", "utr": "UTR99887766", "reference_id": slip_id}}},
        }).encode("utf-8")

        # Missing signature -> 401; Invalid signature -> 403; Valid HMAC -> 200
        assert (await client.post("/api/v1/payroll/webhooks/razorpayx", content=payload_bytes)).status_code == 401
        assert (await client.post("/api/v1/payroll/webhooks/razorpayx", content=payload_bytes, headers={"X-Razorpay-Signature": "bad_sig"})).status_code == 403

        valid_sig = hmac.new(fx["wh_secret"].encode("utf-8"), payload_bytes, hashlib.sha256).hexdigest()
        r_wh = await client.post(
            "/api/v1/payroll/webhooks/razorpayx",
            content=payload_bytes,
            headers={"X-Razorpay-Signature": valid_sig},
        )
        assert r_wh.status_code == 200, r_wh.text
        assert r_wh.json()["payout_status"] == "paid"
