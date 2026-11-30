"""Ce que les automatisations doivent envoyer, et quand. Fonctions pures : ni horloge, ni réseau, ni Discord.

Quatre envois :
- le **récap** de la semaine, le jour et à l'heure configurés ;
- les **rappels d'échéance** (J-30, J-14, J-7, J-1 par défaut) ;
- les **relances de relecture** des merge requests en retard ;
- les **relances des tâches dormantes**.

Chaque envoi a une clé. Une clé déjà enregistrée n'est pas renvoyée : c'est ce qui rend un redémarrage du
serveur sans effet. Toutes les heures sont lues dans le fuseau du projet.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from app.config import AutomationsConfig, ProjectConfig, parse_clock
from app.core.calendar import days_left, is_past, target_date
from app.core.models import AutomationItem, AutomationKind, Snapshot

DueKind = Literal["recap", "deadline", "review", "stale", "pass"]
ChannelKey = Literal["board", "code", "announcements"]

# Au-delà, l'instantané est trop ancien pour qu'on envoie quoi que ce soit à partir de lui.
MAX_SNAPSHOT_AGE = timedelta(minutes=15)
UPCOMING_LIMIT = 6

CHANNEL_OF: dict[AutomationKind, ChannelKey] = {
    "recap": "announcements",
    "deadline": "announcements",
    "review": "code",
    "stale": "board",
}


@dataclass(frozen=True)
class Due:
    """Un envoi dû maintenant. `pass` n'envoie rien : il note que les relances du jour ont été faites."""

    kind: DueKind
    key: str
    # Autres clés enregistrées avec le même envoi : seuils d'échéance couverts par celui-ci, ou autres
    # éléments d'un message groupé.
    also: tuple[str, ...] = ()
    deadline: str | None = None  # clé de l'échéance (rappel d'échéance)
    threshold: int | None = None  # seuil qui déclenche le rappel (7 pour J-7)
    days_left: int | None = None  # jours qui restent réellement au moment de l'envoi
    items: tuple[int, ...] = ()  # merge requests (relecture) ou issues (tâches dormantes)

    @property
    def keys(self) -> tuple[str, ...]:
        return (self.key, *self.also)


# --- clés ---------------------------------------------------------------------------------------------


def recap_key(day: date) -> str:
    iso = day.isocalendar()
    return f"recap:{iso.year}-W{iso.week:02d}"


def deadline_key(key: str, threshold: int) -> str:
    return f"deadline:{key}:J-{threshold}"


def review_key(iid: int) -> str:
    return f"review:{iid}"


def stale_key(iid: int) -> str:
    return f"stale:{iid}"


def pass_key(day: date) -> str:
    return f"nudges:{day.isoformat()}"


# --- règles -------------------------------------------------------------------------------------------


def is_fresh(snapshot: Snapshot, now: datetime) -> bool:
    """L'instantané vient-il d'une lecture de GitLab assez récente pour décider d'un envoi ?"""
    last = snapshot.sync.last_success_at
    return last is not None and now - last <= MAX_SNAPSHOT_AGE


def _repeat_allowed(last: datetime | None, today: date, every_days: int, tz: ZoneInfo) -> bool:
    return last is None or (today - last.astimezone(tz).date()).days >= every_days


def _recap_due(local: datetime, rules: AutomationsConfig, sent: Mapping[str, datetime]) -> Due | None:
    """Le jour du récap, à partir de l'heure prévue. Passé ce jour, le récap manqué est abandonné."""
    if local.weekday() != rules.recap_weekday or local.time() < parse_clock(rules.recap_time):
        return None
    key = recap_key(local.date())
    return None if key in sent else Due(kind="recap", key=key)


def _deadlines_due(
    config: ProjectConfig, now: datetime, local: datetime, tz: ZoneInfo, sent: Mapping[str, datetime]
) -> list[Due]:
    """Un rappel par échéance au plus : le jour du seuil, ou le lendemain si ce jour a été manqué.

    Un seuil dépassé de plus d'un jour n'est jamais rattrapé : pas de rafale au premier démarrage.
    """
    rules = config.automations
    if local.time() < parse_clock(rules.deadline_time):
        return []
    found: list[Due] = []
    for deadline in sorted(config.deadlines, key=target_date):
        if is_past(deadline, now, tz):
            continue
        left = days_left(target_date(deadline), now, tz)
        hits = [
            threshold
            for threshold in rules.deadline_days
            if 0 <= threshold - left <= 1 and deadline_key(deadline.key, threshold) not in sent
        ]
        if not hits:
            continue
        closest = min(hits)  # deux seuils dus en même temps : un seul message, pour le plus proche
        found.append(
            Due(
                kind="deadline",
                key=deadline_key(deadline.key, closest),
                also=tuple(deadline_key(deadline.key, t) for t in hits if t != closest),
                deadline=deadline.key,
                threshold=closest,
                days_left=left,
            )
        )
    return found


