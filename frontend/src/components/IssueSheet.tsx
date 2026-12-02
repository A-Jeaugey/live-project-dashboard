import { lazy, Suspense, useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router";
import { useActions } from "../lib/actions";
import { useIssueDetail } from "../lib/api";
import { ago, countdown, duration, list, slug } from "../lib/format";
import { useModel } from "../lib/model";
import type { ColumnKey, Issue } from "../lib/types";
import { COLUMN_NAMES, FLAG_TEXT } from "../lib/voice";
import { Agent, Bar, Domain, OutLink, Pill } from "./bits";
import { MOD_KEY } from "./Palette";
import { ColumnGlyph } from "./cards";

const COLUMN_COLOR: Record<ColumnKey, string> = {
  idea: "var(--muted)",
  todo: "var(--muted)",
  doing: "var(--blue)",
  done: "var(--green)",
};

// Le rendu Markdown est lourd : il n'est chargé qu'à l'ouverture d'une tâche.
const LazyMd = lazy(() => import("./Md"));

function Md({ children }: { children: string }) {
  return (
    <Suspense fallback={<p className="text-faint">Lecture…</p>}>
      <LazyMd>{children}</LazyMd>
    </Suspense>
  );
}

function BranchName({ name }: { name: string }) {
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(name);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      // presse-papiers refusé : le nom reste sélectionnable à la main
    }
  };
  return (
    <button
      type="button"
      onClick={() => void copy()}
      className="flex w-full items-center gap-3 rounded-xl border-0 bg-tile2 px-3 py-2.5 text-left hover:bg-tile3"
      title="Copier le nom de branche"
    >
      <code className="mono min-w-0 flex-1 break-all text-fg">{name}</code>
      <span className="flex-none text-[12.5px] text-muted">{copied ? "Copié ✓" : "Copier"}</span>
    </button>
  );
}

const ORDER: ColumnKey[] = ["idea", "todo", "doing", "done"];

/** Ce qu'on peut faire sur la tâche : la prendre, la rendre, la déplacer, l'attribuer. */
function IssueActions({ iid }: { iid: number }) {
  const m = useModel();
  const actions = useActions();
  const issue = m.issue(iid);
  if (!issue) return null;
  if (!actions.canWrite) {
    return <p className="rounded-2xl bg-tile2/60 px-4 py-3 text-[13px] text-muted">{actions.readOnlyReason}</p>;
  }

  const busy = actions.busy.has(iid);
  const mine = issue.assignees.includes(m.me.username);
  const others = issue.assignees.filter((u) => u !== m.me.username);

  // Une tâche peut être à plusieurs : on la rejoint, on ne la prend à personne.
  let primary: { label: string; run: () => void };
  if (issue.column === "done") primary = { label: "Rouvrir dans « À faire »", run: () => void actions.move(iid, "todo") };
  else if (mine) primary = { label: others.length > 0 ? "Me retirer" : "Rendre la tâche", run: () => void actions.leave(iid) };
  else if (others.length > 0) primary = { label: "Je m'y mets aussi", run: () => void actions.take(iid) };
  else primary = { label: "Je prends", run: () => void actions.take(iid) };

  return (
    <section className="space-y-3">
      <div className="flex flex-wrap gap-2">
        <button type="button" className="btn" disabled={busy} onClick={primary.run}>
          {primary.label}
        </button>
        {issue.column !== "done" && (
          <button type="button" className="btn btn-ghost" disabled={busy} onClick={() => void actions.move(iid, "done")}>
            Marquer fait
          </button>
        )}
      </div>

      <div role="group" aria-label="Changer de colonne" className="seg w-full">
        {ORDER.map((column) => (
          <a
            key={column}
            href={`#${column}`}
            aria-current={issue.column === column ? "page" : undefined}
            className="flex-1 justify-center"
            onClick={(event) => {
              event.preventDefault();
              if (!busy && issue.column !== column) void actions.move(iid, column);
            }}
          >
            {COLUMN_NAMES[column]}
          </a>
        ))}
      </div>

      {issue.column !== "done" && (
        <div role="group" aria-label="Qui est dessus" className="flex flex-wrap items-center gap-2">
          <span className="text-[13px] text-muted">Qui est dessus</span>
          {m.snap.members.map((member) => {
            const on = issue.assignees.includes(member.username);
            return (
              <button
                key={member.username}
                type="button"
                className="who"
                title={on ? `Retirer ${member.first_name}` : `Ajouter ${member.first_name}`}
                aria-label={on ? `Retirer ${member.first_name}` : `Ajouter ${member.first_name}`}
                aria-pressed={on}
                disabled={busy}
                onClick={() =>
                  void (on ? actions.leave(iid, member.username) : actions.move(iid, "doing", { assignee: member.username, quiet: true }))
                }
              >
                <Agent username={member.username} size={26} />
              </button>
            );
          })}
          <span className="text-[12px] text-faint">plusieurs possibles</span>
        </div>
      )}
    </section>
  );
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex items-center gap-4 py-2.5">
      <dt className="w-[104px] flex-none text-[13px] text-muted">{label}</dt>
      <dd className="m-0 flex min-w-0 flex-wrap items-center gap-2.5">{children}</dd>
    </div>
  );
}

