'use client';

import React, { useEffect, useState } from 'react';
import { subscribeConfirms, ConfirmRequest } from '@/lib/toast';

export default function ConfirmDialog() {
  const [current, setCurrent] = useState<ConfirmRequest | null>(null);

  useEffect(() => {
    return subscribeConfirms((req) => {
      setCurrent(req);
    });
  }, []);

  if (!current) return null;

  const handleClose = (accepted: boolean) => {
    const req = current;
    setCurrent(null);
    req.resolve(accepted);
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="confirm-dialog-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 backdrop-blur-sm p-4"
    >
      <div className="w-full max-w-md rounded-xl border border-slate-800 bg-slate-900 p-6 shadow-2xl space-y-4">
        <h3 id="confirm-dialog-title" className="text-base font-semibold text-white">
          Confirm Action
        </h3>
        <p className="text-sm text-slate-300 whitespace-pre-line">{current.message}</p>
        <div className="flex items-center justify-end gap-3 pt-2">
          <button
            type="button"
            onClick={() => handleClose(false)}
            className="h-11 px-4 rounded-lg border border-slate-700 bg-slate-800 text-sm font-medium text-slate-200 hover:bg-slate-700"
          >
            Cancel
          </button>
          <button
            type="button"
            onClick={() => handleClose(true)}
            className="h-11 px-4 rounded-lg bg-sky-600 text-sm font-medium text-white hover:bg-sky-500"
          >
            Confirm
          </button>
        </div>
      </div>
    </div>
  );
}
