import uuid
import csv
import io
import zipfile
from decimal import Decimal
from datetime import date, datetime
from typing import Optional, List, Any, Dict
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, status, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlalchemy import select, func, and_, update
from app.api.deps import get_db, get_current_tenant, get_current_user, check_mandatory_company_documents
from app.models.tenant import Tenant, User
from app.models.expense import Expense, ExpenseAuditLog
from app.models.invoice import Invoice
from app.models.ledger import ChartOfAccounts, JournalEntry, JournalLine
from app.services.ledger_service import LedgerService
from app.services.bill_invoice_parser import BillInvoiceParser
from app.services.bill_analyzer import SCHEDULE_III_EXPENSE_CATEGORIES
from app.services.compliance_watchdog import ComplianceWatchdogService
from app.core.s3 import storage_manager
from app.core.config import settings
from app.core.fiscal_year import get_or_create_fiscal_year, calculate_indian_fy_ay
from app.core.iam import require_owner, require_ca_or_owner, require_any_employee, IAMContext

STANDARD_CATEGORIES = [c["display"] for c in SCHEDULE_III_EXPENSE_CATEGORIES]

router = APIRouter()

def resolve_primary_director_name(tenant: Tenant, current_user: Optional[User] = None, provided: Optional[str] = None) -> str:
    if provided and provided.strip() and provided.strip() != "Vikram":
        return provided.strip()
    prof = tenant.statutory_profile or {}
    directors = prof.get("directors") or []
    if isinstance(directors, list) and len(directors) > 0 and isinstance(directors[0], dict) and directors[0].get("name"):
        return directors[0]["name"].strip()
    if current_user:
        u_name = f"{current_user.first_name or ''} {current_user.last_name or ''}".strip()
        if u_name:
            return u_name
    return provided.strip() if provided and provided.strip() else "Director"


class ExpenseCreateRequest(BaseModel):
    merchant_name: str
    expense_date: Optional[date] = None
    category: str = "Office Equipment"
    total_amount: Decimal
    currency: str = "INR"
    payment_mode: str = "company_bank" # "company_bank", "personal_savings", "cash"
    paid_personally: bool = False      # Out-of-pocket toggle
    director_name: Optional[str] = None
    merchant_gstin: Optional[str] = None
    cgst_amount: Optional[Decimal] = Decimal("0.00")
    sgst_amount: Optional[Decimal] = Decimal("0.00")
    igst_amount: Optional[Decimal] = Decimal("0.00")
    tds_section: Optional[str] = "none"
    tds_rate: Optional[Decimal] = Decimal("0.00")
    tds_amount: Optional[Decimal] = Decimal("0.00")
    deductee_pan: Optional[str] = None
    receipt_s3_key: Optional[str] = None
    receipt_sha256: Optional[str] = None
    active_ui_fy: Optional[str] = None
    notes: Optional[str] = None
    recipient_gstin: Optional[str] = None
    has_company_gstin: Optional[bool] = None
    itc_eligible: Optional[bool] = None
    allow_duplicate: Optional[bool] = False

async def ensure_account(session: AsyncSession, tenant_id: uuid.UUID, code: str, name: str, acc_type: str, sub_type: str, normal_bal: str) -> ChartOfAccounts:
    acc = await LedgerService.get_account_by_code(session, tenant_id, code)
    if not acc:
        acc = ChartOfAccounts(
            id=uuid.uuid4(),
            tenant_id=tenant_id,
            code=code,
            name=name,
            type=acc_type,
            sub_type=sub_type,
            normal_balance=normal_bal
        )
        session.add(acc)
        await session.flush()
    return acc

