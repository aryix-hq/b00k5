export type ToastLevel = 'success' | 'error' | 'info' | 'warning';

export interface ToastMessage {
  id: string;
  level: ToastLevel;
  text: string;
}

export interface ConfirmRequest {
  id: string;
  message: string;
  resolve: (accepted: boolean) => void;
}

const TOAST_EVENT = 'b00k5:toast';
const CONFIRM_EVENT = 'b00k5:confirm';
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

export function confirmAction(message: string): Promise<boolean> {
  if (typeof globalThis === 'undefined' || !('dispatchEvent' in globalThis)) {
    return Promise.resolve(false);
  }
  toastSeq += 1;
  const id = `confirm-${toastSeq}`;
  return new Promise<boolean>((resolve) => {
    globalThis.dispatchEvent(
      new CustomEvent<ConfirmRequest>(CONFIRM_EVENT, {
        detail: { id, message, resolve },
      })
    );
  });
}

export function subscribeConfirms(handler: (req: ConfirmRequest) => void): () => void {
  if (typeof globalThis === 'undefined' || !('addEventListener' in globalThis)) return () => {};
  const listener = (ev: Event) => {
    const ce = ev as CustomEvent<ConfirmRequest>;
    if (ce.detail) handler(ce.detail);
  };
  globalThis.addEventListener(CONFIRM_EVENT, listener);
  return () => globalThis.removeEventListener(CONFIRM_EVENT, listener);
}
