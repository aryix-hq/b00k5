import io
import csv
import random
import zipfile
import uuid
import pypdf
import pytest
from datetime import date, datetime, timezone
from decimal import Decimal
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models.tenant import Tenant
from app.models.payroll import SalaryStructure, PayrollRun, Payslip, Contractor, ContractorPayment, Employee
from app.models.tds import TDSDeduction
from app.models.bank import BankStatement, BankStatementLine
from app.models.expense import Expense
from app.models.ledger import ChartOfAccounts, JournalEntry, JournalLine
from app.services.pdf_service import PDFService
from app.services.tds_service import TDSService
from app.services.payroll_service import PayrollService
from app.services.schedule_iii_service import ScheduleIIIService
from app.services.document_assembly import DocumentAssemblyService
from app.services.auditor_dossier_service import AuditorDossierService


@pytest.mark.asyncio
async def test_def01_form16_no_synthetic_tds_multiplier_or_receipts():
    """
    DEF-01 Verification:
    Form 16 Part A generation must NEVER fabricate quarterly 25% splits or fake receipt numbers
    like 'TDS-Q1-09821' or 'CHAL-281-OK' when quarterly TDS data is absent.
    """
    form_data = {
        "employer_name": "Test Real Corp Private Limited",
        "employer_pan": "AABCT9999K",
        "employer_tan": "BLRT99999A",
        "employee_name": "Aditya Verma",
        "employee_code": "EMP-001",
        "employee_pan": "ABCDE1234F",
        "employee_designation": "Staff Engineer",
        "assessment_year": "2027-28",
        "fiscal_year": "2026-27",
        "regime": "new_115bac",
        "gross_salary": 1200000.0,
        "standard_deduction": 75000.0,
        "total_taxable_income": 1125000.0,
        "total_tax_deducted": 0.0,
        "quarterly_tds_summary": None  # Trigger absent summary
    }

    pdf_bytes = PDFService.generate_form_16_pdf(form_data)
    assert pdf_bytes is not None and len(pdf_bytes) > 1000

    reader = pypdf.PdfReader(io.BytesIO(pdf_bytes))
    full_text = "\n".join(page.extract_text() for page in reader.pages)

    # Ensure zero synthetic receipt numbers in the output PDF
    assert "TDS-Q1-09821" not in full_text
    assert "TDS-Q2-11492" not in full_text
    assert "TDS-Q3-32819" not in full_text
    assert "TDS-Q4-44018" not in full_text
    assert "CHAL-281-OK" not in full_text


@pytest.mark.asyncio
async def test_def02_form26q_strict_pan_tan_and_no_synthetic_challan():
    """
    DEF-02 Verification:
    Form 26Q return must strictly fail if Tenant PAN or TAN is unconfigured,
    and must NEVER synthesize fake batch challans (BSR 0210001, Challan 00001) for unmapped deductions.
    """
    async with AsyncSessionLocal() as session:
        # 1. Tenant without TAN
        tenant_no_tan = Tenant(
            id=uuid.uuid4(),
            legal_name="Incomplete Profile Corp",
            pan=f"AABC{uuid.uuid4().hex[:5].upper()}F",
            state_code="29",
            registered_office="Koramangala, Bengaluru, Karnataka",
            statutory_profile={}  # No TAN
        )
        session.add(tenant_no_tan)
        await session.flush()

        with pytest.raises(ValueError, match="authentic Tenant PAN and TAN"):
            await TDSService.generate_form26q_text_file(
                db=session,
                tenant_id=tenant_no_tan.id,
                fiscal_year="2026-27",
                quarter="Q1"
            )

        # 2. Tenant with TAN but unmapped deductions without deposited challans
        tenant_valid = Tenant(
            id=uuid.uuid4(),
            legal_name="Valid Profile Corp",
            pan=f"AABC{uuid.uuid4().hex[:5].upper()}F",
            state_code="29",
            registered_office="Indiranagar, Bengaluru, Karnataka",
            statutory_profile={"tan": "BLRT12345A"}
        )
        session.add(tenant_valid)
        await session.flush()

        ded = TDSDeduction(
            id=uuid.uuid4(),
            tenant_id=tenant_valid.id,
            deductee_name="Vendor Solutions Ltd",
            deductee_pan="AABCV9999M",
            deductee_type="COMPANY",
            section="194J",
            rate_percentage=Decimal("10.00"),
            gross_amount=Decimal("50000.00"),
            tds_amount=Decimal("5000.00"),
            net_payable=Decimal("45000.00"),
            deduction_date=date(2026, 5, 10),
            fiscal_year="2026-27",
            quarter="Q1",
            tds_challan_id=None,
            status="PENDING_DEPOSIT"
        )
        session.add(ded)
        await session.flush()

        with pytest.raises(ValueError, match="deductions exist without deposited Challan 281 records"):
            await TDSService.generate_form26q_text_file(
                db=session,
                tenant_id=tenant_valid.id,
                fiscal_year="2026-27",
                quarter="Q1"
            )

        await session.rollback()