@router.post("")
@router.post("/")
async def create_expense(
    payload: ExpenseCreateRequest,
    ctx: IAMContext = Depends(require_any_employee),
    _doc_guard: Tenant = Depends(check_mandatory_company_documents),
    db: AsyncSession = Depends(get_db)
):
    current_user = ctx.user
    tenant = ctx.tenant
    role = ctx.role
    """
    Journey 4: Expensify-Style SmartScan & Personal vs Company Expenses
    - Supports Out-of-Pocket personal expenses (DR Assets, CR Director Reimbursements Payable, Bank untouched)
    - Section 40A(3) Income Tax Act guardrail: Flags cash expenses exceeding ₹10,000
    - Form DPT-3 Deemed Deposit Check: Prompts loan conversion for year-end pending reimbursements
    """
    total = payload.total_amount
    if total <= Decimal("0.00"):
        raise HTTPException(status_code=400, detail="Expense amount must be greater than zero.")

    exp_date = payload.expense_date or date.today()
    warnings = []

    # 0. Inviolable Deduplication Check: Prevent duplicate expenses/bills in sovereign ledger
    is_dup, dup_reason = await BillInvoiceParser.check_expense_duplicate(
        session=db,
        tenant_id=tenant.id,
        merchant_name=payload.merchant_name,
        total_amount=total,
        expense_date=exp_date
    )
    if is_dup and not payload.allow_duplicate:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=dup_reason or "Duplicate expense detected: An active expense with the same vendor, amount, and date already exists."
        )

    # 1. Section 40A(3) Income Tax Act Violation Check (Single & Aggregate Daily Threshold)
    is_cash = payload.payment_mode.lower() in ("cash", "bearer_cheque", "personal_cash")
    sec_40a3_violation = False
    if is_cash:
        sec40a3_res = await ComplianceWatchdogService.check_sec40a3_daily_cash_limit_async(
            db=db,
            tenant_id=tenant.id,
            expense_date=exp_date,
            payee_name=payload.merchant_name,
            new_cash_amount=total
        )
        if sec40a3_res["is_disallowed"]:
            sec_40a3_violation = True
            warnings.append({
                "code": "SEC_40A3_VIOLATION",
                "statutory_act": "Income Tax Act, 1961 - Section 40A(3)",
                "aggregate_cash_in_day": float(sec40a3_res["aggregate_cash_in_day"]),
                "message": sec40a3_res["message"]
            })

    # 2. Form DPT-3 Deemed Deposit Check for Director Reimbursements
    dpt3_flag = False
    if payload.paid_personally:
        # Check if year-end or outstanding claims exist
        dpt3_flag = True
        warnings.append({
            "code": "FORM_DPT3_DEEMED_DEPOSIT_CHECK",
            "statutory_act": "Companies Act, 2013 - Rule 2(1)(c)(viii) of Acceptance of Deposits Rules",
            "message": "Out-of-pocket director reimbursement. Any reimbursement remaining unpaid past financial year-end must be reported in Form DPT-3 or converted to an Unsecured Director Loan with a written declaration."
        })

    # 3. Schedule III Double-Entry Booking
    # Setup standard balance sheet accounts
    resolved_director = resolve_primary_director_name(tenant, current_user, payload.director_name)
    bank_acc = await ensure_account(db, tenant.id, "1010", "Bank Current Account (HDFC Bank)", "asset", "bank", "debit")
    equip_acc = await ensure_account(db, tenant.id, "1020", "Office Equipment / Assets", "asset", "fixed_asset", "debit")
    director_payable_acc = await ensure_account(db, tenant.id, "2105", f"Director Reimbursements Payable - {resolved_director}", "liability", "director_reimbursement", "credit")
    itc_igst_acc = await ensure_account(db, tenant.id, "1082", "GST Input Credit - IGST", "asset", "tax_asset", "debit")

    # Resolve statutory Schedule III Nominal Category Account
    cat_code = "4199"
    cat_name = "Miscellaneous & Administrative Expenses"
    cat_sub_type = "office_expenses"
    import re
    code_match = re.search(r'\b(4\d{3})\b', payload.category)
    if code_match:
        found_code = code_match.group(1)
        matched = next((c for c in SCHEDULE_III_EXPENSE_CATEGORIES if c["code"] == found_code), None)
        if matched:
            cat_code = matched["code"]
            cat_name = matched["name"]
            cat_sub_type = matched.get("sub_type") or matched.get("schedule_iii") or "office_expenses"
    else:
        for c in SCHEDULE_III_EXPENSE_CATEGORIES:
            if c["name"].lower() in payload.category.lower() or any(k in payload.category.lower() for k in c.get("keywords", [])[:3]):
                cat_code = c["code"]
                cat_name = c["name"]
                cat_sub_type = c.get("sub_type") or c.get("schedule_iii") or "office_expenses"
                break

    exp_acc = await ensure_account(db, tenant.id, cat_code, cat_name, "expense", cat_sub_type, "debit")
    target_acc = equip_acc if ("equipment" in payload.category.lower() and not code_match) else exp_acc

    # Generate Journal Entry (only for company owners / finance managers; employees submit receipts without direct GL posting)
    jv_number = None
    entry = None
    lines = []
    igst = Decimal("0.00")
    itc_claimed = False
    itc_message = "Employee bill submission - Pending manager settlement"
    if role != "employee":
        jv_number = f"JV-EXP-{uuid.uuid4().hex[:8].upper()}"
        entry = JournalEntry(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            entry_number=jv_number,
            entry_date=exp_date,
            reference_type="expense",
            narration=f"Expense: {payload.merchant_name} ({payload.category}) - {'Paid Personally' if payload.paid_personally else 'Company Account'}",
            status="posted",
            is_posted=True,
            created_by=current_user.id
        )
        db.add(entry)
        await db.flush()

        lines = []
        company_gstin = (tenant.gstin or "").strip().upper()
        if company_gstin.startswith("29AABCA1234"):
            company_gstin = ""

        has_company_gstin = bool(
            company_gstin and (
                payload.has_company_gstin is True or
                payload.itc_eligible is True or
                (payload.recipient_gstin and company_gstin in payload.recipient_gstin.upper()) or
                (payload.notes and company_gstin in payload.notes.upper())
            )
        )

        igst = payload.igst_amount or Decimal("0.00")

        itc_claimed = False
        if not company_gstin:
            itc_message = "Ineligible for ITC: Company GST certificate not uploaded / No active GSTIN on record."
        elif has_company_gstin and igst > Decimal("0.00"):
            itc_claimed = True
            itc_message = f"Eligible: ₹{igst:,.2f} IGST Input Credit Claimable"
        else:
            itc_message = "Ineligible for ITC: Company GSTIN missing on supplier receipt. Full gross booked to Expense."

        if payload.paid_personally:
            # OUT-OF-POCKET PERSONAL EXPENSE:
            # If company GSTIN is on receipt -> DR Schedule III Expense, DR 1082 ITC, CR 2105 Director Reimbursements Payable
            # If company GSTIN missing -> DR Schedule III Expense full gross, CR 2105 Director Reimbursements Payable
            # Company Bank Account is strictly NOT credited!

            if itc_claimed:
                base_amount = total - igst
                lines.append(JournalLine(
                    id=uuid.uuid4(),
                    journal_entry_id=entry.id,
                    tenant_id=tenant.id,
                    account_id=target_acc.id,
                    debit_amount=base_amount,
                    credit_amount=Decimal("0.00"),
                    description=f"Expense for {payload.merchant_name} (Paid personally by {resolved_director})"
                ))
                lines.append(JournalLine(
                    id=uuid.uuid4(),
                    journal_entry_id=entry.id,
                    tenant_id=tenant.id,
                    account_id=itc_igst_acc.id,
                    debit_amount=igst,
                    credit_amount=Decimal("0.00"),
                    description=f"Input Tax Credit (ITC) IGST on {payload.merchant_name}"
                ))
            else:
                lines.append(JournalLine(
                    id=uuid.uuid4(),
                    journal_entry_id=entry.id,
                    tenant_id=tenant.id,
                    account_id=target_acc.id,
                    debit_amount=total,
                    credit_amount=Decimal("0.00"),
                    description=f"Asset/Expense addition paid personally by {resolved_director}"
                ))

            # TDS Withholding Check
            tds_withheld = Decimal("0.00")
            sec_clean = None
            if payload.tds_section and payload.tds_section.lower() != "none" and payload.tds_amount and payload.tds_amount > Decimal("0.00"):
                tds_withheld = payload.tds_amount
                sec_clean = payload.tds_section.upper().replace("SEC", "").replace("U/S", "").replace(" ", "")

            net_payable = total - tds_withheld

            if tds_withheld > Decimal("0.00"):
                tds_code = "2060"
                if "194C" in (sec_clean or ""):
                    tds_code = "2061"
                elif "194I" in (sec_clean or ""):
                    tds_code = "2062"
                elif "194Q" in (sec_clean or ""):
                    tds_code = "2063"
                tds_acc = await ensure_account(db, tenant.id, tds_code, f"TDS Payable u/s {sec_clean}", "liability", "tax_liability", "credit")
                lines.append(JournalLine(
                    id=uuid.uuid4(),
                    journal_entry_id=entry.id,
                    tenant_id=tenant.id,
                    account_id=tds_acc.id,
                    debit_amount=Decimal("0.00"),
                    credit_amount=tds_withheld,
                    description=f"TDS withheld u/s {sec_clean} on {payload.merchant_name}"
                ))

            lines.append(JournalLine(
                id=uuid.uuid4(),
                journal_entry_id=entry.id,
                tenant_id=tenant.id,
                account_id=director_payable_acc.id,
                debit_amount=Decimal("0.00"),
                credit_amount=net_payable,
                description=f"Director reimbursement payable to {resolved_director}"
            ))
        else:
            # COMPANY PAID EXPENSE:
            # If GSTIN and IGST present, book ITC to 1082
            igst = payload.igst_amount or Decimal("0.00")
            base_amount = total - igst

            if igst > Decimal("0.00"):
                lines.append(JournalLine(
                    id=uuid.uuid4(),
                    journal_entry_id=entry.id,
                    tenant_id=tenant.id,
                    account_id=exp_acc.id,
                    debit_amount=base_amount,
                    credit_amount=Decimal("0.00"),
                    description=f"Expense for {payload.merchant_name}"
                ))
                lines.append(JournalLine(
                    id=uuid.uuid4(),
                    journal_entry_id=entry.id,
                    tenant_id=tenant.id,
                    account_id=itc_igst_acc.id,
                    debit_amount=igst,
                    credit_amount=Decimal("0.00"),
                    description=f"Input Tax Credit (ITC) IGST on {payload.merchant_name}"
                ))
            else:
                lines.append(JournalLine(
                    id=uuid.uuid4(),
                    journal_entry_id=entry.id,
                    tenant_id=tenant.id,
                    account_id=exp_acc.id,
                    debit_amount=total,
                    credit_amount=Decimal("0.00"),
                    description=f"Expense for {payload.merchant_name}"
                ))

            # TDS Withholding Check
            tds_withheld = Decimal("0.00")
            sec_clean = None
            if payload.tds_section and payload.tds_section.lower() != "none" and payload.tds_amount and payload.tds_amount > Decimal("0.00"):
                tds_withheld = payload.tds_amount
                sec_clean = payload.tds_section.upper().replace("SEC", "").replace("U/S", "").replace(" ", "")

            net_payable = total - tds_withheld

            if tds_withheld > Decimal("0.00"):
                tds_code = "2060"
                if "194C" in (sec_clean or ""):
                    tds_code = "2061"
                elif "194I" in (sec_clean or ""):
                    tds_code = "2062"
                elif "194Q" in (sec_clean or ""):
                    tds_code = "2063"
                tds_acc = await ensure_account(db, tenant.id, tds_code, f"TDS Payable u/s {sec_clean}", "liability", "tax_liability", "credit")
                lines.append(JournalLine(
                    id=uuid.uuid4(),
                    journal_entry_id=entry.id,
                    tenant_id=tenant.id,
                    account_id=tds_acc.id,
                    debit_amount=Decimal("0.00"),
                    credit_amount=tds_withheld,
                    description=f"TDS withheld u/s {sec_clean} on {payload.merchant_name}"
                ))

            # Credit Bank Account (or cash)
            lines.append(JournalLine(
                id=uuid.uuid4(),
                journal_entry_id=entry.id,
                tenant_id=tenant.id,
                account_id=bank_acc.id,
                debit_amount=Decimal("0.00"),
                credit_amount=net_payable,
                description=f"Settlement via {payload.payment_mode}"
            ))

        db.add_all(lines)
    else:
        has_company_gstin = bool(payload.has_company_gstin)
        itc_claimed = bool(payload.itc_eligible)

    # Resolve Dynamic Fiscal Year record
    fy_record = await get_or_create_fiscal_year(db, tenant.id, exp_date)
    fy_data = calculate_indian_fy_ay(exp_date)

    exp_id = uuid.uuid4()
    s3_key_to_save = payload.receipt_s3_key
    sha256_to_save = payload.receipt_sha256

    # Persist Expense record
    exp = Expense(
        id=exp_id,
        tenant_id=tenant.id,
        employee_id=current_user.id,
        merchant_name=payload.merchant_name,
        merchant_gstin=payload.merchant_gstin,
        expense_date=exp_date,
        currency=payload.currency,
        total_amount=total,
        cgst_amount=payload.cgst_amount or Decimal("0.00"),
        sgst_amount=payload.sgst_amount or Decimal("0.00"),
        igst_amount=payload.igst_amount or Decimal("0.00"),
        tds_section=payload.tds_section or "none",
        tds_rate=payload.tds_rate or Decimal("0.00"),
        tds_amount=payload.tds_amount or Decimal("0.00"),
        category=payload.category,
        receipt_s3_key=s3_key_to_save,
        receipt_sha256=sha256_to_save,
        fiscal_year_id=fy_record.id,
        status="submitted" if role == "employee" else ("approved" if payload.paid_personally else "submitted"),
        paid_personally=payload.paid_personally,
        director_name=resolved_director if payload.paid_personally else None,
        payment_mode=payload.payment_mode,
        journal_entry_number=jv_number,
        has_company_gstin=has_company_gstin,
        itc_eligible=itc_claimed,
        settlement_status="pending" if (payload.paid_personally or role == "employee") else "settled"
    )
    db.add(exp)

    # Statutory MCA Section 128 Audit Trail Entry
    audit_init = ExpenseAuditLog(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        expense_id=exp.id,
        changed_by=current_user.id,
        action="CREATED",
        field_changes={
            "total_amount": float(total),
            "category": payload.category,
            "paid_personally": payload.paid_personally,
            "merchant_name": payload.merchant_name,
            "payment_mode": payload.payment_mode
        },
        reason="Initial invoice/bill entry recorded"
    )
    db.add(audit_init)

    # Record TDS Deduction if withheld
    if payload.tds_section and payload.tds_section.lower() != "none" and payload.tds_amount and payload.tds_amount > Decimal("0.00"):
        from app.services.tds_service import TDSService
        v_pan = payload.deductee_pan or ""
        if not v_pan and payload.merchant_gstin and len(payload.merchant_gstin) >= 12:
            v_pan = payload.merchant_gstin[2:12].upper()
        if not v_pan:
            v_pan = "PANNOTAVBL"

        sec_to_record = payload.tds_section.upper().replace("SEC", "").replace("U/S", "").replace(" ", "")
        await TDSService.record_tds_deduction(
            db=db,
            tenant_id=tenant.id,
            deductee_name=payload.merchant_name,
            deductee_pan=v_pan,
            section=sec_to_record or "194J",
            gross_amount=total,
            expense_id=exp.id,
            journal_entry_id=entry.id if entry else None,
            rate_percentage=payload.tds_rate or Decimal("10.00"),
            deduction_date=exp_date
        )

    from sqlalchemy.exc import IntegrityError
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"This bill has already been recorded under Voucher #{jv_number}"
        )
    except Exception as db_err:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unable to record expense: {str(db_err)}"
        )

    resp = {
        "success": True,
        "id": str(exp.id),
        "expense_id": str(exp.id),
        "status": exp.status,
        "settlement_status": exp.settlement_status,
        "employee_id": str(exp.employee_id) if exp.employee_id else None,
        "journal_entry_id": str(entry.id) if entry else None,
        "entry_number": jv_number if entry else None,
        "total_amount": float(total),
        "assigned_fy": fy_data["fy_label"],
        "assigned_ay": fy_data["ay_label"],
        "paid_personally": payload.paid_personally,
        "director_payable_code": "2105" if payload.paid_personally else None,
        "bank_credited": not payload.paid_personally,
        "sec_40a3_violation": sec_40a3_violation,
        "dpt3_deemed_deposit_prompt": dpt3_flag,
        "itc_claimed": itc_claimed,
        "itc_amount": float(igst) if itc_claimed else 0.0,
        "itc_message": itc_message,
        "warnings": warnings,
        "lines": [
            {
                "account_id": str(l.account_id),
                "debit": float(l.debit_amount),
                "credit": float(l.credit_amount),
                "description": l.description
            } for l in lines
        ] if entry else []
    }

    if payload.active_ui_fy:
        clean_ui_fy = payload.active_ui_fy.replace("FY", "").strip()
        if clean_ui_fy not in fy_data["fy_label"]:
            resp["active_ui_fy"] = payload.active_ui_fy
            resp["mismatch_notice"] = (
                f"Document dated {exp_date.strftime('%d/%m/%Y')} was recorded under "
                f"FY {fy_data['fy_label']} (AY {fy_data['ay_label']}). Switch fiscal year tab to view."
            )

    return resp

