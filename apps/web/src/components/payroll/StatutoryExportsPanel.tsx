'use client';

import React from 'react';
import { Download } from 'lucide-react';
import { fetchRawApi } from '@/lib/api';
import { showToast } from '@/lib/toast';
import type { WizardPayrollRun } from './PayrollRunWizard';

interface Props {
  activeRun: WizardPayrollRun | null;
}

export function StatutoryExportsPanel({ activeRun }: Props) {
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

  if (!activeRun) {
    return (
      <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-6 text-sm text-slate-400">
        Select or create a payroll run to export EPFO ECR, ESIC, Professional Tax, and Bank CMS files.
      </div>
    );
  }

  const exports = [
    { label: 'EPFO ECR (.txt)', path: `/api/v1/payroll/runs/${activeRun.id}/export/epfo-ecr`, file: `${activeRun.run_number}_epfo_ecr.txt` },
    { label: 'ESIC Return (.csv)', path: `/api/v1/payroll/runs/${activeRun.id}/export/esic`, file: `${activeRun.run_number}_esic.csv` },
    { label: 'Professional Tax (.csv)', path: `/api/v1/payroll/runs/${activeRun.id}/export/pt`, file: `${activeRun.run_number}_pt.csv` },
    { label: 'HDFC Bank CMS (.csv)', path: `/api/v1/payroll/runs/${activeRun.id}/export/bank-cms?bank_format=hdfc`, file: `${activeRun.run_number}_hdfc_cms.csv` },
    { label: 'Contractor Bank CMS (.csv)', path: `/api/v1/payroll/contractor-payments/export/bank-cms?bank_format=hdfc`, file: `contractor_hdfc_cms.csv` },
  ];

  return (
    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
      {exports.map((ex) => (
        <button
          key={ex.label}
          onClick={() => download(ex.path, ex.file)}
          className="min-h-[44px] flex items-center justify-between rounded-xl border border-slate-800 bg-slate-900/60 p-4 text-left text-sm font-medium text-white hover:border-emerald-500/50 hover:bg-slate-900"
        >
          <span>{ex.label}</span>
          <Download className="h-4 w-4 text-emerald-400" />
        </button>
      ))}
    </div>
  );
}
