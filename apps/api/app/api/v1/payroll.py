from typing import List, Optional, Any, Dict
import secrets
import uuid
from decimal import Decimal
from datetime import date, datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, status, Query, Response, Request, Header, UploadFile, File
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, text
from sqlalchemy.orm import selectinload

from app.api.deps import get_db, get_current_user, get_current_tenant
from app.models.tenant import User, Tenant, TenantUser, TenantInvitation
from app.models.payroll import Employee, SalaryStructure, PayrollRun, Payslip, EmployeeTaxDeclaration, Contractor, ContractorPayment, LeaveRequest, SalaryAdvance
from app.models.ledger import JournalEntry, JournalLine
from app.schemas.payroll import (
    EmployeeCreate, EmployeeUpdate, EmployeeResponse,
    SalaryStructureCreate, SalaryStructureResponse,
    PayrollRunCreate, PayrollRunResponse, PayrollRunDetailResponse,
    PayslipResponse, PayslipAdjustmentRequest, PayrollRejectRequest,
    EmployeeInviteRequest, EmployeeOnboardingCompleteRequest, ESSProfileUpdateRequest,
    BulkEmployeeInviteRequest, RazorpayXConfigRequest,
    EmployeeTaxDeclarationBase,
    EmployeeTaxDeclarationCreate, EmployeeTaxDeclarationResponse,
    Form16Response,
    ContractorCreate, ContractorUpdate, ContractorResponse,
    ContractorPaymentCreate, ContractorPaymentResponse,
    ContractorPaymentStrikeOffRequest, ContractorPaymentStrikeOffResponse,
    Form16AResponse, QuickContractorPaymentRequest,
    LeaveRequestCreate, LeaveRequestResponse,
    SalaryAdvanceCreate, SalaryAdvanceResponse,
    FnFPreviewRequest, FnFPreviewResponse,
)
from app.services.payroll_service import PayrollService
from app.services.ledger_service import LedgerService
from app.services.pdf_service import PDFService
from app.services.tds_service import TDSService
from app.services.payout_adapter import RazorpayXPayoutAdapter, BankCMSAdapter, PayoutRecipient
from app.core.s3 import StorageManager
from app.core.config import settings
from app.core.iam import require_owner, require_ca_or_owner, require_payroll_maker, require_any_employee, set_postgres_session_context, IAMContext
from app.core.security import get_password_hash, decrypt_secret, encrypt_secret
from app.core.fiscal_year import get_or_create_fiscal_year

router = APIRouter()


# ============================================================================
# 1. EMPLOYEES CRUD
# ============================================================================

@router.get("/employees", response_model=List[EmployeeResponse])
async def list_employees(
    status_filter: Optional[str] = Query(None, alias="status"),
    department: Optional[str] = None,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    ctx: IAMContext = Depends(require_ca_or_owner),
    db: AsyncSession = Depends(get_db)
):
    """List all employees for active tenant with optional status and department filters."""
    query = select(Employee).options(
        selectinload(Employee.salary_structures)
    ).where(Employee.tenant_id == ctx.tenant.id)

    if status_filter:
        query = query.where(Employee.status == status_filter)
    if department:
        query = query.where(Employee.department == department)

    query = query.order_by(Employee.employee_code.asc()).limit(limit).offset(offset)
    res = await db.execute(query)
    return res.scalars().all()


@router.post("/employees", response_model=EmployeeResponse, status_code=status.HTTP_201_CREATED)
async def create_employee(
    payload: EmployeeCreate,
    ctx: IAMContext = Depends(require_owner),
    db: AsyncSession = Depends(get_db)
):
    """Onboard a new employee with optional initial salary structure."""
    # Check duplicate employee code
    dup_code_stmt = select(Employee).where(
        and_(
            Employee.tenant_id == ctx.tenant.id,
            Employee.employee_code == payload.employee_code.strip()
        )
    )
    if (await db.execute(dup_code_stmt)).scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Employee code '{payload.employee_code}' already exists for this tenant."
        )

    # Check duplicate PAN
    dup_pan_stmt = select(Employee).where(
        and_(
            Employee.tenant_id == ctx.tenant.id,
            Employee.pan_number == payload.pan_number.strip().upper()
        )
    )
    if (await db.execute(dup_pan_stmt)).scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"PAN '{payload.pan_number}' already registered with another employee in this tenant."
        )

    emp = Employee(
        id=uuid.uuid4(),
        tenant_id=ctx.tenant.id,
        employee_code=payload.employee_code.strip(),
        first_name=payload.first_name.strip(),
        last_name=payload.last_name.strip(),
        email=payload.email,
        phone=payload.phone,
        date_of_birth=payload.date_of_birth,
        gender=payload.gender,
        date_of_joining=payload.date_of_joining,
        date_of_exit=payload.date_of_exit,
        status=payload.status,
        employment_type=payload.employment_type,
        department=payload.department,
        designation=payload.designation.strip(),
        pan_number=payload.pan_number.strip().upper(),
        aadhaar_ref_id=payload.aadhaar_ref_id,
        uan_number=payload.uan_number,
        esic_number=payload.esic_number,
        bank_account_number=payload.bank_account_number.strip(),
        bank_ifsc_code=payload.bank_ifsc_code.strip().upper(),
        bank_name=payload.bank_name.strip(),
        tax_regime=payload.tax_regime,
        pt_state=payload.pt_state,
        pf_opt_out=payload.pf_opt_out,
        is_pf_capped=payload.is_pf_capped,
        is_esi_eligible=payload.is_esi_eligible
    )
    db.add(emp)
    await db.flush()

    if payload.initial_salary_structure:
        struct = SalaryStructure(
            id=uuid.uuid4(),
            tenant_id=ctx.tenant.id,
            employee_id=emp.id,
            effective_from=payload.initial_salary_structure.effective_from,
            effective_to=payload.initial_salary_structure.effective_to,
            annual_ctc=payload.initial_salary_structure.annual_ctc,
            monthly_basic=payload.initial_salary_structure.monthly_basic,
            monthly_hra=payload.initial_salary_structure.monthly_hra,
            monthly_da=payload.initial_salary_structure.monthly_da,
            monthly_conveyance=payload.initial_salary_structure.monthly_conveyance,
            monthly_medical_allowance=payload.initial_salary_structure.monthly_medical_allowance,
            monthly_special_allowance=payload.initial_salary_structure.monthly_special_allowance,
            employer_pf_monthly=payload.initial_salary_structure.employer_pf_monthly,
            employer_esi_monthly=payload.initial_salary_structure.employer_esi_monthly,
            is_active=True
        )
        db.add(struct)
        await db.flush()

    await db.commit()

    # Re-fetch with salary structures loaded
    emp_reload = (await db.execute(
        select(Employee).options(selectinload(Employee.salary_structures)).where(Employee.id == emp.id)
    )).scalar_one()

    return emp_reload


@router.get("/employees/{employee_id}", response_model=EmployeeResponse)
async def get_employee(
    employee_id: uuid.UUID,
    ctx: IAMContext = Depends(require_ca_or_owner),
    db: AsyncSession = Depends(get_db)
):
    """Retrieve full employee details and salary structures."""
    stmt = select(Employee).options(
        selectinload(Employee.salary_structures)
    ).where(
        and_(
            Employee.id == employee_id,
            Employee.tenant_id == ctx.tenant.id
        )
    )
    emp = (await db.execute(stmt)).scalar_one_or_none()
    if not emp:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Employee not found.")
    return emp


@router.put("/employees/{employee_id}", response_model=EmployeeResponse)
async def update_employee(
    employee_id: uuid.UUID,
    payload: EmployeeUpdate,
    ctx: IAMContext = Depends(require_owner),
    db: AsyncSession = Depends(get_db)
):
    """Update employee demographic, bank, or tax preferences."""
    stmt = select(Employee).options(
        selectinload(Employee.salary_structures)
    ).where(
        and_(
            Employee.id == employee_id,
            Employee.tenant_id == ctx.tenant.id
        )
    )
    emp = (await db.execute(stmt)).scalar_one_or_none()
    if not emp:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Employee not found.")

    for k, v in payload.dict(exclude_unset=True).items():
        setattr(emp, k, v)

    await db.commit()
    return emp


@router.post("/salary-structures", response_model=SalaryStructureResponse, status_code=status.HTTP_201_CREATED)
async def create_salary_structure(
    payload: SalaryStructureCreate,
    ctx: IAMContext = Depends(require_owner),
    db: AsyncSession = Depends(get_db)
):
    """Assign salary structure to an employee via top-level endpoint."""
    if not payload.employee_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="employee_id is required in payload.")
    return await add_salary_structure(payload.employee_id, payload, ctx, db)


@router.post("/employees/{employee_id}/salary-structure", response_model=SalaryStructureResponse, status_code=status.HTTP_201_CREATED)
async def add_salary_structure(
    employee_id: uuid.UUID,
    payload: SalaryStructureCreate,
    ctx: IAMContext = Depends(require_owner),
    db: AsyncSession = Depends(get_db)
):
    """Assign a new salary structure revision to an employee, deactivating older active structures."""
    emp_stmt = select(Employee).where(
        and_(
            Employee.id == employee_id,
            Employee.tenant_id == ctx.tenant.id
        )
    )
    emp = (await db.execute(emp_stmt)).scalar_one_or_none()
    if not emp:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Employee not found.")

    # Deactivate existing active structures
    old_structs_stmt = select(SalaryStructure).where(
        and_(
            SalaryStructure.employee_id == emp.id,
            SalaryStructure.is_active == True
        )
    )
    old_structs = (await db.execute(old_structs_stmt)).scalars().all()
    for s in old_structs:
        s.is_active = False

    new_struct = SalaryStructure(
        id=uuid.uuid4(),
        tenant_id=ctx.tenant.id,
        employee_id=emp.id,
        effective_from=payload.effective_from,
        effective_to=payload.effective_to,
        annual_ctc=payload.annual_ctc,
        monthly_basic=payload.monthly_basic,
        monthly_hra=payload.monthly_hra,
        monthly_da=payload.monthly_da,
        monthly_conveyance=payload.monthly_conveyance,
        monthly_medical_allowance=payload.monthly_medical_allowance,
        monthly_special_allowance=payload.monthly_special_allowance,
        employer_pf_monthly=payload.employer_pf_monthly,
        employer_esi_monthly=payload.employer_esi_monthly,
        is_active=True
    )
    db.add(new_struct)
    await db.commit()
    return new_struct


# ============================================================================
# 2. PAYROLL RUNS & GL INTEGRATION
# ============================================================================

@router.get("/runs", response_model=List[PayrollRunResponse])
async def list_payroll_runs(
    year: Optional[int] = None,
    limit: int = 100,
    offset: int = 0,
    ctx: IAMContext = Depends(require_ca_or_owner),
    db: AsyncSession = Depends(get_db)
):
    """List historical payroll runs for the tenant."""
    query = select(PayrollRun).where(PayrollRun.tenant_id == ctx.tenant.id)
    if year:
        query = query.where(PayrollRun.year == year)
    query = query.order_by(PayrollRun.year.desc(), PayrollRun.month.desc()).limit(min(max(limit, 1), 500)).offset(max(offset, 0))
    res = await db.execute(query)
    return res.scalars().all()


@router.post("/runs", response_model=PayrollRunResponse, status_code=status.HTTP_201_CREATED)
async def initialize_payroll_run(
    payload: PayrollRunCreate,
    ctx: IAMContext = Depends(require_payroll_maker),
    db: AsyncSession = Depends(get_db)
):
    """Initialize a new monthly or off-cycle/F&F/bonus payroll run batch."""
    run_type = getattr(payload, "run_type", "regular") or "regular"
    if run_type == "regular":
        dup_stmt = select(PayrollRun).where(
            and_(
                PayrollRun.tenant_id == ctx.tenant.id,
                PayrollRun.month == payload.month,
                PayrollRun.year == payload.year,
                PayrollRun.run_type == "regular",
            )
        )
        if (await db.execute(dup_stmt)).scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Regular payroll run for month {payload.month}/{payload.year} already exists."
            )

    # Determine fiscal year label
    if payload.month >= 4:
        fy_label = f"{payload.year}-{payload.year + 1}"
    else:
        fy_label = f"{payload.year - 1}-{payload.year}"

    run_number = (
        f"PR-{payload.year}-{payload.month:02d}"
        if run_type == "regular"
        else f"PR-{payload.year}-{payload.month:02d}-{run_type.upper()[:3]}-{uuid.uuid4().hex[:4].upper()}"
    )

    run = PayrollRun(
        id=uuid.uuid4(),
        tenant_id=ctx.tenant.id,
        run_number=run_number,
        run_type=run_type,
        month=payload.month,
        year=payload.year,
        fiscal_year=payload.fiscal_year or fy_label,
        status="draft"
    )
    db.add(run)
    await db.flush()

    # Automatically trigger initial calculation
    run = await PayrollService.calculate_payroll_run(db, run.id)
    await db.commit()
    return run


