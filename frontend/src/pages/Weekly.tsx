import { useState, type CSSProperties } from "react";
import { Agent, Domain, IssueLink, PageHead, Pill, Rings, Tile } from "../components/bits";
import { useActions } from "../lib/actions";
import { countdown, dayMonth, duration, plural, weekStart } from "../lib/format";
import { useModel, type Model } from "../lib/model";
import { elapsedBefore, verdict } from "../lib/progress";
import type { Issue } from "../lib/types";
import { useConfirm } from "../lib/ui";

/** Le compte rendu du point, en Markdown, prêt à coller dans Discord ou le rapport. */
function minutes(m: Model, done: Issue[], doing: Issue[], ideas: Issue[], free: Issue[]): string {
  const day = new Intl.DateTimeFormat("fr-FR", { timeZone: "Europe/Paris", day: "numeric", month: "long" }).format(m.now);
  const who = (issue: Issue) => issue.assignees.map(m.first).join(", ") || "personne";
  const lines = [`## Point hebdo du ${day}`, ""];
  const next = m.nextDeadline;
  if (next) {
    const left = next.milestone ? next.milestone.total - next.milestone.closed : null;
    lines.push(`Prochaine échéance : **${next.title}**, semaine du ${dayMonth(next.week_of)} (${countdown(next)})${left !== null ? `, ${left} ${plural(left, "tâche restante", "tâches restantes")}` : ""}.`, "");
  }
  lines.push(`### Fait depuis lundi (${done.length})`);
  lines.push(...(done.length ? done.map((i) => `- #${i.iid} ${i.title} (${who(i)})`) : ["- Rien."]), "");
  lines.push(`### En cours (${doing.length})`);
  lines.push(
    ...(doing.length
      ? doing.map((i) => `- #${i.iid} ${i.title} (${who(i)})${i.stale_days !== null ? ` — sans activité depuis ${i.stale_days} jours` : ""}`)
      : ["- Rien."]),
    "",
  );
  if (ideas.length) {
    lines.push(`### Idées en attente (${ideas.length})`, ...ideas.map((i) => `- #${i.iid} ${i.title}`), "");
  }
  if (free.length) {
    lines.push(`### À prendre (${free.length})`, ...free.map((i) => `- #${i.iid} ${i.title}`), "");
  }
  const idle = m.snap.members.filter((mb) => !doing.some((i) => i.assignees.includes(mb.username)));
  if (idle.length) lines.push(`Sans tâche : ${idle.map((mb) => mb.first_name).join(", ")}.`);
  return lines.join("\n").trim();
}

