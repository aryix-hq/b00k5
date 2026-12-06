'use client';

import React, { useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  FileText,
  Lock,
  Play,
  RefreshCw,
  Send,
  ShieldCheck,
  X,
  Zap,
} from 'lucide-react';
import { fetchApi, fetchRawApi } from '@/lib/api';
import { showToast } from '@/lib/toast';

export interface WizardEmployee {
  id: string;
  employee_code: string;
  first_name: string;
  last_name: string;
  pan_number?: string;
  bank_account_number?: string;
  bank_ifsc_code?: string;
  tax_regime?: string;
  status: string;
}

export interface WizardPayslip {
  id: string;
  payroll_run_id: string;
  employee_id: string;
  employee_name?: string;
  employee_code?: string;
  payslip_number: string;
  total_days: number;
  paid_days: number;
  loss_of_pay_days: number;
  basic_earned: number;
  hra_earned: number;
  da_earned: number;
  conveyance_earned: number;
  special_allowance_earned: number;
  bonus_or_arrears: number;
  reimbursement_amount?: number;
  is_final_settlement?: boolean;
  gross_earnings: number;
  employee_pf: number;
  employee_esi: number;
  professional_tax: number;
  tds_deducted: number;
  total_deductions: number;
  net_salary: number;
  payout_status: string;
  payout_link_url?: string | null;
  gratuity_amount?: number;
  leave_encashment_amount?: number;
  advance_emi_deducted?: number;
  other_deductions?: number;
}

export interface WizardPayrollRun {
  id: string;
  run_number: string;
  run_type?: string;
  month: number;
  year: number;
  fiscal_year: string;
  status: string;
  total_employees: number;
  total_gross_pay: number;
  total_deductions: number;
  total_net_pay: number;
  total_tds_192: number;
  total_pt: number;
  rejection_reason?: string | null;
  payslips?: WizardPayslip[];
}

interface Props {
  runs: WizardPayrollRun[];
  employees: WizardEmployee[];
  activeRun: WizardPayrollRun | null;
  onSelectRun: (runId: string) => Promise<void>;
  onRefresh: () => Promise<void>;
  onCreateRun: (month: number, year: number, runType?: string) => Promise<void>;
  onNavigatePeople: () => void;
}

const MONTH_NAMES = [
  'Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun',
  'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec',
];

