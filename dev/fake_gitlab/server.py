"""Faux GitLab pour le développement : la partie de l'API utilisée par le tableau de bord, et OAuth.

Lancement : `make dev-gitlab` (http://127.0.0.1:8001). Rien ici ne touche au vrai GitLab.
Routes de démonstration : voir `GET /_dev`.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import secrets
import time
import uuid
from datetime import UTC, datetime
from html import escape
from typing import Any
from urllib.parse import parse_qs, unquote, urlencode

import httpx
from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from joserfc import jwt
from joserfc.jwk import RSAKey
from pydantic import BaseModel

from dev.fake_gitlab.data import (
    AI_LOG_PATH,
    BOT_ID,
    BOT_NAME,
    BOT_USERNAME,
    MEMBERS,
    PROJECT_ID,
    PROJECT_PATH,
    USERS,
    State,
    build_ai_log,
    build_state,
)

BASE_URL = os.environ.get("FAKE_GITLAB_URL", "http://127.0.0.1:8001").rstrip("/")
API_TOKEN = os.environ.get("FAKE_GITLAB_TOKEN", "jeton-de-dev")
OAUTH_CLIENT_ID = os.environ.get("FAKE_OAUTH_CLIENT_ID", "carnet-dev")
OAUTH_CLIENT_SECRET = os.environ.get("FAKE_OAUTH_CLIENT_SECRET", "secret-oauth-de-dev")
WEBHOOK_TARGET = os.environ.get("FAKE_WEBHOOK_TARGET", "http://127.0.0.1:8000/hooks/gitlab")
WEBHOOK_SECRET = os.environ.get("FAKE_WEBHOOK_SECRET", "secret-webhook-de-dev")
# Comme un vrai projet dont le webhook est configuré : chaque écriture par l'API envoie aussi son webhook.
WEBHOOK_ON_WRITE = os.environ.get("FAKE_WEBHOOK_ON_WRITE", "1") not in ("0", "", "false")

app = FastAPI(title="Faux GitLab de développement", docs_url=None, redoc_url=None)
state: State = build_state(BASE_URL)
signing_key = RSAKey.generate_key(2048, parameters={"use": "sig", "alg": "RS256"}, auto_kid=True)
auth_codes: dict[str, dict[str, Any]] = {}
access_tokens: dict[str, str] = {}

P = "/api/v4/projects/{project:path}"


# --- outils ---------------------------------------------------------------------------------------


def require_token(request: Request) -> None:
    bearer = request.headers.get("authorization", "").removeprefix("Bearer ").strip()
    if API_TOKEN not in (bearer, request.headers.get("private-token", "")):
        raise HTTPException(status_code=401, detail="401 Unauthorized")


def require_project(project: str) -> None:
    if project not in (str(PROJECT_ID), PROJECT_PATH):
        raise HTTPException(status_code=404, detail="404 Project Not Found")


def guard(request: Request, project: str) -> None:
    require_token(request)
    require_project(project)


Guard = Depends(guard)


def paginated(items: list[Any], request: Request) -> JSONResponse:
    per_page = max(1, min(100, int(request.query_params.get("per_page", 20))))
    page = max(1, int(request.query_params.get("page", 1)))
    start = (page - 1) * per_page
    chunk = items[start : start + per_page]
    has_next = start + per_page < len(items)
    return JSONResponse(
        chunk,
        headers={
            "X-Total": str(len(items)),
            "X-Page": str(page),
            "X-Per-Page": str(per_page),
            "X-Next-Page": str(page + 1) if has_next else "",
        },
    )


def now_iso() -> str:
    return datetime.now(UTC).isoformat()


# --- API du projet --------------------------------------------------------------------------------


@app.get(P + "/labels", dependencies=[Guard])
def labels(request: Request) -> JSONResponse:
    return paginated(state.labels, request)


@app.get(P + "/milestones", dependencies=[Guard])
def milestones(request: Request) -> JSONResponse:
    return paginated(state.milestones, request)


@app.get(P + "/members/all/{user_id}", dependencies=[Guard])
def member(user_id: int) -> dict[str, Any]:
    found = next((m for m in state.members if m["id"] == user_id), None)
    if found is None:
        raise HTTPException(status_code=404, detail="404 Not found")
    return found


@app.get(P + "/members/all", dependencies=[Guard])
def members(request: Request) -> JSONResponse:
    return paginated(state.members, request)


@app.get(P + "/events", dependencies=[Guard])
def events(request: Request) -> JSONResponse:
    return paginated(state.events, request)


@app.get(P + "/issues/{iid}/notes", dependencies=[Guard])
def issue_notes(iid: int, request: Request) -> JSONResponse:
    if iid not in state.issues:
        raise HTTPException(status_code=404, detail="404 Not found")
    return paginated(state.notes.get(iid, []), request)


@app.get(P + "/issues/{iid}", dependencies=[Guard])
def issue(iid: int) -> dict[str, Any]:
    if iid not in state.issues:
        raise HTTPException(status_code=404, detail="404 Not found")
    return state.issues[iid]


@app.get(P + "/issues", dependencies=[Guard])
def issues(
    request: Request,
    issue_state: str = Query("all", alias="state"),
    updated_after: str | None = None,
) -> JSONResponse:
    found = list(state.issues.values())
    if issue_state in ("opened", "closed"):
        found = [i for i in found if i["state"] == issue_state]
    if updated_after:
        limit = datetime.fromisoformat(updated_after)
        found = [i for i in found if datetime.fromisoformat(i["updated_at"]) > limit]
    found.sort(key=lambda i: i["updated_at"], reverse=True)
    return paginated(found, request)


@app.get(P + "/merge_requests/{iid}/approvals", dependencies=[Guard])
def approvals(iid: int) -> dict[str, Any]:
    if iid not in state.merge_requests:
        raise HTTPException(status_code=404, detail="404 Not found")
    approvers = state.approvals.get(iid, [])
    return {
        "iid": iid,
        "approved": bool(approvers),
        "approved_by": [{"user": state.user(u)} for u in approvers],
    }


@app.get(P + "/merge_requests/{iid}/closes_issues", dependencies=[Guard])
def closes_issues(iid: int, request: Request) -> JSONResponse:
    if iid not in state.merge_requests:
        raise HTTPException(status_code=404, detail="404 Not found")
    return paginated([state.issues[i] for i in state.closes.get(iid, []) if i in state.issues], request)


@app.get(P + "/merge_requests/{iid}", dependencies=[Guard])
def merge_request(iid: int) -> dict[str, Any]:
    if iid not in state.merge_requests:
        raise HTTPException(status_code=404, detail="404 Not found")
    return state.merge_requests[iid]


@app.get(P + "/merge_requests", dependencies=[Guard])
def merge_requests(request: Request, mr_state: str = Query("all", alias="state")) -> JSONResponse:
    found = [mr for mr in state.merge_requests.values() if mr_state in ("all", mr["state"])]
    # Comme le vrai GitLab, la liste ne donne pas le pipeline de tête : il faut lire le détail.
    return paginated([{k: v for k, v in mr.items() if k != "head_pipeline"} for mr in found], request)


@app.get(P + "/pipelines", dependencies=[Guard])
def pipelines(request: Request) -> JSONResponse:
    return paginated(state.pipelines, request)


@app.get(P + "/repository/commits/{sha}", dependencies=[Guard])
def commit(sha: str) -> dict[str, Any]:
    found = next((c for c in state.commits if c["id"] == sha), None)
    if found is None:
        raise HTTPException(status_code=404, detail="404 Commit Not Found")
    return found


@app.get(P + "/repository/commits", dependencies=[Guard])
def commits(request: Request) -> JSONResponse:
    return paginated(state.commits, request)


def tree(ref: str | None) -> dict[str, str] | None:
    """Les fichiers d'une branche, ou None si elle n'existe pas."""
    if ref in (None, "", state.project["default_branch"]):
        return state.files
    return state.branches.get(ref)


def last_commit_of(ref: str, path: str) -> str:
    return state.file_commits.get((ref, path), "0" * 39 + "1")


@app.get(P + "/repository/files/{file_path:path}/raw", dependencies=[Guard])
def raw_file(file_path: str, ref: str | None = None) -> Response:
    content = (tree(ref) or {}).get(unquote(file_path))
    if content is None:
        raise HTTPException(status_code=404, detail="404 File Not Found")
    return Response(content, media_type="text/plain; charset=utf-8")


@app.get(P + "/repository/files/{file_path:path}", dependencies=[Guard])
def file_with_identity(file_path: str, ref: str | None = None) -> dict[str, Any]:
    path = unquote(file_path)
    branch = ref or state.project["default_branch"]
    content = (tree(branch) or {}).get(path)
    if content is None:
        raise HTTPException(status_code=404, detail="404 File Not Found")
    return {
        "file_name": path.rsplit("/", 1)[-1],
        "file_path": path,
        "ref": branch,
        "encoding": "base64",
        "content": base64.b64encode(content.encode()).decode(),
        "last_commit_id": last_commit_of(branch, path),
    }


@app.get(P + "/repository/branches/{name:path}", dependencies=[Guard])
def branch(name: str) -> dict[str, Any]:
    name = unquote(name)
    if tree(name) is None:
        raise HTTPException(status_code=404, detail="404 Branch Not Found")
    return {"name": name, "protected": name == state.project["default_branch"]}


@app.get(P + "/repository/tags", dependencies=[Guard])
def tags(request: Request) -> JSONResponse:
    return paginated(state.tags, request)


@app.get(P, dependencies=[Guard])
def project() -> dict[str, Any]:
    return state.project


# --- API : écritures (utilisées par les actions du tableau de bord et du bot) ---------------------------
#
# Elles modifient réellement les données servies plus haut. Comme sur le vrai GitLab, ce qui est écrit avec
# le token du serveur est signé par son utilisateur technique (BOT_USERNAME), et un token sans la portée
# « api » est refusé (403). `POST /_dev/token?scopes=read_api` simule un token en lecture seule.


def require_write_scope(request: Request, project: str) -> None:
    guard(request, project)
    if "api" not in state.token_scopes:
        raise HTTPException(status_code=403, detail="insufficient_scope")


WriteGuard = Depends(require_write_scope)


def gitlab_error(status: int, message: Any) -> JSONResponse:
    """Erreur au format de GitLab : {"message": …}."""
    return JSONResponse({"message": message}, status_code=status)


async def read_body(request: Request) -> dict[str, Any]:
    """Paramètres d'une écriture : corps JSON ou formulaire, complétés par l'URL, comme l'accepte GitLab."""
    body: dict[str, Any] = dict(request.query_params)
    raw = await request.body()
    if raw:
        if request.headers.get("content-type", "").startswith("application/json"):
            body.update(json.loads(raw))
        else:
            body.update({key: values[0] for key, values in parse_qs(raw.decode()).items()})
    return body