class SettleReimbursementRequest(BaseModel):
    director_name: Optional[str] = None
    settlement_amount: Decimal
    bank_account_code: str = "1010"
    reference_number: str = "NEFT-FOUNDER-SETTLE"
    settlement_date: Optional[date] = None

@router.post("/settle-reimbursement")
async def settle_director_reimbursement(
    payload: SettleReimbursementRequest,
    ctx: IAMContext = Depends(require_owner),
    db: AsyncSession = Depends(get_db)
):
    current_user = ctx.user
    tenant = ctx.tenant
    """
    Journey 5: Founder Settlement Test
    - Company transfers reimbursement to founder's personal account (e.g., NEFT-FOUNDER-SETTLE)
    - Matched and posted: DR Director Reimbursements Payable (2105), CR Bank Account (1010)
    - Reconciles liability to ₹0.00
    """
    amount = payload.settlement_amount
    s_date = payload.settlement_date or date.today()
    resolved_director = resolve_primary_director_name(tenant, current_user, payload.director_name)

    bank_acc = await ensure_account(db, tenant.id, payload.bank_account_code, "Bank Current Account (HDFC Bank)", "asset", "bank", "debit")
    payable_acc = await ensure_account(db, tenant.id, "2105", f"Director Reimbursements Payable - {resolved_director}", "liability", "director_reimbursement", "credit")

    jv_num = f"JV-SETTLE-{uuid.uuid4().hex[:8].upper()}"
    entry = JournalEntry(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        entry_number=jv_num,
        entry_date=s_date,
        reference_type="director_settlement",
        narration=f"Founder Settlement: {payload.reference_number} to {resolved_director}",
        status="posted",
        is_posted=True,
        created_by=current_user.id
    )
    db.add(entry)
    await db.flush()

    # DR 2105 Director Reimbursements Payable (clearing the liability)
    # CR 1010 Bank Current Account
    l1 = JournalLine(
        id=uuid.uuid4(),
        journal_entry_id=entry.id,
        tenant_id=tenant.id,
        account_id=payable_acc.id,
        debit_amount=amount,
        credit_amount=Decimal("0.00"),
        description=f"Liability discharge for {resolved_director}"
    )
    l2 = JournalLine(
        id=uuid.uuid4(),
        journal_entry_id=entry.id,
        tenant_id=tenant.id,
        account_id=bank_acc.id,
        debit_amount=Decimal("0.00"),
        credit_amount=amount,
        description=f"Payout via {payload.reference_number}"
    )
    db.add_all([l1, l2])

    # Settle pending personal out-of-pocket claims
    stmt_update = (
        update(Expense)
        .where(
            Expense.tenant_id == tenant.id,
            Expense.paid_personally == True,
            Expense.settlement_status == "pending"
        )
    )
    if payload.director_name:
        stmt_update = stmt_update.where(Expense.director_name.ilike(f"%{payload.director_name}%"))
    stmt_update = stmt_update.values(
        settlement_status="settled",
        status="reimbursed",
        reimbursed_at=datetime.utcnow()
    )
    await db.execute(stmt_update)
    await db.commit()

    # Query remaining balance of 2105
    sum_stmt = select(
        func.coalesce(func.sum(JournalLine.credit_amount), Decimal("0.00")) -
        func.coalesce(func.sum(JournalLine.debit_amount), Decimal("0.00"))
    ).where(
        JournalLine.tenant_id == tenant.id,
        JournalLine.account_id == payable_acc.id
    )
    res = await db.execute(sum_stmt)
    remaining_balance = res.scalar() or Decimal("0.00")

    return {
        "success": True,
        "entry_number": jv_num,
        "settled_amount": float(amount),
        "director_payable_balance": float(remaining_balance),
        "liability_cleared": remaining_balance == Decimal("0.00"),
        "message": f"Successfully settled ₹{amount:,.2f} against Director Reimbursements Payable."
    }

