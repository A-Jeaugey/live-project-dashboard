/**
 * Contrat entre le serveur (FastAPI) et l'interface.
 * Le serveur renvoie exactement ces formes ; ses modèles pydantic en sont le miroir.
 * Toute modification se fait des deux côtés dans le même commit.
 *
 * Routes :
 *   GET  /api/me            -> Me              (401 si non connecté)
 *   GET  /api/snapshot      -> Snapshot        (401 si non connecté)
 *   GET  /api/issues/{iid}  -> IssueDetail     (401, 404)
 *   GET  /api/stream        -> Server-Sent Events ; chaque message porte un StreamEvent en JSON
 *   GET  /auth/login        -> redirection vers GitLab
 *   GET  /auth/callback     -> retour de GitLab, pose la session, redirige vers /
 *   POST /auth/logout       -> 204
 *   POST /hooks/gitlab      -> webhooks GitLab (secret vérifié)
 *   GET  /healthz           -> { status: "ok" }
 *
 * Actions (phase 2). Toutes exigent une session et un en-tête Origin autorisé. Chacune fait au plus une
 * écriture dans GitLab, relit l'issue concernée, met l'instantané à jour (le flux annonce la nouvelle version)
 * et renvoie le résultat. En cas d'erreur, le corps est un ActionError.
 *   POST /api/issues/{iid}/take  (sans corps)       -> ActionResult   (se mettre dessus et passer « En cours »)
 *   POST /api/issues/{iid}/leave body LeaveRequest -> ActionResult   (retirer quelqu'un, par défaut soi-même)
 *   POST /api/issues/{iid}/move  body MoveRequest  -> ActionResult   (changer de colonne, éventuellement assigner)
 *   POST /api/ideas              body IdeaRequest  -> ActionResult   (créer une issue « Idée »)
 *   POST /api/tasks              body TaskRequest  -> ActionResult   (créer une tâche complète : colonne, domaine,
 *                                                                     échéance, critère de fin)
 *   POST /api/issues/{iid}/edit  body EditRequest  -> ActionResult   (changer le domaine ou l'échéance)
 *   POST /api/issues/{iid}/comments body CommentRequest -> IssueDetail (ajouter un commentaire, signé de la
 *                                                                       personne ; le détail relu est renvoyé)
 *   POST /api/setup              body SetupRequest -> SetupResult    (créer les labels et jalons manquants)
 *
 * Transparence IA (phase 3). Lu dans le dépôt du jeu, gardé en mémoire, relu à chaque relecture complète et à
 * chaque poussée de code. Session exigée.
 *   GET  /api/ai-log           -> AiLog
 *   POST /api/ai-log/complete  body RegistryRequest -> AiLog   (proposer ce qu'on a vérifié pour une de ses
 *                                                               lignes : le serveur fait un commit sur une branche
 *                                                               de relecture et ouvre une merge request ; il
 *                                                               n'écrit jamais sur la branche principale)
 *
 * Dates : chaînes ISO 8601 avec fuseau. Jours (`week_of`, `target_date`) : AAAA-MM-JJ.
 */

export type Username = string;

export interface Me {
  username: Username;
  name: string;
  first_name: string;
  avatar_url: string | null;
}

export interface Member {
  username: Username;
  name: string;
  /** Prénom d'usage, issu de la configuration. */
  first_name: string;
  avatar_url: string | null;
  web_url: string | null;
  /** Faux si la personne est dans la configuration mais plus membre du projet GitLab. */
  in_project: boolean;
}

export interface Domain {
  /** Nom du label GitLab, par exemple « gameplay ». */
  name: string;
  /** Couleur hexadécimale du label GitLab, ou celle de la configuration si le label n'existe pas. */
  color: string;
}

export type ColumnKey = "idea" | "todo" | "doing" | "done";

/**
 * needs_triage      : issue ouverte sans label de colonne (rangée dans « idea »)
 * multiple_columns  : plusieurs labels de colonne
 * doing_unassigned  : « En cours » sans personne assignée
 * todo_assigned     : « À faire » avec une personne assignée
 */
export type IssueFlag = "needs_triage" | "multiple_columns" | "doing_unassigned" | "todo_assigned";

