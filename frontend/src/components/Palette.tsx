import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { useNavigate, useSearchParams } from "react-router";
import { useActions } from "../lib/actions";
import { useModel } from "../lib/model";
import type { Issue } from "../lib/types";
import { useNotify } from "../lib/ui";
import { COLUMN_NAMES } from "../lib/voice";
import { Agent, useOpenIssue } from "./bits";
import { useIdeaComposer, useTaskComposer } from "./IdeaComposer";

const PaletteContext = createContext<() => void>(() => {});

/** Ouvre la palette de commandes, depuis n'importe où. */
export const usePalette = () => useContext(PaletteContext);

/** « ⌘ » sur Mac, « Ctrl » ailleurs : pour écrire le raccourci tel que la personne le tapera. */
export const MOD_KEY = typeof navigator !== "undefined" && /Mac|iPhone|iPad/.test(navigator.platform) ? "⌘" : "Ctrl";

const SCREENS: [string, string][] = [
  ["/", "Aujourd'hui"],
  ["/tableau", "Tableau"],
  ["/equipe", "Équipe"],
  ["/echeances", "Échéances"],
  ["/projet", "Projet"],
  ["/ia", "Transparence IA"],
  ["/point", "Point hebdo"],
  ["/guide", "Guide : mode d'emploi"],
];

const MAX_TASKS = 8;

/** Minuscules et sans accents : « echeance » trouve « Échéance ». */
const fold = (text: string) =>
  text
    .normalize("NFD")
    .replace(/\p{Diacritic}/gu, "")
    .toLowerCase();

function isTyping(target: EventTarget | null): boolean {
  const el = target as HTMLElement | null;
  return !!el && (/^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName) || el.isContentEditable);
}

interface Item {
  key: string;
  group: string;
  label: ReactNode;
  run: () => void;
  /** Présent pour une tâche : permet « je prends » depuis la palette. */
  iid?: number;
}

/** Tâches qui correspondent à la recherche : par numéro (« 12 », « #12 ») ou par mots du titre. */
function searchIssues(issues: Issue[], query: string): Issue[] {
  const q = query.trim();
  const number = /^#?(\d+)$/.exec(q)?.[1];
  const rank = (issue: Issue) => (issue.column === "done" ? 1 : 0);
  const recent = (a: Issue, b: Issue) => rank(a) - rank(b) || Date.parse(b.updated_at) - Date.parse(a.updated_at);

  if (number) {
    return issues
      .filter((issue) => String(issue.iid).startsWith(number))
      .sort((a, b) => Number(String(b.iid) === number) - Number(String(a.iid) === number) || a.iid - b.iid);
  }
  const words = fold(q).split(/\s+/).filter(Boolean);
  return issues
    .filter((issue) => {
      const haystack = fold(`${issue.title} ${issue.domains.join(" ")}`);
      return words.every((word) => haystack.includes(word));
    })
    .sort(recent);
}