def name_list(value: Any) -> list[str]:
    """Liste de noms donnée en liste ou séparée par des virgules."""
    if value is None:
        return []
    items = value if isinstance(value, list) else str(value).split(",")
    return [str(item).strip() for item in items if str(item).strip()]


def new_label(name: str, color: str, description: str | None) -> dict[str, Any]:
    next_id = max((label["id"] for label in state.labels), default=0) + 1
    return {
        "id": next_id,
        "name": name,
        "color": color,
        "text_color": "#FFFFFF",
        "description": description or None,
    }


def ensure_labels(names: list[str]) -> None:
    """Comme GitLab : un label inconnu posé sur une issue est créé dans le projet, avec une couleur par défaut."""
    existing = {label["name"] for label in state.labels}
    for name in names:
        if name not in existing:
            state.labels.append(new_label(name, "#6699CC", None))
            existing.add(name)


def project_users(ids: Any) -> list[dict[str, Any]]:
    """Comptes à assigner. 0, ou un compte hors du projet, est ignoré : [0] désassigne, comme sur GitLab."""
    by_id = {member["id"]: member["username"] for member in state.members}
    people = []
    for raw in ids if isinstance(ids, list) else [ids]:
        try:
            user_id = int(raw)
        except (TypeError, ValueError):
            continue
        if user_id in by_id:
            people.append(state.user(by_id[user_id]))
    return people


