import { createContext, useContext, useState, useCallback, type ReactNode } from 'react';

type ToastType = 'success' | 'error' | 'info';

interface ToastItem {
  id: number;
  type: ToastType;
  message: string;
  detail?: string;
  requestId?: string;
}

interface ToastContextValue {
  showToast: (type: ToastType, message: string, opts?: { detail?: string; requestId?: string }) => void;
}

const ToastContext = createContext<ToastContextValue | null>(null);

export function useToast(): ToastContextValue {
  const ctx = useContext(ToastContext);
  if (!ctx) {
    throw new Error('useToast must be used within ToastProvider');
  }
  return ctx;
}

let nextId = 0;

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<ToastItem[]>([]);

  const showToast = useCallback((type: ToastType, message: string, opts?: { detail?: string; requestId?: string }) => {
    const id = ++nextId;
    const toast: ToastItem = { id, type, message, detail: opts?.detail, requestId: opts?.requestId };
    setToasts((prev) => [...prev, toast]);
    setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, type === 'error' ? 8000 : 4000);
  }, []);

  const dismiss = useCallback((id: number) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  return (
    <ToastContext.Provider value={{ showToast }}>
      {children}
      <div className="toast-container" aria-live="polite" aria-atomic="false">
        {toasts.map((toast) => (
          <div
            key={toast.id}
            className={`toast toast--${toast.type}`}
            role="alert"
            onClick={() => dismiss(toast.id)}
          >
            <span className="toast__message">{toast.message}</span>
            {toast.detail && <span className="toast__detail">{toast.detail}</span>}
            {toast.requestId && (
              <span className="toast__request-id">request_id: {toast.requestId}</span>
            )}
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}