export interface MilestoneRef {
  id: number;
  title: string;
  /** Clé de l'échéance du calendrier à laquelle ce jalon correspond, s'il y en a une. */
  deadline_key: string | null;
}

export interface Issue {
  iid: number;
  title: string;
  column: ColumnKey;
  flags: IssueFlag[];
  /** Labels de domaine portés par l'issue. */
  domains: string[];
  assignees: Username[];
  author: Username | null;
  milestone: MilestoneRef | null;
  created_at: string;
  updated_at: string;
  closed_at: string | null;
  /** Dernière activité : issue ou merge request liée, la plus récente des deux. */
  last_activity_at: string;
  /** Jours sans activité, seulement pour une issue « doing » qui dépasse le seuil ; sinon null. */
  stale_days: number | null;
  notes_count: number;
  /** Cases à cocher de la description. */
  tasks: { done: number; total: number } | null;
  /** iid des merge requests ouvertes qui ferment cette issue. */
  merge_requests: number[];
  web_url: string;
}

export interface Note {
  id: number;
  author: Username;
  author_name: string;
  /** Markdown. */
  body: string;
  created_at: string;
  /**
   * Écrit depuis le tableau de bord. GitLab l'attribue au robot du token ; `author` est la personne qui l'a
   * signé, et `body` le texte sans la signature.
   */
  via_dashboard: boolean;
}

/** Un commentaire sur une tâche, en Markdown ; 5 000 caractères au plus. */
export interface CommentRequest {
  text: string;
}

export interface IssueDetail extends Issue {
  /** Markdown, éventuellement vide. */
  description: string;
  /** Commentaires humains, du plus ancien au plus récent (notes système exclues). */
  notes: Note[];
}

export interface MergeRequest {
  iid: number;
  title: string;
  author: Username;
  reviewers: Username[];
  approved_by: Username[];
  draft: boolean;
  created_at: string;
  updated_at: string;
  /** Ouverte, pas en brouillon, sans approbation d'un autre membre que l'auteur. */
  waiting_review: boolean;
  /** Heures d'attente si waiting_review, sinon null. */
  waiting_hours: number | null;
  /** waiting_review et attente supérieure au seuil (48 h par défaut). */
  overdue: boolean;
  /** iid des issues que cette merge request ferme. */
  closes: number[];
  source_branch: string;
  pipeline_status: string | null;
  web_url: string;
}

export interface Deadline {
  key: string;
  title: string;
  short_title: string;
  /** Lundi de la semaine de l'échéance. */
  week_of: string;
  /** Date visée par le compte à rebours : week_of, ou la date exacte si elle est connue. */
  target_date: string;
  /** Jours restants, fuseau Europe/Paris. Négatif si passée. */
  days_left: number;
  past: boolean;
  /** Rang parmi les échéances à préparer (1 à 5), null pour celles hors compte. */
  night: number | null;
  milestone: {
    id: number;
    title: string;
    web_url: string;
    total: number;
    closed: number;
    doing: number;
    todo: number;
  } | null;
}

export interface Pipeline {
  id: number;
  status: string;
  ref: string;
  sha: string;
  created_at: string;
  web_url: string;
}

export interface Playable {
  /** Règle configurée. */
  rule: "pipeline" | "tag" | "commit";
  /** Ce qui est réellement affiché. « none » si le dépôt est vide. */
  source: "pipeline" | "tag" | "commit" | "none";
  /** Pourquoi source diffère de rule, sinon null. */
  fallback_reason: "no_pipeline" | "no_successful_pipeline" | "no_tag" | null;
  sha: string | null;
  short_sha: string | null;
  title: string | null;
  author_name: string | null;
  committed_at: string | null;
  tag: string | null;
  web_url: string | null;
  /**
   * Adresse de l'aperçu web du jeu (le jeu dans le navigateur, publié par le repo du jeu), si elle est
   * configurée. C'est toujours la dernière version publiée de la branche par défaut.
   */
  play_url: string | null;
}