@router.get("/summary")
async def get_expenses_summary(
    fy: Optional[str] = Query(None),
    tenant: Tenant = Depends(get_current_tenant),
    db: AsyncSession = Depends(get_db)
):
    """
    Returns high-level statistics for Expenses, Out-of-Pocket Reimbursements (Account 2105),
    ITC claimed, and statutory DPT-3 compliance status.
    Strictly filters out struck-off and rejected expenses, and scopes to the requested FY if provided.
    """
    from app.models.ledger import JournalEntry
    fy_start = None
    fy_end = None
    if fy and fy.lower() != "all":
        from app.core.fiscal_year import get_fy_date_bounds
        try:
            fy_start, fy_end = get_fy_date_bounds(fy)
        except Exception:
            pass

    # Active valid expenses condition
    base_conds = [
        Expense.tenant_id == tenant.id,
        Expense.status != "struck_off",
        Expense.status != "rejected",
        Expense.settlement_status != "voided"
    ]
    if fy_start and fy_end:
        base_conds.extend([
            Expense.expense_date >= fy_start,
            Expense.expense_date <= fy_end
        ])

    # Total expenses
    all_exp_stmt = select(
        func.count(Expense.id),
        func.coalesce(func.sum(Expense.total_amount), Decimal("0.00"))
    ).where(and_(*base_conds))
    all_res = (await db.execute(all_exp_stmt)).first()
    total_count = all_res[0] if all_res else 0
    total_amt = all_res[1] if all_res else Decimal("0.00")

    # Personal Out-of-Pocket Expenses
    p_conds = list(base_conds) + [Expense.paid_personally == True]
    p_stmt = select(
        func.count(Expense.id),
        func.coalesce(func.sum(Expense.total_amount), Decimal("0.00")),
        func.coalesce(func.sum(Expense.igst_amount), Decimal("0.00"))
    ).where(and_(*p_conds))
    p_res = (await db.execute(p_stmt)).first()
    p_count = p_res[0] if p_res else 0
    p_amt = p_res[1] if p_res else Decimal("0.00")
    p_itc = p_res[2] if p_res else Decimal("0.00")

    # Pending personal claims
    pending_conds = list(p_conds) + [Expense.settlement_status == "pending"]
    pending_stmt = select(
        func.count(Expense.id),
        func.coalesce(func.sum(Expense.total_amount), Decimal("0.00"))
    ).where(and_(*pending_conds))
    pending_res = (await db.execute(pending_stmt)).first()
    pending_count = pending_res[0] if pending_res else 0
    pending_amt = pending_res[1] if pending_res else Decimal("0.00")

    # Account 2105 Balance (Director Reimbursements Payable)
    acc_2105_stmt = select(ChartOfAccounts).where(
        ChartOfAccounts.tenant_id == tenant.id,
        ChartOfAccounts.code == "2105"
    )
    accs_2105 = (await db.execute(acc_2105_stmt)).scalars().all()
    payable_balance = Decimal("0.00")
    if accs_2105:
        acc_ids = [a.id for a in accs_2105]
        gl_conds = [
            JournalLine.tenant_id == tenant.id,
            JournalLine.account_id.in_(acc_ids),
            JournalEntry.status == "posted"
        ]
        if fy_end:
            gl_conds.append(JournalEntry.entry_date <= fy_end)

        bal_stmt = select(
            func.coalesce(func.sum(JournalLine.credit_amount), Decimal("0.00")) -
            func.coalesce(func.sum(JournalLine.debit_amount), Decimal("0.00"))
        ).join(JournalEntry, JournalLine.journal_entry_id == JournalEntry.id).where(and_(*gl_conds))
        bal_res = await db.execute(bal_stmt)
        payable_balance = bal_res.scalar() or Decimal("0.00")

    # Check if a valid Rule 2(1)(c)(viii) Director Loan Declaration is on file in DocumentVault
    from app.models.vault import DocumentVault
    dpt3_stmt = select(DocumentVault).where(
        DocumentVault.tenant_id == tenant.id,
        (DocumentVault.document_name.ilike("%Rule 2(1)(c)(viii)%") | 
         DocumentVault.document_name.ilike("%Loan Declaration%") |
         DocumentVault.document_name.ilike("%DPT-3%"))
    ).order_by(DocumentVault.created_at.desc())
    dpt3_doc = (await db.execute(dpt3_stmt)).scalars().first()
    has_dpt3_declaration = False
    declared_amount = Decimal("0.00")
    declaration_ref = None

    if dpt3_doc:
        has_dpt3_declaration = True
        declaration_ref = dpt3_doc.document_number or dpt3_doc.document_name
        meta = dpt3_doc.metadata_json or {}
        declared_amount = Decimal(str(meta.get("amount") or "0.00"))

    # If declared amount covers the liability or if current period payable is zero/settled, safe harbor is satisfied
    is_dpt3_safe = has_dpt3_declaration and (declared_amount >= payable_balance or payable_balance <= Decimal("0.00"))
    warning_active = (payable_balance > Decimal("0.00")) and not is_dpt3_safe

    return {
        "total_expenses_count": total_count,
        "total_expenses_amount": float(total_amt),
        "personal_out_of_pocket_count": p_count,
        "personal_out_of_pocket_amount": float(p_amt),
        "pending_personal_count": pending_count,
        "pending_personal_amount": float(pending_amt),
        "director_payable_balance": float(payable_balance),
        "total_itc_claimed_on_personal": float(p_itc),
        "dpt3_deemed_deposit_warning": warning_active,
        "has_dpt3_declaration": has_dpt3_declaration,
        "dpt3_declared_amount": float(declared_amount),
        "dpt3_declaration_ref": declaration_ref,
        "company_bank_expenses_count": total_count - p_count,
        "company_bank_expenses_amount": float(total_amt - p_amt)
    }