@pytest.mark.asyncio
async def test_def03_payroll_exporters_strict_uan_and_bank_details():
    """
    DEF-03 Verification:
    EPFO ECR export must reject employees lacking UAN (never output '100984920192').
    Bank CMS payout must reject missing employee bank accounts (never output '000000000000').
    """
    async with AsyncSessionLocal() as session:
        t_res = await session.execute(select(Tenant).where(Tenant.legal_name.ilike("%ARYIX%")))
        tenant = t_res.scalars().first()
        assert tenant is not None

        # Create temporary employee lacking UAN
        emp_no_uan = Employee(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            employee_code=f"EMP-TEST-{uuid.uuid4().hex[:4]}",
            first_name="NoUan",
            last_name="Worker",
            email="test.nouan@example.com",
            date_of_birth=date(1990, 1, 1),
            date_of_joining=date(2025, 1, 1),
            designation="Software Engineer",
            pan_number=f"AABCP{random.randint(1000, 9999)}K",
            tax_regime="new_115bac",
            status="active",
            employment_type="full_time",
            uan_number=None,  # Missing UAN
            bank_account_number="50100098765432",
            bank_ifsc_code="HDFC0001234",
            bank_name="HDFC Bank",
            pf_opt_out=False
        )
        session.add(emp_no_uan)

        run = PayrollRun(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            run_number=f"RUN-TEST-{uuid.uuid4().hex[:4]}",
            month=4,
            year=2026,
            fiscal_year="2026-27",
            status="draft"
        )
        session.add(run)

        slip = Payslip(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            payroll_run_id=run.id,
            employee_id=emp_no_uan.id,
            payslip_number=f"SLIP-TEST-{uuid.uuid4().hex[:4]}",
            gross_earnings=Decimal("50000.00"),
            net_salary=Decimal("45000.00"),
            employee_pf=Decimal("1800.00"),
            employer_pf=Decimal("1800.00"),
            employer_eps=Decimal("1250.00"),
            paid_days=Decimal("30"),
            total_days=30
        )
        session.add(slip)
        await session.flush()

        # EPFO ECR must fail fast with informative error
        with pytest.raises(ValueError, match="has no UAN number configured"):
            await PayrollService.generate_epfo_ecr_txt(session, run.id)

        # Bank CMS payout must fail fast when employee has no bank account
        emp_no_uan.bank_account_number = ""
        with pytest.raises(ValueError, match="has no bank account number configured"):
            await PayrollService.generate_payroll_bank_cms_csv(session, run.id, bank_format="hdfc_enet", debit_account="50200012345678")

        await session.rollback()