export type Attention =
  | { kind: "mr_waiting"; mr: number; hours: number; author: Username; reviewers: Username[] }
  | { kind: "issue_stale"; issue: number; days: number; assignees: Username[] }
  | { kind: "member_idle"; member: Username; available_todo: number }
  | { kind: "needs_triage"; issue: number }
  | { kind: "inconsistent"; issue: number; flag: IssueFlag }
  | { kind: "pipeline_failed"; pipeline_id: number; ref: string; web_url: string };

export type ActivityKind =
  | "issue_opened"
  | "issue_closed"
  | "issue_reopened"
  | "mr_opened"
  | "mr_merged"
  | "mr_closed"
  | "mr_approved"
  | "commented"
  | "pushed"
  | "joined"
  | "other";

export interface Activity {
  id: string;
  at: string;
  actor: Username | null;
  actor_name: string | null;
  kind: ActivityKind;
  target: {
    type: "issue" | "merge_request" | "branch" | "project" | "milestone";
    iid: number | null;
    title: string | null;
    web_url: string | null;
  } | null;
  /** Précision libre, par exemple « 2 commits sur feat/14-poursuite ». */
  detail: string | null;
}

export interface SyncStatus {
  mode: "webhook" | "polling";
  ok: boolean;
  last_success_at: string | null;
  last_error: string | null;
  last_webhook_at: string | null;
}

export interface Snapshot {
  /** Augmente à chaque changement de contenu. */
  version: number;
  generated_at: string;
  sync: SyncStatus;
  project: { name: string; path: string; web_url: string; default_branch: string };
  settings: {
    done_window_days: number;
    stale_days: number;
    review_hours: number;
    /** Noms des labels de colonne dans GitLab. */
    column_labels: { idea: string; todo: string; doing: string };
    /** Salons Discord où le bot publie, sans le « # ». */
    channels: { board: string; code: string; announcements: string };
    /**
     * Horaires des automatisations, à l'heure locale du projet : jour (« lundi ») et heure (« HH:MM ») du récap,
     * seuils des rappels d'échéance en jours (du plus lointain au plus proche) et leur heure. L'heure des
     * relances quotidiennes est dans `automations.nudge_time`.
     */
    schedule: { recap_day: string; recap_time: string; deadline_days: number[]; deadline_time: string };
  };
  members: Member[];
  domains: Domain[];
  /** Ce que l'organisation attend et que GitLab n'a pas encore. */
  setup: { missing_labels: string[]; missing_milestones: string[] };
  capabilities: Capabilities;
  automations: Automations;
  deadlines: Deadline[];
  /** Toutes les issues du projet, ouvertes et fermées. */
  issues: Issue[];
  /** Merge requests ouvertes. */
  merge_requests: MergeRequest[];
  /** Derniers pipelines de la branche par défaut, du plus récent au plus ancien. */
  pipelines: Pipeline[];
  playable: Playable;
  attention: Attention[];
  /** Événements récents, du plus récent au plus ancien. */
  activity: Activity[];
}

export interface Capabilities {
  /** Le token du serveur peut-il écrire dans GitLab (portée `api`) ? Vérifié au démarrage puis périodiquement. */
  write: boolean;
  /** Pourquoi l'écriture est impossible, en français ; null si elle est possible. */
  write_reason: string | null;
  /**
   * Le serveur peut-il proposer une modification du registre de l'IA (une branche et une merge request dans le
   * dépôt du jeu) ? Il lui faut la portée `api` et au moins le rôle Developer dans le projet.
   */
  registry_write: boolean;
  /** Pourquoi il ne le peut pas, en français ; null s'il le peut. */
  registry_reason: string | null;
  bot: {
    /** Un jeton de bot est configuré. */
    enabled: boolean;
    /** Le bot est connecté à Discord en ce moment. */
    connected: boolean;
    /** Nom du serveur Discord, s'il est connecté. */
    guild: string | null;
    /** Membres dont le compte Discord est relié à leur compte GitLab. */
    linked: Username[];
  };
}

/** Ce que les automatisations (phase 3) ont envoyé dans Discord et ce qu'elles enverront. */
export type AutomationKind = "recap" | "deadline" | "review" | "stale";

