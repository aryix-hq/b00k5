'use client';

import React, { useCallback, useEffect, useState } from 'react';
import Link from 'next/link';
import { Sidebar } from '@/components/Sidebar';
import { Navbar } from '@/components/Navbar';
import { FileSpreadsheet, Play, Users, UserCheck, X } from 'lucide-react';
import { fetchApi } from '@/lib/api';
import { showToast } from '@/lib/toast';
import { QuickPayFreelancerModal } from '@/components/payroll/QuickPayFreelancerModal';
import {
  PayrollRunWizard,
  type WizardEmployee,
  type WizardPayrollRun,
} from '@/components/payroll/PayrollRunWizard';
import { PeopleDirectory, type DirectoryContractor } from '@/components/payroll/PeopleDirectory';
import { StatutoryExportsPanel } from '@/components/payroll/StatutoryExportsPanel';

export default function PayrollPage() {
  const [activeTab, setActiveTab] = useState<'run' | 'people' | 'statutory'>('run');
  const [loading, setLoading] = useState(true);
  const [runs, setRuns] = useState<WizardPayrollRun[]>([]);
  const [activeRun, setActiveRun] = useState<WizardPayrollRun | null>(null);
  const [employees, setEmployees] = useState<WizardEmployee[]>([]);
  const [contractors, setContractors] = useState<DirectoryContractor[]>([]);
  const [showQuickPay, setShowQuickPay] = useState(false);
  const [showAddEmployee, setShowAddEmployee] = useState(false);

  // Add-employee form state
  const [empFirst, setEmpFirst] = useState('');
  const [empLast, setEmpLast] = useState('');
  const [empEmail, setEmpEmail] = useState('');
  const [empPan, setEmpPan] = useState('');
  const [empBank, setEmpBank] = useState('');
  const [empAcc, setEmpAcc] = useState('');
  const [empIfsc, setEmpIfsc] = useState('');
  const [empCtc, setEmpCtc] = useState('900000');

  const selectRun = useCallback(async (runId: string) => {
    try {
      const detail = await fetchApi(`/api/v1/payroll/runs/${runId}`);
      setActiveRun(detail);
    } catch (err: unknown) {
      showToast(err instanceof Error ? err.message : 'Failed to load run details', 'error');
    }
  }, []);

  const loadAll = useCallback(async () => {
    setLoading(true);
    try {
      const [runsRes, empRes, conRes] = await Promise.all([
        fetchApi('/api/v1/payroll/runs').catch(() => []),
        fetchApi('/api/v1/payroll/employees').catch(() => []),
        fetchApi('/api/v1/payroll/contractors').catch(() => []),
      ]);
      const rList = Array.isArray(runsRes) ? (runsRes as WizardPayrollRun[]) : [];
      setRuns(rList);
      setEmployees(Array.isArray(empRes) ? (empRes as WizardEmployee[]) : []);
      setContractors(Array.isArray(conRes) ? (conRes as DirectoryContractor[]) : []);
      if (rList.length > 0) {
        await selectRun(rList[0].id);
      } else {
        setActiveRun(null);
      }
    } finally {
      setLoading(false);
    }
  }, [selectRun]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const handleCreateRun = async (month: number, year: number) => {
    try {
      const created = await fetchApi('/api/v1/payroll/runs', {
        method: 'POST',
        body: JSON.stringify({ month, year }),
      });
      await fetchApi(`/api/v1/payroll/runs/${created.id}/calculate`, { method: 'POST' });
      showToast('Payroll run created & calculated', 'success');
      await loadAll();
      await selectRun(created.id);
    } catch (err: unknown) {
      showToast(err instanceof Error ? err.message : 'Failed to create run', 'error');
    }
  };

  const handleAddEmployee = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const created = await fetchApi('/api/v1/payroll/employees', {
        method: 'POST',
        body: JSON.stringify({
          employee_code: `EMP-${Math.floor(1000 + Math.random() * 9000)}`,
          first_name: empFirst,
          last_name: empLast,
          email: empEmail,
          date_of_birth: '1995-01-01',
          date_of_joining: new Date().toISOString().slice(0, 10),
          designation: 'Associate',
          pan_number: empPan.toUpperCase(),
          bank_name: empBank,
          bank_account_number: empAcc,
          bank_ifsc_code: empIfsc.toUpperCase(),
          tax_regime: 'new_115bac',
          pt_state: 'Karnataka',
        }),
      });
      const ctc = Number(empCtc || 600000);
      const mGross = Math.round((ctc / 12) * 100) / 100;
      const mBasic = Math.round(mGross * 0.5 * 100) / 100;
      const mHra = Math.round(mGross * 0.2 * 100) / 100;
      await fetchApi(`/api/v1/payroll/employees/${created.id}/salary-structure`, {
        method: 'POST',
        body: JSON.stringify({
          effective_from: new Date().toISOString().slice(0, 10),
          annual_ctc: ctc,
          monthly_basic: mBasic,
          monthly_hra: mHra,
          monthly_special_allowance: Math.max(0, mGross - mBasic - mHra),
        }),
      });
      showToast('Employee added with salary structure', 'success');
      setShowAddEmployee(false);
      await loadAll();
    } catch (err: unknown) {
      showToast(err instanceof Error ? err.message : 'Failed to add employee', 'error');
    }
  };

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex">
      <Sidebar />
      <div className="flex-1 flex flex-col min-w-0">
        <Navbar />
        <main className="p-4 sm:p-8 max-w-7xl w-full mx-auto space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <h1 className="text-2xl font-bold text-white">Payroll & People</h1>
              <p className="text-sm text-slate-400">
                3-step payroll execution, self-onboarding, Maker-Checker sign-off & statutory filings
              </p>
            </div>
            <Link
              href="/payroll/me"
              className="min-h-[44px] inline-flex items-center gap-2 rounded-lg border border-slate-700 px-4 text-sm text-slate-200 hover:bg-slate-800"
            >
              <UserCheck className="h-4 w-4 text-emerald-400" /> My Payslips (ESS)
            </Link>
          </div>

          <div className="flex flex-wrap gap-2 border-b border-slate-800 pb-3">
            {[
              { id: 'run', label: 'Run Payroll', icon: Play },
              { id: 'people', label: `People (${employees.length + contractors.length})`, icon: Users },
              { id: 'statutory', label: 'Statutory & Bank Files', icon: FileSpreadsheet },
            ].map((t) => {
              const Icon = t.icon;
              return (
                <button
                  key={t.id}
                  onClick={() => setActiveTab(t.id as 'run' | 'people' | 'statutory')}
                  className={`min-h-[44px] inline-flex items-center gap-2 rounded-lg px-4 text-sm font-medium transition ${
                    activeTab === t.id
                      ? 'bg-emerald-600 text-white'
                      : 'bg-slate-900 text-slate-300 hover:bg-slate-800'
                  }`}
                >
                  <Icon className="h-4 w-4" /> {t.label}
                </button>
              );
            })}
          </div>

          {loading ? (
            <div className="space-y-4">
              <div className="h-32 animate-pulse rounded-xl bg-slate-900" />
              <div className="h-64 animate-pulse rounded-xl bg-slate-900" />
            </div>
          ) : activeTab === 'run' ? (
            <PayrollRunWizard
              runs={runs}
              employees={employees}
              activeRun={activeRun}
              onSelectRun={selectRun}
              onRefresh={loadAll}
              onCreateRun={handleCreateRun}
              onNavigatePeople={() => setActiveTab('people')}
            />
          ) : activeTab === 'people' ? (
            <PeopleDirectory
              employees={employees}
              contractors={contractors}
              onRefresh={loadAll}
              onOpenQuickPay={() => setShowQuickPay(true)}
              onOpenAddEmployee={() => setShowAddEmployee(true)}
            />
          ) : (
            <StatutoryExportsPanel activeRun={activeRun} />
          )}
        </main>
      </div>

      {showQuickPay && (
        <QuickPayFreelancerModal
          isOpen={showQuickPay}
          onClose={() => setShowQuickPay(false)}
          onSuccess={loadAll}
        />
      )}

      {showAddEmployee && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4">
          <div className="w-full max-w-lg rounded-xl border border-slate-800 bg-slate-950 p-6 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-base font-semibold text-white">Add Employee</h3>
              <button
                aria-label="Close modal"
                onClick={() => setShowAddEmployee(false)}
                className="min-h-[44px] min-w-[44px] inline-flex items-center justify-center rounded-lg text-slate-400 hover:bg-slate-900"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <form onSubmit={handleAddEmployee} className="space-y-3">
              <div className="grid grid-cols-2 gap-3">
                <input required placeholder="First Name" value={empFirst} onChange={(e) => setEmpFirst(e.target.value)} className="min-h-[44px] rounded-lg border border-slate-700 bg-slate-900 px-3 text-sm text-white" />
                <input required placeholder="Last Name" value={empLast} onChange={(e) => setEmpLast(e.target.value)} className="min-h-[44px] rounded-lg border border-slate-700 bg-slate-900 px-3 text-sm text-white" />
              </div>
              <input required type="email" placeholder="Work Email" value={empEmail} onChange={(e) => setEmpEmail(e.target.value)} className="min-h-[44px] w-full rounded-lg border border-slate-700 bg-slate-900 px-3 text-sm text-white" />
              <div className="grid grid-cols-2 gap-3">
                <input required maxLength={10} minLength={10} placeholder="PAN" value={empPan} onChange={(e) => setEmpPan(e.target.value.toUpperCase())} className="min-h-[44px] rounded-lg border border-slate-700 bg-slate-900 px-3 text-sm text-white" />
                <input required type="number" min={100000} placeholder="Annual CTC" value={empCtc} onChange={(e) => setEmpCtc(e.target.value)} className="min-h-[44px] rounded-lg border border-slate-700 bg-slate-900 px-3 text-sm text-white" />
              </div>
              <input required placeholder="Bank Name" value={empBank} onChange={(e) => setEmpBank(e.target.value)} className="min-h-[44px] w-full rounded-lg border border-slate-700 bg-slate-900 px-3 text-sm text-white" />
              <div className="grid grid-cols-2 gap-3">
                <input required placeholder="Account Number" value={empAcc} onChange={(e) => setEmpAcc(e.target.value)} className="min-h-[44px] rounded-lg border border-slate-700 bg-slate-900 px-3 text-sm text-white" />
                <input required maxLength={11} minLength={11} placeholder="IFSC Code" value={empIfsc} onChange={(e) => setEmpIfsc(e.target.value.toUpperCase())} className="min-h-[44px] rounded-lg border border-slate-700 bg-slate-900 px-3 text-sm text-white" />
              </div>
              <button type="submit" className="min-h-[44px] w-full rounded-lg bg-emerald-600 text-sm font-medium text-white hover:bg-emerald-500">
                Save Employee
              </button>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