@router.get("/runs/{run_id}", response_model=PayrollRunDetailResponse)
async def get_payroll_run_detail(
    run_id: uuid.UUID,
    ctx: IAMContext = Depends(require_ca_or_owner),
    db: AsyncSession = Depends(get_db)
):
    """Retrieve full payroll run batch details and all itemized payslips."""
    stmt = select(PayrollRun).options(
        selectinload(PayrollRun.payslips)
    ).where(
        and_(
            PayrollRun.id == run_id,
            PayrollRun.tenant_id == ctx.tenant.id
        )
    )
    run = (await db.execute(stmt)).scalar_one_or_none()
    if not run:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payroll run not found.")
    return run


async def _require_tenant_run(db: AsyncSession, run_id: uuid.UUID, tenant_id: uuid.UUID) -> PayrollRun:
    run = (await db.execute(
        select(PayrollRun).where(and_(PayrollRun.id == run_id, PayrollRun.tenant_id == tenant_id))
    )).scalar_one_or_none()
    if not run:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payroll run not found.")
    return run


@router.post("/runs/{run_id}/calculate", response_model=PayrollRunDetailResponse)
async def recalculate_payroll_run(
    run_id: uuid.UUID,
    ctx: IAMContext = Depends(require_payroll_maker),
    db: AsyncSession = Depends(get_db)
):
    """Recalculate attendance, gross earnings, withholdings, and net salary for a draft payroll run."""
    await _require_tenant_run(db, run_id, ctx.tenant.id)
    try:
        run = await PayrollService.calculate_payroll_run(db, run_id)
        await db.commit()
        # Reload with payslips
        stmt = select(PayrollRun).options(selectinload(PayrollRun.payslips)).where(
            and_(PayrollRun.id == run.id, PayrollRun.tenant_id == ctx.tenant.id)
        )
        return (await db.execute(stmt)).scalar_one()
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/runs/{run_id}/lock-and-post-accrual")
async def lock_and_post_accrual(
    run_id: uuid.UUID,
    ctx: IAMContext = Depends(require_owner),
    db: AsyncSession = Depends(get_db)
):
    """
    Locks the payroll run and posts Leg 1 (Accrual Journal Voucher) to the General Ledger:
    Dr. 4020, 4021, 4022 vs Cr. 2070 (Net Pay) and Cr. 2071-2076 (Statutory Withholdings).
    """
    await _require_tenant_run(db, run_id, ctx.tenant.id)
    try:
        entry = await PayrollService.post_accrual_journal(db, run_id, created_by_user_id=ctx.user.id)
        await db.commit()
        # Fetch updated run
        run_stmt = select(PayrollRun).where(and_(PayrollRun.id == run_id, PayrollRun.tenant_id == ctx.tenant.id))
        updated_run = (await db.execute(run_stmt)).scalar_one()
        return {
            "status": updated_run.status,
            "message": "Payroll accrual voucher posted successfully and run locked.",
            "accrual_journal_id": entry.id,
            "entry_number": entry.entry_number,
            "entry_date": entry.entry_date,
            "sha256_audit_hash": updated_run.sha256_audit_hash
        }
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/runs/{run_id}/post-disbursement")
async def post_disbursement(
    run_id: uuid.UUID,
    bank_account_code: str = Query("1010", description="Bank COA code, e.g. 1010"),
    payout_utr: Optional[str] = Query(None, description="Bank Transaction UTR / CMS Batch Ref"),
    disbursement_date: Optional[date] = None,
    ctx: IAMContext = Depends(require_owner),
    db: AsyncSession = Depends(get_db)
):
    """
    Posts Leg 2 (Salary Disbursement Journal Voucher) to the General Ledger:
    Dr. 2070 Salaries Payable = Net Pay
    Cr. 1010 Bank Account    = Net Pay
    Marks all payslips as 'paid'.
    """
    await _require_tenant_run(db, run_id, ctx.tenant.id)
    try:
        entry = await PayrollService.post_disbursement_journal(
            session=db,
            run_id=run_id,
            bank_account_code=bank_account_code,
            payout_utr=payout_utr,
            disbursement_date=disbursement_date,
            created_by_user_id=ctx.user.id
        )
        await db.commit()
        # Fetch updated run
        run_stmt = select(PayrollRun).where(and_(PayrollRun.id == run_id, PayrollRun.tenant_id == ctx.tenant.id))
        updated_run = (await db.execute(run_stmt)).scalar_one()
        return {
            "status": updated_run.status,
            "message": "Salary disbursement voucher posted successfully.",
            "disbursement_journal_id": entry.id,
            "entry_number": entry.entry_number,
            "entry_date": entry.entry_date
        }
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


# ============================================================================
# 3. PAYSLIPS & TAX DECLARATIONS
# ============================================================================

@router.get("/my-payslips", response_model=List[PayslipResponse])
async def get_my_payslips(
    limit: int = 100,
    offset: int = 0,
    current_user: User = Depends(get_current_user),
    tenant: Tenant = Depends(get_current_tenant),
    db: AsyncSession = Depends(get_db)
):
    """
    Self-service endpoint: Retrieve all historical payslips for the authenticated employee.
    """
    emp_stmt = select(Employee).where(
        and_(
            Employee.email == current_user.email.lower(),
            Employee.tenant_id == tenant.id
        )
    )
    emp = (await db.execute(emp_stmt)).scalar_one_or_none()
    if not emp:
        return []

    stmt = select(Payslip).options(
        selectinload(Payslip.payroll_run)
    ).where(
        and_(
            Payslip.employee_id == emp.id,
            Payslip.tenant_id == tenant.id
        )
    ).order_by(Payslip.created_at.desc()).limit(min(max(limit, 1), 500)).offset(max(offset, 0))
    slips = (await db.execute(stmt)).scalars().all()
    results = []
    for s in slips:
        item = PayslipResponse.model_validate(s)
        item.employee_name = f"{emp.first_name} {emp.last_name}"
        item.employee_code = emp.employee_code
        if s.payroll_run:
            item.fiscal_year = s.payroll_run.fiscal_year
            item.month = s.payroll_run.month
            item.year = s.payroll_run.year
        results.append(item)
    return results


@router.get("/runs/{run_id}/payslips", response_model=List[PayslipResponse])
async def list_payslips_for_run(
    run_id: uuid.UUID,
    limit: int = 200,
    offset: int = 0,
    ctx: IAMContext = Depends(require_ca_or_owner),
    db: AsyncSession = Depends(get_db)
):
    """Retrieve all itemized payslips for a specific payroll run."""
    stmt = select(Payslip).options(
        selectinload(Payslip.employee),
        selectinload(Payslip.payroll_run)
    ).where(
        and_(
            Payslip.payroll_run_id == run_id,
            Payslip.tenant_id == ctx.tenant.id
        )
    ).order_by(Payslip.payslip_number.asc()).limit(min(max(limit, 1), 500)).offset(max(offset, 0))
    slips = (await db.execute(stmt)).scalars().all()
    results = []
    for s in slips:
        item = PayslipResponse.model_validate(s)
        if s.employee:
            item.employee_name = f"{s.employee.first_name} {s.employee.last_name}"
            item.employee_code = s.employee.employee_code
        if s.payroll_run:
            item.fiscal_year = s.payroll_run.fiscal_year
            item.month = s.payroll_run.month
            item.year = s.payroll_run.year
        results.append(item)
    return results


@router.get("/payslips/{payslip_id}", response_model=PayslipResponse)
async def get_payslip(
    payslip_id: uuid.UUID,
    ctx: IAMContext = Depends(require_any_employee),
    db: AsyncSession = Depends(get_db)
):
    """Retrieve individual payslip details (employees can only view their own payslip)."""
    stmt = select(Payslip).options(
        selectinload(Payslip.employee),
        selectinload(Payslip.payroll_run)
    ).where(
        and_(
            Payslip.id == payslip_id,
            Payslip.tenant_id == ctx.tenant.id
        )
    )
    payslip = (await db.execute(stmt)).scalar_one_or_none()
    if not payslip:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payslip not found.")
    if ctx.role == "employee":
        emp_email = (payslip.employee.email or "").lower() if payslip.employee else ""
        if emp_email != (ctx.user.email or "").lower():
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden: Employees can only view their own payslips.")
    item = PayslipResponse.model_validate(payslip)
    if payslip.employee:
        item.employee_name = f"{payslip.employee.first_name} {payslip.employee.last_name}"
        item.employee_code = payslip.employee.employee_code
    if payslip.payroll_run:
        item.fiscal_year = payslip.payroll_run.fiscal_year
        item.month = payslip.payroll_run.month
        item.year = payslip.payroll_run.year
    return item


@router.post("/tax-declarations", response_model=EmployeeTaxDeclarationResponse, status_code=status.HTTP_201_CREATED)
async def submit_tax_declaration(
    payload: EmployeeTaxDeclarationCreate,
    ctx: IAMContext = Depends(require_owner),
    db: AsyncSession = Depends(get_db)
):
    """Submit Chapter VI-A investment declarations for an employee."""
    emp_stmt = select(Employee).where(
        and_(
            Employee.id == payload.employee_id,
            Employee.tenant_id == ctx.tenant.id
        )
    )
    emp = (await db.execute(emp_stmt)).scalar_one_or_none()
    if not emp:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Employee not found.")

    # Check existing declaration for FY
    existing_stmt = select(EmployeeTaxDeclaration).where(
        and_(
            EmployeeTaxDeclaration.employee_id == payload.employee_id,
            EmployeeTaxDeclaration.fiscal_year == payload.fiscal_year
        )
    )
    decl = (await db.execute(existing_stmt)).scalar_one_or_none()

    if not decl:
        decl = EmployeeTaxDeclaration(
            id=uuid.uuid4(),
            tenant_id=ctx.tenant.id,
            employee_id=payload.employee_id,
            fiscal_year=payload.fiscal_year
        )
        db.add(decl)

    decl.regime = payload.regime
    decl.sec_80c_lic = payload.sec_80c_lic
    decl.sec_80c_ppf = payload.sec_80c_ppf
    decl.sec_80c_elss = payload.sec_80c_elss
    decl.sec_80c_home_loan_principal = payload.sec_80c_home_loan_principal
    decl.sec_80c_tuition_fees = payload.sec_80c_tuition_fees
    decl.sec_80c_total_claimed = (
        payload.sec_80c_lic + payload.sec_80c_ppf + payload.sec_80c_elss +
        payload.sec_80c_home_loan_principal + payload.sec_80c_tuition_fees
    )
    decl.sec_80c_total_verified = decl.sec_80c_total_claimed # Auto-verified for standard declarations
    decl.sec_80d_self_family = payload.sec_80d_self_family
    decl.sec_80d_parents = payload.sec_80d_parents
    decl.sec_24b_home_loan_interest = payload.sec_24b_home_loan_interest
    decl.lender_pan = payload.lender_pan
    decl.annual_rent_paid = payload.annual_rent_paid
    decl.landlord_pan = payload.landlord_pan
    decl.rental_address = payload.rental_address
    decl.is_metro_city = payload.is_metro_city
    decl.verification_status = "verified"
    decl.verified_by = ctx.user.id
    decl.verified_at = datetime.utcnow()

    await db.commit()
    return decl


# ============================================================================
# 4. STATUTORY EXPORTERS & FORM 16 SUITE
# ============================================================================

@router.get("/runs/{run_id}/export/epfo-ecr")
async def export_epfo_ecr(
    run_id: uuid.UUID,
    ctx: IAMContext = Depends(require_ca_or_owner),
    db: AsyncSession = Depends(get_db)
):
    """
    Exports official EPFO Electronic Challan cum Return (ECR 2.0) text file
    with #~# delimiters for direct upload to EPFO Unified Portal.
    """
    stmt = select(PayrollRun).where(
        and_(PayrollRun.id == run_id, PayrollRun.tenant_id == ctx.tenant.id)
    )
    run = (await db.execute(stmt)).scalar_one_or_none()
    if not run:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payroll run not found.")

    txt_content = await PayrollService.generate_epfo_ecr_txt(db, run_id)
    filename = f"ECR_{run.run_number}_{run.month:02d}_{run.year}.txt"
    return Response(
        content=txt_content,
        media_type="text/plain",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'}
    )