def assignment_note(iid: int, before: list[str], after: list[str]) -> None:
    """Note système de GitLab : « assigned to @x and unassigned @y »."""
    added = [f"@{u}" for u in after if u not in before]
    removed = [f"@{u}" for u in before if u not in after]
    parts = ([f"assigned to {', '.join(added)}"] if added else []) + (
        [f"unassigned {', '.join(removed)}"] if removed else []
    )
    if not parts:
        return
    state.next_note_id += 1
    created = now_iso()
    state.notes.setdefault(iid, []).append(
        {
            "id": state.next_note_id,
            "body": " and ".join(parts),
            "author": state.user(BOT_USERNAME),
            "created_at": created,
            "updated_at": created,
            "system": True,
            "noteable_type": "Issue",
        }
    )


def new_issue(title: str, labels: list[str], author: str, description: str = "") -> dict[str, Any]:
    iid = max(state.issues, default=0) + 1
    created = now_iso()
    state.issues[iid] = {
        "id": 40000 + iid,
        "iid": iid,
        "project_id": PROJECT_ID,
        "title": title,
        "description": description,
        "state": "opened",
        "created_at": created,
        "updated_at": created,
        "closed_at": None,
        "labels": labels,
        "milestone": None,
        "assignees": [],
        "assignee": None,
        "author": state.user(author),
        "type": "ISSUE",
        "user_notes_count": 0,
        "task_completion_status": {"count": 0, "completed_count": 0},
        "web_url": f"{state.project_url}/-/issues/{iid}",
    }
    state.add_event("opened", "Issue", author, target_iid=iid, target_title=title)
    return state.issues[iid]


def milestone_by_id(milestone_id: Any) -> dict[str, Any] | None:
    """Le jalon désigné par son identifiant global. Comme GitLab : 0 ou vide veut dire « aucun »."""
    try:
        wanted = int(milestone_id or 0)
    except (TypeError, ValueError):
        return None
    return next((m for m in state.milestones if wanted and m["id"] == wanted), None)


def notify(background: BackgroundTasks, iid: int, action: str) -> None:
    if WEBHOOK_ON_WRITE:
        background.add_task(_issue_webhook, iid, action)


@app.put(P + "/issues/{iid}", dependencies=[WriteGuard])
async def update_issue(iid: int, request: Request, background: BackgroundTasks) -> Any:
    current = state.issues.get(iid)
    if current is None:
        raise HTTPException(status_code=404, detail="404 Not found")
    body = await read_body(request)

    labels = name_list(body["labels"]) if "labels" in body else list(current["labels"])
    removed = set(name_list(body.get("remove_labels")))
    labels = [label for label in labels if label not in removed]
    labels += [label for label in name_list(body.get("add_labels")) if label not in labels]
    ensure_labels(labels)
    current["labels"] = labels

    if "assignee_ids" in body or "assignee_id" in body:
        before = [a["username"] for a in current["assignees"]]
        people = project_users(body.get("assignee_ids", body.get("assignee_id")))
        current["assignees"], current["assignee"] = people, (people[0] if people else None)
        assignment_note(iid, before, [a["username"] for a in people])

    for key in ("title", "description"):
        if key in body:
            current[key] = str(body[key])

    if "milestone_id" in body:
        current["milestone"] = milestone_by_id(body["milestone_id"])

    action = "update"
    if body.get("state_event") == "close" and current["state"] != "closed":
        current["state"], current["closed_at"], action = "closed", now_iso(), "close"
        state.add_event("closed", "Issue", BOT_USERNAME, target_iid=iid, target_title=current["title"])
    elif body.get("state_event") == "reopen" and current["state"] == "closed":
        current["state"], current["closed_at"], action = "opened", None, "reopen"
        state.add_event("reopened", "Issue", BOT_USERNAME, target_iid=iid, target_title=current["title"])

    current["updated_at"] = now_iso()
    notify(background, iid, action)
    return current


