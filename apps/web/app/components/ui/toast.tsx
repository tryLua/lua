import React, {
  createContext,
  useCallback,
  useContext,
  useMemo,
  useRef,
  useState,
} from "react";
import { tokens } from "~/styles/tokens";
import { cn } from "~/lib/utils";

type ToastVariant = "error" | "info";

export type ToastItem = {
  id: string;
  title?: string;
  message: string;
  variant: ToastVariant;
  createdAt: number;
};

type ToastContextValue = {
  toast: (input: {
    message: string;
    title?: string;
    variant?: ToastVariant;
  }) => void;
  dismiss: (id: string) => void;
  toasts: ToastItem[];
};

const ToastContext = createContext<ToastContextValue | null>(null);

export function ToastProvider({ children }: { children: React.ReactNode }) {
  const [toasts, setToasts] = useState<ToastItem[]>([]);
  const timersRef = useRef<Map<string, number>>(new Map());

  const dismiss = useCallback((id: string) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
    const t = timersRef.current.get(id);
    if (t) {
      window.clearTimeout(t);
      timersRef.current.delete(id);
    }
  }, []);

  const toast = useCallback(
    (input: { message: string; title?: string; variant?: ToastVariant }) => {
      const id = crypto.randomUUID();
      const item: ToastItem = {
        id,
        title: input.title,
        message: input.message,
        variant: input.variant ?? "info",
        createdAt: Date.now(),
      };

      setToasts((prev) => {
        const next = [item, ...prev];
        return next.slice(0, 3);
      });

      const timeoutMs = item.variant === "error" ? 6000 : 4000;
      const timer = window.setTimeout(() => dismiss(id), timeoutMs);
      timersRef.current.set(id, timer);
    },
    [dismiss],
  );

  const value = useMemo(
    () => ({ toast, dismiss, toasts }),
    [toast, dismiss, toasts],
  );

  return (
    <ToastContext.Provider value={value}>{children}</ToastContext.Provider>
  );
}

export function useToast() {
  const ctx = useContext(ToastContext);
  if (!ctx) throw new Error("useToast must be used within ToastProvider");
  return ctx;
}

export function Toaster() {
  const { toasts, dismiss } = useToast();

  return (
    <div className="pointer-events-none fixed top-4 right-4 z-50 flex w-[360px] max-w-[calc(100vw-2rem)] flex-col gap-2">
      {toasts.map((t) => (
        <div
          key={t.id}
          className={cn(
            "pointer-events-auto rounded-lg border p-3 shadow-2xl",
            tokens.colors.border.subtle,
            tokens.colors.background.surface,
          )}
          role="status"
          aria-live="polite"
        >
          <div className="flex items-start justify-between gap-3">
            <div className="min-w-0">
              {t.title ? (
                <div
                  className={cn(
                    "text-xs font-medium",
                    tokens.colors.text.secondary,
                  )}
                >
                  {t.title}
                </div>
              ) : null}
              <div
                className={cn(
                  "text-xs",
                  t.variant === "error"
                    ? "text-red-400"
                    : tokens.colors.text.tertiary,
                )}
              >
                {t.message}
              </div>
            </div>
            <button
              type="button"
              className={cn(
                "text-xs",
                tokens.colors.text.muted,
                "hover:text-neutral-200",
              )}
              onClick={() => dismiss(t.id)}
              aria-label="Dismiss"
            >
              ×
            </button>
          </div>
        </div>
      ))}
    </div>
  );
}
