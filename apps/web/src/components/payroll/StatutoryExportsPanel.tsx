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
    </div>
  );
}