@router.get("/runs/{run_id}/export/esic")
async def export_esic_return(
    run_id: uuid.UUID,
    ctx: IAMContext = Depends(require_ca_or_owner),
    db: AsyncSession = Depends(get_db)
):
    """
    Exports official ESIC Monthly Return upload CSV formatted for ESIC IP Portal.
    """
    stmt = select(PayrollRun).where(
        and_(PayrollRun.id == run_id, PayrollRun.tenant_id == ctx.tenant.id)
    )
    run = (await db.execute(stmt)).scalar_one_or_none()
    if not run:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payroll run not found.")

    csv_content = await PayrollService.generate_esic_return_csv(db, run_id)
    filename = f"ESIC_{run.run_number}_{run.month:02d}_{run.year}.csv"
    return Response(
        content=csv_content,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'}
    )


@router.get("/runs/{run_id}/export/pt")
async def export_pt_return(
    run_id: uuid.UUID,
    ctx: IAMContext = Depends(require_ca_or_owner),
    db: AsyncSession = Depends(get_db)
):
    """
    Exports State-Wise Professional Tax (PT) Monthly Return summary CSV file.
    """
    stmt = select(PayrollRun).where(
        and_(PayrollRun.id == run_id, PayrollRun.tenant_id == ctx.tenant.id)
    )
    run = (await db.execute(stmt)).scalar_one_or_none()
    if not run:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payroll run not found.")

    csv_content = await PayrollService.generate_pt_return_csv(db, run_id)
    filename = f"PT_Return_{run.run_number}_{run.month:02d}_{run.year}.csv"
    return Response(
        content=csv_content,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'}
    )


@router.get("/employees/{employee_id}/form-16", response_model=Form16Response)
async def get_form_16(
    employee_id: uuid.UUID,
    fiscal_year: Optional[str] = Query(None, alias="financial_year"),
    ctx: IAMContext = Depends(require_ca_or_owner),
    db: AsyncSession = Depends(get_db)
):
    """
    Calculates annual Form 16 Part A and Part B salary and TDS breakdown under Section 203 of Income-tax Act, 1961.
    """
    emp_stmt = select(Employee).where(
        and_(Employee.id == employee_id, Employee.tenant_id == ctx.tenant.id)
    )
    emp = (await db.execute(emp_stmt)).scalar_one_or_none()
    if not emp:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Employee not found.")

    try:
        data = await PayrollService.calculate_form_16(db, employee_id, fiscal_year)
        return data
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/employees/{employee_id}/form-16/pdf")
async def download_form_16_pdf(
    employee_id: uuid.UUID,
    fiscal_year: Optional[str] = Query(None, alias="financial_year"),
    current_user: User = Depends(get_current_user),
    tenant: Tenant = Depends(get_current_tenant),
    db: AsyncSession = Depends(get_db)
):
    """
    Generates and downloads certified Form 16 Part A and Part B PDF certificate.
    Permits Company Owner, CA Auditor, or the target Employee themselves.
    """
    emp_stmt = select(Employee).where(
        and_(Employee.id == employee_id, Employee.tenant_id == tenant.id)
    )
    emp = (await db.execute(emp_stmt)).scalar_one_or_none()
    if not emp:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Employee not found.")

    is_self = bool(emp.email and current_user.email and emp.email.lower() == current_user.email.lower())
    tu_stmt = select(TenantUser).where(
        and_(
            TenantUser.tenant_id == tenant.id,
            TenantUser.user_id == current_user.id
        )
    )
    tu = (await db.execute(tu_stmt)).scalar_one_or_none()
    user_role = (tu.role or "employee").lower() if tu else "employee"
    is_mgmt = user_role in ("company_owner", "owner", "ca_auditor", "auditor_ca", "admin", "super_admin")

    if not (is_self or is_mgmt):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access restricted: You may only download your own Form 16 certificate."
        )

    try:
        pdf_bytes = await PayrollService.generate_form_16_pdf_for_employee(db, employee_id, fiscal_year)
        fy_clean = (fiscal_year or "2026-27").replace("/", "-")
        filename = f"Form16_{emp.employee_code}_{fy_clean}.pdf"
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'}
        )
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


# ============================================================================
# 8. CONTRACTORS & FREELANCERS (PHASE 3 / SECTION 194C & 194J)
# ============================================================================

@router.post("/contractors", response_model=ContractorResponse, status_code=status.HTTP_201_CREATED)
async def create_contractor(
    payload: ContractorCreate,
    ctx: IAMContext = Depends(require_owner),
    db: AsyncSession = Depends(get_db)
):
    """Onboard a new contractor or professional freelancer."""
    try:
        return await PayrollService.onboard_contractor(db, ctx.tenant.id, payload)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/contractors", response_model=List[ContractorResponse])
async def list_contractors(
    limit: int = 100,
    offset: int = 0,
    ctx: IAMContext = Depends(require_ca_or_owner),
    db: AsyncSession = Depends(get_db)
):
    """List all contractors and professional freelancers for the active tenant."""
    items = await PayrollService.get_contractors(db, ctx.tenant.id)
    safe_off = max(offset, 0)
    safe_lim = min(max(limit, 1), 500)
    return items[safe_off:safe_off + safe_lim]


@router.get("/contractors/{contractor_id}", response_model=ContractorResponse)
async def get_contractor(
    contractor_id: uuid.UUID,
    ctx: IAMContext = Depends(require_ca_or_owner),
    db: AsyncSession = Depends(get_db)
):
    """Retrieve contractor details."""
    contractor = await PayrollService.get_contractor(db, ctx.tenant.id, contractor_id)
    if not contractor:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Contractor not found.")
    return contractor


@router.put("/contractors/{contractor_id}", response_model=ContractorResponse, dependencies=[Depends(require_owner)])
async def update_contractor(
    contractor_id: uuid.UUID,
    payload: ContractorUpdate,
    ctx: IAMContext = Depends(require_owner),
    db: AsyncSession = Depends(get_db)
):
    """Update contractor details (PAN, TDS section/rate, bank account, status)."""
    contractor = await PayrollService.get_contractor(db, ctx.tenant.id, contractor_id)
    if not contractor:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Contractor not found.")
    update_data = payload.model_dump(exclude_unset=True)
    for k, v in update_data.items():
        if k in ("pan_number", "gstin", "bank_ifsc_code") and isinstance(v, str):
            v = v.strip().upper()
        setattr(contractor, k, v)
    await db.commit()
    await db.refresh(contractor)
    return contractor


@router.post("/contractor-payments", response_model=ContractorPaymentResponse, status_code=status.HTTP_201_CREATED)
async def create_contractor_payment(
    payload: ContractorPaymentCreate,
    ctx: IAMContext = Depends(require_owner),
    db: AsyncSession = Depends(get_db)
):
    """Record an invoice or retainer claim for a contractor with auto-calculated TDS."""
    try:
        payment = await PayrollService.create_contractor_payment(db, ctx.tenant.id, payload)
        contractor = await PayrollService.get_contractor(db, ctx.tenant.id, payment.contractor_id)
        res = ContractorPaymentResponse.model_validate(payment)
        if contractor:
            res.contractor_name = contractor.name
            res.contractor_pan = contractor.pan_number
            res.contractor_code = contractor.contractor_code
        return res
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/contractor-payments/quick-pay", response_model=ContractorPaymentResponse, status_code=status.HTTP_201_CREATED)
async def quick_pay_contractor(
    payload: QuickContractorPaymentRequest,
    ctx: IAMContext = Depends(require_owner),
    db: AsyncSession = Depends(get_db)
):
    """
    ⚡ Frictionless 1-Click Quick-Pay for Freelancers and Contractors.
    Auto-onboards contractor if not found, computes statutory TDS (194J/194C/0%),
    and creates accrual + bank disbursement GL vouchers in one operation.
    """
    try:
        payment = await PayrollService.quick_pay_contractor(db, ctx.tenant.id, payload, ctx.user.id)
        contractor = await PayrollService.get_contractor(db, ctx.tenant.id, payment.contractor_id)
        res = ContractorPaymentResponse.model_validate(payment)
        if contractor:
            res.contractor_name = contractor.name
            res.contractor_pan = contractor.pan_number
            res.contractor_code = contractor.contractor_code
        return res
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/yearbook-summary")
async def get_yearbook_compensation_summary(
    fiscal_year: Optional[str] = None,
    ctx: IAMContext = Depends(require_ca_or_owner),
    db: AsyncSession = Depends(get_db)
):
    """
    Retrieves full aggregated Year Book compensation summary (Salaries & Freelancers).
    """
    try:
        return await PayrollService.get_yearbook_compensation_summary(db, ctx.tenant.id, fiscal_year)
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/contractor-payments", response_model=List[ContractorPaymentResponse])
async def list_contractor_payments(
    contractor_id: Optional[uuid.UUID] = None,
    limit: int = 100,
    offset: int = 0,
    ctx: IAMContext = Depends(require_ca_or_owner),
    db: AsyncSession = Depends(get_db)
):
    """List contractor payment records with TDS breakdowns."""
    payments = await PayrollService.get_contractor_payments(db, ctx.tenant.id, contractor_id)
    safe_off = max(offset, 0)
    safe_lim = min(max(limit, 1), 500)
    payments = payments[safe_off:safe_off + safe_lim]
    results = []
    for p in payments:
        res = ContractorPaymentResponse.model_validate(p)
        if p.contractor:
            res.contractor_name = p.contractor.name
            res.contractor_pan = p.contractor.pan_number
            res.contractor_code = p.contractor.contractor_code
        results.append(res)
    return results


