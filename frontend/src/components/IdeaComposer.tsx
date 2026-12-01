import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { useActions } from "../lib/actions";
import { countdown } from "../lib/format";
import { useModel } from "../lib/model";
import { COLUMN_NAMES } from "../lib/voice";
import { Domain } from "./bits";

/**
 * « idea » : une ligne, tout de suite, à trier plus tard. « task » : une tâche décidée, qui arrive dans
 * « À faire » avec son domaine, son échéance et son critère de fin.
 */
type Mode = "idea" | "task";

const ComposerContext = createContext<{ idea: () => void; task: () => void }>({ idea: () => {}, task: () => {} });

/** Ouvre la saisie rapide d'une idée, depuis n'importe où. */
export const useIdeaComposer = () => useContext(ComposerContext).idea;

/** Ouvre la création d'une tâche complète, depuis n'importe où. */
export const useTaskComposer = () => useContext(ComposerContext).task;

function isTyping(target: EventTarget | null): boolean {
  const el = target as HTMLElement | null;
  return !!el && (/^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName) || el.isContentEditable);
}

const FIELD = "block w-full rounded-xl border-0 bg-tile2 px-4 text-fg outline-none placeholder:text-faint focus:bg-tile3";

function Composer({ initial, onClose }: { initial: Mode; onClose: () => void }) {
  const { snap } = useModel();
  const { createIdea, createTask } = useActions();
  const [mode, setMode] = useState<Mode>(initial);
  const [text, setText] = useState("");
  const [domain, setDomain] = useState<string | null>(null);
  const [deadline, setDeadline] = useState<string | null>(null);
  const [doneWhen, setDoneWhen] = useState("");
  const [sending, setSending] = useState(false);
  const input = useRef<HTMLInputElement>(null);

  // Une tâche se rattache à une échéance à venir dont le jalon existe dans GitLab.
  const deadlines = snap.deadlines.filter((d) => !d.past && d.milestone !== null);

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
    const result =
      mode === "idea"
        ? await createIdea({ text: text.trim(), domain })
        : await createTask({ text: text.trim(), domain, column: "todo", deadline, done_when: doneWhen.trim() || null });
    setSending(false);
    if (result) onClose();
  };

  const task = mode === "task";

  return (
    <div className="fixed inset-0 z-50 grid items-start justify-items-center overflow-y-auto p-4 pt-[10vh]">
      <div className="backdrop" onClick={onClose} />
      <form
        aria-label={task ? "Nouvelle tâche" : "Nouvelle idée"}
        className="tile relative z-[51] w-full max-w-[580px] p-5 shadow-[0_30px_80px_-20px_rgba(0,0,0,0.7)]"
        onSubmit={(event) => {
          event.preventDefault();
          void submit();
        }}
      >
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div role="group" aria-label="Ce que tu notes" className="inline-flex gap-0.5 rounded-full bg-tile2 p-1">
            {(
              [
                ["idea", "Idée"],
                ["task", "Tâche"],
              ] as const
            ).map(([key, label]) => (
              <button
                key={key}
                type="button"
                aria-pressed={mode === key}
                onClick={() => {
                  setMode(key);
                  input.current?.focus();
                }}
                className="h-8 rounded-full border-0 bg-transparent px-4 text-[13px] font-medium text-muted hover:text-fg aria-pressed:bg-fg aria-pressed:text-[#141517]"
              >
                {label}
              </button>
            ))}
          </div>
          <span className="text-[12.5px] text-faint">
            {task ? `Décidée : elle arrive dans « ${COLUMN_NAMES.todo} »` : `Pas encore décidée : elle arrive dans « ${COLUMN_NAMES.idea} »`}
          </span>
        </div>

        <label htmlFor="composer-title" className="sr-only">
          {task ? "Titre de la tâche" : "L'idée, en une phrase"}
        </label>
        <input
          id="composer-title"
          ref={input}
          value={text}
          maxLength={255}
          onChange={(event) => setText(event.target.value)}
          placeholder={task ? "Collisions avec les murs et le sol…" : "Un prof qui éteint les lumières derrière toi…"}
          autoComplete="off"
          className={`${FIELD} mt-4 py-3 text-[16px]`}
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

        {task && (
          <>
            <div className="mt-5 text-[13px] font-medium text-muted" id="composer-deadline">
              Pour quelle échéance ?
            </div>
            <div className="mt-2 flex flex-wrap gap-1.5" role="group" aria-labelledby="composer-deadline">
              {deadlines.length === 0 && <span className="text-[13px] text-faint">Aucune échéance à venir n'a de jalon dans GitLab.</span>}
              {deadlines.map((d) => (
                <button
                  key={d.key}
                  type="button"
                  className="chip"
                  aria-pressed={deadline === d.key}
                  title={d.title}
                  onClick={() => setDeadline((current) => (current === d.key ? null : d.key))}
                >
                  {d.short_title}
                  <span className="mono opacity-70">{countdown(d)}</span>
                </button>
              ))}
            </div>

            <label htmlFor="composer-done" className="mt-5 block text-[13px] font-medium text-muted">
              Fini quand…
            </label>
            <input
              id="composer-done"
              value={doneWhen}
              maxLength={300}
              onChange={(event) => setDoneWhen(event.target.value)}
              placeholder="on ne traverse plus ni les murs ni le sol"
              autoComplete="off"
              className={`${FIELD} mt-2 py-2.5 text-[14.5px]`}
            />
          </>
        )}

        <div className="mt-5 flex flex-wrap items-center gap-3">
          <span className="text-[12.5px] text-faint">
            {task ? "Entrée pour créer" : "Entrée pour ajouter"} · « #son » à la fin du titre marche aussi · <kbd>Échap</kbd> pour fermer
          </span>
          <button type="submit" className="btn ml-auto" disabled={!text.trim() || sending}>
            {sending ? "Envoi…" : task ? "Créer la tâche" : "Noter l'idée"}
          </button>
        </div>
      </form>
    </div>
  );
}

export function IdeaComposerProvider({ children }: { children: ReactNode }) {
  const [open, setOpen] = useState<Mode | null>(null);
  const isOpen = useRef(false);
  isOpen.current = open !== null;

  const idea = useCallback(() => setOpen("idea"), []);
  const task = useCallback(() => setOpen("task"), []);
  const close = useCallback(() => setOpen(null), []);
  const openers = useMemo(() => ({ idea, task }), [idea, task]);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (isOpen.current || event.metaKey || event.ctrlKey || event.altKey || isTyping(event.target)) return;
      const key = event.key.toLowerCase();
      if (key !== "i" && key !== "t") return;
      event.preventDefault();
      setOpen(key === "i" ? "idea" : "task");
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  return (
    <ComposerContext.Provider value={openers}>
      {children}
      {open && <Composer initial={open} onClose={close} />}
    </ComposerContext.Provider>
  );
}
