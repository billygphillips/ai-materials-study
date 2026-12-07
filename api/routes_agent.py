"""Agent routes: declared scripted bots (and, later, LLM agents) take part through their own door.

Why a separate route: a declared agent must never pass as a person. Starting a session here
needs the agent token (`X-Agent-Token`), and the session is stored as `bot`, whatever the
study's mode. The participant route can never create one. Everything after the start is the
participant code: the same engine, server-side scoring, response times, quality flags and
public state (so an agent never receives an answer key either); this module only checks the
token and that the session really is an agent session.

The agent token is `AGENT_TOKEN`, a different value from `RESEARCHER_TOKEN` and from any
session token. It is compared in constant time and never logged. If it is not set, every agent
route refuses everyone (fail closed). A refused call says only that a token is needed.

To follow a session an agent sends its session token (`Authorization: Bearer`, from the start
response) as well as the agent token; a human session's token is refused here (403), so the
agent door cannot be used to drive a person's session.
"""

from __future__ import annotations

import secrets
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import APIKeyHeader

from api.clientip import client_ip
from api.models import StudySession
from api.routes_participant import (
    _ERRORS,
    AdvanceRequest,
    AnySessionRow,
    DbSession,
    ErrorBody,
    SessionResponse,
    StartRequest,
    StartResponse,
    advance_row,
    create_participant_session,
    load_state,
    loaded_study,
)
from engine.state import public_state

router = APIRouter(prefix="/api/agent", tags=["agent"])
agent_header = APIKeyHeader(
    name="X-Agent-Token",
    auto_error=False,
    description="The agent token (AGENT_TOKEN). Separate from the researcher token.",
)

# Drafted text, listed on tracking issue #69.
UNAUTHORIZED = "An agent token is needed. Send it in the X-Agent-Token header."
NOT_AN_AGENT_SESSION = "this session does not belong to an agent"

AGENT_TYPE = "bot"  # what a scripted bot is stored as (LLM agents come with #70)


def require_agent(
    request: Request, supplied: Annotated[str | None, Depends(agent_header)] = None
) -> None:
    """401 unless the agent token matches. Always compares something (same cost either way)."""
    expected = request.app.state.settings.agent_token
    secret = expected.get_secret_value() if expected else ""
    ok = secrets.compare_digest((supplied or "").encode("utf-8"), secret.encode("utf-8"))
    if expected is None or not secret or not supplied or not ok:
        raise HTTPException(
            status_code=401, detail=UNAUTHORIZED, headers={"WWW-Authenticate": "X-Agent-Token"}
        )


def agent_session_row(row: AnySessionRow) -> StudySession:
    if row.participant_type not in ("bot", "llm_agent"):
        raise HTTPException(status_code=403, detail=NOT_AN_AGENT_SESSION)
    return row


AgentSession = Annotated[StudySession, Depends(agent_session_row)]
_AGENT_ERRORS = {
    **_ERRORS,
    401: {"model": ErrorBody, "description": "Missing or wrong agent token or session token."},
    403: {"model": ErrorBody, "description": "Not an agent session."},
}


@router.post(
    "/studies/{study_id}/sessions",
    dependencies=[Depends(require_agent)],
    response_model=StartResponse,
    status_code=201,
    responses={
        404: {"model": ErrorBody, "description": "Unknown study."},
        429: {"model": ErrorBody, "description": "Too many agent starts from this address."},
        **_AGENT_ERRORS,
    },
    summary="Start an agent session",
    description="Like the participant start, but needs the agent token and stores the session "
    "as `bot`. The same caps, assignment and engine apply. Agent ids may repeat.",
)
def start_agent_session(
    study_id: str, body: StartRequest, request: Request, response: Response, db: DbSession
) -> StartResponse:
    loaded = loaded_study(request, study_id)
    ip = client_ip(request)
    limit = request.app.state.settings.agent_starts_per_hour
    if not request.app.state.start_limiter.allow(f"agent|{study_id}|{ip}", limit):
        raise HTTPException(
            status_code=429, detail="too many agent session starts from this address"
        )
    return create_participant_session(request, response, db, loaded, body, AGENT_TYPE)


@router.get(
    "/session",
    dependencies=[Depends(require_agent)],
    response_model=SessionResponse,
    responses=_AGENT_ERRORS,
    summary="Resume an agent session",
)
def get_agent_session(row: AgentSession, response: Response) -> SessionResponse:
    response.headers["Cache-Control"] = "no-store"
    state = load_state(row)
    return SessionResponse(revision=state.revision, state=public_state(state))


@router.post(
    "/session/advance",
    dependencies=[Depends(require_agent)],
    response_model=SessionResponse,
    responses=_AGENT_ERRORS,
    summary="Submit the current step as an agent",
    description="The same as the participant advance, for an agent session only.",
)
def advance_agent_session(
    body: AdvanceRequest,
    request: Request,
    row: AgentSession,
    response: Response,
    db: DbSession,
) -> SessionResponse:
    return advance_row(request, row, body, response, db)