@router.post("/contractor-payments/{payment_id}/accrue", response_model=ContractorPaymentResponse)
async def accrue_contractor_payment(
    payment_id: uuid.UUID,
    ctx: IAMContext = Depends(require_owner),
    db: AsyncSession = Depends(get_db)
):
    """Leg 1: Post contractor invoice accrual to General Ledger."""
    try:
        payment = await PayrollService.accrue_contractor_payment(db, ctx.tenant.id, payment_id, ctx.user.id)
        contractor = await PayrollService.get_contractor(db, ctx.tenant.id, payment.contractor_id)
        res = ContractorPaymentResponse.model_validate(payment)
        if contractor:
            res.contractor_name = contractor.name
            res.contractor_pan = contractor.pan_number
            res.contractor_code = contractor.contractor_code
        return res
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/contractor-payments/{payment_id}/disburse", response_model=ContractorPaymentResponse)
async def disburse_contractor_payment(
    payment_id: uuid.UUID,
    utr: Optional[str] = Query(None),
    ctx: IAMContext = Depends(require_owner),
    db: AsyncSession = Depends(get_db)
):
    """Leg 2: Post contractor payment disbursement from bank account to General Ledger."""
    try:
        payment = await PayrollService.disburse_contractor_payment(db, ctx.tenant.id, payment_id, ctx.user.id, utr)
        contractor = await PayrollService.get_contractor(db, ctx.tenant.id, payment.contractor_id)
        res = ContractorPaymentResponse.model_validate(payment)
        if contractor:
            res.contractor_name = contractor.name
            res.contractor_pan = contractor.pan_number
            res.contractor_code = contractor.contractor_code
        return res
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/contractor-payments/{payment_id}/strike-off", response_model=ContractorPaymentStrikeOffResponse)
async def strike_off_contractor_payment(
    payment_id: uuid.UUID,
    payload: ContractorPaymentStrikeOffRequest,
    ctx: IAMContext = Depends(require_owner),
    db: AsyncSession = Depends(get_db)
):
    """
    Statutory Strike-Off / Cancellation of Contractor / Freelancer Payment:
    1. Voids payment status as 'struck_off' with statutory audit note.
    2. Posts offsetting Contra Reversal JV for disbursement if disbursed.
    3. Posts offsetting Contra Reversal JV for accrual if accrued.
    4. Cancels associated TDS deduction records.
    5. Preserves zero ledger balance drift (Dr == Cr).
    """
    try:
        return await PayrollService.strike_off_contractor_payment(
            db, ctx.tenant.id, payment_id, payload.reason, ctx.user.id
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/contractors/{contractor_id}/form-16a", response_model=Form16AResponse)
async def get_form_16a(
    contractor_id: uuid.UUID,
    fiscal_year: Optional[str] = Query(None, alias="financial_year"),
    ctx: IAMContext = Depends(require_ca_or_owner),
    db: AsyncSession = Depends(get_db)
):
    """Calculates Form 16A quarterly / annual TDS withholding summary for a contractor."""
    try:
        return await PayrollService.calculate_form_16a(db, contractor_id, fiscal_year)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/contractors/{contractor_id}/form-16a/pdf")
async def download_form_16a_pdf(
    contractor_id: uuid.UUID,
    fiscal_year: Optional[str] = Query(None, alias="financial_year"),
    ctx: IAMContext = Depends(require_ca_or_owner),
    db: AsyncSession = Depends(get_db)
):
    """Generates and downloads certified Form 16A TDS certificate PDF under Section 203."""
    contractor = await PayrollService.get_contractor(db, ctx.tenant.id, contractor_id)
    if not contractor:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Contractor not found.")

    try:
        pdf_bytes = await PayrollService.generate_form_16a_pdf_for_contractor(db, contractor_id, fiscal_year)
        fy_clean = (fiscal_year or "2026-27").replace("/", "-")
        filename = f"Form16A_{contractor.contractor_code}_{fy_clean}.pdf"
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'}
        )
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/runs/{run_id}/export/bank-cms")
async def export_payroll_bank_cms(
    run_id: uuid.UUID,
    bank_format: str = Query("hdfc_enet", pattern="^(hdfc_enet|icici_cms|sbi_cmp)$", description="Target bank bulk upload format"),
    debit_account: Optional[str] = Query(None, description="Optional corporate debit account number"),
    ctx: IAMContext = Depends(require_ca_or_owner),
    db: AsyncSession = Depends(get_db)
):
    """
    Exports official corporate netbanking bulk payout CSV (HDFC ENet, ICICI CMS, SBI CMP)
    for a completed salaried payroll run.
    """
    await _require_tenant_run(db, run_id, ctx.tenant.id)
    try:
        csv_content = await PayrollService.generate_payroll_bank_cms_csv(
            session=db,
            run_id=run_id,
            bank_format=bank_format,
            debit_account=debit_account
        )
        filename = f"{bank_format}_payroll_run_{str(run_id)[:8]}.csv"
        return Response(
            content=csv_content,
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'}
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Bank CMS export failed: {str(e)}")


@router.get("/contractor-payments/export/bank-cms")
async def export_contractor_bank_cms(
    bank_format: str = Query("hdfc_enet", pattern="^(hdfc_enet|icici_cms|sbi_cmp)$", description="Target bank bulk upload format"),
    payment_ids: Optional[str] = Query(None, description="Comma-separated payment UUIDs (optional; defaults to all pending/accrued)"),
    debit_account: Optional[str] = Query(None, description="Optional corporate debit account number"),
    ctx: IAMContext = Depends(require_ca_or_owner),
    db: AsyncSession = Depends(get_db)
):
    """
    Exports official corporate netbanking bulk payout CSV (HDFC ENet, ICICI CMS, SBI CMP)
    for contractor and freelancer invoice claims.
    """
    try:
        parsed_ids = None
        if payment_ids:
            parsed_ids = [uuid.UUID(pid.strip()) for pid in payment_ids.split(",") if pid.strip()]

        csv_content = await PayrollService.generate_contractor_bank_cms_csv(
            session=db,
            tenant_id=ctx.tenant.id,
            payment_ids=parsed_ids,
            bank_format=bank_format,
            debit_account=debit_account
        )
        filename = f"{bank_format}_contractor_payouts_{datetime.utcnow().strftime('%Y%m%d')}.csv"
        return Response(
            content=csv_content,
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'}
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Contractor Bank CMS export failed: {str(e)}")





# ============================================================================
# 6. FEAT-003: INLINE LOP/BONUS, MAKER-CHECKER, ESS, ONBOARDING & WEBHOOKS
# ============================================================================

@router.patch("/runs/{run_id}/payslips/{payslip_id}", response_model=PayslipResponse, dependencies=[Depends(require_payroll_maker)])
async def adjust_payslip_inputs(
    run_id: uuid.UUID,
    payslip_id: uuid.UUID,
    payload: PayslipAdjustmentRequest,
    ctx: IAMContext = Depends(require_payroll_maker),
    db: AsyncSession = Depends(get_db)
):
    """Maker endpoint: adjust LOP days, bonus, reimbursement, or F&F flag and recalculate."""
    run = (await db.execute(
        select(PayrollRun).where(and_(PayrollRun.id == run_id, PayrollRun.tenant_id == ctx.tenant.id))
    )).scalar_one_or_none()
    if not run:
        raise HTTPException(status_code=404, detail="Payroll run not found.")
    if run.status not in ("draft", "calculated"):
        raise HTTPException(status_code=400, detail=f"Cannot edit payslips when run status is '{run.status}'.")

    slip = (await db.execute(
        select(Payslip).options(selectinload(Payslip.employee).selectinload(Employee.salary_structures))
        .where(and_(Payslip.id == payslip_id, Payslip.payroll_run_id == run_id, Payslip.tenant_id == ctx.tenant.id))
    )).scalar_one_or_none()
    if not slip or not slip.employee:
        raise HTTPException(status_code=404, detail="Payslip not found.")

    structure = slip.employee.active_salary_structure
    if not structure:
        raise HTTPException(status_code=400, detail="Employee has no active salary structure.")

    lop = payload.loss_of_pay_days if payload.loss_of_pay_days is not None else Decimal(str(slip.loss_of_pay_days or 0))
    total_days = int(slip.total_days or 30)
    if lop > Decimal(str(total_days)):
        raise HTTPException(status_code=400, detail="LOP days cannot exceed total days in month.")
    paid_days = Decimal(str(total_days)) - lop
    bonus = payload.bonus_or_arrears if payload.bonus_or_arrears is not None else Decimal(str(slip.bonus_or_arrears or 0))
    reimb = payload.reimbursement_amount if payload.reimbursement_amount is not None else Decimal(str(getattr(slip, "reimbursement_amount", 0) or 0))
    is_fnf = payload.is_final_settlement if payload.is_final_settlement is not None else bool(getattr(slip, "is_final_settlement", False))

    tax_dec = (await db.execute(
        select(EmployeeTaxDeclaration).where(
            and_(
                EmployeeTaxDeclaration.employee_id == slip.employee_id,
                EmployeeTaxDeclaration.tenant_id == ctx.tenant.id,
                EmployeeTaxDeclaration.fiscal_year == run.fiscal_year,
            )
        ).order_by(EmployeeTaxDeclaration.created_at.desc())
    )).scalars().first()

    calc = PayrollService.calculate_employee_payslip(
        employee=slip.employee,
        structure=structure,
        total_days=total_days,
        paid_days=paid_days,
        loss_of_pay_days=lop,
        month=run.month,
        year=run.year,
        tax_declaration=tax_dec,
        bonus_or_arrears=bonus,
        reimbursement_amount=reimb,
        is_final_settlement=is_fnf,
    )
    for k, v in calc.items():
        if hasattr(slip, k):
            setattr(slip, k, v)
    await db.flush()

    all_slips = (await db.execute(select(Payslip).where(Payslip.payroll_run_id == run_id))).scalars().all()
    run.total_employees = len(all_slips)
    run.total_gross_pay = sum(s.gross_earnings for s in all_slips)
    run.total_deductions = sum(s.total_deductions for s in all_slips)
    run.total_net_pay = sum(s.net_salary for s in all_slips)
    run.total_employer_pf = sum(s.employer_pf + s.employer_eps + s.employer_edli for s in all_slips)
    run.total_employer_esi = sum(s.employer_esi for s in all_slips)
    run.total_tds_192 = sum(s.tds_deducted for s in all_slips)
    run.total_pt = sum(s.professional_tax for s in all_slips)
    await db.commit()
    await db.refresh(slip)

    resp = PayslipResponse.model_validate(slip)
    resp.employee_name = f"{slip.employee.first_name} {slip.employee.last_name}"
    resp.employee_code = slip.employee.employee_code
    resp.fiscal_year = run.fiscal_year
    resp.month = run.month
    resp.year = run.year
    return resp


@router.post("/runs/{run_id}/submit-approval", response_model=PayrollRunResponse, dependencies=[Depends(require_payroll_maker)])
async def submit_payroll_for_approval(
    run_id: uuid.UUID,
    ctx: IAMContext = Depends(require_payroll_maker),
    db: AsyncSession = Depends(get_db)
):
    """Maker submits a calculated payroll run to Owner/Director for approval."""
    run = (await db.execute(
        select(PayrollRun).where(and_(PayrollRun.id == run_id, PayrollRun.tenant_id == ctx.tenant.id))
    )).scalar_one_or_none()
    if not run:
        raise HTTPException(status_code=404, detail="Payroll run not found.")
    if run.status not in ("calculated", "draft"):
        raise HTTPException(status_code=400, detail=f"Only draft/calculated runs can be submitted (current: '{run.status}').")
    run.status = "pending_approval"
    run.approval_submitted_by = ctx.user.id
    run.approval_submitted_at = datetime.now(timezone.utc)
    run.rejection_reason = None
    await db.commit()
    await db.refresh(run)
    return run


@router.post("/runs/{run_id}/approve", response_model=PayrollRunResponse, dependencies=[Depends(require_owner)])
async def approve_payroll_run(
    run_id: uuid.UUID,
    ctx: IAMContext = Depends(require_owner),
    db: AsyncSession = Depends(get_db)
):
    """Checker (Owner/Director) approves a pending payroll run."""
    run = (await db.execute(
        select(PayrollRun).where(and_(PayrollRun.id == run_id, PayrollRun.tenant_id == ctx.tenant.id))
    )).scalar_one_or_none()
    if not run:
        raise HTTPException(status_code=404, detail="Payroll run not found.")
    if run.status != "pending_approval":
        raise HTTPException(status_code=400, detail=f"Only runs in 'pending_approval' can be approved (current: '{run.status}').")
    run.status = "approved"
    run.approved_by = ctx.user.id
    run.approved_at = datetime.now(timezone.utc)
    run.rejection_reason = None
    await db.commit()
    await db.refresh(run)
    return run


@router.post("/runs/{run_id}/reject", response_model=PayrollRunResponse, dependencies=[Depends(require_owner)])
async def reject_payroll_run(
    run_id: uuid.UUID,
    payload: PayrollRejectRequest,
    ctx: IAMContext = Depends(require_owner),
    db: AsyncSession = Depends(get_db)
):
    """Checker (Owner/Director) rejects a pending payroll run back to 'calculated' with a reason."""
    run = (await db.execute(
        select(PayrollRun).where(and_(PayrollRun.id == run_id, PayrollRun.tenant_id == ctx.tenant.id))
    )).scalar_one_or_none()
    if not run:
        raise HTTPException(status_code=404, detail="Payroll run not found.")
    if run.status != "pending_approval":
        raise HTTPException(status_code=400, detail="Only runs in 'pending_approval' can be rejected.")
    run.status = "calculated"
    run.rejection_reason = payload.reason
    await db.commit()
    await db.refresh(run)
    return run


@router.post("/employees/invite", status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_payroll_maker)])
async def invite_employee_self_onboarding(
    payload: EmployeeInviteRequest,
    ctx: IAMContext = Depends(require_payroll_maker),
    db: AsyncSession = Depends(get_db)
):
    """Creates a single-use, 7-day onboarding invitation token for an employee."""
    token = secrets.token_urlsafe(32)
    expires_at = datetime.now(timezone.utc) + timedelta(days=7)
    inv = TenantInvitation(
        tenant_id=ctx.tenant.id,
        email=payload.email.strip().lower(),
        role="employee",
        token=token,
        invited_by=ctx.user.id,
        expires_at=expires_at,
        is_accepted=False,
    )
    db.add(inv)
    # Store onboarding defaults in tenant statutory_profile metadata keyed by token hash
    profile = dict(ctx.tenant.statutory_profile or {})
    pending = dict(profile.get("pending_employee_invites", {}))
    pending[token[:16]] = {
        "first_name": payload.first_name or "",
        "last_name": payload.last_name or "",
        "designation": payload.designation,
        "department": payload.department,
        "annual_ctc": str(payload.annual_ctc),
        "employment_type": payload.employment_type,
    }
    profile["pending_employee_invites"] = pending
    ctx.tenant.statutory_profile = profile
    await db.commit()
    return {
        "invitation_id": str(inv.id),
        "email": inv.email,
        "token": token,
        "onboarding_path": f"/onboarding/employee/{token}",
        "expires_at": expires_at.isoformat(),
    }


