"""Le seul chemin d'écriture vers GitLab, partagé par le tableau de bord et le bot Discord.

Chaque action relit l'issue dans GitLab avant de décider, fait au plus une écriture, puis relit le résultat :
l'instantané n'est jamais modifié autrement que par une lecture de GitLab.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Literal

from app.config import ProjectConfig
from app.core.activity import is_bot
from app.core.columns import normalize_label
from app.core.models import ActionErrorCode, ActionResult, ColumnKey, SetupFailure, SetupResult
from app.core.planning import (
    PlanningError,
    current_column,
    idea_description,
    label_names_by_key,
    missing_labels,
    move_payload,
    parse_idea,
    plan_move,
    plan_setup,
)
from app.core.snapshot import column_labels_of
from app.gitlab.client import GitLabError
from app.gitlab.sync import Synchronizer

log = logging.getLogger(__name__)

Source = Literal["dashboard", "discord"]

HTTP_STATUS: dict[ActionErrorCode, int] = {
    "invalid": 400,
    "read_only": 403,
    "forbidden": 403,
    "not_found": 404,
    "taken": 409,
    "setup_needed": 409,
    "gitlab": 502,
}

FORBIDDEN_WRITE = (
    "GitLab a refusé l'écriture (403) : le token du serveur n'a pas les droits suffisants "
    "(rôle Reporter et portée « api » nécessaires)."
)


class ActionError(Exception):
    """Échec d'une action, prêt à être montré à la personne : message en français et code du contrat."""

    def __init__(self, code: ActionErrorCode, detail: str, *, assignees: list[str] | None = None) -> None:
        super().__init__(detail)
        self.code: ActionErrorCode = code
        self.detail = detail
        self.assignees = assignees

    @property
    def status(self) -> int:
        return HTTP_STATUS[self.code]