@app.post(P + "/issues/{iid}/notes", dependencies=[WriteGuard])
async def create_issue_note(iid: int, request: Request, background: BackgroundTasks) -> JSONResponse:
    current = state.issues.get(iid)
    if current is None:
        raise HTTPException(status_code=404, detail="404 Not found")
    body = await read_body(request)
    text = str(body.get("body") or "")
    if not text.strip():
        return gitlab_error(400, {"note": ["can't be blank"]})
    # Comme GitLab : une ligne « /close » serait exécutée. Le tableau de bord les neutralise ; on le vérifie ici.
    if any(line.startswith("/close") for line in text.split("\n")):
        current["state"], current["closed_at"] = "closed", now_iso()
    state.next_note_id += 1
    created = now_iso()
    note = {
        "id": state.next_note_id,
        "body": text,
        "author": state.user(BOT_USERNAME),
        "created_at": created,
        "updated_at": created,
        "system": False,
        "noteable_type": "Issue",
    }
    state.notes.setdefault(iid, []).append(note)
    current["user_notes_count"] = len([n for n in state.notes[iid] if not n.get("system")])
    current["updated_at"] = created
    state.add_event(
        "commented on",
        "Note",
        BOT_USERNAME,
        note={"noteable_type": "Issue", "noteable_iid": iid, "body": text},
        target_title=current["title"],
    )
    notify(background, iid, "update")
    return JSONResponse(note, status_code=201)


@app.post(P + "/issues", dependencies=[WriteGuard])
async def create_issue(request: Request, background: BackgroundTasks) -> JSONResponse:
    body = await read_body(request)
    title = " ".join(str(body.get("title") or "").split())
    if not title:
        return gitlab_error(400, {"title": ["can't be blank"]})
    if len(title) > 255:
        return gitlab_error(400, {"title": ["is too long (maximum is 255 characters)"]})
    labels = name_list(body.get("labels"))
    ensure_labels(labels)
    created = new_issue(title, labels, BOT_USERNAME, str(body.get("description") or ""))
    created["milestone"] = milestone_by_id(body.get("milestone_id"))
    if body.get("assignee_ids"):
        people = project_users(body["assignee_ids"])
        created["assignees"], created["assignee"] = people, (people[0] if people else None)
    notify(background, created["iid"], "open")
    return JSONResponse(created, status_code=201)


def require_developer() -> JSONResponse | None:
    """Comme GitLab : écrire dans le dépôt demande au moins le rôle Developer."""
    if state.token_role < 30:
        return gitlab_error(403, "403 Forbidden")
    return None


@app.post(P + "/repository/commits", dependencies=[WriteGuard])
async def create_commit(request: Request) -> JSONResponse:
    if (refused := require_developer()) is not None:
        return refused
    body = await read_body(request)
    name, main = str(body.get("branch") or ""), state.project["default_branch"]
    if name == main:
        return gitlab_error(403, "You are not allowed to push into this branch")
    if tree(name) is None:
        start = str(body.get("start_branch") or "")
        source = tree(start) if start else None
        if source is None:
            return gitlab_error(400, "You can only create or edit files when you are on a branch")
        state.branches[name] = dict(source)
        for path in source:
            state.file_commits[(name, path)] = last_commit_of(start, path)
    files = state.branches[name]
    sha = uuid.uuid4().hex + uuid.uuid4().hex[:8]
    for action in body.get("actions") or []:
        path = str(action.get("file_path") or "")
        if action.get("action") != "update" or path not in files:
            return gitlab_error(400, "A file with this name doesn't exist")
        known = action.get("last_commit_id")
        if known and known != last_commit_of(name, path):
            return gitlab_error(
                400, "You are attempting to update a file that has changed since you started."
            )
        files[path] = str(action.get("content") or "")
        state.file_commits[(name, path)] = sha
    title = str(body.get("commit_message") or "").split("\n", 1)[0]
    author = str(body.get("author_name") or state.user(BOT_USERNAME)["name"])
    return JSONResponse(
        {"id": sha, "short_id": sha[:8], "title": title, "author_name": author}, status_code=201
    )