@router.get("/onboarding/{token}")
async def get_employee_onboarding_invite(token: str, db: AsyncSession = Depends(get_db)):
    """Public token-gated endpoint: validates an employee self-onboarding token."""
    inv = (await db.execute(select(TenantInvitation).where(TenantInvitation.token == token))).scalar_one_or_none()
    if not inv or inv.is_accepted:
        raise HTTPException(status_code=404, detail="Invitation not found or already used.")
    if inv.expires_at.replace(tzinfo=timezone.utc) < datetime.now(timezone.utc):
        raise HTTPException(status_code=410, detail="Invitation token has expired.")

    tenant = (await db.execute(select(Tenant).where(Tenant.id == inv.tenant_id))).scalar_one_or_none()
    meta = ((tenant.statutory_profile or {}).get("pending_employee_invites") or {}).get(token[:16], {}) if tenant else {}
    return {
        "email": inv.email,
        "company_name": tenant.legal_name if tenant else "",
        "first_name": meta.get("first_name", ""),
        "last_name": meta.get("last_name", ""),
        "designation": meta.get("designation", "Associate"),
        "expires_at": inv.expires_at.isoformat(),
    }


@router.post("/onboarding/{token}/complete", status_code=status.HTTP_201_CREATED)
async def complete_employee_onboarding(
    token: str,
    payload: EmployeeOnboardingCompleteRequest,
    db: AsyncSession = Depends(get_db)
):
    """Public token-gated endpoint: completes employee self-onboarding & creates Employee + ESS User."""
    inv = (await db.execute(select(TenantInvitation).where(TenantInvitation.token == token))).scalar_one_or_none()
    if not inv or inv.is_accepted:
        raise HTTPException(status_code=404, detail="Invitation not found or already used.")
    if inv.expires_at.replace(tzinfo=timezone.utc) < datetime.now(timezone.utc):
        raise HTTPException(status_code=410, detail="Invitation token has expired.")

    tenant = (await db.execute(select(Tenant).where(Tenant.id == inv.tenant_id))).scalar_one_or_none()
    if not tenant:
        raise HTTPException(status_code=404, detail="Target organization not found.")

    user = (await db.execute(select(User).where(User.email == inv.email.lower()))).scalar_one_or_none()
    if not user:
        if not payload.password:
            raise HTTPException(status_code=400, detail="Password (min 8 chars) is required for new user onboarding.")
        user = User(
            email=inv.email.lower(),
            password_hash=get_password_hash(payload.password),
            first_name=payload.first_name,
            last_name=payload.last_name,
            phone=payload.phone,
            is_active=True,
            is_super_admin=False,
        )
        db.add(user)
        await db.flush()

    await set_postgres_session_context(db, tenant.id, user.id, "employee")

    existing_tu = (await db.execute(
        select(TenantUser).where(and_(TenantUser.tenant_id == tenant.id, TenantUser.user_id == user.id))
    )).scalar_one_or_none()
    if not existing_tu:
        db.add(TenantUser(tenant_id=tenant.id, user_id=user.id, role="employee", is_primary=True, is_active=True))

    meta = ((tenant.statutory_profile or {}).get("pending_employee_invites") or {}).get(token[:16], {})
    emp_code = f"EMP-{uuid.uuid4().hex[:6].upper()}"
    emp = Employee(
        tenant_id=tenant.id,
        employee_code=emp_code,
        first_name=payload.first_name,
        last_name=payload.last_name,
        email=inv.email.lower(),
        phone=payload.phone,
        date_of_birth=payload.date_of_birth,
        date_of_joining=date.today(),
        designation=meta.get("designation", "Associate"),
        department=meta.get("department"),
        pan_number=payload.pan_number.upper(),
        bank_name=payload.bank_name,
        bank_account_number=payload.bank_account_number,
        bank_ifsc_code=payload.bank_ifsc_code.upper(),
        tax_regime=payload.tax_regime,
        pt_state=payload.pt_state,
        uan_number=payload.uan_number,
        esic_number=payload.esic_number,
        aadhaar_ref_id=payload.aadhaar_ref_id,
        status="active",
    )
    db.add(emp)
    await db.flush()

    annual_ctc = Decimal(str(meta.get("annual_ctc", "600000.00")))
    monthly_gross = (annual_ctc / Decimal("12")).quantize(Decimal("0.01"))
    monthly_basic = (monthly_gross * Decimal("0.50")).quantize(Decimal("0.01"))
    monthly_hra = (monthly_gross * Decimal("0.20")).quantize(Decimal("0.01"))
    monthly_spec = monthly_gross - monthly_basic - monthly_hra
    db.add(SalaryStructure(
        tenant_id=tenant.id,
        employee_id=emp.id,
        effective_from=date.today(),
        annual_ctc=annual_ctc,
        monthly_basic=monthly_basic,
        monthly_hra=monthly_hra,
        monthly_special_allowance=monthly_spec,
        is_active=True,
    ))

    inv.is_accepted = True
    await db.commit()
    return {"status": "onboarded", "employee_id": str(emp.id), "employee_code": emp_code, "email": emp.email}


@router.get("/ess/me")
async def get_ess_profile(
    ctx: IAMContext = Depends(require_any_employee),
    db: AsyncSession = Depends(get_db)
):
    """ESS endpoint: returns the authenticated employee's profile, salary structure, and tax declarations."""
    emp = (await db.execute(
        select(Employee).options(
            selectinload(Employee.salary_structures),
            selectinload(Employee.tax_declarations),
        ).where(and_(Employee.email == ctx.user.email.lower(), Employee.tenant_id == ctx.tenant.id))
    )).scalar_one_or_none()
    if not emp:
        raise HTTPException(status_code=404, detail="No employee profile linked to your email in this organization.")
    return {
        "employee": EmployeeResponse.model_validate(emp),
        "tax_declarations": [EmployeeTaxDeclarationResponse.model_validate(d) for d in emp.tax_declarations],
    }


@router.put("/ess/me", response_model=EmployeeResponse, dependencies=[Depends(require_any_employee)])
async def update_ess_profile(
    payload: ESSProfileUpdateRequest,
    ctx: IAMContext = Depends(require_any_employee),
    db: AsyncSession = Depends(get_db)
):
    """ESS endpoint: employee updates own phone, bank details, or tax regime."""
    emp = (await db.execute(
        select(Employee).options(selectinload(Employee.salary_structures))
        .where(and_(Employee.email == ctx.user.email.lower(), Employee.tenant_id == ctx.tenant.id))
    )).scalar_one_or_none()
    if not emp:
        raise HTTPException(status_code=404, detail="No employee profile linked to your email.")
    for field in ("phone", "date_of_birth", "uan_number", "esic_number", "aadhaar_ref_id", "pt_state", "bank_name", "bank_account_number", "bank_ifsc_code", "tax_regime"):
        val = getattr(payload, field, None)
        if val is not None:
            setattr(emp, field, val.upper() if field == "bank_ifsc_code" else val)
    await db.commit()
    await db.refresh(emp)
    return emp


@router.post("/ess/tax-declarations", response_model=EmployeeTaxDeclarationResponse, status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_any_employee)])
async def submit_ess_tax_declaration(
    payload: EmployeeTaxDeclarationBase,
    ctx: IAMContext = Depends(require_any_employee),
    db: AsyncSession = Depends(get_db)
):
    """ESS endpoint: employee submits their own Chapter VI-A tax declaration."""
    emp = (await db.execute(
        select(Employee).where(and_(Employee.email == ctx.user.email.lower(), Employee.tenant_id == ctx.tenant.id))
    )).scalar_one_or_none()
    if not emp:
        raise HTTPException(status_code=404, detail="No employee profile linked to your email.")
    total_80c = min(
        payload.sec_80c_lic + payload.sec_80c_ppf + payload.sec_80c_elss + payload.sec_80c_home_loan_principal + payload.sec_80c_tuition_fees,
        Decimal("150000.00"),
    )
    existing_dec = (await db.execute(
        select(EmployeeTaxDeclaration).where(
            and_(
                EmployeeTaxDeclaration.tenant_id == ctx.tenant.id,
                EmployeeTaxDeclaration.employee_id == emp.id,
                EmployeeTaxDeclaration.fiscal_year == payload.fiscal_year,
            )
        ).order_by(EmployeeTaxDeclaration.created_at.desc())
    )).scalars().first()

    if existing_dec:
        existing_dec.regime = payload.regime
        existing_dec.sec_80c_lic = payload.sec_80c_lic
        existing_dec.sec_80c_ppf = payload.sec_80c_ppf
        existing_dec.sec_80c_elss = payload.sec_80c_elss
        existing_dec.sec_80c_home_loan_principal = payload.sec_80c_home_loan_principal
        existing_dec.sec_80c_tuition_fees = payload.sec_80c_tuition_fees
        existing_dec.sec_80c_total_claimed = total_80c
        existing_dec.sec_80d_self_family = payload.sec_80d_self_family
        existing_dec.sec_80d_parents = payload.sec_80d_parents
        existing_dec.sec_24b_home_loan_interest = payload.sec_24b_home_loan_interest
        existing_dec.lender_pan = payload.lender_pan
        existing_dec.annual_rent_paid = payload.annual_rent_paid
        existing_dec.landlord_pan = payload.landlord_pan
        existing_dec.rental_address = payload.rental_address
        existing_dec.is_metro_city = payload.is_metro_city
        existing_dec.verification_status = "submitted"
        dec = existing_dec
    else:
        dec = EmployeeTaxDeclaration(
            tenant_id=ctx.tenant.id,
            employee_id=emp.id,
            fiscal_year=payload.fiscal_year,
            regime=payload.regime,
            sec_80c_lic=payload.sec_80c_lic,
            sec_80c_ppf=payload.sec_80c_ppf,
            sec_80c_elss=payload.sec_80c_elss,
            sec_80c_home_loan_principal=payload.sec_80c_home_loan_principal,
            sec_80c_tuition_fees=payload.sec_80c_tuition_fees,
            sec_80c_total_claimed=total_80c,
            sec_80c_total_verified=Decimal("0.00"),
            sec_80d_self_family=payload.sec_80d_self_family,
            sec_80d_parents=payload.sec_80d_parents,
            sec_24b_home_loan_interest=payload.sec_24b_home_loan_interest,
            lender_pan=payload.lender_pan,
            annual_rent_paid=payload.annual_rent_paid,
            landlord_pan=payload.landlord_pan,
            rental_address=payload.rental_address,
            is_metro_city=payload.is_metro_city,
            verification_status="submitted",
        )
        db.add(dec)
    await db.commit()
    await db.refresh(dec)
    return dec


@router.post("/ess/tax-declarations/proofs", dependencies=[Depends(require_any_employee)])
async def upload_ess_tax_proof(
    fiscal_year: str = Query("2026-27"),
    file: UploadFile = File(...),
    ctx: IAMContext = Depends(require_any_employee),
    db: AsyncSession = Depends(get_db)
):
    """Uploads Chapter VI-A / HRA rent receipt proof to MinIO/vault for HR verification."""
    emp = (await db.execute(
        select(Employee).where(and_(Employee.email == ctx.user.email.lower(), Employee.tenant_id == ctx.tenant.id))
    )).scalar_one_or_none()
    if not emp:
        raise HTTPException(status_code=404, detail="No employee profile linked to your email.")
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded proof file is empty.")
    sm = StorageManager()
    sm.ensure_buckets_exist([settings.BUCKET_RECEIPTS])
    safe_name = (file.filename or "tax_proof.pdf").replace("/", "_")
    obj_name = f"{ctx.tenant.id}/payroll/tax-proofs/{emp.id}/{fiscal_year}/{uuid.uuid4().hex[:8]}_{safe_name}"
    sm.save_document(settings.BUCKET_RECEIPTS, obj_name, content, file.content_type or "application/pdf")
    return {"status": "uploaded", "vault_path": f"{settings.BUCKET_RECEIPTS}/{obj_name}", "size_bytes": len(content)}


@router.get("/tax-declarations", dependencies=[Depends(require_payroll_maker)])
async def list_tenant_tax_declarations(
    fiscal_year: Optional[str] = Query(None),
    ctx: IAMContext = Depends(require_payroll_maker),
    db: AsyncSession = Depends(get_db)
):
    """Lists all Chapter VI-A tax declarations for HR verification queue."""
    stmt = (
        select(EmployeeTaxDeclaration, Employee.first_name, Employee.last_name, Employee.employee_code)
        .join(Employee, EmployeeTaxDeclaration.employee_id == Employee.id)
        .where(EmployeeTaxDeclaration.tenant_id == ctx.tenant.id)
        .order_by(EmployeeTaxDeclaration.created_at.desc())
    )
    if fiscal_year:
        stmt = stmt.where(EmployeeTaxDeclaration.fiscal_year == fiscal_year)
    rows = (await db.execute(stmt)).all()
    return [
        {
            "id": str(d.id),
            "employee_id": str(d.employee_id),
            "employee_name": f"{fn} {ln}".strip(),
            "employee_code": code,
            "fiscal_year": d.fiscal_year,
            "regime": d.regime,
            "sec_80c_total_claimed": float(d.sec_80c_total_claimed or 0),
            "sec_80c_total_verified": float(d.sec_80c_total_verified or 0),
            "sec_80d_total": float((d.sec_80d_self_family or 0) + (d.sec_80d_parents or 0)),
            "annual_rent_paid": float(d.annual_rent_paid or 0),
            "verification_status": d.verification_status,
        }
        for d, fn, ln, code in rows
    ]