class Actions:
    def __init__(self, sync: Synchronizer, config: ProjectConfig) -> None:
        self.sync = sync
        self.config = config
        self._column_labels = column_labels_of(config)
        # Les écritures sont faites une par une : deux « Je prends » simultanés ne peuvent pas se croiser.
        self._lock = asyncio.Lock()

    # --- outils -----------------------------------------------------------------------------------

    def first_name(self, username: str) -> str:
        for member in self.config.members:
            if member.gitlab == username:
                return member.first_name
        return username

    def _names(self, usernames: list[str]) -> str:
        names = [self.first_name(u) for u in usernames]
        return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " et " + names[-1]

    def _require_write(self) -> None:
        capabilities = self.sync.capabilities
        if not capabilities.write:
            raise ActionError("read_only", capabilities.write_reason or "Les actions sont désactivées.")

    def _require_labels(self, wanted: list[str]) -> None:
        missing = missing_labels(self.sync.raw.labels, wanted)
        if missing:
            listed = ", ".join(f"« {name} »" for name in missing)
            raise ActionError(
                "setup_needed",
                f"Labels absents de GitLab : {listed}. Crée-les d'abord depuis la tuile « Mise en place ».",
            )

    def _user_ids(self) -> dict[str, int]:
        return {
            str(m["username"]): int(m["id"])
            for m in self.sync.raw.members
            if m.get("username") and m.get("id") is not None and not is_bot(m.get("username"))
        }

    async def _gitlab(self, work: Any, what: str) -> Any:
        """Exécute une écriture et traduit les refus de GitLab en erreurs d'action."""
        try:
            return await work
        except GitLabError as exc:
            if exc.status in (401, 403):
                await self.sync.mark_read_only(FORBIDDEN_WRITE)
                raise ActionError("read_only", FORBIDDEN_WRITE) from exc
            if exc.status == 404:
                raise ActionError("not_found", f"{what} : introuvable dans GitLab.") from exc
            raise ActionError("gitlab", f"{what} : {exc}") from exc

    async def _result(self, iid: int, hint: dict[str, Any] | None = None) -> ActionResult:
        issue, version = await self.sync.refresh_issue(iid, hint)
        if issue is None:
            raise ActionError("gitlab", f"#{iid} a été modifiée, mais sa relecture dans GitLab a échoué.")
        return ActionResult(issue=issue, version=version)

    # --- actions ----------------------------------------------------------------------------------

    async def move(
        self,
        iid: int,
        column: ColumnKey,
        *,
        actor: str,
        assignee: str | None = None,
        force: bool = False,
    ) -> ActionResult:
        """Place une issue dans une colonne (voir `app.core.planning.plan_move`)."""
        self._require_write()
        if column != "done":
            self._require_labels(
                [self.config.columns.idea, self.config.columns.todo, self.config.columns.doing]
            )

        async with self._lock:
            raw_issue = await self._gitlab(self.sync.client.issue(iid), f"#{iid}")
            if raw_issue is None:
                raise ActionError("not_found", f"La tâche #{iid} n'existe pas dans GitLab.")

            labels = [str(label) for label in raw_issue.get("labels") or []]
            assignees = [
                str(a["username"]) for a in raw_issue.get("assignees") or [] if a and a.get("username")
            ]
            closed = raw_issue.get("state") == "closed"
            try:
                plan = plan_move(
                    labels=labels,
                    assignees=assignees,
                    closed=closed,
                    target=column,
                    actor=actor,
                    assignee=assignee if column == "doing" else None,
                    force=force,
                    column_labels=self._column_labels,
                    label_names=label_names_by_key(self.sync.raw.labels),
                )
                payload = move_payload(plan, self._user_ids())
            except PlanningError as exc:
                if exc.code == "taken":
                    taken_by = exc.assignees or []
                    raise ActionError(
                        "taken",
                        f"#{iid} est déjà prise par {self._names(taken_by)}.",
                        assignees=taken_by,
                    ) from exc
                raise ActionError("invalid", exc.detail) from exc

            if not payload:
                return await self._result(iid, raw_issue)

            before = current_column(
                labels=labels, assignees=assignees, closed=closed, column_labels=self._column_labels
            )
            updated = await self._gitlab(self.sync.client.update_issue(iid, payload), f"#{iid}")
            log.info(
                "Écriture GitLab : %s déplace #%s de %s vers %s%s",
                actor,
                iid,
                before,
                column,
                f" (assignée à {', '.join(plan.assignees)})" if plan.assignees else "",
            )
            return await self._result(iid, updated if isinstance(updated, dict) else None)

    async def take(self, iid: int, *, actor: str, force: bool = False) -> ActionResult:
        """S'assigner une tâche et la passer « En cours »."""
        return await self.move(iid, "doing", actor=actor, assignee=actor, force=force)

    async def create_idea(
        self, text: str, *, actor: str, domain: str | None = None, source: Source = "dashboard"
    ) -> ActionResult:
        """Crée une issue « Idée », avec un domaine éventuel."""
        self._require_write()
        try:
            idea = parse_idea(text, [d.name for d in self.config.domains], domain)
        except PlanningError as exc:
            raise ActionError("invalid", exc.detail) from exc
        wanted = [self.config.columns.idea, *([idea.domain] if idea.domain else [])]
        self._require_labels(wanted)

        names = label_names_by_key(self.sync.raw.labels)
        labels = [names.get(normalize_label(name), name) for name in wanted]
        async with self._lock:
            created = await self._gitlab(
                self.sync.client.create_issue(
                    {
                        "title": idea.title,
                        "labels": ",".join(labels),
                        "description": idea_description(actor, source),
                    }
                ),
                "Création de l'idée",
            )
            iid = int(created["iid"])
            log.info("Écriture GitLab : %s crée l'idée #%s (%s)", actor, iid, source)
            return await self._result(iid, created)

    async def setup(self, *, labels: bool, milestones: bool, actor: str) -> SetupResult:
        """Crée dans GitLab les labels et les jalons qui manquent."""
        self._require_write()
        async with self._lock:
            raw_labels = await self._gitlab(self.sync.client.labels(), "Lecture des labels")
            raw_milestones = await self._gitlab(self.sync.client.milestones(), "Lecture des jalons")
            plan = plan_setup(
                raw_labels=raw_labels,
                raw_milestones=raw_milestones,
                config=self.config,
                now=self.sync.now(),
                labels=labels,
                milestones=milestones,
            )
            created_labels: list[str] = []
            created_milestones: list[str] = []
            failed: list[SetupFailure] = []

            for label in plan.labels:
                try:
                    await self.sync.client.create_label(label.name, label.color, label.description)
                except GitLabError as exc:
                    if exc.status in (401, 403):
                        await self.sync.mark_read_only(FORBIDDEN_WRITE)
                        raise ActionError("read_only", FORBIDDEN_WRITE) from exc
                    if not _already_exists(exc):  # s'il existe déjà, c'est le but
                        failed.append(SetupFailure(name=label.name, detail=str(exc)))
                    continue
                created_labels.append(label.name)

            for milestone in plan.milestones:
                try:
                    await self.sync.client.create_milestone(
                        milestone.title, milestone.due_date, milestone.description
                    )
                except GitLabError as exc:
                    if exc.status in (401, 403):
                        await self.sync.mark_read_only(FORBIDDEN_WRITE)
                        raise ActionError("read_only", FORBIDDEN_WRITE) from exc
                    if not _already_exists(exc):
                        failed.append(SetupFailure(name=milestone.title, detail=str(exc)))
                    continue
                created_milestones.append(milestone.title)

            log.info(
                "Écriture GitLab : %s crée %s label(s) et %s jalon(s) ; %s échec(s)",
                actor,
                len(created_labels),
                len(created_milestones),
                len(failed),
            )
            version = await self.sync.refresh_metadata()
            return SetupResult(
                created_labels=created_labels,
                created_milestones=created_milestones,
                failed=failed,
                version=version,
            )


def _already_exists(exc: GitLabError) -> bool:
    """GitLab signale un doublon par 409, ou par 400 avec « has already been taken »."""
    return exc.status == 409 or (exc.status == 400 and "already" in str(exc).lower())
