"""GitLab simulé avec respx : les tests modifient ses données entre deux relectures."""

from __future__ import annotations

import base64
import json
import re
from datetime import datetime, timedelta
from typing import Any
from urllib.parse import unquote

import httpx
import pytest
import respx

from app.core.models import ProjectInfo
from app.gitlab.client import GitLabClient
from app.gitlab.sync import Synchronizer
from tests import factories

BASE = "https://gitlab.example"
PROJECT = "groupe/jeu"
API = f"{BASE}/api/v4/projects/groupe%2Fjeu"
TOKEN_URL = f"{BASE}/api/v4/personal_access_tokens/self"
FALLBACK = ProjectInfo(name="Jeu", path=PROJECT, web_url=f"{BASE}/{PROJECT}", default_branch="main")


class Clock:
    def __init__(self) -> None:
        self.now: datetime = factories.NOW

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **kwargs: float) -> None:
        self.now += timedelta(**kwargs)


class FakeGitLab:
    """État d'un faux projet GitLab, servi par respx."""

    def __init__(self, router: respx.MockRouter) -> None:
        self.router = router
        self.down = False
        self.project = factories.project()
        self.labels: list[dict[str, Any]] = [
            factories.label("Idée"),
            factories.label("À faire"),
            factories.label("En cours"),
        ]
        self.milestones: list[dict[str, Any]] = [factories.milestone(7, "Remise du CdST")]
        self.issues: dict[int, dict[str, Any]] = {}
        self.notes: dict[int, list[dict[str, Any]]] = {}
        self.members: list[dict[str, Any]] = [
            factories.user("arthur.jeaugey", user_id=1),
            factories.user("theo.wu", user_id=2),
            factories.user("louis.landanger", user_id=3),
        ]
        self.merge_requests: dict[int, dict[str, Any]] = {}
        self.approvals: dict[int, list[str]] = {}
        self.closes: dict[int, list[int]] = {}
        self.pipelines: list[dict[str, Any]] = []
        self.commits: list[dict[str, Any]] = []
        # Fichiers du dépôt : chemin → contenu (le registre d'usage de l'IA, par exemple).
        self.files: dict[str, str] = {}
        # Autres branches : nom → fichiers. Une branche est créée par un commit qui donne `start_branch`.
        self.branches: dict[str, dict[str, str]] = {}
        # Dernier commit de chaque fichier, par branche : pour refuser une modification d'une vieille version.
        self.file_commits: dict[tuple[str, str], str] = {}
        # Comme une règle de poussée de GitLab : refuser un commit dont l'auteur n'est pas le compte du token.
        self.reject_other_authors = False
        self.tags: list[dict[str, Any]] = []
        self.events: list[dict[str, Any]] = []
        # Le token du serveur, tel que le décrit GET /personal_access_tokens/self.
        self.token: dict[str, Any] = {
            "id": 1,
            "name": "serveur",
            "scopes": ["api"],
            "active": True,
            "revoked": False,
        }
        # Écritures reçues : (méthode, chemin relatif au projet, corps JSON).
        self.writes: list[tuple[str, str, dict[str, Any]]] = []
        # Réponses forcées pour un chemin donné (relatif au projet), prioritaires sur les données.
        self.overrides: dict[str, httpx.Response] = {}
        # Réponses forcées pour les seules écritures (« * » : toutes les écritures).
        self.write_overrides: dict[str, httpx.Response] = {}
        self.log: list[httpx.Request] = []
        self._wire()

    # --- observation ----------------------------------------------------------------------------

    @property
    def requests(self) -> list[httpx.Request]:
        return list(self.log)

    def paths(self) -> list[str]:
        return [r.url.path.split("/projects/groupe/jeu", 1)[-1] or "/" for r in self.requests]

    def count(self, suffix: str) -> int:
        return sum(1 for path in self.paths() if path == suffix)

    def reset_calls(self) -> None:
        self.log.clear()

    # --- dépôt ----------------------------------------------------------------------------------

    def tree(self, ref: str) -> dict[str, str] | None:
        """Les fichiers d'une branche, ou None si elle n'existe pas."""
        return self.files if ref == self.project["default_branch"] else self.branches.get(ref)

    def last_commit_of(self, ref: str, path: str) -> str:
        return self.file_commits.get((ref, path), f"commit-initial-{ref}")

    def merge(self, iid: int) -> None:
        """Fusionne une merge request : ses fichiers arrivent sur la branche principale."""
        mr = self.merge_requests.pop(iid)
        main = self.project["default_branch"]
        for path, content in self.branches.pop(mr["source_branch"]).items():
            if self.files.get(path) != content:
                self.files[path] = content
                self.file_commits[(main, path)] = f"fusion-{iid}"

    # --- câblage --------------------------------------------------------------------------------

    def _json(self, producer):
        def handler(request: httpx.Request, **kwargs: str) -> httpx.Response:
            self.log.append(request)
            if self.down:
                raise httpx.ConnectError("connexion refusée", request=request)
            relative = request.url.path.split("/projects/groupe/jeu", 1)[-1]
            forced = self.overrides.get(relative)
            if forced is None and request.method != "GET":
                forced = self.write_overrides.get(relative) or self.write_overrides.get("*")
            if forced is not None:
                return forced
            result = producer(request, **kwargs)
            if isinstance(result, httpx.Response):
                return result
            return httpx.Response(200, json=result)

        return handler

    def _wire(self) -> None:
        route = self.router
        not_found = httpx.Response(404, json={"message": "404 Not Found"})

        def issues(request: httpx.Request) -> list[dict[str, Any]]:
            after = request.url.params.get("updated_after")
            found = list(self.issues.values())
            if after:
                limit = datetime.fromisoformat(after)
                found = [i for i in found if datetime.fromisoformat(i["updated_at"]) > limit]
            return found

        def one_issue(request: httpx.Request, iid: str):
            return self.issues.get(int(iid)) or not_found

        def one_mr(request: httpx.Request, iid: str):
            return self.merge_requests.get(int(iid)) or not_found

        def member(request: httpx.Request, user_id: str):
            return next((m for m in self.members if m["id"] == int(user_id)), None) or not_found

        def commit(request: httpx.Request, sha: str):
            return next((c for c in self.commits if c["id"] == sha), None) or not_found

        route.get(url__regex=rf"^{re.escape(API)}$").mock(side_effect=self._json(lambda r: self.project))
        route.get(f"{API}/labels").mock(side_effect=self._json(lambda r: self.labels))
        route.get(f"{API}/milestones").mock(side_effect=self._json(lambda r: self.milestones))
        route.get(f"{API}/issues").mock(side_effect=self._json(issues))
        route.get(url__regex=rf"^{re.escape(API)}/issues/(?P<iid>\d+)/notes(\?.*)?$").mock(
            side_effect=self._json(lambda r, iid: self.notes.get(int(iid), []))
        )
        route.get(url__regex=rf"^{re.escape(API)}/issues/(?P<iid>\d+)$").mock(
            side_effect=self._json(one_issue)
        )
        route.get(f"{API}/members/all").mock(side_effect=self._json(lambda r: self.members))
        route.get(url__regex=rf"^{re.escape(API)}/members/all/(?P<user_id>\d+)$").mock(
            side_effect=self._json(member)
        )
        route.get(f"{API}/merge_requests").mock(
            side_effect=self._json(lambda r: [dict(mr) for mr in self.merge_requests.values()])
        )
        route.get(url__regex=rf"^{re.escape(API)}/merge_requests/(?P<iid>\d+)/approvals$").mock(
            side_effect=self._json(
                lambda r, iid: {
                    "approved_by": [{"user": {"username": u}} for u in self.approvals.get(int(iid), [])]
                }
            )
        )
        route.get(url__regex=rf"^{re.escape(API)}/merge_requests/(?P<iid>\d+)/closes_issues(\?.*)?$").mock(
            side_effect=self._json(lambda r, iid: [{"iid": i} for i in self.closes.get(int(iid), [])])
        )
        route.get(url__regex=rf"^{re.escape(API)}/merge_requests/(?P<iid>\d+)$").mock(
            side_effect=self._json(one_mr)
        )
        route.get(f"{API}/pipelines").mock(side_effect=self._json(lambda r: self.pipelines))

        def commits(request: httpx.Request) -> list[dict[str, Any]]:
            per_page = int(request.url.params.get("per_page", 20))
            start = (int(request.url.params.get("page", 1)) - 1) * per_page
            return self.commits[start : start + per_page]

        def raw_file(request: httpx.Request, file: str):
            tree = self.tree(request.url.params.get("ref", self.project["default_branch"]))
            content = (tree or {}).get(unquote(file))
            return not_found if content is None else httpx.Response(200, text=content)

        def file_with_identity(request: httpx.Request, file: str):
            ref = request.url.params.get("ref", self.project["default_branch"])
            path = unquote(file)
            content = (self.tree(ref) or {}).get(path)
            if content is None:
                return not_found
            return {
                "file_path": path,
                "ref": ref,
                "encoding": "base64",
                "content": base64.b64encode(content.encode()).decode(),
                "last_commit_id": self.last_commit_of(ref, path),
            }

        def one_branch(request: httpx.Request, name: str):
            name = unquote(name)
            return {"name": name} if self.tree(name) is not None else not_found

        route.get(f"{API}/repository/commits").mock(side_effect=self._json(commits))
        route.get(url__regex=rf"^{re.escape(API)}/repository/files/(?P<file>[^/?]+)/raw(\?.*)?$").mock(
            side_effect=self._json(raw_file)
        )
        route.get(url__regex=rf"^{re.escape(API)}/repository/files/(?P<file>[^/?]+)(\?.*)?$").mock(
            side_effect=self._json(file_with_identity)
        )
        route.get(url__regex=rf"^{re.escape(API)}/repository/branches/(?P<name>[^/?]+)$").mock(
            side_effect=self._json(one_branch)
        )
        route.get(url__regex=rf"^{re.escape(API)}/repository/commits/(?P<sha>[0-9a-f]+)$").mock(
            side_effect=self._json(commit)
        )
        route.get(f"{API}/repository/tags").mock(side_effect=self._json(lambda r: self.tags))
        route.get(f"{API}/events").mock(side_effect=self._json(lambda r: self.events))
        route.get(TOKEN_URL).mock(side_effect=self._json(lambda r: self.token))

        # --- écritures : elles modifient réellement l'état du faux projet -------------------------
        def record(request: httpx.Request) -> dict[str, Any]:
            body = json.loads(request.content or b"{}")
            relative = request.url.path.split("/projects/groupe/jeu", 1)[-1]
            self.writes.append((request.method, relative, body))
            return body

        def user_by_id(user_id: int) -> dict[str, Any] | None:
            return next((m for m in self.members if m["id"] == user_id), None)

        def milestone_by_id(milestone_id: Any) -> dict[str, Any] | None:
            # Comme GitLab : 0 ou vide retire le jalon.
            return next((m for m in self.milestones if milestone_id and m["id"] == int(milestone_id)), None)

        def update_issue(request: httpx.Request, iid: str):
            body = record(request)
            issue = self.issues.get(int(iid))
            if issue is None:
                return not_found
            if "milestone_id" in body:
                issue["milestone"] = milestone_by_id(body["milestone_id"])
            labels = list(issue["labels"])
            for name in filter(None, str(body.get("remove_labels", "")).split(",")):
                labels = [label for label in labels if label != name]
            for name in filter(None, str(body.get("add_labels", "")).split(",")):
                if name not in labels:
                    labels.append(name)
            issue["labels"] = labels
            if "assignee_ids" in body:
                ids = [i for i in body["assignee_ids"] if i]
                issue["assignees"] = [user_by_id(i) for i in ids if user_by_id(i)]
            if body.get("state_event") == "close":
                issue["state"], issue["closed_at"] = "closed", factories.NOW.isoformat()
            elif body.get("state_event") == "reopen":
                issue["state"], issue["closed_at"] = "opened", None
            issue["updated_at"] = factories.NOW.isoformat()
            return issue

        def create_issue(request: httpx.Request):
            body = record(request)
            iid = max(self.issues, default=0) + 1
            created = factories.issue(
                iid,
                title=body["title"],
                labels=[name for name in str(body.get("labels", "")).split(",") if name],
                updated_days_ago=0,
                description=body.get("description", ""),
                milestone=milestone_by_id(body.get("milestone_id")),
            )
            self.issues[iid] = created
            return httpx.Response(201, json=created)

        def create_note(request: httpx.Request, iid: str):
            body = record(request)
            if int(iid) not in self.issues:
                return not_found
            notes = self.notes.setdefault(int(iid), [])
            created = {
                "id": 7000 + sum(len(n) for n in self.notes.values()),
                "body": body["body"],
                "system": False,
                "author": {"id": 900, "username": "project_42_bot_serveur", "name": "serveur"},
                "created_at": factories.NOW.isoformat(),
            }
            notes.append(created)
            self.issues[int(iid)]["user_notes_count"] = len([n for n in notes if not n.get("system")])
            return httpx.Response(201, json=created)

        def create_commit(request: httpx.Request):
            body = record(request)
            if self.reject_other_authors and "author_email" in body:
                return httpx.Response(400, json={"message": "Author's email does not match the committer"})
            branch = body["branch"]
            if self.tree(branch) is None:
                start = self.tree(body.get("start_branch", ""))
                if start is None:
                    message = "You can only create or edit files when you are on a branch"
                    return httpx.Response(400, json={"message": message})
                self.branches[branch] = dict(start)
                # Une branche neuve hérite de l'histoire de celle dont elle part.
                for path in start:
                    self.file_commits[(branch, path)] = self.last_commit_of(body["start_branch"], path)
            elif branch == self.project["default_branch"]:
                return httpx.Response(403, json={"message": "You are not allowed to push into this branch"})
            tree = self.tree(branch)
            sha = f"commit-{len(self.writes)}"
            for action in body["actions"]:
                path = action["file_path"]
                known = action.get("last_commit_id")
                if known is not None and known != self.last_commit_of(branch, path):
                    message = "You are attempting to update a file that has changed since you started."
                    return httpx.Response(400, json={"message": message})
                tree[path] = action["content"]
                self.file_commits[(branch, path)] = sha
            return httpx.Response(201, json={"id": sha, "author_name": body.get("author_name", "serveur")})

        def create_merge_request(request: httpx.Request):
            body = record(request)
            iid = max(self.merge_requests, default=0) + 1
            created = factories.merge_request(
                iid,
                author="arthur.jeaugey",
                created_hours_ago=0,
                title=body["title"],
                source_branch=body["source_branch"],
                description=body.get("description", ""),
            )
            self.merge_requests[iid] = created
            return httpx.Response(201, json=created)

        def create_label(request: httpx.Request):
            body = record(request)
            if any(label["name"] == body["name"] for label in self.labels):
                return httpx.Response(409, json={"message": "Label already exists"})
            created = factories.label(body["name"], body.get("color", "#000000"))
            self.labels.append(created)
            return httpx.Response(201, json=created)

        def create_milestone(request: httpx.Request):
            body = record(request)
            if any(m["title"] == body["title"] for m in self.milestones):
                return httpx.Response(400, json={"message": {"title": ["has already been taken"]}})
            created = {
                **factories.milestone(100 + len(self.milestones), body["title"]),
                "due_date": body.get("due_date"),
            }
            self.milestones.append(created)
            return httpx.Response(201, json=created)

        route.put(url__regex=rf"^{re.escape(API)}/issues/(?P<iid>\d+)$").mock(
            side_effect=self._json(update_issue)
        )
        route.post(f"{API}/issues").mock(side_effect=self._json(create_issue))
        route.post(f"{API}/labels").mock(side_effect=self._json(create_label))
        route.post(f"{API}/milestones").mock(side_effect=self._json(create_milestone))
        route.post(f"{API}/repository/commits").mock(side_effect=self._json(create_commit))
        route.post(url__regex=rf"^{re.escape(API)}/issues/(?P<iid>\d+)/notes$").mock(
            side_effect=self._json(create_note)
        )
        route.post(f"{API}/merge_requests").mock(side_effect=self._json(create_merge_request))


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def gitlab():
    with respx.mock(assert_all_called=False) as router:
        yield FakeGitLab(router)


@pytest.fixture
async def client(gitlab):
    client = GitLabClient(BASE, "jeton-de-test", PROJECT)
    yield client
    await client.aclose()


@pytest.fixture
async def sync(gitlab, client, clock):
    synchronizer = Synchronizer(
        client,
        factories.config(),
        project_fallback=FALLBACK,
        poll_interval=30,
        full_refresh_interval=600,
        webhook_fresh_seconds=3600,
        clock=clock,
    )
    yield synchronizer
    await synchronizer.stop()