const MAX_COMMENT = 5000;

/** Écrire un commentaire sans quitter le tableau de bord. `Ctrl`/`⌘` + `Entrée` envoie. */
function CommentBox({ iid }: { iid: number }) {
  const actions = useActions();
  const [text, setText] = useState("");
  const [error, setError] = useState<string | null>(null);
  const sending = actions.busy.has(iid);
  const field = `commentaire-${iid}`;

  if (!actions.canWrite) {
    return <p className="mt-4 text-[12.5px] text-faint">{actions.readOnlyReason}</p>;
  }

  const send = async () => {
    const cleaned = text.trim();
    if (!cleaned || sending) return;
    if (cleaned.length > MAX_COMMENT) {
      setError(`${MAX_COMMENT} caractères au plus.`);
      return;
    }
    const failure = await actions.comment(iid, cleaned);
    setError(failure);
    if (!failure) setText("");
  };

  return (
    <form
      className="mt-4"
      onSubmit={(event) => {
        event.preventDefault();
        void send();
      }}
    >
      <label htmlFor={field} className="sr-only">
        Ton commentaire
      </label>
      <textarea
        id={field}
        value={text}
        rows={3}
        disabled={sending}
        placeholder="Écrire un commentaire…"
        aria-describedby={`${field}-aide`}
        onChange={(event) => {
          setText(event.target.value);
          setError(null);
        }}
        onKeyDown={(event) => {
          if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
            event.preventDefault();
            void send();
          } else if (event.key === "Escape" && text.trim()) {
            // Ne pas fermer le détail et perdre ce qui est écrit : Échap quitte seulement le champ.
            event.stopPropagation();
            event.currentTarget.blur();
          }
        }}
        className="block w-full resize-y rounded-xl border-0 bg-tile2 px-3.5 py-2.5 text-[14px] text-fg outline-none placeholder:text-faint focus:bg-tile3 disabled:opacity-60"
      />
      <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-2">
        <p id={`${field}-aide`} role={error ? "alert" : undefined} className={`min-w-0 flex-1 text-[12.5px] ${error ? "text-red" : "text-faint"}`}>
          {error ?? (
            <>
              Markdown accepté · <kbd>{MOD_KEY}</kbd> <kbd>Entrée</kbd> pour envoyer
            </>
          )}
        </p>
        <button type="submit" className="btn h-9" disabled={!text.trim() || sending}>
          {sending ? "Envoi…" : "Commenter"}
        </button>
      </div>
    </form>
  );
}

/** Valeur de la liste « Échéance » pour un jalon de GitLab qui ne correspond à aucune échéance du calendrier. */
const OTHER_MILESTONE = "__autre__";