function Dialog({ onClose }: { onClose: () => void }) {
  const m = useModel();
  const actions = useActions();
  const navigate = useNavigate();
  const openIssue = useOpenIssue();
  const compose = useIdeaComposer();
  const composeTask = useTaskComposer();
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  const input = useRef<HTMLInputElement>(null);
  const list = useRef<HTMLDivElement>(null);

  const items = useMemo<Item[]>(() => {
    const q = fold(query.trim());
    const matches = (label: string) => q === "" || fold(label).includes(q);
    const go = (path: string) => () => navigate(path);
    const out: Item[] = [];

    const commands: [string, string, () => void][] = [
      ["idee", "Noter une idée", compose],
      ["tache", "Créer une tâche", composeTask],
      ["mes", "Voir mes tâches", go(`/tableau?qui=${encodeURIComponent(m.me.username)}`)],
    ];
    for (const [key, label, run] of commands) if (matches(label)) out.push({ key, group: "Actions", label, run });
    for (const [path, label] of SCREENS) if (matches(label)) out.push({ key: path, group: "Écrans", label, run: go(path) });

    const found =
      q === ""
        ? m.snap.issues.filter((issue) => issue.column !== "done" && issue.assignees.includes(m.me.username))
        : searchIssues(m.snap.issues, query);
    for (const issue of found.slice(0, MAX_TASKS)) {
      out.push({
        key: `t${issue.iid}`,
        group: q === "" ? "Tes tâches" : "Tâches",
        iid: issue.iid,
        run: () => openIssue(issue.iid),
        label: (
          <span className="flex min-w-0 flex-1 items-center gap-3">
            <span className="ref">#{issue.iid}</span>
            <span className="ellipsis flex-1">{issue.title}</span>
            <span className="hidden text-[12.5px] text-muted sm:inline">{COLUMN_NAMES[issue.column]}</span>
            <span className="flex -space-x-1.5">
              {issue.assignees.map((username) => (
                <Agent key={username} username={username} size={20} />
              ))}
            </span>
          </span>
        ),
      });
    }
    return out;
    // Recalculé seulement quand la recherche ou les données changent : les fonctions de navigation font toujours
    // la même chose d'un rendu à l'autre.
  }, [query, m.snap.issues, m.me.username]);

  const current = Math.min(active, Math.max(0, items.length - 1));

  useEffect(() => {
    input.current?.focus();
  }, []);

  useEffect(() => {
    list.current?.querySelector('[aria-selected="true"]')?.scrollIntoView({ block: "nearest" });
  }, [current, items.length]);

  useEffect(() => {
    // En phase de capture, pour que « Échap » ferme la palette sans fermer aussi le détail ouvert derrière.
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        event.stopPropagation();
        onClose();
      } else if (event.key === "ArrowDown" || event.key === "ArrowUp") {
        event.preventDefault();
        if (items.length === 0) return;
        const step = event.key === "ArrowDown" ? 1 : -1;
        setActive((current + step + items.length) % items.length);
      } else if (event.key === "Enter") {
        event.preventDefault();
        const item = items[current];
        if (!item) return;
        onClose();
        if ((event.ctrlKey || event.metaKey) && item.iid !== undefined) void actions.take(item.iid);
        else item.run();
      }
    };
    window.addEventListener("keydown", onKey, true);
    return () => window.removeEventListener("keydown", onKey, true);
  }, [items, current, onClose, actions]);

  let lastGroup = "";
  return (
    <div className="fixed inset-0 z-50 grid items-start justify-items-center p-4 pt-[10vh]">
      <div className="backdrop" onClick={onClose} />
      <div role="dialog" aria-modal="true" aria-label="Palette de commandes" className="tile relative z-[51] w-full max-w-[620px] p-3 shadow-[0_30px_80px_-20px_rgba(0,0,0,0.7)]">
        <input
          ref={input}
          value={query}
          onChange={(event) => {
            setQuery(event.target.value);
            setActive(0);
          }}
          role="combobox"
          aria-expanded="true"
          aria-controls="palette-list"
          aria-activedescendant={items[current] ? `palette-${items[current].key}` : undefined}
          aria-label="Chercher une tâche, un écran ou une action"
          placeholder="Une tâche (numéro ou titre), un écran, une action…"
          autoComplete="off"
          spellCheck={false}
          className="block w-full rounded-xl border-0 bg-tile2 px-4 py-3 text-[16px] text-fg outline-none placeholder:text-faint focus:bg-tile3"
        />

        <div ref={list} id="palette-list" role="listbox" aria-label="Résultats" className="mt-2 max-h-[52vh] overflow-y-auto">
          {items.length === 0 && <p className="px-3 py-4 text-[13.5px] text-muted">Rien ne correspond à « {query.trim()} ».</p>}
          {items.map((item, index) => {
            const header = item.group !== lastGroup ? item.group : null;
            lastGroup = item.group;
            return (
              <div key={item.key}>
                {header && <div className="px-3 pt-3 pb-1 text-[12px] font-medium text-faint">{header}</div>}
                <div
                  id={`palette-${item.key}`}
                  role="option"
                  aria-selected={index === current}
                  className="pal-item"
                  onPointerMove={() => setActive(index)}
                  onClick={() => {
                    onClose();
                    item.run();
                  }}
                >
                  {item.label}
                </div>
              </div>
            );
          })}
        </div>

        <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 border-t border-line px-3 pt-3 pb-1 text-[12px] text-faint">
          <span>
            <kbd>↑</kbd> <kbd>↓</kbd> choisir
          </span>
          <span>
            <kbd>Entrée</kbd> ouvrir
          </span>
          {actions.canWrite && (
            <span>
              <kbd>{MOD_KEY}</kbd> <kbd>Entrée</kbd> je prends la tâche
            </span>
          )}
          <span className="ml-auto">
            <kbd>Échap</kbd> fermer
          </span>
        </div>
      </div>
    </div>
  );
}

/**
 * Raccourcis globaux : Ctrl/⌘ K ouvre la palette ; P prend la tâche sélectionnée (celle dont le détail est
 * ouvert, sinon la fiche qui a le focus clavier).
 */
export function PaletteProvider({ children }: { children: ReactNode }) {
  const m = useModel();
  const actions = useActions();
  const notify = useNotify();
  const [params] = useSearchParams();
  const [open, setOpen] = useState(false);
  const before = useRef<HTMLElement | null>(null);

  const show = useCallback(() => {
    before.current = document.activeElement as HTMLElement | null;
    setOpen(true);
  }, []);
  const close = useCallback(() => {
    setOpen(false);
    // Le focus revient où il était, sauf si l'action choisie l'a déjà déplacé (saisie d'idée, détail).
    requestAnimationFrame(() => {
      if (document.activeElement === document.body) before.current?.focus?.();
    });
  }, []);

  const selected = (): number | null => {
    const raw = params.get("t");
    if (raw !== null && /^\d+$/.test(raw)) return Number(raw);
    const card = (document.activeElement as HTMLElement | null)?.closest<HTMLElement>("[data-iid]");
    return card ? Number(card.dataset.iid) : null;
  };

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && !event.altKey && !event.shiftKey && event.key.toLowerCase() === "k") {
        event.preventDefault();
        if (open) close();
        else show();
        return;
      }
      if (open || event.ctrlKey || event.metaKey || event.altKey || isTyping(event.target)) return;
      if (event.key.toLowerCase() !== "p") return;
      const iid = selected();
      const issue = iid === null ? undefined : m.issue(iid);
      if (!issue) return;
      event.preventDefault();
      if (issue.column === "done") notify(`#${issue.iid} est terminée.`, "info");
      else if (issue.assignees.includes(m.me.username) && issue.column === "doing") notify(`Tu es déjà sur #${issue.iid}.`, "info");
      else void actions.take(issue.iid);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  return (
    <PaletteContext.Provider value={show}>
      {children}
      {open && <Dialog onClose={close} />}
    </PaletteContext.Provider>
  );
}
