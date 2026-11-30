"""Annonces de `#tableau` et mise en forme des messages. Fonctions pures, sans Discord.

Les annonces sont déduites de deux instantanés successifs : rien n'est annoncé au premier chargement.
Chaque issue annoncée garde un seul message, modifié ensuite (état, personne, bouton « Je prends »).
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Literal

from app.core.models import ColumnKey, Issue

EventKind = Literal["opened", "taken", "returned", "closed", "reopened"]

# Au-delà, un seul message résume les changements (remise à zéro du projet, import massif…).
MAX_POSTS = 8

COLUMN_TITLES: dict[ColumnKey, str] = {"idea": "Idée", "todo": "À faire", "doing": "En cours", "done": "Fait"}
COLUMN_COLORS: dict[ColumnKey, int] = {
    "idea": 0xA6A7AE,
    "todo": 0x5D6170,
    "doing": 0x7C9BFF,
    "done": 0x3FA16F,
}

# Limites de Discord.
TITLE_LIMIT = 256
DESCRIPTION_LIMIT = 4096
FIELD_LIMIT = 1024


@dataclass(frozen=True)
class IssueEvent:
    kind: EventKind
    iid: int
    people: tuple[str, ...] = ()  # « taken » : les personnes nouvellement assignées


@dataclass(frozen=True)
class Card:
    """Contenu d'un embed Discord."""

    title: str
    url: str | None = None
    header: str | None = None
    description: str | None = None
    color: int | None = None
    fields: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class MessageSpec:
    card: Card
    take_iid: int | None = None  # bouton « Je prends » sous le message


@dataclass
class NotificationPlan:
    posts: list[IssueEvent] = field(default_factory=list)  # nouveaux messages
    edits: list[tuple[int, IssueEvent | None]] = field(default_factory=list)  # messages suivis à modifier
    summarized: int = 0  # nombre d'annonces remplacées par un message de synthèse


# --- Déduire les annonces ---------------------------------------------------------------------------


def diff_issues(previous: Sequence[Issue] | None, current: Sequence[Issue]) -> list[IssueEvent]:
    """Événements entre deux instantanés : créée, prise ou rejointe par X, rendue, fermée, rouverte.

    Une issue donne au plus un événement ; une issue disparue n'en donne pas. Sans instantané précédent
    (premier chargement), il n'y a rien à annoncer.
    """
    if previous is None:
        return []
    before = {issue.iid: issue for issue in previous}
    events: list[IssueEvent] = []
    for issue in sorted(current, key=lambda i: i.iid):
        old = before.get(issue.iid)
        if old is None:
            if issue.column != "done":
                events.append(IssueEvent("opened", issue.iid, tuple(issue.assignees)))
            continue
        was_done, is_done = old.column == "done", issue.column == "done"
        if is_done and not was_done:
            events.append(IssueEvent("closed", issue.iid))
        elif was_done and not is_done:
            events.append(IssueEvent("reopened", issue.iid))
        elif not is_done:
            added = tuple(person for person in issue.assignees if person not in old.assignees)
            if added:
                events.append(IssueEvent("taken", issue.iid, added))
            elif old.column == "doing" and issue.column == "todo":
                events.append(IssueEvent("returned", issue.iid))
    return events


def _card_key(issue: Issue) -> tuple[object, ...]:
    """Ce qu'affiche un message : s'il change, le message est modifié."""
    return (
        issue.column,
        tuple(issue.assignees),
        issue.title,
        tuple(issue.domains),
        issue.milestone.title if issue.milestone else None,
    )


def plan_notifications(
    previous: Sequence[Issue] | None,
    current: Sequence[Issue],
    tracked: set[int],
    *,
    max_posts: int = MAX_POSTS,
) -> NotificationPlan:
    """Messages à publier et messages suivis à modifier.

    Un événement sur une issue déjà suivie modifie son message ; sinon il en publie un nouveau. Un message
    suivi est aussi modifié, sans annonce, quand ce qu'il affiche change (titre, colonne, domaine…).
    """
    plan = NotificationPlan()
    if previous is None:
        return plan
    events = diff_issues(previous, current)
    by_iid = {event.iid: event for event in events}
    for event in events:
        if event.iid in tracked:
            plan.edits.append((event.iid, event))
        else:
            plan.posts.append(event)

    before = {issue.iid: issue for issue in previous}
    for issue in sorted(current, key=lambda i: i.iid):
        old = before.get(issue.iid)
        if (
            issue.iid in tracked
            and issue.iid not in by_iid
            and old is not None
            and _card_key(old) != _card_key(issue)
        ):
            plan.edits.append((issue.iid, None))

    if len(plan.posts) > max_posts:
        plan.summarized, plan.posts = len(plan.posts), []
    return plan


# --- Mettre en forme --------------------------------------------------------------------------------

_MARKDOWN = re.compile(r"([\\*_~`|<>\[\]()#])")