/** Domaine et échéance d'une tâche : deux listes qui écrivent dans GitLab dès qu'on choisit. */
function IssueMeta({ issue }: { issue: Issue }) {
  const m = useModel();
  const actions = useActions();
  const deadline = m.deadline(issue.milestone?.deadline_key);
  const busy = actions.busy.has(issue.iid);

  if (!actions.canWrite) {
    return (
      <>
        <Field label="Domaine">
          {issue.domains.length > 0 ? issue.domains.map((d) => <Domain key={d} name={d} />) : <span className="text-muted">Aucun</span>}
        </Field>
        <Field label="Échéance">
          {deadline ? (
            <>
              {deadline.title}
              <span className="mono text-faint">{countdown(deadline)}</span>
            </>
          ) : issue.milestone ? (
            issue.milestone.title
          ) : (
            <span className="text-muted">Aucune</span>
          )}
        </Field>
      </>
    );
  }

  // Seules les échéances dont le jalon existe dans GitLab peuvent être choisies.
  const choices = m.snap.deadlines.filter((d) => d.milestone !== null);
  const current = issue.milestone ? (issue.milestone.deadline_key ?? OTHER_MILESTONE) : "";

  return (
    <>
      <Field label="Domaine">
        {issue.domains[0] && <i className="dot" aria-hidden="true" style={{ background: m.domainColor(issue.domains[0]) }} />}
        <select
          className="select bg-tile3 text-fg"
          aria-label="Domaine"
          value={issue.domains[0] ?? ""}
          disabled={busy}
          onChange={(event) => void actions.edit(issue.iid, { domain: event.target.value || null })}
        >
          <option value="">Aucun</option>
          {m.snap.domains.map((d) => (
            <option key={d.name} value={d.name}>
              {d.name}
            </option>
          ))}
        </select>
        {issue.domains.length > 1 && <span className="text-[12.5px] text-faint">et {issue.domains.slice(1).join(", ")}</span>}
      </Field>
      <Field label="Échéance">
        <select
          className="select max-w-full bg-tile3 text-fg"
          aria-label="Échéance"
          value={current}
          disabled={busy}
          onChange={(event) => void actions.edit(issue.iid, { deadline: event.target.value || null })}
        >
          <option value="">Aucune</option>
          {current === OTHER_MILESTONE && (
            <option value={OTHER_MILESTONE} disabled>
              {issue.milestone?.title}
            </option>
          )}
          {choices.map((d) => (
            <option key={d.key} value={d.key}>
              {d.title}
            </option>
          ))}
        </select>
        {deadline && <span className="mono text-faint">{countdown(deadline)}</span>}
      </Field>
    </>
  );
}