export interface AutomationItem {
  kind: AutomationKind;
  /** Lisible tel quel : « Récap du lundi », « Rappel J-7 · Remise du CdST », « Relance de relecture · !7 ». */
  label: string;
  /** Date prévue (à venir) ou date d'envoi (déjà parti). */
  at: string;
  /** Nom du salon Discord, sans le « # ». */
  channel: string;
}

export interface Automations {
  /** Les automatisations peuvent-elles envoyer quelque chose (bot connecté, salons trouvés) ? */
  enabled: boolean;
  /** Pourquoi rien ne partira, en français ; null si tout va bien. */
  reason: string | null;
  /** Récap et rappels d'échéance prévus, le plus proche d'abord (six au plus). */
  upcoming: AutomationItem[];
  /** Derniers envois, le plus récent d'abord (huit au plus). */
  recent: AutomationItem[];
  /** Heure locale (« HH:MM ») de la vérification quotidienne des relectures en retard et des tâches dormantes. */
  nudge_time: string;
}

export type AiLevel = "N1" | "N2" | "N3" | "N4";

/** Une ligne valide du registre d'usage de l'IA du dépôt du jeu. */
export interface AiSession {
  /** Numéro de la ligne dans le fichier (la première ligne est 1). */
  line: number;
  /** Jour de la session, « AAAA-MM-JJ ». */
  date: string;
  /** Personnes citées, telles qu'écrites dans le fichier. */
  humans: string[];
  /** Celles qui correspondent à un membre du projet (prénom ou compte GitLab, casse ignorée). */
  members: Username[];
  tool: string;
  level: AiLevel;
  /** Fichiers ou assets cités, sans les accents graves. */
  files: string[];
  /** Premier dossier de chaque fichier cité, sans doublon (« src », « assets », « docs »…). */
  modules: string[];
  /** Ce que l'IA a fait. */
  did: string;
  /**
   * Ce que l'IA a constaté : ce qu'elle a vu la personne faire pendant la session (décisions, essais, défauts
   * signalés). Écrit par l'IA. Vide dans l'ancien format du registre, à huit colonnes.
   */
  observed: string;
  /** Ce que l'humain a vérifié ou modifié : écrit par la personne concernée, et par elle seule. */
  checked: string;
  /** Lien vers le journal de la session ; l'adresse est absolue (page du fichier dans GitLab) ou nulle. */
  journal: { label: string; url: string | null } | null;
  /** La colonne « vérifié » attend encore la personne : elle est vide, ou dit « à compléter ». */
  pending: boolean;
  /** Ce qu'une merge request encore ouverte propose pour cette colonne ; null s'il n'y en a pas. */
  proposal: AiProposal | null;
}

export interface AiProposal {
  text: string;
  mr_iid: number;
  mr_url: string;
}

/** Ce qu'une personne déclare avoir vérifié, pour une ligne du registre où elle est citée. */
export interface RegistryRequest {
  /** Numéro de la ligne dans le fichier (`AiSession.line`). */
  line: number;
  /** Le contenu de la colonne tel qu'il était affiché : s'il a changé entre-temps, rien n'est écrit. */
  expected: string;
  /** Une seule ligne, sans « | », 600 caractères au plus. */
  text: string;
}

export interface AiLogProblem {
  line: number;
  /** En français : « 6 colonnes au lieu de 8 », « niveau inconnu : N5 », « date illisible »… */
  reason: string;
  /** La ligne telle qu'elle est dans le fichier (coupée à 300 caractères). */
  text: string;
}

/** Commit de la branche par défaut dont le titre contient le marqueur « [IA] ». */
export interface AiCommit {
  sha: string;
  title: string;
  author_name: string;
  author: Username | null;
  at: string;
  web_url: string;
}

