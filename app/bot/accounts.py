"""Correspondance entre comptes Discord et comptes GitLab. Fonctions pures.

Au démarrage, le bot retrouve l'identifiant Discord de chaque membre à partir du pseudo noté dans
`config/projet.toml`. `/lier` sert de secours (pseudo changé ou absent) et l'emporte sur le pseudo.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from app.config import MemberConfig


@dataclass(frozen=True)
class DiscordUser:
    id: str
    name: str  # nom d'utilisateur Discord (unique), pas le pseudo d'affichage
    bot: bool = False


def _pseudo(value: str) -> str:
    return value.strip().removeprefix("@").casefold()


def resolve_links(
    members: Sequence[MemberConfig],
    users: Sequence[DiscordUser],
    manual: Mapping[str, str],
) -> dict[str, str]:
    """Liens trouvés par pseudo : identifiant Discord → compte GitLab.

    Seul le nom d'utilisateur compte (le nom d'affichage peut être copié par n'importe qui). Un compte déjà
    relié avec /lier, côté GitLab comme côté Discord, est laissé tel quel.
    """
    manual_gitlab = set(manual.values())
    by_name: dict[str, list[DiscordUser]] = {}
    for user in users:
        if not user.bot:
            by_name.setdefault(_pseudo(user.name), []).append(user)

    links: dict[str, str] = {}
    for member in members:
        if not member.discord or member.gitlab in manual_gitlab:
            continue
        found = by_name.get(_pseudo(member.discord), [])
        if len(found) == 1 and found[0].id not in manual and found[0].id not in links:
            links[found[0].id] = member.gitlab
    return links


def member_account(members: Sequence[MemberConfig], value: str) -> str | None:
    """Compte GitLab d'un membre, à partir de son compte GitLab ou de son prénom (casse ignorée)."""
    wanted = value.strip().removeprefix("@").casefold()
    for member in members:
        if wanted in (member.gitlab.casefold(), member.first_name.casefold()):
            return member.gitlab
    return None


def link_refusal(
    discord_id: str,
    gitlab: str,
    members: Sequence[MemberConfig],
    links: Mapping[str, str],
) -> str | None:
    """Raison de refuser `/lier`, ou None si le lien est possible."""
    account = member_account(members, gitlab)
    if account is None:
        return f"« {gitlab} » n'est pas un compte GitLab du projet."
    owner = next((d for d, g in links.items() if g == account), None)
    if owner is not None and owner != discord_id:
        return f"Le compte GitLab « {account} » est déjà relié à un autre compte Discord."
    return None
