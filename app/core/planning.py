"""Ce qu'une action doit écrire dans GitLab. Fonctions pures : ni réseau, ni horloge implicite.

Chaque action se traduit au plus par une requête : une modification d'issue, une création d'issue, ou les
créations de labels et de jalons de la mise en place.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Literal
from zoneinfo import ZoneInfo

from app.config import DeadlineConfig, ProjectConfig
from app.core.calendar import is_past, match_milestone, target_date
from app.core.columns import ColumnLabels, classify, normalize_label
from app.core.models import ColumnKey

MAX_TITLE = 255
MAX_DONE_WHEN = 300

# Couleurs des labels de colonne créés par la mise en place (les domaines ont la leur dans la config).
COLUMN_LABEL_COLORS: dict[ColumnKey, str] = {"idea": "#A6A7AE", "todo": "#5D6170", "doing": "#7C9BFF"}
COLUMN_LABEL_DESCRIPTIONS: dict[ColumnKey, str] = {
    "idea": "Tableau de bord : une envie, pas encore décidée",
    "todo": "Tableau de bord : décidé, personne dessus",
    "doing": "Tableau de bord : quelqu'un travaille dessus",
}


class PlanningError(Exception):
    """Action impossible telle que demandée. `code` reprend les codes d'erreur du contrat."""

    def __init__(self, code: Literal["invalid"], detail: str) -> None:
        super().__init__(detail)
        self.code = code
        self.detail = detail


# --- Déplacement d'une issue ------------------------------------------------------------------------


@dataclass(frozen=True)
class MovePlan:
    """Modification à faire. `assignees` vaut None quand l'assignation ne change pas."""

    add_labels: list[str] = field(default_factory=list)
    remove_labels: list[str] = field(default_factory=list)
    assignees: list[str] | None = None
    state_event: Literal["close", "reopen"] | None = None

    @property
    def is_noop(self) -> bool:
        return not (self.add_labels or self.remove_labels or self.state_event) and self.assignees is None


def plan_move(
    *,
    labels: Sequence[str],
    assignees: Sequence[str],
    closed: bool,
    target: ColumnKey,
    actor: str,
    assignee: str | None,
    column_labels: ColumnLabels,
    label_names: Mapping[str, str] | None = None,
) -> MovePlan:
    """Calcule la modification qui place l'issue dans la colonne `target`.

    Règles (voir `docs/UX.md` §7.2) :
    - « idea » et « todo » : le label de la colonne seul, plus aucune personne assignée ;
    - « doing » : le label de la colonne seul ; avec `assignee`, cette personne **rejoint** celles qui ont
      déjà la tâche (personne n'est retiré) ; sans `assignee`, les personnes déjà assignées, ou l'auteur de
      l'action s'il n'y a personne ;
    - « done » : fermer l'issue, sans toucher aux labels ni à l'assignation ;
    - depuis une issue fermée vers une autre colonne : la rouvrir, avec les labels de la colonne d'arrivée.

    Si l'issue est déjà dans l'état voulu, le plan est vide : rien à écrire.
    `label_names` donne le nom exact des labels existants dans GitLab (clé : forme normalisée), pour
    réutiliser leur graphie plutôt que celle de la configuration.
    """
    current_assignees = list(assignees)
    if target == "done":
        return MovePlan(state_event=None if closed else "close")

    add_labels, remove_labels = _column_label_changes(labels, target, column_labels, label_names)

    new_assignees: list[str] | None
    if target in ("idea", "todo"):
        new_assignees = [] if current_assignees else None
    elif assignee is not None:
        new_assignees = None if assignee in current_assignees else [*current_assignees, assignee]
    else:
        new_assignees = None if current_assignees else [actor]

    return MovePlan(
        add_labels=add_labels,
        remove_labels=remove_labels,
        assignees=new_assignees,
        state_event="reopen" if closed else None,
    )


