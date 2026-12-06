'use client';

import React, { useEffect, useState } from 'react';
import { Download, KeyRound, CheckCircle2 } from 'lucide-react';
import { fetchApi, fetchRawApi } from '@/lib/api';
import { showToast } from '@/lib/toast';
import type { WizardPayrollRun } from './PayrollRunWizard';

interface Props {
  activeRun: WizardPayrollRun | null;
}

export function StatutoryExportsPanel({ activeRun }: Props) {
  const [rzpConfigured, setRzpConfigured] = useState(false);
  const [rzpAccount, setRzpAccount] = useState('');
  const [keyId, setKeyId] = useState('');
  const [keySecret, setKeySecret] = useState('');
  const [whSecret, setWhSecret] = useState('');
  const [saving, setSaving] = useState(false);

  // Form 24Q & Challan Remittance state
  const [f24qQuarter, setF24qQuarter] = useState<'Q1' | 'Q2' | 'Q3' | 'Q4'>('Q3');
  const [f24qFy, setF24qFy] = useState('2026-27');
  const [f24qData, setF24qData] = useState<{ total_tds_deducted: number; total_tds_deposited: number; deductees: Array<{ employee_name: string; pan: string; tds_amount: number; status: string }> } | null>(null);
  const [remitType, setRemitType] = useState<'TDS_192' | 'EPF' | 'ESIC' | 'PT'>('TDS_192');
  const [remitAmount, setRemitAmount] = useState('');
  const [remitChallanRef, setRemitChallanRef] = useState('');
  const [remitBsr, setRemitBsr] = useState('0510002');
  const [remitDate, setRemitDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [remitting, setRemitting] = useState(false);

  useEffect(() => {
    fetchApi('/api/v1/payroll/integrations/razorpayx')
      .then((res) => {
        setRzpConfigured(Boolean(res?.configured));
        if (res?.source_account_number) setRzpAccount(res.source_account_number);
      })
      .catch(() => {});
  }, []);

  const saveRazorpayX = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      await fetchApi('/api/v1/payroll/integrations/razorpayx', {
        method: 'POST',
        body: JSON.stringify({
          key_id: keyId.trim(),
          key_secret: keySecret.trim(),
          source_account_number: rzpAccount.trim(),
          webhook_secret: whSecret.trim() || undefined,
        }),
      });
      setRzpConfigured(true);
      setKeyId('');
      setKeySecret('');
      setWhSecret('');
      showToast('RazorpayX payout credentials saved (encrypted)', 'success');
    } catch (err: unknown) {
      showToast(err instanceof Error ? err.message : 'Failed to save RazorpayX config', 'error');
    } finally {
      setSaving(false);
    }
  };

  const download = async (path: string, filename: string) => {
    try {
      const res = await fetchRawApi(path);
      if (!res.ok) throw new Error('Export failed');
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = filename;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err: unknown) {
      showToast(err instanceof Error ? err.message : 'Download failed', 'error');
    }
  };

  const [bankFormat, setBankFormat] = useState<'hdfc_enet' | 'icici_cms' | 'sbi_cmp'>('hdfc_enet');
  const formatLabel = bankFormat === 'hdfc_enet' ? 'HDFC ENet' : bankFormat === 'icici_cms' ? 'ICICI CMS' : 'SBI CMP';

  const exports = activeRun
    ? [
        { label: 'EPFO ECR (.txt)', path: `/api/v1/payroll/runs/${activeRun.id}/export/epfo-ecr`, file: `${activeRun.run_number}_epfo_ecr.txt` },
        { label: 'ESIC Return (.csv)', path: `/api/v1/payroll/runs/${activeRun.id}/export/esic`, file: `${activeRun.run_number}_esic.csv` },
        { label: 'Professional Tax (.csv)', path: `/api/v1/payroll/runs/${activeRun.id}/export/pt`, file: `${activeRun.run_number}_pt.csv` },
        { label: `${formatLabel} Bank CMS (.csv)`, path: `/api/v1/payroll/runs/${activeRun.id}/export/bank-cms?bank_format=${bankFormat}`, file: `${activeRun.run_number}_${bankFormat}_cms.csv` },
        { label: `Contractor ${formatLabel} CMS (.csv)`, path: `/api/v1/payroll/contractor-payments/export/bank-cms?bank_format=${bankFormat}`, file: `contractor_${bankFormat}_cms.csv` },
      ]
    : [];

  return (
    <div className="space-y-6">
      {!activeRun ? (
        <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-6 text-sm text-slate-400">
          Select or create a payroll run to export EPFO ECR, ESIC, Professional Tax, and Bank CMS files.
        </div>
      ) : (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center gap-3">
            <label htmlFor="statutory-bank-format" className="text-xs font-medium text-slate-400">Bank CMS Format</label>
            <select
              id="statutory-bank-format"
              value={bankFormat}
              onChange={(e) => setBankFormat(e.target.value as 'hdfc_enet' | 'icici_cms' | 'sbi_cmp')}
              className="min-h-11 rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-white"
            >
              <option value="hdfc_enet">HDFC ENet</option>
              <option value="icici_cms">ICICI CMS</option>
              <option value="sbi_cmp">SBI CMP</option>
            </select>
          </div>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {exports.map((ex) => (
              <button
                key={ex.label}
                onClick={() => download(ex.path, ex.file)}
                className="min-h-11 flex items-center justify-between rounded-xl border border-slate-800 bg-slate-900/60 p-4 text-left text-sm font-medium text-white hover:border-emerald-500/50 hover:bg-slate-900"
              >
                <span>{ex.label}</span>
                <Download className="h-4 w-4 text-emerald-400" />
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Optional RazorpayX Payout Adapter Configuration */}
      <form onSubmit={saveRazorpayX} className="rounded-xl border border-slate-800 bg-slate-900/60 p-6 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <KeyRound className="h-4 w-4 text-emerald-400" />
            <h3 className="text-base font-semibold text-white">RazorpayX Payout Rail (Optional)</h3>
          </div>
          {rzpConfigured && (
            <span className="inline-flex items-center gap-1 text-xs font-medium text-emerald-400">
              <CheckCircle2 className="h-3.5 w-3.5" /> Configured ({rzpAccount})
            </span>
          )}
        </div>
        <p className="text-xs text-slate-400">
          Leave unconfigured to use Bank CMS CSV exports. Owner-only; credentials are encrypted at rest.
        </p>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div>
            <label className="mb-1 block text-xs text-slate-400">RazorpayX Key ID</label>
            <input required placeholder="rzp_live_..." value={keyId} onChange={(e) => setKeyId(e.target.value)} className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-white" />
          </div>
          <div>
            <label className="mb-1 block text-xs text-slate-400">RazorpayX Key Secret</label>
            <input required type="password" placeholder="Key Secret" value={keySecret} onChange={(e) => setKeySecret(e.target.value)} className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-white" />
          </div>
          <div>
            <label className="mb-1 block text-xs text-slate-400">Source Current Account Number</label>
            <input required placeholder="23232300..." value={rzpAccount} onChange={(e) => setRzpAccount(e.target.value)} className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-white" />
          </div>
          <div>
            <label className="mb-1 block text-xs text-slate-400">Webhook Secret (HMAC-SHA256)</label>
            <input type="password" placeholder="Optional webhook secret" value={whSecret} onChange={(e) => setWhSecret(e.target.value)} className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-white" />
          </div>
        </div>
        <button disabled={saving} type="submit" className="min-h-11 rounded-lg bg-emerald-600 px-5 text-sm font-medium text-white hover:bg-emerald-500 disabled:opacity-50">
          {saving ? 'Encrypting & Saving...' : 'Save RazorpayX Config'}
        </button>
      </form>

      {/* Form 24Q Quarterly Summary & Statutory Challan Remittance */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-6 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-base font-semibold text-white">Form 24Q (Sec 192 Salary TDS)</h3>
            <div className="flex items-center gap-2">
              <input aria-label="Form 24Q FY" value={f24qFy} onChange={(e) => setF24qFy(e.target.value)} className="min-h-11 w-24 rounded-lg border border-slate-700 bg-slate-950 px-2 text-xs text-white" />
              <select aria-label="Form 24Q Quarter" value={f24qQuarter} onChange={(e) => setF24qQuarter(e.target.value as 'Q1' | 'Q2' | 'Q3' | 'Q4')} className="min-h-11 rounded-lg border border-slate-700 bg-slate-950 px-2 text-xs text-white">
                <option value="Q1">Q1</option>
                <option value="Q2">Q2</option>
                <option value="Q3">Q3</option>
                <option value="Q4">Q4</option>
              </select>
              <button
                type="button"
                onClick={async () => {
                  try {
                    const data = await fetchApi(`/api/v1/payroll/statutory/form-24q?fiscal_year=${encodeURIComponent(f24qFy)}&quarter=${f24qQuarter}`);
                    setF24qData(data);
                  } catch (err: unknown) {
                    showToast(err instanceof Error ? err.message : 'Failed to load Form 24Q', 'error');
                  }
                }}
                className="min-h-11 rounded-lg border border-slate-700 bg-slate-800 px-3 text-xs text-white hover:bg-slate-700"
              >
                Load 24Q
              </button>
            </div>
          </div>
          {f24qData && (
            <div className="space-y-2 text-xs text-slate-300">
              <div>Deducted: ₹{Number(f24qData.total_tds_deducted || 0).toLocaleString('en-IN')} · Deposited: ₹{Number(f24qData.total_tds_deposited || 0).toLocaleString('en-IN')}</div>
              <div className="max-h-40 overflow-y-auto space-y-1">
                {f24qData.deductees.map((d, idx) => (
                  <div key={idx} className="flex justify-between rounded border border-slate-800 bg-slate-950 px-2.5 py-1.5">
                    <span>{d.employee_name} ({d.pan})</span>
                    <span>₹{Number(d.tds_amount).toLocaleString('en-IN')} · {d.status}</span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>

        <form
          onSubmit={async (e) => {
            e.preventDefault();
            setRemitting(true);
            try {
              const params = new URLSearchParams({
                liability_type: remitType,
                fiscal_year: f24qFy,
                quarter: f24qQuarter,
                payment_date: remitDate,
                amount: remitAmount,
                challan_ref: remitChallanRef,
                bsr_code: remitBsr,
              });
              await fetchApi(`/api/v1/payroll/statutory/remit-challan?${params.toString()}`, { method: 'POST' });
              showToast('Statutory challan remitted & posted to GL', 'success');
              setRemitAmount('');
              setRemitChallanRef('');
            } catch (err: unknown) {
              showToast(err instanceof Error ? err.message : 'Challan remittance failed', 'error');
            } finally {
              setRemitting(false);
            }
          }}
          className="rounded-xl border border-slate-800 bg-slate-900/60 p-6 space-y-4"
        >
          <h3 className="text-base font-semibold text-white">Record Statutory Challan Remittance</h3>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="mb-1 block text-xs text-slate-400">Liability</label>
              <select aria-label="Statutory liability" value={remitType} onChange={(e) => setRemitType(e.target.value as 'TDS_192' | 'EPF' | 'ESIC' | 'PT')} className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-white">
                <option value="TDS_192">TDS u/s 192 (ITNS 281)</option>
                <option value="EPF">EPF Challan</option>
                <option value="ESIC">ESIC Challan</option>
                <option value="PT">Professional Tax</option>
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs text-slate-400">Amount (₹)</label>
              <input required type="number" min={1} step="0.01" value={remitAmount} onChange={(e) => setRemitAmount(e.target.value)} className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-white" />
            </div>
            <div>
              <label className="mb-1 block text-xs text-slate-400">Challan Serial (3-10 chars)</label>
              <input required minLength={3} maxLength={10} placeholder="00142" value={remitChallanRef} onChange={(e) => setRemitChallanRef(e.target.value)} className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-white" />
            </div>
            <div>
              <label className="mb-1 block text-xs text-slate-400">BSR Code (7 digits)</label>
              <input required minLength={7} maxLength={7} value={remitBsr} onChange={(e) => setRemitBsr(e.target.value)} className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-white" />
            </div>
            <div className="col-span-2">
              <label className="mb-1 block text-xs text-slate-400">Payment Date</label>
              <input required type="date" value={remitDate} onChange={(e) => setRemitDate(e.target.value)} className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-white" />
            </div>
          </div>
          <button disabled={remitting} type="submit" className="min-h-11 rounded-lg bg-emerald-600 px-5 text-sm font-medium text-white hover:bg-emerald-500 disabled:opacity-50">
            {remitting ? 'Recording...' : 'Record Challan & Clear GL'}
          </button>
        </form>
      </div>
    </div>
  );
}
