import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { useActions } from "../lib/actions";
import { useModel } from "../lib/model";
import { Domain } from "./bits";

const ComposerContext = createContext<() => void>(() => {});

/** Ouvre la saisie rapide d'une idée, depuis n'importe où. */
export const useIdeaComposer = () => useContext(ComposerContext);

function isTyping(target: EventTarget | null): boolean {
  const el = target as HTMLElement | null;
  return !!el && (/^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName) || el.isContentEditable);
}

function Composer({ onClose }: { onClose: () => void }) {
  const { snap } = useModel();
  const { createIdea } = useActions();
  const [text, setText] = useState("");
  const [domain, setDomain] = useState<string | null>(null);
  const [sending, setSending] = useState(false);
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => {
    input.current?.focus();
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  const submit = async () => {
    if (!text.trim() || sending) return;
    setSending(true);
    const result = await createIdea({ text: text.trim(), domain });
    setSending(false);
    if (result) onClose();
  };

  return (
    <div className="fixed inset-0 z-50 grid items-start justify-items-center p-4 pt-[12vh]">
      <div className="backdrop" onClick={onClose} />
      <form
        className="tile relative z-[51] w-full max-w-[560px] p-5 shadow-[0_30px_80px_-20px_rgba(0,0,0,0.7)]"
        onSubmit={(event) => {
          event.preventDefault();
          void submit();
        }}
      >
        <label htmlFor="idea" className="text-[13px] font-medium text-muted">
          Nouvelle idée
        </label>
        <input
          id="idea"
          ref={input}
          value={text}
          maxLength={255}
          onChange={(event) => setText(event.target.value)}
          placeholder="Un prof qui éteint les lumières derrière toi…"
          autoComplete="off"
          className="mt-2 block w-full rounded-xl border-0 bg-tile2 px-4 py-3 text-[16px] text-fg outline-none placeholder:text-faint focus:bg-tile3"
        />
        <div className="mt-4 flex flex-wrap gap-1.5" role="group" aria-label="Domaine">
          {snap.domains.map((d) => (
            <button
              key={d.name}
              type="button"
              className="chip"
              aria-pressed={domain === d.name}
              onClick={() => setDomain((current) => (current === d.name ? null : d.name))}
            >
              <Domain name={d.name} />
            </button>
          ))}
        </div>
        <div className="mt-5 flex flex-wrap items-center gap-3">
          <span className="text-[12.5px] text-faint">
            Entrée pour ajouter · « #son » à la fin marche aussi · <kbd>Échap</kbd> pour fermer
          </span>
          <button type="submit" className="btn ml-auto" disabled={!text.trim() || sending}>
            {sending ? "Envoi…" : "Noter l'idée"}
          </button>
        </div>
      </form>
    </div>
  );
}

export function IdeaComposerProvider({ children }: { children: ReactNode }) {
  const [open, setOpen] = useState(false);
  const show = useCallback(() => setOpen(true), []);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.metaKey || event.ctrlKey || event.altKey || isTyping(event.target)) return;
      if (event.key.toLowerCase() === "i") {
        event.preventDefault();
        setOpen(true);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  return (
    <ComposerContext.Provider value={show}>
      {children}
      {open && <Composer onClose={() => setOpen(false)} />}
    </ComposerContext.Provider>
  );
}