@app.post(P + "/merge_requests", dependencies=[WriteGuard])
async def create_merge_request(request: Request, background: BackgroundTasks) -> JSONResponse:
    if (refused := require_developer()) is not None:
        return refused
    body = await read_body(request)
    source = str(body.get("source_branch") or "")
    if tree(source) is None or source == state.project["default_branch"]:
        return gitlab_error(400, {"source_branch": ["is invalid"]})
    if any(mr["source_branch"] == source and mr["state"] == "opened" for mr in state.merge_requests.values()):
        return gitlab_error(409, ["Another open merge request already exists for this source branch"])
    iid = max(state.merge_requests, default=0) + 1
    created = now_iso()
    assignees = project_users([body["assignee_id"]]) if body.get("assignee_id") else []
    state.merge_requests[iid] = {
        "id": 50000 + iid,
        "iid": iid,
        "project_id": PROJECT_ID,
        "title": str(body.get("title") or ""),
        "description": str(body.get("description") or ""),
        "state": "opened",
        "draft": False,
        "work_in_progress": False,
        "created_at": created,
        "updated_at": created,
        "source_branch": source,
        "target_branch": str(body.get("target_branch") or state.project["default_branch"]),
        "author": state.user(BOT_USERNAME),
        "assignees": assignees,
        "reviewers": [],
        "sha": uuid.uuid4().hex + uuid.uuid4().hex[:8],
        "head_pipeline": None,
        "user_notes_count": 0,
        "web_url": f"{state.project_url}/-/merge_requests/{iid}",
    }
    state.closes[iid], state.approvals[iid] = [], []
    state.add_event(
        "opened",
        "MergeRequest",
        BOT_USERNAME,
        target_iid=iid,
        target_title=state.merge_requests[iid]["title"],
    )
    if WEBHOOK_ON_WRITE:
        background.add_task(_merge_request_webhook, iid, "open")
    return JSONResponse(state.merge_requests[iid], status_code=201)


@app.post(P + "/labels", dependencies=[WriteGuard])
async def create_label(request: Request) -> JSONResponse:
    body = await read_body(request)
    name, color = str(body.get("name") or "").strip(), str(body.get("color") or "").strip()
    if not name or not color:
        return JSONResponse({"error": "name, color are missing"}, status_code=400)
    if not re.fullmatch(r"#(?:[0-9A-Fa-f]{3}){1,2}", color):
        return gitlab_error(400, {"color": ["must be a valid color code"]})
    if any(label["name"] == name for label in state.labels):
        return gitlab_error(409, "Label already exists")
    label = new_label(name, color, body.get("description"))
    state.labels.append(label)
    return JSONResponse(label, status_code=201)


@app.post(P + "/milestones", dependencies=[WriteGuard])
async def create_milestone(request: Request) -> JSONResponse:
    body = await read_body(request)
    title = str(body.get("title") or "").strip()
    if not title:
        return JSONResponse({"error": "title is missing"}, status_code=400)
    due_date = body.get("due_date") or None
    if due_date is not None and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(due_date)):
        return JSONResponse({"error": "due_date is invalid"}, status_code=400)
    if any(m["title"] == title for m in state.milestones):
        return gitlab_error(400, {"title": ["has already been taken"]})
    iid = max((m["iid"] for m in state.milestones), default=0) + 1
    created = now_iso()
    milestone = {
        "id": 700 + iid,
        "iid": iid,
        "project_id": PROJECT_ID,
        "title": title,
        "description": str(body.get("description") or ""),
        "state": "active",
        "due_date": due_date,
        "start_date": None,
        "created_at": created,
        "updated_at": created,
        "web_url": f"{state.project_url}/-/milestones/{iid}",
    }
    state.milestones.append(milestone)
    return JSONResponse(milestone, status_code=201)


@app.get("/api/v4/personal_access_tokens/self")
def token_self(request: Request) -> dict[str, Any]:
    """Le token du serveur (un token de projet est le token personnel de son utilisateur technique)."""
    require_token(request)
    return {
        "id": 77,
        "name": BOT_NAME,
        "description": "Token du tableau de bord (faux GitLab)",
        "revoked": False,
        "active": True,
        "scopes": state.token_scopes,
        "user_id": BOT_ID,
        "created_at": "2026-10-20T08:00:00.000Z",
        "last_used_at": now_iso(),
        "expires_at": "2027-07-01",
    }


@app.get("/avatars/{username}.svg")
def avatar(username: str) -> Response:
    info = USERS.get(username)
    if info is None:
        raise HTTPException(status_code=404)
    initial = escape(info["name"][0])
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 96 96">'
        f'<rect width="96" height="96" fill="{info["color"]}"/>'
        '<text x="48" y="64" font-family="Georgia, serif" font-size="52" fill="#fff" '
        f'text-anchor="middle">{initial}</text></svg>'
    )
    return Response(svg, media_type="image/svg+xml", headers={"Cache-Control": "max-age=3600"})


# --- OAuth / OpenID Connect -----------------------------------------------------------------------


@app.get("/.well-known/openid-configuration")
def openid_configuration() -> dict[str, Any]:
    return {
        "issuer": BASE_URL,
        "authorization_endpoint": f"{BASE_URL}/oauth/authorize",
        "token_endpoint": f"{BASE_URL}/oauth/token",
        "userinfo_endpoint": f"{BASE_URL}/oauth/userinfo",
        "jwks_uri": f"{BASE_URL}/oauth/discovery/keys",
        "scopes_supported": ["openid", "profile", "email", "read_user", "api"],
        "response_types_supported": ["code"],
        "grant_types_supported": ["authorization_code"],
        "token_endpoint_auth_methods_supported": ["client_secret_basic", "client_secret_post"],
        "subject_types_supported": ["public"],
        "id_token_signing_alg_values_supported": ["RS256"],
        "code_challenge_methods_supported": ["plain", "S256"],
    }


@app.get("/oauth/discovery/keys")
def jwks() -> dict[str, Any]:
    return {"keys": [signing_key.as_dict(private=False)]}