async def sync_tenant_expenses_with_gl(
    db: AsyncSession,
    tenant: Tenant,
    current_user_id: Optional[uuid.UUID] = None
) -> Dict[str, Any]:
    """
    Synchronizes all expense records with the General Ledger (double-entry bookkeeping):
    1. Checks if each expense has an active journal entry.
    2. Links existing unlinked journal entries if found.
    3. Automatically generates balanced double-entry journal vouchers for any unposted expenses.
    4. Ensures 1:1 ledger reconciliation invariance.
    """
    import re
    # 1. Fetch expenses
    exp_stmt = select(Expense).where(Expense.tenant_id == tenant.id).order_by(Expense.expense_date.asc())
    expenses = (await db.execute(exp_stmt)).scalars().all()

    # 2. Fetch existing GL entries and lines
    je_stmt = select(JournalEntry).where(JournalEntry.tenant_id == tenant.id)
    gl_entries = (await db.execute(je_stmt)).scalars().all()
    gl_by_number = {je.entry_number: je for je in gl_entries}

    jl_stmt = select(JournalLine).where(JournalLine.tenant_id == tenant.id)
    all_lines = (await db.execute(jl_stmt)).scalars().all()
    lines_by_je = {}
    for l in all_lines:
        lines_by_je.setdefault(l.journal_entry_id, []).append(l)

    # Setup standard accounts
    primary_dir = resolve_primary_director_name(tenant, None, None)
    bank_acc = await ensure_account(db, tenant.id, "1010", "Bank Current Account (HDFC Bank)", "asset", "bank", "debit")
    equip_acc = await ensure_account(db, tenant.id, "1020", "Office Equipment / Assets", "asset", "fixed_asset", "debit")
    director_payable_acc = await ensure_account(db, tenant.id, "2105", f"Director Reimbursements Payable - {primary_dir}", "liability", "director_reimbursement", "credit")
    itc_igst_acc = await ensure_account(db, tenant.id, "1082", "GST Input Credit - IGST", "asset", "tax_asset", "debit")

    linked_count = 0
    created_count = 0
    used_entry_ids = set()

    for exp in expenses:
        # Look for matching existing GL entry
        matched_je = None
        for je in gl_entries:
            if je.id in used_entry_ids:
                continue
            if je.reference_type == "expense":
                je_lines = lines_by_je.get(je.id, [])
                cr_amounts = [l.credit_amount for l in je_lines if l.credit_amount > 0]
                dr_amounts = [l.debit_amount for l in je_lines if l.debit_amount > 0]
                amt_matches = (exp.total_amount in cr_amounts) or (exp.total_amount in dr_amounts)
                name_matches = bool(exp.merchant_name and exp.merchant_name.lower() in (je.narration or "").lower())

                if amt_matches and (name_matches or je.entry_date == exp.expense_date):
                    matched_je = je
                    used_entry_ids.add(je.id)
                    break

        if matched_je:
            if exp.journal_entry_number != matched_je.entry_number:
                exp.journal_entry_number = matched_je.entry_number
                linked_count += 1
        else:
            # Generate new balanced JournalEntry
            cat_code = "4199"
            cat_name = "Miscellaneous & Administrative Expenses"
            cat_sub_type = "office_expenses"
            code_match = re.search(r'\b(4\d{3})\b', exp.category or "")
            if code_match:
                found_code = code_match.group(1)
                matched_cat = next((c for c in SCHEDULE_III_EXPENSE_CATEGORIES if c["code"] == found_code), None)
                if matched_cat:
                    cat_code = matched_cat["code"]
                    cat_name = matched_cat["name"]
                    cat_sub_type = matched_cat.get("sub_type") or matched_cat.get("schedule_iii") or "office_expenses"
            else:
                for c in SCHEDULE_III_EXPENSE_CATEGORIES:
                    if (exp.category and c["name"].lower() in exp.category.lower()) or any(k in (exp.category or "").lower() for k in c.get("keywords", [])[:3]):
                        cat_code = c["code"]
                        cat_name = c["name"]
                        cat_sub_type = c.get("sub_type") or c.get("schedule_iii") or "office_expenses"
                        break

            exp_acc = await ensure_account(db, tenant.id, cat_code, cat_name, "expense", cat_sub_type, "debit")
            target_acc = equip_acc if (exp.category and "equipment" in exp.category.lower() and not code_match) else exp_acc

            jv_number = f"JV-EXP-{uuid.uuid4().hex[:8].upper()}"
            entry = JournalEntry(
                id=uuid.uuid4(),
                tenant_id=tenant.id,
                entry_number=jv_number,
                entry_date=exp.expense_date or date.today(),
                reference_type="expense",
                narration=f"Expense: {exp.merchant_name} ({exp.category}) - {'Paid Personally' if exp.paid_personally else 'Company Account'}",
                status="posted",
                is_posted=True,
                created_by=current_user_id or exp.employee_id
            )
            db.add(entry)
            await db.flush()

            lines = []
            total = Decimal(str(exp.total_amount))
            igst = Decimal(str(exp.igst_amount or "0.00"))
            has_itc = bool(exp.itc_eligible and igst > Decimal("0.00"))

            if exp.paid_personally:
                if has_itc:
                    lines.append(JournalLine(
                        id=uuid.uuid4(),
                        journal_entry_id=entry.id,
                        tenant_id=tenant.id,
                        account_id=target_acc.id,
                        debit_amount=total - igst,
                        credit_amount=Decimal("0.00"),
                        description=f"Expense for {exp.merchant_name} (Paid personally by {exp.director_name or 'Director'})"
                    ))
                    lines.append(JournalLine(
                        id=uuid.uuid4(),
                        journal_entry_id=entry.id,
                        tenant_id=tenant.id,
                        account_id=itc_igst_acc.id,
                        debit_amount=igst,
                        credit_amount=Decimal("0.00"),
                        description=f"Input Tax Credit (ITC) IGST on {exp.merchant_name}"
                    ))
                else:
                    lines.append(JournalLine(
                        id=uuid.uuid4(),
                        journal_entry_id=entry.id,
                        tenant_id=tenant.id,
                        account_id=target_acc.id,
                        debit_amount=total,
                        credit_amount=Decimal("0.00"),
                        description=f"Expense for {exp.merchant_name} (Paid personally by {exp.director_name or 'Director'})"
                    ))
                lines.append(JournalLine(
                    id=uuid.uuid4(),
                    journal_entry_id=entry.id,
                    tenant_id=tenant.id,
                    account_id=director_payable_acc.id,
                    debit_amount=Decimal("0.00"),
                    credit_amount=total,
                    description=f"Director reimbursement payable to {exp.director_name or 'Director'}"
                ))
            else:
                if has_itc:
                    lines.append(JournalLine(
                        id=uuid.uuid4(),
                        journal_entry_id=entry.id,
                        tenant_id=tenant.id,
                        account_id=exp_acc.id,
                        debit_amount=total - igst,
                        credit_amount=Decimal("0.00"),
                        description=f"Expense for {exp.merchant_name}"
                    ))
                    lines.append(JournalLine(
                        id=uuid.uuid4(),
                        journal_entry_id=entry.id,
                        tenant_id=tenant.id,
                        account_id=itc_igst_acc.id,
                        debit_amount=igst,
                        credit_amount=Decimal("0.00"),
                        description=f"Input Tax Credit (ITC) IGST on {exp.merchant_name}"
                    ))
                else:
                    lines.append(JournalLine(
                        id=uuid.uuid4(),
                        journal_entry_id=entry.id,
                        tenant_id=tenant.id,
                        account_id=exp_acc.id,
                        debit_amount=total,
                        credit_amount=Decimal("0.00"),
                        description=f"Expense for {exp.merchant_name}"
                    ))
                lines.append(JournalLine(
                    id=uuid.uuid4(),
                    journal_entry_id=entry.id,
                    tenant_id=tenant.id,
                    account_id=bank_acc.id,
                    debit_amount=Decimal("0.00"),
                    credit_amount=total,
                    description=f"Settlement via {exp.payment_mode or 'company_bank'}"
                ))

            db.add_all(lines)
            exp.journal_entry_number = jv_number
            created_count += 1
            gl_by_number[jv_number] = entry

    if linked_count > 0 or created_count > 0:
        await db.commit()

    return {
        "success": True,
        "total_expenses": len(expenses),
        "linked_existing_gl": linked_count,
        "created_new_gl": created_count,
        "synced": True
    }

@router.post("/sync-gl")
async def trigger_expenses_gl_sync(
    ctx: IAMContext = Depends(require_owner),
    db: AsyncSession = Depends(get_db)
):
    current_user = ctx.user
    tenant = ctx.tenant
    """
    1-Click Synchronization between Expenses Workbench and General Ledger.
    Ensures every recorded expense has a corresponding balanced journal voucher.
    """
    res = await sync_tenant_expenses_with_gl(db, tenant, current_user.id)
    return res

@router.get("")
@router.get("/")
async def list_expenses(
    fy: Optional[str] = Query(None),
    paid_personally: Optional[bool] = None,
    settlement_status: Optional[str] = None,
    director_name: Optional[str] = None,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    ctx: IAMContext = Depends(require_any_employee),
    db: AsyncSession = Depends(get_db)
):
    tenant = ctx.tenant
    stmt = select(Expense).where(Expense.tenant_id == tenant.id)
    if fy and fy.lower() != "all":
        from app.core.fiscal_year import get_fy_date_bounds
        try:
            fy_start, fy_end = get_fy_date_bounds(fy)
            stmt = stmt.where(Expense.expense_date >= fy_start, Expense.expense_date <= fy_end)
        except Exception:
            pass
    if ctx.role == "employee":
        stmt = stmt.where(Expense.employee_id == ctx.user.id)
    if paid_personally is not None:
        stmt = stmt.where(Expense.paid_personally == paid_personally)
    if settlement_status:
        stmt = stmt.where(Expense.settlement_status == settlement_status)
    if director_name:
        stmt = stmt.where(Expense.director_name.ilike(f"%{director_name}%"))
    stmt = stmt.order_by(Expense.expense_date.desc(), Expense.created_at.desc()).limit(limit).offset(offset)
    res = await db.execute(stmt)
    expenses = res.scalars().all()

    # Auto-synchronize unlinked expenses with GL only for non-employees (Owners/CAs)
    if ctx.role != "employee" and any(not e.journal_entry_number for e in expenses):
        await sync_tenant_expenses_with_gl(db, tenant)
        res = await db.execute(stmt)
        return res.scalars().all()

    return expenses