def plan_leave(
    *,
    labels: Sequence[str],
    assignees: Sequence[str],
    closed: bool,
    person: str,
    column_labels: ColumnLabels,
    label_names: Mapping[str, str] | None = None,
) -> MovePlan:
    """Retire `person` d'une issue, sans toucher aux autres personnes.

    Si elle était la dernière et que la tâche était « En cours », la tâche repart dans « À faire » dans la
    même modification : une tâche en cours a toujours quelqu'un. Si la personne n'est pas sur la tâche,
    le plan est vide.
    """
    current_assignees = list(assignees)
    if person not in current_assignees:
        return MovePlan()
    remaining = [someone for someone in current_assignees if someone != person]
    if remaining or closed:
        return MovePlan(assignees=remaining)
    column = current_column(
        labels=labels, assignees=current_assignees, closed=closed, column_labels=column_labels
    )
    if column != "doing":
        return MovePlan(assignees=[])
    add_labels, remove_labels = _column_label_changes(labels, "todo", column_labels, label_names)
    return MovePlan(add_labels=add_labels, remove_labels=remove_labels, assignees=[])


def _column_label_changes(
    labels: Sequence[str],
    target: ColumnKey,
    column_labels: ColumnLabels,
    label_names: Mapping[str, str] | None,
) -> tuple[list[str], list[str]]:
    """Labels à ajouter et à retirer pour que l'issue ne porte que le label de la colonne `target`."""
    wanted: dict[ColumnKey, str] = {
        "idea": column_labels.idea,
        "todo": column_labels.todo,
        "doing": column_labels.doing,
    }
    target_label = wanted[target]
    other_labels = {normalize_label(name) for key, name in wanted.items() if key != target}
    present = {normalize_label(label) for label in labels}
    names = label_names or {}
    add_labels = (
        []
        if normalize_label(target_label) in present
        else [names.get(normalize_label(target_label), target_label)]
    )
    remove_labels = [label for label in labels if normalize_label(label) in other_labels]
    return add_labels, remove_labels


def current_column(
    *, labels: Sequence[str], assignees: Sequence[str], closed: bool, column_labels: ColumnLabels
) -> ColumnKey:
    column, _ = classify(
        closed=closed, labels=labels, has_assignee=bool(assignees), column_labels=column_labels
    )
    return column


def move_payload(plan: MovePlan, user_ids: Mapping[str, int]) -> dict[str, Any]:
    """Corps de la requête PUT. Une assignation vide s'écrit [0] : c'est ainsi que GitLab désassigne."""
    payload: dict[str, Any] = {}
    if plan.add_labels:
        payload["add_labels"] = ",".join(plan.add_labels)
    if plan.remove_labels:
        payload["remove_labels"] = ",".join(plan.remove_labels)
    if plan.assignees is not None:
        missing = [person for person in plan.assignees if person not in user_ids]
        if missing:
            raise PlanningError("invalid", f"Compte GitLab inconnu dans le projet : {', '.join(missing)}.")
        payload["assignee_ids"] = [user_ids[person] for person in plan.assignees] or [0]
    if plan.state_event is not None:
        payload["state_event"] = plan.state_event
    return payload


# --- Création d'une idée ----------------------------------------------------------------------------

_TRAILING_TAG = re.compile(r"^(?P<title>.*?)\s*#(?P<tag>[^\s#]+)\s*$", re.DOTALL)


@dataclass(frozen=True)
class IdeaPlan:
    title: str
    domain: str | None


