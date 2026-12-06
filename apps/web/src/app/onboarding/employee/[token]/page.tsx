'use client';

import React, { useEffect, useState } from 'react';
import Link from 'next/link';
import { useParams } from 'next/navigation';
import { CheckCircle2, ShieldCheck } from 'lucide-react';
import { fetchApi } from '@/lib/api';

export default function EmployeeSelfOnboardingPage() {
  const params = useParams<{ token: string }>();
  const token = params?.token || '';
  const [loading, setLoading] = useState(true);
  const [tokenError, setTokenError] = useState<string | null>(null);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [done, setDone] = useState(false);
  const [companyName, setCompanyName] = useState('');
  const [firstName, setFirstName] = useState('');
  const [lastName, setLastName] = useState('');
  const [phone, setPhone] = useState('');
  const [pan, setPan] = useState('');
  const [bankName, setBankName] = useState('');
  const [accountNumber, setAccountNumber] = useState('');
  const [ifsc, setIfsc] = useState('');
  const [taxRegime, setTaxRegime] = useState('new_115bac');
  const [password, setPassword] = useState('');
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (!token) {
      setTokenError('Missing or invalid onboarding link.');
      setLoading(false);
      return;
    }
    fetchApi(`/api/v1/payroll/onboarding/${token}`)
      .then((res) => {
        setCompanyName(res.company_name || '');
        setFirstName(res.first_name || '');
        setLastName(res.last_name || '');
      })
      .catch((err: unknown) => {
        setTokenError(err instanceof Error ? err.message : 'Invalid or expired onboarding link.');
      })
      .finally(() => setLoading(false));
  }, [token]);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setSubmitError(null);
    try {
      await fetchApi(`/api/v1/payroll/onboarding/${token}/complete`, {
        method: 'POST',
        body: JSON.stringify({
          first_name: firstName,
          last_name: lastName,
          phone: phone || undefined,
          pan_number: pan.toUpperCase(),
          bank_name: bankName,
          bank_account_number: accountNumber,
          bank_ifsc_code: ifsc.toUpperCase(),
          tax_regime: taxRegime,
          password: password || undefined,
        }),
      });
      setDone(true);
    } catch (err: unknown) {
      setSubmitError(err instanceof Error ? err.message : 'Onboarding failed');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex items-center justify-center p-4">
      <div className="w-full max-w-lg rounded-2xl border border-slate-800 bg-slate-900/70 p-6 sm:p-8 space-y-6">
        <div className="flex items-center gap-3">
          <ShieldCheck className="h-7 w-7 text-emerald-400" />
          <div>
            <h1 className="text-xl font-bold text-white">Employee Self-Onboarding</h1>
            <p className="text-xs text-slate-400">{companyName || 'b00k5 Payroll'}</p>
          </div>
        </div>

        {loading ? (
          <div className="h-32 animate-pulse rounded-xl bg-slate-800" />
        ) : done ? (
          <div className="rounded-xl border border-emerald-700/50 bg-emerald-950/30 p-6 text-center space-y-4">
            <CheckCircle2 className="mx-auto h-10 w-10 text-emerald-400" />
            <h2 className="text-lg font-semibold text-white">You’re all set!</h2>
            <p className="text-sm text-slate-300">
              Your PAN, bank details, and tax regime are saved. Sign in to view payslips and Form 16 anytime.
            </p>
            <Link
              href="/login"
              className="min-h-11 inline-flex items-center justify-center rounded-lg bg-emerald-600 px-5 text-sm font-medium text-white hover:bg-emerald-500"
            >
              Sign In to Employee Portal
            </Link>
          </div>
        ) : tokenError ? (
          <div className="rounded-xl border border-rose-800 bg-rose-950/30 p-4 text-sm text-rose-200">{tokenError}</div>
        ) : (
          <form onSubmit={submit} className="space-y-4">
            {submitError && (
              <div className="rounded-xl border border-rose-800 bg-rose-950/30 p-3 text-sm text-rose-200">
                {submitError}
              </div>
            )}
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label className="mb-1 block text-xs text-slate-400">First Name</label>
                <input required placeholder="First Name" value={firstName} onChange={(e) => setFirstName(e.target.value)} className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-white" />
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-400">Last Name</label>
                <input required placeholder="Last Name" value={lastName} onChange={(e) => setLastName(e.target.value)} className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-white" />
              </div>
            </div>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label className="mb-1 block text-xs text-slate-400">PAN Number</label>
                <input required maxLength={10} minLength={10} placeholder="PAN (e.g. ABCDE1234F)" value={pan} onChange={(e) => setPan(e.target.value.toUpperCase())} className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-white" />
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-400">Phone</label>
                <input placeholder="Phone" value={phone} onChange={(e) => setPhone(e.target.value)} className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-white" />
              </div>
            </div>
            <div>
              <label className="mb-1 block text-xs text-slate-400">Bank Name</label>
              <input required placeholder="Bank Name" value={bankName} onChange={(e) => setBankName(e.target.value)} className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-white" />
            </div>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label className="mb-1 block text-xs text-slate-400">Bank Account Number</label>
                <input required placeholder="Bank Account Number" value={accountNumber} onChange={(e) => setAccountNumber(e.target.value)} className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-white" />
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-400">IFSC Code</label>
                <input required maxLength={11} minLength={11} placeholder="IFSC Code (11 chars)" value={ifsc} onChange={(e) => setIfsc(e.target.value.toUpperCase())} className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-white" />
              </div>
            </div>
            <div>
              <label className="mb-1 block text-xs text-slate-400">Income Tax Regime</label>
              <select aria-label="Tax regime" value={taxRegime} onChange={(e) => setTaxRegime(e.target.value)} className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-white">
                <option value="new_115bac">New Tax Regime (Sec 115BAC)</option>
                <option value="old_regime">Old Tax Regime (Chapter VI-A)</option>
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs text-slate-400">ESS Portal Password (min 8 chars)</label>
              <input required minLength={8} type="password" placeholder="Create ESS Password (min 8 chars)" value={password} onChange={(e) => setPassword(e.target.value)} className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-white" />
            </div>
            <button disabled={submitting} type="submit" className="min-h-11 w-full rounded-lg bg-emerald-600 text-sm font-medium text-white hover:bg-emerald-500 disabled:opacity-50">
              {submitting ? 'Submitting...' : 'Complete Onboarding'}
            </button>
          </form>
        )}
      </div>
    </div>
  );
}