/** Le point du lundi : tout ce qu'il faut passer en revue, dans l'ordre, sur un seul écran. */
export function Weekly() {
  const m = useModel();
  const { snap, now } = m;
  const actions = useActions();
  const confirm = useConfirm();
  const [copied, setCopied] = useState(false);

  const since = weekStart(now);
  const done = snap.issues
    .filter((i) => i.column === "done" && i.closed_at !== null && Date.parse(i.closed_at) >= since)
    .sort((a, b) => Date.parse(b.closed_at ?? "") - Date.parse(a.closed_at ?? ""));
  const doing = snap.issues
    .filter((i) => i.column === "doing")
    .sort((a, b) => (b.stale_days ?? 0) - (a.stale_days ?? 0) || a.iid - b.iid);
  const ideas = snap.issues.filter((i) => i.column === "idea").sort((a, b) => a.iid - b.iid);
  const free = snap.issues
    .filter((i) => i.column === "todo" && i.assignees.length === 0)
    .sort((a, b) => (m.deadline(a.milestone?.deadline_key)?.days_left ?? 9999) - (m.deadline(b.milestone?.deadline_key)?.days_left ?? 9999));
  const idle = snap.members.filter((mb) => !doing.some((i) => i.assignees.includes(mb.username)));

  const next = m.nextDeadline;
  const ms = next?.milestone ?? null;
  const time = next ? elapsedBefore(next, snap.deadlines) : null;
  const v = time ? verdict(time.share, ms && ms.total > 0 ? ms.closed / ms.total : null, ms !== null) : null;

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(minutes(m, done, doing, ideas, free));
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      // presse-papiers refusé : rien à faire de plus
    }
  };

  const drop = async (issue: Issue) => {
    const ok = await confirm({
      title: `Abandonner #${issue.iid} ?`,
      body: `« ${issue.title} » sera fermée dans GitLab. On pourra toujours la rouvrir.`,
      confirm: "Abandonner l'idée",
      tone: "danger",
    });
    if (ok) await actions.move(issue.iid, "done", { confirmed: true });
  };

  return (
    <div className="space-y-5">
      <PageHead title="Point hebdo">
        <span>depuis lundi {dayMonth(since)}</span>
        <button type="button" className="btn h-9" onClick={() => void copy()}>
          {copied ? "Copié ✓" : "Copier le compte rendu"}
        </button>
      </PageHead>

      <div className="bento">
        {next && time && (
          <Tile hero className="col-span-12 lg:col-span-4">
            <div className="flex items-center gap-5">
              <Rings
                time={time.share}
                done={ms && ms.total > 0 ? ms.closed / ms.total : 0}
                doing={ms && ms.total > 0 ? ms.doing / ms.total : 0}
                size={110}
                label={`${Math.round(time.share * 100)} % du temps écoulé`}
              />
              <div className="min-w-0">
                <div className="big text-[44px]">{countdown(next)}</div>
                <div className="mt-2 font-semibold">{next.title}</div>
                {v && (
                  <div className="mt-2">
                    <Pill color={v.color}>{v.text}</Pill>
                  </div>
                )}
              </div>
            </div>
            {ms && (
              <p className="mt-5 text-[13.5px] text-muted">
                {ms.total - ms.closed} {plural(ms.total - ms.closed, "tâche reste", "tâches restent")} dans ce jalon, dont {ms.doing} en cours.
              </p>
            )}
          </Tile>
        )}

        <Tile title="Fait depuis lundi" meta={done.length} className="col-span-12 md:col-span-6 lg:col-span-4">
          <ul className="rows">
            {done.length === 0 ? (
              <li className="text-muted">Rien de fermé cette semaine pour l'instant.</li>
            ) : (
              done.map((issue) => (
                <li key={issue.iid}>
                  <span className="dot" style={{ "--c": "var(--green)" } as CSSProperties} />
                  <span className="ellipsis flex-1">
                    <IssueLink issue={issue} />
                  </span>
                  <span className="flex -space-x-1.5">
                    {issue.assignees.map((u) => (
                      <Agent key={u} username={u} size={22} />
                    ))}
                  </span>
                </li>
              ))
            )}
          </ul>
        </Tile>

        <Tile title="En cours" meta={doing.length} className="col-span-12 md:col-span-6 lg:col-span-4">
          <ul className="rows top">
            {doing.length === 0 ? (
              <li className="text-muted">Personne n'a rien en cours.</li>
            ) : (
              doing.map((issue) => {
                const late = issue.merge_requests.flatMap((iid) => m.mr(iid) ?? []).find((mr) => mr.overdue);
                return (
                  <li key={issue.iid}>
                    <span className="flex -space-x-1.5">
                      {issue.assignees.map((u) => (
                        <Agent key={u} username={u} size={24} />
                      ))}
                    </span>
                    <div className="min-w-0 flex-1">
                      <IssueLink issue={issue} />
                      {(issue.stale_days !== null || late) && (
                        <div className="mt-1 flex flex-wrap gap-1.5">
                          {issue.stale_days !== null && <Pill color="var(--amber)">{issue.stale_days} j sans activité</Pill>}
                          {late && <Pill color="var(--red)">!{late.iid} attend une relecture · {duration(late.waiting_hours ?? 0)}</Pill>}
                        </div>
                      )}
                    </div>
                  </li>
                );
              })
            )}
          </ul>
        </Tile>

        <Tile title="Idées à trier" meta="ne rien faire = l'idée reste une idée" className="col-span-12 lg:col-span-6">
          <ul className="rows">
            {ideas.length === 0 ? (
              <li className="text-muted">Aucune idée en attente.</li>
            ) : (
              ideas.map((issue) => (
                <li key={issue.iid} className="flex-wrap">
                  <div className="min-w-0 flex-1 basis-56">
                    <IssueLink issue={issue} />
                    <div className="mt-0.5 flex flex-wrap items-center gap-x-3 text-[12.5px] text-muted">
                      {issue.domains.map((d) => (
                        <Domain key={d} name={d} />
                      ))}
                      {issue.author && <span>proposée par {m.first(issue.author)}</span>}
                    </div>
                  </div>
                  {actions.canWrite && (
                    <span className="flex gap-1.5">
                      <button type="button" className="chip" disabled={actions.busy.has(issue.iid)} onClick={() => void actions.move(issue.iid, "todo")}>
                        On la fait
                      </button>
                      <button type="button" className="chip" disabled={actions.busy.has(issue.iid)} onClick={() => void drop(issue)}>
                        Abandonner
                      </button>
                    </span>
                  )}
                </li>
              ))
            )}
          </ul>
        </Tile>

        <Tile
          title="Qui prend quoi"
          meta={idle.length > 0 ? `sans tâche : ${idle.map((mb) => mb.first_name).join(", ")}` : "tout le monde est occupé"}
          className="col-span-12 lg:col-span-6"
        >
          <ul className="rows">
            {free.length === 0 ? (
              <li className="text-muted">Rien à prendre : tout ce qui est décidé a quelqu'un.</li>
            ) : (
              free.map((issue) => {
                const deadline = m.deadline(issue.milestone?.deadline_key);
                return (
                  <li key={issue.iid} className="flex-wrap">
                    <div className="min-w-0 flex-1 basis-56">
                      <IssueLink issue={issue} />
                      <div className="mt-0.5 flex flex-wrap items-center gap-x-3 text-[12.5px] text-muted">
                        {issue.domains.map((d) => (
                          <Domain key={d} name={d} />
                        ))}
                        {deadline && <span className="mono">{countdown(deadline)}</span>}
                      </div>
                    </div>
                    {actions.canWrite && (
                      <span role="group" aria-label={`Attribuer #${issue.iid}`} className="flex items-center gap-1">
                        {snap.members.map((mb) => (
                          <button
                            key={mb.username}
                            type="button"
                            className="who"
                            title={`Attribuer à ${mb.first_name}`}
                            aria-label={`Attribuer à ${mb.first_name}`}
                            disabled={actions.busy.has(issue.iid)}
                            onClick={() => void actions.move(issue.iid, "doing", { assignee: mb.username })}
                          >
                            <Agent username={mb.username} size={26} />
                          </button>
                        ))}
                      </span>
                    )}
                  </li>
                );
              })
            )}
          </ul>
        </Tile>
      </div>
    </div>
  );
}
