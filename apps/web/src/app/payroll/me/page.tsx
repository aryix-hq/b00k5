'use client';

import React, { useEffect, useState } from 'react';
import { Sidebar } from '@/components/Sidebar';
import { Navbar } from '@/components/Navbar';
import { Download, FileText, Save, ShieldCheck } from 'lucide-react';
import { fetchApi, fetchRawApi } from '@/lib/api';
import { showToast } from '@/lib/toast';

interface EssPayslip {
  id: string;
  payslip_number: string;
  month?: number;
  year?: number;
  fiscal_year?: string;
  gross_earnings: number;
  total_deductions: number;
  net_salary: number;
  tds_deducted: number;
  employee_pf: number;
  professional_tax: number;
}

interface EssEmployee {
  id: string;
  first_name: string;
  last_name: string;
  email: string;
  phone?: string;
  bank_name: string;
  bank_account_number: string;
  bank_ifsc_code: string;
  tax_regime: string;
  uan_number?: string;
  esic_number?: string;
}

export default function EmployeeSelfServicePage() {
  const [loading, setLoading] = useState(true);
  const [employee, setEmployee] = useState<EssEmployee | null>(null);
  const [payslips, setPayslips] = useState<EssPayslip[]>([]);
  const [phone, setPhone] = useState('');
  const [bankName, setBankName] = useState('');
  const [bankAcc, setBankAcc] = useState('');
  const [bankIfsc, setBankIfsc] = useState('');
  const [taxRegime, setTaxRegime] = useState('new_115bac');
  const [uanNumber, setUanNumber] = useState('');
  const [esicNumber, setEsicNumber] = useState('');
  const [saving, setSaving] = useState(false);

  // Chapter VI-A Tax Declaration state
  const [decFy, setDecFy] = useState('2026-27');
  const [dec80cLic, setDec80cLic] = useState('0');
  const [dec80cPpf, setDec80cPpf] = useState('0');
  const [dec80d, setDec80d] = useState('0');
  const [dec24b, setDec24b] = useState('0');
  const [decRent, setDecRent] = useState('0');
  const [decLandlordPan, setDecLandlordPan] = useState('');
  const [decMetro, setDecMetro] = useState(false);
  const [proofUploading, setProofUploading] = useState(false);
  const [proofPath, setProofPath] = useState<string | null>(null);
  const [submittingDec, setSubmittingDec] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);

  useEffect(() => {
    const load = async () => {
      try {
        const [slips, profile] = await Promise.all([
          fetchApi('/api/v1/payroll/my-payslips'),
          fetchApi('/api/v1/payroll/ess/me'),
        ]);
        setPayslips(Array.isArray(slips) ? slips : []);
        if (profile?.employee) {
          const e = profile.employee as EssEmployee;
          setEmployee(e);
          setPhone(e.phone || '');
          setBankName(e.bank_name || '');
          setBankAcc(e.bank_account_number || '');
          setBankIfsc(e.bank_ifsc_code || '');
          setTaxRegime(e.tax_regime || 'new_115bac');
          setUanNumber(e.uan_number || '');
          setEsicNumber(e.esic_number || '');
        }
      } catch (err: unknown) {
        const msg = err instanceof Error ? err.message : 'Failed to load employee portal';
        setLoadError(msg);
        showToast(msg, 'error');
      } finally {
        setLoading(false);
      }
    };
    load();
  }, []);

  const saveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      await fetchApi('/api/v1/payroll/ess/me', {
        method: 'PUT',
        body: JSON.stringify({
          phone,
          uan_number: uanNumber || undefined,
          esic_number: esicNumber || undefined,
          bank_name: bankName,
          bank_account_number: bankAcc,
          bank_ifsc_code: bankIfsc,
          tax_regime: taxRegime,
        }),
      });
      showToast('Profile & tax regime updated', 'success');
    } catch (err: unknown) {
      showToast(err instanceof Error ? err.message : 'Update failed', 'error');
    } finally {
      setSaving(false);
    }
  };

  const submitTaxDeclaration = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmittingDec(true);
    try {
      await fetchApi('/api/v1/payroll/ess/tax-declarations', {
        method: 'POST',
        body: JSON.stringify({
          fiscal_year: decFy,
          regime: taxRegime,
          sec_80c_lic: Number(dec80cLic || 0),
          sec_80c_ppf: Number(dec80cPpf || 0),
          sec_80d_self_family: Number(dec80d || 0),
          sec_24b_home_loan_interest: Number(dec24b || 0),
          annual_rent_paid: Number(decRent || 0),
          landlord_pan: decLandlordPan.trim() ? decLandlordPan.trim().toUpperCase() : undefined,
          is_metro_city: decMetro,
        }),
      });
      showToast('Chapter VI-A tax declaration submitted', 'success');
    } catch (err: unknown) {
      showToast(err instanceof Error ? err.message : 'Submission failed', 'error');
    } finally {
      setSubmittingDec(false);
    }
  };

  const downloadPayslipPdf = async (slip: EssPayslip) => {
    try {
      const res = await fetchRawApi(`/api/v1/payroll/payslips/${slip.id}/pdf`);
      if (!res.ok) throw new Error('Payslip PDF unavailable');
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `${slip.payslip_number}.pdf`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err: unknown) {
      showToast(err instanceof Error ? err.message : 'Payslip download failed', 'error');
    }
  };

  const uploadTaxProof = async (file: File) => {
    setProofUploading(true);
    try {
      const fd = new FormData();
      fd.append('file', file);
      const res = await fetchRawApi(`/api/v1/payroll/ess/tax-declarations/proofs?fiscal_year=${encodeURIComponent(decFy)}`, {
        method: 'POST',
        body: fd,
      });
      if (!res.ok) throw new Error('Proof upload failed');
      const data = await res.json();
      setProofPath(data.vault_path || file.name);
      showToast('Tax proof uploaded to vault', 'success');
    } catch (err: unknown) {
      showToast(err instanceof Error ? err.message : 'Proof upload failed', 'error');
    } finally {
      setProofUploading(false);
    }
  };

  const downloadForm16 = async () => {
    if (!employee) return;
    try {
      const res = await fetchRawApi(`/api/v1/payroll/employees/${employee.id}/form-16/pdf`);
      if (!res.ok) throw new Error('Form 16 PDF unavailable');
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `Form16_${employee.first_name}_${employee.last_name}.pdf`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err: unknown) {
      showToast(err instanceof Error ? err.message : 'Form 16 download failed', 'error');
    }
  };

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex">
      <Sidebar />
      <div className="flex-1 flex flex-col min-w-0">
        <Navbar />
        <main className="p-4 sm:p-8 max-w-4xl w-full mx-auto space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <h1 className="text-2xl font-bold text-white">Employee Self-Service</h1>
              <p className="text-sm text-slate-400">Your payslips, Form 16, bank details & tax regime</p>
            </div>
            {employee && (
              <button
                onClick={downloadForm16}
                className="min-h-11 inline-flex items-center gap-2 rounded-lg bg-emerald-600 px-4 text-sm font-medium text-white hover:bg-emerald-500"
              >
                <Download className="h-4 w-4" /> Download Form 16 PDF
              </button>
            )}
          </div>

          {loading ? (
            <div className="h-40 animate-pulse rounded-xl bg-slate-900" />
          ) : loadError ? (
            <div className="rounded-xl border border-rose-800 bg-rose-950/30 p-6 text-sm text-rose-200">
              {loadError}
            </div>
          ) : !employee ? (
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-6 text-sm text-slate-300">
              No employee record is linked to your email in this organization yet.
            </div>
          ) : (
            <>
              <section className="space-y-3">
                <h2 className="text-base font-semibold text-white flex items-center gap-2">
                  <FileText className="h-4 w-4 text-emerald-400" /> Payslips
                </h2>
                {payslips.length === 0 ? (
                  <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-6 text-sm text-slate-400">
                    No payslips generated yet.
                  </div>
                ) : (
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    {payslips.map((p) => (
                      <div key={p.id} className="rounded-xl border border-slate-800 bg-slate-900/60 p-4 space-y-2">
                        <div className="flex items-center justify-between">
                          <span className="font-semibold text-white">{p.month}/{p.year}</span>
                          <span className="text-xs text-slate-400">{p.payslip_number}</span>
                        </div>
                        <div className="text-xl font-bold text-emerald-400">
                          ₹{Number(p.net_salary || 0).toLocaleString('en-IN', { minimumFractionDigits: 2 })}
                        </div>
                        <p className="text-xs text-slate-400">
                          Gross: ₹{Number(p.gross_earnings || 0).toLocaleString('en-IN')} · TDS: ₹{Number(p.tds_deducted || 0).toLocaleString('en-IN')} · PF: ₹{Number(p.employee_pf || 0).toLocaleString('en-IN')}
                        </p>
                        <button
                          onClick={() => downloadPayslipPdf(p)}
                          className="min-h-11 inline-flex items-center gap-1.5 rounded-lg border border-slate-700 px-3 text-xs font-medium text-emerald-300 hover:bg-slate-800"
                        >
                          <Download className="h-3.5 w-3.5" /> Download PDF
                        </button>
                      </div>
                    ))}
                  </div>
                )}
              </section>

              <form onSubmit={saveProfile} className="rounded-xl border border-slate-800 bg-slate-900/60 p-6 space-y-4">
                <h2 className="text-base font-semibold text-white flex items-center gap-2">
                  <ShieldCheck className="h-4 w-4 text-emerald-400" /> Bank & Tax Regime Settings
                </h2>
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                  <div>
                    <label className="mb-1 block text-xs text-slate-400">Phone</label>
                    <input
                      placeholder="Phone"
                      value={phone}
                      onChange={(e) => setPhone(e.target.value)}
                      className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-white"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs text-slate-400">Income Tax Regime</label>
                    <select
                      aria-label="Tax regime"
                      value={taxRegime}
                      onChange={(e) => setTaxRegime(e.target.value)}
                      className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-white"
                    >
                      <option value="new_115bac">New Regime (Sec 115BAC)</option>
                      <option value="old_regime">Old Regime (Chapter VI-A)</option>
                    </select>
                  </div>
                  <div>
                    <label className="mb-1 block text-xs text-slate-400">Bank Name</label>
                    <input
                      placeholder="Bank Name"
                      value={bankName}
                      onChange={(e) => setBankName(e.target.value)}
                      className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-white"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs text-slate-400">Bank Account Number</label>
                    <input
                      placeholder="Account Number"
                      value={bankAcc}
                      onChange={(e) => setBankAcc(e.target.value)}
                      className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-white"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs text-slate-400">IFSC Code</label>
                    <input
                      placeholder="IFSC Code"
                      value={bankIfsc}
                      onChange={(e) => setBankIfsc(e.target.value.toUpperCase())}
                      className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-white"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs text-slate-400">UAN (12 digits)</label>
                    <input
                      maxLength={12}
                      placeholder="EPFO UAN"
                      value={uanNumber}
                      onChange={(e) => setUanNumber(e.target.value)}
                      className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-white"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs text-slate-400">ESIC Number</label>
                    <input
                      maxLength={17}
                      placeholder="ESIC IP Number"
                      value={esicNumber}
                      onChange={(e) => setEsicNumber(e.target.value)}
                      className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-white"
                    />
                  </div>
                </div>
                <button
                  disabled={saving}
                  type="submit"
                  className="min-h-11 inline-flex items-center gap-2 rounded-lg bg-emerald-600 px-5 text-sm font-medium text-white hover:bg-emerald-500 disabled:opacity-50"
                >
                  <Save className="h-4 w-4" /> {saving ? 'Saving...' : 'Save Changes'}
                </button>
              </form>

              <form onSubmit={submitTaxDeclaration} className="rounded-xl border border-slate-800 bg-slate-900/60 p-6 space-y-4">
                <h2 className="text-base font-semibold text-white">Chapter VI-A Investment &amp; HRA Declaration</h2>
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
                  <div>
                    <label className="mb-1 block text-xs text-slate-400">Fiscal Year</label>
                    <input value={decFy} onChange={(e) => setDecFy(e.target.value)} className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-white" />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs text-slate-400">Sec 80C LIC (₹)</label>
                    <input type="number" min={0} value={dec80cLic} onChange={(e) => setDec80cLic(e.target.value)} className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-white" />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs text-slate-400">Sec 80C PPF (₹)</label>
                    <input type="number" min={0} value={dec80cPpf} onChange={(e) => setDec80cPpf(e.target.value)} className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-white" />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs text-slate-400">Sec 80D Health Ins. (₹)</label>
                    <input type="number" min={0} value={dec80d} onChange={(e) => setDec80d(e.target.value)} className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-white" />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs text-slate-400">Sec 24(b) Home Loan Int. (₹)</label>
                    <input type="number" min={0} value={dec24b} onChange={(e) => setDec24b(e.target.value)} className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-white" />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs text-slate-400">Annual Rent Paid (₹)</label>
                    <input type="number" min={0} value={decRent} onChange={(e) => setDecRent(e.target.value)} className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-white" />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs text-slate-400">Landlord PAN (if rent &gt; ₹1L/yr)</label>
                    <input maxLength={10} placeholder="10-character PAN" value={decLandlordPan} onChange={(e) => setDecLandlordPan(e.target.value.toUpperCase())} className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm font-mono text-white" />
                  </div>
                  <div className="flex items-end">
                    <label className="min-h-11 inline-flex items-center gap-2 text-xs text-slate-300 cursor-pointer">
                      <input type="checkbox" checked={decMetro} onChange={(e) => setDecMetro(e.target.checked)} className="rounded border-slate-700" />
                      Metro City (Mumbai / Delhi / Chennai / Kolkata — 50% HRA)
                    </label>
                  </div>
                  <div>
                    <label className="mb-1 block text-xs text-slate-400">Upload Investment / Rent Proof (PDF/JPG)</label>
                    <input
                      type="file"
                      accept=".pdf,.jpg,.jpeg,.png"
                      disabled={proofUploading}
                      onChange={(e) => {
                        const f = e.target.files?.[0];
                        if (f) uploadTaxProof(f);
                      }}
                      className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-300"
                    />
                    {proofPath && <p className="mt-1 text-xs text-emerald-400">Uploaded: {proofPath}</p>}
                  </div>
                </div>
                <button
                  disabled={submittingDec}
                  type="submit"
                  className="min-h-11 inline-flex items-center gap-2 rounded-lg bg-emerald-600 px-5 text-sm font-medium text-white hover:bg-emerald-500 disabled:opacity-50"
                >
                  <Save className="h-4 w-4" /> {submittingDec ? 'Submitting...' : 'Submit Declaration'}
                </button>
              </form>
            </>
          )}
        </main>
      </div>
    </div>
  );
}