@router.get("/categories")
async def get_expense_categories():
    """
    Returns standard Indian corporate accounting expense categories with Schedule III codes.
    """
    return {
        "success": True,
        "categories": STANDARD_CATEGORIES,
        "items": SCHEDULE_III_EXPENSE_CATEGORIES
    }


def _format_month_folder(d: Optional[date]) -> str:
    if not d:
        return "Undated"
    return f"{d.strftime('%Y-%m')}_{d.strftime('%B')}"


def _generate_valid_expense_pdf(tenant: Tenant, e: Expense) -> bytes:
    from app.services.document_assembly import DocumentAssemblyService
    exp_date_str = e.expense_date.isoformat() if e.expense_date else "N/A"
    lines = [
        "================================================================================",
        f"Company Name      : {tenant.legal_name}",
        f"CIN / PAN         : {tenant.cin or 'N/A'} | PAN: {tenant.pan or 'N/A'}",
        f"Registered Office : {tenant.registered_office or 'N/A'}",
        "--------------------------------------------------------------------------------",
        f"Voucher Number    : {e.journal_entry_number or str(e.id)[:8].upper()}",
        f"Expense Date      : {exp_date_str}",
        f"Merchant / Vendor : {e.merchant_name}",
        f"Vendor GSTIN      : {e.merchant_gstin or 'Unregistered'}",
        f"Schedule III Head : {e.category}",
        "--------------------------------------------------------------------------------",
        f"Gross Amount      : INR {float(e.total_amount or 0):,.2f}",
        f"CGST / SGST / IGST: INR {float(e.cgst_amount or 0):,.2f} / {float(e.sgst_amount or 0):,.2f} / {float(e.igst_amount or 0):,.2f}",
        f"ITC Eligibility   : {'ELIGIBLE' if e.itc_eligible else 'INELIGIBLE'}",
        f"Payment Mode      : {(e.payment_mode or 'company_bank').upper()}",
        f"Disbursement Type : {'Paid Personally by ' + (e.director_name or 'Director') if e.paid_personally else 'Company Bank Account'}",
        f"Status            : {(e.status or 'submitted').upper()} ({(e.settlement_status or 'settled').upper()})",
        f"Receipt SHA-256   : {e.receipt_sha256 or 'Verified Voucher Record'}",
        "================================================================================",
        "Certified Expense Voucher under Section 128 of the Companies Act, 2013"
    ]
    return DocumentAssemblyService._create_pdf_document(
        f"EXPENSE VOUCHER - {e.journal_entry_number or str(e.id)[:8].upper()}",
        lines
    )


def _generate_valid_statement_pdf(tenant: Tenant, s: Any) -> bytes:
    from app.services.document_assembly import DocumentAssemblyService
    from_str = s.statement_from.isoformat() if s.statement_from else "N/A"
    to_str = s.statement_to.isoformat() if s.statement_to else "N/A"
    lines = [
        "================================================================================",
        f"Account Holder    : {tenant.legal_name}",
        f"Bank Name         : {s.bank_name}",
        f"Account Number    : {s.account_number}",
        f"Statement Period  : {from_str} to {to_str}",
        f"Source File Name  : {s.file_name}",
        f"File SHA-256      : {s.file_sha256 or 'N/A'}",
        "--------------------------------------------------------------------------------",
        f"Opening Balance   : INR {float(s.opening_balance or 0):,.2f}",
        f"Total Deposits    : INR {float(s.total_deposits or 0):,.2f}",
        f"Total Withdrawals : INR {float(s.total_withdrawals or 0):,.2f}",
        f"Closing Balance   : INR {float(s.closing_balance or 0):,.2f}",
        "--------------------------------------------------------------------------------",
        "DATE       | REF / CHANNEL    | DESCRIPTION                  | DEBIT      | CREDIT     | BALANCE",
        "--------------------------------------------------------------------------------"
    ]
    stmt_lines = getattr(s, "lines", None) or []
    if not stmt_lines:
        lines.append("No transactions recorded during this statement period (Zero Movement Statement).")
    else:
        for l in stmt_lines[:28]:
            d_str = l.transaction_date.isoformat() if l.transaction_date else "N/A"
            ref = f"{(l.payment_channel or 'TXN')[:6]}/{(l.reference_number or '')[:8]}".ljust(16)
            desc = (l.description or "")[:28].ljust(28)
            w_str = f"{float(l.withdrawal_amount or 0):10.2f}"
            dep_str = f"{float(l.deposit_amount or 0):10.2f}"
            bal_str = f"{float(l.running_balance or 0):10.2f}"
            lines.append(f"{d_str} | {ref} | {desc} | {w_str} | {dep_str} | {bal_str}")
    lines.extend([
        "================================================================================",
        "Certified Bank Statement Record - b00k5 Statutory Audit Dossier"
    ])
    return DocumentAssemblyService._create_pdf_document(
        f"BANK STATEMENT - {s.bank_name} A/C {s.account_number} ({from_str} to {to_str})",
        lines
    )


@router.get("/export-auditor-package")
async def export_auditor_package(
    fy: Optional[str] = None,
    unit: str = Query("hundreds", pattern="^(hundreds|whole|thousands|lakhs)$"),
    ctx: IAMContext = Depends(require_ca_or_owner),
    db: AsyncSession = Depends(get_db)
):
    """
    Statutory External Auditor Export Package:
    Delegates to AuditorDossierService to generate a certified, indexed, cryptographically verified
    ZIP archive strictly scoped to the target Financial Year and formatted to Schedule III rounding rules.
    """
    from app.services.auditor_dossier_service import AuditorDossierService
    zip_bytes, filename = await AuditorDossierService.generate_auditor_dossier(
        db=db,
        tenant=ctx.tenant,
        fy=fy,
        unit=unit
    )
    return StreamingResponse(
        io.BytesIO(zip_bytes),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'}
    )


class ExpenseUpdateRequest(BaseModel):
    merchant_name: Optional[str] = None
    expense_date: Optional[date] = None
    category: Optional[str] = None
    total_amount: Optional[Decimal] = None
    payment_mode: Optional[str] = None
    paid_personally: Optional[bool] = None
    director_name: Optional[str] = None
    merchant_gstin: Optional[str] = None
    recipient_gstin: Optional[str] = None
    itc_eligible: Optional[bool] = None
    igst_amount: Optional[Decimal] = None
    notes: Optional[str] = None
    edit_reason: str = "Corrected transaction details"


