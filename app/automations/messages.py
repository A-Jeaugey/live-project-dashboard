"""Texte des messages des automatisations. Fonctions pures, sans Discord : elles rendent un `Outgoing`.

Ton : neutre, tutoiement. Seules les relances mentionnent quelqu'un, et seulement une personne dont on
attend quelque chose et dont le compte Discord est relié ; les autres sont nommées par leur prénom.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from app.bot.notifications import DESCRIPTION_LIMIT, Card, escape, issue_url, names
from app.config import WEEKDAYS, ProjectConfig
from app.core.calendar import target_date
from app.core.models import Deadline, Issue, MergeRequest, Snapshot
from app.core.reminders import Due, countdown

MONTHS = (
    "janvier", "février", "mars", "avril", "mai", "juin",
    "juillet", "août", "septembre", "octobre", "novembre", "décembre",
)  # fmt: skip
CONTENT_LIMIT = 2000  # limite de Discord pour le texte d'un message
MAX_LINES = 8

COLOR_RECAP = 0xC6F432
COLOR_DEADLINE = 0xF5AD3C
COLOR_URGENT = 0xFF6A5F


@dataclass(frozen=True)
class Outgoing:
    """Message à publier dans un salon, indépendant de Discord."""

    text: str | None = None
    card: Card | None = None
    link: tuple[str, str] | None = None  # bouton-lien : (libellé, adresse)
    mentions: tuple[str, ...] = ()  # identifiants Discord que le message a le droit de notifier


# --- petits outils -----------------------------------------------------------------------------------


def french_date(day: date, *, year: bool = False, weekday: bool = False) -> str:
    """« 7 décembre », « 7 décembre 2026 », « lundi 7 décembre »."""
    number = "1er" if day.day == 1 else str(day.day)
    text = f"{number} {MONTHS[day.month - 1]}"
    if year:
        text += f" {day.year}"
    return f"{WEEKDAYS[day.weekday()]} {text}" if weekday else text


def plural(count: int, one: str, many: str) -> str:
    """En français, zéro et un prennent le singulier."""
    return one if count < 2 else many


def waiting(hours: int) -> str:
    """Durée d'attente lisible : « 30 h », « 3 j »."""
    return f"{hours // 24} j" if hours >= 48 else f"{hours} h"


def first_name_of(config: ProjectConfig) -> Callable[[str], str]:
    by_account = {member.gitlab: member.first_name for member in config.members}
    return lambda username: by_account.get(username, username)