def parse_idea(text: str, domains: Iterable[str], explicit_domain: str | None = None) -> IdeaPlan:
    """Titre et domaine d'une idée notée en une ligne.

    Un « #domaine » final, s'il désigne un domaine connu, devient le domaine et disparaît du titre. Un domaine
    donné explicitement l'emporte. Un « #mot » final qui n'est pas un domaine reste dans le titre.
    """
    known = {normalize_label(d): d for d in domains}
    title = " ".join(text.split())
    domain: str | None = None

    match = _TRAILING_TAG.match(title)
    if match and normalize_label(match.group("tag")) in known:
        domain = known[normalize_label(match.group("tag"))]
        title = match.group("title").strip()

    if explicit_domain is not None and explicit_domain.strip():
        normalized = normalize_label(explicit_domain.lstrip("#"))
        if normalized not in known:
            raise PlanningError("invalid", f"Domaine inconnu : « {explicit_domain} ».")
        domain = known[normalized]

    if not title:
        raise PlanningError("invalid", "Le titre est vide.")
    if len(title) > MAX_TITLE:
        raise PlanningError("invalid", f"Le titre dépasse {MAX_TITLE} caractères.")
    return IdeaPlan(title=title, domain=domain)


def idea_description(actor: str, source: Literal["dashboard", "discord"]) -> str:
    where = "depuis Discord" if source == "discord" else "depuis le tableau de bord"
    return f"Proposée par @{actor} {where}."


# --- Création d'une tâche complète --------------------------------------------------------------------

_DONE_WHEN_PREFIX = re.compile(r"^\**\s*fini quand\s*:?\s*\**\s*:?\s*", re.IGNORECASE)


def clean_done_when(text: str | None) -> str | None:
    """Le critère de fin, sur une ligne ; None s'il est vide. Un « Fini quand : » tapé en tête est retiré."""
    if text is None:
        return None
    cleaned = _DONE_WHEN_PREFIX.sub("", " ".join(text.split()))
    if not cleaned:
        return None
    if len(cleaned) > MAX_DONE_WHEN:
        raise PlanningError("invalid", f"« Fini quand » dépasse {MAX_DONE_WHEN} caractères.")
    return cleaned


def task_description(
    actor: str,
    source: Literal["dashboard", "discord"],
    *,
    column: Literal["idea", "todo"],
    done_when: str | None = None,
) -> str:
    """Description d'une issue créée par l'outil : le critère de fin, puis qui l'a créée et d'où."""
    signature = idea_description(actor, source)
    if column == "todo":
        signature = signature.replace("Proposée par", "Créée par", 1)
    return f"**Fini quand :** {done_when}\n\n{signature}" if done_when else signature


# --- Commentaires --------------------------------------------------------------------------------------

MAX_COMMENT = 5000
_SIGNATURE = re.compile(
    r"\A\*\*(?P<name>[^*\n]+)\*\* \(`(?P<username>[^`\s]+)`\), depuis le tableau de bord :\n\n(?P<text>.*)\Z",
    re.DOTALL,
)
_FENCE = re.compile(r"^\s*(```|~~~)")
_QUICK_ACTION = re.compile(r"^(\s*)/")


def clean_comment(text: str) -> str:
    """Le texte d'un commentaire, sans espaces autour, ni vide ni trop long. Les sauts de ligne restent."""
    cleaned = text.replace("\r\n", "\n").strip()
    if not cleaned:
        raise PlanningError("invalid", "Le commentaire est vide.")
    if len(cleaned) > MAX_COMMENT:
        raise PlanningError("invalid", f"Le commentaire dépasse {MAX_COMMENT} caractères.")
    return cleaned


def neutralize_quick_actions(text: str) -> str:
    """Empêche GitLab d'exécuter une ligne qui commence par « / » comme une commande (`/close`…).

    Le commentaire part avec le token du serveur : une ligne « /close » fermerait la tâche à son nom. Une
    barre oblique inverse devant suffit, et Markdown l'efface à l'affichage. Les blocs de code ne sont
    pas touchés : GitLab n'y cherche pas de commandes.
    """
    lines, in_code = [], False
    for line in text.split("\n"):
        if _FENCE.match(line):
            in_code = not in_code
        elif not in_code:
            line = _QUICK_ACTION.sub(r"\1\\/", line, count=1)
        lines.append(line)
    return "\n".join(lines)