def escape(text: str) -> str:
    """Neutralise la mise en forme Discord d'un texte venu de GitLab."""
    return _MARKDOWN.sub(r"\\\1", text)


def _clip(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def issue_url(base_url: str, iid: int) -> str:
    """Lien qui ouvre la tâche dans le tableau de bord."""
    return f"{base_url}/tableau?t={iid}"


def names(usernames: Sequence[str], first_name: Callable[[str], str]) -> str:
    people = [first_name(u) for u in usernames]
    if not people:
        return ""
    return people[0] if len(people) == 1 else ", ".join(people[:-1]) + " et " + people[-1]


def takeable(issue: Issue) -> bool:
    """« Je prends » : sur les tâches « À faire » sans personne (docs/UX.md §4.2)."""
    return issue.column == "todo" and not issue.assignees


def headline(issue: Issue, event: IssueEvent | None, first_name: Callable[[str], str]) -> str:
    """Première ligne du message : l'événement, ou à défaut l'état de la tâche."""
    if event is not None:
        if event.kind == "opened":
            return "Nouvelle idée" if issue.column == "idea" else "Nouvelle tâche"
        if event.kind == "taken":
            # Quelqu'un était déjà dessus : la personne rejoint la tâche, elle ne la prend à personne.
            joined = any(person not in event.people for person in issue.assignees)
            return f"{'Rejointe' if joined else 'Prise'} par {names(event.people, first_name)}"
        if event.kind == "returned":
            return "Revenue dans À faire"
        if event.kind == "closed":
            return "Terminée"
        return "Rouverte"
    if issue.column == "done":
        return "Terminée"
    if takeable(issue):
        return "À prendre"
    return COLUMN_TITLES[issue.column]


def state_line(issue: Issue, first_name: Callable[[str], str]) -> str:
    column = f"**{COLUMN_TITLES[issue.column]}**"
    people = escape(names(issue.assignees, first_name))
    if issue.column in ("todo", "doing"):
        return f"{column} · {people or 'personne dessus'}"
    return f"{column} · {people}" if people else column


def issue_message(
    issue: Issue,
    *,
    event: IssueEvent | None,
    full: bool,
    first_name: Callable[[str], str],
    base_url: str,
) -> MessageSpec:
    """Message d'une issue. `full` : carte complète (nouvelle issue) ; sinon une ligne courte."""
    fields: list[tuple[str, str]] = []
    if full:
        if issue.domains:
            fields.append(("Domaine", _clip(escape(", ".join(issue.domains)), FIELD_LIMIT)))
        if issue.milestone:
            fields.append(("Échéance", _clip(escape(issue.milestone.title), FIELD_LIMIT)))
    card = Card(
        title=_clip(f"#{issue.iid} · {issue.title}", TITLE_LIMIT),
        url=issue_url(base_url, issue.iid),
        header=headline(issue, event, first_name),
        description=state_line(issue, first_name),
        color=COLUMN_COLORS[issue.column],
        fields=tuple(fields),
    )
    return MessageSpec(card=card, take_iid=issue.iid if takeable(issue) else None)


def summary_text(count: int, base_url: str) -> str:
    return f"{count} changements d'un coup dans GitLab : le détail est sur le tableau, {base_url}/tableau"


def task_lines(
    issues: Sequence[Issue],
    *,
    first_name: Callable[[str], str],
    base_url: str,
    show_people: bool = True,
) -> list[str]:
    lines = []
    for issue in issues:
        link = f"[#{issue.iid}]({issue_url(base_url, issue.iid)})"
        title = escape(_clip(issue.title, 90))
        people = escape(names(issue.assignees, first_name)) if show_people else ""
        lines.append(f"• {link} {title}" + (f" — {people}" if people else ""))
    return lines


def task_list(
    issues: Sequence[Issue],
    *,
    title: str,
    first_name: Callable[[str], str],
    base_url: str,
    show_people: bool = True,
    empty: str = "Rien ici pour l'instant.",
) -> Card:
    """Liste compacte : « En cours », « À faire », puis le nombre d'idées, coupée à la limite de Discord."""
    sections: list[str] = []
    for column in ("doing", "todo"):
        selected = sorted((i for i in issues if i.column == column), key=lambda i: i.iid)
        if selected:
            lines = task_lines(selected, first_name=first_name, base_url=base_url, show_people=show_people)
            sections.append(f"**{COLUMN_TITLES[column]}** ({len(selected)})\n" + "\n".join(lines))
    ideas = sum(1 for i in issues if i.column == "idea")
    if ideas:
        sections.append(f"**Idées** : {ideas}, à trier sur le [tableau]({base_url}/tableau).")
    description = "\n\n".join(sections) or empty
    if len(description) > DESCRIPTION_LIMIT:
        cut = description[: DESCRIPTION_LIMIT - 80].rsplit("\n", 1)[0]
        description = cut + f"\n… la suite sur le [tableau]({base_url}/tableau)."
    return Card(title=_clip(title, TITLE_LIMIT), url=f"{base_url}/tableau", description=description)