def _clip(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _issue_line(issue: Issue, base_url: str, first_name: Callable[[str], str], extra: str = "") -> str:
    people = escape(names(issue.assignees, first_name))
    line = f"• [#{issue.iid}]({issue_url(base_url, issue.iid)}) {escape(_clip(issue.title, 80))}"
    if people:
        line += f" — {people}"
    return line + (f" · {extra}" if extra else "")


def _limited(lines: Sequence[str], singular: str, many: str) -> list[str]:
    """Les premières lignes, puis « … et N autres » : un message reste lisible d'un coup d'œil."""
    if len(lines) <= MAX_LINES:
        return list(lines)
    rest = len(lines) - MAX_LINES
    return [*lines[:MAX_LINES], f"… et {rest} {plural(rest, singular, many)}"]


def who(usernames: Sequence[str], links: Mapping[str, str], first_name: Callable[[str], str]) -> str:
    """Personnes à interpeller : mention si le compte Discord est relié, prénom sinon."""
    parts = [f"<@{links[u]}>" if u in links else escape(first_name(u)) for u in usernames]
    if not parts:
        return ""
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " et " + parts[-1]


# --- récap de la semaine -----------------------------------------------------------------------------


def next_deadline(snapshot: Snapshot) -> Deadline | None:
    pending = [deadline for deadline in snapshot.deadlines if not deadline.past]
    return min(pending, key=lambda deadline: deadline.days_left) if pending else None


def _blockers(issue: Issue, merge_requests: Mapping[int, MergeRequest]) -> str:
    notes: list[str] = []
    if issue.stale_days is not None:
        notes.append(f"sans activité depuis {issue.stale_days} j")
    for iid in issue.merge_requests:
        mr = merge_requests.get(iid)
        if mr is not None and mr.overdue:
            notes.append(f"relecture de !{mr.iid} en retard ({waiting(mr.waiting_hours or 0)})")
    return ", ".join(notes)


def _deadline_sentence(deadline: Deadline, tz_today: date) -> str:
    when = f"semaine du {french_date(deadline.week_of)}"
    left = (deadline.target_date - tz_today).days
    head = f"**{escape(deadline.title)}**, {when} ({countdown(left)})"
    milestone = deadline.milestone
    if milestone is None:
        return f"{head} : pas encore de jalon dans GitLab."
    if milestone.total == 0:
        return f"{head} : le jalon ne contient encore aucune tâche."
    remaining = milestone.total - milestone.closed
    if remaining == 0:
        return f"{head} : les {milestone.total} tâches du jalon sont fermées."
    doing = f", dont {milestone.doing} en cours" if milestone.doing else ""
    tasks = plural(remaining, "tâche restante", "tâches restantes")
    return f"{head} : {remaining} {tasks} sur {milestone.total}{doing}."


def recap_message(snapshot: Snapshot, config: ProjectConfig, *, now: datetime, base_url: str) -> Outgoing:
    """Récap de la semaine : ce qui est fait, ce qui est en cours et ce qui bloque, la prochaine échéance."""
    tz = ZoneInfo(config.project.timezone)
    today = now.astimezone(tz).date()
    first_name = first_name_of(config)
    merge_requests = {mr.iid: mr for mr in snapshot.merge_requests}
    since = now - timedelta(days=7)

    done = sorted(
        (
            issue
            for issue in snapshot.issues
            if issue.column == "done" and issue.closed_at is not None and issue.closed_at >= since
        ),
        key=lambda i: i.closed_at or now,
        reverse=True,
    )
    doing = sorted(
        (i for i in snapshot.issues if i.column == "doing"), key=lambda i: (-(i.stale_days or 0), i.iid)
    )
    ideas = sum(1 for i in snapshot.issues if i.column == "idea")
    free = sum(1 for i in snapshot.issues if i.column == "todo" and not i.assignees)
    busy = {person for issue in doing for person in issue.assignees}
    idle = [member.first_name for member in snapshot.members if member.username not in busy]

    sections: list[str] = []
    lines = [_issue_line(i, base_url, first_name) for i in done]
    sections.append(
        f"**Fait depuis sept jours** ({len(done)})\n"
        + ("\n".join(_limited(lines, "autre", "autres")) if lines else "Rien de fermé cette semaine.")
    )
    lines = [_issue_line(i, base_url, first_name, _blockers(i, merge_requests)) for i in doing]
    sections.append(
        f"**En cours** ({len(doing)})\n"
        + ("\n".join(_limited(lines, "autre", "autres")) if lines else "Personne n'a de tâche en cours.")
    )
    deadline = next_deadline(snapshot)
    if deadline is not None:
        sections.append("**Prochaine échéance**\n" + _deadline_sentence(deadline, today))
    sections.append(
        "**À décider, à prendre**\n"
        f"{ideas} {plural(ideas, 'idée', 'idées')} à trier · "
        f"{free} {plural(free, 'tâche', 'tâches')} à prendre."
    )
    if idle:
        sections.append("**Sans tâche en cours**\n" + escape(", ".join(idle)))

    point = f"{base_url}/point"
    card = Card(
        title=f"Semaine du {french_date(today - timedelta(days=today.weekday()))}",
        url=point,
        header="Récap de la semaine",
        description=_clip("\n\n".join(sections), DESCRIPTION_LIMIT),
        color=COLOR_RECAP,
    )
    return Outgoing(card=card, link=("Ouvrir le point hebdo", point))


# --- rappel d'échéance -------------------------------------------------------------------------------


def deadline_message(item: Due, snapshot: Snapshot, config: ProjectConfig, *, base_url: str) -> Outgoing:
    """Rappel avant une échéance : la date, l'avancement du jalon, ce qu'il reste."""
    first_name = first_name_of(config)
    deadline_config = next(d for d in config.deadlines if d.key == item.deadline)
    deadline = next((d for d in snapshot.deadlines if d.key == item.deadline), None)
    left = item.days_left if item.days_left is not None else (item.threshold or 0)

    target = target_date(deadline_config)
    if deadline_config.exact_date is not None:
        when = f"Le {french_date(target, year=True, weekday=True)}."
    else:
        when = f"Semaine du {french_date(deadline_config.week_of, year=True)}."

    parts = [when]
    milestone = deadline.milestone if deadline is not None else None
    if milestone is None:
        parts.append(
            "Pas encore de jalon dans GitLab pour cette échéance : il se crée depuis la tuile "
            "« Mise en place » du tableau de bord."
        )
    elif milestone.total == 0:
        parts.append("Le jalon ne contient encore aucune tâche.")
    else:
        closed = plural(milestone.closed, "tâche fermée", "tâches fermées")
        doing = f", {milestone.doing} en cours" if milestone.doing else ""
        parts.append(f"Jalon : {milestone.closed} {closed} sur {milestone.total}{doing}.")
        order = {"doing": 0, "todo": 1, "idea": 2}
        remaining = sorted(
            (
                issue
                for issue in snapshot.issues
                if issue.column != "done"
                and issue.milestone is not None
                and issue.milestone.deadline_key == item.deadline
            ),
            key=lambda issue: (order.get(issue.column, 3), issue.iid),
        )
        if remaining:
            lines = [_issue_line(issue, base_url, first_name) for issue in remaining]
            parts.append("**Il reste**\n" + "\n".join(_limited(lines, "autre", "autres")))
        else:
            parts.append("Tout ce qui était prévu pour ce jalon est fermé.")

    page = f"{base_url}/echeances"
    title = countdown(left)
    card = Card(
        title=_clip(f"{title[:1].upper()}{title[1:]} · {deadline_config.title}", 256),
        url=page,
        header="Rappel d'échéance",
        description=_clip("\n\n".join(parts), DESCRIPTION_LIMIT),
        color=COLOR_URGENT if left <= 1 else COLOR_DEADLINE,
    )
    return Outgoing(card=card, link=("Voir l'échéance", page))


# --- relances ----------------------------------------------------------------------------------------


def _mentioned(usernames: Sequence[str], links: Mapping[str, str]) -> list[str]:
    return [links[u] for u in usernames if u in links]


def review_message(
    item: Due, snapshot: Snapshot, config: ProjectConfig, *, links: Mapping[str, str]
) -> Outgoing:
    """Relance des merge requests qui attendent une relecture depuis trop longtemps."""
    first_name = first_name_of(config)
    merge_requests = {mr.iid: mr for mr in snapshot.merge_requests}
    lines: list[str] = []
    mentions: list[str] = []
    for iid in item.items:
        mr = merge_requests.get(iid)
        if mr is None:
            continue
        pending = [person for person in mr.reviewers if person not in mr.approved_by]
        line = (
            f"• [!{mr.iid}]({mr.web_url}) {escape(_clip(mr.title, 80))} — ouverte par "
            f"{escape(first_name(mr.author))}, en attente depuis {waiting(mr.waiting_hours or 0)}."
        )
        if pending:
            line += f" Relecture attendue de {who(pending, links, first_name)}."
            mentions += _mentioned(pending, links)
        else:
            author = who([mr.author], links, first_name)
            line += f" Aucun relecteur désigné : {author}, demande une relecture."
            mentions += _mentioned([mr.author], links)
        lines.append(line)
    hours = snapshot.settings.review_hours
    text = f"**Relectures en attente depuis plus de {hours} h**\n" + "\n".join(
        _limited(lines, "autre merge request", "autres merge requests")
    )
    return Outgoing(text=_clip(text, CONTENT_LIMIT), mentions=tuple(dict.fromkeys(mentions)))


def stale_message(
    item: Due, snapshot: Snapshot, config: ProjectConfig, *, links: Mapping[str, str], base_url: str
) -> Outgoing:
    """Relance des tâches « En cours » sans activité depuis trop longtemps."""
    first_name = first_name_of(config)
    issues = {issue.iid: issue for issue in snapshot.issues}
    lines: list[str] = []
    mentions: list[str] = []
    for iid in item.items:
        issue = issues.get(iid)
        if issue is None:
            continue
        line = (
            f"• [#{issue.iid}]({issue_url(base_url, issue.iid)}) {escape(_clip(issue.title, 80))} — "
            f"rien depuis {issue.stale_days} jours."
        )
        if issue.assignees:
            line += f" {who(issue.assignees, links, first_name)}, toujours dessus ?"
            mentions += _mentioned(issue.assignees, links)
        else:
            line += " Personne n'est dessus."
        lines.append(line)
    text = (
        "**Tâches en cours sans activité**\n"
        + "\n".join(_limited(lines, "autre tâche", "autres tâches"))
        + "\nUn commentaire ou un commit suffit à en réveiller une. Sinon, retire-toi de la tâche pour que "
        "quelqu'un d'autre puisse la prendre."
    )
    return Outgoing(text=_clip(text, CONTENT_LIMIT), mentions=tuple(dict.fromkeys(mentions)))


def render(
    item: Due,
    snapshot: Snapshot,
    config: ProjectConfig,
    *,
    now: datetime,
    links: Mapping[str, str],
    base_url: str,
) -> Outgoing:
    """Le message d'un envoi dû. `links` : compte GitLab → identifiant Discord."""
    base = base_url.rstrip("/")
    if item.kind == "recap":
        return recap_message(snapshot, config, now=now, base_url=base)
    if item.kind == "deadline":
        return deadline_message(item, snapshot, config, base_url=base)
    if item.kind == "review":
        return review_message(item, snapshot, config, links=links)
    if item.kind == "stale":
        return stale_message(item, snapshot, config, links=links, base_url=base)
    raise ValueError(f"rien à publier pour « {item.kind} »")
