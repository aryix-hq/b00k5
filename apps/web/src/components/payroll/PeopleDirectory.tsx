'use client';

import React, { useState } from 'react';
import { Mail, Plus, Send, UserCheck, Users, Copy, X } from 'lucide-react';
import { fetchApi } from '@/lib/api';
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

interface Props {
  employees: WizardEmployee[];
  contractors: DirectoryContractor[];
  onRefresh: () => Promise<void>;
  onOpenQuickPay: () => void;
  onOpenAddEmployee: () => void;
}

export function PeopleDirectory({
  employees,
  contractors,
  onRefresh,
  onOpenQuickPay,
  onOpenAddEmployee,
}: Props) {
  const [filter, setFilter] = useState<'all' | 'employees' | 'contractors'>('all');
  const [showInvite, setShowInvite] = useState(false);
  const [inviteEmail, setInviteEmail] = useState('');
  const [inviteFirst, setInviteFirst] = useState('');
  const [inviteLast, setInviteLast] = useState('');
  const [inviteDesignation, setInviteDesignation] = useState('Software Engineer');
  const [inviteCtc, setInviteCtc] = useState('800000');
  const [inviteLink, setInviteLink] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const sendInvite = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    try {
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
      const baseOrigin = typeof globalThis !== 'undefined' && globalThis.location ? globalThis.location.origin : '';
      const fullLink = `${baseOrigin}${res.onboarding_path}`;
      setInviteLink(fullLink);
      showToast('Self-onboarding invite created', 'success');
      await onRefresh();
    } catch (err: unknown) {
      showToast(err instanceof Error ? err.message : 'Invite failed', 'error');
    } finally {
      setSubmitting(false);
    }
  };

  // Ergonomic Rule #4: Guided First-Run Empty State
  if (employees.length === 0 && contractors.length === 0) {
    return (
      <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-8 text-center space-y-4">
        <Users className="mx-auto h-10 w-10 text-emerald-400" />
        <h3 className="text-lg font-semibold text-white">Add your team in under 2 minutes</h3>
        <p className="mx-auto max-w-md text-sm text-slate-400">
          Send a self-onboarding invite so employees enter their own PAN, bank account, and tax regime — or add them manually.
        </p>
        <div className="flex flex-wrap justify-center gap-3 pt-2">
          <button
            onClick={() => setShowInvite(true)}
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
    <div className="space-y-4">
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
            onClick={() => {
              setInviteLink(null);
              setShowInvite(true);
            }}
            className="min-h-11 inline-flex items-center gap-2 rounded-lg bg-emerald-600 px-4 text-sm font-medium text-white hover:bg-emerald-500"
          >
            <Mail className="h-4 w-4" /> Invite Employee
          </button>
          <button
            onClick={onOpenAddEmployee}
            className="min-h-11 inline-flex items-center gap-2 rounded-lg border border-slate-700 px-4 text-sm text-slate-200 hover:bg-slate-800"
          >
            <Plus className="h-4 w-4" /> Add Employee
          </button>
          <button
            onClick={onOpenQuickPay}
            className="min-h-11 inline-flex items-center gap-2 rounded-lg border border-slate-700 px-4 text-sm text-slate-200 hover:bg-slate-800"
          >
            <Send className="h-4 w-4" /> Quick-Pay Contractor
          </button>
        </div>
      </div>

      <div className="overflow-x-auto rounded-xl border border-slate-800 bg-slate-900/50">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-slate-800 bg-slate-950/60 text-xs uppercase text-slate-400">
            <tr>
              <th className="px-4 py-3">Name</th>
              <th className="px-4 py-3">Type</th>
              <th className="px-4 py-3">PAN</th>
              <th className="px-4 py-3">Bank Readiness</th>
              <th className="px-4 py-3">Status</th>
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
                      {bankReady ? (
                        <span className="inline-flex items-center gap-1 text-xs text-emerald-400">
                          <UserCheck className="h-3.5 w-3.5" /> Ready
                        </span>
                      ) : (
                        <span className="text-xs text-amber-400">Missing Bank/PAN</span>
                      )}
                    </td>
                    <td className="px-4 py-3 text-xs uppercase text-slate-300">{e.status}</td>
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
                  <td className="px-4 py-3 text-xs text-emerald-400">Verified</td>
                  <td className="px-4 py-3 text-xs uppercase text-slate-300">{c.status}</td>
                </tr>
              ))}
          </tbody>
        </table>
      </div>

      {showInvite && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4">
          <div className="w-full max-w-md rounded-xl border border-slate-800 bg-slate-950 p-6 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-base font-semibold text-white">Invite Employee to Self-Onboard</h3>
              <button
                aria-label="Close invite modal"
                onClick={() => setShowInvite(false)}
                className="min-h-11 min-w-11 inline-flex items-center justify-center rounded-lg text-slate-400 hover:bg-slate-900"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            {inviteLink ? (
              <div className="space-y-3">
                <p className="text-sm text-emerald-300">Share this 7-day single-use onboarding link with your employee:</p>
                <div className="flex items-center gap-2 rounded-lg border border-slate-800 bg-slate-900 p-3 text-xs text-slate-200 break-all">
                  <span className="flex-1">{inviteLink}</span>
                  <button
                    onClick={() => {
                      navigator.clipboard.writeText(inviteLink);
                      showToast('Link copied', 'success');
                    }}
                    className="min-h-11 min-w-11 inline-flex items-center justify-center rounded bg-slate-800 text-white"
                  >
                    <Copy className="h-4 w-4" />
                  </button>
                </div>
              </div>
            ) : (
              <form onSubmit={sendInvite} className="space-y-3">
                <div>
                  <label className="mb-1 block text-xs text-slate-400">Employee Work Email</label>
                  <input
                    required
                    type="email"
                    placeholder="name@company.in"
                    value={inviteEmail}
                    onChange={(e) => setInviteEmail(e.target.value)}
                    className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 text-sm text-white"
                  />
                </div>
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="mb-1 block text-xs text-slate-400">First Name</label>
                    <input
                      placeholder="First name"
                      value={inviteFirst}
                      onChange={(e) => setInviteFirst(e.target.value)}
                      className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 text-sm text-white"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs text-slate-400">Last Name</label>
                    <input
                      placeholder="Last name"
                      value={inviteLast}
                      onChange={(e) => setInviteLast(e.target.value)}
                      className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 text-sm text-white"
                    />
                  </div>
                </div>
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="mb-1 block text-xs text-slate-400">Designation</label>
                    <input
                      placeholder="e.g. Product Manager"
                      value={inviteDesignation}
                      onChange={(e) => setInviteDesignation(e.target.value)}
                      className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 text-sm text-white"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs text-slate-400">Annual CTC (INR ₹)</label>
                    <input
                      type="number"
                      min={100000}
                      value={inviteCtc}
                      onChange={(e) => setInviteCtc(e.target.value)}
                      className="min-h-11 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 text-sm text-white"
                    />
                  </div>
                </div>
                <button
                  disabled={submitting}
                  type="submit"
                  className="min-h-11 w-full rounded-lg bg-emerald-600 text-sm font-medium text-white hover:bg-emerald-500 disabled:opacity-50"
                >
                  {submitting ? 'Generating...' : 'Generate Onboarding Link'}
                </button>
              </form>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
