'use client';

import React, { useEffect, useState } from 'react';
import { subscribeToasts, ToastMessage } from '@/lib/toast';

export default function ToastContainer() {
  const [toasts, setToasts] = useState<ToastMessage[]>([]);

  useEffect(() => {
    return subscribeToasts((msg) => {
      setToasts((prev) => [...prev.slice(-4), msg]);
      setTimeout(() => {
        setToasts((prev) => prev.filter((t) => t.id !== msg.id));
      }, 5000);
    });
  }, []);

  if (toasts.length === 0) return null;

  const colorMap: Record<string, string> = {
    success: 'border-emerald-500/50 bg-emerald-950/95 text-emerald-100',
    error: 'border-rose-500/50 bg-rose-950/95 text-rose-100',
    warning: 'border-amber-500/50 bg-amber-950/95 text-amber-100',
    info: 'border-sky-500/50 bg-sky-950/95 text-sky-100',
  };

  return (
    <div
      aria-live="polite"
      className="fixed bottom-4 right-4 z-50 flex flex-col gap-2 max-w-md w-full pointer-events-none px-4 sm:px-0"
    >
      {toasts.map((t) => (
        <div
          key={t.id}
          role="status"
          className={`pointer-events-auto flex items-start justify-between gap-3 rounded-lg border px-4 py-3 text-sm shadow-xl backdrop-blur ${colorMap[t.level] || colorMap.info}`}
        >
          <span className="leading-snug">{t.text}</span>
          <button
            type="button"
            onClick={() => setToasts((prev) => prev.filter((item) => item.id !== t.id))}
            aria-label="Dismiss notification"
            className="min-h-[44px] min-w-[44px] -my-2 -mr-2 flex items-center justify-center rounded text-xs opacity-75 hover:opacity-100"
          >
            ✕
          </button>
        </div>
      ))}
    </div>
  );
}