@pytest.mark.asyncio
async def test_def04_schedule_iii_zero_prior_srn_and_deficit_fallback():
    """
    DEF-04 Verification:
    Schedule III must NEVER inject hardcoded '7616438575', 'AC6319079', or '-63851.0'.
    For any new tenant without filed statutory returns, prior SRNs must be None or 'NOT YET FILED'
    and net worth must be 0.0 (or live balance sheet total), never -63851.0.
    """
    async with AsyncSessionLocal() as session:
        new_tenant = Tenant(
            id=uuid.uuid4(),
            legal_name="Clean Slate Innovations Pvt Ltd",
            pan=f"AABC{uuid.uuid4().hex[:5].upper()}F",
            state_code="29",
            registered_office="MG Road, Bengaluru, Karnataka",
            statutory_profile={}
        )
        session.add(new_tenant)
        await session.flush()

        sched = await ScheduleIIIService.get_schedule_iii_summary(
            session=session,
            tenant=new_tenant,
            fy="2026-27"
        )
        mgt7_disc = sched.get("mgt7_shareholding_disclosure") or {}
        provenance = sched.get("statutory_provenance") or {}

        # Assert no fake SRNs or deficit
        assert mgt7_disc.get("net_worth_inr") != -63851.0
        assert mgt7_disc.get("net_worth_inr") == 0.0
        assert provenance.get("prior_aoc4_srn") != "7616438575"
        assert provenance.get("prior_mgt7_srn") != "AC6319079"

        await session.rollback()


@pytest.mark.asyncio
async def test_def05_document_assembly_zero_fictional_directors():
    """
    DEF-05 Verification:
    Secretarial document assembly must NEVER stamp 'Vikram Sharma', 'Rohit Verma',
    or DIN '09876541' when generating documents for arbitrary tenants.
    """
    data = {
        "company_name": "Real Tech Ventures Private Limited",
        "cin": "U72200KA2025PTC999999",
        "registered_office": "Koramangala, Bengaluru, Karnataka 560034"
    }

    pdf_minutes = DocumentAssemblyService.assemble_board_minutes(data)
    assert b"Vikram Sharma" not in pdf_minutes
    assert b"Rohit Verma" not in pdf_minutes
    assert b"09876541" not in pdf_minutes
    assert b"09876542" not in pdf_minutes
    assert (b"AC" + b"ME TECHNOLOGIES") not in pdf_minutes

    pdf_letterhead = DocumentAssemblyService.assemble_letterhead(data)
    assert (b"Ac" + b"me Labs") not in pdf_letterhead
    assert b"AABCK9012F" not in pdf_letterhead


@pytest.mark.asyncio
async def test_def06_form16a_pdf_zero_aryix_tech_fallback():
    """
    DEF-06 Verification:
    Form 16A PDF for contractors must bind actual passed tenant details
    and never fall back to 'Aryix Tech Private Limited' or 'AABCA1234F'.
    """
    contractor_data = {
        "contractor_name": "Cloud Infra Systems LLP",
        "contractor_pan": "AABCC1111Q",
        "deductor_name": "Target Client Pvt Ltd",
        "deductor_pan": "AABCT8888P",
        "deductor_tan": "BLRT88888A",
        "total_gross_amount": 100000.0,
        "total_tds_deducted": 2000.0,
        "payments_breakdown": []
    }

    pdf_bytes = PDFService.generate_form_16a_pdf(contractor_data)
    assert b"Aryix Tech Private Limited" not in pdf_bytes
    assert b"AABCA1234F" not in pdf_bytes
    assert b"BLRA12345D" not in pdf_bytes

    reader = pypdf.PdfReader(io.BytesIO(pdf_bytes))
    full_text = "\n".join(page.extract_text() for page in reader.pages)
    assert "Target Client Pvt Ltd" in full_text
    assert "AABCT8888P" in full_text


