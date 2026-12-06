'use client';

import React, { useCallback, useEffect, useState } from 'react';
import Link from 'next/link';
import { Sidebar } from '@/components/Sidebar';
import { Navbar } from '@/components/Navbar';
import { FileSpreadsheet, Play, Users, UserCheck } from 'lucide-react';
import { fetchApi } from '@/lib/api';
import { showToast } from '@/lib/toast';
import { QuickPayFreelancerModal } from '@/components/payroll/QuickPayFreelancerModal';
import { AddEmployeeModal } from '@/components/payroll/AddEmployeeModal';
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

  const selectRun = useCallback(async (runId: string) => {
    try {
      const detail = await fetchApi(`/api/v1/payroll/runs/${runId}`);
      setActiveRun(detail);
    } catch (err: unknown) {
      showToast(err instanceof Error ? err.message : 'Failed to load run details', 'error');
    }
  }, []);

  const [loadError, setLoadError] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setLoadError(null);
    try {
      const [runsRes, empRes, conRes] = await Promise.all([
        fetchApi('/api/v1/payroll/runs'),
        fetchApi('/api/v1/payroll/employees'),
        fetchApi('/api/v1/payroll/contractors'),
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
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Failed to load payroll data';
      setLoadError(msg);
      showToast(msg, 'error');
    } finally {
      setLoading(false);
    }
  }, [selectRun]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const handleCreateRun = async (month: number, year: number, runType = 'regular') => {
    try {
      const created = await fetchApi('/api/v1/payroll/runs', {
        method: 'POST',
        body: JSON.stringify({ month, year, run_type: runType }),
      });
      await fetchApi(`/api/v1/payroll/runs/${created.id}/calculate`, { method: 'POST' });
      showToast('Payroll run created & calculated', 'success');
      await loadAll();
      await selectRun(created.id);
    } catch (err: unknown) {
      showToast(err instanceof Error ? err.message : 'Failed to create run', 'error');
    }
  };

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex">
      <Sidebar />
      <div className="flex-1 flex flex-col min-w-0">
        <Navbar />
        <main className="p-4 sm:p-8 max-w-7xl w-full mx-auto space-y-6">
          {loadError && (
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-rose-800 bg-rose-950/30 p-4 text-sm text-rose-200">
              <span>{loadError}</span>
              <button onClick={loadAll} className="min-h-11 rounded-lg border border-rose-700 px-3 text-xs font-medium text-white hover:bg-rose-900/40">
                Retry
              </button>
            </div>
          )}
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <h1 className="text-2xl font-bold text-white">Payroll & People</h1>
              <p className="text-sm text-slate-400">
                3-step payroll execution, self-onboarding, Maker-Checker sign-off & statutory filings
              </p>
            </div>
            <Link
              href="/payroll/me"
              className="min-h-11 inline-flex items-center gap-2 rounded-lg border border-slate-700 px-4 text-sm text-slate-200 hover:bg-slate-800"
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
                  className={`min-h-11 inline-flex items-center gap-2 rounded-lg px-4 text-sm font-medium transition ${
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

      <AddEmployeeModal
        isOpen={showAddEmployee}
        onClose={() => setShowAddEmployee(false)}
        onSuccess={loadAll}
      />
    </div>
  );
}