export interface AiLog {
  /**
   * ok      : le fichier existe et a été lu (il peut ne contenir aucune session) ;
   * missing : le fichier n'existe pas dans le dépôt du jeu ;
   * error   : GitLab n'a pas pu être lu ; `sessions` garde la dernière lecture réussie, s'il y en a une.
   */
  status: "ok" | "missing" | "error";
  /** Chemin du fichier dans le dépôt du jeu et branche lue. */
  path: string;
  ref: string;
  /** Page du fichier dans GitLab ; null s'il n'existe pas. */
  web_url: string | null;
  fetched_at: string | null;
  sessions: AiSession[];
  /** Lignes du tableau qui n'ont pas pu être lues. Elles ne bloquent pas les autres. */
  problems: AiLogProblem[];
  /** Les plus récents d'abord ; au plus les 200 derniers commits de la branche sont examinés. */
  commits: AiCommit[];
  /** Marqueur cherché dans le titre des commits (« [IA] »). */
  commit_marker: string;
  /** Les neuf colonnes attendues, dans l'ordre, pour rappeler le format quand le fichier manque. */
  expected_columns: string[];
}

/**
 * Une tâche peut avoir plusieurs personnes. « take » ajoute l'auteur de l'action à celles qui y sont déjà :
 * personne n'est jamais retiré par quelqu'un qui prend une tâche.
 */
export interface MoveRequest {
  column: ColumnKey;
  /**
   * Pour « doing » seulement : la personne à ajouter (les autres restent). Absent = garder les personnes déjà
   * assignées, ou assigner l'auteur de l'action si personne ne l'est. Ignoré pour les autres colonnes, qui
   * retirent toute assignation (« done » excepté : fermer ne change pas l'assignation).
   */
  assignee?: Username | null;
}

export interface LeaveRequest {
  /**
   * La personne à retirer ; absent = l'auteur de l'action. Les autres restent. Si c'était la dernière d'une
   * tâche « En cours », la tâche repart dans « À faire ». Si la personne n'est pas sur la tâche : sans effet.
   */
  assignee?: Username | null;
}

export interface IdeaRequest {
  /** Titre. Un « #domaine » final, s'il correspond à un domaine connu, devient le label de domaine. */
  text: string;
  /** Domaine explicite ; prioritaire sur un « #domaine » final. */
  domain?: string | null;
}

/** Une tâche créée directement, sans passer par la colonne des idées. */
export interface TaskRequest {
  /** Titre. Un « #domaine » final, s'il correspond à un domaine connu, devient le label de domaine. */
  text: string;
  /** Domaine explicite ; prioritaire sur un « #domaine » final. */
  domain?: string | null;
  /** Colonne de départ ; « todo » par défaut. */
  column?: "idea" | "todo";
  /** Clé d'une échéance du calendrier (`Deadline.key`) : l'issue reçoit le jalon GitLab de cette échéance. */
  deadline?: string | null;
  /** Critère de fin, en une phrase : il est écrit en tête de la description, après « Fini quand : ». */
  done_when?: string | null;
}

/**
 * Domaine et échéance d'une issue existante. Un champ absent n'est pas modifié ; un champ à null est retiré.
 * Le domaine choisi remplace tous les labels de domaine que porte l'issue.
 */
export interface EditRequest {
  domain?: string | null;
  /** Clé d'une échéance du calendrier (`Deadline.key`). */
  deadline?: string | null;
}

export interface SetupRequest {
  labels: boolean;
  milestones: boolean;
}

export interface ActionResult {
  /** L'issue relue dans GitLab après l'écriture. */
  issue: Issue;
  /** Version de l'instantané qui contient déjà le changement. */
  version: number;
}

export interface SetupResult {
  created_labels: string[];
  created_milestones: string[];
  failed: { name: string; detail: string }[];
  version: number;
}

/**
 * invalid      : requête incorrecte (titre vide, colonne, domaine ou compte inconnu)     -> 400
 * read_only    : le token du serveur ne peut pas écrire                                  -> 403
 * forbidden    : origine refusée                                                         -> 403
 * not_found    : l'issue n'existe pas                                                    -> 404
 * setup_needed : les labels de colonne n'existent pas encore dans GitLab                 -> 409
 * gitlab       : GitLab a refusé ou n'a pas répondu                                      -> 502
 */
export type ActionErrorCode = "invalid" | "read_only" | "forbidden" | "not_found" | "setup_needed" | "gitlab";

export interface ActionError {
  detail: string;
  code: ActionErrorCode;
}

export interface StreamEvent {
  type: "hello" | "changed";
  version: number;
  /** Nouveaux événements depuis le message précédent, pour les notifications à l'écran. */
  activity: Activity[];
}