function fmtINR(v: number | undefined | null): string {
  return `₹${Number(v || 0).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

export function PayrollRunWizard({
  runs,
  employees,
  activeRun,
  onSelectRun,
  onRefresh,
  onCreateRun,
  onNavigatePeople,
}: Props) {
  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [drawerSlip, setDrawerSlip] = useState<WizardPayslip | null>(null);
  const [rejectReason, setRejectReason] = useState('');
  const [showRejectBox, setShowRejectBox] = useState(false);
  const [showDisburseModal, setShowDisburseModal] = useState(false);
  const [bankCoa, setBankCoa] = useState('1010');
  const [payoutUtr, setPayoutUtr] = useState('');
  const [disbDate, setDisbDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [bankFormat, setBankFormat] = useState<'hdfc_enet' | 'icici_cms' | 'sbi_cmp'>('hdfc_enet');
  const [showNewRunForm, setShowNewRunForm] = useState(false);
  const [draftEdits, setDraftEdits] = useState<Record<string, { lop: string; bonus: string; reimb: string }>>({});

  React.useEffect(() => {
    const next: Record<string, { lop: string; bonus: string; reimb: string }> = {};
    for (const s of activeRun?.payslips || []) {
      next[s.id] = {
        lop: String(Number(s.loss_of_pay_days || 0)),
        bonus: String(Number(s.bonus_or_arrears || 0)),
        reimb: String(Number(s.reimbursement_amount || 0)),
      };
    }
    setDraftEdits(next);
  }, [activeRun]);

  React.useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setDrawerSlip(null);
        setShowDisburseModal(false);
        setShowNewRunForm(false);
      }
    };
    document.addEventListener('keydown', onKeyDown);
    return () => document.removeEventListener('keydown', onKeyDown);
  }, []);

  const now = new Date();
  const [newMonth, setNewMonth] = useState(now.getMonth() + 1);
  const [newYear, setNewYear] = useState(now.getFullYear());
  const [newRunType, setNewRunType] = useState<'regular' | 'off_cycle' | 'fnf' | 'bonus'>('regular');

  // Pre-flight readiness check (Ergonomic Rule #2)
  const incompleteEmployees = employees.filter(
    (e) =>
      e.status === 'active' &&
      (!e.pan_number || e.pan_number.length !== 10 || !e.bank_account_number || !e.bank_ifsc_code || e.bank_ifsc_code.length !== 11)
  );

  const stepIndex = !activeRun
    ? 0
    : activeRun.status === 'draft' || activeRun.status === 'calculated'
    ? 0
    : activeRun.status === 'pending_approval' || activeRun.status === 'approved'
    ? 1
    : 2;

  const handleAdjustPayslip = async (
    slip: WizardPayslip,
    patch: { loss_of_pay_days?: number; bonus_or_arrears?: number; reimbursement_amount?: number; is_final_settlement?: boolean }
  ) => {
    if (!activeRun) return;
    setBusyAction(`slip-${slip.id}`);
    try {
      await fetchApi(`/api/v1/payroll/runs/${activeRun.id}/payslips/${slip.id}`, {
        method: 'PATCH',
        body: JSON.stringify(patch),
      });
      await onSelectRun(activeRun.id);
      showToast('Payslip recalculated', 'success');
    } catch (err: unknown) {
      setDraftEdits((prev) => ({
        ...prev,
        [slip.id]: {
          lop: String(Number(slip.loss_of_pay_days || 0)),
          bonus: String(Number(slip.bonus_or_arrears || 0)),
          reimb: String(Number(slip.reimbursement_amount || 0)),
        },
      }));
      showToast(err instanceof Error ? err.message : 'Failed to update payslip', 'error');
    } finally {
      setBusyAction(null);
    }
  };

  const runAction = async (label: string, path: string, body?: object) => {
    setBusyAction(label);
    try {
      await fetchApi(path, {
        method: 'POST',
        body: body ? JSON.stringify(body) : undefined,
      });
      await onRefresh();
      if (activeRun) await onSelectRun(activeRun.id);
      showToast(`${label} completed`, 'success');
    } catch (err: unknown) {
      showToast(err instanceof Error ? err.message : `${label} failed`, 'error');
    } finally {
      setBusyAction(null);
    }
  };

  const downloadFile = async (path: string, filename: string) => {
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

  return (
    <div className="space-y-6">
      {/* Ergonomic Rule #1: Single Context-Aware "Next Action" Hero Card */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-6 flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
        <div className="space-y-1">
          <div className="text-xs font-semibold uppercase tracking-wider text-emerald-400">
            {activeRun ? `${MONTH_NAMES[(activeRun.month || 1) - 1]} ${activeRun.year} · ${activeRun.run_number}` : 'Monthly Payroll'}
          </div>
          <h2 className="text-xl font-semibold text-white">
            {!activeRun
              ? 'Start this month’s payroll run in 3 steps'
              : activeRun.status === 'draft' || activeRun.status === 'calculated'
              ? `Review & Adjust ${activeRun.total_employees} employees (${fmtINR(activeRun.total_net_pay)} Net Pay)`
              : activeRun.status === 'pending_approval'
              ? `Waiting for Founder Approval (${fmtINR(activeRun.total_net_pay)} Net Pay)`
              : activeRun.status === 'approved'
              ? `Approved & Ready to Lock (${fmtINR(activeRun.total_net_pay)} Net Pay)`
              : activeRun.status === 'locked'
              ? `Locked · Ready to Pay & File (${fmtINR(activeRun.total_net_pay)} Net Pay)`
              : `Disbursed · ${fmtINR(activeRun.total_net_pay)} Settled`}
          </h2>
          {activeRun?.rejection_reason && (
            <p className="text-sm text-amber-400">Returned for edits: {activeRun.rejection_reason}</p>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-3">
          {!activeRun ? (
            <div className="flex items-center gap-2">
              <select
                aria-label="Payroll month"
                value={newMonth}
                onChange={(e) => setNewMonth(Number(e.target.value))}
                className="min-h-11 rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-white"
              >
                {MONTH_NAMES.map((m, i) => (
                  <option key={m} value={i + 1}>{m}</option>
                ))}
              </select>
              <input
                aria-label="Payroll year"
                type="number"
                value={newYear}
                onChange={(e) => setNewYear(Number(e.target.value))}
                className="min-h-11 w-24 rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-white"
              />
              <select
                aria-label="Payroll run type"
                value={newRunType}
                onChange={(e) => setNewRunType(e.target.value as 'regular' | 'off_cycle' | 'fnf' | 'bonus')}
                className="min-h-11 rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-white"
              >
                <option value="regular">Regular</option>
                <option value="off_cycle">Off-Cycle</option>
                <option value="fnf">F&amp;F Settlement</option>
                <option value="bonus">Bonus</option>
              </select>
              <button
                onClick={() => onCreateRun(newMonth, newYear, newRunType)}
                className="min-h-11 inline-flex items-center gap-2 rounded-lg bg-emerald-600 px-4 text-sm font-medium text-white hover:bg-emerald-500"
              >
                <Play className="h-4 w-4" /> Create Run
              </button>
            </div>
          ) : activeRun.status === 'draft' || activeRun.status === 'calculated' ? (
            <div className="flex flex-wrap gap-2">
              <button
                disabled={!!busyAction}
                onClick={() => runAction('Recalculate', `/api/v1/payroll/runs/${activeRun.id}/calculate`)}
                className="min-h-11 inline-flex items-center gap-2 rounded-lg border border-slate-700 bg-slate-800 px-4 text-sm text-white hover:bg-slate-700 disabled:opacity-50"
              >
                <RefreshCw className="h-4 w-4" /> Recalculate
              </button>
              <button
                disabled={!!busyAction}
                onClick={() => runAction('Submit for Approval', `/api/v1/payroll/runs/${activeRun.id}/submit-approval`)}
                className="min-h-11 inline-flex items-center gap-2 rounded-lg bg-emerald-600 px-5 text-sm font-medium text-white hover:bg-emerald-500 disabled:opacity-50"
              >
                <Send className="h-4 w-4" /> Submit for Approval
              </button>
            </div>
          ) : activeRun.status === 'pending_approval' ? (
            <div className="flex items-center gap-2">
              <button
                disabled={!!busyAction}
                onClick={() => runAction('Approve Payroll', `/api/v1/payroll/runs/${activeRun.id}/approve`)}
                className="min-h-11 inline-flex items-center gap-2 rounded-lg bg-emerald-600 px-5 text-sm font-medium text-white hover:bg-emerald-500 disabled:opacity-50"
              >
                <ShieldCheck className="h-4 w-4" /> Approve Payroll
              </button>
              <button
                onClick={() => setShowRejectBox((v) => !v)}
                className="min-h-11 rounded-lg border border-slate-700 px-4 text-sm text-slate-200 hover:bg-slate-800"
              >
                Return for Edits
              </button>
            </div>
          ) : activeRun.status === 'approved' ? (
            <button
              disabled={!!busyAction}
              onClick={() => runAction('Lock Payroll', `/api/v1/payroll/runs/${activeRun.id}/lock-and-post-accrual`)}
              className="min-h-11 inline-flex items-center gap-2 rounded-lg bg-emerald-600 px-5 text-sm font-medium text-white hover:bg-emerald-500 disabled:opacity-50"
            >
              <Lock className="h-4 w-4" /> Lock &amp; Prepare Payouts
            </button>
          ) : activeRun.status === 'locked' ? (
            <div className="flex flex-wrap items-center gap-2">
              <select
                aria-label="Bank CMS format"
                value={bankFormat}
                onChange={(e) => setBankFormat(e.target.value as 'hdfc_enet' | 'icici_cms' | 'sbi_cmp')}
                className="min-h-11 rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-white"
              >
                <option value="hdfc_enet">HDFC ENet</option>
                <option value="icici_cms">ICICI CMS</option>
                <option value="sbi_cmp">SBI CMP</option>
              </select>
              <button
                onClick={() => downloadFile(`/api/v1/payroll/runs/${activeRun.id}/export/bank-cms?bank_format=${bankFormat}`, `${activeRun.run_number}_${bankFormat}_cms.csv`)}
                className="min-h-11 inline-flex items-center gap-2 rounded-lg border border-slate-700 bg-slate-800 px-4 text-sm text-white hover:bg-slate-700"
              >
                <Download className="h-4 w-4" /> Bank CMS CSV
              </button>
              <button
                disabled={!!busyAction}
                onClick={() => runAction('Disburse Payouts', `/api/v1/payroll/runs/${activeRun.id}/disburse-payouts`)}
                className="min-h-11 inline-flex items-center gap-2 rounded-lg border border-sky-700 bg-sky-950/60 px-4 text-sm text-sky-200 hover:bg-sky-900/60 disabled:opacity-50"
              >
                <Zap className="h-4 w-4" /> Pay via RazorpayX
              </button>
              <button
                disabled={!!busyAction}
                onClick={() => setShowDisburseModal(true)}
                className="min-h-11 inline-flex items-center gap-2 rounded-lg bg-emerald-600 px-5 text-sm font-medium text-white hover:bg-emerald-500 disabled:opacity-50"
              >
                <CheckCircle2 className="h-4 w-4" /> Mark Salaries Paid
              </button>
            </div>
          ) : (
            <div className="flex flex-wrap items-center gap-2">
              <select
                aria-label="Bank CMS format"
                value={bankFormat}
                onChange={(e) => setBankFormat(e.target.value as 'hdfc_enet' | 'icici_cms' | 'sbi_cmp')}
                className="min-h-11 rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-white"
              >
                <option value="hdfc_enet">HDFC ENet</option>
                <option value="icici_cms">ICICI CMS</option>
                <option value="sbi_cmp">SBI CMP</option>
              </select>
              <button
                onClick={() => downloadFile(`/api/v1/payroll/runs/${activeRun.id}/export/bank-cms?bank_format=${bankFormat}`, `${activeRun.run_number}_${bankFormat}_cms.csv`)}
                className="min-h-11 inline-flex items-center gap-2 rounded-lg border border-slate-700 bg-slate-800 px-4 text-sm text-white hover:bg-slate-700"
              >
                <Download className="h-4 w-4" /> Bank CMS CSV
              </button>
              <button
                onClick={() => downloadFile(`/api/v1/payroll/runs/${activeRun.id}/export/epfo-ecr`, `${activeRun.run_number}_epfo_ecr.txt`)}
                className="min-h-11 inline-flex items-center gap-2 rounded-lg border border-slate-700 bg-slate-800 px-4 text-sm text-white hover:bg-slate-700"
              >
                <Download className="h-4 w-4" /> Download EPFO ECR
              </button>
            </div>
          )}
        </div>
      </div>

      {showRejectBox && activeRun?.status === 'pending_approval' && (
        <div className="rounded-xl border border-amber-800/60 bg-amber-950/30 p-4 flex flex-col gap-3 sm:flex-row sm:items-center">
          <input
            type="text"
            value={rejectReason}
            onChange={(e) => setRejectReason(e.target.value)}
            placeholder="Reason for returning payroll run (min 3 chars)..."
            className="min-h-11 flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-white"
          />
          <button
            disabled={rejectReason.trim().length < 3 || !!busyAction}
            onClick={async () => {
              await runAction('Return Run', `/api/v1/payroll/runs/${activeRun.id}/reject`, { reason: rejectReason.trim() });
              setShowRejectBox(false);
              setRejectReason('');
            }}
            className="min-h-11 rounded-lg bg-amber-600 px-4 text-sm font-medium text-white hover:bg-amber-500 disabled:opacity-50"
          >
            Confirm Return
          </button>
        </div>
      )}

      {/* 3-Step Linear Stepper */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        {[
          { num: 1, title: 'Review & Adjust', desc: 'LOP days, bonuses & reimbursements' },
          { num: 2, title: 'Approve & Lock', desc: 'Maker-Checker sign-off & GL accrual' },
          { num: 3, title: 'Pay & File', desc: 'Bank CMS / Payouts & EPFO/ESIC/TDS' },
        ].map((s, idx) => (
          <div
            key={s.num}
            className={`rounded-xl border p-4 ${
              idx === stepIndex
                ? 'border-emerald-500/60 bg-emerald-950/20'
                : idx < stepIndex
                ? 'border-slate-700 bg-slate-900/40'
                : 'border-slate-800 bg-slate-950/40 opacity-70'
            }`}
          >
            <div className="text-xs font-semibold text-emerald-400">STEP {s.num}</div>
            <div className="text-sm font-semibold text-white">{s.title}</div>
            <div className="text-xs text-slate-400">{s.desc}</div>
          </div>
        ))}
      </div>

      {/* Ergonomic Rule #2: Pre-Flight Readiness Guardrails */}
      {incompleteEmployees.length > 0 && (
        <div className="rounded-xl border border-amber-700/50 bg-amber-950/25 p-4 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-start gap-3">
            <AlertTriangle className="h-5 w-5 text-amber-400 shrink-0 mt-0.5" />
            <div>
              <p className="text-sm font-medium text-amber-200">
                {incompleteEmployees.length} active employee(s) missing PAN, Bank Account, or IFSC
              </p>
              <p className="text-xs text-amber-300/80">
                Send self-onboarding invites or update bank details before generating Bank CMS / Payouts.
              </p>
            </div>
          </div>
          <button
            onClick={onNavigatePeople}
            className="min-h-11 shrink-0 rounded-lg border border-amber-600/60 px-4 text-xs font-medium text-amber-200 hover:bg-amber-900/40"
          >
            Fix in People Directory
          </button>
        </div>
      )}

      {/* Run Selector Strip + New Run */}
      {runs.length > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2">
            {runs.map((r) => (
              <button
                key={r.id}
                onClick={() => onSelectRun(r.id)}
                className={`min-h-11 rounded-lg border px-3 text-xs font-medium transition ${
                  activeRun?.id === r.id
                    ? 'border-emerald-500 bg-emerald-950/40 text-emerald-300'
                    : 'border-slate-800 bg-slate-900 text-slate-300 hover:border-slate-700'
                }`}
              >
                {MONTH_NAMES[(r.month || 1) - 1]} {r.year} · <span className="uppercase">{r.status.replace('_', ' ')}</span>
              </button>
            ))}
          </div>
          {!showNewRunForm ? (
            <button
              onClick={() => setShowNewRunForm(true)}
              className="min-h-11 inline-flex items-center gap-2 rounded-lg border border-emerald-700/60 bg-emerald-950/30 px-4 text-xs font-medium text-emerald-300 hover:bg-emerald-950/60"
            >
              <Play className="h-3.5 w-3.5" /> + New Run
            </button>
          ) : (
            <div className="flex flex-wrap items-center gap-2 rounded-lg border border-slate-800 bg-slate-900/80 p-2">
              <select
                aria-label="New run month"
                value={newMonth}
                onChange={(e) => setNewMonth(Number(e.target.value))}
                className="min-h-11 rounded-lg border border-slate-700 bg-slate-950 px-3 text-xs text-white"
              >
                {MONTH_NAMES.map((m, i) => (
                  <option key={m} value={i + 1}>{m}</option>
                ))}
              </select>
              <input
                aria-label="New run year"
                type="number"
                value={newYear}
                onChange={(e) => setNewYear(Number(e.target.value))}
                className="min-h-11 w-20 rounded-lg border border-slate-700 bg-slate-950 px-2 text-xs text-white"
              />
              <select
                aria-label="New run type"
                value={newRunType}
                onChange={(e) => setNewRunType(e.target.value as 'regular' | 'off_cycle' | 'fnf' | 'bonus')}
                className="min-h-11 rounded-lg border border-slate-700 bg-slate-950 px-3 text-xs text-white"
              >
                <option value="regular">Regular</option>
                <option value="off_cycle">Off-Cycle</option>
                <option value="fnf">F&amp;F Settlement</option>
                <option value="bonus">Bonus</option>
              </select>
              <button
                onClick={async () => {
                  await onCreateRun(newMonth, newYear, newRunType);
                  setShowNewRunForm(false);
                }}
                className="min-h-11 rounded-lg bg-emerald-600 px-3 text-xs font-medium text-white hover:bg-emerald-500"
              >
                Create Run
              </button>
              <button
                onClick={() => setShowNewRunForm(false)}
                className="min-h-11 rounded-lg border border-slate-700 px-3 text-xs text-slate-300 hover:bg-slate-800"
              >
                Cancel
              </button>
            </div>
          )}
        </div>
      )}

      {/* Ergonomic Rule #3: Inline Tabular LOP/Bonus/Reimbursement Grid */}
      {activeRun?.payslips && activeRun.payslips.length > 0 && (
        <div className="space-y-3">
          {(activeRun.status === 'draft' || activeRun.status === 'calculated') && (
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-800 bg-slate-900/40 px-4 py-2.5">
              <span className="text-xs text-slate-400">
                Bulk upload LOP days, Bonus &amp; Reimbursements via CSV (<code className="text-slate-300">employee_code,loss_of_pay_days,bonus_or_arrears,reimbursement_amount</code>)
              </span>
              <label className="min-h-11 inline-flex cursor-pointer items-center gap-2 rounded-lg border border-slate-700 bg-slate-800 px-3 text-xs font-medium text-white hover:bg-slate-700">
                <Download className="h-3.5 w-3.5 rotate-180" /> Upload LOP / Bonus CSV
                <input
                  type="file"
                  accept=".csv"
                  className="hidden"
                  onChange={async (e) => {
                    const f = e.target.files?.[0];
                    if (!f || !activeRun) return;
                    try {
                      const fd = new FormData();
                      fd.append('file', f);
                      const res = await fetchRawApi(`/api/v1/payroll/runs/${activeRun.id}/import-adjustments-csv`, {
                        method: 'POST',
                        body: fd,
                      });
                      if (!res.ok) throw new Error('CSV import failed');
                      const data = await res.json();
                      await onSelectRun(activeRun.id);
                      showToast(`Updated ${data.updated_count} payslip(s) from CSV`, 'success');
                    } catch (err: unknown) {
                      showToast(err instanceof Error ? err.message : 'CSV import failed', 'error');
                    } finally {
                      e.target.value = '';
                    }
                  }}
                />
              </label>
            </div>
          )}
          <div className="overflow-x-auto rounded-xl border border-slate-800 bg-slate-900/50">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-800 bg-slate-950/60 text-xs uppercase text-slate-400">
              <tr>
                <th className="px-4 py-3">Employee</th>
                <th className="px-4 py-3">LOP Days</th>
                <th className="px-4 py-3">Bonus (₹)</th>
                <th className="px-4 py-3">Reimb. (₹)</th>
                <th className="px-4 py-3">F&amp;F</th>
                <th className="px-4 py-3">Gross</th>
                <th className="px-4 py-3">Deductions</th>
                <th className="px-4 py-3">Net Pay</th>
                <th className="px-4 py-3 text-right">Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/80">
              {activeRun.payslips.map((slip) => {
                const editable = activeRun.status === 'draft' || activeRun.status === 'calculated';
                return (
                  <tr key={slip.id} className="hover:bg-slate-900/80">
                    <td className="px-4 py-3">
                      <div className="font-medium text-white">{slip.employee_name || slip.payslip_number}</div>
                      <div className="text-xs text-slate-400">{slip.employee_code}</div>
                    </td>
                    <td className="px-4 py-3">
                      <input
                        aria-label={`LOP days for ${slip.employee_name || slip.payslip_number}`}
                        type="number"
                        min={0}
                        max={slip.total_days}
                        step="0.5"
                        disabled={!editable || busyAction === `slip-${slip.id}`}
                        value={draftEdits[slip.id]?.lop ?? String(Number(slip.loss_of_pay_days || 0))}
                        onChange={(e) => {
                          const val = e.target.value;
                          setDraftEdits((prev) => ({
                            ...prev,
                            [slip.id]: {
                              lop: val,
                              bonus: prev[slip.id]?.bonus ?? String(Number(slip.bonus_or_arrears || 0)),
                              reimb: prev[slip.id]?.reimb ?? String(Number(slip.reimbursement_amount || 0)),
                            },
                          }));
                        }}
                        onBlur={(e) => {
                          const v = Number(e.target.value || 0);
                          if (v !== Number(slip.loss_of_pay_days || 0)) {
                            handleAdjustPayslip(slip, { loss_of_pay_days: v });
                          }
                        }}
                        className="min-h-11 w-20 rounded border border-slate-700 bg-slate-950 px-2 text-sm text-white disabled:opacity-60"
                      />
                    </td>
                    <td className="px-4 py-3">
                      <input
                        aria-label={`Bonus for ${slip.employee_name || slip.payslip_number}`}
                        type="number"
                        min={0}
                        step="500"
                        disabled={!editable || busyAction === `slip-${slip.id}`}
                        value={draftEdits[slip.id]?.bonus ?? String(Number(slip.bonus_or_arrears || 0))}
                        onChange={(e) => {
                          const val = e.target.value;
                          setDraftEdits((prev) => ({
                            ...prev,
                            [slip.id]: {
                              lop: prev[slip.id]?.lop ?? String(Number(slip.loss_of_pay_days || 0)),
                              bonus: val,
                              reimb: prev[slip.id]?.reimb ?? String(Number(slip.reimbursement_amount || 0)),
                            },
                          }));
                        }}
                        onBlur={(e) => {
                          const v = Number(e.target.value || 0);
                          if (v !== Number(slip.bonus_or_arrears || 0)) {
                            handleAdjustPayslip(slip, { bonus_or_arrears: v });
                          }
                        }}
                        className="min-h-11 w-24 rounded border border-slate-700 bg-slate-950 px-2 text-sm text-white disabled:opacity-60"
                      />
                    </td>
                    <td className="px-4 py-3">
                      <input
                        aria-label={`Reimbursement for ${slip.employee_name || slip.payslip_number}`}
                        type="number"
                        min={0}
                        step="100"
                        disabled={!editable || busyAction === `slip-${slip.id}`}
                        value={draftEdits[slip.id]?.reimb ?? String(Number(slip.reimbursement_amount || 0))}
                        onChange={(e) => {
                          const val = e.target.value;
                          setDraftEdits((prev) => ({
                            ...prev,
                            [slip.id]: {
                              lop: prev[slip.id]?.lop ?? String(Number(slip.loss_of_pay_days || 0)),
                              bonus: prev[slip.id]?.bonus ?? String(Number(slip.bonus_or_arrears || 0)),
                              reimb: val,
                            },
                          }));
                        }}
                        onBlur={(e) => {
                          const v = Number(e.target.value || 0);
                          if (v !== Number(slip.reimbursement_amount || 0)) {
                            handleAdjustPayslip(slip, { reimbursement_amount: v });
                          }
                        }}
                        className="min-h-11 w-24 rounded border border-slate-700 bg-slate-950 px-2 text-sm text-white disabled:opacity-60"
                      />
                    </td>
                    <td className="px-4 py-3">
                      <input
                        aria-label={`Final settlement for ${slip.employee_name || slip.payslip_number}`}
                        type="checkbox"
                        disabled={!editable || busyAction === `slip-${slip.id}`}
                        checked={Boolean(slip.is_final_settlement)}
                        onChange={(e) => handleAdjustPayslip(slip, { is_final_settlement: e.target.checked })}
                        className="h-4 w-4 rounded border-slate-700"
                      />
                    </td>
                    <td className="px-4 py-3 text-slate-200">{fmtINR(slip.gross_earnings)}</td>
                    <td className="px-4 py-3 text-rose-300">{fmtINR(slip.total_deductions)}</td>
                    <td className="px-4 py-3 font-semibold text-emerald-300">{fmtINR(slip.net_salary)}</td>
                    <td className="px-4 py-3 text-right">
                      <button
                        onClick={() => setDrawerSlip(slip)}
                        className="min-h-11 inline-flex items-center gap-1 rounded-lg border border-slate-700 px-3 text-xs text-slate-200 hover:bg-slate-800"
                      >
                        <FileText className="h-3.5 w-3.5" /> Breakdown
                      </button>
                    </td>
                  </tr>
                );
              })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Slide-Over Payslip Breakdown Drawer with Plain-English Explainers (Ergonomic Rules #3 & #5) */}
      {drawerSlip && (
        <div
          onClick={() => setDrawerSlip(null)}
          className="fixed inset-0 z-50 flex justify-end bg-black/60 backdrop-blur-sm"
        >
          <div
            onClick={(e) => e.stopPropagation()}
            className="h-full w-full max-w-md overflow-y-auto border-l border-slate-800 bg-slate-950 p-6 space-y-6"
          >
            <div className="flex items-center justify-between">
              <div>
                <h3 className="text-lg font-semibold text-white">{drawerSlip.employee_name}</h3>
                <p className="text-xs text-slate-400">{drawerSlip.payslip_number} · Paid Days: {drawerSlip.paid_days}/{drawerSlip.total_days}</p>
              </div>
              <button
                aria-label="Close drawer"
                onClick={() => setDrawerSlip(null)}
                className="min-h-11 min-w-11 inline-flex items-center justify-center rounded-lg border border-slate-800 text-slate-300 hover:bg-slate-900"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="space-y-2 rounded-xl border border-slate-800 bg-slate-900/60 p-4 text-sm">
              <div className="text-xs font-semibold uppercase text-slate-400">Earnings</div>
              <div className="flex justify-between"><span>Basic</span><span>{fmtINR(drawerSlip.basic_earned)}</span></div>
              <div className="flex justify-between"><span>HRA</span><span>{fmtINR(drawerSlip.hra_earned)}</span></div>
              <div className="flex justify-between"><span>Special & Allowances</span><span>{fmtINR(Number(drawerSlip.da_earned) + Number(drawerSlip.conveyance_earned) + Number(drawerSlip.special_allowance_earned))}</span></div>
              {Number(drawerSlip.bonus_or_arrears) > 0 && (
                <div className="flex justify-between text-emerald-300"><span>Bonus / Arrears</span><span>{fmtINR(drawerSlip.bonus_or_arrears)}</span></div>
              )}
              {Number(drawerSlip.reimbursement_amount || 0) > 0 && (
                <div className="flex justify-between text-emerald-300"><span>Tax-Exempt Reimbursement</span><span>{fmtINR(drawerSlip.reimbursement_amount)}</span></div>
              )}
              {Number(drawerSlip.gratuity_amount || 0) > 0 && (
                <div className="flex justify-between text-emerald-300"><span>F&amp;F Gratuity (15/26)</span><span>{fmtINR(drawerSlip.gratuity_amount)}</span></div>
              )}
              {Number(drawerSlip.leave_encashment_amount || 0) > 0 && (
                <div className="flex justify-between text-emerald-300"><span>F&amp;F Leave Encashment</span><span>{fmtINR(drawerSlip.leave_encashment_amount)}</span></div>
              )}
            </div>

            <div className="space-y-2 rounded-xl border border-slate-800 bg-slate-900/60 p-4 text-sm">
              <div className="text-xs font-semibold uppercase text-slate-400">Statutory Deductions</div>
              <div className="flex justify-between"><span>Employee PF (12%)</span><span>{fmtINR(drawerSlip.employee_pf)}</span></div>
              <div className="flex justify-between"><span>Employee ESIC (0.75%)</span><span>{fmtINR(drawerSlip.employee_esi)}</span></div>
              <div className="flex justify-between"><span>Professional Tax</span><span>{fmtINR(drawerSlip.professional_tax)}</span></div>
              <div className="flex justify-between"><span>Income Tax (Sec 192 TDS)</span><span>{fmtINR(drawerSlip.tds_deducted)}</span></div>
              {Number(drawerSlip.other_deductions || drawerSlip.advance_emi_deducted || 0) > 0 && (
                <div className="flex justify-between text-amber-300"><span>Advance EMI / Other Deductions</span><span>{fmtINR(drawerSlip.other_deductions || drawerSlip.advance_emi_deducted)}</span></div>
              )}
              <p className="pt-2 text-xs text-slate-400">
                {Number(drawerSlip.tds_deducted) === 0
                  ? '₹0 TDS deducted (eligible for Sec 87A rebate / below taxable threshold under selected regime).'
                  : 'Monthly TDS prorated using Finance Act 2025 slabs and verified Chapter VI-A declarations.'}
              </p>
            </div>

            <div className="rounded-xl border border-emerald-700/40 bg-emerald-950/20 p-4 flex items-center justify-between">
              <span className="text-sm font-medium text-emerald-200">Net Take-Home Pay</span>
              <span className="text-xl font-bold text-emerald-300">{fmtINR(drawerSlip.net_salary)}</span>
            </div>

            <button
              onClick={() => downloadFile(`/api/v1/payroll/payslips/${drawerSlip.id}/pdf`, `${drawerSlip.payslip_number}.pdf`)}
              className="min-h-11 w-full inline-flex items-center justify-center gap-2 rounded-lg border border-emerald-600/60 bg-emerald-950/30 text-sm font-medium text-emerald-300 hover:bg-emerald-950/60"
            >
              <Download className="h-4 w-4" /> Download Payslip PDF
            </button>

            {drawerSlip.payout_link_url && (
              <a
                href={drawerSlip.payout_link_url}
                target="_blank"
                rel="noopener noreferrer"
                className="min-h-11 w-full inline-flex items-center justify-center gap-2 rounded-lg border border-sky-700 bg-sky-950/40 text-sm font-medium text-sky-200 hover:bg-sky-900/50"
              >
                Open RazorpayX Payout Link
              </a>
            )}
          </div>
        </div>
      )}

      {showDisburseModal && activeRun && (
        <div onClick={() => setShowDisburseModal(false)} className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4">
          <div onClick={(e) => e.stopPropagation()} className="w-full max-w-md rounded-xl border border-slate-800 bg-slate-950 p-6 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-base font-semibold text-white">Log Salary Disbursement</h3>
              <button aria-label="Close disbursement modal" onClick={() => setShowDisburseModal(false)} className="min-h-11 min-w-11 inline-flex items-center justify-center rounded-lg text-slate-400">
                <X className="h-4 w-4" />
              </button>
            </div>
            <div>
              <label className="mb-1 block text-xs text-slate-400">Debit Bank Account (GL Code)</label>
              <input value={bankCoa} onChange={(e) => setBankCoa(e.target.value)} className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 text-sm text-white" />
            </div>
            <div>
              <label className="mb-1 block text-xs text-slate-400">Bank UTR / CMS Batch Reference</label>
              <input placeholder="e.g. HDFC-CMS-20261203" value={payoutUtr} onChange={(e) => setPayoutUtr(e.target.value)} className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 text-sm text-white" />
            </div>
            <div>
              <label className="mb-1 block text-xs text-slate-400">Disbursement Date</label>
              <input type="date" value={disbDate} onChange={(e) => setDisbDate(e.target.value)} className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 text-sm text-white" />
            </div>
            <button
              disabled={!!busyAction}
              onClick={async () => {
                const params = new URLSearchParams({ bank_account_code: bankCoa || '1010' });
                if (payoutUtr.trim()) params.set('payout_utr', payoutUtr.trim());
                if (disbDate) params.set('disbursement_date', disbDate);
                await runAction('Mark Paid', `/api/v1/payroll/runs/${activeRun.id}/post-disbursement?${params.toString()}`);
                setShowDisburseModal(false);
              }}
              className="min-h-11 w-full rounded-lg bg-emerald-600 text-sm font-medium text-white hover:bg-emerald-500 disabled:opacity-50"
            >
              Post Disbursement &amp; Mark Paid
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