def comment_body(first_name: str, username: str, text: str) -> str:
    """Le commentaire tel qu'il part dans GitLab : signé, puisque GitLab l'attribue au robot du token."""
    return f"**{first_name}** (`{username}`), depuis le tableau de bord :\n\n{neutralize_quick_actions(text)}"


def signed_comment(body: str) -> tuple[str, str] | None:
    """(compte, texte) d'un commentaire écrit depuis le tableau de bord, ou None pour un autre commentaire."""
    match = _SIGNATURE.match(body)
    return (match["username"], match["text"]) if match else None


# --- Domaine et échéance d'une issue existante --------------------------------------------------------


class Keep(Enum):
    """« Ne pas toucher » : à distinguer de None, qui veut dire « retirer »."""

    KEEP = "keep"


KEEP = Keep.KEEP


def plan_edit(
    *,
    labels: Sequence[str],
    milestone_id: int | None,
    domains: Iterable[str],
    label_names: Mapping[str, str],
    domain: str | Keep | None = KEEP,
    new_milestone_id: int | Keep | None = KEEP,
) -> dict[str, Any]:
    """Charge utile qui change le domaine et l'échéance d'une issue ; vide si rien ne change.

    Le domaine choisi remplace tous les labels de domaine que porte l'issue ; None les retire. Les labels de
    colonne et les autres labels ne bougent pas. Pour l'échéance, None retire le jalon.
    """
    payload: dict[str, Any] = {}

    if domain is not KEEP:
        known = {normalize_label(d): d for d in domains}
        wanted: str | None = None
        if domain is not None:
            normalized = normalize_label(domain.lstrip("#"))
            if normalized not in known:
                raise PlanningError("invalid", f"Domaine inconnu : « {domain} ».")
            wanted = normalized
        carried = [label for label in labels if normalize_label(label) in known]
        remove = [label for label in carried if normalize_label(label) != wanted]
        if wanted is not None and not any(normalize_label(label) == wanted for label in carried):
            payload["add_labels"] = label_names.get(wanted, known[wanted])
        if remove:
            payload["remove_labels"] = ",".join(remove)

    if new_milestone_id is not KEEP and new_milestone_id != milestone_id:
        # GitLab retire le jalon quand on lui envoie 0.
        payload["milestone_id"] = new_milestone_id if new_milestone_id is not None else 0

    return payload


# --- Mise en place --------------------------------------------------------------------------------


@dataclass(frozen=True)
class LabelToCreate:
    name: str
    color: str
    description: str


@dataclass(frozen=True)
class MilestoneToCreate:
    title: str
    due_date: str
    description: str


@dataclass(frozen=True)
class SetupPlan:
    labels: list[LabelToCreate]
    milestones: list[MilestoneToCreate]


def _milestone_description(deadline: DeadlineConfig) -> str:
    return f"Échéance du calendrier officiel : semaine du {deadline.week_of.strftime('%d/%m/%Y')}."


