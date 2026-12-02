export type ToastLevel = 'success' | 'error' | 'info' | 'warning';

export interface ToastMessage {
  id: string;
  level: ToastLevel;
  text: string;
}

const TOAST_EVENT = 'b00k5:toast';

export function showToast(text: string, level: ToastLevel = 'info'): void {
  if (typeof window === 'undefined') return;
  window.dispatchEvent(
    new CustomEvent<ToastMessage>(TOAST_EVENT, {
      detail: {
        id: `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
        level,
        text,
      },
    })
  );
}

export function subscribeToasts(handler: (msg: ToastMessage) => void): () => void {
  if (typeof window === 'undefined') return () => {};
  const listener = (ev: Event) => {
    const ce = ev as CustomEvent<ToastMessage>;
    if (ce.detail) handler(ce.detail);
  };
  window.addEventListener(TOAST_EVENT, listener);
  return () => window.removeEventListener(TOAST_EVENT, listener);
}
