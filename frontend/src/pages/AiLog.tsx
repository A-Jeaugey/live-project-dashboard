import { useState } from "react";
import { Agent, PageHead, Pill, Tile } from "../components/bits";
import { useRegistry } from "../lib/actions";
import { BarList, Columns, type BarRow, type ColumnDatum } from "../components/charts";
import { HttpError, useAiLog } from "../lib/api";
import { ago, plural } from "../lib/format";
import { useModel } from "../lib/model";
import type { AiLog as AiLogData, AiSession } from "../lib/types";
import { AI_LEVELS as LEVELS } from "../lib/voice";

const sessionsUnit = (n: number) => `${n} ${plural(n, "session", "sessions")}`;

const DAY = 86_400_000;
const dayFmt = new Intl.DateTimeFormat("fr-FR", { timeZone: "UTC", day: "numeric", month: "long" });
const dayYearFmt = new Intl.DateTimeFormat("fr-FR", { timeZone: "UTC", day: "numeric", month: "short", year: "numeric" });
const monthFmt = new Intl.DateTimeFormat("fr-FR", { timeZone: "UTC", month: "short" });

/** Un jour « AAAA-MM-JJ » du registre, placé à minuit UTC pour compter en jours entiers. */
const dayOf = (date: string) => Date.parse(`${date}T00:00:00Z`);

/** Lundi de la semaine d'un jour (UTC). */
function mondayOf(day: number): number {
  const weekday = new Date(day).getUTCDay();
  return day - ((weekday + 6) % 7) * DAY;
}

/** Sessions par semaine, de la première session à aujourd'hui, semaines vides comprises. */
function weekly(sessions: AiSession[], now: number): ColumnDatum[] {
  if (sessions.length === 0) return [];
  const days = sessions.map((s) => dayOf(s.date)).filter((d) => !Number.isNaN(d));
  if (days.length === 0) return [];
  const first = mondayOf(Math.min(...days));
  const last = Math.max(mondayOf(Math.max(...days)), mondayOf(now - (now % DAY)));
  const counts = new Map<number, number>();
  for (const day of days) counts.set(mondayOf(day), (counts.get(mondayOf(day)) ?? 0) + 1);

  const out: ColumnDatum[] = [];
  let month = -1;
  for (let week = first; week <= last; week += 7 * DAY) {
    const current = new Date(week).getUTCMonth();
    out.push({
      key: String(week),
      value: counts.get(week) ?? 0,
      name: `Semaine du ${dayFmt.format(week)}`,
      tick: current !== month ? monthFmt.format(week) : "",
    });
    month = current;
  }
  return out;
}

function Format({ log }: { log: AiLogData }) {
  return (
    <div className="mt-4 space-y-3 text-[13.5px] text-muted">
      <p>
        Le registre est un tableau Markdown, une ligne par session de travail avec une IA, dans{" "}
        <span className="mono text-fg">{log.path}</span> du dépôt du jeu. Colonnes attendues, dans l'ordre :
      </p>
      <ol className="grid list-decimal gap-x-8 gap-y-1 pl-5 sm:grid-cols-2">
        {log.expected_columns.map((column) => (
          <li key={column}>{column}</li>
        ))}
      </ol>
      <p>
        Niveaux : <b className="text-fg">N1</b> conseil · <b className="text-fg">N2</b> co-écriture ·{" "}
        <b className="text-fg">N3</b> génération relue · <b className="text-fg">N4</b> génération d'asset.
      </p>
    </div>
  );
}

const MAX_STATEMENT = 600;
/** « À compléter », « à compléter par Arthur. » : une mention d'attente, sans rien d'autre autour. */
const PLACEHOLDER_ONLY = /^[àa] compl[ée]ter(\s+par\s+[^.]*)?\.?$/i;

/** Ce qui empêche d'envoyer le texte tel quel, ou null. Le serveur refait les mêmes contrôles. */
function statementProblem(text: string): string | null {
  const cleaned = text.trim();
  if (!cleaned) return "Écris ce que tu as relu, lancé ou modifié.";
  if (/[àa] compl[ée]ter/i.test(cleaned)) return "Remplace « à compléter » par ce que tu as vraiment vérifié.";
  if (cleaned.includes("|")) return "Pas de barre verticale « | » : elle casserait le tableau du registre.";
  if (cleaned.length > MAX_STATEMENT) return `${MAX_STATEMENT} caractères au plus : le détail va dans le journal.`;
  return null;
}

