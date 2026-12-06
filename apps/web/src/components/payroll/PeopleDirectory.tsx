'use client';

import React, { useEffect, useState } from 'react';
import {
  Ban,
  Copy,
  Download,
  FileText,
  Mail,
  Plus,
  Send,
  UserCheck,
  Users,
  X,
} from 'lucide-react';
import { fetchApi, fetchRawApi } from '@/lib/api';
import { showToast } from '@/lib/toast';
import type { WizardEmployee } from './PayrollRunWizard';

export interface DirectoryContractor {
  id: string;
  contractor_code: string;
  name: string;
  pan_number: string;
  tds_section: string;
  tds_rate: number;
  email: string;
  status: string;
}

export interface ContractorPaymentRow {
  id: string;
  contractor_id: string;
  payment_number: string;
  invoice_number: string;
  payment_date: string;
  description: string;
  gross_amount: number;
  tds_amount: number;
  net_payable: number;
  status: string;
  payout_utr?: string | null;
}

interface Props {
  employees: WizardEmployee[];
  contractors: DirectoryContractor[];
  onRefresh: () => Promise<void>;
  onOpenQuickPay: () => void;
  onOpenAddEmployee: () => void;
}

function fmtINR(v: number | undefined | null): string {
  return `₹${Number(v || 0).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

export function PeopleDirectory({
  employees,
  contractors,
  onRefresh,
  onOpenQuickPay,
  onOpenAddEmployee,
}: Props) {
  const [filter, setFilter] = useState<'all' | 'employees' | 'contractors'>('all');
  const [contractorPayments, setContractorPayments] = useState<ContractorPaymentRow[]>([]);
  const [strikeTarget, setStrikeTarget] = useState<ContractorPaymentRow | null>(null);
  const [strikeReason, setStrikeReason] = useState('');

  // Invite modal state (Single + Bulk CSV)
  const [showInvite, setShowInvite] = useState(false);
  const [inviteMode, setInviteMode] = useState<'single' | 'bulk'>('single');
  const [inviteEmail, setInviteEmail] = useState('');
  const [inviteFirst, setInviteFirst] = useState('');
  const [inviteLast, setInviteLast] = useState('');
  const [inviteDesignation, setInviteDesignation] = useState('Software Engineer');
  const [inviteCtc, setInviteCtc] = useState('800000');
  const [bulkText, setBulkText] = useState('');
  const [inviteLinks, setInviteLinks] = useState<{ email: string; url: string }[]>([]);
  const [submitting, setSubmitting] = useState(false);

  // Employee detail/edit drawer
  const [selectedEmp, setSelectedEmp] = useState<WizardEmployee | null>(null);
  const [editDesignation, setEditDesignation] = useState('');
  const [editBankName, setEditBankName] = useState('');
  const [editBankAcc, setEditBankAcc] = useState('');
  const [editBankIfsc, setEditBankIfsc] = useState('');
  const [editRegime, setEditRegime] = useState('new_115bac');
  const [editUan, setEditUan] = useState('');
  const [editEsic, setEditEsic] = useState('');
  const [editExitDate, setEditExitDate] = useState('');
  const [reviseCtc, setReviseCtc] = useState('');

  // HR Ops state: Leave Queue, Tax Declarations Queue, Salary Advances
  const [leaveQueue, setLeaveQueue] = useState<Array<{ id: string; employee_id: string; leave_type: string; start_date: string; end_date: string; days: number; status: string }>>([]);
  const [taxQueue, setTaxQueue] = useState<Array<{ id: string; employee_id: string; employee_name: string; employee_code: string; fiscal_year: string; sec_80c_total_claimed: number; sec_80c_total_verified: number; verification_status: string }>>([]);
  const [advances, setAdvances] = useState<Array<{ id: string; employee_id: string; advance_number: string; principal_amount: number; monthly_emi: number; remaining_balance: number; status: string }>>([]);
  const [advEmpId, setAdvEmpId] = useState('');
  const [advPrincipal, setAdvPrincipal] = useState('');
  const [advEmi, setAdvEmi] = useState('');
  const [fnfPreview, setFnfPreview] = useState<{ gratuity_amount: number; leave_encashment_amount: number; notice_recovery_amount: number; outstanding_advance_balance: number; net_fnf_settlement_adjustment: number } | null>(null);

  const loadPayments = async () => {
    try {
      const rows = await fetchApi('/api/v1/payroll/contractor-payments');
      setContractorPayments(Array.isArray(rows) ? rows : []);
    } catch {
      setContractorPayments([]);
    }
  };

  const loadHrQueues = async () => {
    try {
      const [lvs, txs, advs] = await Promise.all([
        fetchApi('/api/v1/payroll/leave-requests').catch(() => []),
        fetchApi('/api/v1/payroll/tax-declarations').catch(() => []),
        fetchApi('/api/v1/payroll/advances').catch(() => []),
      ]);
      setLeaveQueue(Array.isArray(lvs) ? lvs : []);
      setTaxQueue(Array.isArray(txs) ? txs : []);
      setAdvances(Array.isArray(advs) ? advs : []);
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    loadPayments();
    loadHrQueues();
  }, [contractors.length]);

  const openEmpDrawer = (emp: WizardEmployee) => {
    setSelectedEmp(emp);
    setEditDesignation((emp as WizardEmployee & { designation?: string }).designation || '');
    setEditBankName((emp as WizardEmployee & { bank_name?: string }).bank_name || '');
    setEditBankAcc(emp.bank_account_number || '');
    setEditBankIfsc(emp.bank_ifsc_code || '');
    setEditRegime(emp.tax_regime || 'new_115bac');
    setEditUan((emp as WizardEmployee & { uan_number?: string }).uan_number || '');
    setEditEsic((emp as WizardEmployee & { esic_number?: string }).esic_number || '');
    setEditExitDate((emp as WizardEmployee & { date_of_exit?: string }).date_of_exit || '');
    setFnfPreview(null);
    setReviseCtc('');
  };

  const saveEmployeeUpdates = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedEmp) return;
    setSubmitting(true);
    try {
      await fetchApi(`/api/v1/payroll/employees/${selectedEmp.id}`, {
        method: 'PUT',
        body: JSON.stringify({
          designation: editDesignation || undefined,
          bank_name: editBankName || undefined,
          bank_account_number: editBankAcc || undefined,
          bank_ifsc_code: editBankIfsc ? editBankIfsc.toUpperCase() : undefined,
          tax_regime: editRegime,
          uan_number: editUan || undefined,
          esic_number: editEsic || undefined,
          date_of_exit: editExitDate || undefined,
        }),
      });
      const ctcVal = Number(reviseCtc || 0);
      if (ctcVal >= 100000) {
        const mGross = Math.round((ctcVal / 12) * 100) / 100;
        const mBasic = Math.round(mGross * 0.5 * 100) / 100;
        const mHra = Math.round(mGross * 0.2 * 100) / 100;
        await fetchApi(`/api/v1/payroll/employees/${selectedEmp.id}/salary-structure`, {
          method: 'POST',
          body: JSON.stringify({
            effective_from: new Date().toISOString().slice(0, 10),
            annual_ctc: ctcVal,
            monthly_basic: mBasic,
            monthly_hra: mHra,
            monthly_special_allowance: Math.max(0, Math.round((mGross - mBasic - mHra) * 100) / 100),
          }),
        });
      }
      showToast('Employee updated', 'success');
      setSelectedEmp(null);
      await onRefresh();
    } catch (err: unknown) {
      showToast(err instanceof Error ? err.message : 'Update failed', 'error');
    } finally {
      setSubmitting(false);
    }
  };

  const downloadPdf = async (path: string, filename: string) => {
    try {
      const res = await fetchRawApi(path);
      if (!res.ok) throw new Error('PDF export failed');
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

  const sendInvite = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    const baseOrigin = typeof globalThis !== 'undefined' && globalThis.location ? globalThis.location.origin : '';
    try {
      if (inviteMode === 'single') {
        const res = await fetchApi('/api/v1/payroll/employees/invite', {
          method: 'POST',
          body: JSON.stringify({
            email: inviteEmail.trim(),
            first_name: inviteFirst.trim(),
            last_name: inviteLast.trim(),
            designation: inviteDesignation.trim() || 'Associate',
            annual_ctc: Number(inviteCtc || 600000),
          }),
        });
        setInviteLinks([{ email: res.email, url: `${baseOrigin}${res.onboarding_path}` }]);
        showToast('Self-onboarding invite created', 'success');
      } else {
        const lines = bulkText.split('\n').map((l) => l.trim()).filter(Boolean);
        const invites = lines.map((line) => {
          const [email, first_name = '', last_name = '', ctc = '600000', designation = 'Associate'] = line.split(',').map((s) => s.trim());
          return { email, first_name, last_name, annual_ctc: Number(ctc || 600000), designation };
        });
        const res = await fetchApi('/api/v1/payroll/employees/bulk-invite', {
          method: 'POST',
          body: JSON.stringify({ invites }),
        });
        setInviteLinks((res.invites || []).map((i: { email: string; onboarding_path: string }) => ({ email: i.email, url: `${baseOrigin}${i.onboarding_path}` })));
        showToast(`${res.count} onboarding invites generated`, 'success');
      }
      await onRefresh();
    } catch (err: unknown) {
      showToast(err instanceof Error ? err.message : 'Invite failed', 'error');
    } finally {
      setSubmitting(false);
    }
  };

  const confirmStrikeOff = async () => {
    if (!strikeTarget || strikeReason.trim().length < 5) return;
    setSubmitting(true);
    try {
      await fetchApi(`/api/v1/payroll/contractor-payments/${strikeTarget.id}/strike-off`, {
        method: 'POST',
        body: JSON.stringify({ reason: strikeReason.trim() }),
      });
      showToast('Contractor payment struck off', 'success');
      setStrikeTarget(null);
      setStrikeReason('');
      await loadPayments();
    } catch (err: unknown) {
      showToast(err instanceof Error ? err.message : 'Strike-off failed', 'error');
    } finally {
      setSubmitting(false);
    }
  };

  if (employees.length === 0 && contractors.length === 0) {
    return (
      <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-8 text-center space-y-4">
        <Users className="mx-auto h-10 w-10 text-emerald-400" />
        <h3 className="text-lg font-semibold text-white">Add your team in under 2 minutes</h3>
        <p className="mx-auto max-w-md text-sm text-slate-400">
          Send self-onboarding invites so employees enter their own PAN, bank account, and tax regime — or add them manually.
        </p>
        <div className="flex flex-wrap justify-center gap-3 pt-2">
          <button
            onClick={() => { setInviteLinks([]); setShowInvite(true); }}
            className="min-h-11 inline-flex items-center gap-2 rounded-lg bg-emerald-600 px-5 text-sm font-medium text-white hover:bg-emerald-500"
          >
            <Mail className="h-4 w-4" /> Send Self-Onboarding Invite
          </button>
          <button
            onClick={onOpenAddEmployee}
            className="min-h-11 inline-flex items-center gap-2 rounded-lg border border-slate-700 px-5 text-sm text-slate-200 hover:bg-slate-800"
          >
            <Plus className="h-4 w-4" /> Add Employee Manually
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          {(['all', 'employees', 'contractors'] as const).map((tab) => (
            <button
              key={tab}
              onClick={() => setFilter(tab)}
              className={`min-h-11 rounded-lg border px-4 text-xs font-medium capitalize ${
                filter === tab
                  ? 'border-emerald-500 bg-emerald-950/40 text-emerald-300'
                  : 'border-slate-800 bg-slate-900 text-slate-300 hover:border-slate-700'
              }`}
            >
              {tab} ({tab === 'all' ? employees.length + contractors.length : tab === 'employees' ? employees.length : contractors.length})
            </button>
          ))}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            onClick={() => { setInviteLinks([]); setShowInvite(true); }}
            className="min-h-11 inline-flex items-center gap-2 rounded-lg bg-emerald-600 px-4 text-sm font-medium text-white hover:bg-emerald-500"
          >
            <Mail className="h-4 w-4" /> Invite Team
          </button>
          <button
            onClick={onOpenAddEmployee}
            className="min-h-11 inline-flex items-center gap-2 rounded-lg border border-slate-700 px-4 text-sm text-slate-200 hover:bg-slate-800"
          >
            <Plus className="h-4 w-4" /> Add Employee
          </button>
          <button
            onClick={() => { onOpenQuickPay(); }}
            className="min-h-11 inline-flex items-center gap-2 rounded-lg border border-slate-700 px-4 text-sm text-slate-200 hover:bg-slate-800"
          >
            <Send className="h-4 w-4" /> Quick-Pay Contractor
          </button>
        </div>
      </div>

      {/* Unified People Table */}
      <div className="overflow-x-auto rounded-xl border border-slate-800 bg-slate-900/50">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-slate-800 bg-slate-950/60 text-xs uppercase text-slate-400">
            <tr>
              <th className="px-4 py-3">Name</th>
              <th className="px-4 py-3">Type</th>
              <th className="px-4 py-3">PAN</th>
              <th className="px-4 py-3">Bank Readiness</th>
              <th className="px-4 py-3 text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/80">
            {(filter === 'all' || filter === 'employees') &&
              employees.map((e) => {
                const bankReady = Boolean(e.bank_account_number && e.bank_ifsc_code && e.pan_number);
                return (
                  <tr key={`emp-${e.id}`} className="hover:bg-slate-900/80">
                    <td className="px-4 py-3 font-medium text-white">
                      {e.first_name} {e.last_name}
                      <div className="text-xs text-slate-400">{e.employee_code}</div>
                    </td>
                    <td className="px-4 py-3 text-slate-300">Full-Time</td>
                    <td className="px-4 py-3 font-mono text-xs text-slate-300">{e.pan_number || 'Missing'}</td>
                    <td className="px-4 py-3">
                      {(e as WizardEmployee & { bank_verified?: boolean }).bank_verified ? (
                        <span className="inline-flex items-center gap-1 text-xs text-emerald-400">
                          <UserCheck className="h-3.5 w-3.5" /> Penny-Drop Verified
                        </span>
                      ) : bankReady ? (
                        <span className="inline-flex items-center gap-1 text-xs text-sky-300">
                          <UserCheck className="h-3.5 w-3.5" /> Ready
                        </span>
                      ) : (
                        <span className="text-xs text-amber-400">Missing Bank/PAN</span>
                      )}
                    </td>
                    <td className="px-4 py-3 text-right space-x-2">
                      {bankReady && !(e as WizardEmployee & { bank_verified?: boolean }).bank_verified && (
                        <button
                          onClick={async () => {
                            try {
                              await fetchApi(`/api/v1/payroll/employees/${e.id}/verify-bank`, { method: 'POST' });
                              showToast('Penny-Drop bank verification initiated', 'success');
                              await onRefresh();
                            } catch (err: unknown) {
                              showToast(err instanceof Error ? err.message : 'Bank verification failed', 'error');
                            }
                          }}
                          className="min-h-11 inline-flex items-center gap-1 rounded-lg border border-sky-700 px-3 text-xs text-sky-200 hover:bg-sky-950/40"
                        >
                          Verify Bank
                        </button>
                      )}
                      <button
                        onClick={() => openEmpDrawer(e)}
                        className="min-h-11 inline-flex items-center gap-1 rounded-lg border border-slate-700 px-3 text-xs text-slate-200 hover:bg-slate-800"
                      >
                        <FileText className="h-3.5 w-3.5" /> Edit / CTC
                      </button>
                      <button
                        onClick={() => downloadPdf(`/api/v1/payroll/employees/${e.id}/form-16/pdf`, `Form16_${e.employee_code}.pdf`)}
                        className="min-h-11 inline-flex items-center gap-1 rounded-lg border border-slate-700 px-3 text-xs text-emerald-300 hover:bg-slate-800"
                      >
                        <Download className="h-3.5 w-3.5" /> Form 16
                      </button>
                      <button
                        onClick={() => downloadPdf(`/api/v1/payroll/employees/${e.id}/form-16/traces-json`, `Form16_TRACES_${e.employee_code}.json`)}
                        className="min-h-11 inline-flex items-center gap-1 rounded-lg border border-slate-700 px-3 text-xs text-slate-300 hover:bg-slate-800"
                      >
                        TRACES JSON
                      </button>
                    </td>
                  </tr>
                );
              })}
            {(filter === 'all' || filter === 'contractors') &&
              contractors.map((c) => (
                <tr key={`con-${c.id}`} className="hover:bg-slate-900/80">
                  <td className="px-4 py-3 font-medium text-white">
                    {c.name}
                    <div className="text-xs text-slate-400">{c.contractor_code}</div>
                  </td>
                  <td className="px-4 py-3 text-sky-300">Contractor ({c.tds_section})</td>
                  <td className="px-4 py-3 font-mono text-xs text-slate-300">{c.pan_number}</td>
                  <td className="px-4 py-3 text-xs text-slate-300 capitalize">{c.status || 'active'} · PAN {c.pan_number ? 'Set' : 'Missing'}</td>
                  <td className="px-4 py-3 text-right space-x-2">
                    <button
                      onClick={async () => {
                        try {
                          await fetchApi(`/api/v1/payroll/contractors/${c.id}/verify-bank`, { method: 'POST' });
                          showToast('Contractor Penny-Drop initiated', 'success');
                          await onRefresh();
                        } catch (err: unknown) {
                          showToast(err instanceof Error ? err.message : 'Verification failed', 'error');
                        }
                      }}
                      className="min-h-11 inline-flex items-center gap-1 rounded-lg border border-sky-700 px-3 text-xs text-sky-200 hover:bg-sky-950/40"
                    >
                      Verify Bank
                    </button>
                    <button
                      onClick={() => downloadPdf(`/api/v1/payroll/contractors/${c.id}/form-16a/pdf`, `Form16A_${c.contractor_code}.pdf`)}
                      className="min-h-11 inline-flex items-center gap-1 rounded-lg border border-slate-700 px-3 text-xs text-sky-300 hover:bg-slate-800"
                    >
                      <Download className="h-3.5 w-3.5" /> Form 16A
                    </button>
                  </td>
                </tr>
              ))}
          </tbody>
        </table>
      </div>

      {/* Contractor Payments Ledger */}
      {(filter === 'all' || filter === 'contractors') && (
        <div className="space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-white">Contractor & Freelancer Payments</h3>
            <button onClick={loadPayments} className="text-xs text-emerald-400 hover:underline">Refresh Ledger</button>
          </div>
          {contractorPayments.length === 0 ? (
            <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-4 text-xs text-slate-400">
              No contractor payments logged yet. Use Quick-Pay Contractor to log an invoice & TDS payout.
            </div>
          ) : (
            <div className="overflow-x-auto rounded-xl border border-slate-800 bg-slate-900/50">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-slate-800 bg-slate-950/60 text-xs uppercase text-slate-400">
                  <tr>
                    <th className="px-4 py-3">Payment #</th>
                    <th className="px-4 py-3">Invoice / Date</th>
                    <th className="px-4 py-3">Gross</th>
                    <th className="px-4 py-3">TDS</th>
                    <th className="px-4 py-3">Net Paid</th>
                    <th className="px-4 py-3">Status</th>
                    <th className="px-4 py-3 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/80">
                  {contractorPayments.map((p) => (
                    <tr key={p.id}>
                      <td className="px-4 py-3 font-mono text-xs text-white">{p.payment_number}</td>
                      <td className="px-4 py-3 text-xs text-slate-300">{p.invoice_number} · {p.payment_date}</td>
                      <td className="px-4 py-3 text-slate-200">{fmtINR(p.gross_amount)}</td>
                      <td className="px-4 py-3 text-rose-300">{fmtINR(p.tds_amount)}</td>
                      <td className="px-4 py-3 font-semibold text-emerald-300">{fmtINR(p.net_payable)}</td>
                      <td className="px-4 py-3 text-xs uppercase text-slate-300">{p.status}</td>
                      <td className="px-4 py-3 text-right">
                        {p.status !== 'struck_off' && (
                          <button
                            onClick={() => setStrikeTarget(p)}
                            className="min-h-11 inline-flex items-center gap-1 rounded-lg border border-rose-800/60 px-3 text-xs text-rose-300 hover:bg-rose-950/40"
                          >
                            <Ban className="h-3.5 w-3.5" /> Strike Off
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {/* Strike-Off Confirmation Modal */}
      {strikeTarget && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4">
          <div className="w-full max-w-md rounded-xl border border-slate-800 bg-slate-950 p-6 space-y-4">
            <h3 className="text-base font-semibold text-white">Strike Off {strikeTarget.payment_number}</h3>
            <p className="text-xs text-slate-400">Reverses the contractor accrual/disbursement GL entries with an audit trail.</p>
            <div>
              <label className="mb-1 block text-xs text-slate-400">Reversal Reason (min 5 chars)</label>
              <input value={strikeReason} onChange={(e) => setStrikeReason(e.target.value)} className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 text-sm text-white" />
            </div>
            <div className="flex justify-end gap-2">
              <button onClick={() => setStrikeTarget(null)} className="min-h-11 rounded-lg border border-slate-700 px-4 text-sm text-slate-300">Cancel</button>
              <button disabled={submitting || strikeReason.trim().length < 5} onClick={confirmStrikeOff} className="min-h-11 rounded-lg bg-rose-600 px-4 text-sm font-medium text-white disabled:opacity-50">Confirm Strike-Off</button>
            </div>
          </div>
        </div>
      )}

      {/* Employee Detail / Edit Drawer */}
      {selectedEmp && (
        <div className="fixed inset-0 z-50 flex justify-end bg-black/60 backdrop-blur-sm">
          <form onSubmit={saveEmployeeUpdates} className="h-full w-full max-w-md overflow-y-auto border-l border-slate-800 bg-slate-950 p-6 space-y-4">
            <div className="flex items-center justify-between">
              <div>
                <h3 className="text-lg font-semibold text-white">{selectedEmp.first_name} {selectedEmp.last_name}</h3>
                <p className="text-xs text-slate-400">{selectedEmp.employee_code} · {selectedEmp.pan_number}</p>
              </div>
              <button type="button" aria-label="Close drawer" onClick={() => setSelectedEmp(null)} className="min-h-11 min-w-11 inline-flex items-center justify-center rounded-lg border border-slate-800 text-slate-300">
                <X className="h-4 w-4" />
              </button>
            </div>
            <div>
              <label className="mb-1 block text-xs text-slate-400">Designation</label>
              <input value={editDesignation} onChange={(e) => setEditDesignation(e.target.value)} className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 text-sm text-white" />
            </div>
            <div>
              <label className="mb-1 block text-xs text-slate-400">Tax Regime (Sec 192)</label>
              <select aria-label="Edit tax regime" value={editRegime} onChange={(e) => setEditRegime(e.target.value)} className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 text-sm text-white">
                <option value="new_115bac">New Regime (Sec 115BAC)</option>
                <option value="old_regime">Old Regime (Chapter VI-A)</option>
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs text-slate-400">Bank Name</label>
              <input value={editBankName} onChange={(e) => setEditBankName(e.target.value)} className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 text-sm text-white" />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="mb-1 block text-xs text-slate-400">Account Number</label>
                <input value={editBankAcc} onChange={(e) => setEditBankAcc(e.target.value)} className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 text-sm text-white" />
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-400">IFSC Code</label>
                <input maxLength={11} value={editBankIfsc} onChange={(e) => setEditBankIfsc(e.target.value.toUpperCase())} className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 text-sm font-mono text-white" />
              </div>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="mb-1 block text-xs text-slate-400">UAN (12 digits)</label>
                <input maxLength={12} value={editUan} onChange={(e) => setEditUan(e.target.value)} className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 text-sm text-white" />
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-400">ESIC Number</label>
                <input maxLength={17} value={editEsic} onChange={(e) => setEditEsic(e.target.value)} className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 text-sm text-white" />
              </div>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="mb-1 block text-xs text-slate-400">Date of Exit (F&amp;F)</label>
                <input type="date" value={editExitDate} onChange={(e) => setEditExitDate(e.target.value)} className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 text-sm text-white" />
              </div>
              <div className="flex items-end">
                <button
                  type="button"
                  onClick={async () => {
                    if (!selectedEmp) return;
                    try {
                      const prev = await fetchApi(`/api/v1/payroll/employees/${selectedEmp.id}/fnf-preview`, {
                        method: 'POST',
                        body: JSON.stringify({ exit_date: editExitDate || new Date().toISOString().slice(0, 10), unavailed_leave_days: 0, notice_recovery_days: 0 }),
                      });
                      setFnfPreview(prev);
                    } catch (err: unknown) {
                      showToast(err instanceof Error ? err.message : 'F&F preview failed', 'error');
                    }
                  }}
                  className="min-h-11 w-full rounded-lg border border-sky-700 bg-sky-950/40 text-xs font-medium text-sky-200 hover:bg-sky-900/50"
                >
                  Preview F&amp;F Settlement
                </button>
              </div>
            </div>
            {fnfPreview && (
              <div className="rounded-lg border border-slate-800 bg-slate-900 p-3 text-xs space-y-1 text-slate-300">
                <div>Gratuity: ₹{Number(fnfPreview.gratuity_amount).toLocaleString('en-IN')} · Leave Encashment: ₹{Number(fnfPreview.leave_encashment_amount).toLocaleString('en-IN')}</div>
                <div>Advance Balance: ₹{Number(fnfPreview.outstanding_advance_balance).toLocaleString('en-IN')} · Net F&amp;F Adj: ₹{Number(fnfPreview.net_fnf_settlement_adjustment).toLocaleString('en-IN')}</div>
              </div>
            )}
            <div>
              <label className="mb-1 block text-xs text-slate-400">Revise Annual CTC (INR ₹, optional)</label>
              <input type="number" min={100000} placeholder="Leave blank to keep current CTC" value={reviseCtc} onChange={(e) => setReviseCtc(e.target.value)} className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 text-sm text-white" />
            </div>
            <button disabled={submitting} type="submit" className="min-h-11 w-full rounded-lg bg-emerald-600 text-sm font-medium text-white hover:bg-emerald-500 disabled:opacity-50">
              {submitting ? 'Saving...' : 'Save Changes'}
            </button>
          </form>
        </div>
      )}

      {/* HR Operations: Leave Approvals, Tax Declaration Verification & Salary Advances */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-4 space-y-3">
          <h3 className="text-sm font-semibold text-white">Leave / LOP Approvals ({leaveQueue.filter((l) => l.status === 'pending').length})</h3>
          {leaveQueue.length === 0 ? (
            <p className="text-xs text-slate-400">No leave requests submitted.</p>
          ) : (
            <div className="space-y-2 max-h-56 overflow-y-auto">
              {leaveQueue.map((lv) => (
                <div key={lv.id} className="rounded-lg border border-slate-800 bg-slate-950 p-2.5 text-xs space-y-1.5">
                  <div className="flex justify-between text-slate-200">
                    <span>{lv.start_date} → {lv.end_date} ({lv.days}d)</span>
                    <span className="uppercase text-slate-400">{lv.status}</span>
                  </div>
                  {lv.status === 'pending' && (
                    <div className="flex gap-2">
                      <button
                        onClick={async () => {
                          await fetchApi(`/api/v1/payroll/leave-requests/${lv.id}/decide?decision=approved`, { method: 'PATCH' });
                          await loadHrQueues();
                          showToast('Leave approved', 'success');
                        }}
                        className="min-h-11 flex-1 rounded bg-emerald-600 text-white"
                      >
                        Approve
                      </button>
                      <button
                        onClick={async () => {
                          await fetchApi(`/api/v1/payroll/leave-requests/${lv.id}/decide?decision=rejected`, { method: 'PATCH' });
                          await loadHrQueues();
                          showToast('Leave rejected', 'success');
                        }}
                        className="min-h-11 flex-1 rounded border border-slate-700 text-slate-300"
                      >
                        Reject
                      </button>
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-4 space-y-3">
          <h3 className="text-sm font-semibold text-white">Tax Declaration Verification ({taxQueue.filter((t) => t.verification_status === 'submitted').length})</h3>
          {taxQueue.length === 0 ? (
            <p className="text-xs text-slate-400">No tax declarations submitted yet.</p>
          ) : (
            <div className="space-y-2 max-h-56 overflow-y-auto">
              {taxQueue.map((td) => (
                <div key={td.id} className="rounded-lg border border-slate-800 bg-slate-950 p-2.5 text-xs space-y-1.5">
                  <div className="flex justify-between text-slate-200">
                    <span>{td.employee_name} ({td.fiscal_year})</span>
                    <span className="uppercase text-slate-400">{td.verification_status}</span>
                  </div>
                  <div className="text-slate-400">80C Claimed: ₹{Number(td.sec_80c_total_claimed).toLocaleString('en-IN')}</div>
                  {td.verification_status === 'submitted' && (
                    <button
                      onClick={async () => {
                        await fetchApi(`/api/v1/payroll/employees/${td.employee_id}/tax-declarations/${td.id}/verify?verification_status=verified`, { method: 'PATCH' });
                        await loadHrQueues();
                        showToast('Tax declaration verified', 'success');
                      }}
                      className="min-h-11 w-full rounded bg-emerald-600 text-white"
                    >
                      Verify Claimed Amount
                    </button>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>

        <form
          onSubmit={async (e) => {
            e.preventDefault();
            try {
              await fetchApi('/api/v1/payroll/advances', {
                method: 'POST',
                body: JSON.stringify({
                  employee_id: advEmpId,
                  principal_amount: Number(advPrincipal || 0),
                  monthly_emi: Number(advEmi || 0),
                }),
              });
              showToast('Salary advance issued & posted to GL', 'success');
              setAdvPrincipal('');
              setAdvEmi('');
              await loadHrQueues();
            } catch (err: unknown) {
              showToast(err instanceof Error ? err.message : 'Advance failed', 'error');
            }
          }}
          className="rounded-xl border border-slate-800 bg-slate-900/50 p-4 space-y-3"
        >
          <h3 className="text-sm font-semibold text-white">Salary Advances ({advances.filter((a) => a.status === 'active').length} active)</h3>
          <select aria-label="Advance employee" required value={advEmpId} onChange={(e) => setAdvEmpId(e.target.value)} className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-950 px-2 text-xs text-white">
            <option value="">Select employee...</option>
            {employees.map((e) => (
              <option key={e.id} value={e.id}>{e.first_name} {e.last_name} ({e.employee_code})</option>
            ))}
          </select>
          <div className="grid grid-cols-2 gap-2">
            <input required type="number" min={100} placeholder="Principal (₹)" value={advPrincipal} onChange={(e) => setAdvPrincipal(e.target.value)} className="min-h-11 rounded-lg border border-slate-700 bg-slate-950 px-2 text-xs text-white" />
            <input required type="number" min={100} placeholder="Monthly EMI (₹)" value={advEmi} onChange={(e) => setAdvEmi(e.target.value)} className="min-h-11 rounded-lg border border-slate-700 bg-slate-950 px-2 text-xs text-white" />
          </div>
          <button type="submit" className="min-h-11 w-full rounded-lg bg-emerald-600 text-xs font-medium text-white hover:bg-emerald-500">
            Issue Salary Advance
          </button>
        </form>
      </div>

      {/* Invite Modal (Single + Bulk CSV) */}
      {showInvite && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4">
          <div className="w-full max-w-lg rounded-xl border border-slate-800 bg-slate-950 p-6 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-base font-semibold text-white">Invite Employees to Self-Onboard</h3>
              <button aria-label="Close invite modal" onClick={() => setShowInvite(false)} className="min-h-11 min-w-11 inline-flex items-center justify-center rounded-lg text-slate-400 hover:bg-slate-900">
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="flex gap-2">
              {(['single', 'bulk'] as const).map((m) => (
                <button key={m} type="button" onClick={() => setInviteMode(m)} className={`min-h-11 rounded-lg px-4 text-xs font-medium capitalize ${inviteMode === m ? 'bg-emerald-600 text-white' : 'bg-slate-900 text-slate-300'}`}>
                  {m === 'single' ? 'Single Invite' : 'Bulk CSV Invite'}
                </button>
              ))}
            </div>
            {inviteLinks.length > 0 ? (
              <div className="space-y-2 max-h-64 overflow-y-auto">
                <p className="text-sm text-emerald-300">Share these 7-day single-use onboarding links:</p>
                {inviteLinks.map((l) => (
                  <div key={l.email} className="flex items-center gap-2 rounded-lg border border-slate-800 bg-slate-900 p-3 text-xs text-slate-200 break-all">
                    <div className="flex-1"><div className="font-semibold text-white">{l.email}</div>{l.url}</div>
                    <button onClick={() => { navigator.clipboard.writeText(l.url); showToast('Link copied', 'success'); }} className="min-h-11 min-w-11 inline-flex items-center justify-center rounded bg-slate-800 text-white">
                      <Copy className="h-4 w-4" />
                    </button>
                  </div>
                ))}
              </div>
            ) : (
              <form onSubmit={sendInvite} className="space-y-3">
                {inviteMode === 'single' ? (
                  <>
                    <div>
                      <label className="mb-1 block text-xs text-slate-400">Employee Work Email</label>
                      <input required type="email" placeholder="name@company.in" value={inviteEmail} onChange={(e) => setInviteEmail(e.target.value)} className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 text-sm text-white" />
                    </div>
                    <div className="grid grid-cols-2 gap-3">
                      <div>
                        <label className="mb-1 block text-xs text-slate-400">First Name</label>
                        <input placeholder="First name" value={inviteFirst} onChange={(e) => setInviteFirst(e.target.value)} className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 text-sm text-white" />
                      </div>
                      <div>
                        <label className="mb-1 block text-xs text-slate-400">Last Name</label>
                        <input placeholder="Last name" value={inviteLast} onChange={(e) => setInviteLast(e.target.value)} className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 text-sm text-white" />
                      </div>
                    </div>
                    <div className="grid grid-cols-2 gap-3">
                      <div>
                        <label className="mb-1 block text-xs text-slate-400">Designation</label>
                        <input placeholder="e.g. Product Manager" value={inviteDesignation} onChange={(e) => setInviteDesignation(e.target.value)} className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 text-sm text-white" />
                      </div>
                      <div>
                        <label className="mb-1 block text-xs text-slate-400">Annual CTC (INR ₹)</label>
                        <input type="number" min={100000} value={inviteCtc} onChange={(e) => setInviteCtc(e.target.value)} className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 text-sm text-white" />
                      </div>
                    </div>
                  </>
                ) : (
                  <div>
                    <label className="mb-1 block text-xs text-slate-400">One per line: email, first_name, last_name, annual_ctc, designation</label>
                    <textarea required rows={5} placeholder="ananya@company.in, Ananya, Rao, 1200000, Senior Engineer" value={bulkText} onChange={(e) => setBulkText(e.target.value)} className="w-full rounded-lg border border-slate-700 bg-slate-900 p-3 text-xs font-mono text-white" />
                  </div>
                )}
                <button disabled={submitting} type="submit" className="min-h-11 w-full rounded-lg bg-emerald-600 text-sm font-medium text-white hover:bg-emerald-500 disabled:opacity-50">
                  {submitting ? 'Generating...' : 'Generate Onboarding Link(s)'}
                </button>
              </form>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