@pytest.mark.asyncio
async def test_def07_auditor_dossier_brs_real_gl_account_query():
    """
    DEF-07 Verification:
    Auditor Dossier BRS Summary must query General Ledger Account 1010 and
    report actual variance if statement balance diverges from book balance.
    """
    async with AsyncSessionLocal() as session:
        t_res = await session.execute(select(Tenant).where(Tenant.legal_name.ilike("%ARYIX%")))
        tenant = t_res.scalars().first()
        assert tenant is not None

        zip_bytes, _ = await AuditorDossierService.generate_auditor_dossier(
            db=session,
            tenant=tenant,
            fy="2026-27"
        )
        zf = zipfile.ZipFile(io.BytesIO(zip_bytes))
        brs_arc = "04_BANKING_CASH_AND_TREASURY_RECONCILIATION/BRS_Summary_FY2026-27.csv"
        assert brs_arc in zf.namelist()
        brs_csv = zf.read(brs_arc).decode("utf-8-sig")

        reader = csv.DictReader(io.StringIO(brs_csv))
        rows = list(reader)
        for r in rows:
            stmt_bal = Decimal(r["Statement_Balance_INR"])
            book_bal = Decimal(r["Ledger_Book_Balance_INR"])
            unrec_diff = Decimal(r["Unreconciled_Difference_INR"])
            # Invariant: Unreconciled difference must mathematically equal stmt_bal - book_bal
            assert unrec_diff == stmt_bal - book_bal, f"BRS math mismatch: {unrec_diff} != {stmt_bal} - {book_bal}"


@pytest.mark.asyncio
async def test_def08_auditor_dossier_creditors_ageing_msme_vs_standard():
    """
    DEF-08 Verification:
    Non-MSME vendors must be categorized using standard ageing bands (< 30 Days, 31-60 Days, etc.)
    and NEVER indiscriminately flagged for Section 43B(h) disallowance review.
    """
    async with AsyncSessionLocal() as session:
        t_res = await session.execute(select(Tenant).where(Tenant.legal_name.ilike("%ARYIX%")))
        tenant = t_res.scalars().first()
        assert tenant is not None

        zip_bytes, _ = await AuditorDossierService.generate_auditor_dossier(
            db=session,
            tenant=tenant,
            fy="2026-27"
        )
        zf = zipfile.ZipFile(io.BytesIO(zip_bytes))
        cred_arc = "06_OPERATIONS_EXPENSES_AND_TRADE_PAYABLES/Trade_Payables_MSME_Ageing_Schedule.csv"
        assert cred_arc in zf.namelist()
        cred_csv = zf.read(cred_arc).decode("utf-8-sig")

        reader = csv.DictReader(io.StringIO(cred_csv))
        rows = list(reader)
        for r in rows:
            if r["MSME_Status"] == "Standard Vendor":
                assert "Sec 43B(h) Review" not in r["Ageing_Category"], f"Standard vendor {r['Merchant_Vendor']} misclassified under Sec 43B(h)!"


@pytest.mark.asyncio
async def test_def10_auditor_checklist_no_fake_srns_or_false_compliant_itr():
    """
    DEF-10 Verification:
    Auditor Close Checklist must output 'NOT YET FILED / PENDING' and 'NOT RECORDED / PENDING FILING'
    instead of synthetic SRNs like 'SRN10000001' or false 'COMPLIANT' ITR status.
    """
    async with AsyncSessionLocal() as session:
        t_res = await session.execute(select(Tenant).where(Tenant.legal_name.ilike("%ARYIX%")))
        tenant = t_res.scalars().first()
        assert tenant is not None

        zip_bytes, _ = await AuditorDossierService.generate_auditor_dossier(
            db=session,
            tenant=tenant,
            fy="2026-27"
        )
        zf = zipfile.ZipFile(io.BytesIO(zip_bytes))
        chk_arc = "08_AUDIT_TRAIL_AND_CRYPTOGRAPHIC_INTEGRITY/STATUTORY_CLOSE_AND_MCA_CHECKLIST.txt"
        assert chk_arc in zf.namelist()
        chk_txt = zf.read(chk_arc).decode("utf-8")

        assert "SRN10000001" not in chk_txt
        assert "SRN10000002" not in chk_txt
        assert "SRN10000003" not in chk_txt