@router.put("/{expense_id}")
async def update_expense(
    expense_id: uuid.UUID,
    payload: ExpenseUpdateRequest,
    ctx: IAMContext = Depends(require_any_employee),
    db: AsyncSession = Depends(get_db)
):
    current_user = ctx.user
    tenant = ctx.tenant
    """
    Statutory MCA Section 128 Audit Mandate:
    Updates expense details, recalculates taxes/ITC if required,
    and logs an immutable revision in expense_audit_logs.
    """
    stmt = select(Expense).where(Expense.id == expense_id, Expense.tenant_id == tenant.id)
    exp = (await db.execute(stmt)).scalars().first()
    if not exp:
        raise HTTPException(status_code=404, detail="Expense record not found")
    if ctx.role == "employee" and exp.employee_id != current_user.id:
        raise HTTPException(status_code=403, detail="Employees may only edit their own expense claims.")
    if exp.status in ("rejected", "voided"):
        raise HTTPException(status_code=400, detail="Cannot edit a voided or rejected expense.")

    field_changes = {}

    if payload.merchant_name is not None and payload.merchant_name != exp.merchant_name:
        field_changes["merchant_name"] = {"old": exp.merchant_name, "new": payload.merchant_name}
        exp.merchant_name = payload.merchant_name

    if payload.category is not None and payload.category != exp.category:
        field_changes["category"] = {"old": exp.category, "new": payload.category}
        exp.category = payload.category

    if payload.expense_date is not None and payload.expense_date != exp.expense_date:
        field_changes["expense_date"] = {"old": str(exp.expense_date), "new": str(payload.expense_date)}
        exp.expense_date = payload.expense_date

    if payload.payment_mode is not None and payload.payment_mode != exp.payment_mode:
        field_changes["payment_mode"] = {"old": exp.payment_mode, "new": payload.payment_mode}
        exp.payment_mode = payload.payment_mode

    if payload.paid_personally is not None and payload.paid_personally != exp.paid_personally:
        field_changes["paid_personally"] = {"old": exp.paid_personally, "new": payload.paid_personally}
        exp.paid_personally = payload.paid_personally
        exp.settlement_status = "pending" if payload.paid_personally else "settled"

    if payload.director_name is not None and payload.director_name != exp.director_name:
        field_changes["director_name"] = {"old": exp.director_name, "new": payload.director_name}
        exp.director_name = payload.director_name

    if payload.recipient_gstin is not None and payload.recipient_gstin != exp.merchant_gstin:
        field_changes["merchant_gstin"] = {"old": exp.merchant_gstin, "new": payload.recipient_gstin}
        exp.merchant_gstin = payload.recipient_gstin

    if payload.itc_eligible is not None and payload.itc_eligible != exp.itc_eligible:
        field_changes["itc_eligible"] = {"old": exp.itc_eligible, "new": payload.itc_eligible}
        exp.itc_eligible = payload.itc_eligible

    if payload.igst_amount is not None and payload.igst_amount != exp.igst_amount:
        field_changes["igst_amount"] = {"old": float(exp.igst_amount), "new": float(payload.igst_amount)}
        exp.igst_amount = payload.igst_amount

    if payload.total_amount is not None and payload.total_amount != exp.total_amount:
        field_changes["total_amount"] = {"old": float(exp.total_amount), "new": float(payload.total_amount)}
        exp.total_amount = payload.total_amount

    # Insert immutable audit trail entry
    audit_entry = ExpenseAuditLog(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        expense_id=exp.id,
        changed_by=current_user.id,
        action="UPDATED",
        field_changes=field_changes,
        reason=payload.edit_reason or "Transaction revision"
    )
    db.add(audit_entry)
    await db.commit()
    await db.refresh(exp)

    return {
        "success": True,
        "message": "Expense details updated and audit trail recorded.",
        "expense": exp,
        "audit_entry_id": str(audit_entry.id),
        "changes_count": len(field_changes)
    }


@router.delete("/{expense_id}")
async def strike_off_expense(
    expense_id: uuid.UUID,
    reason: Optional[str] = "Struck off by corporate officer",
    ctx: IAMContext = Depends(require_any_employee),
    db: AsyncSession = Depends(get_db)
):
    current_user = ctx.user
    tenant = ctx.tenant
    """
    Statutory MCA Strike-Off / Void Action:
    Marks expense as struck off (cancelled), reverses liability/accounting in General Ledger,
    and logs an immutable audit event in expense_audit_logs.
    """
    stmt = select(Expense).where(Expense.id == expense_id, Expense.tenant_id == tenant.id)
    exp = (await db.execute(stmt)).scalars().first()
    if not exp:
        raise HTTPException(status_code=404, detail="Expense record not found")
    if ctx.role == "employee" and exp.employee_id != current_user.id:
        raise HTTPException(status_code=403, detail="Employees may only delete/strike-off their own expense claims.")

    if exp.status in ["struck_off", "cancelled"]:
        raise HTTPException(status_code=400, detail="Expense record has already been struck off.")

    if exp.settlement_status == "reconciled":
        raise HTTPException(
            status_code=400,
            detail="Statutory Invariant Violation: Cannot strike off an expense that has been reconciled with the bank feed. "
                   "Money has physically cleared the bank account. Under CARO 2020 rules, voiding a cleared expense creates unresolvable BRS drift."
        )

    # Check if original journal entry is matched to any reconciled bank statement line
    if exp.journal_entry_number:
        orig_je_check = (
            await db.execute(
                select(JournalEntry).where(
                    JournalEntry.tenant_id == tenant.id,
                    JournalEntry.entry_number == exp.journal_entry_number,
                )
            )
        ).scalars().first()
        if orig_je_check:
            from app.models.bank import BankStatementLine
            reconciled_line = (
                await db.execute(
                    select(BankStatementLine).where(
                        BankStatementLine.tenant_id == tenant.id,
                        BankStatementLine.matched_journal_entry_id == orig_je_check.id,
                        BankStatementLine.reconciliation_status == 'reconciled'
                    )
                )
            ).scalars().first()
            if reconciled_line:
                raise HTTPException(
                    status_code=400,
                    detail=f"Statutory Invariant Violation: Cannot strike off expense '{exp.merchant_name}'. "
                           f"The associated journal entry is matched and reconciled against bank statement line "
                           f"#{reconciled_line.line_number} (Ref: {reconciled_line.reference_number or 'N/A'})."
                )

    old_status = exp.status
    exp.status = "struck_off"
    exp.settlement_status = "voided"
    exp.notes = f"{exp.notes or ''} [STRUCK OFF: {reason}]".strip()

    reversal_jv_number = None
    if exp.journal_entry_number:
        orig_je = (
            await db.execute(
                select(JournalEntry).where(
                    JournalEntry.tenant_id == tenant.id,
                    JournalEntry.entry_number == exp.journal_entry_number,
                )
            )
        ).scalars().first()
        orig_lines = []
        if orig_je:
            orig_lines = (
                await db.execute(
                    select(JournalLine).where(JournalLine.journal_entry_id == orig_je.id)
                )
            ).scalars().all()

        if orig_lines:
            reversal_jv_number = f"JV-REV-{exp.journal_entry_number}-{uuid.uuid4().hex[:4].upper()}"
            rev_entry = JournalEntry(
                id=uuid.uuid4(),
                tenant_id=tenant.id,
                entry_number=reversal_jv_number,
                entry_date=date.today(),
                reference_type="expense_reversal",
                narration=f"Strike Off Reversal of {exp.journal_entry_number} for {exp.merchant_name} (Reason: {reason})",
                status="posted",
                is_posted=True,
                created_by=current_user.id
            )
            db.add(rev_entry)
            for ol in orig_lines:
                db.add(
                    JournalLine(
                        id=uuid.uuid4(),
                        journal_entry_id=rev_entry.id,
                        tenant_id=tenant.id,
                        account_id=ol.account_id,
                        debit_amount=ol.credit_amount,
                        credit_amount=ol.debit_amount,
                        description=f"Reversal: {ol.description or exp.merchant_name}",
                    )
                )

    audit_entry = ExpenseAuditLog(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        expense_id=exp.id,
        changed_by=current_user.id,
        action="STRUCK_OFF",
        field_changes={
            "status": {"old": old_status, "new": "struck_off"},
            "settlement_status": {"old": exp.settlement_status, "new": "voided"}
        },
        reason=reason or "Struck off by corporate officer"
    )
    db.add(audit_entry)
    await db.commit()

    return {
        "success": True,
        "message": f"Expense {exp.merchant_name} successfully struck off and reversed.",
        "reversal_journal_entry": reversal_jv_number,
        "audit_entry_id": str(audit_entry.id),
        "status": "struck_off"
    }


@router.get("/{expense_id}/audit-logs")
async def get_expense_audit_logs(
    expense_id: uuid.UUID,
    tenant: Tenant = Depends(get_current_tenant),
    db: AsyncSession = Depends(get_db)
):
    """
    Fetches full chronological immutable edit and event logs for this expense.
    """
    stmt = (
        select(ExpenseAuditLog, User)
        .join(User, ExpenseAuditLog.changed_by == User.id)
        .where(
            ExpenseAuditLog.expense_id == expense_id,
            ExpenseAuditLog.tenant_id == tenant.id
        )
        .order_by(ExpenseAuditLog.created_at.desc())
    )
    res = await db.execute(stmt)
    rows = res.all()

    logs = []
    for audit, user in rows:
        logs.append({
            "id": str(audit.id),
            "action": audit.action,
            "field_changes": audit.field_changes,
            "reason": audit.reason,
            "created_at": audit.created_at.isoformat() if audit.created_at else None,
            "changed_by_name": f"{user.first_name} {user.last_name}".strip() or user.email,
            "changed_by_email": user.email
        })

    return logs


