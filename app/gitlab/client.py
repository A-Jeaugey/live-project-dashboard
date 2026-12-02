"""Client de l'API REST de GitLab. Lecture seule : il n'émet que des requêtes GET."""

from __future__ import annotations

import base64
import logging
from datetime import datetime
from typing import Any
from urllib.parse import quote

import httpx

log = logging.getLogger(__name__)

PER_PAGE = 100


class GitLabError(Exception):
    """Échec d'un appel à GitLab. Le message est affichable tel quel et ne contient aucun secret."""

    def __init__(self, message: str, *, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


class GitLabClient:
    def __init__(
        self,
        base_url: str,
        token: str,
        project: str,
        *,
        timeout: float = 15.0,
        max_pages: int = 50,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._project = f"/projects/{quote(project, safe='')}"
        self._max_pages = max_pages
        self._http = httpx.AsyncClient(
            base_url=f"{base_url.rstrip('/')}/api/v4",
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/json",
                "User-Agent": "carnet-5nights",
            },
            timeout=timeout,
            transport=transport,
        )

    async def aclose(self) -> None:
        await self._http.aclose()

    # --- transport ------------------------------------------------------------------------------

    async def _request(self, path: str, params: dict[str, Any] | None = None) -> httpx.Response:
        try:
            response = await self._http.get(path, params=params)
        except httpx.TimeoutException as exc:
            raise GitLabError("GitLab ne répond pas (délai dépassé)") from exc
        except httpx.HTTPError as exc:
            raise GitLabError(f"GitLab est injoignable ({type(exc).__name__})") from exc
        if response.status_code >= 400:
            raise GitLabError(_describe_status(response.status_code), status=response.status_code)
        return response

    async def _get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        response = await self._request(path, params)
        try:
            return response.json()
        except ValueError as exc:
            raise GitLabError("GitLab a renvoyé une réponse illisible") from exc

    async def _send(self, method: str, path: str, body: dict[str, Any]) -> Any:
        """Écriture (POST, PUT). Mêmes erreurs que les lectures, plus le motif donné par GitLab."""
        try:
            response = await self._http.request(method, path, json=body)
        except httpx.TimeoutException as exc:
            raise GitLabError("GitLab ne répond pas (délai dépassé)") from exc
        except httpx.HTTPError as exc:
            raise GitLabError(f"GitLab est injoignable ({type(exc).__name__})") from exc
        if response.status_code >= 400:
            raise GitLabError(_describe_write_status(response), status=response.status_code)
        try:
            return response.json()
        except ValueError as exc:
            raise GitLabError("GitLab a renvoyé une réponse illisible") from exc

    async def _get_or_none(self, path: str, params: dict[str, Any] | None = None) -> Any | None:
        try:
            return await self._get(path, params)
        except GitLabError as exc:
            if exc.status == 404:
                return None
            raise

    async def _paginate(self, path: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        """Parcourt toutes les pages d'une liste (pagination par numéro de page ou par lien)."""
        items: list[dict[str, Any]] = []
        query: dict[str, Any] | None = {**(params or {}), "per_page": PER_PAGE}
        url = path
        for _ in range(self._max_pages):
            response = await self._request(url, query)
            try:
                page = response.json()
            except ValueError as exc:
                raise GitLabError("GitLab a renvoyé une réponse illisible") from exc
            if not isinstance(page, list):
                raise GitLabError("GitLab a renvoyé une réponse inattendue")
            items.extend(page)

            next_page = response.headers.get("x-next-page", "").strip()
            next_link = response.links.get("next", {}).get("url")
            if next_page:
                query = {**(params or {}), "per_page": PER_PAGE, "page": next_page}
                url = path
            elif next_link:
                query, url = None, next_link
            else:
                return items
        log.warning("Pagination interrompue après %s pages pour %s", self._max_pages, path)
        return items

    # --- projet ---------------------------------------------------------------------------------

    async def project(self) -> dict[str, Any]:
        return await self._get(self._project)

    async def labels(self) -> list[dict[str, Any]]:
        return await self._paginate(f"{self._project}/labels")

    async def milestones(self) -> list[dict[str, Any]]:
        return await self._paginate(f"{self._project}/milestones")

    async def members(self) -> list[dict[str, Any]]:
        return await self._paginate(f"{self._project}/members/all")

    async def member(self, user_id: int) -> dict[str, Any] | None:
        """Appartenance d'un utilisateur au projet, ou None s'il n'en est pas membre."""
        return await self._get_or_none(f"{self._project}/members/all/{int(user_id)}")

    async def events(self, limit: int = 50) -> list[dict[str, Any]]:
        return await self._get(f"{self._project}/events", {"per_page": limit})

    # --- issues ---------------------------------------------------------------------------------

    async def issues(self, updated_after: datetime | None = None) -> list[dict[str, Any]]:
        params: dict[str, Any] = {"state": "all", "scope": "all", "order_by": "updated_at", "sort": "desc"}
        if updated_after is not None:
            params["updated_after"] = updated_after.isoformat()
        return await self._paginate(f"{self._project}/issues", params)

    async def issue(self, iid: int) -> dict[str, Any] | None:
        return await self._get_or_none(f"{self._project}/issues/{int(iid)}")

    async def update_issue(self, iid: int, changes: dict[str, Any]) -> dict[str, Any]:
        """Modifie une issue en une seule requête (labels, assignation, état). Renvoie l'issue modifiée."""
        return await self._send("PUT", f"{self._project}/issues/{int(iid)}", changes)

    async def create_issue_note(self, iid: int, body: str) -> dict[str, Any]:
        return await self._send("POST", f"{self._project}/issues/{int(iid)}/notes", {"body": body})

    async def create_issue(self, fields: dict[str, Any]) -> dict[str, Any]:
        return await self._send("POST", f"{self._project}/issues", fields)

    async def create_label(self, name: str, color: str, description: str = "") -> dict[str, Any]:
        return await self._send(
            "POST", f"{self._project}/labels", {"name": name, "color": color, "description": description}
        )

    async def create_milestone(self, title: str, due_date: str, description: str = "") -> dict[str, Any]:
        return await self._send(
            "POST",
            f"{self._project}/milestones",
            {"title": title, "due_date": due_date, "description": description},
        )

    async def token_self(self) -> dict[str, Any]:
        """Le token du serveur lui-même : portées, état, expiration."""
        return await self._get("/personal_access_tokens/self")

    async def issue_notes(self, iid: int) -> list[dict[str, Any]]:
        return await self._paginate(
            f"{self._project}/issues/{int(iid)}/notes", {"sort": "asc", "order_by": "created_at"}
        )

    # --- merge requests -------------------------------------------------------------------------

    async def merge_requests(self) -> list[dict[str, Any]]:
        return await self._paginate(f"{self._project}/merge_requests", {"state": "opened", "scope": "all"})

    async def merge_request(self, iid: int) -> dict[str, Any] | None:
        return await self._get_or_none(f"{self._project}/merge_requests/{int(iid)}")

    async def mr_approvals(self, iid: int) -> list[str]:
        """Noms d'utilisateur des personnes qui ont approuvé la merge request."""
        try:
            data = await self._get(f"{self._project}/merge_requests/{int(iid)}/approvals")
        except GitLabError as exc:
            if exc.status in (403, 404):  # approbations indisponibles : on fait comme s'il n'y en avait pas
                return []
            raise
        return [
            str(entry["user"]["username"])
            for entry in data.get("approved_by") or []
            if entry.get("user", {}).get("username")
        ]

    async def mr_closes_issues(self, iid: int) -> list[int]:
        """iid des issues du projet que la merge request fermera."""
        try:
            issues = await self._paginate(f"{self._project}/merge_requests/{int(iid)}/closes_issues")
        except GitLabError as exc:
            if exc.status == 404:
                return []
            raise
        return [int(issue["iid"]) for issue in issues if issue.get("iid") is not None]

    # --- dépôt et CI ----------------------------------------------------------------------------

    async def pipelines(self, ref: str, limit: int = 20) -> list[dict[str, Any]]:
        return await self._get(f"{self._project}/pipelines", {"ref": ref, "per_page": limit})

    async def last_commit(self, ref: str) -> dict[str, Any] | None:
        """Dernier commit d'une branche, ou None si le dépôt est vide."""
        commits = await self._get_or_none(
            f"{self._project}/repository/commits", {"ref_name": ref, "per_page": 1}
        )
        return commits[0] if commits else None

    async def commit(self, sha: str) -> dict[str, Any] | None:
        return await self._get_or_none(f"{self._project}/repository/commits/{quote(sha, safe='')}")

    async def tags(self, limit: int = 50) -> list[dict[str, Any]]:
        return await self._get_or_none(f"{self._project}/repository/tags", {"per_page": limit}) or []

    async def commits(self, ref: str, limit: int = 200) -> list[dict[str, Any]]:
        """Derniers commits d'une branche, les plus récents d'abord (`limit` au plus). Dépôt vide : []."""
        found: list[dict[str, Any]] = []
        size = min(PER_PAGE, limit)  # constant d'une page à l'autre, sinon les pages se chevauchent
        page = 1
        while len(found) < limit:
            batch = await self._get_or_none(
                f"{self._project}/repository/commits", {"ref_name": ref, "per_page": size, "page": page}
            )
            if not isinstance(batch, list) or not batch:
                break
            found.extend(batch)
            if len(batch) < size:
                break
            page += 1
        return found[:limit]

    async def file_raw(self, path: str, ref: str) -> str | None:
        """Contenu brut d'un fichier du dépôt, ou None s'il n'existe pas (ou si le dépôt est vide)."""
        try:
            response = await self._request(
                f"{self._project}/repository/files/{quote(path, safe='')}/raw", {"ref": ref}
            )
        except GitLabError as exc:
            if exc.status == 404:
                return None
            raise
        return response.text

    async def file(self, path: str, ref: str) -> dict[str, Any] | None:
        """Un fichier du dépôt : `content` (son texte) et `last_commit_id`. None s'il n'existe pas."""
        data = await self._get_or_none(
            f"{self._project}/repository/files/{quote(path, safe='')}", {"ref": ref}
        )
        if data is None:
            return None
        try:
            content = base64.b64decode(str(data.get("content") or "")).decode("utf-8")
        except (ValueError, UnicodeDecodeError) as exc:
            raise GitLabError("GitLab a renvoyé un fichier illisible") from exc
        return {"content": content, "last_commit_id": data.get("last_commit_id")}

    async def branch(self, name: str) -> dict[str, Any] | None:
        return await self._get_or_none(f"{self._project}/repository/branches/{quote(name, safe='')}")

    async def create_commit(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Un commit fait par l'API : branche (créée depuis `start_branch` si besoin), message, actions."""
        return await self._send("POST", f"{self._project}/repository/commits", payload)

    async def create_merge_request(self, payload: dict[str, Any]) -> dict[str, Any]:
        return await self._send("POST", f"{self._project}/merge_requests", payload)


def _describe_status(status: int) -> str:
    if status == 401:
        return "GitLab refuse le token du serveur (401) : il est peut-être expiré ou révoqué"
    if status == 403:
        return "GitLab refuse l'accès (403) : le token du serveur n'a pas les droits nécessaires"
    if status == 404:
        return "GitLab ne trouve pas la ressource demandée (404)"
    if status == 429:
        return "GitLab limite le débit des requêtes (429)"
    if status >= 500:
        return f"GitLab est en erreur ({status})"
    return f"GitLab a répondu {status}"


def _describe_write_status(response: httpx.Response) -> str:
    """Message d'erreur d'une écriture : le statut, et le motif de GitLab quand il en donne un court."""
    base = _describe_status(response.status_code)
    if response.status_code in (400, 409, 422):
        try:
            message = response.json().get("message") or response.json().get("error")
        except (ValueError, AttributeError):
            message = None
        if message:
            text = message if isinstance(message, str) else str(message)
            return f"GitLab a refusé la demande ({response.status_code}) : {text[:200]}"
    return base