@app.get("/oauth/authorize", response_class=HTMLResponse)
def authorize(request: Request, client_id: str, redirect_uri: str, response_type: str = "code") -> str:
    if client_id != OAUTH_CLIENT_ID or response_type != "code":
        raise HTTPException(status_code=400, detail="Client OAuth inconnu")
    query = dict(request.query_params)
    rows = []
    for username, info in USERS.items():
        link = f"/oauth/authorize/approve?{urlencode({**query, 'user': username})}"
        role = "membre du projet" if username in MEMBERS else "n'est PAS membre du projet"
        rows.append(
            f'<li><a href="{escape(link)}"><img src="/avatars/{escape(username)}.svg" alt="" width="40" height="40">'
            f"<span><strong>{escape(info['name'])}</strong><br><small>{escape(username)} · {role}</small></span></a></li>"
        )
    return f"""<!doctype html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Faux GitLab — connexion</title>
<style>
body{{font-family:system-ui,sans-serif;max-width:28rem;margin:3rem auto;padding:0 1rem;color:#1b1b1a;background:#f6f2e9}}
ul{{list-style:none;padding:0;display:grid;gap:.5rem}}
a{{display:flex;gap:.75rem;align-items:center;padding:.6rem .8rem;border:1px solid #c8c2b3;border-radius:.4rem;
color:inherit;text-decoration:none;background:#fcfaf4}}
a:hover,a:focus-visible{{border-color:#1c3fb7}} img{{border-radius:.2rem}} small{{color:#55524a}}
</style></head><body>
<h1>Faux GitLab</h1>
<p>Serveur de développement. Choisis la personne qui se connecte :</p>
<ul>{"".join(rows)}</ul>
</body></html>"""


@app.get("/oauth/authorize/approve")
def approve(
    user: str,
    redirect_uri: str,
    client_id: str,
    oauth_state: str = Query("", alias="state"),
    nonce: str | None = None,
    code_challenge: str | None = None,
    code_challenge_method: str | None = None,
) -> RedirectResponse:
    if user not in USERS or client_id != OAUTH_CLIENT_ID:
        raise HTTPException(status_code=400, detail="Utilisateur ou client inconnu")
    code = secrets.token_urlsafe(24)
    auth_codes[code] = {
        "user": user,
        "redirect_uri": redirect_uri,
        "nonce": nonce,
        "code_challenge": code_challenge,
        "code_challenge_method": code_challenge_method,
    }
    separator = "&" if "?" in redirect_uri else "?"
    return RedirectResponse(
        f"{redirect_uri}{separator}{urlencode({'code': code, 'state': oauth_state})}", 302
    )


def _client_credentials(
    request: Request, client_id: str | None, client_secret: str | None
) -> tuple[str, str]:
    header = request.headers.get("authorization", "")
    if header.startswith("Basic "):
        decoded = base64.b64decode(header.removeprefix("Basic ")).decode()
        basic_id, _, basic_secret = decoded.partition(":")
        return unquote(basic_id), unquote(basic_secret)
    return client_id or "", client_secret or ""


@app.post("/oauth/token")
async def token(request: Request) -> dict[str, Any]:
    # Formulaire lu à la main pour ne pas ajouter de dépendance à un outil de développement.
    form = {key: values[0] for key, values in parse_qs((await request.body()).decode()).items()}
    grant_type, code = form.get("grant_type", ""), form.get("code", "")
    redirect_uri, code_verifier = form.get("redirect_uri", ""), form.get("code_verifier")
    credentials = _client_credentials(request, form.get("client_id"), form.get("client_secret"))
    if credentials != (OAUTH_CLIENT_ID, OAUTH_CLIENT_SECRET):
        raise HTTPException(status_code=401, detail={"error": "invalid_client"})
    grant = auth_codes.pop(code, None)
    if grant_type != "authorization_code" or grant is None or grant["redirect_uri"] != redirect_uri:
        raise HTTPException(status_code=400, detail={"error": "invalid_grant"})
    if grant["code_challenge"]:
        digest = hashlib.sha256((code_verifier or "").encode()).digest()
        challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
        expected = challenge if grant["code_challenge_method"] == "S256" else (code_verifier or "")
        if expected != grant["code_challenge"]:
            raise HTTPException(
                status_code=400, detail={"error": "invalid_grant", "error_description": "PKCE"}
            )

    username = grant["user"]
    issued = int(time.time())
    claims = {
        "iss": BASE_URL,
        "sub": str(USERS[username]["id"]),
        "aud": OAUTH_CLIENT_ID,
        "exp": issued + 120,
        "iat": issued,
        "auth_time": issued,
    }
    if grant["nonce"]:
        claims["nonce"] = grant["nonce"]
    access_token = secrets.token_urlsafe(32)
    access_tokens[access_token] = username
    return {
        "access_token": access_token,
        "token_type": "Bearer",
        "expires_in": 7200,
        "refresh_token": secrets.token_urlsafe(32),
        "scope": "openid",
        "created_at": issued,
        "id_token": jwt.encode({"alg": "RS256", "kid": signing_key.kid}, claims, signing_key),
    }