@router.patch("/employees/{employee_id}/tax-declarations/{decl_id}/verify", response_model=EmployeeTaxDeclarationResponse, dependencies=[Depends(require_payroll_maker)])
async def verify_employee_tax_declaration(
    employee_id: uuid.UUID,
    decl_id: uuid.UUID,
    verified_80c: Optional[Decimal] = Query(None, ge=0),
    verification_status: str = Query("verified", pattern="^(verified|rejected)$"),
    ctx: IAMContext = Depends(require_payroll_maker),
    db: AsyncSession = Depends(get_db)
):
    """HR/Finance verifies or rejects an employee's submitted Chapter VI-A tax declaration."""
    dec = (await db.execute(
        select(EmployeeTaxDeclaration).where(
            and_(
                EmployeeTaxDeclaration.id == decl_id,
                EmployeeTaxDeclaration.employee_id == employee_id,
                EmployeeTaxDeclaration.tenant_id == ctx.tenant.id,
            )
        )
    )).scalar_one_or_none()
    if not dec:
        raise HTTPException(status_code=404, detail="Tax declaration not found.")
    if verification_status == "verified":
        dec.sec_80c_total_verified = min(
            verified_80c if verified_80c is not None else Decimal(str(dec.sec_80c_total_claimed or 0)),
            Decimal("150000.00"),
        )
    else:
        dec.sec_80c_total_verified = Decimal("0.00")
    dec.verification_status = verification_status
    dec.verified_by = ctx.user.id
    dec.verified_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(dec)
    return dec


@router.get("/payslips/{payslip_id}/pdf")
async def download_payslip_pdf(
    payslip_id: uuid.UUID,
    ctx: IAMContext = Depends(require_any_employee),
    db: AsyncSession = Depends(get_db)
):
    """Generates and downloads an Indian statutory Payslip PDF (enforces employee ownership for employee role)."""
    slip = (await db.execute(
        select(Payslip)
        .options(selectinload(Payslip.employee), selectinload(Payslip.payroll_run))
        .where(and_(Payslip.id == payslip_id, Payslip.tenant_id == ctx.tenant.id))
    )).scalar_one_or_none()
    if not slip:
        raise HTTPException(status_code=404, detail="Payslip not found.")
    if ctx.role == "employee" and slip.employee.email.lower() != ctx.user.email.lower():
        raise HTTPException(status_code=403, detail="Access denied to another employee's payslip.")

    tenant = (await db.execute(select(Tenant).where(Tenant.id == ctx.tenant.id))).scalar_one_or_none()
    run = slip.payroll_run
    emp = slip.employee
    period_label = f"{run.month:02d}/{run.year}" if run else ""
    pdf_bytes = PDFService.generate_payslip_pdf({
        "company_name": tenant.legal_name if tenant else "b00k5 Financial OS",
        "company_pan": tenant.pan if tenant else "N/A",
        "company_tan": ((tenant.statutory_profile or {}).get("tan") or "N/A") if tenant else "N/A",
        "period_label": period_label,
        "payslip_number": slip.payslip_number,
        "employee_name": emp.full_name,
        "employee_code": emp.employee_code,
        "designation": emp.designation,
        "pan_number": emp.pan_number,
        "uan_number": emp.uan_number,
        "esic_number": emp.esic_number,
        "bank_name": emp.bank_name,
        "bank_account_number": emp.bank_account_number,
        "tax_regime": emp.tax_regime,
        "paid_days": float(slip.paid_days or 0),
        "total_days": int(slip.total_days or 30),
        "loss_of_pay_days": float(slip.loss_of_pay_days or 0),
        "basic_earned": float(slip.basic_earned or 0),
        "hra_earned": float(slip.hra_earned or 0),
        "da_earned": float(slip.da_earned or 0),
        "conveyance_earned": float(slip.conveyance_earned or 0),
        "special_allowance_earned": float(slip.special_allowance_earned or 0),
        "bonus_or_arrears": float(slip.bonus_or_arrears or 0),
        "reimbursement_amount": float(getattr(slip, "reimbursement_amount", 0) or 0),
        "employee_pf": float(slip.employee_pf or 0),
        "employee_esi": float(slip.employee_esi or 0),
        "professional_tax": float(slip.professional_tax or 0),
        "tds_deducted": float(slip.tds_deducted or 0),
        "lwf_deducted": float(slip.lwf_deducted or 0),
        "other_deductions": float(slip.other_deductions or 0),
        "gross_earnings": float(slip.gross_earnings or 0),
        "total_deductions": float(slip.total_deductions or 0),
        "net_salary": float(slip.net_salary or 0),
    })
    try:
        sm = StorageManager()
        sm.ensure_buckets_exist([settings.BUCKET_STATUTORY])
        obj_name = f"{ctx.tenant.id}/payroll/payslips/{slip.payslip_number}.pdf"
        sm.save_document(settings.BUCKET_STATUTORY, obj_name, pdf_bytes, "application/pdf")
        slip.pdf_vault_path = f"{settings.BUCKET_STATUTORY}/{obj_name}"
        await db.commit()
    except Exception:
        pass
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{slip.payslip_number}.pdf"'},
    )


@router.get("/employees/{employee_id}/form-16/traces-json")
async def export_employee_form_16_traces_json(
    employee_id: uuid.UUID,
    fiscal_year: Optional[str] = Query(None),
    ctx: IAMContext = Depends(require_any_employee),
    db: AsyncSession = Depends(get_db)
):
    """Exports TRACES-standard Part A & Part B Form 16 JSON for portable import into ClearTax/Quicko/ITR portals."""
    emp = (await db.execute(
        select(Employee).where(and_(Employee.id == employee_id, Employee.tenant_id == ctx.tenant.id))
    )).scalar_one_or_none()
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found.")
    if ctx.role == "employee" and emp.email.lower() != ctx.user.email.lower():
        raise HTTPException(status_code=403, detail="Access denied to another employee's Form 16.")
    import json
    data = await PayrollService.calculate_form_16(db, employee_id, fiscal_year=fiscal_year)
    payload = {
        "schema": data.get("traces_schema_version", "TRACES-FORM16-2025.1"),
        "part_a": {
            "certificate_number": data.get("certificate_number"),
            "deductor": {
                "name": data.get("tenant_name"),
                "pan": data.get("tenant_pan"),
                "tan": data.get("tenant_tan"),
                "address": data.get("tenant_address"),
            },
            "employee": {
                "name": data.get("employee_name"),
                "pan": data.get("pan_number"),
                "employee_code": data.get("employee_code"),
                "designation": data.get("designation"),
            },
            "assessment_year": data.get("assessment_year"),
            "fiscal_year": data.get("fiscal_year"),
            "period_from": data.get("period_from"),
            "period_to": data.get("period_to"),
            "quarterly_tds_summary": data.get("quarterly_tds_summary", []),
            "oltas_challans": data.get("oltas_challans", []),
            "total_tax_deducted": data.get("total_tax_deducted"),
        },
        "part_b": {
            "tax_regime": data.get("tax_regime"),
            "gross_salary_sec_17_1": data.get("gross_salary"),
            "exempt_allowances_sec_10_13a_hra": data.get("hra_exemption_10_13a", 0.0),
            "deductions_sec_16": {
                "sec_16_ia_standard_deduction": data.get("standard_deduction"),
                "sec_16_iii_professional_tax": data.get("professional_tax"),
            },
            "income_chargeable_salaries": data.get("net_salary_under_sec_16"),
            "chapter_vi_a": {
                "sec_80c": data.get("sec_80c_deduction", 0.0),
                "sec_80d": data.get("sec_80d_deduction", 0.0),
                "sec_24b_house_property": data.get("sec_24b_deduction", 0.0),
                "total": data.get("deductions_chapter_vi_a"),
            },
            "total_taxable_income": data.get("total_taxable_income"),
            "tax_on_total_income": data.get("tax_on_total_income"),
            "rebate_sec_87a": data.get("rebate_87a"),
            "surcharge": data.get("surcharge", 0.0),
            "health_and_education_cess": data.get("health_and_education_cess"),
            "total_tax_payable": data.get("total_tax_payable"),
        },
    }
    filename = f"Form16_TRACES_{emp.pan_number}_{data.get('fiscal_year', 'FY')}.json"
    return Response(
        content=json.dumps(payload, indent=2),
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/statutory/form-24q")
async def get_form_24q_summary(
    fiscal_year: str = Query("2026-27"),
    quarter: str = Query("Q1", pattern="^(Q1|Q2|Q3|Q4)$"),
    ctx: IAMContext = Depends(require_ca_or_owner),
    db: AsyncSession = Depends(get_db)
):
    """Generates quarterly Form 24Q (Sec 192 Salary TDS) summary and deductee schedule."""
    return await TDSService.generate_form24q_summary(db, ctx.tenant.id, fiscal_year, quarter)


@router.post("/statutory/remit-challan", dependencies=[Depends(require_owner)])
async def remit_statutory_payroll_challan(
    liability_type: str = Query(..., pattern="^(TDS_192|EPF|ESIC|PT)$"),
    fiscal_year: str = Query("2026-27"),
    quarter: str = Query("Q1", pattern="^(Q1|Q2|Q3|Q4)$"),
    payment_date: date = Query(...),
    amount: Decimal = Query(..., gt=0),
    challan_ref: str = Query(..., min_length=3, max_length=10),
    bsr_code: str = Query("0000000", min_length=7, max_length=7),
    bank_account_code: str = Query("1010"),
    ctx: IAMContext = Depends(require_owner),
    db: AsyncSession = Depends(get_db)
):
    """Records ITNS 281 / EPF / ESIC / PT remittance and posts a balanced GL clearing entry."""
    try:
        res = await TDSService.remit_payroll_statutory_challan(
            db=db,
            tenant_id=ctx.tenant.id,
            liability_type=liability_type,
            fiscal_year=fiscal_year,
            quarter=quarter,
            payment_date=payment_date,
            amount=amount,
            challan_ref=challan_ref,
            bsr_code=bsr_code,
            bank_account_code=bank_account_code,
            created_by_user_id=ctx.user.id,
        )
        await db.commit()
        return res
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/webhooks/razorpayx")
async def razorpayx_payout_webhook(
    request: Request,
    x_razorpay_signature: Optional[str] = Header(None, alias="X-Razorpay-Signature"),
    db: AsyncSession = Depends(get_db)
):
    """HMAC-SHA256 verified webhook updating Payslip/Penny-Drop status and auto-posting GL disbursement."""
    raw_body = await request.body()
    if not x_razorpay_signature:
        raise HTTPException(status_code=401, detail="Missing X-Razorpay-Signature header.")

    import json
    try:
        event = json.loads(raw_body.decode("utf-8"))
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON webhook payload.")

    ev_name = event.get("event", "")
    payload_obj = event.get("payload") or {}

    # 1. Handle Penny-Drop fund_account.validation.* events
    if ev_name.startswith("fund_account.validation."):
        val_entity = (payload_obj.get("fund_account.validation") or payload_obj.get("validation") or {}).get("entity") or {}
        notes = val_entity.get("notes") or {}
        ref_id = notes.get("reference_id")
        if not ref_id:
            return {"status": "ignored", "reason": "No reference_id on validation"}
        try:
            entity_uuid = uuid.UUID(str(ref_id))
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid validation reference_id")

        emp = (await db.execute(select(Employee).where(Employee.id == entity_uuid))).scalar_one_or_none()
        con = None if emp else (await db.execute(select(Contractor).where(Contractor.id == entity_uuid))).scalar_one_or_none()
        target = emp or con
        if not target:
            raise HTTPException(status_code=404, detail="Referenced employee/contractor not found.")

        tenant = (await db.execute(select(Tenant).where(Tenant.id == target.tenant_id))).scalar_one_or_none()
        enc_secret = ((tenant.statutory_profile or {}).get("razorpayx_webhook_secret_enc")) if tenant else None
        if not enc_secret:
            raise HTTPException(status_code=403, detail="RazorpayX webhook secret not configured for tenant.")
        if not RazorpayXPayoutAdapter.verify_webhook_signature(raw_body, x_razorpay_signature, decrypt_secret(enc_secret)):
            raise HTTPException(status_code=403, detail="Invalid RazorpayX webhook signature.")

        await set_postgres_session_context(db, target.tenant_id, target.tenant_id, "owner")
        if ev_name == "fund_account.validation.completed":
            results = val_entity.get("results") or {}
            target.bank_verified = results.get("account_status") == "active"
            target.bank_verified_name = results.get("registered_name")
        else:
            target.bank_verified = False
        await db.commit()
        return {"status": "ok", "bank_verified": target.bank_verified, "registered_name": target.bank_verified_name}

    # 2. Handle payout.* and payout_link.* events
    payout_entity = (payload_obj.get("payout") or {}).get("entity") or {}
    payout_link_entity = (payload_obj.get("payout_link") or {}).get("entity") or {}
    ref_id = payout_entity.get("reference_id")
    link_id = payout_link_entity.get("id")

    slip = None
    if ref_id:
        try:
            payslip_uuid = uuid.UUID(str(ref_id))
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid payslip reference_id")
        slip = (await db.execute(select(Payslip).where(Payslip.id == payslip_uuid))).scalar_one_or_none()
    elif link_id:
        slip = (await db.execute(select(Payslip).where(Payslip.payout_link_id == link_id))).scalar_one_or_none()
    else:
        return {"status": "ignored", "reason": "No reference_id or payout_link_id"}

    if not slip:
        raise HTTPException(status_code=404, detail="Referenced payslip not found.")

    tenant = (await db.execute(select(Tenant).where(Tenant.id == slip.tenant_id))).scalar_one_or_none()
    enc_secret = ((tenant.statutory_profile or {}).get("razorpayx_webhook_secret_enc")) if tenant else None
    if not enc_secret:
        raise HTTPException(status_code=403, detail="RazorpayX webhook secret not configured for tenant.")
    webhook_secret = decrypt_secret(enc_secret)

    if not RazorpayXPayoutAdapter.verify_webhook_signature(raw_body, x_razorpay_signature, webhook_secret):
        raise HTTPException(status_code=403, detail="Invalid RazorpayX webhook signature.")

    await set_postgres_session_context(db, slip.tenant_id, slip.tenant_id, "owner")
    if ev_name in ("payout.processed", "payout_link.processed"):
        slip.payout_status = "paid"
        slip.payout_utr = payout_entity.get("utr") or payout_link_entity.get("utr") or slip.payout_utr
        slip.payout_date = date.today()
        await db.flush()

        # FS-PAY-04: Auto-post GL Leg 2 disbursement if all payslips in locked run are now paid
        run_obj = (await db.execute(
            select(PayrollRun).options(selectinload(PayrollRun.payslips)).where(PayrollRun.id == slip.payroll_run_id)
        )).scalar_one_or_none()
        if run_obj and run_obj.status == "locked" and not run_obj.disbursement_journal_id:
            if run_obj.payslips and all(p.payout_status == "paid" for p in run_obj.payslips):
                await PayrollService.post_disbursement_journal(
                    session=db,
                    run_id=run_obj.id,
                    bank_account_code="1010",
                    payout_utr=slip.payout_utr,
                    disbursement_date=date.today(),
                )
    elif ev_name in ("payout.failed", "payout.rejected", "payout.reversed", "payout_link.cancelled"):
        slip.payout_status = "failed"
    await db.commit()
    return {"status": "ok", "payslip_id": str(slip.id), "payout_status": slip.payout_status}


@router.post("/employees/bulk-invite", status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_payroll_maker)])
async def bulk_invite_employees(
    payload: BulkEmployeeInviteRequest,
    ctx: IAMContext = Depends(require_payroll_maker),
    db: AsyncSession = Depends(get_db)
):
    """Creates single-use 7-day onboarding tokens for a batch of employees."""
    expires_at = datetime.now(timezone.utc) + timedelta(days=7)
    profile = dict(ctx.tenant.statutory_profile or {})
    pending = dict(profile.get("pending_employee_invites", {}))
    created_invites = []
    for item in payload.invites:
        token = secrets.token_urlsafe(32)
        inv = TenantInvitation(
            tenant_id=ctx.tenant.id,
            email=item.email.strip().lower(),
            role="employee",
            token=token,
            invited_by=ctx.user.id,
            expires_at=expires_at,
            is_accepted=False,
        )
        db.add(inv)
        pending[token[:16]] = {
            "first_name": item.first_name or "",
            "last_name": item.last_name or "",
            "designation": item.designation,
            "department": item.department,
            "annual_ctc": str(item.annual_ctc),
            "employment_type": item.employment_type,
        }
        created_invites.append({
            "email": inv.email,
            "token": token,
            "onboarding_path": f"/onboarding/employee/{token}",
        })
    profile["pending_employee_invites"] = pending
    ctx.tenant.statutory_profile = profile
    await db.commit()
    return {"count": len(created_invites), "invites": created_invites}


