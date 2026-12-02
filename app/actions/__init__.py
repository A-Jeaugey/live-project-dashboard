"""Le seul chemin d'écriture vers GitLab, partagé par le tableau de bord et le bot Discord.

Chaque action relit l'issue dans GitLab avant de décider, fait au plus une écriture, puis relit le résultat :
l'instantané n'est jamais modifié autrement que par une lecture de GitLab.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Literal
from urllib.parse import urlsplit

from app.config import ProjectConfig
from app.core.activity import is_bot
from app.core.ailog import (
    RegistryError,
    clean_statement,
    is_registry_branch,
    parse_ai_log,
    registry_branch,
    registry_commit_message,
    registry_mr_description,
    registry_title,
    replace_checked,
)
from app.core.columns import normalize_label
from app.core.models import (
    ActionErrorCode,
    ActionResult,
    AiLog,
    ColumnKey,
    IssueDetail,
    SetupFailure,
    SetupResult,
)
from app.core.planning import (
    KEEP,
    Keep,
    PlanningError,
    clean_comment,
    clean_done_when,
    comment_body,
    current_column,
    idea_description,
    label_names_by_key,
    missing_labels,
    move_payload,
    parse_idea,
    plan_edit,
    plan_leave,
    plan_move,
    plan_setup,
    task_description,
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
    "setup_needed": 409,
    "gitlab": 502,
}

FORBIDDEN_WRITE = (
    "GitLab a refusé l'écriture (403) : le token du serveur n'a pas les droits suffisants "
    "(rôle Reporter et portée « api » nécessaires)."
)


FORBIDDEN_REPOSITORY = (
    "GitLab a refusé d'écrire dans le dépôt (403) : le token du serveur doit avoir le rôle « Developer » "
    "pour créer une branche et une merge request."
)
MAX_REGISTRY_BRANCHES = 20


class ActionError(Exception):
    """Échec d'une action, prêt à être montré à la personne : message en français et code du contrat."""

    def __init__(self, code: ActionErrorCode, detail: str) -> None:
        super().__init__(detail)
        self.code: ActionErrorCode = code
        self.detail = detail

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

    async def _read_issue(self, iid: int) -> tuple[dict[str, Any], list[str], list[str], bool]:
        """L'issue lue dans GitLab à l'instant : (brute, labels, personnes assignées, fermée ?)."""
        raw_issue = await self._gitlab(self.sync.client.issue(iid), f"#{iid}")
        if raw_issue is None:
            raise ActionError("not_found", f"La tâche #{iid} n'existe pas dans GitLab.")
        labels = [str(label) for label in raw_issue.get("labels") or []]
        assignees = [str(a["username"]) for a in raw_issue.get("assignees") or [] if a and a.get("username")]
        return raw_issue, labels, assignees, raw_issue.get("state") == "closed"

    async def move(
        self,
        iid: int,
        column: ColumnKey,
        *,
        actor: str,
        assignee: str | None = None,
    ) -> ActionResult:
        """Place une issue dans une colonne (voir `app.core.planning.plan_move`)."""
        self._require_write()
        if column != "done":
            self._require_labels(
                [self.config.columns.idea, self.config.columns.todo, self.config.columns.doing]
            )

        async with self._lock:
            raw_issue, labels, assignees, closed = await self._read_issue(iid)
            try:
                plan = plan_move(
                    labels=labels,
                    assignees=assignees,
                    closed=closed,
                    target=column,
                    actor=actor,
                    assignee=assignee if column == "doing" else None,
                    column_labels=self._column_labels,
                    label_names=label_names_by_key(self.sync.raw.labels),
                )
                payload = move_payload(plan, self._user_ids())
            except PlanningError as exc:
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

    async def take(self, iid: int, *, actor: str) -> ActionResult:
        """Se mettre sur une tâche et la passer « En cours ». Les personnes déjà dessus y restent."""
        return await self.move(iid, "doing", actor=actor, assignee=actor)

    async def leave(self, iid: int, *, actor: str, person: str | None = None) -> ActionResult:
        """Retirer quelqu'un d'une tâche (par défaut soi-même), sans toucher aux autres.

        Si c'était la dernière personne d'une tâche « En cours », la tâche repart dans « À faire ».
        """
        self._require_write()
        who = person or actor
        async with self._lock:
            raw_issue, labels, assignees, closed = await self._read_issue(iid)
            plan = plan_leave(
                labels=labels,
                assignees=assignees,
                closed=closed,
                person=who,
                column_labels=self._column_labels,
                label_names=label_names_by_key(self.sync.raw.labels),
            )
            if plan.add_labels:
                self._require_labels(plan.add_labels)
            try:
                payload = move_payload(plan, self._user_ids())
            except PlanningError as exc:
                raise ActionError("invalid", exc.detail) from exc
            if not payload:
                return await self._result(iid, raw_issue)

            updated = await self._gitlab(self.sync.client.update_issue(iid, payload), f"#{iid}")
            log.info(
                "Écriture GitLab : %s retire %s de #%s%s",
                actor,
                who,
                iid,
                " (plus personne : retour dans « À faire »)" if plan.add_labels else "",
            )
            return await self._result(iid, updated if isinstance(updated, dict) else None)

    def _milestone_id(self, deadline_key: str) -> int:
        """Identifiant GitLab du jalon d'une échéance du calendrier (`Deadline.key`)."""
        deadline = next((d for d in self.sync.snapshot.deadlines if d.key == deadline_key), None)
        if deadline is None:
            raise ActionError("invalid", f"Échéance inconnue : « {deadline_key} ».")
        if deadline.milestone is None:
            raise ActionError(
                "setup_needed",
                f"L'échéance « {deadline.title} » n'a pas encore de jalon dans GitLab. "
                "Crée-le d'abord depuis la tuile « Mise en place ».",
            )
        return deadline.milestone.id

    async def create_idea(
        self, text: str, *, actor: str, domain: str | None = None, source: Source = "dashboard"
    ) -> ActionResult:
        """Crée une issue « Idée », avec un domaine éventuel."""
        return await self.create_task(text, actor=actor, domain=domain, column="idea", source=source)

    async def create_task(
        self,
        text: str,
        *,
        actor: str,
        domain: str | None = None,
        column: Literal["idea", "todo"] = "todo",
        deadline: str | None = None,
        done_when: str | None = None,
        source: Source = "dashboard",
    ) -> ActionResult:
        """Crée une issue dans « Idées » ou « À faire » : domaine, échéance et critère de fin facultatifs."""
        self._require_write()
        try:
            parsed = parse_idea(text, [d.name for d in self.config.domains], domain)
            criterion = clean_done_when(done_when)
        except PlanningError as exc:
            raise ActionError("invalid", exc.detail) from exc
        column_label = self.config.columns.todo if column == "todo" else self.config.columns.idea
        wanted = [column_label, *([parsed.domain] if parsed.domain else [])]
        self._require_labels(wanted)

        names = label_names_by_key(self.sync.raw.labels)
        labels = [names.get(normalize_label(name), name) for name in wanted]
        description = (
            idea_description(actor, source)
            if column == "idea" and criterion is None
            else task_description(actor, source, column=column, done_when=criterion)
        )
        fields: dict[str, Any] = {
            "title": parsed.title,
            "labels": ",".join(labels),
            "description": description,
        }
        if deadline:
            fields["milestone_id"] = self._milestone_id(deadline)

        what = "l'idée" if column == "idea" else "la tâche"
        async with self._lock:
            created = await self._gitlab(self.sync.client.create_issue(fields), f"Création de {what}")
            iid = int(created["iid"])
            log.info("Écriture GitLab : %s crée %s #%s (%s)", actor, what, iid, source)
            return await self._result(iid, created)

    async def edit(
        self,
        iid: int,
        *,
        actor: str,
        domain: str | Keep | None = KEEP,
        deadline: str | Keep | None = KEEP,
    ) -> ActionResult:
        """Change le domaine et l'échéance d'une issue. `KEEP` : ne pas toucher ; None : retirer."""
        self._require_write()
        new_milestone: int | Keep | None = KEEP
        if not isinstance(deadline, Keep):
            new_milestone = self._milestone_id(deadline) if deadline else None

        async with self._lock:
            raw_issue, labels, _, _ = await self._read_issue(iid)
            milestone = raw_issue.get("milestone") or {}
            try:
                payload = plan_edit(
                    labels=labels,
                    milestone_id=int(milestone["id"]) if milestone.get("id") is not None else None,
                    domains=[d.name for d in self.config.domains],
                    label_names=label_names_by_key(self.sync.raw.labels),
                    domain=domain,
                    new_milestone_id=new_milestone,
                )
            except PlanningError as exc:
                raise ActionError("invalid", exc.detail) from exc
            if "add_labels" in payload:
                self._require_labels([payload["add_labels"]])
            if not payload:
                return await self._result(iid, raw_issue)

            updated = await self._gitlab(self.sync.client.update_issue(iid, payload), f"#{iid}")
            log.info("Écriture GitLab : %s modifie #%s (%s)", actor, iid, ", ".join(sorted(payload)))
            return await self._result(iid, updated if isinstance(updated, dict) else None)

    async def comment(self, iid: int, text: str, *, actor: str) -> IssueDetail:
        """Ajoute un commentaire à une issue, signé de la personne (GitLab l'attribue au robot du token)."""
        self._require_write()
        try:
            body = comment_body(self.first_name(actor), actor, clean_comment(text))
        except PlanningError as exc:
            raise ActionError("invalid", exc.detail) from exc
        async with self._lock:
            await self._read_issue(iid)
            await self._gitlab(self.sync.client.create_issue_note(iid, body), f"#{iid}")
            log.info("Écriture GitLab : %s commente #%s", actor, iid)
            await self.sync.refresh_issue(iid)
        detail = await self.sync.issue_detail(iid)
        if detail is None:
            raise ActionError("not_found", f"La tâche #{iid} n'existe plus dans GitLab.")
        return detail

    # --- registre d'usage de l'IA -----------------------------------------------------------------

    async def _repository(self, work: Any, what: str) -> Any:
        """Comme `_gitlab`, pour le dépôt : un refus ne désactive pas les actions des tâches."""
        try:
            return await work
        except GitLabError as exc:
            if exc.status == 401:
                await self.sync.mark_read_only(FORBIDDEN_WRITE)
                raise ActionError("read_only", FORBIDDEN_WRITE) from exc
            if exc.status == 403:
                raise ActionError("read_only", FORBIDDEN_REPOSITORY) from exc
            if exc.status == 404:
                raise ActionError("not_found", f"{what} : introuvable dans GitLab.") from exc
            raise ActionError("gitlab", f"{what} : {exc}") from exc

    def _commit_author(self, username: str) -> dict[str, str]:
        """Nom et adresse « noreply » de la personne dans GitLab, pour que le commit soit à son nom."""
        member = next((m for m in self.sync.raw.members if m.get("username") == username), None)
        host = urlsplit(self.sync.snapshot.project.web_url).hostname
        if member is None or member.get("id") is None or not host:
            return {}
        return {
            "author_name": str(member.get("name") or username),
            "author_email": f"{int(member['id'])}-{username}@users.noreply.{host}",
        }

    async def _free_registry_branch(self, username: str) -> str:
        for attempt in range(1, MAX_REGISTRY_BRANCHES + 1):
            name = registry_branch(username, attempt)
            if await self._repository(self.sync.client.branch(name), "Branche") is None:
                return name
        raise ActionError(
            "gitlab",
            "Trop d'anciennes branches de relecture dans le dépôt du jeu : supprime celles déjà fusionnées.",
        )

    async def complete_registry(self, *, line: int, expected: str, text: str, actor: str) -> AiLog:
        """Propose le texte d'une personne pour la colonne « vérifié » d'une de ses lignes du registre.

        Jamais d'écriture sur la branche principale : un commit sur une branche de relecture, et une merge
        request qu'un autre membre fusionnera. Si la personne a déjà une merge request de relecture ouverte,
        le commit s'y ajoute.
        """
        self._require_write()
        capabilities = self.sync.capabilities
        if not capabilities.registry_write:
            raise ActionError("read_only", capabilities.registry_reason or FORBIDDEN_REPOSITORY)
        try:
            statement = clean_statement(text)
        except RegistryError as exc:
            raise ActionError("invalid", exc.detail) from exc

        project = self.sync.snapshot.project
        ref, path = project.default_branch, self.config.ai_log.path
        first_name = self.first_name(actor)

        async with self._lock:
            opened = await self._repository(self.sync.client.merge_requests(), "Merge requests")
            existing = next(
                (mr for mr in opened if is_registry_branch(str(mr.get("source_branch") or ""), actor)), None
            )
            branch = str(existing["source_branch"]) if existing else None

            file = await self._repository(self.sync.client.file(path, branch or ref), "Registre")
            if file is None:
                raise ActionError("not_found", f"Le registre « {path} » n'existe pas dans le dépôt du jeu.")
            sessions, _ = parse_ai_log(
                file["content"],
                members=self.config.members,
                log_path=path,
                project_web_url=project.web_url,
                ref=ref,
            )
            session = next((s for s in sessions if s.line == line), None)
            if session is None:
                raise ActionError("invalid", "Cette ligne n'est plus une session du registre : recharge.")
            if actor not in session.members:
                people = ", ".join(session.humans)
                raise ActionError(
                    "forbidden", f"Cette ligne concerne {people} : seule la personne concernée la complète."
                )
            try:
                content = replace_checked(file["content"], line=line, expected=expected, statement=statement)
            except RegistryError as exc:
                raise ActionError("invalid", exc.detail) from exc

            action: dict[str, Any] = {"action": "update", "file_path": path, "content": content}
            if file.get("last_commit_id"):
                action["last_commit_id"] = file["last_commit_id"]
            commit: dict[str, Any] = {
                "branch": branch or await self._free_registry_branch(actor),
                "commit_message": registry_commit_message(first_name, session),
                "actions": [action],
            }
            if branch is None:
                commit["start_branch"] = ref
            author = self._commit_author(actor)
            try:
                await self.sync.client.create_commit({**commit, **author})
            except GitLabError as exc:
                # Une règle de l'instance peut refuser un auteur qui n'est pas le compte du token : le commit
                # est alors fait au nom du robot, et la merge request dit qui a écrit le texte.
                if not author or exc.status not in (400, 403, 422):
                    await self._repository(_raise(exc), "Commit du registre")
                log.warning("Commit au nom de %s refusé (%s) : nouvel essai au nom du robot", actor, exc)
                await self._repository(self.sync.client.create_commit(commit), "Commit du registre")

            if existing is None:
                fields: dict[str, Any] = {
                    "source_branch": commit["branch"],
                    "target_branch": ref,
                    "title": registry_title(first_name),
                    "description": registry_mr_description(actor),
                    "remove_source_branch": True,
                }
                member_id = self._user_ids().get(actor)
                if member_id is not None:
                    fields["assignee_id"] = member_id
                existing = await self._repository(
                    self.sync.client.create_merge_request(fields), "Merge request du registre"
                )
            log.info(
                "Écriture GitLab : %s complète la ligne %s du registre (branche %s, merge request !%s)",
                actor,
                line,
                commit["branch"],
                existing.get("iid"),
            )
        return await self.sync.refresh_registry()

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


async def _raise(exc: GitLabError) -> None:
    """Relève une erreur de GitLab à travers `_repository`, pour la traduire comme les autres."""
    raise exc


def _already_exists(exc: GitLabError) -> bool:
    """GitLab signale un doublon par 409, ou par 400 avec « has already been taken »."""
    return exc.status == 409 or (exc.status == 400 and "already" in str(exc).lower())