/** Détail d'une tâche, ouvert par le paramètre d'URL `t` depuis n'importe quel écran. */
export function IssueSheet() {
  const [params, setParams] = useSearchParams();
  const raw = params.get("t");
  const iid = raw !== null && /^\d+$/.test(raw) ? Number(raw) : null;

  const m = useModel();
  const detail = useIssueDetail(iid);
  const panel = useRef<HTMLElement>(null);
  const close = useRef(() => {});
  close.current = () =>
    setParams(
      (current) => {
        const next = new URLSearchParams(current);
        next.delete("t");
        return next;
      },
      { preventScrollReset: true },
    );

  useEffect(() => {
    if (iid === null) return;
    const previous = document.activeElement as HTMLElement | null;
    panel.current?.focus();
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") close.current();
    };
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("keydown", onKey);
      previous?.focus?.();
    };
  }, [iid]);

  if (iid === null) return null;

  const issue = detail.data ?? m.issue(iid);
  const mrs = issue ? issue.merge_requests.flatMap((id) => m.mr(id) ?? []) : [];

  return (
    <>
      <div className="backdrop" onClick={() => close.current()} />
      <aside ref={panel} tabIndex={-1} role="dialog" aria-modal="true" aria-label={issue ? issue.title : `Tâche ${iid}`} className="drawer outline-none">
        <div className="sticky top-0 z-10 flex items-center gap-3 bg-tile px-6 pt-5 pb-3">
          {issue && (
            <Pill color={COLUMN_COLOR[issue.column]}>
              <ColumnGlyph column={issue.column} size={10} />
              {COLUMN_NAMES[issue.column]}
            </Pill>
          )}
          <span className="mono text-faint">#{iid}</span>
          <span className="flex-1" />
          {issue && (
            <a href={issue.web_url} target="_blank" rel="noreferrer" className="chip">
              GitLab ↗
            </a>
          )}
          <button type="button" className="chip" onClick={() => close.current()} aria-label="Fermer">
            ✕
          </button>
        </div>

        {!issue ? (
          <p className="px-6 py-8 text-muted">
            {detail.isError ? "Cette tâche n'existe pas, ou n'existe plus, dans GitLab." : "Lecture de la tâche…"}
          </p>
        ) : (
          <div className="space-y-7 px-6 pt-2 pb-10">
            <div>
              <h2 className="title text-[26px]">{issue.title}</h2>
              {(issue.flags.length > 0 || issue.stale_days !== null) && (
                <div className="mt-3 flex flex-wrap gap-1.5">
                  {issue.flags.map((flag) => (
                    <Pill key={flag} color="var(--amber)">
                      {FLAG_TEXT[flag]}
                    </Pill>
                  ))}
                  {issue.stale_days !== null && <Pill color="var(--amber)">{issue.stale_days} jours sans activité</Pill>}
                </div>
              )}
            </div>

            <IssueActions iid={issue.iid} />

            <dl className="rounded-2xl bg-tile2/60 px-4 py-1.5">
              <Field label={issue.assignees.length > 1 ? "Responsables" : "Responsable"}>
                {issue.assignees.length > 0 ? (
                  issue.assignees.map((username) => (
                    <span key={username} className="flex items-center gap-2">
                      <Agent username={username} size={24} />
                      {m.first(username)}
                    </span>
                  ))
                ) : (
                  <span className="text-muted">Personne pour l'instant</span>
                )}
              </Field>
              <IssueMeta issue={issue} />
              {issue.tasks && issue.tasks.total > 0 && (
                <Field label="Cases">
                  <span className="w-36">
                    <Bar done={issue.tasks.done} total={issue.tasks.total} />
                  </span>
                  <span className="mono text-muted">
                    {issue.tasks.done}/{issue.tasks.total}
                  </span>
                </Field>
              )}
            </dl>

            {issue.column !== "done" && (
              <section>
                <h3 className="mb-2 text-[13px] font-medium text-muted">Nom de branche</h3>
                <BranchName name={`feat/${issue.iid}-${slug(issue.title)}`} />
              </section>
            )}

            {mrs.length > 0 && (
              <section>
                <h3 className="mb-2 text-[13px] font-medium text-muted">Merge requests</h3>
                <ul className="rows top">
                  {mrs.map((mr) => (
                    <li key={mr.iid}>
                      <div className="min-w-0 flex-1">
                        <OutLink href={mr.web_url} refText={`!${mr.iid}`}>
                          {mr.title}
                        </OutLink>
                        <div className={`mt-0.5 text-[12.5px] ${mr.overdue ? "text-red" : "text-muted"}`}>
                          {mr.draft
                            ? "Brouillon"
                            : mr.waiting_review
                              ? `Relecture attendue depuis ${duration(mr.waiting_hours ?? 0)}${mr.reviewers.length ? ` · ${list(mr.reviewers.map(m.first))}` : ""}`
                              : `Approuvée par ${list(mr.approved_by.map(m.first))}`}
                        </div>
                      </div>
                    </li>
                  ))}
                </ul>
              </section>
            )}

            <section>
              <h3 className="mb-2 text-[13px] font-medium text-muted">Description</h3>
              {detail.data ? (
                detail.data.description.trim() ? (
                  <Md>{detail.data.description}</Md>
                ) : (
                  <p className="text-faint">Pas de description.</p>
                )
              ) : (
                <p className="text-faint">{detail.isError ? "Description indisponible pour l'instant." : "Lecture…"}</p>
              )}
            </section>

            {detail.data && (
              <section>
                <h3 className="mb-3 text-[13px] font-medium text-muted">
                  {detail.data.notes.length === 0 ? "Aucun commentaire" : `Commentaires · ${detail.data.notes.length}`}
                </h3>
                <ul className="m-0 list-none space-y-3 p-0">
                  {detail.data.notes.map((note) => (
                    <li key={note.id} className="flex gap-3">
                      <Agent username={note.author} size={28} />
                      <div className="min-w-0 flex-1 rounded-2xl rounded-tl-md bg-tile2 px-3.5 py-2.5">
                        <div className="text-[13px]">
                          <span className="font-semibold">{m.member(note.author)?.first_name ?? note.author_name}</span>
                          <span className="ml-2 text-faint">{ago(note.created_at, m.now)}</span>
                          {note.via_dashboard && <span className="ml-2 text-faint">· depuis le tableau de bord</span>}
                        </div>
                        <Md>{note.body}</Md>
                      </div>
                    </li>
                  ))}
                </ul>
                <CommentBox key={issue.iid} iid={issue.iid} />
              </section>
            )}
          </div>
        )}
      </aside>
    </>
  );
}
