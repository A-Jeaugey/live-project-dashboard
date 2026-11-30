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
    IdeaRequest,
    MoveRequest,
    SetupRequest,
    SetupResult,
    TakeRequest,
)
from app.web.auth import current_user

router = APIRouter(prefix="/api")

User = Annotated[dict[str, Any], Depends(current_user)]


def _actions(request: Request) -> Actions:
    return request.app.state.actions


@router.post("/issues/{iid}/take")
async def take(iid: int, request: Request, user: User, body: TakeRequest | None = None) -> ActionResult:
    force = body.force if body is not None else False
    return await _actions(request).take(iid, actor=str(user["username"]), force=force)


@router.post("/issues/{iid}/move")
async def move(iid: int, body: MoveRequest, request: Request, user: User) -> ActionResult:
    return await _actions(request).move(
        iid, body.column, actor=str(user["username"]), assignee=body.assignee, force=body.force
    )


@router.post("/ideas")
async def create_idea(body: IdeaRequest, request: Request, user: User) -> ActionResult:
    return await _actions(request).create_idea(body.text, actor=str(user["username"]), domain=body.domain)


@router.post("/setup")
async def setup(body: SetupRequest, request: Request, user: User) -> SetupResult:
    return await _actions(request).setup(
        labels=body.labels, milestones=body.milestones, actor=str(user["username"])
    )


def error_response(error: ActionError) -> JSONResponse:
    body = ActionErrorBody(detail=error.detail, code=error.code, assignees=error.assignees)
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
