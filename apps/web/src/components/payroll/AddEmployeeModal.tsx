'use client';

import React, { useEffect, useState } from 'react';
import { X } from 'lucide-react';
import { fetchApi } from '@/lib/api';
import { showToast } from '@/lib/toast';

interface Props {
  isOpen: boolean;
  onClose: () => void;
  onSuccess: () => Promise<void>;
}

const PT_STATES = [
  'Karnataka',
  'Maharashtra',
  'Tamil Nadu',
  'Telangana',
  'West Bengal',
  'Gujarat',
  'Delhi',
];

export function AddEmployeeModal({ isOpen, onClose, onSuccess }: Props) {
  const [empCode, setEmpCode] = useState(() => `EMP-${crypto.randomUUID().slice(0, 6).toUpperCase()}`);
  const [firstName, setFirstName] = useState('');
  const [lastName, setLastName] = useState('');
  const [email, setEmail] = useState('');
  const [designation, setDesignation] = useState('Software Engineer');
  const [department, setDepartment] = useState('Engineering');
  const [doj, setDoj] = useState(() => new Date().toISOString().slice(0, 10));
  const [dob, setDob] = useState('1995-01-01');
  const [pan, setPan] = useState('');
  const [uanNumber, setUanNumber] = useState('');
  const [esicNumber, setEsicNumber] = useState('');
  const [taxRegime, setTaxRegime] = useState<'new_115bac' | 'old_regime'>('new_115bac');
  const [ptState, setPtState] = useState('Karnataka');
  const [isPfCapped, setIsPfCapped] = useState(true);
  const [pfOptOut, setPfOptOut] = useState(false);
  const [isEsiEligible, setIsEsiEligible] = useState(false);

  const [annualCtc, setAnnualCtc] = useState('900000');
  const [monthlyBasic, setMonthlyBasic] = useState('37500');
  const [monthlyHra, setMonthlyHra] = useState('15000');
  const [monthlySpecial, setMonthlySpecial] = useState('22500');

  const [bankName, setBankName] = useState('');
  const [bankAcc, setBankAcc] = useState('');
  const [bankIfsc, setBankIfsc] = useState('');
  const [createdEmployeeId, setCreatedEmployeeId] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const resetForm = () => {
    setEmpCode(`EMP-${crypto.randomUUID().slice(0, 6).toUpperCase()}`);
    setFirstName('');
    setLastName('');
    setEmail('');
    setDesignation('Software Engineer');
    setDepartment('Engineering');
    setDoj(new Date().toISOString().slice(0, 10));
    setDob('1995-01-01');
    setPan('');
    setUanNumber('');
    setEsicNumber('');
    setTaxRegime('new_115bac');
    setPtState('Karnataka');
    setIsPfCapped(true);
    setPfOptOut(false);
    setIsEsiEligible(false);
    setAnnualCtc('900000');
    setMonthlyBasic('37500');
    setMonthlyHra('15000');
    setMonthlySpecial('22500');
    setBankName('');
    setBankAcc('');
    setBankIfsc('');
    setCreatedEmployeeId(null);
  };

  const handleClose = () => {
    resetForm();
    onClose();
  };

  useEffect(() => {
    if (!isOpen) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') handleClose();
    };
    document.addEventListener('keydown', onKeyDown);
    return () => document.removeEventListener('keydown', onKeyDown);
  }, [isOpen]);

  if (!isOpen) return null;

  const handleCtcChange = (val: string) => {
    setAnnualCtc(val);
    const ctc = Number(val || 0);
    if (ctc > 0) {
      const mGross = Math.round((ctc / 12) * 100) / 100;
      const basic = Math.round(mGross * 0.5 * 100) / 100;
      const hra = Math.round(mGross * 0.2 * 100) / 100;
      const spec = Math.max(0, Math.round((mGross - basic - hra) * 100) / 100);
      setMonthlyBasic(String(basic));
      setMonthlyHra(String(hra));
      setMonthlySpecial(String(spec));
      setIsEsiEligible(mGross <= 21000);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      let employeeId = createdEmployeeId;
      if (!employeeId) {
        const created = await fetchApi('/api/v1/payroll/employees', {
          method: 'POST',
          body: JSON.stringify({
            employee_code: empCode.trim(),
            first_name: firstName.trim(),
            last_name: lastName.trim(),
            email: email.trim(),
            date_of_birth: dob,
            date_of_joining: doj,
            designation: designation.trim(),
            department: department.trim() || undefined,
            pan_number: pan.trim().toUpperCase(),
            uan_number: uanNumber.trim() || undefined,
            esic_number: esicNumber.trim() || undefined,
            bank_name: bankName.trim(),
            bank_account_number: bankAcc.trim(),
            bank_ifsc_code: bankIfsc.trim().toUpperCase(),
            tax_regime: taxRegime,
            pt_state: ptState,
            pf_opt_out: pfOptOut,
            is_pf_capped: isPfCapped,
            is_esi_eligible: isEsiEligible,
          }),
        });
        employeeId = created.id;
        setCreatedEmployeeId(employeeId);
      }

      await fetchApi(`/api/v1/payroll/employees/${employeeId}/salary-structure`, {
        method: 'POST',
        body: JSON.stringify({
          effective_from: doj,
          annual_ctc: Number(annualCtc || 0),
          monthly_basic: Number(monthlyBasic || 0),
          monthly_hra: Number(monthlyHra || 0),
          monthly_special_allowance: Number(monthlySpecial || 0),
        }),
      });

      showToast('Employee & salary structure saved', 'success');
      resetForm();
      onClose();
      await onSuccess();
    } catch (err: unknown) {
      showToast(err instanceof Error ? err.message : 'Failed to save employee', 'error');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div onClick={handleClose} className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4">
      <div onClick={(e) => e.stopPropagation()} className="max-h-[90vh] w-full max-w-2xl overflow-y-auto rounded-xl border border-slate-800 bg-slate-950 p-6 space-y-5">
        <div className="flex items-center justify-between">
          <div>
            <h3 className="text-lg font-semibold text-white">Add Employee</h3>
            <p className="text-xs text-slate-400">Identity, Indian statutory tax settings, salary structure & bank details</p>
          </div>
          <button
            aria-label="Close modal"
            onClick={handleClose}
            className="min-h-11 min-w-11 inline-flex items-center justify-center rounded-lg text-slate-400 hover:bg-slate-900"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="space-y-5">
          {/* Section 1: Identity & Designation */}
          <div className="space-y-3">
            <div className="text-xs font-semibold uppercase tracking-wider text-emerald-400">1. Employee Identity & Role</div>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <div>
                <label className="mb-1 block text-xs text-slate-400">Employee ID</label>
                <input required value={empCode} onChange={(e) => setEmpCode(e.target.value.toUpperCase())} className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 text-sm text-white" />
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-400">First Name</label>
                <input required placeholder="e.g. Aarav" value={firstName} onChange={(e) => setFirstName(e.target.value)} className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 text-sm text-white" />
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-400">Last Name</label>
                <input required placeholder="e.g. Nair" value={lastName} onChange={(e) => setLastName(e.target.value)} className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 text-sm text-white" />
              </div>
            </div>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <div>
                <label className="mb-1 block text-xs text-slate-400">Work Email</label>
                <input required type="email" placeholder="name@company.in" value={email} onChange={(e) => setEmail(e.target.value)} className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 text-sm text-white" />
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-400">Designation</label>
                <input required placeholder="e.g. Senior Engineer" value={designation} onChange={(e) => setDesignation(e.target.value)} className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 text-sm text-white" />
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-400">Department & Joining Date</label>
                <div className="grid grid-cols-2 gap-2">
                  <input placeholder="Dept" value={department} onChange={(e) => setDepartment(e.target.value)} className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-900 px-2 text-sm text-white" />
                  <input required type="date" aria-label="Date of Joining" value={doj} onChange={(e) => setDoj(e.target.value)} className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-900 px-2 text-xs text-white" />
                </div>
              </div>
            </div>
          </div>

          {/* Section 2: Indian Tax & Statutory Compliance */}
          <div className="space-y-3 border-t border-slate-800 pt-4">
            <div className="text-xs font-semibold uppercase tracking-wider text-emerald-400">2. Indian Tax & Statutory Compliance</div>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <div>
                <label className="mb-1 block text-xs text-slate-400">PAN Number (10 chars)</label>
                <input required maxLength={10} minLength={10} placeholder="10-character PAN" value={pan} onChange={(e) => setPan(e.target.value.toUpperCase())} className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 text-sm font-mono text-white" />
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-400">Income Tax Regime (Sec 192)</label>
                <select aria-label="Tax Regime" value={taxRegime} onChange={(e) => setTaxRegime(e.target.value as 'new_115bac' | 'old_regime')} className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 text-sm text-white">
                  <option value="new_115bac">New Regime (Sec 115BAC - FY 25-26)</option>
                  <option value="old_regime">Old Regime (Chapter VI-A)</option>
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-400">Professional Tax (PT) State</label>
                <select aria-label="PT State" value={ptState} onChange={(e) => setPtState(e.target.value)} className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 text-sm text-white">
                  {PT_STATES.map((st) => (
                    <option key={st} value={st}>{st}</option>
                  ))}
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-400">Date of Birth</label>
                <input required type="date" aria-label="Date of Birth" value={dob} onChange={(e) => setDob(e.target.value)} className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 text-sm text-white" />
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-400">UAN (12 digits, optional)</label>
                <input maxLength={12} placeholder="EPFO UAN" value={uanNumber} onChange={(e) => setUanNumber(e.target.value)} className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 text-sm text-white" />
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-400">ESIC Number (optional)</label>
                <input maxLength={17} placeholder="ESIC IP Number" value={esicNumber} onChange={(e) => setEsicNumber(e.target.value)} className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 text-sm text-white" />
              </div>
            </div>
            <div className="flex flex-wrap gap-4 text-xs text-slate-300 pt-1">
              <label className="min-h-11 inline-flex items-center gap-2 cursor-pointer">
                <input type="checkbox" checked={isPfCapped} onChange={(e) => setIsPfCapped(e.target.checked)} className="rounded border-slate-700" />
                Cap EPF at ₹15,000 wage ceiling
              </label>
              <label className="min-h-11 inline-flex items-center gap-2 cursor-pointer">
                <input type="checkbox" checked={isEsiEligible} onChange={(e) => setIsEsiEligible(e.target.checked)} className="rounded border-slate-700" />
                ESIC Eligible (Gross ≤ ₹21,000/mo)
              </label>
              <label className="min-h-11 inline-flex items-center gap-2 cursor-pointer">
                <input type="checkbox" checked={pfOptOut} onChange={(e) => setPfOptOut(e.target.checked)} className="rounded border-slate-700" />
                PF Opt-Out
              </label>
            </div>
          </div>

          {/* Section 3: Salary Structure */}
          <div className="space-y-3 border-t border-slate-800 pt-4">
            <div className="text-xs font-semibold uppercase tracking-wider text-emerald-400">3. Salary Structure (INR)</div>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              <div>
                <label className="mb-1 block text-xs text-slate-400">Annual CTC (₹)</label>
                <input required type="number" min={100000} value={annualCtc} onChange={(e) => handleCtcChange(e.target.value)} className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 text-sm text-white" />
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-400">Monthly Basic (₹)</label>
                <input required type="number" min={0} value={monthlyBasic} onChange={(e) => setMonthlyBasic(e.target.value)} className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 text-sm text-white" />
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-400">Monthly HRA (₹)</label>
                <input required type="number" min={0} value={monthlyHra} onChange={(e) => setMonthlyHra(e.target.value)} className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 text-sm text-white" />
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-400">Special Allowance (₹)</label>
                <input required type="number" min={0} value={monthlySpecial} onChange={(e) => setMonthlySpecial(e.target.value)} className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 text-sm text-white" />
              </div>
            </div>
          </div>

          {/* Section 4: Bank Details */}
          <div className="space-y-3 border-t border-slate-800 pt-4">
            <div className="text-xs font-semibold uppercase tracking-wider text-emerald-400">4. Bank Account (NEFT / IMPS / CMS)</div>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <div>
                <label className="mb-1 block text-xs text-slate-400">Bank Name</label>
                <input required placeholder="e.g. HDFC Bank" value={bankName} onChange={(e) => setBankName(e.target.value)} className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 text-sm text-white" />
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-400">Account Number</label>
                <input required placeholder="Account Number" value={bankAcc} onChange={(e) => setBankAcc(e.target.value)} className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 text-sm text-white" />
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-400">IFSC Code (11 chars)</label>
                <input required maxLength={11} minLength={11} placeholder="HDFC0000001" value={bankIfsc} onChange={(e) => setBankIfsc(e.target.value.toUpperCase())} className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 text-sm font-mono text-white" />
              </div>
            </div>
          </div>

          <button
            disabled={submitting}
            type="submit"
            className="min-h-11 w-full rounded-lg bg-emerald-600 text-sm font-medium text-white hover:bg-emerald-500 disabled:opacity-50"
          >
            {submitting ? 'Saving Employee...' : 'Save Employee & Salary Structure'}
          </button>
        </form>
      </div>
    </div>
  );
}