@app.get("/oauth/userinfo")
def userinfo(request: Request) -> dict[str, Any]:
    username = access_tokens.get(request.headers.get("authorization", "").removeprefix("Bearer ").strip())
    if username is None:
        raise HTTPException(status_code=401, detail="invalid_token")
    info = USERS[username]
    return {
        "sub": str(info["id"]),
        "sub_legacy": hashlib.sha256(username.encode()).hexdigest(),
        "name": info["name"],
        "nickname": username,
        "preferred_username": username,
        "profile": f"{BASE_URL}/{username}",
        "picture": f"{BASE_URL}/avatars/{username}.svg",
        "groups": [],
    }


# --- routes de démonstration ----------------------------------------------------------------------


class IssuePatch(BaseModel):
    """Modification d'une issue. `par` est la personne à qui attribuer l'événement."""

    title: str | None = None
    labels: list[str] | None = None
    assignees: list[str] | None = None
    state: str | None = None
    par: str = "arthur.jeaugey"


class IssueCreate(BaseModel):
    title: str
    labels: list[str] = []
    par: str = "arthur.jeaugey"


def _send_webhook(kind: str, payload: dict[str, Any]) -> str:
    headers = {
        "Content-Type": "application/json",
        "X-Gitlab-Event": kind,
        "X-Gitlab-Token": WEBHOOK_SECRET,
        "X-Gitlab-Event-UUID": str(uuid.uuid4()),
        "Idempotency-Key": str(uuid.uuid4()),
        "User-Agent": "GitLab/faux",
    }
    try:
        response = httpx.post(WEBHOOK_TARGET, content=json.dumps(payload), headers=headers, timeout=5)
    except httpx.HTTPError as exc:
        return f"échec ({type(exc).__name__})"
    return f"HTTP {response.status_code}"


def _merge_request_webhook(iid: int, action: str) -> str:
    payload = {
        "object_kind": "merge_request",
        "project": {"id": PROJECT_ID, "path_with_namespace": PROJECT_PATH},
        "object_attributes": {"iid": iid, "action": action},
    }
    return _send_webhook("Merge Request Hook", payload)


def _issue_webhook(iid: int, action: str) -> str:
    payload = {
        "object_kind": "issue",
        "event_type": "issue",
        "project": {"id": PROJECT_ID, "path_with_namespace": PROJECT_PATH},
        "object_attributes": {"iid": iid, "action": action},
    }
    return _send_webhook("Issue Hook", payload)


@app.get("/_dev")
def dev_help() -> dict[str, Any]:
    return {
        "routes": {
            "POST /_dev/issues/{iid}": "modifie une issue : title, labels, assignees, state (opened|closed), par",
            "POST /_dev/issues": "crée une issue : title, labels, par",
            "POST /_dev/merge_requests/{iid}/approve?par=…": "approuve une merge request",
            "POST /_dev/merge_requests/{iid}/merge?par=…": "fusionne une merge request : les fichiers de sa "
            "branche arrivent sur la branche principale",
            "POST /_dev/token?scopes=read_api": "token en lecture seule (scopes=api pour revenir à l'écriture) ; "
            "?role=20 lui donne le rôle Reporter (30 : Developer), qui ne peut pas écrire dans le dépôt ; "
            "l'application le voit à sa prochaine relecture complète",
            "POST /_dev/labels/supprimer?noms=…": "supprime des labels (par défaut ceux des colonnes) ; comme sur "
            "GitLab, les issues les perdent aussi",
            "POST /_dev/registre/retirer": "retire le registre d'usage de l'IA du dépôt (vue « fichier absent ») ; "
            "avec ?webhook=1, l'application le voit tout de suite",
            "POST /_dev/registre/remettre": "remet le registre d'exemple (dix sessions, deux lignes à corriger)",
            "POST /_dev/reset": "remet les données d'exemple à neuf",
        },
        "api": "les écritures de l'API (PUT issues, POST issues/labels/milestones) modifient les données, "
        "créent les événements et envoient le webhook (FAKE_WEBHOOK_ON_WRITE=0 pour s'en passer)",
        "option": "ajouter ?webhook=1 pour envoyer aussi le webhook à l'application",
        "exemple": "curl -X POST 'http://127.0.0.1:8001/_dev/issues/12' -H 'Content-Type: application/json' "
        '-d \'{"labels": ["En cours", "gameplay"], "assignees": ["louis.landanger"], "par": "louis.landanger"}\'',
    }


@app.post("/_dev/issues/{iid}")
def dev_update_issue(iid: int, patch: IssuePatch, webhook: bool = False) -> dict[str, Any]:
    current = state.issues.get(iid)
    if current is None:
        raise HTTPException(status_code=404, detail=f"L'issue #{iid} n'existe pas")
    unknown = [u for u in [patch.par, *(patch.assignees or [])] if u not in USERS]
    if unknown:
        raise HTTPException(status_code=400, detail=f"Utilisateur inconnu : {', '.join(unknown)}")

    action = "update"
    if patch.title is not None:
        current["title"] = patch.title
    if patch.labels is not None:
        current["labels"] = patch.labels
    if patch.assignees is not None:
        people = [state.user(u) for u in patch.assignees]
        current["assignees"], current["assignee"] = people, (people[0] if people else None)
    if patch.state in ("opened", "closed") and patch.state != current["state"]:
        closing = patch.state == "closed"
        action = "close" if closing else "reopen"
        current["state"] = patch.state
        current["closed_at"] = now_iso() if closing else None
        state.add_event(
            "closed" if closing else "reopened",
            "Issue",
            patch.par,
            target_iid=iid,
            target_title=current["title"],
        )
    current["updated_at"] = now_iso()
    return {"issue": current, "webhook": _issue_webhook(iid, action) if webhook else "non envoyé"}