/** Une ligne du registre que la personne connectée doit encore compléter, avec son champ de saisie. */
function PendingRow({ session }: { session: AiSession }) {
  const registry = useRegistry();
  // Une cellule qui dit seulement « à compléter » n'a rien à reprendre : le champ démarre vide.
  const prefilled = PLACEHOLDER_ONLY.test(session.checked.trim()) ? "" : session.checked;
  const [text, setText] = useState(prefilled);
  const [error, setError] = useState<string | null>(null);
  const [touched, setTouched] = useState(false);
  const sending = registry.sending === session.line;
  const problem = statementProblem(text);
  const field = `registre-${session.line}`;

  const submit = async () => {
    setTouched(true);
    if (problem || sending) return;
    setError(await registry.complete(session, text.trim()));
  };

  return (
    <li className="chiptile">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
        <span className="font-semibold tabular-nums">{dayYearFmt.format(dayOf(session.date))}</span>
        <Pill>{session.level}</Pill>
        <span className="text-muted">{session.tool}</span>
        {session.journal?.url && (
          <a href={session.journal.url} target="_blank" rel="noreferrer" className="title-link ml-auto text-[13px]">
            Lire le journal ↗
          </a>
        )}
      </div>
      <p className="mt-2 text-[13.5px]">{session.did}</p>
      {session.files.length > 0 && <p className="mono mt-1.5 break-words text-faint">{session.files.join(" · ")}</p>}
      {session.observed && (
        <div className="mt-3 rounded-xl bg-tile px-3.5 py-3 text-[13.5px]">
          <div className="text-[12.5px] font-medium text-muted">Ce que l'IA a constaté · écrit par l'IA</div>
          <p className="mt-1 text-muted">{session.observed}</p>
        </div>
      )}

      {session.proposal ? (
        <div className="mt-3 rounded-xl bg-tile px-3.5 py-3 text-[13.5px]">
          <div className="flex flex-wrap items-center gap-2.5">
            <Pill color="var(--blue)">proposé</Pill>
            <a href={session.proposal.mr_url} target="_blank" rel="noreferrer" className="title-link">
              merge request !{session.proposal.mr_iid} ↗
            </a>
            <span className="text-muted">à faire fusionner par un autre membre</span>
          </div>
          <p className="mt-2 text-muted">« {session.proposal.text} »</p>
        </div>
      ) : (
        <form
          className="mt-3"
          onSubmit={(event) => {
            event.preventDefault();
            void submit();
          }}
        >
          <label htmlFor={field} className="text-[12.5px] font-medium text-muted">
            Ce que tu as vérifié ou modifié · écrit par toi
          </label>
          {prefilled && (
            <p id={`${field}-origine`} className="mt-1 text-[12.5px] text-faint">
              Le champ reprend ce qui est déjà noté dans le registre depuis la fin de la session. Garde ce qui est vrai,
              corrige le reste, et remplace « à compléter » par ce que tu as fait toi-même.
            </p>
          )}
          <textarea
            id={field}
            value={text}
            rows={3}
            maxLength={MAX_STATEMENT + 200}
            disabled={!registry.canWrite || sending}
            aria-invalid={touched && problem !== null}
            aria-describedby={prefilled ? `${field}-origine ${field}-aide` : `${field}-aide`}
            placeholder="J'ai relu…, j'ai lancé…, j'ai modifié… Pas relu : …"
            onChange={(event) => {
              setText(event.target.value);
              setError(null);
            }}
            className="mt-1.5 block w-full resize-y rounded-xl border-0 bg-tile px-3.5 py-2.5 text-[14px] text-fg outline-none placeholder:text-faint focus:bg-tile3 disabled:opacity-60"
          />
          <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-2">
            <p id={`${field}-aide`} className={`min-w-0 flex-1 text-[12.5px] ${error || (touched && problem) ? "text-red" : "text-faint"}`} role={error ? "alert" : undefined}>
              {error ?? (touched && problem ? problem : !registry.canWrite ? registry.reason : "Dire ce que tu n'as pas relu est permis, et vaut mieux qu'un « tout vérifié ».")}
            </p>
            <button type="submit" className="btn h-9" disabled={!registry.canWrite || sending}>
              {sending ? "Envoi…" : "Envoyer en relecture"}
            </button>
          </div>
        </form>
      )}
    </li>
  );
}