def _nudges_due(
    snapshot: Snapshot,
    rules: AutomationsConfig,
    local: datetime,
    tz: ZoneInfo,
    sent: Mapping[str, datetime],
) -> list[Due]:
    """Relances, une fois par jour : au premier passage après l'heure prévue."""
    today = local.date()
    marker = pass_key(today)
    if marker in sent or local.time() < parse_clock(rules.nudge_time):
        return []
    found: list[Due] = []

    late = sorted(
        (mr for mr in snapshot.merge_requests if mr.overdue),
        key=lambda mr: (-(mr.waiting_hours or 0), mr.iid),
    )
    reviews = [
        mr.iid
        for mr in late
        if _repeat_allowed(sent.get(review_key(mr.iid)), today, rules.review_repeat_days, tz)
    ]
    if reviews:
        keys = [review_key(iid) for iid in reviews]
        found.append(Due(kind="review", key=keys[0], also=tuple(keys[1:]), items=tuple(reviews)))

    asleep = sorted(
        (issue for issue in snapshot.issues if issue.stale_days is not None and issue.column != "done"),
        key=lambda issue: (-(issue.stale_days or 0), issue.iid),
    )
    stale = [
        issue.iid
        for issue in asleep
        if _repeat_allowed(sent.get(stale_key(issue.iid)), today, rules.stale_repeat_days, tz)
    ]
    if stale:
        keys = [stale_key(iid) for iid in stale]
        found.append(Due(kind="stale", key=keys[0], also=tuple(keys[1:]), items=tuple(stale)))

    found.append(Due(kind="pass", key=marker))
    return found


def due(
    snapshot: Snapshot,
    config: ProjectConfig,
    *,
    now: datetime,
    sent: Mapping[str, datetime],
) -> list[Due]:
    """Tout ce qui est dû à l'instant `now`, dans l'ordre d'envoi. Rien si l'instantané est trop ancien."""
    if not is_fresh(snapshot, now):
        return []
    tz = ZoneInfo(config.project.timezone)
    local = now.astimezone(tz)
    found: list[Due] = []
    if (recap := _recap_due(local, config.automations, sent)) is not None:
        found.append(recap)
    found.extend(_deadlines_due(config, now, local, tz, sent))
    found.extend(_nudges_due(snapshot, config.automations, local, tz, sent))
    return found


# --- libellés ------------------------------------------------------------------------------------------


def countdown(left: int) -> str:
    """« J-7 », ou « cette semaine » une fois le lundi de l'échéance arrivé."""
    return f"J-{left}" if left > 0 else "cette semaine"


def _refs(prefix: str, iids: Sequence[int], limit: int = 4) -> str:
    shown = ", ".join(f"{prefix}{iid}" for iid in iids[:limit])
    return shown + ("…" if len(iids) > limit else "")


def label_of(item: Due, config: ProjectConfig) -> str:
    """Libellé court d'un envoi, tel qu'il apparaît dans le tableau de bord."""
    if item.kind == "recap":
        return f"Récap du {config.automations.recap_day}"
    if item.kind == "deadline":
        title = next((d.title for d in config.deadlines if d.key == item.deadline), item.deadline or "")
        left = item.days_left if item.days_left is not None else (item.threshold or 0)
        when = f"J-{left}" if left > 0 else "de la semaine"
        return f"Rappel {when} · {title}"
    if item.kind == "review":
        return f"Relance de relecture · {_refs('!', item.items)}"
    if item.kind == "stale":
        plural = "tâches dormantes" if len(item.items) > 1 else "tâche dormante"
        return f"Relance de {plural} · {_refs('#', item.items)}"
    return ""


def channel_name(key: ChannelKey, config: ProjectConfig) -> str:
    names: dict[ChannelKey, str] = {
        "board": config.discord.board_channel,
        "code": config.discord.code_channel,
        "announcements": config.discord.announcements_channel,
    }
    return names[key]


# --- à venir -------------------------------------------------------------------------------------------


def _at(day: date, clock: time, tz: ZoneInfo) -> datetime:
    """Instant (en UTC) d'une heure locale : le décalage du fuseau est celui de ce jour-là."""
    return datetime.combine(day, clock, tzinfo=tz).astimezone(UTC)


def upcoming(
    config: ProjectConfig,
    *,
    now: datetime,
    sent: Mapping[str, datetime],
    limit: int = UPCOMING_LIMIT,
) -> list[AutomationItem]:
    """Prochain récap et prochains rappels d'échéance, le plus proche d'abord.

    Les relances n'y figurent pas : elles dépendent de l'état des tâches au moment de la vérification.
    """
    rules = config.automations
    tz = ZoneInfo(config.project.timezone)
    local = now.astimezone(tz)
    today = local.date()
    channel = channel_name("announcements", config)
    items: list[AutomationItem] = []

    # Récap : celui d'aujourd'hui s'il n'est pas encore parti, sinon le prochain.
    offset = (rules.recap_weekday - today.weekday()) % 7
    if offset == 0 and recap_key(today) in sent:
        offset = 7
    recap_day = today + timedelta(days=offset)
    items.append(
        AutomationItem(
            kind="recap",
            label=f"Récap du {rules.recap_day}",
            at=_at(recap_day, parse_clock(rules.recap_time), tz),
            channel=channel,
        )
    )

    deadline_clock = parse_clock(rules.deadline_time)
    for deadline in config.deadlines:
        if is_past(deadline, now, tz):
            continue
        target = target_date(deadline)
        for threshold in rules.deadline_days:
            day = target - timedelta(days=threshold)
            if day < today or deadline_key(deadline.key, threshold) in sent:
                continue
            when = f"J-{threshold}" if threshold > 0 else "de la semaine"
            items.append(
                AutomationItem(
                    kind="deadline",
                    label=f"Rappel {when} · {deadline.title}",
                    at=_at(day, deadline_clock, tz),
                    channel=channel,
                )
            )
    return sorted(items, key=lambda item: (item.at, item.kind != "recap", item.label))[:limit]
