"""Routes des actions (phase 2). Toutes passent par `app.actions`, le seul chemin d'écriture."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.actions import ActionError, Actions
from app.core.models import ActionError as ActionErrorBody
from app.core.models import (
    ActionResult,
    AiLog,
    CommentRequest,
    EditRequest,
    IdeaRequest,
    IssueDetail,
    LeaveRequest,
    MoveRequest,
    RegistryRequest,
    SetupRequest,
    SetupResult,
    TaskRequest,
)
from app.core.planning import KEEP
from app.web.auth import current_user

router = APIRouter(prefix="/api")

User = Annotated[dict[str, Any], Depends(current_user)]


def _actions(request: Request) -> Actions:
    return request.app.state.actions


@router.post("/issues/{iid}/take")
async def take(iid: int, request: Request, user: User) -> ActionResult:
    return await _actions(request).take(iid, actor=str(user["username"]))


@router.post("/issues/{iid}/leave")
async def leave(iid: int, request: Request, user: User, body: LeaveRequest | None = None) -> ActionResult:
    person = body.assignee if body is not None else None
    return await _actions(request).leave(iid, actor=str(user["username"]), person=person)


@router.post("/issues/{iid}/move")
async def move(iid: int, body: MoveRequest, request: Request, user: User) -> ActionResult:
    return await _actions(request).move(iid, body.column, actor=str(user["username"]), assignee=body.assignee)


@router.post("/ideas")
async def create_idea(body: IdeaRequest, request: Request, user: User) -> ActionResult:
    return await _actions(request).create_idea(body.text, actor=str(user["username"]), domain=body.domain)


@router.post("/tasks")
async def create_task(body: TaskRequest, request: Request, user: User) -> ActionResult:
    return await _actions(request).create_task(
        body.text,
        actor=str(user["username"]),
        domain=body.domain,
        column=body.column,
        deadline=body.deadline,
        done_when=body.done_when,
    )


@router.post("/issues/{iid}/comments")
async def comment(iid: int, body: CommentRequest, request: Request, user: User) -> IssueDetail:
    return await _actions(request).comment(iid, body.text, actor=str(user["username"]))


@router.post("/issues/{iid}/edit")
async def edit(iid: int, body: EditRequest, request: Request, user: User) -> ActionResult:
    # Un champ absent du corps n'est pas modifié ; un champ à null est retiré.
    sent = body.model_fields_set
    return await _actions(request).edit(
        iid,
        actor=str(user["username"]),
        domain=body.domain if "domain" in sent else KEEP,
        deadline=body.deadline if "deadline" in sent else KEEP,
    )


@router.post("/ai-log/complete")
async def complete_registry(body: RegistryRequest, request: Request, user: User) -> AiLog:
    return await _actions(request).complete_registry(
        line=body.line, expected=body.expected, text=body.text, actor=str(user["username"])
    )


@router.post("/setup")
async def setup(body: SetupRequest, request: Request, user: User) -> SetupResult:
    return await _actions(request).setup(
        labels=body.labels, milestones=body.milestones, actor=str(user["username"])
    )


def error_response(error: ActionError) -> JSONResponse:
    body = ActionErrorBody(detail=error.detail, code=error.code)
    return JSONResponse(body.model_dump(exclude_none=True), status_code=error.status)


async def action_error_handler(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, ActionError)
    return error_response(exc)


async def validation_error_handler(request: Request, exc: Exception) -> JSONResponse:
    """Corps d'action mal formé : 400 au format du contrat. Ailleurs, la réponse habituelle de FastAPI."""
    assert isinstance(exc, RequestValidationError)
    if request.method == "POST" and request.url.path.startswith("/api/"):
        return error_response(ActionError("invalid", "Requête invalide : corps ou paramètres incorrects."))
    from fastapi.exception_handlers import request_validation_exception_handler

    return await request_validation_exception_handler(request, exc)