def plan_setup(
    *,
    raw_labels: Sequence[Mapping[str, Any]],
    raw_milestones: Sequence[Mapping[str, Any]],
    config: ProjectConfig,
    now: datetime,
    labels: bool,
    milestones: bool,
) -> SetupPlan:
    """Labels (colonnes puis domaines) et jalons (échéances à venir) qui manquent dans GitLab."""
    tz = ZoneInfo(config.project.timezone)
    to_create_labels: list[LabelToCreate] = []
    if labels:
        existing = {normalize_label(str(label.get("name", ""))) for label in raw_labels}
        expected: list[LabelToCreate] = [
            LabelToCreate(
                config.columns.idea, COLUMN_LABEL_COLORS["idea"], COLUMN_LABEL_DESCRIPTIONS["idea"]
            ),
            LabelToCreate(
                config.columns.todo, COLUMN_LABEL_COLORS["todo"], COLUMN_LABEL_DESCRIPTIONS["todo"]
            ),
            LabelToCreate(
                config.columns.doing, COLUMN_LABEL_COLORS["doing"], COLUMN_LABEL_DESCRIPTIONS["doing"]
            ),
            *(LabelToCreate(d.name, d.color, f"Domaine : {d.name}") for d in config.domains),
        ]
        to_create_labels = [label for label in expected if normalize_label(label.name) not in existing]

    to_create_milestones: list[MilestoneToCreate] = []
    if milestones:
        for deadline in sorted(config.deadlines, key=target_date):
            if is_past(deadline, now, tz) or match_milestone(deadline, raw_milestones) is not None:
                continue
            to_create_milestones.append(
                MilestoneToCreate(
                    title=deadline.milestone_title or deadline.title,
                    due_date=target_date(deadline).isoformat(),
                    description=_milestone_description(deadline),
                )
            )
    return SetupPlan(labels=to_create_labels, milestones=to_create_milestones)


def missing_labels(raw_labels: Sequence[Mapping[str, Any]], wanted: Iterable[str]) -> list[str]:
    """Labels attendus absents de GitLab (comparaison tolérante)."""
    existing = {normalize_label(str(label.get("name", ""))) for label in raw_labels}
    return [name for name in wanted if normalize_label(name) not in existing]


def label_names_by_key(raw_labels: Sequence[Mapping[str, Any]]) -> dict[str, str]:
    return {normalize_label(str(label.get("name", ""))): str(label.get("name", "")) for label in raw_labels}


# --- Droits du token ------------------------------------------------------------------------------

READ_ONLY_SCOPE = (
    "Le token du serveur est en lecture seule (portée « api » manquante) : les actions sont désactivées."
)


def assess_token(info: Mapping[str, Any] | None) -> tuple[bool, str | None]:
    """Le token permet-il d'écrire ? Réponse de `GET /personal_access_tokens/self`, ou None si illisible."""
    if not info:
        return False, "Impossible de vérifier les droits du token du serveur : les actions sont désactivées."
    if info.get("revoked") or info.get("active") is False:
        return False, "Le token du serveur est révoqué ou expiré : les actions sont désactivées."
    scopes = {str(scope) for scope in info.get("scopes") or []}
    if "api" not in scopes:
        return False, READ_ONLY_SCOPE
    return True, None


# --- Rôle du token dans le projet ---------------------------------------------------------------------

DEVELOPER_LEVEL = 30
ROLE_NAMES = {10: "Guest", 15: "Planner", 20: "Reporter", 30: "Developer", 40: "Maintainer", 50: "Owner"}


def assess_registry_access(
    project: Mapping[str, Any] | None, *, can_write: bool, write_reason: str | None
) -> tuple[bool, str | None]:
    """Le serveur peut-il créer une branche et une merge request dans le dépôt ? (oui ou non, raison).

    Il faut pouvoir écrire par l'API (`can_write`) et avoir au moins le rôle Developer dans le projet. Le rôle
    est lu dans la fiche du projet, que GitLab renvoie avec les droits du compte qui la demande.
    """
    if not can_write:
        return False, write_reason or "Le token du serveur ne peut pas écrire dans GitLab."
    permissions = (project or {}).get("permissions") or {}
    levels = [
        int(access["access_level"])
        for access in (permissions.get("project_access"), permissions.get("group_access"))
        if isinstance(access, Mapping) and access.get("access_level") is not None
    ]
    if not levels:
        return False, "Le rôle du token du serveur dans le projet n'a pas pu être lu."
    level = max(levels)
    if level >= DEVELOPER_LEVEL:
        return True, None
    role = ROLE_NAMES.get(level, str(level))
    return False, (
        f"Le token du serveur a le rôle « {role} ». Il faut le rôle « Developer » pour créer une branche "
        "et une merge request dans le dépôt du jeu."
    )
