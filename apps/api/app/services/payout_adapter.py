"""Pluggable Payout Rail Adapter (FEAT-003 / FR-5).

Default: BankCMSAdapter (zero-dependency CSV generation).
Optional: RazorpayXPayoutAdapter (opt-in live NEFT/IMPS/RTGS/UPI + Penny-Drop + Payout Links + HMAC webhooks).
"""

import hashlib
import hmac
import uuid
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Dict, List, Optional, Protocol

import httpx


@dataclass
class PayoutRecipient:
    payslip_id: uuid.UUID
    employee_id: uuid.UUID
    name: str
    email: str
    account_number: str
    ifsc_code: str
    net_amount: Decimal
    fund_account_id: Optional[str] = None


@dataclass
class PayoutResult:
    payslip_id: uuid.UUID
    status: str  # "queued" | "processed" | "failed" | "csv_ready" | "payout_link_issued"
    provider_ref: Optional[str] = None
    utr: Optional[str] = None
    short_url: Optional[str] = None
    error: Optional[str] = None


class PayoutAdapter(Protocol):
    async def initiate_payouts(
        self,
        tenant_id: uuid.UUID,
        run_id: uuid.UUID,
        recipients: List[PayoutRecipient],
    ) -> List[PayoutResult]:
        ...

    def verify_webhook_signature(self, raw_body: bytes, signature: str, secret: str) -> bool:
        ...


class BankCMSAdapter:
    """Zero-dependency default adapter for manual netbanking Bank CMS CSV upload."""

    async def initiate_payouts(
        self,
        tenant_id: uuid.UUID,
        run_id: uuid.UUID,
        recipients: List[PayoutRecipient],
    ) -> List[PayoutResult]:
        return [
            PayoutResult(
                payslip_id=r.payslip_id,
                status="csv_ready",
                provider_ref=f"CMS-{str(run_id)[:8]}-{str(r.payslip_id)[:8]}",
            )
            for r in recipients
        ]

    def verify_webhook_signature(self, raw_body: bytes, signature: str, secret: str) -> bool:
        return False