@router.get("/integrations/razorpayx", dependencies=[Depends(require_payroll_maker)])
async def get_razorpayx_integration_status(ctx: IAMContext = Depends(require_payroll_maker)):
    """Returns whether RazorpayX Payouts is configured for this tenant (never exposes secrets)."""
    profile = ctx.tenant.statutory_profile or {}
    return {
        "configured": bool(profile.get("razorpayx_key_id_enc") and profile.get("razorpayx_key_secret_enc") and profile.get("razorpayx_account_number")),
        "source_account_number": profile.get("razorpayx_account_number") or "",
        "webhook_configured": bool(profile.get("razorpayx_webhook_secret_enc")),
    }


@router.post("/integrations/razorpayx", dependencies=[Depends(require_owner)])
async def configure_razorpayx_integration(
    payload: RazorpayXConfigRequest,
    ctx: IAMContext = Depends(require_owner),
    db: AsyncSession = Depends(get_db)
):
    """Owner-only: stores encrypted RazorpayX API credentials in tenant statutory_profile."""
    profile = dict(ctx.tenant.statutory_profile or {})
    profile["razorpayx_key_id_enc"] = encrypt_secret(payload.key_id.strip())
    profile["razorpayx_key_secret_enc"] = encrypt_secret(payload.key_secret.strip())
    profile["razorpayx_account_number"] = payload.source_account_number.strip()
    if payload.webhook_secret:
        profile["razorpayx_webhook_secret_enc"] = encrypt_secret(payload.webhook_secret.strip())
    ctx.tenant.statutory_profile = profile
    await db.commit()
    return {"status": "configured", "source_account_number": profile["razorpayx_account_number"]}


@router.post("/runs/{run_id}/disburse-payouts", dependencies=[Depends(require_owner)])
async def disburse_payroll_via_adapter(
    run_id: uuid.UUID,
    ctx: IAMContext = Depends(require_owner),
    db: AsyncSession = Depends(get_db)
):
    """Checker (Owner): initiates salary payouts via RazorpayX (if configured) or BankCMSAdapter."""
    run = (await db.execute(
        select(PayrollRun).options(selectinload(PayrollRun.payslips).selectinload(Payslip.employee))
        .where(and_(PayrollRun.id == run_id, PayrollRun.tenant_id == ctx.tenant.id))
    )).scalar_one_or_none()
    if not run:
        raise HTTPException(status_code=404, detail="Payroll run not found.")
    if run.status not in ("locked", "approved", "disbursed"):
        raise HTTPException(status_code=400, detail=f"Run must be approved/locked before disbursal (current: '{run.status}').")

    recipients = [
        PayoutRecipient(
            payslip_id=s.id,
            employee_id=s.employee_id,
            name=f"{s.employee.first_name} {s.employee.last_name}".strip() if s.employee else s.payslip_number,
            email=s.employee.email if s.employee else "",
            account_number=s.employee.bank_account_number if s.employee else "",
            ifsc_code=s.employee.bank_ifsc_code if s.employee else "",
            net_amount=Decimal(str(s.net_salary or 0)),
            fund_account_id=s.employee.razorpayx_fund_account_id if s.employee else None,
        )
        for s in run.payslips
        if s.payout_status != "paid" and Decimal(str(s.net_salary or 0)) > 0
    ]

    profile = ctx.tenant.statutory_profile or {}
    if profile.get("razorpayx_key_id_enc") and profile.get("razorpayx_key_secret_enc") and profile.get("razorpayx_account_number"):
        adapter = RazorpayXPayoutAdapter(
            key_id=decrypt_secret(profile["razorpayx_key_id_enc"]),
            key_secret=decrypt_secret(profile["razorpayx_key_secret_enc"]),
            source_account_number=profile["razorpayx_account_number"],
        )
        adapter_name = "razorpayx"
    else:
        adapter = BankCMSAdapter()
        adapter_name = "bank_cms"

    results = await adapter.initiate_payouts(ctx.tenant.id, run.id, recipients)
    slip_map = {s.id: s for s in run.payslips}
    for res in results:
        s = slip_map.get(res.payslip_id)
        if s and res.status in ("queued", "processed", "payout_link_issued"):
            s.payout_status = "processing" if res.status == "queued" else res.status
            if res.utr:
                s.payout_utr = res.utr
            if res.status == "payout_link_issued":
                s.payout_link_id = res.provider_ref
                s.payout_link_url = res.short_url
    await db.commit()
    return {
        "adapter": adapter_name,
        "count": len(results),
        "results": [
            {
                "payslip_id": str(r.payslip_id),
                "status": r.status,
                "provider_ref": r.provider_ref,
                "short_url": r.short_url,
                "error": r.error,
            }
            for r in results
        ],
    }


