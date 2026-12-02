import { useQueryClient, type QueryClient } from "@tanstack/react-query";
import { createElement, useCallback, useState } from "react";
import { list } from "./format";
import { useModel } from "./model";
import type {
  ActionError,
  ActionErrorCode,
  ActionResult,
  AiLog,
  AiSession,
  ColumnKey,
  CommentRequest,
  EditRequest,
  IdeaRequest,
  Issue,
  IssueDetail,
  LeaveRequest,
  MoveRequest,
  RegistryRequest,
  SetupRequest,
  SetupResult,
  Snapshot,
  TaskRequest,
} from "./types";
import { useConfirm, useNotify } from "./ui";
import { COLUMN_NAMES } from "./voice";

export class ActionFailure extends Error {
  status: number;
  code: ActionErrorCode;
  constructor(status: number, body: Partial<ActionError>) {
    super(body.detail ?? "L'action a échoué.");
    this.status = status;
    this.code = body.code ?? (status === 403 ? "forbidden" : status === 404 ? "not_found" : "gitlab");
  }
}

async function post<T>(url: string, body?: unknown): Promise<T> {
  let res: Response;
  try {
    res = await fetch(url, {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ActionFailure(0, { detail: "Le serveur ne répond pas. Vérifie ta connexion.", code: "gitlab" });
  }
  let payload: unknown = null;
  try {
    payload = await res.json();
  } catch {
    // corps vide ou illisible
  }
  if (!res.ok) {
    const error = (payload && typeof payload === "object" ? payload : {}) as Partial<ActionError> & { detail?: unknown };
    // FastAPI peut renvoyer { detail: { … } } : on accepte les deux formes.
    const inner = error.detail && typeof error.detail === "object" ? (error.detail as Partial<ActionError>) : error;
    if (res.status === 401) inner.detail = "Ta session a expiré : recharge la page pour te reconnecter.";
    throw new ActionFailure(res.status, inner as Partial<ActionError>);
  }
  return payload as T;
}

/** Modifie une issue dans l'instantané en cache ; renvoie l'instantané d'avant pour pouvoir annuler. */
function patchIssue(qc: QueryClient, iid: number, patch: Partial<Issue>): Snapshot | undefined {
  const before = qc.getQueryData<Snapshot>(["snapshot"]);
  if (!before) return undefined;
  qc.setQueryData<Snapshot>(["snapshot"], {
    ...before,
    issues: before.issues.map((issue) => (issue.iid === iid ? { ...issue, ...patch } : issue)),
  });
  return before;
}

function applyResult(qc: QueryClient, result: ActionResult) {
  const current = qc.getQueryData<Snapshot>(["snapshot"]);
  if (current) {
    const exists = current.issues.some((i) => i.iid === result.issue.iid);
    qc.setQueryData<Snapshot>(["snapshot"], {
      ...current,
      issues: exists
        ? current.issues.map((i) => (i.iid === result.issue.iid ? result.issue : i))
        : [result.issue, ...current.issues],
    });
  }
  // Le reste de l'instantané (alertes, jalons, journal) a pu changer : on le relit.
  void qc.invalidateQueries({ queryKey: ["snapshot"] });
  void qc.invalidateQueries({ queryKey: ["issue", result.issue.iid] });
}

/**
 * Les actions du tableau de bord. Chacune s'affiche tout de suite à l'écran, puis est confirmée ou annulée selon
 * la réponse de GitLab. Une tâche peut être à plusieurs : la prendre quand quelqu'un l'a déjà, c'est la rejoindre.
 */
export function useActions() {
  const qc = useQueryClient();
  const notify = useNotify();
  const confirm = useConfirm();
  const m = useModel();
  const [busy, setBusy] = useState<ReadonlySet<number>>(new Set());

  const canWrite = m.snap.capabilities?.write ?? false;
  const readOnlyReason = m.snap.capabilities?.write_reason ?? "Le tableau de bord est en lecture seule.";

  const mark = (iid: number, on: boolean) =>
    setBusy((current) => {
      const next = new Set(current);
      if (on) next.add(iid);
      else next.delete(iid);
      return next;
    });

  const explain = useCallback(
    (error: unknown) => {
      if (error instanceof ActionFailure) notify(error.message, "error");
      else notify("L'action a échoué.", "error");
    },
    [notify],
  );

  /** Prévision locale du résultat, pour un affichage immédiat. */
  const predict = (issue: Issue, column: ColumnKey, assignee?: string | null): Partial<Issue> => {
    if (column === "done") return { column, closed_at: new Date().toISOString(), stale_days: null };
    if (column === "doing") {
      const who = assignee ?? (issue.assignees.length > 0 ? null : m.me.username);
      const assignees = who && !issue.assignees.includes(who) ? [...issue.assignees, who] : issue.assignees;
      return { column, closed_at: null, assignees, flags: [] };
    }
    return { column, closed_at: null, assignees: [], stale_days: null, flags: [] };
  };

  /** Envoie une action sur une issue : affichage immédiat, puis confirmation ou retour en arrière. */
  const run = async (iid: number, patch: Partial<Issue>, send: () => Promise<ActionResult>) => {
    const before = patchIssue(qc, iid, patch);
    mark(iid, true);
    try {
      const result = await send();
      applyResult(qc, result);
      return result;
    } catch (error) {
      if (before) qc.setQueryData(["snapshot"], before);
      explain(error);
      return null;
    } finally {
      mark(iid, false);
    }
  };

  const move = async (
    iid: number,
    column: ColumnKey,
    options: { assignee?: string | null; quiet?: boolean; confirmed?: boolean } = {},
  ) => {
    const issue = m.issue(iid);
    if (!issue) return null;
    if (!canWrite) {
      notify(readOnlyReason, "error");
      return null;
    }
    if (column === "done" && issue.column !== "done" && !options.confirmed) {
      const ok = await confirm({
        title: `Fermer #${iid} ?`,
        body: createElement(
          "p",
          null,
          `« ${issue.title} » passera dans « Fait ». D'habitude, c'est la merge request qui ferme la tâche avec « Closes #${iid} ».`,
        ),
        confirm: "Fermer la tâche",
      });
      if (!ok) return null;
    }
    const body: MoveRequest = { column, assignee: options.assignee ?? undefined };
    const result = await run(iid, predict(issue, column, options.assignee), () =>
      post<ActionResult>(`/api/issues/${iid}/move`, body),
    );
    if (result && !options.quiet) notify(`#${iid} → ${COLUMN_NAMES[result.issue.column]}`, "ok");
    return result;
  };

  /** Se mettre sur une tâche. Si d'autres y sont déjà, on les rejoint : personne n'est retiré. */
  const take = async (iid: number) => {
    const issue = m.issue(iid);
    if (!issue) return null;
    if (!canWrite) {
      notify(readOnlyReason, "error");
      return null;
    }
    const result = await run(iid, predict(issue, "doing", m.me.username), () =>
      post<ActionResult>(`/api/issues/${iid}/take`),
    );
    if (result) {
      const others = result.issue.assignees.filter((u) => u !== m.me.username).map(m.first);
      notify(others.length > 0 ? `Tu rejoins ${list(others)} sur #${iid}.` : `Tu as pris #${iid}. Bon courage.`, "ok");
    }
    return result;
  };

  /**
   * Retirer quelqu'un d'une tâche (par défaut soi-même). Les autres restent ; si c'était la dernière personne
   * d'une tâche en cours, elle repart dans « À faire ». Retirer quelqu'un d'autre demande une confirmation.
   */
  const leave = async (iid: number, who: string = m.me.username) => {
    const issue = m.issue(iid);
    if (!issue) return null;
    if (!canWrite) {
      notify(readOnlyReason, "error");
      return null;
    }
    if (who !== m.me.username) {
      const ok = await confirm({
        title: `Retirer ${m.first(who)} de #${iid} ?`,
        body: `${m.first(who)} ne sera plus sur « ${issue.title} ».`,
        confirm: `Retirer ${m.first(who)}`,
        tone: "danger",
      });
      if (!ok) return null;
    }
    const remaining = issue.assignees.filter((u) => u !== who);
    const back = remaining.length === 0 && issue.column === "doing";
    const patch: Partial<Issue> = back ? { assignees: [], column: "todo", stale_days: null } : { assignees: remaining };
    const body: LeaveRequest = { assignee: who };
    const result = await run(iid, patch, () => post<ActionResult>(`/api/issues/${iid}/leave`, body));
    if (result) {
      const name = who === m.me.username ? "Tu n'es" : `${m.first(who)} n'est`;
      notify(back ? `#${iid} retourne dans « À faire ».` : `${name} plus sur #${iid}.`, "ok");
    }
    return result;
  };

  const createIdea = async (request: IdeaRequest) => {
    if (!canWrite) {
      notify(readOnlyReason, "error");
      return null;
    }
    try {
      const result = await post<ActionResult>("/api/ideas", request);
      applyResult(qc, result);
      notify(`Idée #${result.issue.iid} notée.`, "ok");
      return result;
    } catch (error) {
      explain(error);
      return null;
    }
  };

  /** Crée une tâche complète, directement dans « À faire » (ou dans « Idées » si `column` le demande). */
  const createTask = async (request: TaskRequest) => {
    if (!canWrite) {
      notify(readOnlyReason, "error");
      return null;
    }
    try {
      const result = await post<ActionResult>("/api/tasks", request);
      applyResult(qc, result);
      notify(`Tâche #${result.issue.iid} créée dans « ${COLUMN_NAMES[result.issue.column]} ».`, "ok");
      return result;
    } catch (error) {
      explain(error);
      return null;
    }
  };

  /** Change le domaine ou l'échéance d'une tâche. Un champ absent n'est pas touché ; null le retire. */
  const edit = async (iid: number, changes: EditRequest) => {
    const issue = m.issue(iid);
    if (!issue) return null;
    if (!canWrite) {
      notify(readOnlyReason, "error");
      return null;
    }
    const patch: Partial<Issue> = {};
    if (changes.domain !== undefined) patch.domains = changes.domain ? [changes.domain] : [];
    if (changes.deadline !== undefined) {
      const target = m.deadline(changes.deadline)?.milestone;
      patch.milestone = target && changes.deadline ? { id: target.id, title: target.title, deadline_key: changes.deadline } : null;
    }
    return run(iid, patch, () => post<ActionResult>(`/api/issues/${iid}/edit`, changes));
  };

  /**
   * Ajoute un commentaire à une tâche. Renvoie null si c'est parti, sinon le message à afficher près du champ :
   * le texte reste dans le champ, pour ne rien perdre.
   */
  const comment = async (iid: number, text: string): Promise<string | null> => {
    if (!canWrite) return readOnlyReason;
    const body: CommentRequest = { text };
    mark(iid, true);
    try {
      const detail = await post<IssueDetail>(`/api/issues/${iid}/comments`, body);
      qc.setQueryData(["issue", iid], detail);
      void qc.invalidateQueries({ queryKey: ["snapshot"] });
      return null;
    } catch (error) {
      return error instanceof ActionFailure ? error.message : "L'envoi a échoué.";
    } finally {
      mark(iid, false);
    }
  };

  const setup = async (request: SetupRequest) => {
    if (!canWrite) {
      notify(readOnlyReason, "error");
      return null;
    }
    try {
      const result = await post<SetupResult>("/api/setup", request);
      void qc.invalidateQueries({ queryKey: ["snapshot"] });
      const created = result.created_labels.length + result.created_milestones.length;
      if (result.failed.length > 0) {
        notify(`${created} créé(s), ${result.failed.length} en échec : ${result.failed.map((f) => f.name).join(", ")}.`, "error");
      } else {
        notify(`${created} élément(s) créé(s) dans GitLab.`, "ok");
      }
      return result;
    } catch (error) {
      explain(error);
      return null;
    }
  };

  return { canWrite, readOnlyReason, busy, move, take, leave, createIdea, createTask, edit, comment, setup };
}

/**
 * Compléter « ce que l'humain a vérifié » dans le registre d'usage de l'IA. Le serveur ne touche jamais à la
 * branche principale : il propose le texte dans une merge request, qu'un autre membre fusionne.
 */
export function useRegistry() {
  const qc = useQueryClient();
  const notify = useNotify();
  const m = useModel();
  const [sending, setSending] = useState<number | null>(null);

  const canWrite = m.snap.capabilities?.registry_write ?? false;
  const reason = m.snap.capabilities?.registry_reason ?? "Le serveur ne peut pas modifier le registre.";

  /** Renvoie null si la proposition est partie, sinon le message à afficher près du champ. */
  const complete = async (session: AiSession, text: string): Promise<string | null> => {
    if (!canWrite) return reason;
    const body: RegistryRequest = { line: session.line, expected: session.checked, text };
    setSending(session.line);
    try {
      const log = await post<AiLog>("/api/ai-log/complete", body);
      qc.setQueryData(["ai-log"], log);
      // La merge request qui vient d'être ouverte apparaît dans les relectures.
      void qc.invalidateQueries({ queryKey: ["snapshot"] });
      const proposal = log.sessions.find((s) => s.line === session.line)?.proposal;
      notify(
        proposal
          ? `Proposé dans la merge request !${proposal.mr_iid}. Il reste à la faire fusionner par un autre membre.`
          : "Proposition envoyée.",
        "ok",
      );
      return null;
    } catch (error) {
      return error instanceof ActionFailure ? error.message : "L'envoi a échoué.";
    } finally {
      setSending(null);
    }
  };

  return { canWrite, reason, sending, complete };
}

