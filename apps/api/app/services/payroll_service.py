from decimal import Decimal, ROUND_HALF_EVEN
from datetime import date, datetime
from typing import Dict, Any, List, Optional, Tuple
import hashlib
import json
import math
import uuid
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, func
from sqlalchemy.orm import selectinload

from app.models.payroll import Employee, SalaryStructure, PayrollRun, Payslip, EmployeeTaxDeclaration, Contractor, ContractorPayment, LeaveRequest, SalaryAdvance
from app.models.tenant import Tenant
from app.models.ledger import ChartOfAccounts, JournalEntry, JournalLine
from app.models.tds import TDSDeduction
from app.services.ledger_service import LedgerService
from app.services.pdf_service import PDFService
from app.schemas.payroll import QuickContractorPaymentRequest


def round_curr(val: Any) -> Decimal:
    """Rounds an amount to 2 decimal places using Banker's Rounding (ROUND_HALF_EVEN)."""
    d = Decimal(str(val or 0.0))
    return d.quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN)


class PayrollService:

    @staticmethod
    def calculate_hra_exemption(
        annual_basic: Decimal,
        annual_hra_received: Decimal,
        annual_rent_paid: Decimal,
        is_metro_city: bool = False,
    ) -> Decimal:
        """Section 10(13A) HRA exemption: min(HRA received, Rent - 10% Basic, 50%/40% Basic)."""
        if annual_rent_paid <= Decimal("0.00") or annual_hra_received <= Decimal("0.00"):
            return Decimal("0.00")
        excess_rent = max(Decimal("0.00"), annual_rent_paid - (annual_basic * Decimal("0.10")))
        metro_pct = Decimal("0.50") if is_metro_city else Decimal("0.40")
        metro_cap = annual_basic * metro_pct
        return round_curr(min(annual_hra_received, excess_rent, metro_cap))

    @staticmethod
    def _apply_surcharge_with_marginal_relief(
        base_tax: Decimal,
        taxable_income: Decimal,
        thresholds: List[Tuple[Decimal, Decimal]],
        tax_at_threshold_fn: Optional[Any] = None,
    ) -> Decimal:
        """Applies Indian Income Tax surcharge with exact marginal relief at each threshold."""
        if base_tax <= Decimal("0.00"):
            return Decimal("0.00")
        applicable_rate = Decimal("0.00")
        crossed_threshold = Decimal("0.00")
        prev_rate = Decimal("0.00")
        for idx, (limit, rate) in enumerate(thresholds):
            if taxable_income > limit:
                applicable_rate = rate
                crossed_threshold = limit
                prev_rate = thresholds[idx + 1][1] if (idx + 1) < len(thresholds) else Decimal("0.00")
                break
        if applicable_rate == Decimal("0.00"):
            return Decimal("0.00")
        raw_surcharge = base_tax * applicable_rate
        excess_income = taxable_income - crossed_threshold
        if tax_at_threshold_fn is not None:
            base_at_thresh = tax_at_threshold_fn(crossed_threshold)
            total_at_thresh = base_at_thresh * (Decimal("1.00") + prev_rate)
            max_total_tax = total_at_thresh + excess_income
            if (base_tax + raw_surcharge) > max_total_tax:
                return round_curr(max(Decimal("0.00"), max_total_tax - base_tax))
        elif raw_surcharge > excess_income:
            return round_curr(excess_income)
        return round_curr(raw_surcharge)

    @staticmethod
    def compute_annual_income_tax(
        projected_annual_gross: Decimal,
        regime: str = "new_115bac",
        verified_80c: Decimal = Decimal("0.00"),
        verified_80d: Decimal = Decimal("0.00"),
        verified_24b: Decimal = Decimal("0.00"),
        hra_exemption: Decimal = Decimal("0.00"),
        professional_tax: Decimal = Decimal("0.00"),
    ) -> Dict[str, Decimal]:
        """
        Canonical Section 192 income tax engine shared by monthly TDS and Form 16.
        Supports Finance Act 2025 New Regime (Sec 115BAC) and Old Regime with surcharge & marginal relief.
        """
        gross = max(Decimal("0.00"), Decimal(str(projected_annual_gross or "0.00")))
        if regime == "new_115bac":
            std_deduction = min(gross, Decimal("75000.00"))
            hra_ded = Decimal("0.00")
            pt_ded = Decimal("0.00")
            via_ded = Decimal("0.00")
            taxable_income = max(Decimal("0.00"), gross - std_deduction)

            orig_taxable = taxable_income
            t = taxable_income
            slab_tax = Decimal("0.00")
            if t > Decimal("2400000.00"):
                slab_tax += (t - Decimal("2400000.00")) * Decimal("0.30")
                t = Decimal("2400000.00")
            if t > Decimal("2000000.00"):
                slab_tax += (t - Decimal("2000000.00")) * Decimal("0.25")
                t = Decimal("2000000.00")
            if t > Decimal("1600000.00"):
                slab_tax += (t - Decimal("1600000.00")) * Decimal("0.20")
                t = Decimal("1600000.00")
            if t > Decimal("1200000.00"):
                slab_tax += (t - Decimal("1200000.00")) * Decimal("0.15")
                t = Decimal("1200000.00")
            if t > Decimal("800000.00"):
                slab_tax += (t - Decimal("800000.00")) * Decimal("0.10")
                t = Decimal("800000.00")
            if t > Decimal("400000.00"):
                slab_tax += (t - Decimal("400000.00")) * Decimal("0.05")

            if orig_taxable <= Decimal("1200000.00"):
                rebate_87a = round_curr(slab_tax)
                tax_after_rebate = Decimal("0.00")
            else:
                # Section 87A marginal relief just above Rs 12,00,000
                capped_tax = min(slab_tax, orig_taxable - Decimal("1200000.00"))
                rebate_87a = round_curr(max(Decimal("0.00"), slab_tax - capped_tax))
                tax_after_rebate = capped_tax

            surcharge = PayrollService._apply_surcharge_with_marginal_relief(
                tax_after_rebate,
                orig_taxable,
                [
                    (Decimal("20000000.00"), Decimal("0.25")),
                    (Decimal("10000000.00"), Decimal("0.15")),
                    (Decimal("5000000.00"), Decimal("0.10")),
                ],
            )
            cess = round_curr((tax_after_rebate + surcharge) * Decimal("0.04"))
            total_tax = round_curr(tax_after_rebate + surcharge + cess)
        else:
            std_deduction = min(gross, Decimal("50000.00"))
            hra_ded = min(max(Decimal("0.00"), gross - std_deduction), max(Decimal("0.00"), hra_exemption))
            pt_ded = min(max(Decimal("0.00"), gross - std_deduction - hra_ded), max(Decimal("0.00"), professional_tax))
            ded_80c = min(max(Decimal("0.00"), verified_80c), Decimal("150000.00"))
            ded_80d = min(max(Decimal("0.00"), verified_80d), Decimal("50000.00"))
            ded_24b = min(max(Decimal("0.00"), verified_24b), Decimal("200000.00"))
            via_ded = ded_80c + ded_80d + ded_24b

            taxable_income = max(Decimal("0.00"), gross - std_deduction - hra_ded - pt_ded - via_ded)
            orig_taxable = taxable_income
            t = taxable_income
            slab_tax = Decimal("0.00")
            if t > Decimal("1000000.00"):
                slab_tax += (t - Decimal("1000000.00")) * Decimal("0.30")
                t = Decimal("1000000.00")
            if t > Decimal("500000.00"):
                slab_tax += (t - Decimal("500000.00")) * Decimal("0.20")
                t = Decimal("500000.00")
            if t > Decimal("250000.00"):
                slab_tax += (t - Decimal("250000.00")) * Decimal("0.05")

            if orig_taxable <= Decimal("500000.00"):
                rebate_87a = round_curr(min(slab_tax, Decimal("12500.00")))
                tax_after_rebate = max(Decimal("0.00"), slab_tax - rebate_87a)
            else:
                rebate_87a = Decimal("0.00")
                tax_after_rebate = slab_tax

            surcharge = PayrollService._apply_surcharge_with_marginal_relief(
                tax_after_rebate,
                orig_taxable,
                [
                    (Decimal("50000000.00"), Decimal("0.37")),
                    (Decimal("20000000.00"), Decimal("0.25")),
                    (Decimal("10000000.00"), Decimal("0.15")),
                    (Decimal("5000000.00"), Decimal("0.10")),
                ],
            )
            cess = round_curr((tax_after_rebate + surcharge) * Decimal("0.04"))
            total_tax = round_curr(tax_after_rebate + surcharge + cess)

        return {
            "standard_deduction": round_curr(std_deduction),
            "hra_exemption": round_curr(hra_ded),
            "professional_tax_deduction": round_curr(pt_ded),
            "chapter_via_total": round_curr(via_ded),
            "taxable_income": round_curr(orig_taxable),
            "slab_tax": round_curr(slab_tax),
            "rebate_87a": round_curr(rebate_87a),
            "surcharge": round_curr(surcharge),
            "cess": round_curr(cess),
            "total_tax": round_curr(total_tax),
        }

    @staticmethod
    def calculate_statutory_tds_192(
        projected_annual_gross: Decimal,
        regime: str = "new_115bac",
        verified_80c: Decimal = Decimal("0.00"),
        verified_80d: Decimal = Decimal("0.00"),
        verified_24b: Decimal = Decimal("0.00"),
        hra_exemption: Decimal = Decimal("0.00"),
        professional_tax: Decimal = Decimal("0.00"),
    ) -> Decimal:
        """
        Calculates annual TDS on Salaries under Section 192 of Income Tax Act, 1961.
        Returns the annualized tax amount (including surcharge and 4% Health & Education Cess).
        """
        return PayrollService.compute_annual_income_tax(
            projected_annual_gross=projected_annual_gross,
            regime=regime,
            verified_80c=verified_80c,
            verified_80d=verified_80d,
            verified_24b=verified_24b,
            hra_exemption=hra_exemption,
            professional_tax=professional_tax,
        )["total_tax"]

    @staticmethod
    def calculate_professional_tax(
        gross_earnings: Decimal,
        state: str = "Karnataka",
        month: int = 4,
        gender: Optional[str] = None,
    ) -> Decimal:
        """Calculates State-Specific Professional Tax (PT) across Indian states."""
        state_clean = (state or "Karnataka").strip().lower()
        is_female = (gender or "").strip().lower() in ("female", "f", "woman")

        if "karnataka" in state_clean:
            return Decimal("200.00") if gross_earnings >= Decimal("25000.00") else Decimal("0.00")
        elif "maharashtra" in state_clean:
            if is_female and gross_earnings <= Decimal("25000.00"):
                return Decimal("0.00")
            if gross_earnings > Decimal("10000.00"):
                return Decimal("300.00") if month == 2 else Decimal("200.00")
            elif gross_earnings > Decimal("7500.00"):
                return Decimal("175.00")
            return Decimal("0.00")
        elif "west bengal" in state_clean:
            if gross_earnings > Decimal("40000.00"):
                return Decimal("200.00")
            elif gross_earnings > Decimal("25000.00"):
                return Decimal("150.00")
            elif gross_earnings > Decimal("15000.00"):
                return Decimal("130.00")
            elif gross_earnings > Decimal("10000.00"):
                return Decimal("110.00")
            return Decimal("0.00")
        elif "telangana" in state_clean or "andhra" in state_clean:
            if gross_earnings > Decimal("20000.00"):
                return Decimal("200.00")
            elif gross_earnings > Decimal("15000.00"):
                return Decimal("150.00")
            return Decimal("0.00")
        elif "gujarat" in state_clean:
            return Decimal("200.00") if gross_earnings >= Decimal("12000.00") else Decimal("0.00")
        elif "tamil nadu" in state_clean or "kerala" in state_clean:
            return Decimal("208.00") if gross_earnings >= Decimal("25000.00") else Decimal("0.00")
        elif any(s in state_clean for s in ("delhi", "haryana", "rajasthan", "uttar pradesh", "punjab", "uttarakhand", "himachal", "goa")):
            return Decimal("0.00")
        else:
            # Do not erroneously apply Karnataka PT to unmapped states
            return Decimal("0.00")

    @staticmethod
    def calculate_fnf_settlement(
        employee: Employee,
        structure: SalaryStructure,
        exit_date: date,
        unavailed_leave_days: Decimal = Decimal("0.00"),
        notice_recovery_days: Decimal = Decimal("0.00"),
        outstanding_advance_balance: Decimal = Decimal("0.00"),
    ) -> Dict[str, Any]:
        """Computes Full & Final (F&F) Gratuity (15/26, >=5 yrs), Leave Encashment, and Notice Recovery."""
        doj = employee.date_of_joining or exit_date
        total_days_service = max(0, (exit_date - doj).days)
        completed_years = total_days_service // 365
        if (total_days_service % 365) >= 240:
            completed_years += 1
        m_basic = Decimal(str(structure.monthly_basic or 0))
        m_da = Decimal(str(structure.monthly_da or 0))
        m_gross = Decimal(str(structure.monthly_gross or 0))

        gratuity = (
            round_curr(((m_basic + m_da) * Decimal("15") / Decimal("26")) * Decimal(str(completed_years)))
            if completed_years >= 5
            else Decimal("0.00")
        )
        gratuity_exempt = min(gratuity, Decimal("2000000.00"))
        leave_encashment = round_curr(max(Decimal("0.00"), unavailed_leave_days) * (m_basic / Decimal("26")))
        leave_encashment_exempt = min(leave_encashment, Decimal("2500000.00"))
        notice_recovery = round_curr(max(Decimal("0.00"), notice_recovery_days) * (m_gross / Decimal("30")))
        net_adj = gratuity + leave_encashment - notice_recovery - max(Decimal("0.00"), outstanding_advance_balance)
        return {
            "completed_years_service": completed_years,
            "gratuity_amount": gratuity,
            "gratuity_tax_exempt": gratuity_exempt,
            "leave_encashment_amount": leave_encashment,
            "notice_recovery_amount": notice_recovery,
            "outstanding_advance_balance": round_curr(outstanding_advance_balance),
            "net_fnf_settlement_adjustment": round_curr(net_adj),
        }

    @staticmethod
    def calculate_employee_payslip(
        employee: Employee,
        structure: SalaryStructure,
        total_days: int = 30,
        paid_days: Decimal = Decimal("30.00"),
        loss_of_pay_days: Decimal = Decimal("0.00"),
        month: int = 4,
        year: int = 2026,
        tax_declaration: Optional[EmployeeTaxDeclaration] = None,
        bonus_or_arrears: Decimal = Decimal("0.00"),
        reimbursement_amount: Decimal = Decimal("0.00"),
        is_final_settlement: bool = False,
        gratuity_amount: Decimal = Decimal("0.00"),
        leave_encashment_amount: Decimal = Decimal("0.00"),
        advance_emi_deducted: Decimal = Decimal("0.00"),
        notice_recovery_amount: Decimal = Decimal("0.00"),
    ) -> Dict[str, Decimal]:
        """
        Calculates itemized payslip components with proration, EPF, ESI, PT, and Section 192 TDS.
        """
        proration = Decimal(str(paid_days)) / Decimal(str(total_days))

        # 1. Earned Components
        m_basic = Decimal(str(structure.monthly_basic or "0.00"))
        m_hra = Decimal(str(structure.monthly_hra or "0.00"))
        m_da = Decimal(str(structure.monthly_da or "0.00"))
        m_conv = Decimal(str(structure.monthly_conveyance or "0.00"))
        m_med = Decimal(str(structure.monthly_medical_allowance or "0.00"))
        m_spec = Decimal(str(structure.monthly_special_allowance or "0.00"))

        basic_earned = round_curr(m_basic * proration)
        hra_earned = round_curr(m_hra * proration)
        da_earned = round_curr(m_da * proration)
        conveyance_earned = round_curr(m_conv * proration)
        med_earned = round_curr(m_med * proration)
        special_allowance_earned = round_curr(m_spec * proration)

        bonus_val = round_curr(Decimal(str(bonus_or_arrears or "0.00")))
        reimb_val = round_curr(Decimal(str(reimbursement_amount or "0.00")))
        gross_earnings = basic_earned + hra_earned + da_earned + conveyance_earned + med_earned + special_allowance_earned + bonus_val

        # 2. Provident Fund (EPF Act, 1952) with Age-58 EPS stop
        pf_wages = basic_earned + da_earned
        age_years = 0
        if employee.date_of_birth:
            ref_date = date(year, month, 1)
            age_years = ref_date.year - employee.date_of_birth.year - (
                (ref_date.month, ref_date.day) < (employee.date_of_birth.month, employee.date_of_birth.day)
            )
        if employee.pf_opt_out:
            emp_pf = Decimal("0.00")
            empr_pf = Decimal("0.00")
            empr_eps = Decimal("0.00")
            empr_edli = Decimal("0.00")
        else:
            if employee.is_pf_capped:
                effective_pf_wage = min(pf_wages, round_curr(Decimal("15000.00") * proration))
            else:
                effective_pf_wage = pf_wages

            emp_pf = round_curr(effective_pf_wage * Decimal("0.12"))
            # EPS stops at age 58 (full 12% employer share goes to EPF)
            if age_years >= 58:
                empr_eps = Decimal("0.00")
            else:
                eps_limit = round_curr(Decimal("1250.00") * proration)
                empr_eps = min(round_curr(effective_pf_wage * Decimal("0.0833")), eps_limit)
            empr_pf = emp_pf - empr_eps

            edli_limit = round_curr(Decimal("75.00") * proration)
            empr_edli = min(round_curr(effective_pf_wage * Decimal("0.005")), edli_limit)

        # 3. Employee State Insurance (ESI Act, 1948) with 6-month contribution lock & Reg 31 ceil rounding
        base_monthly_gross = Decimal(str(structure.monthly_gross or gross_earnings))
        if employee.is_esi_eligible and (gross_earnings <= Decimal("21000.00") or base_monthly_gross <= Decimal("21000.00")):
            emp_esi = Decimal(str(math.ceil(float(gross_earnings * Decimal("0.0075")))))
            empr_esi = Decimal(str(math.ceil(float(gross_earnings * Decimal("0.0325")))))
        else:
            emp_esi = Decimal("0.00")
            empr_esi = Decimal("0.00")

        # 4. Professional Tax (with gender exemption support)
        pt = PayrollService.calculate_professional_tax(gross_earnings, employee.pt_state, month, getattr(employee, "gender", None))

        # 5. TDS Section 192: annualize recurring salary x12, and withhold 100% of incremental tax on one-time bonus/taxable F&F in this month
        grat_amt = round_curr(Decimal(str(gratuity_amount or "0.00")))
        leave_enc = round_curr(Decimal(str(leave_encashment_amount or "0.00")))
        taxable_fnf = max(Decimal("0.00"), grat_amt - Decimal("2000000.00")) + max(Decimal("0.00"), leave_enc - Decimal("2500000.00"))

        recurring_gross = max(Decimal("0.00"), gross_earnings - bonus_val)
        projected_annual_recurring = recurring_gross * Decimal("12")
        projected_annual_with_onetime = projected_annual_recurring + bonus_val + taxable_fnf
        v_80c = (Decimal(str(tax_declaration.sec_80c_total_verified)) if tax_declaration else Decimal("0.00")) + (emp_pf * Decimal("12"))
        v_80d = Decimal(str((tax_declaration.sec_80d_self_family + tax_declaration.sec_80d_parents))) if tax_declaration else Decimal("0.00")
        v_24b = Decimal(str(tax_declaration.sec_24b_home_loan_interest)) if tax_declaration else Decimal("0.00")
        hra_ex = Decimal("0.00")
        if employee.tax_regime == "old_regime" and tax_declaration and Decimal(str(tax_declaration.annual_rent_paid or 0)) > Decimal("0.00"):
            annual_rent = Decimal(str(tax_declaration.annual_rent_paid or 0))
            if annual_rent <= Decimal("100000.00") or (tax_declaration.landlord_pan and len(tax_declaration.landlord_pan.strip()) == 10):
                hra_ex = PayrollService.calculate_hra_exemption(
                    annual_basic=m_basic * Decimal("12"),
                    annual_hra_received=m_hra * Decimal("12"),
                    annual_rent_paid=annual_rent,
                    is_metro_city=bool(tax_declaration.is_metro_city),
                )

        annual_tds_recurring = PayrollService.calculate_statutory_tds_192(
            projected_annual_gross=projected_annual_recurring,
            regime=employee.tax_regime,
            verified_80c=v_80c,
            verified_80d=v_80d,
            verified_24b=v_24b,
            hra_exemption=hra_ex,
            professional_tax=pt * Decimal("12"),
        )
        if bonus_val > Decimal("0.00") or taxable_fnf > Decimal("0.00"):
            annual_tds_total = PayrollService.calculate_statutory_tds_192(
                projected_annual_gross=projected_annual_with_onetime,
                regime=employee.tax_regime,
                verified_80c=v_80c,
                verified_80d=v_80d,
                verified_24b=v_24b,
                hra_exemption=hra_ex,
                professional_tax=pt * Decimal("12"),
            )
            incremental_onetime_tds = max(Decimal("0.00"), annual_tds_total - annual_tds_recurring)
            months_in_fy = Decimal("12")
            monthly_tds = round_curr(annual_tds_recurring / months_in_fy) + round_curr(incremental_onetime_tds)
        else:
            months_in_fy = Decimal("12")
            monthly_tds = round_curr(annual_tds_recurring / months_in_fy)

        # 6. Deductions & Net Pay
        lwf = Decimal("0.00")
        adv_emi = round_curr(Decimal(str(advance_emi_deducted or "0.00")))
        notice_rec = round_curr(Decimal(str(notice_recovery_amount or "0.00")))
        grat_amt = round_curr(Decimal(str(gratuity_amount or "0.00")))
        leave_enc = round_curr(Decimal(str(leave_encashment_amount or "0.00")))

        other_deductions = adv_emi + notice_rec
        total_deductions = emp_pf + emp_esi + pt + monthly_tds + lwf + other_deductions
        net_salary = gross_earnings - total_deductions + reimb_val + grat_amt + leave_enc

        return {
            "basic_earned": basic_earned,
            "hra_earned": hra_earned,
            "da_earned": da_earned,
            "conveyance_earned": conveyance_earned,
            "special_allowance_earned": special_allowance_earned,
            "bonus_or_arrears": bonus_val,
            "reimbursement_amount": reimb_val,
            "is_final_settlement": is_final_settlement,
            "gratuity_amount": grat_amt,
            "leave_encashment_amount": leave_enc,
            "advance_emi_deducted": adv_emi,
            "notice_recovery_amount": notice_rec,
            "gross_earnings": gross_earnings,
            "employee_pf": emp_pf,
            "employee_esi": emp_esi,
            "professional_tax": pt,
            "tds_deducted": monthly_tds,
            "lwf_deducted": lwf,
            "other_deductions": other_deductions,
            "total_deductions": total_deductions,
            "net_salary": net_salary,
            "employer_pf": empr_pf,
            "employer_eps": empr_eps,
            "employer_esi": empr_esi,
            "employer_edli": empr_edli,
            "paid_days": paid_days,
            "loss_of_pay_days": loss_of_pay_days,
            "total_days": Decimal(str(total_days))
        }

    @staticmethod
    async def calculate_payroll_run(session: AsyncSession, run_id: uuid.UUID) -> PayrollRun:
        """
        Executes monthly payroll computation for all active employees and generates itemized payslips.
        """
        stmt = select(PayrollRun).where(PayrollRun.id == run_id)
        res = await session.execute(stmt)
        run = res.scalar_one_or_none()
        if not run:
            raise ValueError(f"PayrollRun with ID {run_id} not found.")

        if run.status in ["locked", "disbursed", "sealed"]:
            raise ValueError(f"Cannot recalculate payroll run in '{run.status}' state.")

        # Load active employees for tenant
        emp_stmt = select(Employee).where(
            and_(
                Employee.tenant_id == run.tenant_id,
                Employee.status.in_(["active", "on_notice"])
            )
        )
        emp_res = await session.execute(emp_stmt)
        employees = emp_res.scalars().all()

        # Snapshot existing inline adjustments before recalculating payslips (FS-PAY-01)
        existing_payslips_stmt = select(Payslip).where(Payslip.payroll_run_id == run.id)
        existing_payslips = (await session.execute(existing_payslips_stmt)).scalars().all()
        prior_adjustments: Dict[uuid.UUID, Dict[str, Any]] = {}
        for p in existing_payslips:
            prior_adjustments[p.employee_id] = {
                "loss_of_pay_days": Decimal(str(p.loss_of_pay_days or 0)),
                "bonus_or_arrears": Decimal(str(p.bonus_or_arrears or 0)),
                "reimbursement_amount": Decimal(str(getattr(p, "reimbursement_amount", 0) or 0)),
                "is_final_settlement": bool(getattr(p, "is_final_settlement", False)),
            }
            await session.delete(p)
        await session.flush()

        tot_employees = 0
        tot_gross = Decimal("0.00")
        tot_deductions = Decimal("0.00")
        tot_net = Decimal("0.00")
        tot_empr_pf = Decimal("0.00")
        tot_empr_esi = Decimal("0.00")
        tot_tds = Decimal("0.00")
        tot_pt = Decimal("0.00")

        # Determine total days in month
        import calendar
        _, total_days = calendar.monthrange(run.year, run.month)

        # RES-PERF-01: Batch-load active SalaryStructure and EmployeeTaxDeclaration for all employees
        emp_ids = [emp.id for emp in employees]
        structures_by_emp: Dict[uuid.UUID, SalaryStructure] = {}
        tax_decl_by_emp: Dict[uuid.UUID, EmployeeTaxDeclaration] = {}
        if emp_ids:
            all_structs = (await session.execute(
                select(SalaryStructure).where(
                    and_(
                        SalaryStructure.employee_id.in_(emp_ids),
                        SalaryStructure.is_active == True,
                    )
                ).order_by(SalaryStructure.effective_from.desc())
            )).scalars().all()
            for st in all_structs:
                if st.employee_id not in structures_by_emp:
                    structures_by_emp[st.employee_id] = st

            all_tax_decls = (await session.execute(
                select(EmployeeTaxDeclaration).where(
                    and_(
                        EmployeeTaxDeclaration.employee_id.in_(emp_ids),
                        EmployeeTaxDeclaration.fiscal_year == run.fiscal_year,
                    )
                )
            )).scalars().all()
            for td in all_tax_decls:
                if td.employee_id not in tax_decl_by_emp:
                    tax_decl_by_emp[td.employee_id] = td

        month_start = date(run.year, run.month, 1)
        month_end = date(run.year, run.month, total_days)
        leave_lop_by_emp: Dict[uuid.UUID, Decimal] = {}
        advances_by_emp: Dict[uuid.UUID, Decimal] = {}
        if emp_ids:
            all_leaves = (await session.execute(
                select(LeaveRequest).where(
                    and_(
                        LeaveRequest.tenant_id == run.tenant_id,
                        LeaveRequest.employee_id.in_(emp_ids),
                        LeaveRequest.status == "approved",
                        LeaveRequest.is_lop == True,
                        LeaveRequest.start_date <= month_end,
                        LeaveRequest.end_date >= month_start,
                    )
                )
            )).scalars().all()
            for lv in all_leaves:
                leave_lop_by_emp[lv.employee_id] = leave_lop_by_emp.get(lv.employee_id, Decimal("0.00")) + Decimal(str(lv.days or 0))

            all_advances = (await session.execute(
                select(SalaryAdvance).where(
                    and_(
                        SalaryAdvance.tenant_id == run.tenant_id,
                        SalaryAdvance.employee_id.in_(emp_ids),
                        SalaryAdvance.status == "active",
                        SalaryAdvance.remaining_balance > Decimal("0.00"),
                    )
                )
            )).scalars().all()
            for adv in all_advances:
                emi = min(Decimal(str(adv.monthly_emi)), Decimal(str(adv.remaining_balance)))
                advances_by_emp[adv.employee_id] = advances_by_emp.get(adv.employee_id, Decimal("0.00")) + emi

        for emp in employees:
            structure = structures_by_emp.get(emp.id)
            if not structure:
                continue

            tax_decl = tax_decl_by_emp.get(emp.id)

            # Preserve previously entered LOP, bonus, reimbursement, and F&F flags
            adj = prior_adjustments.get(emp.id, {})
            lop_days = adj.get("loss_of_pay_days", leave_lop_by_emp.get(emp.id, Decimal("0.00")))
            if lop_days == Decimal("0.00") and emp.id in leave_lop_by_emp:
                lop_days = leave_lop_by_emp[emp.id]
            bonus_amt = adj.get("bonus_or_arrears", Decimal("0.00"))
            reimb_amt = adj.get("reimbursement_amount", Decimal("0.00"))
            is_fnf = adj.get("is_final_settlement", False) or (getattr(run, "run_type", "regular") == "fnf")

            # Mid-month joiner / exit proration
            if emp.date_of_joining and emp.date_of_joining > month_end:
                continue
            if emp.date_of_exit and emp.date_of_exit < month_start:
                continue
            eff_start = max(month_start, emp.date_of_joining) if emp.date_of_joining else month_start
            eff_end = min(month_end, emp.date_of_exit) if emp.date_of_exit else month_end
            eligible_days = Decimal(str(max(0, (eff_end - eff_start).days + 1)))

            paid_days = max(Decimal("0.00"), eligible_days - lop_days)
            grat_amt = Decimal("0.00")
            if is_fnf:
                fnf_calc = PayrollService.calculate_fnf_settlement(
                    employee=emp,
                    structure=structure,
                    exit_date=emp.date_of_exit or month_end,
                )
                grat_amt = fnf_calc["gratuity_amount"]

            adv_emi = round_curr(advances_by_emp.get(emp.id, Decimal("0.00")))
            comp = PayrollService.calculate_employee_payslip(
                employee=emp,
                structure=structure,
                total_days=total_days,
                paid_days=paid_days,
                loss_of_pay_days=lop_days,
                month=run.month,
                year=run.year,
                tax_declaration=tax_decl,
                bonus_or_arrears=bonus_amt,
                reimbursement_amount=reimb_amt,
                is_final_settlement=is_fnf,
                gratuity_amount=grat_amt,
                advance_emi_deducted=adv_emi,
            )

            payslip = Payslip(
                id=uuid.uuid4(),
                tenant_id=run.tenant_id,
                payroll_run_id=run.id,
                employee_id=emp.id,
                payslip_number=f"SLIP-{run.run_number}-{emp.employee_code}",
                total_days=total_days,
                paid_days=comp["paid_days"],
                loss_of_pay_days=comp["loss_of_pay_days"],
                basic_earned=comp["basic_earned"],
                hra_earned=comp["hra_earned"],
                da_earned=comp["da_earned"],
                conveyance_earned=comp["conveyance_earned"],
                special_allowance_earned=comp["special_allowance_earned"],
                bonus_or_arrears=comp["bonus_or_arrears"],
                reimbursement_amount=comp.get("reimbursement_amount", reimb_amt),
                is_final_settlement=comp.get("is_final_settlement", is_fnf),
                gratuity_amount=comp.get("gratuity_amount", Decimal("0.00")),
                leave_encashment_amount=comp.get("leave_encashment_amount", Decimal("0.00")),
                advance_emi_deducted=comp.get("advance_emi_deducted", Decimal("0.00")),
                notice_recovery_amount=comp.get("notice_recovery_amount", Decimal("0.00")),
                gross_earnings=comp["gross_earnings"],
                employee_pf=comp["employee_pf"],
                employee_esi=comp["employee_esi"],
                professional_tax=comp["professional_tax"],
                tds_deducted=comp["tds_deducted"],
                lwf_deducted=comp["lwf_deducted"],
                other_deductions=comp["other_deductions"],
                total_deductions=comp["total_deductions"],
                net_salary=comp["net_salary"],
                employer_pf=comp["employer_pf"],
                employer_eps=comp["employer_eps"],
                employer_esi=comp["employer_esi"],
                employer_edli=comp["employer_edli"],
                payout_status="unpaid"
            )
            session.add(payslip)

            tot_employees += 1
            tot_gross += comp["gross_earnings"]
            tot_deductions += comp["total_deductions"]
            tot_net += comp["net_salary"]
            tot_empr_pf += (comp["employer_pf"] + comp["employer_eps"] + comp["employer_edli"])
            tot_empr_esi += comp["employer_esi"]
            tot_tds += comp["tds_deducted"]
            tot_pt += comp["professional_tax"]

        run.total_employees = tot_employees
        run.total_gross_pay = tot_gross
        run.total_deductions = tot_deductions
        run.total_net_pay = tot_net
        run.total_employer_pf = tot_empr_pf
        run.total_employer_esi = tot_empr_esi
        run.total_tds_192 = tot_tds
        run.total_pt = tot_pt
        run.status = "calculated"

        await session.flush()
        return run

    @staticmethod
    async def post_accrual_journal(
        session: AsyncSession,
        run_id: uuid.UUID,
        created_by_user_id: Optional[uuid.UUID] = None
    ) -> JournalEntry:
        """
        Posts Leg 1 (Month-End Salary Accrual) Journal Voucher to the General Ledger.
        Dr. 4020 Salaries & Wages Expense
        Dr. 4021 Employer Contribution to PF
        Dr. 4022 Employer Contribution to ESI
        Cr. 2070 Salaries & Wages Payable (Net Pay)
        Cr. 2071 Employee PF Payable
        Cr. 2072 Employer PF Payable
        Cr. 2073 Employee ESI Payable
        Cr. 2074 Employer ESI Payable
        Cr. 2075 Professional Tax Payable
        Cr. 2076 TDS Payable u/s 192 (Salaries)
        """
        stmt = select(PayrollRun).where(PayrollRun.id == run_id)
        res = await session.execute(stmt)
        run = res.scalar_one_or_none()
        if not run:
            raise ValueError(f"PayrollRun with ID {run_id} not found.")

        if run.accrual_journal_id:
            raise ValueError(f"PayrollRun {run.run_number} already has posted accrual journal {run.accrual_journal_id}.")

        if run.status == "pending_approval":
            raise ValueError(f"PayrollRun {run.run_number} is pending approval and must be approved by a Checker before locking.")
        if run.status == "draft":
            raise ValueError(f"PayrollRun {run.run_number} must be calculated before locking.")

        tenant_id = run.tenant_id

        # 1. Provision Accounts
        exp_salaries = await LedgerService.ensure_account(
            session, tenant_id, "4020", "Salaries, Wages & Allowances", "expense", "payroll", "debit"
        )
        exp_pf = await LedgerService.ensure_account(
            session, tenant_id, "4021", "Employer Contribution to Provident Fund", "expense", "payroll", "debit"
        )
        exp_esi = await LedgerService.ensure_account(
            session, tenant_id, "4022", "Employer Contribution to ESI", "expense", "payroll", "debit"
        )

        liab_net_salary = await LedgerService.ensure_account(
            session, tenant_id, "2070", "Salaries & Wages Payable", "liability", "current_liability", "credit"
        )
        liab_emp_pf = await LedgerService.ensure_account(
            session, tenant_id, "2071", "Employee Provident Fund (EPF) Payable", "liability", "tax_liability", "credit"
        )
        liab_empr_pf = await LedgerService.ensure_account(
            session, tenant_id, "2072", "Employer Provident Fund (EPF) Payable", "liability", "tax_liability", "credit"
        )
        liab_emp_esi = await LedgerService.ensure_account(
            session, tenant_id, "2073", "Employee State Insurance (ESIC) Payable", "liability", "tax_liability", "credit"
        )
        liab_empr_esi = await LedgerService.ensure_account(
            session, tenant_id, "2074", "Employer State Insurance (ESIC) Payable", "liability", "tax_liability", "credit"
        )
        liab_pt = await LedgerService.ensure_account(
            session, tenant_id, "2075", "Professional Tax (PT) Payable", "liability", "tax_liability", "credit"
        )
        liab_tds = await LedgerService.ensure_account(
            session, tenant_id, "2076", "TDS Payable u/s 192 (Salaries)", "liability", "tax_liability", "credit"
        )

        # Calculate aggregations from payslips to avoid float discrepancies
        payslips_stmt = select(Payslip).where(Payslip.payroll_run_id == run.id)
        payslips = (await session.execute(payslips_stmt)).scalars().all()

        sum_gross = sum(p.gross_earnings for p in payslips)
        sum_reimb = sum((getattr(p, "reimbursement_amount", None) or Decimal("0.00")) for p in payslips)
        sum_gratuity = sum((getattr(p, "gratuity_amount", None) or Decimal("0.00")) for p in payslips)
        sum_leave_enc = sum((getattr(p, "leave_encashment_amount", None) or Decimal("0.00")) for p in payslips)
        sum_adv_emi = sum((getattr(p, "advance_emi_deducted", None) or Decimal("0.00")) for p in payslips)
        sum_notice_rec = sum((getattr(p, "notice_recovery_amount", None) or Decimal("0.00")) for p in payslips)
        sum_net = sum(p.net_salary for p in payslips)
        sum_emp_pf = sum(p.employee_pf for p in payslips)
        epf_admin = PayrollService.calculate_epf_admin_charges(payslips)
        sum_empr_pf = sum(p.employer_pf + p.employer_eps + p.employer_edli for p in payslips) + epf_admin
        sum_emp_esi = sum(p.employee_esi for p in payslips)
        sum_empr_esi = sum(p.employer_esi for p in payslips)
        sum_pt = sum(p.professional_tax for p in payslips)
        sum_tds = sum(p.tds_deducted for p in payslips)

        # Create Journal Entry header
        import calendar
        _, last_day = calendar.monthrange(run.year, run.month)
        accrual_date = date(run.year, run.month, last_day)

        entry = JournalEntry(
            id=uuid.uuid4(),
            tenant_id=tenant_id,
            entry_number=f"JV-PAYROLL-{run.run_number}",
            entry_date=accrual_date,
            reference_type="payroll_run",
            reference_id=run.id,
            narration=f"Monthly Salary Accrual for {run.run_number} ({run.total_employees} employees)",
            status="posted",
            is_posted=True,
            created_by=created_by_user_id
        )
        session.add(entry)
        await session.flush()

        lines: List[JournalLine] = []

        # Debits
        lines.append(JournalLine(
            id=uuid.uuid4(),
            journal_entry_id=entry.id,
            tenant_id=tenant_id,
            account_id=exp_salaries.id,
            debit_amount=sum_gross,
            credit_amount=Decimal("0.00"),
            description=f"Gross Salaries & Allowances for {run.run_number}"
        ))

        if sum_reimb > Decimal("0.00"):
            exp_reimb = await LedgerService.ensure_account(
                session, tenant_id, "4090", "Employee Expense Reimbursements", "expense", "operating_expense", "debit"
            )
            lines.append(JournalLine(
                id=uuid.uuid4(),
                journal_entry_id=entry.id,
                tenant_id=tenant_id,
                account_id=exp_reimb.id,
                debit_amount=sum_reimb,
                credit_amount=Decimal("0.00"),
                description=f"Tax-Exempt Employee Reimbursements for {run.run_number}"
            ))

        if sum_empr_pf > Decimal("0.00"):
            lines.append(JournalLine(
                id=uuid.uuid4(),
                journal_entry_id=entry.id,
                tenant_id=tenant_id,
                account_id=exp_pf.id,
                debit_amount=sum_empr_pf,
                credit_amount=Decimal("0.00"),
                description=f"Employer PF/EPS/EDLI Expense for {run.run_number}"
            ))

        if sum_empr_esi > Decimal("0.00"):
            lines.append(JournalLine(
                id=uuid.uuid4(),
                journal_entry_id=entry.id,
                tenant_id=tenant_id,
                account_id=exp_esi.id,
                debit_amount=sum_empr_esi,
                credit_amount=Decimal("0.00"),
                description=f"Employer ESI Expense for {run.run_number}"
            ))

        # Credits
        lines.append(JournalLine(
            id=uuid.uuid4(),
            journal_entry_id=entry.id,
            tenant_id=tenant_id,
            account_id=liab_net_salary.id,
            debit_amount=Decimal("0.00"),
            credit_amount=sum_net,
            description=f"Net Salaries Payable for {run.run_number}"
        ))

        if sum_emp_pf > Decimal("0.00"):
            lines.append(JournalLine(
                id=uuid.uuid4(),
                journal_entry_id=entry.id,
                tenant_id=tenant_id,
                account_id=liab_emp_pf.id,
                debit_amount=Decimal("0.00"),
                credit_amount=sum_emp_pf,
                description=f"Employee PF Withheld for {run.run_number}"
            ))

        if sum_empr_pf > Decimal("0.00"):
            lines.append(JournalLine(
                id=uuid.uuid4(),
                journal_entry_id=entry.id,
                tenant_id=tenant_id,
                account_id=liab_empr_pf.id,
                debit_amount=Decimal("0.00"),
                credit_amount=sum_empr_pf,
                description=f"Employer PF Payable for {run.run_number}"
            ))

        if sum_emp_esi > Decimal("0.00"):
            lines.append(JournalLine(
                id=uuid.uuid4(),
                journal_entry_id=entry.id,
                tenant_id=tenant_id,
                account_id=liab_emp_esi.id,
                debit_amount=Decimal("0.00"),
                credit_amount=sum_emp_esi,
                description=f"Employee ESI Withheld for {run.run_number}"
            ))

        if sum_empr_esi > Decimal("0.00"):
            lines.append(JournalLine(
                id=uuid.uuid4(),
                journal_entry_id=entry.id,
                tenant_id=tenant_id,
                account_id=liab_empr_esi.id,
                debit_amount=Decimal("0.00"),
                credit_amount=sum_empr_esi,
                description=f"Employer ESI Payable for {run.run_number}"
            ))

        if sum_pt > Decimal("0.00"):
            lines.append(JournalLine(
                id=uuid.uuid4(),
                journal_entry_id=entry.id,
                tenant_id=tenant_id,
                account_id=liab_pt.id,
                debit_amount=Decimal("0.00"),
                credit_amount=sum_pt,
                description=f"Professional Tax Withheld for {run.run_number}"
            ))

        if sum_tds > Decimal("0.00"):
            lines.append(JournalLine(
                id=uuid.uuid4(),
                journal_entry_id=entry.id,
                tenant_id=tenant_id,
                account_id=liab_tds.id,
                debit_amount=Decimal("0.00"),
                credit_amount=sum_tds,
                description=f"TDS u/s 192 Withheld for {run.run_number}"
            ))

        if (sum_gratuity + sum_leave_enc) > Decimal("0.00"):
            lines.append(JournalLine(
                id=uuid.uuid4(),
                journal_entry_id=entry.id,
                tenant_id=tenant_id,
                account_id=exp_salaries.id,
                debit_amount=sum_gratuity + sum_leave_enc,
                credit_amount=Decimal("0.00"),
                description=f"F&F Gratuity & Leave Encashment for {run.run_number}",
            ))

        if sum_notice_rec > Decimal("0.00"):
            lines.append(JournalLine(
                id=uuid.uuid4(),
                journal_entry_id=entry.id,
                tenant_id=tenant_id,
                account_id=exp_salaries.id,
                debit_amount=Decimal("0.00"),
                credit_amount=sum_notice_rec,
                description=f"F&F Notice Period Recovery for {run.run_number}",
            ))

        if sum_adv_emi > Decimal("0.00"):
            acc_adv = await LedgerService.ensure_account(
                session, tenant_id, "1045", "Employee Salary Advances", "asset", "current_asset", "debit"
            )
            lines.append(JournalLine(
                id=uuid.uuid4(),
                journal_entry_id=entry.id,
                tenant_id=tenant_id,
                account_id=acc_adv.id,
                debit_amount=Decimal("0.00"),
                credit_amount=sum_adv_emi,
                description=f"Salary Advance EMI Recovery for {run.run_number}",
            ))
            for p in payslips:
                emi_amt = Decimal(str(getattr(p, "advance_emi_deducted", 0) or 0))
                if emi_amt > Decimal("0.00"):
                    adv_rows = (await session.execute(
                        select(SalaryAdvance).where(
                            and_(
                                SalaryAdvance.tenant_id == tenant_id,
                                SalaryAdvance.employee_id == p.employee_id,
                                SalaryAdvance.status == "active",
                            )
                        ).order_by(SalaryAdvance.created_at.asc())
                    )).scalars().all()
                    rem_to_apply = emi_amt
                    for adv in adv_rows:
                        if rem_to_apply <= Decimal("0.00"):
                            break
                        deduct = min(rem_to_apply, Decimal(str(adv.remaining_balance)))
                        adv.remaining_balance = Decimal(str(adv.remaining_balance)) - deduct
                        if adv.remaining_balance <= Decimal("0.00"):
                            adv.remaining_balance = Decimal("0.00")
                            adv.status = "closed"
                        rem_to_apply -= deduct

        # Enforce strict double-entry balance invariant
        total_debits = sum(line.debit_amount for line in lines)
        total_credits = sum(line.credit_amount for line in lines)
        diff = abs(total_debits - total_credits)
        if diff != Decimal("0.00"):
            raise ValueError(
                f"Double-Entry Imbalance in Payroll Accrual! Debits={total_debits}, Credits={total_credits}, Diff={diff}"
            )

        session.add_all(lines)

        # Record Section 192 TDSDeduction entries for Form 24Q & Form 16 Part A traceability
        if sum_tds > Decimal("0.00"):
            from app.services.tds_service import TDSService
            q_str = TDSService.get_quarter_for_date(accrual_date)
            emp_ids = [p.employee_id for p in payslips if p.tds_deducted > Decimal("0.00")]
            emp_map: Dict[uuid.UUID, Employee] = {}
            if emp_ids:
                emp_rows = (await session.execute(select(Employee).where(Employee.id.in_(emp_ids)))).scalars().all()
                emp_map = {e.id: e for e in emp_rows}
            for p in payslips:
                if p.tds_deducted > Decimal("0.00"):
                    emp_obj = emp_map.get(p.employee_id)
                    if not emp_obj:
                        continue
                    eff_rate = round_curr((p.tds_deducted / p.gross_earnings) * Decimal("100")) if p.gross_earnings > Decimal("0.00") else Decimal("0.00")
                    fy_norm = (run.fiscal_year or "").replace("FY ", "").strip()
                    if len(fy_norm) == 9 and fy_norm[4] == "-":
                        fy_norm = f"{fy_norm[:4]}-{fy_norm[7:9]}"
                    session.add(
                        TDSDeduction(
                            id=uuid.uuid4(),
                            tenant_id=tenant_id,
                            journal_entry_id=entry.id,
                            deductee_name=emp_obj.full_name,
                            deductee_pan=(emp_obj.pan_number or "PANNOTAVBL").strip().upper(),
                            deductee_type="NON_COMPANY",
                            section="192",
                            rate_percentage=eff_rate,
                            gross_amount=p.gross_earnings,
                            tds_amount=p.tds_deducted,
                            net_payable=p.net_salary,
                            deduction_date=accrual_date,
                            fiscal_year=fy_norm,
                            quarter=q_str,
                            status="PENDING_DEPOSIT",
                        )
                    )

        # Update run status and link journal
        run.accrual_journal_id = entry.id
        run.status = "locked"
        run.sealed_at = datetime.utcnow()
        run.sealed_by = created_by_user_id

        # Cryptographic audit hash
        audit_payload = f"{run.id}:{run.run_number}:{total_debits}:{total_credits}:{run.sealed_at.isoformat()}"
        run.sha256_audit_hash = hashlib.sha256(audit_payload.encode()).hexdigest()

        await session.flush()
        return entry

    @staticmethod
    async def post_disbursement_journal(
        session: AsyncSession,
        run_id: uuid.UUID,
        bank_account_code: str = "1010",
        payout_utr: Optional[str] = None,
        disbursement_date: Optional[date] = None,
        created_by_user_id: Optional[uuid.UUID] = None
    ) -> JournalEntry:
        """
        Posts Leg 2 (Salary Disbursement) Journal Voucher to the General Ledger.
        Dr. 2070 Salaries & Wages Payable = Net Pay
        Cr. 1010 Bank Current Account    = Net Pay
        """
        stmt = select(PayrollRun).where(PayrollRun.id == run_id)
        res = await session.execute(stmt)
        run = res.scalar_one_or_none()
        if not run:
            raise ValueError(f"PayrollRun with ID {run_id} not found.")

        if run.disbursement_journal_id:
            raise ValueError(f"PayrollRun {run.run_number} already has posted disbursement journal {run.disbursement_journal_id}.")

        if run.status != "locked":
            raise ValueError(f"PayrollRun must be in 'locked' status before disbursement (current status: '{run.status}').")

        tenant_id = run.tenant_id

        liab_net_salary = await LedgerService.ensure_account(
            session, tenant_id, "2070", "Salaries & Wages Payable", "liability", "current_liability", "credit"
        )
        bank_account = await LedgerService.ensure_account(
            session, tenant_id, bank_account_code, "Bank Current Account", "asset", "bank", "debit"
        )

        pay_date = disbursement_date or date.today()
        disburse_amount = run.total_net_pay

        entry = JournalEntry(
            id=uuid.uuid4(),
            tenant_id=tenant_id,
            entry_number=f"JV-DISBURSE-{run.run_number}",
            entry_date=pay_date,
            reference_type="payroll_disbursement",
            reference_id=run.id,
            narration=f"Salary Disbursement for {run.run_number} via Bank {bank_account_code} (UTR: {payout_utr or 'BATCH-CMS'})",
            status="posted",
            is_posted=True,
            created_by=created_by_user_id
        )
        session.add(entry)
        await session.flush()

        lines = [
            JournalLine(
                id=uuid.uuid4(),
                journal_entry_id=entry.id,
                tenant_id=tenant_id,
                account_id=liab_net_salary.id,
                debit_amount=disburse_amount,
                credit_amount=Decimal("0.00"),
                description=f"Clear Salaries Payable for {run.run_number}"
            ),
            JournalLine(
                id=uuid.uuid4(),
                journal_entry_id=entry.id,
                tenant_id=tenant_id,
                account_id=bank_account.id,
                debit_amount=Decimal("0.00"),
                credit_amount=disburse_amount,
                description=f"Bank Disbursement for {run.run_number}"
            )
        ]

        total_debits = sum(line.debit_amount for line in lines)
        total_credits = sum(line.credit_amount for line in lines)
        if total_debits != total_credits:
            raise ValueError(f"Imbalanced Disbursement Entry! Debits={total_debits}, Credits={total_credits}")

        session.add_all(lines)

        # Mark payslips as paid
        payslips_stmt = select(Payslip).where(Payslip.payroll_run_id == run.id)
        payslips = (await session.execute(payslips_stmt)).scalars().all()
        for p in payslips:
            p.payout_status = "paid"
            p.payout_date = pay_date
            if payout_utr:
                p.payout_utr = payout_utr

        run.disbursement_journal_id = entry.id
        run.status = "disbursed"

        await session.flush()
        return entry

    @staticmethod
    def calculate_epf_admin_charges(payslips: List[Payslip]) -> Decimal:
        """EPF Account 2 Admin Charges: 0.50% of total EPF wages, minimum Rs 500 when any PF contributor exists."""
        contributing = [p for p in payslips if p.employee_pf > Decimal("0.00") or p.employer_pf > Decimal("0.00")]
        if not contributing:
            return Decimal("0.00")
        total_epf_wages = sum(
            min(
                Decimal(str(p.basic_earned or 0)) + Decimal(str(p.da_earned or 0)),
                Decimal("15000.00") * (Decimal(str(p.paid_days or 0)) / Decimal(str(p.total_days or 30))),
            )
            if p.employee_pf <= Decimal("1800.00")
            else Decimal(str(p.basic_earned or 0)) + Decimal(str(p.da_earned or 0))
            for p in contributing
        )
        return max(Decimal("500.00"), round_curr(total_epf_wages * Decimal("0.005")))

    @staticmethod
    async def generate_epfo_ecr_txt(session: AsyncSession, run_id: uuid.UUID) -> str:
        """
        Generates the official EPFO Electronic Challan cum Return (ECR 2.0) text file.
        Field Delimiter: #~#
        11 Fields:
        1. UAN (12 digits)
        2. Member Name
        3. Gross Wages (Integer)
        4. EPF Wages (Capped at 15,000 if pf_capped)
        5. EPS Wages (Capped at 15,000 if pf_capped)
        6. EDLI Wages (Capped at 15,000 if pf_capped)
        7. EE Share Remitted (12% of EPF Wages)
        8. EPS Share Remitted (8.33% of EPS Wages, max 1,250)
        9. ER Share Remitted (EE Share - EPS Share)
        10. NCP Days (Non-Contributing Period / LOP Days)
        11. Refund of Advances (0)
        """
        stmt = (
            select(Payslip)
            .options(selectinload(Payslip.employee))
            .where(Payslip.payroll_run_id == run_id)
            .order_by(Payslip.payslip_number.asc())
        )
        res = await session.execute(stmt)
        payslips = res.scalars().all()

        lines: List[str] = []
        for p in payslips:
            emp = p.employee
            if emp.pf_opt_out or (p.employee_pf <= Decimal("0.00") and p.employer_pf <= Decimal("0.00")):
                continue

            if not emp.uan_number:
                raise ValueError(
                    f"Cannot generate EPFO ECR: Employee {emp.first_name} {emp.last_name} ({emp.employee_code}) has no UAN number configured."
                )
            uan = emp.uan_number.strip()
            name = f"{emp.first_name} {emp.last_name}".strip().upper()
            gross = int(round(float(p.gross_earnings)))
            pf_base = int(round(float((p.basic_earned or Decimal("0.00")) + (p.da_earned or Decimal("0.00")))))

            if emp.is_pf_capped:
                proration = float(p.paid_days) / float(p.total_days) if p.total_days > 0 else 1.0
                epf_wage = min(pf_base, int(round(15000.0 * proration)))
            else:
                epf_wage = pf_base

            proration = float(p.paid_days) / float(p.total_days) if p.total_days > 0 else 1.0
            wage_cap = int(round(15000.0 * proration))
            eps_wage = 0 if p.employer_eps <= Decimal("0.00") else min(epf_wage, wage_cap)
            edli_wage = min(epf_wage, wage_cap)

            ee_share = int(round(float(p.employee_pf)))
            eps_share = int(round(float(p.employer_eps)))
            er_share = int(round(float(p.employer_pf)))
            ncp_days = int(round(float(p.loss_of_pay_days)))
            refund = 0

            record = f"{uan}#~#{name}#~#{gross}#~#{epf_wage}#~#{eps_wage}#~#{edli_wage}#~#{ee_share}#~#{eps_share}#~#{er_share}#~#{ncp_days}#~#{refund}"
            lines.append(record)

        if not lines:
            return "# No PF Contributing Employees in this Payroll Run\n"

        return "\n".join(lines) + "\n"

    @staticmethod
    async def generate_esic_return_csv(session: AsyncSession, run_id: uuid.UUID) -> str:
        """
        Generates the official ESIC Monthly Return upload CSV file.
        Header:
        IP Number,IP Name,No of Days for which wages paid,Total Monthly Wages,Reason Code for Zero Working Days,Last Working Day
        """
        stmt = (
            select(Payslip)
            .options(selectinload(Payslip.employee))
            .where(Payslip.payroll_run_id == run_id)
            .order_by(Payslip.payslip_number.asc())
        )
        res = await session.execute(stmt)
        payslips = res.scalars().all()

        csv_rows = [
            "IP Number,IP Name,No of Days for which wages paid,Total Monthly Wages,Reason Code for Zero Working Days,Last Working Day"
        ]

        for p in payslips:
            emp = p.employee
            if not emp.is_esi_eligible and p.employee_esi <= Decimal("0.00") and p.employer_esi <= Decimal("0.00"):
                continue

            if not emp.esic_number:
                raise ValueError(
                    f"Cannot generate ESIC Return: Employee {emp.first_name} {emp.last_name} ({emp.employee_code}) has no ESIC IP number configured."
                )
            ip_number = emp.esic_number.strip()
            name = f"{emp.first_name} {emp.last_name}".strip()
            days = int(round(float(p.paid_days)))
            wages = int(round(float(p.gross_earnings)))
            reason = "0" if days > 0 else "1"
            last_day = emp.date_of_exit.strftime("%d/%m/%Y") if emp.date_of_exit else ""

            csv_rows.append(f'"{ip_number}","{name}",{days},{wages},"{reason}","{last_day}"')

        return "\n".join(csv_rows) + "\n"

    @staticmethod
    async def generate_pt_return_csv(session: AsyncSession, run_id: uuid.UUID) -> str:
        """
        Generates State-Wise Professional Tax (PT) Monthly Return summary CSV file.
        """
        stmt = (
            select(Payslip)
            .options(selectinload(Payslip.employee))
            .where(Payslip.payroll_run_id == run_id)
            .order_by(Payslip.payslip_number.asc())
        )
        res = await session.execute(stmt)
        payslips = res.scalars().all()

        csv_rows = [
            "State,Employee Code,Employee Name,PAN,Gross Earnings,Professional Tax Deducted"
        ]

        tot_gross = 0.0
        tot_pt = 0.0
        active_count = 0

        sorted_slips = sorted(payslips, key=lambda x: (x.employee.pt_state or "Karnataka", x.employee.employee_code))

        for p in sorted_slips:
            if p.professional_tax <= Decimal("0.00"):
                continue

            emp = p.employee
            state = emp.pt_state or "Karnataka"
            code = emp.employee_code
            name = f"{emp.first_name} {emp.last_name}".strip()
            pan = emp.pan_number
            gross = float(p.gross_earnings)
            pt = float(p.professional_tax)

            tot_gross += gross
            tot_pt += pt
            active_count += 1

            csv_rows.append(f'"{state}","{code}","{name}","{pan}",{gross:.2f},{pt:.2f}')

        csv_rows.append(f'"SUMMARY: ALL STATES","TOTAL COUNT: {active_count}","","",{tot_gross:.2f},{tot_pt:.2f}')
        return "\n".join(csv_rows) + "\n"

    @staticmethod
    async def calculate_form_16(
        session: AsyncSession,
        employee_id: uuid.UUID,
        fiscal_year: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Computes annual Form 16 Part A and Part B salary and TDS breakdown under Section 203 of Income-tax Act, 1961.
        """
        emp_stmt = select(Employee).options(selectinload(Employee.salary_structures)).where(Employee.id == employee_id)
        emp_res = await session.execute(emp_stmt)
        emp = emp_res.scalar_one_or_none()
        if not emp:
            raise ValueError(f"Employee with ID {employee_id} not found.")

        tenant_stmt = select(Tenant).where(Tenant.id == emp.tenant_id)
        tenant_res = await session.execute(tenant_stmt)
        tenant = tenant_res.scalar_one_or_none()

        ps_stmt = (
            select(Payslip)
            .join(PayrollRun, Payslip.payroll_run_id == PayrollRun.id)
            .where(Payslip.employee_id == employee_id)
        )
        if fiscal_year:
            ps_stmt = ps_stmt.where(PayrollRun.fiscal_year == fiscal_year)

        ps_res = await session.execute(ps_stmt)
        payslips = ps_res.scalars().all()

        active_fy = fiscal_year or "2026-27"
        if not fiscal_year and payslips:
            run_stmt = select(PayrollRun).where(PayrollRun.id == payslips[0].payroll_run_id)
            run_obj = (await session.execute(run_stmt)).scalar_one_or_none()
            if run_obj:
                active_fy = run_obj.fiscal_year

        try:
            start_yr = int(active_fy[:4])
            ay = f"{start_yr + 1}-{str(start_yr + 2)[2:]}"
        except Exception:
            ay = "2027-28"

        if payslips:
            gross_salary = sum(Decimal(str(p.gross_earnings)) for p in payslips)
            tot_pt = sum(Decimal(str(p.professional_tax)) for p in payslips)
            tot_pf = sum(Decimal(str(p.employee_pf)) for p in payslips)
            tot_tds = sum(Decimal(str(p.tds_deducted)) for p in payslips)
        else:
            struct = emp.active_salary_structure
            if struct:
                gross_salary = Decimal(str(struct.monthly_gross)) * Decimal("12")
                tot_pf = Decimal(str(struct.employer_pf_monthly)) * Decimal("12")
            else:
                gross_salary = Decimal("0.00")
                tot_pf = Decimal("0.00")
            tot_pt = Decimal("2400.00") if gross_salary >= Decimal("300000.00") else Decimal("0.00")
            tot_tds = Decimal("0.00")

        decl_stmt = select(EmployeeTaxDeclaration).where(
            and_(
                EmployeeTaxDeclaration.employee_id == employee_id,
                EmployeeTaxDeclaration.fiscal_year == active_fy
            )
        )
        decl = (await session.execute(decl_stmt)).scalars().first()

        regime = emp.tax_regime or "new_115bac"
        v_80c_val = Decimal(str(decl.sec_80c_total_verified if decl else 0.0)) + tot_pf
        v_80d_val = Decimal(str((decl.sec_80d_self_family + decl.sec_80d_parents) if decl else 0.0))
        v_24b_val = Decimal(str(decl.sec_24b_home_loan_interest if decl else 0.0))

        hra_ex = Decimal("0.00")
        if regime == "old_regime" and decl and Decimal(str(decl.annual_rent_paid or 0)) > Decimal("0.00"):
            annual_rent = Decimal(str(decl.annual_rent_paid or 0))
            if annual_rent <= Decimal("100000.00") or (decl.landlord_pan and len(decl.landlord_pan.strip()) == 10):
                annual_basic = sum(Decimal(str(p.basic_earned)) for p in payslips) if payslips else (
                    Decimal(str(emp.active_salary_structure.monthly_basic)) * Decimal("12") if emp.active_salary_structure else Decimal("0.00")
                )
                annual_hra = sum(Decimal(str(p.hra_earned)) for p in payslips) if payslips else (
                    Decimal(str(emp.active_salary_structure.monthly_hra)) * Decimal("12") if emp.active_salary_structure else Decimal("0.00")
                )
                hra_ex = PayrollService.calculate_hra_exemption(
                    annual_basic=annual_basic,
                    annual_hra_received=annual_hra,
                    annual_rent_paid=annual_rent,
                    is_metro_city=bool(decl.is_metro_city),
                )

        tax_breakdown = PayrollService.compute_annual_income_tax(
            projected_annual_gross=gross_salary,
            regime=regime,
            verified_80c=v_80c_val,
            verified_80d=v_80d_val,
            verified_24b=v_24b_val,
            hra_exemption=hra_ex,
            professional_tax=tot_pt,
        )
        std_ded = tax_breakdown["standard_deduction"]
        pt_ded = tax_breakdown["professional_tax_deduction"]
        via_ded = tax_breakdown["chapter_via_total"]
        net_sal_16 = max(Decimal("0.00"), gross_salary - std_ded - hra_ex - pt_ded)
        taxable_income = tax_breakdown["taxable_income"]
        rebate_87a = tax_breakdown["rebate_87a"]
        tax_on_income = tax_breakdown["slab_tax"] - rebate_87a + tax_breakdown["surcharge"]
        cess = tax_breakdown["cess"]
        annual_tax = tax_breakdown["total_tax"]

        final_tds = tot_tds if tot_tds > Decimal("0.00") else annual_tax

        # Fetch real Section 192 TDSDeduction / ITNS 281 challan records instead of synthetic Q1 placeholder
        from app.models.tds import TDSChallan
        fy_clean = active_fy.replace("FY ", "").strip()
        if len(fy_clean) == 9 and fy_clean[4] == "-":
            fy_short = f"{fy_clean[:4]}-{fy_clean[7:9]}"
            fy_long = fy_clean
        elif len(fy_clean) == 7 and fy_clean[4] == "-":
            fy_short = fy_clean
            fy_long = f"{fy_clean[:4]}-20{fy_clean[5:7]}"
        else:
            fy_short = fy_clean
            fy_long = fy_clean
        fy_variants = list({fy_short, fy_long, f"FY {fy_short}", f"FY {fy_long}"})

        tds_rows = (
            await session.execute(
                select(TDSDeduction).where(
                    and_(
                        TDSDeduction.tenant_id == emp.tenant_id,
                        TDSDeduction.deductee_pan == (emp.pan_number or "").strip().upper(),
                        TDSDeduction.section == "192",
                        TDSDeduction.fiscal_year.in_(fy_variants),
                    )
                ).order_by(TDSDeduction.quarter.asc())
            )
        ).scalars().all()
        challan_ids = [tr.tds_challan_id for tr in tds_rows if tr.tds_challan_id]
        challan_map: Dict[uuid.UUID, TDSChallan] = {}
        if challan_ids:
            ch_rows = (await session.execute(select(TDSChallan).where(TDSChallan.id.in_(challan_ids)))).scalars().all()
            challan_map = {c.id: c for c in ch_rows}

        oltas_challans: List[Dict[str, Any]] = []
        if tds_rows:
            q_map: Dict[str, Dict[str, Any]] = {}
            for tr in tds_rows:
                q_key = tr.quarter or "Q1"
                ch = challan_map.get(tr.tds_challan_id) if tr.tds_challan_id else None
                if q_key not in q_map:
                    q_map[q_key] = {
                        "quarter": q_key,
                        "receipt_no": ch.challan_serial_no if ch else "CHALLAN PENDING",
                        "bsr_code": ch.bsr_code if ch else None,
                        "challan_date": ch.payment_date.isoformat() if ch else None,
                        "oltas_status": "Matched" if ch else "Pending Deposit",
                        "amount_deducted": 0.0,
                        "amount_deposited": 0.0,
                    }
                q_map[q_key]["amount_deducted"] += float(tr.tds_amount or 0)
                if tr.status == "DEPOSITED":
                    q_map[q_key]["amount_deposited"] += float(tr.tds_amount or 0)
                if ch and not any(o["challan_serial_no"] == ch.challan_serial_no for o in oltas_challans):
                    oltas_challans.append({
                        "bsr_code": ch.bsr_code,
                        "payment_date": ch.payment_date.isoformat(),
                        "challan_serial_no": ch.challan_serial_no,
                        "status": "Matched",
                        "amount": float(ch.total_amount),
                    })
            quarters = list(q_map.values())
        else:
            q_buckets = {
                "Q1": {"quarter": "Q1 (Apr - Jun)", "receipt_no": "CHALLAN PENDING" if payslips else "NOT YET DEDUCTED", "oltas_status": "Pending Deposit" if payslips else "Nil", "amount_deducted": Decimal("0.00"), "amount_deposited": 0.0},
                "Q2": {"quarter": "Q2 (Jul - Sep)", "receipt_no": "CHALLAN PENDING" if payslips else "NOT YET DEDUCTED", "oltas_status": "Pending Deposit" if payslips else "Nil", "amount_deducted": Decimal("0.00"), "amount_deposited": 0.0},
                "Q3": {"quarter": "Q3 (Oct - Dec)", "receipt_no": "CHALLAN PENDING" if payslips else "NOT YET DEDUCTED", "oltas_status": "Pending Deposit" if payslips else "Nil", "amount_deducted": Decimal("0.00"), "amount_deposited": 0.0},
                "Q4": {"quarter": "Q4 (Jan - Mar)", "receipt_no": "CHALLAN PENDING" if payslips else "NOT YET DEDUCTED", "oltas_status": "Pending Deposit" if payslips else "Nil", "amount_deducted": Decimal("0.00"), "amount_deposited": 0.0},
            }
            if payslips:
                run_ids = list({p.payroll_run_id for p in payslips})
                run_rows = (await session.execute(select(PayrollRun).where(PayrollRun.id.in_(run_ids)))).scalars().all()
                run_month_map = {r.id: r.month for r in run_rows}
                for p in payslips:
                    m = run_month_map.get(p.payroll_run_id, 4)
                    qk = "Q1" if m in (4, 5, 6) else ("Q2" if m in (7, 8, 9) else ("Q3" if m in (10, 11, 12) else "Q4"))
                    q_buckets[qk]["amount_deducted"] += Decimal(str(p.tds_deducted or 0))
            quarters = [
                {**v, "amount_deducted": float(v["amount_deducted"])}
                for v in q_buckets.values()
            ]

        try:
            fy_s_yr = int(fy_short[:4])
            fy_start = date(fy_s_yr, 4, 1)
            fy_end = date(fy_s_yr + 1, 3, 31)
        except Exception:
            fy_start = date(2026, 4, 1)
            fy_end = date(2027, 3, 31)
        period_from = max(fy_start, emp.date_of_joining) if emp.date_of_joining else fy_start
        period_to = min(fy_end, emp.date_of_exit) if emp.date_of_exit else fy_end

        tenant_name = tenant.legal_name if tenant else "Company"
        tenant_pan = tenant.pan if tenant else "N/A"
        tenant_tan = ((tenant.statutory_profile or {}).get("tan") or getattr(tenant, "tan", None) or "N/A") if tenant else "N/A"
        tenant_addr = (tenant.registered_office or "N/A") if tenant else "N/A"
        cert_no = f"TRACES-{fy_short.replace('-', '')}-{(emp.pan_number or 'XXXXX')[:5]}"

        sec_80c_eff = Decimal("0.00") if regime == "new_115bac" else min(v_80c_val, Decimal("150000.00"))
        sec_80d_eff = Decimal("0.00") if regime == "new_115bac" else min(v_80d_val, Decimal("50000.00"))
        sec_24b_eff = Decimal("0.00") if regime == "new_115bac" else min(v_24b_val, Decimal("200000.00"))

        return {
            "traces_schema_version": "TRACES-FORM16-2025.1",
            "certificate_number": cert_no,
            "period_from": period_from.isoformat(),
            "period_to": period_to.isoformat(),
            "employee_id": str(employee_id),
            "employee_name": f"{emp.first_name} {emp.last_name}".strip(),
            "employee_code": emp.employee_code,
            "pan_number": emp.pan_number,
            "designation": emp.designation,
            "tenant_name": tenant_name,
            "tenant_pan": tenant_pan,
            "tenant_tan": tenant_tan,
            "tenant_address": tenant_addr,
            "fiscal_year": active_fy,
            "assessment_year": ay,
            "tax_regime": regime,
            "gross_salary": float(gross_salary),
            "hra_exemption_10_13a": float(hra_ex),
            "standard_deduction": float(std_ded),
            "professional_tax": float(pt_ded),
            "net_salary_under_sec_16": float(net_sal_16),
            "sec_80c_deduction": float(sec_80c_eff),
            "sec_80d_deduction": float(sec_80d_eff),
            "sec_24b_deduction": float(sec_24b_eff),
            "deductions_chapter_vi_a": float(via_ded),
            "total_taxable_income": float(taxable_income),
            "tax_on_total_income": float(tax_on_income),
            "rebate_87a": float(rebate_87a),
            "surcharge": float(tax_breakdown["surcharge"]),
            "health_and_education_cess": float(cess),
            "total_tax_payable": float(annual_tax),
            "total_tax_deducted": float(final_tds),
            "quarterly_tds_summary": quarters,
            "oltas_challans": oltas_challans,
        }

    @staticmethod
    async def generate_form_16_pdf_for_employee(
        session: AsyncSession,
        employee_id: uuid.UUID,
        fiscal_year: Optional[str] = None
    ) -> bytes:
        """
        Computes Form 16 and generates certified PDF byte stream.
        """
        data = await PayrollService.calculate_form_16(session, employee_id, fiscal_year)
        return PDFService.generate_form_16_pdf(data)

    # =========================================================================
    # CONTRACTORS & FREELANCERS MANAGEMENT (PHASE 3 / SECTION 194C & 194J)
    # =========================================================================

    @staticmethod
    async def onboard_contractor(
        session: AsyncSession,
        tenant_id: uuid.UUID,
        data: Any
    ) -> Contractor:
        """
        Onboards a new contractor or professional freelancer under Section 194C or 194J.
        """
        stmt = select(Contractor).where(
            and_(Contractor.tenant_id == tenant_id, Contractor.contractor_code == data.contractor_code)
        )
        existing = (await session.execute(stmt)).scalars().first()
        if existing:
            raise ValueError(f"Contractor with code {data.contractor_code} already exists for this tenant.")

        stmt_pan = select(Contractor).where(
            and_(Contractor.tenant_id == tenant_id, Contractor.pan_number == data.pan_number)
        )
        existing_pan = (await session.execute(stmt_pan)).scalars().first()
        if existing_pan:
            raise ValueError(f"Contractor with PAN {data.pan_number} already exists.")

        contractor = Contractor(
            id=uuid.uuid4(),
            tenant_id=tenant_id,
            contractor_code=data.contractor_code,
            name=data.name,
            contractor_type=data.contractor_type,
            pan_number=data.pan_number,
            gstin=data.gstin,
            tds_section=data.tds_section,
            tds_rate=Decimal(str(data.tds_rate or "2.00")),
            email=data.email,
            phone=data.phone,
            address=data.address,
            bank_name=data.bank_name,
            bank_account_number=data.bank_account_number,
            bank_ifsc_code=data.bank_ifsc_code,
            status=data.status or "active"
        )
        session.add(contractor)
        await session.commit()
        await session.refresh(contractor)
        return contractor

    @staticmethod
    async def get_contractors(
        session: AsyncSession,
        tenant_id: uuid.UUID
    ) -> List[Contractor]:
        stmt = select(Contractor).where(Contractor.tenant_id == tenant_id).order_by(Contractor.created_at.desc())
        result = await session.execute(stmt)
        return list(result.scalars().all())

    @staticmethod
    async def get_contractor(
        session: AsyncSession,
        tenant_id: uuid.UUID,
        contractor_id: uuid.UUID
    ) -> Optional[Contractor]:
        stmt = select(Contractor).where(
            and_(Contractor.tenant_id == tenant_id, Contractor.id == contractor_id)
        )
        result = await session.execute(stmt)
        return result.scalars().first()

    @staticmethod
    async def create_contractor_payment(
        session: AsyncSession,
        tenant_id: uuid.UUID,
        data: Any
    ) -> ContractorPayment:
        """
        Creates a contractor payment / invoice claim with statutory TDS calculation.
        TDS Rules:
        - 194C: 1% for Individual/HUF, 2% for Company/Firm.
        - 194J_TECH: 2% for Technical Services / Royalty.
        - 194J_PROF: 10% for Professional Services.
        - CBDT Circular 23/2017: TDS is calculated on gross amount EXCLUDING GST.
        """
        contractor = await PayrollService.get_contractor(session, tenant_id, data.contractor_id)
        if not contractor:
            raise ValueError(f"Contractor with ID {data.contractor_id} not found.")

        tds_sec = data.tds_section or contractor.tds_section or "194J_TECH"
        if data.tds_rate is not None:
            tds_rate = Decimal(str(data.tds_rate))
        else:
            if tds_sec == "194C":
                tds_rate = Decimal("1.00") if contractor.contractor_type == "individual_huf" else Decimal("2.00")
            elif tds_sec == "194J_PROF":
                tds_rate = Decimal("10.00")
            else:
                tds_rate = Decimal("2.00")

        gross_amt = round_curr(data.gross_amount)
        gst_rate = Decimal(str(data.gst_rate or "0.00"))
        gst_amt = round_curr(data.gst_amount) if (data.gst_amount and data.gst_amount > 0) else round_curr(gross_amt * (gst_rate / Decimal("100.00")))
        tds_amt = round_curr(gross_amt * (tds_rate / Decimal("100.00")))
        net_payable = round_curr(gross_amt + gst_amt - tds_amt)

        import random
        rand_suffix = f"{random.randint(100, 999)}"
        payment_num = f"CPAY-{data.invoice_date.year}-{rand_suffix}"

        payment = ContractorPayment(
            id=uuid.uuid4(),
            tenant_id=tenant_id,
            contractor_id=contractor.id,
            payment_number=payment_num,
            invoice_number=data.invoice_number,
            invoice_date=data.invoice_date,
            payment_date=data.payment_date,
            description=data.description,
            gross_amount=gross_amt,
            gst_rate=gst_rate,
            gst_amount=gst_amt,
            tds_section=tds_sec,
            tds_rate=tds_rate,
            tds_amount=tds_amt,
            net_payable=net_payable,
            status="pending"
        )
        session.add(payment)
        await session.commit()
        await session.refresh(payment)
        return payment

    @staticmethod
    async def get_contractor_payments(
        session: AsyncSession,
        tenant_id: uuid.UUID,
        contractor_id: Optional[uuid.UUID] = None
    ) -> List[ContractorPayment]:
        stmt = select(ContractorPayment).options(selectinload(ContractorPayment.contractor)).where(ContractorPayment.tenant_id == tenant_id)
        if contractor_id:
            stmt = stmt.where(ContractorPayment.contractor_id == contractor_id)
        stmt = stmt.order_by(ContractorPayment.created_at.desc())
        result = await session.execute(stmt)
        return list(result.scalars().all())

    @staticmethod
    async def get_contractor_payment(
        session: AsyncSession,
        tenant_id: uuid.UUID,
        payment_id: uuid.UUID
    ) -> Optional[ContractorPayment]:
        stmt = select(ContractorPayment).options(selectinload(ContractorPayment.contractor)).where(
            and_(ContractorPayment.tenant_id == tenant_id, ContractorPayment.id == payment_id)
        )
        result = await session.execute(stmt)
        return result.scalars().first()

    @staticmethod
    async def accrue_contractor_payment(
        session: AsyncSession,
        tenant_id: uuid.UUID,
        payment_id: uuid.UUID,
        user_id: Optional[uuid.UUID] = None
    ) -> ContractorPayment:
        payment = await PayrollService.get_contractor_payment(session, tenant_id, payment_id)
        if not payment:
            raise ValueError("Contractor payment record not found.")
        if payment.status in ["approved", "disbursed"]:
            raise ValueError(f"Contractor payment already in '{payment.status}' status.")

        contractor = await PayrollService.get_contractor(session, tenant_id, payment.contractor_id)
        c_name = contractor.name if contractor else "Contractor"

        # Resolve Accounts: both 194J and 194C contractor expenses map to 4040 (Professional & Contractor Fees), never 4020 (Employee Benefits)
        exp_code = "4040"
        tds_code = "2060" if "194J" in payment.tds_section else "2061"

        async def get_account(code: str) -> ChartOfAccounts:
            stmt = select(ChartOfAccounts).where(
                and_(ChartOfAccounts.tenant_id == tenant_id, ChartOfAccounts.code == code)
            )
            acc = (await session.execute(stmt)).scalars().first()
            if not acc:
                raise ValueError(f"Chart of Account {code} missing for tenant.")
            return acc

        acc_exp = await get_account(exp_code)
        acc_tds = await get_account(tds_code)
        acc_payable = await get_account("2040")

        entry = JournalEntry(
            id=uuid.uuid4(),
            tenant_id=tenant_id,
            entry_number=f"JV-CPAY-{payment.payment_number}",
            entry_date=payment.invoice_date,
            reference_type="contractor_payment",
            reference_id=payment.id,
            narration=f"Contractor Bill Accrual: {payment.description} - Inv #{payment.invoice_number} ({c_name})",
            status="posted",
            is_posted=True,
            created_by=user_id
        )
        session.add(entry)
        await session.flush()

        lines: List[JournalLine] = []

        lines.append(JournalLine(
            id=uuid.uuid4(),
            journal_entry_id=entry.id,
            tenant_id=tenant_id,
            account_id=acc_exp.id,
            debit_amount=payment.gross_amount,
            credit_amount=Decimal("0.00"),
            description=f"Contractor Expense - Inv #{payment.invoice_number}"
        ))

        if payment.gst_amount > Decimal("0.00"):
            acc_gst = await get_account("1030")
            lines.append(JournalLine(
                id=uuid.uuid4(),
                journal_entry_id=entry.id,
                tenant_id=tenant_id,
                account_id=acc_gst.id,
                debit_amount=payment.gst_amount,
                credit_amount=Decimal("0.00"),
                description=f"Input GST on Contractor Invoice #{payment.invoice_number}"
            ))

        if payment.tds_amount > Decimal("0.00"):
            lines.append(JournalLine(
                id=uuid.uuid4(),
                journal_entry_id=entry.id,
                tenant_id=tenant_id,
                account_id=acc_tds.id,
                debit_amount=Decimal("0.00"),
                credit_amount=payment.tds_amount,
                description=f"TDS u/s {payment.tds_section} @ {payment.tds_rate}% on Inv #{payment.invoice_number}"
            ))

        lines.append(JournalLine(
            id=uuid.uuid4(),
            journal_entry_id=entry.id,
            tenant_id=tenant_id,
            account_id=acc_payable.id,
            debit_amount=Decimal("0.00"),
            credit_amount=payment.net_payable,
            description=f"Payable to {c_name} for Inv #{payment.invoice_number}"
        ))

        tot_dr = sum(l.debit_amount for l in lines)
        tot_cr = sum(l.credit_amount for l in lines)
        if tot_dr != tot_cr:
            raise ValueError(f"Journal voucher out of balance! Debit: {tot_dr}, Credit: {tot_cr}")

        session.add_all(lines)
        payment.status = "approved"
        payment.accrual_journal_id = entry.id
        await session.commit()
        await session.refresh(payment)
        return payment

    @staticmethod
    async def disburse_contractor_payment(
        session: AsyncSession,
        tenant_id: uuid.UUID,
        payment_id: uuid.UUID,
        user_id: Optional[uuid.UUID] = None,
        utr: Optional[str] = None
    ) -> ContractorPayment:
        payment = await PayrollService.get_contractor_payment(session, tenant_id, payment_id)
        if not payment:
            raise ValueError("Contractor payment record not found.")
        if payment.status == "disbursed":
            raise ValueError("Contractor payment has already been disbursed.")

        contractor = await PayrollService.get_contractor(session, tenant_id, payment.contractor_id)
        c_name = contractor.name if contractor else "Contractor"
        c_bank = contractor.bank_name if contractor else "Bank"
        c_acc_last4 = contractor.bank_account_number[-4:] if (contractor and contractor.bank_account_number) else "XXXX"

        async def get_account(code: str) -> ChartOfAccounts:
            stmt = select(ChartOfAccounts).where(
                and_(ChartOfAccounts.tenant_id == tenant_id, ChartOfAccounts.code == code)
            )
            acc = (await session.execute(stmt)).scalars().first()
            if not acc:
                raise ValueError(f"Chart of Account {code} missing for tenant.")
            return acc

        acc_payable = await get_account("2040")
        acc_bank = await get_account("1010")

        entry = JournalEntry(
            id=uuid.uuid4(),
            tenant_id=tenant_id,
            entry_number=f"JV-DISB-{payment.payment_number}",
            entry_date=payment.payment_date,
            reference_type="contractor_payment_disbursement",
            reference_id=payment.id,
            narration=f"Disbursement of Contractor Payout #{payment.payment_number} to {c_name} (UTR: {utr or 'N/A'})",
            status="posted",
            is_posted=True,
            created_by=user_id
        )
        session.add(entry)
        await session.flush()

        lines = [
            JournalLine(
                id=uuid.uuid4(),
                journal_entry_id=entry.id,
                tenant_id=tenant_id,
                account_id=acc_payable.id,
                debit_amount=payment.net_payable,
                credit_amount=Decimal("0.00"),
                description=f"Clear Payable for {c_name} ({payment.payment_number})"
            ),
            JournalLine(
                id=uuid.uuid4(),
                journal_entry_id=entry.id,
                tenant_id=tenant_id,
                account_id=acc_bank.id,
                debit_amount=Decimal("0.00"),
                credit_amount=payment.net_payable,
                description=f"Bank Remittance to {c_bank} A/C {c_acc_last4}"
            )
        ]

        tot_dr = sum(l.debit_amount for l in lines)
        tot_cr = sum(l.credit_amount for l in lines)
        if tot_dr != tot_cr:
            raise ValueError(f"Disbursement out of balance! Debit: {tot_dr}, Credit: {tot_cr}")

        import random
        session.add_all(lines)
        payment.status = "disbursed"
        payment.payout_utr = utr or f"UTR{random.randint(100000000000, 999999999999)}"
        payment.payout_date = date.today()
        payment.disbursement_journal_id = entry.id
        await session.commit()
        await session.refresh(payment)
        return payment

    @staticmethod
    async def quick_pay_contractor(
        session: AsyncSession,
        tenant_id: uuid.UUID,
        data: QuickContractorPaymentRequest,
        user_id: Optional[uuid.UUID] = None
    ) -> ContractorPayment:
        """
        ⚡ Frictionless 1-Click Freelancer Payment Engine.
        Auto-onboards contractor if not found, computes statutory TDS (194J/194C/0%),
        creates payment record, posts accrual JV, and immediately posts bank disbursement JV
        with zero manual step fatigue.
        """
        import re
        import random

        cleaned_name = data.freelancer_name.strip()
        pan = (data.pan_number or "").strip().upper()

        # 1. Match or auto-provision Contractor
        contractor = None
        if pan and len(pan) == 10:
            stmt = select(Contractor).where(
                and_(Contractor.tenant_id == tenant_id, Contractor.pan_number == pan)
            )
            contractor = (await session.execute(stmt)).scalars().first()

        if not contractor:
            stmt = select(Contractor).where(
                and_(Contractor.tenant_id == tenant_id, func.lower(Contractor.name) == cleaned_name.lower())
            )
            contractor = (await session.execute(stmt)).scalars().first()

        if not contractor:
            has_valid_pan = bool(pan and len(pan) == 10)
            if not has_valid_pan:
                pan = None

            code_suffix = re.sub(r'[^A-Za-z0-9]', '', cleaned_name)[:4].upper() or "FLC"
            code = f"FLC-{code_suffix}-{random.randint(100, 999)}"
            email = str(data.email) if data.email else f"{re.sub(r'[^a-zA-Z0-9]', '', cleaned_name.lower()) or 'freelancer'}@b00k5.local"

            tds_sec = data.service_type if data.service_type in ["194J_TECH", "194J_PROF", "194C"] else "194J_TECH"
            if not has_valid_pan:
                # Section 206AA: mandatory 20% TDS when PAN is unavailable
                default_rate = Decimal("20.00")
            elif tds_sec == "194J_TECH":
                default_rate = Decimal("2.00")
            elif tds_sec == "194J_PROF":
                default_rate = Decimal("10.00")
            elif tds_sec == "194C":
                default_rate = Decimal("1.00")
            else:
                default_rate = Decimal("0.00")

            contractor = Contractor(
                id=uuid.uuid4(),
                tenant_id=tenant_id,
                contractor_code=code,
                name=cleaned_name,
                contractor_type="individual_huf",
                pan_number=pan,
                gstin=None,
                tds_section=tds_sec,
                tds_rate=default_rate,
                email=email,
                phone=data.phone,
                bank_name=data.bank_name or "HDFC Bank",
                bank_account_number=data.bank_account_number or f"{random.randint(1000000000, 9999999999)}",
                bank_ifsc_code=data.bank_ifsc_code or "HDFC0000001",
                status="active"
            )
            session.add(contractor)
            await session.flush()

        # 2. Determine TDS Rate & Amounts (enforce 20% Sec 206AA if PAN missing)
        sec = data.service_type or "194J_TECH"
        contractor_pan_ok = bool(getattr(contractor, "pan_number", None) and len(contractor.pan_number.strip()) == 10)
        if not contractor_pan_ok and sec != "NO_TDS":
            rate = Decimal("20.00")
        elif sec == "194J_TECH":
            rate = Decimal("2.00")
        elif sec == "194J_PROF":
            rate = Decimal("10.00")
        elif sec == "194C":
            rate = Decimal("1.00") if contractor.contractor_type == "individual_huf" else Decimal("2.00")
        elif sec == "NO_TDS":
            rate = Decimal("0.00")
        else:
            rate = Decimal("2.00")

        input_amount = Decimal(str(data.amount)).quantize(Decimal("0.01"))
        if data.amount_type == "net":
            net_payable = input_amount
            if rate > Decimal("0.00"):
                multiplier = Decimal("1.00") - (rate / Decimal("100.00"))
                gross_amount = (net_payable / multiplier).quantize(Decimal("0.01"))
            else:
                gross_amount = net_payable
            tds_amount = (gross_amount - net_payable).quantize(Decimal("0.01"))
        else:
            gross_amount = input_amount
            tds_amount = (gross_amount * (rate / Decimal("100.00"))).quantize(Decimal("0.01"))
            net_payable = (gross_amount - tds_amount).quantize(Decimal("0.01"))

        # 3. Create ContractorPayment
        p_num = f"QPAY-{random.randint(100000, 999999)}"
        p_date = data.payment_date or date.today()
        inv_num = data.invoice_number or f"INV-{p_num}"

        payment = ContractorPayment(
            id=uuid.uuid4(),
            tenant_id=tenant_id,
            contractor_id=contractor.id,
            payment_number=p_num,
            invoice_number=inv_num,
            invoice_date=p_date,
            payment_date=p_date,
            description=data.description or f"Quick Pay: {cleaned_name}",
            gross_amount=gross_amount,
            gst_rate=Decimal("0.00"),
            gst_amount=Decimal("0.00"),
            tds_section=sec,
            tds_rate=rate,
            tds_amount=tds_amount,
            net_payable=net_payable,
            status="pending"
        )
        session.add(payment)
        await session.flush()

        # 4. Accrue Payment
        payment = await PayrollService.accrue_contractor_payment(session, tenant_id, payment.id, user_id)

        # 5. If disburse_immediately, disburse and record bank credit
        if data.disburse_immediately:
            payment = await PayrollService.disburse_contractor_payment(
                session, tenant_id, payment.id, user_id, utr=data.bank_reference_or_utr
            )

        # Reload with relationships
        stmt_reload = select(ContractorPayment).options(
            selectinload(ContractorPayment.contractor)
        ).where(ContractorPayment.id == payment.id)
        reloaded = (await session.execute(stmt_reload)).scalars().first()
        return reloaded or payment

    @staticmethod
    async def strike_off_contractor_payment(
        session: AsyncSession,
        tenant_id: uuid.UUID,
        payment_id: uuid.UUID,
        reason: str,
        user_id: Optional[uuid.UUID] = None
    ) -> Dict[str, Any]:
        """
        Statutory Strike-Off / Void Action for Freelancer / Contractor Payments:
        1. Marks payment status as 'struck_off' with statutory audit note.
        2. Posts offsetting Contra Reversal JV for disbursement if disbursed.
        3. Posts offsetting Contra Reversal JV for accrual if accrued.
        4. Cancels any associated TDS deduction records.
        5. Preserves zero ledger balance drift (Dr == Cr).
        """
        payment = await PayrollService.get_contractor_payment(session, tenant_id, payment_id)
        if not payment:
            raise ValueError("Contractor payment record not found.")
        if payment.status in ["struck_off", "cancelled"]:
            raise ValueError("Contractor payment has already been struck off.")
        if payment.status == "reconciled":
            raise ValueError(
                "Statutory Invariant Violation: Cannot strike off a contractor payment that has been reconciled with the bank statement. "
                "Money has physically cleared the bank account. To adjust, record a refund receipt or unmatch the bank statement line first."
            )

        # Statutory Audit Guard: Block strike-off if disbursement or accrual is reconciled against bank feed
        from app.models.bank import BankStatementLine
        check_jvs = [j for j in [payment.disbursement_journal_id, payment.accrual_journal_id] if j]
        if check_jvs:
            reconciled_line = (
                await session.execute(
                    select(BankStatementLine).where(
                        BankStatementLine.tenant_id == tenant_id,
                        BankStatementLine.matched_journal_entry_id.in_(check_jvs),
                        BankStatementLine.reconciliation_status == 'reconciled'
                    )
                )
            ).scalars().first()
            if reconciled_line:
                raise ValueError(
                    f"Statutory Invariant Violation: Cannot strike off payment #{payment.payment_number}. "
                    f"The associated disbursement journal is matched and reconciled against bank statement line "
                    f"#{reconciled_line.line_number} (Ref: {reconciled_line.reference_number or 'N/A'}). "
                    "Under CARO 2020 and ICAI standards, striking off a cleared transaction creates an unresolvable BRS drift."
                )

        contractor = await PayrollService.get_contractor(session, tenant_id, payment.contractor_id)
        c_name = contractor.name if contractor else "Contractor"

        reversal_accrual_num = None
        reversal_disb_num = None

        # 1. Reverse disbursement JV if payment was disbursed
        if payment.disbursement_journal_id:
            orig_disb_je = (
                await session.execute(
                    select(JournalEntry).where(
                        JournalEntry.tenant_id == tenant_id,
                        JournalEntry.id == payment.disbursement_journal_id
                    )
                )
            ).scalars().first()
            if orig_disb_je:
                disb_lines = (
                    await session.execute(
                        select(JournalLine).where(JournalLine.journal_entry_id == orig_disb_je.id)
                    )
                ).scalars().all()
                if disb_lines:
                    reversal_disb_num = f"JV-REV-DISB-{payment.payment_number}-{uuid.uuid4().hex[:4].upper()}"
                    rev_disb = JournalEntry(
                        id=uuid.uuid4(),
                        tenant_id=tenant_id,
                        entry_number=reversal_disb_num,
                        entry_date=date.today(),
                        reference_type="contractor_payment_reversal",
                        reference_id=payment.id,
                        narration=f"Strike-Off Reversal of Disbursement for #{payment.payment_number} to {c_name} (Reason: {reason})",
                        status="posted",
                        is_posted=True,
                        created_by=user_id
                    )
                    session.add(rev_disb)
                    for dl in disb_lines:
                        session.add(JournalLine(
                            id=uuid.uuid4(),
                            journal_entry_id=rev_disb.id,
                            tenant_id=tenant_id,
                            account_id=dl.account_id,
                            debit_amount=dl.credit_amount,
                            credit_amount=dl.debit_amount,
                            description=f"Reversal: {dl.description or payment.payment_number}"
                        ))

        # 2. Reverse accrual JV if payment was accrued/approved/disbursed
        if payment.accrual_journal_id:
            orig_acc_je = (
                await session.execute(
                    select(JournalEntry).where(
                        JournalEntry.tenant_id == tenant_id,
                        JournalEntry.id == payment.accrual_journal_id
                    )
                )
            ).scalars().first()
            if orig_acc_je:
                acc_lines = (
                    await session.execute(
                        select(JournalLine).where(JournalLine.journal_entry_id == orig_acc_je.id)
                    )
                ).scalars().all()
                if acc_lines:
                    reversal_accrual_num = f"JV-REV-CPAY-{payment.payment_number}-{uuid.uuid4().hex[:4].upper()}"
                    rev_acc = JournalEntry(
                        id=uuid.uuid4(),
                        tenant_id=tenant_id,
                        entry_number=reversal_accrual_num,
                        entry_date=date.today(),
                        reference_type="contractor_payment_reversal",
                        reference_id=payment.id,
                        narration=f"Strike-Off Reversal of Accrual for #{payment.payment_number} ({c_name}) - Reason: {reason}",
                        status="posted",
                        is_posted=True,
                        created_by=user_id
                    )
                    session.add(rev_acc)
                    for al in acc_lines:
                        session.add(JournalLine(
                            id=uuid.uuid4(),
                            journal_entry_id=rev_acc.id,
                            tenant_id=tenant_id,
                            account_id=al.account_id,
                            debit_amount=al.credit_amount,
                            credit_amount=al.debit_amount,
                            description=f"Reversal: {al.description or payment.payment_number}"
                        ))

        # 3. Mark TDS deduction status as CANCELLED if any
        if payment.accrual_journal_id:
            tds_recs = (
                await session.execute(
                    select(TDSDeduction).where(
                        TDSDeduction.tenant_id == tenant_id,
                        TDSDeduction.journal_entry_id == payment.accrual_journal_id
                    )
                )
            ).scalars().all()
            for td in tds_recs:
                td.status = "CANCELLED"

        # 4. Update contractor payment record
        payment.status = "struck_off"
        payment.cancellation_reason = reason
        payment.cancelled_at = datetime.utcnow()
        clean_desc = (payment.description or "").split(" [STRUCK OFF:")[0]
        payment.description = f"{clean_desc} [STRUCK OFF: {reason}]"

        await session.commit()
        await session.refresh(payment)

        return {
            "success": True,
            "message": f"Contractor payment {payment.payment_number} struck off successfully with audit reversal entries.",
            "payment_id": str(payment.id),
            "payment_number": payment.payment_number,
            "status": payment.status,
            "cancellation_reason": payment.cancellation_reason,
            "reversal_accrual_entry": reversal_accrual_num,
            "reversal_disbursement_entry": reversal_disb_num
        }

    @staticmethod
    async def get_yearbook_compensation_summary(
        session: AsyncSession,
        tenant_id: uuid.UUID,
        fiscal_year: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Aggregates Salaries & Freelancers compensation data for the Year Book.
        Includes employee payroll runs (Note 17) and contractor payments (Note 19).
        """
        from app.core.fiscal_year import get_fy_date_bounds, calculate_indian_fy_ay

        fy_label = fiscal_year or calculate_indian_fy_ay(date.today())["fy_label"]
        start_date, end_date = get_fy_date_bounds(fy_label)

        # 1. Employee Payroll Runs
        stmt_runs = select(PayrollRun).where(
            and_(PayrollRun.tenant_id == tenant_id, PayrollRun.fiscal_year == fy_label)
        ).order_by(PayrollRun.year.desc(), PayrollRun.month.desc())
        payroll_runs = list((await session.execute(stmt_runs)).scalars().all())

        total_salaries_gross = sum((r.total_gross_pay for r in payroll_runs), Decimal("0.00"))
        total_salaries_net = sum((r.total_net_pay for r in payroll_runs), Decimal("0.00"))
        total_salaries_tds = sum((r.total_tds_192 for r in payroll_runs), Decimal("0.00"))
        total_employer_pf = sum((r.total_employer_pf for r in payroll_runs), Decimal("0.00"))
        total_employer_esi = sum((r.total_employer_esi for r in payroll_runs), Decimal("0.00"))
        total_employee_benefits = total_salaries_gross + total_employer_pf + total_employer_esi

        # 2. Contractor & Freelancer Payments (excluding struck off / cancelled)
        stmt_cp = select(ContractorPayment).options(
            selectinload(ContractorPayment.contractor)
        ).where(
            and_(
                ContractorPayment.tenant_id == tenant_id,
                ContractorPayment.payment_date >= start_date,
                ContractorPayment.payment_date <= end_date,
                ContractorPayment.status != "struck_off",
                ContractorPayment.status != "cancelled"
            )
        ).order_by(ContractorPayment.payment_date.desc())
        contractor_payments = list((await session.execute(stmt_cp)).scalars().all())

        total_freelancer_gross = sum((p.gross_amount for p in contractor_payments), Decimal("0.00"))
        total_freelancer_net = sum((p.net_payable for p in contractor_payments), Decimal("0.00"))
        total_freelancer_tds = sum((p.tds_amount for p in contractor_payments), Decimal("0.00"))

        # Combined Totals
        grand_total_compensation_gross = total_salaries_gross + total_freelancer_gross
        grand_total_tds = total_salaries_tds + total_freelancer_tds
        grand_total_outflow = total_salaries_net + total_freelancer_net

        return {
            "fiscal_year": fy_label,
            "date_range": {
                "start_date": str(start_date),
                "end_date": str(end_date)
            },
            "summary": {
                "total_salaries_gross": float(total_salaries_gross),
                "total_salaries_net": float(total_salaries_net),
                "total_salaries_tds": float(total_salaries_tds),
                "total_employer_pf": float(total_employer_pf),
                "total_employer_esi": float(total_employer_esi),
                "total_employee_benefits_note17": float(total_employee_benefits),
                "total_freelancer_gross_note19": float(total_freelancer_gross),
                "total_freelancer_net": float(total_freelancer_net),
                "total_freelancer_tds": float(total_freelancer_tds),
                "grand_total_compensation_gross": float(grand_total_compensation_gross),
                "grand_total_tds": float(grand_total_tds),
                "grand_total_net_outflow": float(grand_total_outflow),
                "payroll_runs_count": len(payroll_runs),
                "contractor_payments_count": len(contractor_payments)
            },
            "payroll_runs": [
                {
                    "id": str(r.id),
                    "run_number": r.run_number,
                    "month": r.month,
                    "year": r.year,
                    "fiscal_year": r.fiscal_year,
                    "status": r.status,
                    "total_employees": r.total_employees,
                    "total_gross_pay": float(r.total_gross_pay),
                    "total_net_pay": float(r.total_net_pay),
                    "total_tds_192": float(r.total_tds_192),
                    "total_employer_pf": float(r.total_employer_pf),
                    "total_employer_esi": float(r.total_employer_esi),
                    "created_at": r.created_at.isoformat() if r.created_at else None
                }
                for r in payroll_runs
            ],
            "contractor_payments": [
                {
                    "id": str(p.id),
                    "payment_number": p.payment_number,
                    "invoice_number": p.invoice_number,
                    "payment_date": str(p.payment_date),
                    "description": p.description,
                    "contractor_name": p.contractor.name if p.contractor else "Contractor",
                    "contractor_pan": p.contractor.pan_number if p.contractor else "N/A",
                    "contractor_code": p.contractor.contractor_code if p.contractor else "N/A",
                    "gross_amount": float(p.gross_amount),
                    "tds_section": p.tds_section,
                    "tds_rate": float(p.tds_rate),
                    "tds_amount": float(p.tds_amount),
                    "net_payable": float(p.net_payable),
                    "status": p.status,
                    "payout_utr": p.payout_utr,
                    "payout_date": str(p.payout_date) if p.payout_date else None,
                    "created_at": p.created_at.isoformat() if p.created_at else None
                }
                for p in contractor_payments
            ]
        }

    @staticmethod
    async def calculate_form_16a(
        session: AsyncSession,
        contractor_id: uuid.UUID,
        fiscal_year: Optional[str] = None
    ) -> Dict[str, Any]:
        stmt_c = select(Contractor).where(Contractor.id == contractor_id)
        contractor = (await session.execute(stmt_c)).scalars().first()
        if not contractor:
            raise ValueError(f"Contractor with ID {contractor_id} not found.")

        stmt_t = select(Tenant).where(Tenant.id == contractor.tenant_id)
        tenant = (await session.execute(stmt_t)).scalars().first()

        from app.core.fiscal_year import get_indian_fiscal_year, get_fy_date_range
        fy = fiscal_year or get_indian_fiscal_year()
        fy_start, fy_end = get_fy_date_range(fy)
        try:
            s_yr = int(fy.split("-")[0])
            ay = f"{s_yr + 1}-{str(s_yr + 2)[-2:]}"
        except Exception:
            ay = "2027-28"

        stmt_p = select(ContractorPayment).where(
            ContractorPayment.contractor_id == contractor_id,
            ContractorPayment.status != "struck_off",
            ContractorPayment.status != "cancelled",
            ContractorPayment.payment_date >= fy_start,
            ContractorPayment.payment_date <= fy_end,
        )
        payments = list((await session.execute(stmt_p)).scalars().all())

        total_gross = sum(p.gross_amount for p in payments)
        total_tds = sum(p.tds_amount for p in payments)

        breakdown = [
            {
                "invoice_number": p.invoice_number,
                "invoice_date": str(p.invoice_date),
                "payment_date": str(p.payment_date),
                "tds_section": p.tds_section,
                "gross_amount": float(p.gross_amount),
                "tds_rate": float(p.tds_rate),
                "tds_amount": float(p.tds_amount),
                "payout_utr": p.payout_utr or "PENDING"
            }
            for p in payments
        ]

        deductor_name = getattr(tenant, "legal_name", None) or getattr(tenant, "name", "Company")
        deductor_pan = getattr(tenant, "pan", None) or getattr(tenant, "pan_number", "N/A")
        deductor_tan = ((tenant.statutory_profile or {}).get("tan") or "N/A") if (tenant and hasattr(tenant, "statutory_profile") and tenant.statutory_profile) else "N/A"
        deductor_addr = getattr(tenant, "registered_office", None) or getattr(tenant, "registered_address", "N/A")

        return {
            "contractor_id": contractor.id,
            "contractor_name": contractor.name,
            "contractor_pan": contractor.pan_number,
            "contractor_code": contractor.contractor_code,
            "contractor_address": contractor.address or "India",
            "deductor_name": deductor_name,
            "deductor_pan": deductor_pan,
            "deductor_tan": deductor_tan,
            "deductor_address": deductor_addr,
            "assessment_year": ay,
            "financial_year": fy,
            "quarter": "Annual",
            "nature_of_payment": f"Section {contractor.tds_section}",
            "total_gross_amount": float(total_gross),
            "total_tds_deducted": float(total_tds),
            "payments_breakdown": breakdown
        }

    @staticmethod
    async def generate_form_16a_pdf_for_contractor(
        session: AsyncSession,
        contractor_id: uuid.UUID,
        fiscal_year: Optional[str] = None
    ) -> bytes:
        data = await PayrollService.calculate_form_16a(session, contractor_id, fiscal_year)
        return PDFService.generate_form_16a_pdf(data)

    @staticmethod
    async def generate_payroll_bank_cms_csv(
        session: AsyncSession,
        run_id: uuid.UUID,
        bank_format: str = "hdfc_enet",
        debit_account: Optional[str] = None
    ) -> str:
        """
        Generates standard Bank CMS batch payout upload file (CSV) for salaried payroll runs.
        Supported formats:
        - 'hdfc_enet': HDFC ENet Corporate Netbanking bulk payment upload format
        - 'icici_cms': ICICI Bank Corporate CMS bulk NEFT/RTGS payment format
        - 'sbi_cmp': SBI Corporate Multi-Payment bulk upload format
        """
        run_stmt = select(PayrollRun).where(PayrollRun.id == run_id)
        run_res = await session.execute(run_stmt)
        run = run_res.scalar_one_or_none()
        if not run:
            raise ValueError(f"Payroll Run {run_id} not found.")

        stmt = (
            select(Payslip)
            .options(selectinload(Payslip.employee))
            .where(Payslip.payroll_run_id == run_id)
            .order_by(Payslip.payslip_number.asc())
        )
        res = await session.execute(stmt)
        payslips = res.scalars().all()

        eligible_slips = [p for p in payslips if p.net_salary > Decimal("0.00")]
        if not eligible_slips:
            raise ValueError("No payable payslips found with Net Pay > 0 in this payroll run.")

        tenant_stmt = select(Tenant).where(Tenant.id == run.tenant_id)
        tenant_res = await session.execute(tenant_stmt)
        tenant = tenant_res.scalar_one_or_none()

        debit_acc = (
            (debit_account or "").strip()
            or ((getattr(tenant, "statutory_profile", None) or {}).get("disbursement_account") or "").strip()
            or ((getattr(tenant, "statutory_profile", None) or {}).get("bank_account_number") or "").strip()
            or "DISBURSEMENT_ACCOUNT_UNCONFIGURED"
        )
        month_str = f"{run.month:02d}"
        year_str = str(run.year)
        today_dmy = datetime.utcnow().strftime("%d/%m/%Y")

        if bank_format.lower() == "icici_cms":
            rows = [
                "Client Code,Product Code,Payment Type,Payment Ref Number,Debit Account Number,Beneficiary Account Number,Beneficiary Name,Instrument Amount,Instrument Date,Beneficiary Bank IFSC,Beneficiary Email,Remarks"
            ]
            for p in eligible_slips:
                emp = p.employee
                ref_no = f"SAL{year_str}{month_str}{emp.employee_code}"[:20]
                acc_no = (emp.bank_account_number or "").strip()
                if not acc_no:
                    raise ValueError(f"Cannot generate CMS payout: Employee {emp.first_name} {emp.last_name} ({emp.employee_code}) has no bank account number configured.")
                name = f"{emp.first_name} {emp.last_name}".strip().upper()
                amt = f"{float(p.net_salary):.2f}"
                ifsc = (emp.bank_ifsc_code or "").strip().upper()
                if not ifsc:
                    raise ValueError(f"Cannot generate CMS payout: Employee {emp.first_name} {emp.last_name} ({emp.employee_code}) has no bank IFSC code configured.")
                email = (emp.email or "").strip()
                remarks = f"Salary {month_str}/{year_str}"
                rows.append(f'B00K5PAY,NEFT,N,"{ref_no}","{debit_acc}","{acc_no}","{name}",{amt},"{today_dmy}","{ifsc}","{email}","{remarks}"')
            return "\n".join(rows) + "\n"

        elif bank_format.lower() == "sbi_cmp":
            rows = [
                "Debit Account No,Beneficiary Account No,Beneficiary Name,Amount,Payment Method,IFSC Code,Sender to Receiver Info,Payment Reference"
            ]
            for p in eligible_slips:
                emp = p.employee
                ref_no = f"SAL{year_str}{month_str}-{emp.employee_code}"[:20]
                acc_no = (emp.bank_account_number or "").strip()
                if not acc_no:
                    raise ValueError(f"Cannot generate CMS payout: Employee {emp.first_name} {emp.last_name} ({emp.employee_code}) has no bank account number configured.")
                name = f"{emp.first_name} {emp.last_name}".strip().upper()
                amt = f"{float(p.net_salary):.2f}"
                ifsc = (emp.bank_ifsc_code or "").strip().upper()
                if not ifsc:
                    raise ValueError(f"Cannot generate CMS payout: Employee {emp.first_name} {emp.last_name} ({emp.employee_code}) has no bank IFSC code configured.")
                info = f"Salary {month_str}/{year_str}"
                rows.append(f'"{debit_acc}","{acc_no}","{name}",{amt},NEFT,"{ifsc}","{info}","{ref_no}"')
            return "\n".join(rows) + "\n"

        else:
            # Default: HDFC ENet standard format
            rows = [
                "Transaction Type,Beneficiary Code,Beneficiary Account Number,Transaction Amount,Beneficiary Name,Drawee Location,Customer Reference Number,Payment Details 1,Payment Details 2,Payment Details 3,Payment Details 4,Beneficiary Email,IFSC Code"
            ]
            for p in eligible_slips:
                emp = p.employee
                txn_type = "R" if p.net_salary >= Decimal("200000.00") else "N"
                ben_code = f"EMP-{emp.employee_code}"[:15]
                acc_no = (emp.bank_account_number or "").strip()
                if not acc_no:
                    raise ValueError(f"Cannot generate CMS payout: Employee {emp.first_name} {emp.last_name} ({emp.employee_code}) has no bank account number configured.")
                amt = f"{float(p.net_salary):.2f}"
                name = f"{emp.first_name} {emp.last_name}".strip().upper()
                ref_no = f"SAL{year_str}{month_str}-{emp.employee_code}"[:20]
                narration = f"Salary {month_str}/{year_str}"
                email = (emp.email or "").strip()
                ifsc = (emp.bank_ifsc_code or "").strip().upper()
                if not ifsc:
                    raise ValueError(f"Cannot generate CMS payout: Employee {emp.first_name} {emp.last_name} ({emp.employee_code}) has no bank IFSC code configured.")
                rows.append(f'"{txn_type}","{ben_code}","{acc_no}",{amt},"{name}","","{ref_no}","{narration}","","","","{email}","{ifsc}"')
            return "\n".join(rows) + "\n"

    @staticmethod
    async def generate_contractor_bank_cms_csv(
        session: AsyncSession,
        tenant_id: uuid.UUID,
        payment_ids: Optional[List[uuid.UUID]] = None,
        bank_format: str = "hdfc_enet",
        debit_account: Optional[str] = None
    ) -> str:
        """
        Generates standard Bank CMS batch payout upload file (CSV) for contractor / freelancer payouts.
        """
        stmt = (
            select(ContractorPayment)
            .options(selectinload(ContractorPayment.contractor))
            .where(
                and_(
                    ContractorPayment.tenant_id == tenant_id,
                    ContractorPayment.net_payable > Decimal("0.00")
                )
            )
        )
        if payment_ids:
            stmt = stmt.where(ContractorPayment.id.in_(payment_ids))
        else:
            stmt = stmt.where(ContractorPayment.status.in_(["pending", "accrued"]))

        stmt = stmt.order_by(ContractorPayment.created_at.asc())
        res = await session.execute(stmt)
        payments = res.scalars().all()

        if not payments:
            raise ValueError("No payable contractor claims found with Net Payable > 0.")

        tenant_stmt = select(Tenant).where(Tenant.id == tenant_id)
        tenant_res = await session.execute(tenant_stmt)
        tenant = tenant_res.scalar_one_or_none()

        debit_acc = (
            (debit_account or "").strip()
            or ((getattr(tenant, "statutory_profile", None) or {}).get("disbursement_account") or "").strip()
            or ((getattr(tenant, "statutory_profile", None) or {}).get("bank_account_number") or "").strip()
            or "DISBURSEMENT_ACCOUNT_UNCONFIGURED"
        )
        today_dmy = datetime.utcnow().strftime("%d/%m/%Y")

        if bank_format.lower() == "icici_cms":
            rows = [
                "Client Code,Product Code,Payment Type,Payment Ref Number,Debit Account Number,Beneficiary Account Number,Beneficiary Name,Instrument Amount,Instrument Date,Beneficiary Bank IFSC,Beneficiary Email,Remarks"
            ]
            for p in payments:
                c = p.contractor
                ref_no = p.payment_number[:20]
                acc_no = (c.bank_account_number or "").strip()
                if not acc_no:
                    raise ValueError(f"Cannot generate CMS payout: Contractor {c.name} ({c.contractor_code}) has no bank account number configured.")
                name = c.name.strip().upper()
                amt = f"{float(p.net_payable):.2f}"
                ifsc = (c.bank_ifsc_code or "").strip().upper()
                if not ifsc:
                    raise ValueError(f"Cannot generate CMS payout: Contractor {c.name} ({c.contractor_code}) has no bank IFSC code configured.")
                email = (c.email or "").strip()
                remarks = f"Inv {p.invoice_number}"[:30]
                rows.append(f'B00K5PAY,NEFT,N,"{ref_no}","{debit_acc}","{acc_no}","{name}",{amt},"{today_dmy}","{ifsc}","{email}","{remarks}"')
            return "\n".join(rows) + "\n"

        elif bank_format.lower() == "sbi_cmp":
            rows = [
                "Debit Account No,Beneficiary Account No,Beneficiary Name,Amount,Payment Method,IFSC Code,Sender to Receiver Info,Payment Reference"
            ]
            for p in payments:
                c = p.contractor
                ref_no = p.payment_number[:20]
                acc_no = (c.bank_account_number or "").strip()
                if not acc_no:
                    raise ValueError(f"Cannot generate CMS payout: Contractor {c.name} ({c.contractor_code}) has no bank account number configured.")
                name = c.name.strip().upper()
                amt = f"{float(p.net_payable):.2f}"
                ifsc = (c.bank_ifsc_code or "").strip().upper()
                if not ifsc:
                    raise ValueError(f"Cannot generate CMS payout: Contractor {c.name} ({c.contractor_code}) has no bank IFSC code configured.")
                info = f"Inv {p.invoice_number}"[:30]
                rows.append(f'"{debit_acc}","{acc_no}","{name}",{amt},NEFT,"{ifsc}","{info}","{ref_no}"')
            return "\n".join(rows) + "\n"

        else:
            # Default: HDFC ENet standard format
            rows = [
                "Transaction Type,Beneficiary Code,Beneficiary Account Number,Transaction Amount,Beneficiary Name,Drawee Location,Customer Reference Number,Payment Details 1,Payment Details 2,Payment Details 3,Payment Details 4,Beneficiary Email,IFSC Code"
            ]
            for p in payments:
                c = p.contractor
                txn_type = "R" if p.net_payable >= Decimal("200000.00") else "N"
                ben_code = f"CNT-{c.contractor_code}"[:15]
                acc_no = (c.bank_account_number or "").strip()
                if not acc_no:
                    raise ValueError(f"Cannot generate CMS payout: Contractor {c.name} ({c.contractor_code}) has no bank account number configured.")
                amt = f"{float(p.net_payable):.2f}"
                name = c.name.strip().upper()
                ref_no = p.payment_number[:20]
                narration = f"Inv {p.invoice_number} TDS u/s {p.tds_section}"[:30]
                email = (c.email or "").strip()
                ifsc = (c.bank_ifsc_code or "").strip().upper()
                if not ifsc:
                    raise ValueError(f"Cannot generate CMS payout: Contractor {c.name} ({c.contractor_code}) has no bank IFSC code configured.")
                rows.append(f'"{txn_type}","{ben_code}","{acc_no}",{amt},"{name}","","{ref_no}","{narration}","","","","{email}","{ifsc}"')
            return "\n".join(rows) + "\n"



