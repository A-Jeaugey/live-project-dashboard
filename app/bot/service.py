"""Commandes du bot, indépendantes de Discord : elles reçoivent un identifiant Discord et rendent une réponse.

Les écritures passent par `app.actions` ; les lectures viennent de l'instantané du synchroniseur.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass

from app.actions import ActionError, Actions
from app.bot.accounts import DiscordUser, link_refusal, member_account, resolve_links
from app.bot.notifications import (
    Card,
    IssueEvent,
    MessageSpec,
    NotificationPlan,
    escape,
    issue_message,
    issue_url,
    plan_notifications,
    task_list,
)
from app.config import ProjectConfig
from app.core.columns import normalize_label
from app.core.models import Issue
from app.gitlab.sync import Synchronizer
from app.store.db import Store

log = logging.getLogger(__name__)

NOT_LINKED = (
    "Ton compte Discord n'est relié à aucun compte GitLab du projet. Relie-le avec `/lier` "
    "en choisissant ton compte GitLab."
)
NOT_SYNCED = "Le tableau de bord n'a pas encore réussi à lire GitLab. Réessaie dans un instant."


@dataclass(frozen=True)
class Reply:
    text: str | None = None
    card: Card | None = None
    take_iid: int | None = None
    ephemeral: bool = True


def error_reply(error: ActionError) -> Reply:
    """Erreur d'action rendue à la personne, seule à la voir."""
    return Reply(text=error.detail)


class BotService:
    def __init__(
        self,
        *,
        actions: Actions,
        sync: Synchronizer,
        store: Store,
        config: ProjectConfig,
        base_url: str,
    ) -> None:
        self.actions = actions
        self.sync = sync
        self.store = store
        self.config = config
        self.base_url = base_url.rstrip("/")

    # --- comptes ----------------------------------------------------------------------------------

    def links(self) -> dict[str, str]:
        return {discord_id: gitlab for discord_id, (gitlab, _) in self.store.discord_links().items()}

    def account(self, discord_id: str) -> str | None:
        return self.links().get(discord_id)

    def linked_accounts(self) -> list[str]:
        return sorted(set(self.links().values()))

    def resolve(self, users: Sequence[DiscordUser]) -> list[str]:
        """Relie les membres par leur pseudo Discord et renvoie les comptes GitLab reliés."""
        manual = {d: g for d, (g, source) in self.store.discord_links().items() if source == "lier"}
        self.store.replace_pseudo_links(resolve_links(self.config.members, users, manual))
        return self.linked_accounts()

    def unlinked_members(self) -> list[str]:
        linked = set(self.links().values())
        return [m.first_name for m in self.config.members if m.gitlab not in linked]

    def link(self, discord_id: str, gitlab: str) -> Reply:
        refusal = link_refusal(discord_id, gitlab, self.config.members, self.links())
        if refusal is not None:
            return Reply(text=refusal)
        account = member_account(self.config.members, gitlab)
        assert account is not None  # vérifié par link_refusal
        self.store.link_discord(discord_id, account)
        log.info("Compte Discord %s relié à %s avec /lier", discord_id, account)
        # Réponse visible de tous : n'importe qui sur le serveur peut demander un compte encore libre,
        # alors le lien doit se voir pour qu'une erreur ou un abus se remarque.
        return Reply(
            text=f"<@{discord_id}> a relié son compte Discord à **{account}** ({self.first_name(account)}).",
            ephemeral=False,
        )

    # --- outils -----------------------------------------------------------------------------------

    def first_name(self, username: str) -> str:
        return self.actions.first_name(username)

    def _synced(self) -> bool:
        return self.sync.snapshot.sync.last_success_at is not None

    def _issue(self, iid: int) -> Issue | None:
        return next((i for i in self.sync.snapshot.issues if i.iid == iid), None)

    def _link(self, issue: Issue) -> str:
        return f"[#{issue.iid} · {escape(issue.title)}]({issue_url(self.base_url, issue.iid)})"

    def message(self, issue: Issue, event: IssueEvent | None, *, full: bool) -> MessageSpec:
        return issue_message(
            issue, event=event, full=full, first_name=self.first_name, base_url=self.base_url
        )

    def plan(self, previous: Sequence[Issue] | None, current: Sequence[Issue]) -> NotificationPlan:
        return plan_notifications(previous, current, self.store.tracked_issues())

    # --- commandes --------------------------------------------------------------------------------

    async def idea(self, discord_id: str, text: str, domain: str | None = None) -> Reply:
        actor = self.account(discord_id)
        if actor is None:
            return Reply(text=NOT_LINKED)
        try:
            result = await self.actions.create_idea(text, actor=actor, domain=domain, source="discord")
        except ActionError as exc:
            return error_reply(exc)
        issue = result.issue
        where = f" ({escape(', '.join(issue.domains))})" if issue.domains else ""
        return Reply(text=f"Idée notée : {self._link(issue)}{where}.")

    async def take(self, discord_id: str, iid: int) -> Reply:
        """Se mettre sur une tâche. Si d'autres y sont déjà, on les rejoint : personne n'est retiré."""
        actor = self.account(discord_id)
        if actor is None:
            return Reply(text=NOT_LINKED)
        try:
            result = await self.actions.take(iid, actor=actor)
        except ActionError as exc:
            return error_reply(exc)
        others = [self.first_name(person) for person in result.issue.assignees if person != actor]
        if others:
            with_whom = others[0] if len(others) == 1 else ", ".join(others[:-1]) + " et " + others[-1]
            return Reply(text=f"Tu rejoins {with_whom} sur {self._link(result.issue)}.")
        return Reply(text=f"C'est à toi : {self._link(result.issue)} passe **En cours**.")

    def tasks(self, domain: str | None = None, person: str | None = None) -> Reply:
        if not self._synced():
            return Reply(text=NOT_SYNCED)
        issues = [i for i in self.sync.snapshot.issues if i.column != "done"]
        title = "Tâches"
        if domain:
            wanted = normalize_label(domain)
            issues = [i for i in issues if any(normalize_label(d) == wanted for d in i.domains)]
            title += f" · {domain}"
        if person:
            issues = [i for i in issues if person in i.assignees]
            title += f" · {self.first_name(person)}"
        card = task_list(issues, title=title, first_name=self.first_name, base_url=self.base_url)
        return Reply(card=card, ephemeral=False)

    def me(self, discord_id: str) -> Reply:
        actor = self.account(discord_id)
        if actor is None:
            return Reply(text=NOT_LINKED)
        if not self._synced():
            return Reply(text=NOT_SYNCED)
        mine = [i for i in self.sync.snapshot.issues if i.column != "done" and actor in i.assignees]
        card = task_list(
            mine,
            title=f"Tes tâches, {self.first_name(actor)}",
            first_name=self.first_name,
            base_url=self.base_url,
            show_people=False,
            empty="Rien à ton nom pour l'instant. `/taches` montre ce qui reste à prendre.",
        )
        return Reply(card=card)

    def issue(self, iid: int) -> Reply:
        if not self._synced():
            return Reply(text=NOT_SYNCED)
        issue = self._issue(iid)
        if issue is None:
            return Reply(
                text=f"La tâche #{iid} n'existe pas dans GitLab, ou le tableau de bord ne l'a pas encore vue."
            )
        spec = self.message(issue, None, full=True)
        return Reply(card=spec.card, take_iid=spec.take_iid, ephemeral=False)