@app.post("/_dev/issues")
def dev_create_issue(body: IssueCreate, webhook: bool = False) -> dict[str, Any]:
    if body.par not in USERS:
        raise HTTPException(status_code=400, detail=f"Utilisateur inconnu : {body.par}")
    created = new_issue(body.title, body.labels, body.par)
    iid = created["iid"]
    return {"issue": created, "webhook": _issue_webhook(iid, "open") if webhook else "non envoyé"}


@app.post("/_dev/merge_requests/{iid}/approve")
def dev_approve(iid: int, par: str = "louis.landanger", webhook: bool = False) -> dict[str, Any]:
    current = state.merge_requests.get(iid)
    if current is None or par not in USERS:
        raise HTTPException(status_code=404, detail="Merge request ou utilisateur inconnu")
    if par not in state.approvals.setdefault(iid, []):
        state.approvals[iid].append(par)
    current["updated_at"] = now_iso()
    state.add_event("approved", "MergeRequest", par, target_iid=iid, target_title=current["title"])
    sent = "non envoyé"
    if webhook:
        payload = {
            "object_kind": "merge_request",
            "project": {"id": PROJECT_ID, "path_with_namespace": PROJECT_PATH},
            "object_attributes": {"iid": iid, "action": "approved"},
        }
        sent = _send_webhook("Merge Request Hook", payload)
    return {"approved_by": state.approvals[iid], "webhook": sent}


@app.post("/_dev/token")
def dev_token(scopes: str | None = None, role: int | None = None) -> dict[str, Any]:
    if scopes is not None:
        state.token_scopes = name_list(scopes)
    if role is not None:
        state.token_role = role
        state.project["permissions"]["project_access"]["access_level"] = role
    return {
        "scopes": state.token_scopes,
        "écriture": "api" in state.token_scopes,
        "rôle": state.token_role,
        "dépôt": state.token_role >= 30,
        "note": "l'application relit les droits du token à sa prochaine relecture complète",
    }


@app.post("/_dev/merge_requests/{iid}/merge")
def dev_merge(iid: int, par: str = "louis.landanger", webhook: bool = False) -> dict[str, Any]:
    """Fusionne une merge request : les fichiers de sa branche arrivent sur la branche principale."""
    current = state.merge_requests.get(iid)
    if current is None or current["state"] != "opened":
        raise HTTPException(status_code=404, detail="Merge request ouverte introuvable")
    main = state.project["default_branch"]
    changed = []
    for path, content in (state.branches.pop(current["source_branch"], None) or {}).items():
        if state.files.get(path) != content:
            state.files[path] = content
            state.file_commits[(main, path)] = uuid.uuid4().hex + uuid.uuid4().hex[:8]
            changed.append(path)
    current["state"], current["updated_at"] = "merged", now_iso()
    state.add_event("accepted", "MergeRequest", par, target_iid=iid, target_title=current["title"])
    sent = "non envoyé"
    if webhook:
        sent = f"{_merge_request_webhook(iid, 'merge')} puis {_push_webhook()}"
    return {"fusionnée": iid, "fichiers": changed, "webhook": sent}


@app.post("/_dev/labels/supprimer")
def dev_delete_labels(noms: str = "Idée,À faire,En cours") -> dict[str, Any]:
    names = set(name_list(noms))
    removed = [label["name"] for label in state.labels if label["name"] in names]
    state.labels = [label for label in state.labels if label["name"] not in names]
    touched = []
    for current in state.issues.values():
        kept = [label for label in current["labels"] if label not in names]
        if kept != current["labels"]:
            current["labels"], current["updated_at"] = kept, now_iso()
            touched.append(current["iid"])
    return {"labels_supprimés": removed, "issues_modifiées": touched}


def _push_webhook() -> str:
    payload = {
        "object_kind": "push",
        "event_name": "push",
        "ref": "refs/heads/main",
        "project": {"id": PROJECT_ID, "path_with_namespace": PROJECT_PATH},
    }
    return _send_webhook("Push Hook", payload)


@app.post("/_dev/registre/retirer")
def dev_remove_ai_log(webhook: bool = False) -> dict[str, Any]:
    removed = state.files.pop(AI_LOG_PATH, None) is not None
    result: dict[str, Any] = {"fichier": AI_LOG_PATH, "retiré": removed}
    if webhook:
        result["webhook"] = _push_webhook()
    return result


@app.post("/_dev/registre/remettre")
def dev_restore_ai_log(webhook: bool = False) -> dict[str, Any]:
    state.files[AI_LOG_PATH] = build_ai_log(state.now)
    result: dict[str, Any] = {"fichier": AI_LOG_PATH, "remis": True}
    if webhook:
        result["webhook"] = _push_webhook()
    return result


@app.post("/_dev/reset")
def dev_reset() -> dict[str, str]:
    global state
    state = build_state(BASE_URL)
    return {"status": "données d'exemple remises à neuf"}
