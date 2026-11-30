import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";

/* ───────────── Messages courts (« toasts ») ───────────── */

export type Tone = "ok" | "error" | "info";

interface Toast {
  id: number;
  text: string;
  tone: Tone;
}

type Notify = (text: string, tone?: Tone) => void;

const NotifyContext = createContext<Notify>(() => {});

export const useNotify = () => useContext(NotifyContext);

/* ───────────── Confirmation ───────────── */

export interface ConfirmOptions {
  title: string;
  body?: ReactNode;
  confirm: string;
  cancel?: string;
  /** « danger » colore le bouton de confirmation en rouge. */
  tone?: "default" | "danger";
}

type Confirm = (options: ConfirmOptions) => Promise<boolean>;

const ConfirmContext = createContext<Confirm>(async () => false);

export const useConfirm = () => useContext(ConfirmContext);

const TONE_COLOR: Record<Tone, string> = {
  ok: "var(--green)",
  error: "var(--red)",
  info: "var(--lime)",
};

function ConfirmDialog({ options, onClose }: { options: ConfirmOptions; onClose: (ok: boolean) => void }) {
  const confirmButton = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    confirmButton.current?.focus();
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.stopPropagation();
        onClose(false);
      }
    };
    window.addEventListener("keydown", onKey, true);
    return () => window.removeEventListener("keydown", onKey, true);
  }, [onClose]);

  return (
    <div className="fixed inset-0 z-[60] grid place-items-center p-4">
      <div className="backdrop" onClick={() => onClose(false)} />
      <div role="alertdialog" aria-modal="true" aria-labelledby="confirm-title" className="tile relative z-[61] w-full max-w-[440px] p-6 shadow-[0_30px_80px_-20px_rgba(0,0,0,0.7)]">
        <h2 id="confirm-title" className="title text-[20px]">
          {options.title}
        </h2>
        {options.body && <div className="mt-3 text-[14px] text-muted">{options.body}</div>}
        <div className="mt-6 flex flex-wrap justify-end gap-2">
          <button type="button" className="btn btn-ghost" onClick={() => onClose(false)}>
            {options.cancel ?? "Annuler"}
          </button>
          <button
            ref={confirmButton}
            type="button"
            className="btn"
            style={options.tone === "danger" ? { background: "var(--red)", color: "#141517" } : undefined}
            onClick={() => onClose(true)}
          >
            {options.confirm}
          </button>
        </div>
      </div>
    </div>
  );
}

export function UiProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const [pending, setPending] = useState<{ options: ConfirmOptions; resolve: (ok: boolean) => void } | null>(null);
  const nextId = useRef(1);

  const notify = useCallback<Notify>((text, tone = "info") => {
    const id = nextId.current++;
    setToasts((current) => [...current.slice(-2), { id, text, tone }]);
    setTimeout(() => setToasts((current) => current.filter((t) => t.id !== id)), tone === "error" ? 7000 : 4000);
  }, []);

  const confirm = useCallback<Confirm>(
    (options) => new Promise<boolean>((resolve) => setPending({ options, resolve })),
    [],
  );

  const close = useCallback(
    (ok: boolean) => {
      pending?.resolve(ok);
      setPending(null);
    },
    [pending],
  );

  return (
    <NotifyContext.Provider value={notify}>
      <ConfirmContext.Provider value={confirm}>
        {children}
        <div role="status" aria-live="polite" data-toasts className="pointer-events-none fixed right-4 bottom-5 z-[70] flex w-[min(380px,calc(100vw-2rem))] flex-col gap-2 md:right-6">
          {toasts.map((toast) => (
            <div key={toast.id} className="note-in pointer-events-auto flex items-start gap-3 rounded-2xl bg-tile3 px-4 py-3 shadow-[0_20px_40px_-16px_rgba(0,0,0,0.6)]">
              <span className="dot mt-1.5" style={{ "--c": TONE_COLOR[toast.tone] } as React.CSSProperties} />
              <span className="text-[14px]">{toast.text}</span>
            </div>
          ))}
        </div>
        {pending && <ConfirmDialog options={pending.options} onClose={close} />}
      </ConfirmContext.Provider>
    </NotifyContext.Provider>
  );
}
