"""Aperçu des messages des automatisations, sans Discord et sans serveur.

Construit l'instantané à partir des données du faux GitLab, comme si l'on était à la date donnée, puis
affiche ce qui partirait à cet instant si rien n'avait encore été envoyé.

    uv run python -m dev.preview_automations 2026-11-30T10:05
    make dev-apercu QUAND=2026-11-30T10:05

L'heure est celle du fuseau du projet. Sans argument : maintenant.
"""

from __future__ import annotations

import argparse
import re
import sys
from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from app.automations.messages import Outgoing, french_date, render
from app.config import ProjectConfig, load_project_config
from app.core.models import ProjectInfo, Snapshot, SyncStatus
from app.core.reminders import CHANNEL_OF, channel_name, due, label_of, upcoming
from app.core.snapshot import RawState, build_snapshot
from dev.fake_gitlab.data import MEMBERS, PROJECT_PATH, build_state

BASE_URL = "https://tableau-de-bord.example"
FAKE_GITLAB_URL = "http://127.0.0.1:8001"
RULE = "─" * 78


def build(now: datetime, config: ProjectConfig) -> Snapshot:
    """L'instantané que verrait l'application à `now`, sans passer par le réseau."""
    state = build_state(FAKE_GITLAB_URL, now.astimezone(UTC))
    raw = RawState(
        project=state.project,
        labels=state.labels,
        milestones=state.milestones,
        issues=state.issues,
        members=state.members,
        merge_requests={iid: mr for iid, mr in state.merge_requests.items() if mr["state"] == "opened"},
        mr_approvals=state.approvals,
        mr_closes=state.closes,
        pipelines=state.pipelines,
        last_commit=state.commits[0] if state.commits else None,
        tags=state.tags,
        events=state.events,
    )
    fallback = ProjectInfo(
        name="5 Nights at EPITA",
        path=PROJECT_PATH,
        web_url=f"{FAKE_GITLAB_URL}/{PROJECT_PATH}",
        default_branch="main",
    )
    status = SyncStatus(mode="polling", ok=True, last_success_at=now, last_error=None, last_webhook_at=None)
    return build_snapshot(raw, config, now=now, version=1, sync=status, project_fallback=fallback)


def show(message: Outgoing, names_by_id: dict[str, str]) -> str:
    """Le message tel qu'il serait publié : texte, carte, bouton, personnes notifiées."""

    def readable(text: str) -> str:
        return re.sub(r"<@(\d+)>", lambda m: "@" + names_by_id.get(m[1], m[1]), text)

    lines: list[str] = []
    if message.text:
        lines.append(readable(message.text))
    if message.card is not None:
        card = message.card
        if card.header:
            lines.append(f"[{card.header}]")
        lines.append(card.title)
        if card.description:
            lines.append("")
            lines.append(readable(card.description))
    if message.link is not None:
        lines.append("")
        lines.append(f"(bouton) {message.link[0]} → {message.link[1]}")
    notified = ", ".join("@" + names_by_id.get(i, i) for i in message.mentions) or "personne"
    lines.append("")
    lines.append(f"(notifie) {notified}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Aperçu des messages des automatisations, sans Discord.")
    parser.add_argument("quand", nargs="?", help="date et heure locales, par exemple 2026-11-30T10:05")
    parser.add_argument("--config", default="config/projet.toml", help="réglages du projet")
    args = parser.parse_args(argv)

    config = load_project_config(Path(args.config))
    tz = ZoneInfo(config.project.timezone)
    if args.quand:
        try:
            now = datetime.fromisoformat(args.quand)
        except ValueError:
            print(f"Date illisible : « {args.quand} ». Exemple : 2026-11-30T10:05", file=sys.stderr)
            return 2
        now = now.replace(tzinfo=tz) if now.tzinfo is None else now
    else:
        now = datetime.now(tz)

    snapshot = build(now, config)
    # Dans l'aperçu, tous les membres sont supposés reliés à Discord : on voit qui serait notifié.
    first_names = {member.gitlab: member.first_name for member in config.members}
    links = {account: str(1000 + index) for index, account in enumerate(MEMBERS)}
    names_by_id = {discord_id: first_names.get(account, account) for account, discord_id in links.items()}

    local = now.astimezone(tz)
    print(f"Aperçu au {french_date(local.date(), year=True, weekday=True)}, {local:%H:%M} ({tz.key})")
    print("Données : faux GitLab de développement. Rien n'est envoyé.")

    plan = [item for item in due(snapshot, config, now=now, sent={}) if item.kind != "pass"]
    if not plan:
        print(f"\n{RULE}\nRien ne partirait à cet instant.")
    for item in plan:
        channel = channel_name(CHANNEL_OF[item.kind], config)  # type: ignore[index]
        print(f"\n{RULE}\n#{channel} · {label_of(item, config)}\n{RULE}")
        message = render(item, snapshot, config, now=now, links=links, base_url=BASE_URL)
        print(show(message, names_by_id))

    print(f"\n{RULE}\nÀ venir (si rien n'a encore été envoyé)\n{RULE}")
    for entry in upcoming(config, now=now, sent={}):
        at = entry.at.astimezone(tz)
        print(f"{french_date(at.date(), weekday=True)} {at:%H:%M} · #{entry.channel} · {entry.label}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