@router.post("/{expense_id}/receipt")
async def upload_expense_receipt(
    expense_id: uuid.UUID,
    file: UploadFile = File(...),
    ctx: IAMContext = Depends(require_any_employee),
    db: AsyncSession = Depends(get_db)
):
    current_user = ctx.user
    tenant = ctx.tenant
    """
    Directly attaches/updates the original source bill or receipt document for an expense.
    Saves binary bytes directly to MinIO and appends an MCA audit log entry.
    """
    stmt = select(Expense).where(Expense.id == expense_id, Expense.tenant_id == tenant.id)
    exp = (await db.execute(stmt)).scalars().first()
    if not exp:
        raise HTTPException(status_code=404, detail="Expense record not found")
    if ctx.role == "employee" and exp.employee_id != current_user.id:
        raise HTTPException(status_code=403, detail="Employees may only attach receipts to their own expense claims.")

    file_bytes = await file.read()
    if not file_bytes:
        raise HTTPException(status_code=400, detail="Empty file payload")

    from app.services.bank_parser import validate_uploaded_document_safety
    safety = validate_uploaded_document_safety(file.filename or "receipt.pdf", file_bytes, file.content_type)
    if not safety.get("is_safe"):
        raise HTTPException(status_code=400, detail=f"File rejected by security scanner: {safety.get('reason')}")

    import hashlib
    file_sha = hashlib.sha256(file_bytes).hexdigest()
    safe_fname = safety.get("sanitized_filename") or (file.filename or "receipt.pdf")
    s3_key = f"{tenant.id}/receipts/{uuid.uuid4().hex[:8]}_{safe_fname}"

    storage_manager.save_document(
        bucket_name=settings.BUCKET_RECEIPTS,
        object_name=s3_key,
        file_bytes=file_bytes,
        content_type=file.content_type or "application/pdf"
    )

    old_s3 = exp.receipt_s3_key
    exp.receipt_s3_key = s3_key
    exp.receipt_sha256 = file_sha

    audit_entry = ExpenseAuditLog(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        expense_id=exp.id,
        changed_by=current_user.id,
        action="RECEIPT_ATTACHED",
        field_changes={
            "receipt_s3_key": {"old": old_s3, "new": s3_key},
            "file_name": {"old": None, "new": safe_fname}
        },
        reason="Attached original source invoice / receipt document"
    )
    db.add(audit_entry)
    await db.commit()
    await db.refresh(exp)

    return {
        "success": True,
        "message": f"Original bill '{safe_fname}' successfully attached to expense {exp.merchant_name}",
        "receipt_s3_key": s3_key,
        "receipt_sha256": file_sha,
        "expense": exp
    }


@router.get("/{expense_id}/receipt")
async def download_expense_receipt(
    expense_id: uuid.UUID,
    ctx: IAMContext = Depends(require_any_employee),
    db: AsyncSession = Depends(get_db)
):
    """
    Downloads or streams the original uploaded receipt / vendor bill binary from MinIO.
    """
    stmt = select(Expense).where(Expense.id == expense_id, Expense.tenant_id == ctx.tenant.id)
    exp = (await db.execute(stmt)).scalars().first()
    if not exp:
        raise HTTPException(status_code=404, detail="Expense record not found")
    if not exp.receipt_s3_key:
        raise HTTPException(status_code=404, detail="No source receipt or bill is attached to this expense")

    content = None
    for bkt in (settings.BUCKET_RECEIPTS, getattr(settings, "BUCKET_INVOICES", "b00k5-receipts"), settings.BUCKET_STATUTORY):
        try:
            cand = storage_manager.get_document_bytes(bkt, exp.receipt_s3_key)
            if cand:
                content = cand
                break
        except Exception:
            pass

    if not content:
        raise HTTPException(status_code=404, detail="Could not retrieve receipt document from storage")

    filename = exp.receipt_s3_key.rsplit("/", 1)[-1]
    clean_filename = filename.split("_", 1)[1] if "_" in filename else filename

    media_type = "application/pdf"
    if clean_filename.lower().endswith(".png"):
        media_type = "image/png"
    elif clean_filename.lower().endswith((".jpg", ".jpeg")):
        media_type = "image/jpeg"

    return Response(
        content=content,
        media_type=media_type,
        headers={
            "Content-Disposition": f'inline; filename="{clean_filename}"'
        }
    )


@router.post("/scan-bill")
async def scan_vendor_bill(
    file: UploadFile = File(...),
    password: Optional[str] = Form(None),
    ctx: IAMContext = Depends(require_any_employee),
    db: AsyncSession = Depends(get_db)
):
    current_user = ctx.user
    tenant = ctx.tenant
    """
    Ingests and OCR-extracts inward vendor bills / expenses (PDF/image):
    - Extracts merchant, date, amounts, taxes, category, and ITC eligibility
    - Prevents duplicates by verifying merchant and amount against existing expenses
    - Handles password-protected PDFs
    """
    file_bytes = await file.read()
    if not file_bytes:
        raise HTTPException(status_code=400, detail="Empty file payload")
    from app.services.bank_parser import validate_uploaded_document_safety
    safety = validate_uploaded_document_safety(file.filename or "bill.pdf", file_bytes, file.content_type)
    if not safety.get("is_safe"):
        raise HTTPException(status_code=400, detail=f"Bill rejected by security scanner: {safety.get('reason')}")

    closed_fys = (tenant.statutory_profile or {}).get("closed_fiscal_years", {})
    parsed = BillInvoiceParser.parse_vendor_bill(
        file_bytes=file_bytes,
        filename=safety.get("sanitized_filename") or (file.filename or "bill.pdf"),
        password=password,
        company_gstin=tenant.gstin,
        closed_fiscal_years=closed_fys
    )

    if parsed.get("needs_password"):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "needs_password": True,
                "message": parsed.get("message", "This bill PDF is encrypted. Please provide password.")
            }
        )

    safe_fname = safety.get("sanitized_filename") or (file.filename or "bill.pdf")
    s3_key = f"{tenant.id}/receipts/{uuid.uuid4().hex[:8]}_{safe_fname}"
    receipt_sha256 = None
    try:
        _, receipt_sha256, _ = storage_manager.save_document(
            bucket_name=settings.BUCKET_RECEIPTS,
            object_name=s3_key,
            file_bytes=file_bytes,
            content_type=file.content_type or "application/pdf"
        )
    except Exception:
        pass

    # Deduplication check
    total_amt = Decimal(str(parsed.get("total_amount", 0)))
    is_dup, dup_reason = await BillInvoiceParser.check_expense_duplicate(
        session=db,
        tenant_id=tenant.id,
        merchant_name=parsed.get("merchant_name"),
        total_amount=total_amt,
        expense_date=parsed.get("bill_date")
    )

    # If this bill matches an existing expense record, attach the genuine uploaded bill PDF to it
    if is_dup and s3_key:
        try:
            exp_d = datetime.strptime(parsed["bill_date"], "%Y-%m-%d").date() if parsed.get("bill_date") else None
            match_conds = [
                Expense.tenant_id == tenant.id,
                Expense.status != "struck_off",
                Expense.total_amount == total_amt,
            ]
            if exp_d:
                match_conds.append(Expense.expense_date == exp_d)
            existing_exps = (await db.execute(select(Expense).where(and_(*match_conds)))).scalars().all()
            for ex in existing_exps:
                ex.receipt_s3_key = s3_key
                ex.receipt_sha256 = receipt_sha256
            if existing_exps:
                await db.commit()
        except Exception:
            pass

    return {
        "success": True,
        **parsed,
        "expense_date": parsed.get("bill_date"),
        "receipt_s3_key": s3_key,
        "receipt_sha256": receipt_sha256,
        "is_duplicate": is_dup,
        "duplicate_reason": dup_reason
    }