@router.post("/employees/{employee_id}/verify-bank", dependencies=[Depends(require_owner)])
async def verify_employee_bank_penny_drop(
    employee_id: uuid.UUID,
    ctx: IAMContext = Depends(require_owner),
    db: AsyncSession = Depends(get_db)
):
    """Syncs RazorpayX Contact/FundAccount and triggers ₹1 Penny-Drop bank account validation."""
    emp = (await db.execute(
        select(Employee).where(and_(Employee.id == employee_id, Employee.tenant_id == ctx.tenant.id))
    )).scalar_one_or_none()
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found.")
    profile = ctx.tenant.statutory_profile or {}
    if not (profile.get("razorpayx_key_id_enc") and profile.get("razorpayx_key_secret_enc") and profile.get("razorpayx_account_number")):
        raise HTTPException(status_code=400, detail="Configure RazorpayX credentials in Statutory Exports before Penny-Drop verification.")

    adapter = RazorpayXPayoutAdapter(
        key_id=decrypt_secret(profile["razorpayx_key_id_enc"]),
        key_secret=decrypt_secret(profile["razorpayx_key_secret_enc"]),
        source_account_number=profile["razorpayx_account_number"],
    )
    try:
        if not emp.razorpayx_fund_account_id:
            synced = await adapter.sync_contact_and_fund_account(
                name=emp.full_name,
                email=emp.email,
                account_number=emp.bank_account_number,
                ifsc_code=emp.bank_ifsc_code,
                reference_id=str(emp.id),
                contact_type="employee",
            )
            emp.razorpayx_contact_id = synced.get("contact_id")
            emp.razorpayx_fund_account_id = synced.get("fund_account_id")
        val = await adapter.verify_bank_account(emp.razorpayx_fund_account_id, str(emp.id))
        if (val.get("results") or {}).get("account_status") == "active":
            emp.bank_verified = True
            emp.bank_verified_name = (val.get("results") or {}).get("registered_name")
        await db.commit()
        return {
            "employee_id": str(emp.id),
            "razorpayx_contact_id": emp.razorpayx_contact_id,
            "razorpayx_fund_account_id": emp.razorpayx_fund_account_id,
            "validation_id": val.get("id"),
            "validation_status": val.get("status"),
            "bank_verified": emp.bank_verified,
            "bank_verified_name": emp.bank_verified_name,
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/contractors/{contractor_id}/verify-bank", dependencies=[Depends(require_owner)])
async def verify_contractor_bank_penny_drop(
    contractor_id: uuid.UUID,
    ctx: IAMContext = Depends(require_owner),
    db: AsyncSession = Depends(get_db)
):
    """Syncs RazorpayX Vendor Contact/FundAccount and triggers ₹1 Penny-Drop validation."""
    con = await PayrollService.get_contractor(db, ctx.tenant.id, contractor_id)
    if not con:
        raise HTTPException(status_code=404, detail="Contractor not found.")
    profile = ctx.tenant.statutory_profile or {}
    if not (profile.get("razorpayx_key_id_enc") and profile.get("razorpayx_key_secret_enc") and profile.get("razorpayx_account_number")):
        raise HTTPException(status_code=400, detail="Configure RazorpayX credentials in Statutory Exports before Penny-Drop verification.")

    adapter = RazorpayXPayoutAdapter(
        key_id=decrypt_secret(profile["razorpayx_key_id_enc"]),
        key_secret=decrypt_secret(profile["razorpayx_key_secret_enc"]),
        source_account_number=profile["razorpayx_account_number"],
    )
    try:
        if not con.razorpayx_fund_account_id:
            synced = await adapter.sync_contact_and_fund_account(
                name=con.name,
                email=con.email,
                account_number=con.bank_account_number,
                ifsc_code=con.bank_ifsc_code,
                reference_id=str(con.id),
                contact_type="vendor",
            )
            con.razorpayx_contact_id = synced.get("contact_id")
            con.razorpayx_fund_account_id = synced.get("fund_account_id")
        val = await adapter.verify_bank_account(con.razorpayx_fund_account_id, str(con.id))
        if (val.get("results") or {}).get("account_status") == "active":
            con.bank_verified = True
            con.bank_verified_name = (val.get("results") or {}).get("registered_name")
        await db.commit()
        return {
            "contractor_id": str(con.id),
            "razorpayx_contact_id": con.razorpayx_contact_id,
            "razorpayx_fund_account_id": con.razorpayx_fund_account_id,
            "validation_id": val.get("id"),
            "validation_status": val.get("status"),
            "bank_verified": con.bank_verified,
            "bank_verified_name": con.bank_verified_name,
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/runs/{run_id}/import-adjustments-csv", dependencies=[Depends(require_payroll_maker)])
async def import_payroll_adjustments_csv(
    run_id: uuid.UUID,
    file: UploadFile = File(...),
    ctx: IAMContext = Depends(require_payroll_maker),
    db: AsyncSession = Depends(get_db)
):
    """Bulk-imports LOP days, Bonus/Arrears, and Reimbursements from CSV matched by employee_code."""
    import csv
    import io

    run = (await db.execute(
        select(PayrollRun)
        .options(selectinload(PayrollRun.payslips).selectinload(Payslip.employee))
        .where(and_(PayrollRun.id == run_id, PayrollRun.tenant_id == ctx.tenant.id))
    )).scalar_one_or_none()
    if not run:
        raise HTTPException(status_code=404, detail="Payroll run not found.")
    if run.status not in ("draft", "calculated"):
        raise HTTPException(status_code=400, detail="Adjustments can only be imported for draft or calculated runs.")

    raw = (await file.read()).decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(raw))
    slips_by_code = {
        s.employee.employee_code.strip().upper(): s
        for s in run.payslips
        if s.employee and s.employee.employee_code
    }
    emp_ids = [s.employee_id for s in run.payslips]
    structs = (await db.execute(
        select(SalaryStructure).where(and_(SalaryStructure.employee_id.in_(emp_ids), SalaryStructure.is_active == True))
    )).scalars().all() if emp_ids else []
    struct_map = {st.employee_id: st for st in structs}
    decls = (await db.execute(
        select(EmployeeTaxDeclaration).where(and_(EmployeeTaxDeclaration.employee_id.in_(emp_ids), EmployeeTaxDeclaration.fiscal_year == run.fiscal_year))
    )).scalars().all() if emp_ids else []
    decl_map = {d.employee_id: d for d in decls}

    updated = 0
    skipped: List[str] = []
    for row in reader:
        code = (row.get("employee_code") or "").strip().upper()
        slip = slips_by_code.get(code)
        if not slip:
            if code:
                skipped.append(code)
            continue
        structure = struct_map.get(slip.employee_id)
        if not structure:
            skipped.append(code)
            continue
        lop = Decimal(str(row.get("loss_of_pay_days") or slip.loss_of_pay_days or 0))
        bonus = Decimal(str(row.get("bonus_or_arrears") or slip.bonus_or_arrears or 0))
        reimb = Decimal(str(row.get("reimbursement_amount") or getattr(slip, "reimbursement_amount", 0) or 0))
        total_days = int(slip.total_days or 30)
        paid_days = max(Decimal("0.00"), Decimal(str(total_days)) - lop)
        calc = PayrollService.calculate_employee_payslip(
            employee=slip.employee,
            structure=structure,
            total_days=total_days,
            paid_days=paid_days,
            loss_of_pay_days=lop,
            month=run.month,
            year=run.year,
            tax_declaration=decl_map.get(slip.employee_id),
            bonus_or_arrears=bonus,
            reimbursement_amount=reimb,
            is_final_settlement=bool(getattr(slip, "is_final_settlement", False)),
        )
        for k, v in calc.items():
            if hasattr(slip, k):
                setattr(slip, k, v)
        updated += 1

    await db.flush()
    run.total_employees = len(run.payslips)
    run.total_gross_pay = sum(s.gross_earnings for s in run.payslips)
    run.total_deductions = sum(s.total_deductions for s in run.payslips)
    run.total_net_pay = sum(s.net_salary for s in run.payslips)
    run.total_employer_pf = sum(s.employer_pf + s.employer_eps + s.employer_edli for s in run.payslips)
    run.total_employer_esi = sum(s.employer_esi for s in run.payslips)
    run.total_tds_192 = sum(s.tds_deducted for s in run.payslips)
    run.total_pt = sum(s.professional_tax for s in run.payslips)
    await db.commit()
    return {"updated_count": updated, "skipped_codes": skipped}


# ============================================================================
# SPRINT P3: LEAVE/LOP SYNC, SALARY ADVANCES & F&F SETTLEMENT
# ============================================================================

@router.post("/ess/leave-requests", response_model=LeaveRequestResponse, status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_any_employee)])
async def submit_leave_request(
    payload: LeaveRequestCreate,
    ctx: IAMContext = Depends(require_any_employee),
    db: AsyncSession = Depends(get_db)
):
    """Submits a leave / LOP request (employee self-service or HR on behalf of employee)."""
    emp_id = payload.employee_id
    if ctx.role == "employee" or not emp_id:
        emp = (await db.execute(
            select(Employee).where(and_(Employee.email == ctx.user.email.lower(), Employee.tenant_id == ctx.tenant.id))
        )).scalar_one_or_none()
        if not emp:
            raise HTTPException(status_code=404, detail="No employee profile linked to your email.")
        emp_id = emp.id

    lv = LeaveRequest(
        id=uuid.uuid4(),
        tenant_id=ctx.tenant.id,
        employee_id=emp_id,
        leave_type=payload.leave_type,
        start_date=payload.start_date,
        end_date=payload.end_date,
        days=payload.days,
        is_lop=payload.is_lop,
        status="pending",
        reason=payload.reason,
    )
    db.add(lv)
    await db.commit()
    await db.refresh(lv)
    return lv


@router.get("/leave-requests", response_model=List[LeaveRequestResponse], dependencies=[Depends(require_payroll_maker)])
async def list_leave_requests(
    ctx: IAMContext = Depends(require_payroll_maker),
    db: AsyncSession = Depends(get_db)
):
    """Lists all leave / LOP requests for the active tenant."""
    rows = (await db.execute(
        select(LeaveRequest).where(LeaveRequest.tenant_id == ctx.tenant.id).order_by(LeaveRequest.created_at.desc())
    )).scalars().all()
    return rows


@router.patch("/leave-requests/{leave_id}/decide", response_model=LeaveRequestResponse, dependencies=[Depends(require_payroll_maker)])
async def decide_leave_request(
    leave_id: uuid.UUID,
    decision: str = Query(..., pattern="^(approved|rejected)$"),
    ctx: IAMContext = Depends(require_payroll_maker),
    db: AsyncSession = Depends(get_db)
):
    """Approves or rejects a leave request; approved LOP days sync automatically into payroll calculation."""
    lv = (await db.execute(
        select(LeaveRequest).where(and_(LeaveRequest.id == leave_id, LeaveRequest.tenant_id == ctx.tenant.id))
    )).scalar_one_or_none()
    if not lv:
        raise HTTPException(status_code=404, detail="Leave request not found.")
    lv.status = decision
    lv.approved_by = ctx.user.id
    await db.commit()
    await db.refresh(lv)
    return lv


@router.post("/advances", response_model=SalaryAdvanceResponse, status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_owner)])
async def issue_salary_advance(
    payload: SalaryAdvanceCreate,
    ctx: IAMContext = Depends(require_owner),
    db: AsyncSession = Depends(get_db)
):
    """Issues an employee salary advance and posts Dr 1045 Employee Salary Advances / Cr 1010 Bank."""
    emp = (await db.execute(
        select(Employee).where(and_(Employee.id == payload.employee_id, Employee.tenant_id == ctx.tenant.id))
    )).scalar_one_or_none()
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found.")

    acc_adv = await LedgerService.ensure_account(
        db, ctx.tenant.id, "1045", "Employee Salary Advances", "asset", "current_asset", "debit"
    )
    acc_bank = await LedgerService.ensure_account(
        db, ctx.tenant.id, payload.bank_account_code, "Bank Current Account", "asset", "bank", "debit"
    )
    adv_num = f"ADV-{emp.employee_code}-{uuid.uuid4().hex[:4].upper()}"
    adv_id = uuid.uuid4()
    entry = JournalEntry(
        id=uuid.uuid4(),
        tenant_id=ctx.tenant.id,
        entry_number=f"JV-{adv_num}",
        entry_date=date.today(),
        reference_type="salary_advance",
        reference_id=adv_id,
        narration=f"Salary Advance issued to {emp.full_name} ({adv_num})",
        status="posted",
        is_posted=True,
        created_by=ctx.user.id,
    )
    db.add(entry)
    await db.flush()

    db.add_all([
        JournalLine(
            id=uuid.uuid4(),
            journal_entry_id=entry.id,
            tenant_id=ctx.tenant.id,
            account_id=acc_adv.id,
            debit_amount=payload.principal_amount,
            credit_amount=Decimal("0.00"),
            description=f"Salary Advance Principal ({emp.full_name})",
        ),
        JournalLine(
            id=uuid.uuid4(),
            journal_entry_id=entry.id,
            tenant_id=ctx.tenant.id,
            account_id=acc_bank.id,
            debit_amount=Decimal("0.00"),
            credit_amount=payload.principal_amount,
            description=f"Salary Advance Disbursement ({emp.full_name})",
        ),
    ])

    adv = SalaryAdvance(
        id=adv_id,
        tenant_id=ctx.tenant.id,
        employee_id=emp.id,
        advance_number=adv_num,
        principal_amount=payload.principal_amount,
        monthly_emi=payload.monthly_emi,
        remaining_balance=payload.principal_amount,
        status="active",
        disbursement_journal_id=entry.id,
    )
    db.add(adv)
    await db.commit()
    await db.refresh(adv)
    return adv


@router.get("/advances", response_model=List[SalaryAdvanceResponse], dependencies=[Depends(require_ca_or_owner)])
async def list_salary_advances(
    ctx: IAMContext = Depends(require_ca_or_owner),
    db: AsyncSession = Depends(get_db)
):
    """Lists all employee salary advances and remaining EMI balances."""
    return (await db.execute(
        select(SalaryAdvance).where(SalaryAdvance.tenant_id == ctx.tenant.id).order_by(SalaryAdvance.created_at.desc())
    )).scalars().all()


@router.post("/employees/{employee_id}/fnf-preview", response_model=FnFPreviewResponse, dependencies=[Depends(require_payroll_maker)])
async def preview_employee_fnf_settlement(
    employee_id: uuid.UUID,
    payload: FnFPreviewRequest,
    ctx: IAMContext = Depends(require_payroll_maker),
    db: AsyncSession = Depends(get_db)
):
    """Computes Full & Final settlement preview (Gratuity 15/26, Leave Encashment, Notice Recovery, Advances)."""
    emp = (await db.execute(
        select(Employee).options(selectinload(Employee.salary_structures))
        .where(and_(Employee.id == employee_id, Employee.tenant_id == ctx.tenant.id))
    )).scalar_one_or_none()
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found.")
    struct = emp.active_salary_structure
    if not struct:
        raise HTTPException(status_code=400, detail="Employee has no active salary structure.")

    adv_rows = (await db.execute(
        select(SalaryAdvance).where(
            and_(SalaryAdvance.tenant_id == ctx.tenant.id, SalaryAdvance.employee_id == emp.id, SalaryAdvance.status == "active")
        )
    )).scalars().all()
    outstanding_adv = sum(Decimal(str(a.remaining_balance or 0)) for a in adv_rows)
    res = PayrollService.calculate_fnf_settlement(
        employee=emp,
        structure=struct,
        exit_date=payload.exit_date,
        unavailed_leave_days=payload.unavailed_leave_days,
        notice_recovery_days=payload.notice_recovery_days,
        outstanding_advance_balance=outstanding_adv,
    )
    return {"employee_id": emp.id, **res}