class RazorpayXPayoutAdapter:
    """Opt-in RazorpayX adapter using Contacts -> Fund Accounts -> Payouts with idempotency keys."""

    BASE_URL = "https://api.razorpay.com/v1"

    def __init__(self, key_id: str, key_secret: str, source_account_number: str):
        self.key_id = key_id
        self.key_secret = key_secret
        self.source_account_number = source_account_number

    @staticmethod
    def build_idempotency_key(tenant_id: uuid.UUID, run_id: uuid.UUID, payslip_id: uuid.UUID) -> str:
        return f"b00k5:{tenant_id}:{run_id}:{payslip_id}"

    @staticmethod
    def verify_webhook_signature(raw_body: bytes, signature: str, secret: str) -> bool:
        if not raw_body or not signature or not secret:
            return False
        expected = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected, signature.strip())

    async def initiate_payouts(
        self,
        tenant_id: uuid.UUID,
        run_id: uuid.UUID,
        recipients: List[PayoutRecipient],
    ) -> List[PayoutResult]:
        results: List[PayoutResult] = []
        auth = (self.key_id, self.key_secret)
        async with httpx.AsyncClient(timeout=15.0) as client:
            for rec in recipients:
                idem_key = self.build_idempotency_key(tenant_id, run_id, rec.payslip_id)
                amount_paise = int((rec.net_amount * Decimal("100")).quantize(Decimal("1")))
                if not rec.account_number or not rec.ifsc_code:
                    # Issue a Payout Link when recipient bank details are missing
                    resp = await client.post(
                        f"{self.BASE_URL}/payout-links",
                        auth=auth,
                        json={
                            "account_number": self.source_account_number,
                            "contact": {"name": rec.name, "email": rec.email, "type": "employee"},
                            "amount": amount_paise,
                            "currency": "INR",
                            "purpose": "salary",
                            "description": f"Salary payout {str(run_id)[:8]}",
                        },
                    )
                    if resp.status_code in (200, 201):
                        data = resp.json()
                        results.append(
                            PayoutResult(
                                payslip_id=rec.payslip_id,
                                status="payout_link_issued",
                                provider_ref=data.get("id"),
                                short_url=data.get("short_url"),
                            )
                        )
                    else:
                        results.append(
                            PayoutResult(
                                payslip_id=rec.payslip_id,
                                status="failed",
                                error=f"Payout Link error {resp.status_code}",
                            )
                        )
                    continue

                payout_body: Dict[str, Any] = {
                    "account_number": self.source_account_number,
                    "amount": amount_paise,
                    "currency": "INR",
                    "mode": "IMPS",
                    "purpose": "salary",
                    "queue_if_low_balance": True,
                    "reference_id": str(rec.payslip_id),
                }
                if rec.fund_account_id:
                    payout_body["fund_account_id"] = rec.fund_account_id
                else:
                    payout_body["fund_account"] = {
                        "account_type": "bank_account",
                        "bank_account": {
                            "name": rec.name,
                            "ifsc": rec.ifsc_code,
                            "account_number": rec.account_number,
                        },
                        "contact": {
                            "name": rec.name,
                            "email": rec.email,
                            "type": "employee",
                            "reference_id": str(rec.employee_id),
                        },
                    }
                resp = await client.post(
                    f"{self.BASE_URL}/payouts",
                    auth=auth,
                    headers={"X-Payout-Idempotency": idem_key},
                    json=payout_body,
                )
                if resp.status_code in (200, 201):
                    data = resp.json()
                    results.append(
                        PayoutResult(
                            payslip_id=rec.payslip_id,
                            status=data.get("status", "queued"),
                            provider_ref=data.get("id"),
                            utr=data.get("utr"),
                        )
                    )
                else:
                    results.append(
                        PayoutResult(
                            payslip_id=rec.payslip_id,
                            status="failed",
                            error=f"RazorpayX error {resp.status_code}",
                        )
                    )
        return results

    async def sync_contact_and_fund_account(
        self,
        name: str,
        email: str,
        account_number: str,
        ifsc_code: str,
        reference_id: str,
        contact_type: str = "employee",
    ) -> Dict[str, Optional[str]]:
        """Creates/syncs Contact and Fund Account in RazorpayX and returns their IDs."""
        auth = (self.key_id, self.key_secret)
        async with httpx.AsyncClient(timeout=15.0) as client:
            c_resp = await client.post(
                f"{self.BASE_URL}/contacts",
                auth=auth,
                json={"name": name, "email": email, "type": contact_type, "reference_id": reference_id},
            )
            if c_resp.status_code not in (200, 201):
                raise ValueError(f"RazorpayX contact sync failed ({c_resp.status_code})")
            contact_id = c_resp.json().get("id")

            fa_resp = await client.post(
                f"{self.BASE_URL}/fund_accounts",
                auth=auth,
                json={
                    "contact_id": contact_id,
                    "account_type": "bank_account",
                    "bank_account": {"name": name, "ifsc": ifsc_code, "account_number": account_number},
                },
            )
            if fa_resp.status_code not in (200, 201):
                raise ValueError(f"RazorpayX fund_account sync failed ({fa_resp.status_code})")
            return {"contact_id": contact_id, "fund_account_id": fa_resp.json().get("id")}

    async def verify_bank_account(
        self,
        fund_account_id: str,
        reference_id: str,
    ) -> Dict[str, Any]:
        """Initiates ₹1 Penny-Drop validation via RazorpayX Fund Account Validation API."""
        auth = (self.key_id, self.key_secret)
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                f"{self.BASE_URL}/fund_accounts/validations",
                auth=auth,
                json={
                    "account_number": self.source_account_number,
                    "fund_account": {"id": fund_account_id},
                    "amount": 100,
                    "currency": "INR",
                    "notes": {"reference_id": reference_id},
                },
            )
            if resp.status_code not in (200, 201):
                raise ValueError(f"Penny-Drop validation failed ({resp.status_code})")
            return resp.json()
