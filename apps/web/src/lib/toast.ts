export type ToastLevel = 'success' | 'error' | 'info' | 'warning';

export interface ToastMessage {
  id: string;
  level: ToastLevel;
  text: string;
}

const TOAST_EVENT = 'b00k5:toast';
let toastSeq = 0;

export function showToast(text: string, level: ToastLevel = 'info'): void {
  if (typeof globalThis === 'undefined' || !('dispatchEvent' in globalThis)) return;
  toastSeq += 1;
  globalThis.dispatchEvent(
    new CustomEvent<ToastMessage>(TOAST_EVENT, {
      detail: {
        id: `toast-${toastSeq}`,
        level,
        text,
      },
    })
  );
}

export function subscribeToasts(handler: (msg: ToastMessage) => void): () => void {
  if (typeof globalThis === 'undefined' || !('addEventListener' in globalThis)) return () => {};
  const listener = (ev: Event) => {
    const ce = ev as CustomEvent<ToastMessage>;
    if (ce.detail) handler(ce.detail);
  };
  globalThis.addEventListener(TOAST_EVENT, listener);
  return () => globalThis.removeEventListener(TOAST_EVENT, listener);
}