/** Les lignes du registre où la personne connectée est citée et où « vérifié » reste à compléter. */
function MyRegistry({ sessions }: { sessions: AiSession[] }) {
  const { me } = useModel();
  const mine = sessions.filter((session) => session.pending && session.members.includes(me.username));
  if (mine.length === 0) return null;
  const waiting = mine.filter((session) => !session.proposal).length;

  return (
    <Tile
      title="À compléter par toi"
      meta={waiting > 0 ? `${waiting} ${plural(waiting, "ligne", "lignes")}` : "tout est proposé, en attente de fusion"}
      className="col-span-12"
    >
      <p className="max-w-[78ch] text-[13.5px] text-muted">
        La colonne « Ce que l'humain a vérifié ou modifié » s'écrit par la personne concernée. Ton texte part dans une
        merge request du dépôt du jeu, à ton nom : rien n'arrive sur la branche principale tant qu'un autre membre ne
        l'a pas fusionnée.
      </p>
      <ul className="m-0 mt-4 grid list-none gap-3 p-0 lg:grid-cols-2">
        {mine.map((session) => (
          <PendingRow key={`${session.line}-${session.checked}`} session={session} />
        ))}
      </ul>
    </Tile>
  );
}

/** Lecture du registre d'usage de l'IA du dépôt du jeu. Vue destinée au jury. */
export function AiLog() {
  const m = useModel();
  const query = useAiLog();

  if (query.isPending) {
    return (
      <div className="space-y-5">
        <PageHead title="Transparence IA" />
        <p className="text-muted">Lecture du registre…</p>
      </div>
    );
  }
  if (query.isError || !query.data) {
    const missingRoute = query.error instanceof HttpError && query.error.status === 404;
    return (
      <div className="space-y-5">
        <PageHead title="Transparence IA" />
        <Tile title="Registre indisponible" className="col-span-12">
          <p className="text-muted">
            {missingRoute
              ? "Le serveur en service ne sait pas encore lire le registre : il doit être mis à jour."
              : "Le registre n'a pas pu être lu pour l'instant. Ça vient du serveur, pas de toi."}
          </p>
        </Tile>
      </div>
    );
  }

  const log = query.data;
  const sessions = [...log.sessions].sort((a, b) => b.date.localeCompare(a.date) || b.line - a.line);
  const total = sessions.length;
  // L'ancien format du registre n'a pas la colonne « Ce que l'IA a constaté ».
  const hasObserved = sessions.some((session) => session.observed !== "");

  const byLevel: BarRow[] = LEVELS.map((level) => ({
    key: level.key,
    name: `${level.key}, ${level.name}`,
    label: (
      <>
        <b className="font-semibold">{level.key}</b> <span className="text-muted">{level.name}</span>
      </>
    ),
    value: sessions.filter((s) => s.level === level.key).length,
  }));

  // Une session faite à deux compte pour chacune des deux personnes.
  const people = new Map<string, { member: string | null; count: number }>();
  for (const session of sessions) {
    const known = new Set(session.members);
    for (const username of known) {
      const entry = people.get(username) ?? { member: username, count: 0 };
      people.set(username, { ...entry, count: entry.count + 1 });
    }
    if (known.size === 0) {
      for (const human of session.humans) {
        const entry = people.get(`?${human}`) ?? { member: null, count: 0 };
        people.set(`?${human}`, { ...entry, count: entry.count + 1 });
      }
    }
  }
  const byPerson: BarRow[] = [...people.entries()]
    .sort((a, b) => b[1].count - a[1].count || a[0].localeCompare(b[0]))
    .map(([key, entry]) => {
      const name = entry.member ? m.first(entry.member) : key.slice(1);
      return {
        key,
        name,
        label: (
          <span className="flex items-center gap-2">
            {entry.member && <Agent username={entry.member} size={20} />}
            <span className="truncate">{name}</span>
          </span>
        ),
        value: entry.count,
      };
    });

  const modules = new Map<string, number>();
  for (const session of sessions) for (const mod of session.modules) modules.set(mod, (modules.get(mod) ?? 0) + 1);
  const ranked = [...modules.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
  const shown = ranked.slice(0, 6);
  const rest = ranked.slice(6).reduce((sum, [, count]) => sum + count, 0);
  const byModule: BarRow[] = [
    ...shown.map(([name, value]) => ({ key: name, name, label: <span className="mono text-[12.5px]">{name}</span>, value })),
    ...(rest > 0 ? [{ key: "…", name: "Autres dossiers", label: <span className="text-muted">Autres dossiers</span>, value: rest }] : []),
  ];

  const weeks = weekly(sessions, m.now);
  const firstDay = total > 0 ? sessions[total - 1].date : null;
  const lastDay = total > 0 ? sessions[0].date : null;

  return (
    <div className="space-y-5">
      <PageHead title="Transparence IA">
        {log.fetched_at && <span>lu {ago(log.fetched_at, m.now)}</span>}
        {log.web_url && (
          <a href={log.web_url} target="_blank" rel="noreferrer" className="capsule hover:text-fg">
            <span className="mono">{log.path.split("/").pop()}</span> ↗
          </a>
        )}
      </PageHead>

      <p className="max-w-[78ch] text-muted">
        Chaque session de travail avec une IA est consignée par le groupe dans{" "}
        <span className="mono text-fg">{log.path}</span>, dans le dépôt du jeu. Cette page affiche ce fichier tel
        qu'il est sur la branche <span className="mono text-fg">{log.ref}</span>, sans retouche, avec les commits
        marqués <span className="mono text-fg">{log.commit_marker}</span>.
      </p>

      {log.status === "error" && (
        <div className="flex flex-wrap items-center gap-3 rounded-2xl bg-tile px-4 py-3 text-[13.5px]">
          <Pill color="var(--amber)">GitLab muet</Pill>
          <span className="text-muted">
            La dernière lecture du registre a échoué. {total > 0 ? "Ce qui suit date de la dernière lecture réussie." : ""}
          </span>
        </div>
      )}

      {log.status === "missing" ? (
        <div className="bento">
          <Tile title="Le registre n'existe pas encore" className="col-span-12 lg:col-span-8">
            <p className="text-muted">
              Aucun fichier <span className="mono text-fg">{log.path}</span> sur la branche{" "}
              <span className="mono text-fg">{log.ref}</span> du dépôt du jeu. Dès qu'il sera poussé, cette page se
              remplira toute seule.
            </p>
            <Format log={log} />
          </Tile>
          <Commits log={log} className="col-span-12 lg:col-span-4" />
        </div>
      ) : (
        <div className="bento">
          <MyRegistry sessions={sessions} />

          <Tile hero className="col-span-12 md:col-span-6 lg:col-span-4">
            <div className="big text-[64px] [font-variant-numeric:normal]">{total}</div>
            <div className="mt-3 font-semibold">{plural(total, "session consignée", "sessions consignées")}</div>
            <p className="mt-2 text-[13.5px] text-muted">
              {firstDay && lastDay
                ? firstDay === lastDay
                  ? `Le ${dayYearFmt.format(dayOf(firstDay))}.`
                  : `Du ${dayYearFmt.format(dayOf(firstDay))} au ${dayYearFmt.format(dayOf(lastDay))}.`
                : "Le fichier existe, mais ne contient encore aucune session."}
            </p>
            <p className="mt-1 text-[13.5px] text-muted">
              {byPerson.length} {plural(byPerson.length, "personne", "personnes")} · {log.commits.length}{" "}
              {plural(log.commits.length, "commit marqué", "commits marqués")} {log.commit_marker}
            </p>
          </Tile>

          <Tile title="Par niveau" meta="du conseil à la génération" className="col-span-12 md:col-span-6 lg:col-span-4">
            <BarList rows={byLevel} unit={sessionsUnit} />
          </Tile>

          <Tile title="Par personne" className="col-span-12 md:col-span-6 lg:col-span-4">
            {byPerson.length === 0 ? <p className="text-muted">Personne pour l'instant.</p> : <BarList rows={byPerson} unit={sessionsUnit} />}
          </Tile>

          <Tile title="Dans le temps" meta="sessions par semaine" className="col-span-12 md:col-span-6 lg:col-span-8">
            {weeks.length === 0 ? <p className="text-muted">Rien à tracer pour l'instant.</p> : <Columns data={weeks} unit={sessionsUnit} />}
          </Tile>

          <Tile title="Par dossier" meta="d'après les fichiers cités" className="col-span-12 lg:col-span-4">
            {byModule.length === 0 ? <p className="text-muted">Aucun fichier cité.</p> : <BarList rows={byModule} unit={sessionsUnit} />}
          </Tile>

          {log.problems.length > 0 && (
            <Tile
              title={`${log.problems.length} ${plural(log.problems.length, "ligne à corriger", "lignes à corriger")}`}
              meta="elles ne sont pas comptées ci-dessus"
              className="col-span-12"
            >
              <ul className="rows top">
                {log.problems.map((problem) => (
                  <li key={problem.line}>
                    <Pill color="var(--amber)">ligne {problem.line}</Pill>
                    <div className="min-w-0 flex-1">
                      <div>{problem.reason}</div>
                      <div className="mono mt-1 truncate text-faint">{problem.text}</div>
                    </div>
                  </li>
                ))}
              </ul>
            </Tile>
          )}

          <Tile title="Sessions" meta={total > 0 ? "la plus récente en premier" : undefined} className="col-span-12">
            {total === 0 ? (
              <>
                <p className="text-muted">Aucune session lisible dans le fichier.</p>
                <Format log={log} />
              </>
            ) : (
              <div className="-mx-1 overflow-x-auto px-1">
                <table className={`table ${hasObserved ? "min-w-[1080px]" : "min-w-[880px]"}`}>
                  <thead>
                    <tr>
                      <th scope="col">Date</th>
                      <th scope="col">Qui</th>
                      <th scope="col">Outil</th>
                      <th scope="col">Niveau</th>
                      <th scope="col">Ce que l'IA a fait</th>
                      {hasObserved && <th scope="col">Ce que l'IA a constaté</th>}
                      <th scope="col">Ce que l'humain a vérifié ou modifié</th>
                      <th scope="col">Journal</th>
                    </tr>
                  </thead>
                  <tbody>
                    {sessions.map((session) => (
                      <tr key={session.line}>
                        <td className="whitespace-nowrap tabular-nums">{dayYearFmt.format(dayOf(session.date))}</td>
                        <td className="whitespace-nowrap">
                          {session.members.length > 0 ? session.members.map(m.first).join(", ") : session.humans.join(", ")}
                        </td>
                        <td className="whitespace-nowrap text-muted">{session.tool}</td>
                        <td>
                          <Pill>{session.level}</Pill>
                        </td>
                        <td className="min-w-[220px]">
                          {session.did}
                          {session.files.length > 0 && (
                            <div className="mono mt-1.5 text-faint">{session.files.slice(0, 4).join(" · ")}{session.files.length > 4 ? ` · +${session.files.length - 4}` : ""}</div>
                          )}
                        </td>
                        {hasObserved && <td className="min-w-[190px] text-muted">{session.observed || "—"}</td>}
                        <td className="min-w-[200px] text-muted">
                          {session.checked || "—"}
                          {session.proposal && (
                            <a href={session.proposal.mr_url} target="_blank" rel="noreferrer" className="mt-1.5 block text-[12.5px] text-blue">
                              complété dans la merge request !{session.proposal.mr_iid}, à fusionner ↗
                            </a>
                          )}
                        </td>
                        <td className="whitespace-nowrap">
                          {session.journal?.url ? (
                            <a href={session.journal.url} target="_blank" rel="noreferrer" className="title-link">
                              Lire ↗
                            </a>
                          ) : (
                            <span className="text-faint">{session.journal?.label ?? "—"}</span>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Tile>

          <Commits log={log} className="col-span-12" />
        </div>
      )}
    </div>
  );
}

function Commits({ log, className }: { log: AiLogData; className: string }) {
  const m = useModel();
  return (
    <Tile title={`Commits marqués ${log.commit_marker}`} meta={log.commits.length > 0 ? log.commits.length : undefined} className={className}>
      {log.commits.length === 0 ? (
        <p className="text-muted">
          Aucun commit de la branche <span className="mono text-fg">{log.ref}</span> ne porte ce marqueur pour l'instant.
        </p>
      ) : (
        <ul className="rows">
          {log.commits.slice(0, 30).map((commit) => (
            <li key={commit.sha}>
              <a href={commit.web_url} target="_blank" rel="noreferrer" className="ref hover:text-fg">
                {commit.sha.slice(0, 8)}
              </a>
              <span className="ellipsis flex-1">{commit.title}</span>
              <span className="hidden whitespace-nowrap text-[12.5px] text-muted sm:inline">
                {commit.author ? m.first(commit.author) : commit.author_name}
              </span>
              <span className="whitespace-nowrap text-[12.5px] text-faint">{ago(commit.at, m.now)}</span>
            </li>
          ))}
        </ul>
      )}
    </Tile>
  );
}
