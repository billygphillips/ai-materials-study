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

import re
import secrets
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import APIKeyHeader
from pydantic import BaseModel, ConfigDict, Field, field_validator

from api.clientip import client_ip
from api.models import StudySession
from api.routes_participant import (
    _ERRORS,
    AdvanceRequest,
    AgentStartResponse,
    AnySessionRow,
    DbSession,
    ErrorBody,
    SessionResponse,
    StartRequest,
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

AGENT_TYPE = "bot"  # what a scripted bot is stored as; a language model sends llm_agent

# Anything that looks like a secret is refused in the provenance: the route is one more place
# a key must never end up, even if a client sent one by mistake.
_SECRET_LOOKING = re.compile(r"(sk-|key=|token=|bearer\s|api[_-]?key)", re.IGNORECASE)


class AgentInfo(BaseModel):
    """Provenance of a language-model session. Descriptive only; the runner fills it."""

    model_config = ConfigDict(extra="forbid")

    provider: str = Field(max_length=40, description="anthropic, openai_compatible or fake.")
    model: str = Field(max_length=120, description="The model name as sent to the provider.")
    endpoint_host: str | None = Field(
        default=None, max_length=200, description="Host (and port) of the endpoint; no path."
    )
    temperature: float | None = Field(default=None, ge=0, le=2)
    max_tokens_per_call: int | None = Field(default=None, ge=1, le=100_000)
    prompt_version: str = Field(max_length=40, description="Version of the prompt wording.")
    context: Literal["session", "item"] | None = Field(
        default=None,
        description="session: one conversation per session, so the model sees earlier steps; "
        "item: each step is sent on its own.",
    )
    recorded: bool = Field(
        default=False, description="True when the answers were recorded earlier and imported."
    )
    label: str | None = Field(
        default=None, max_length=200, description="Free label, e.g. FAKE MODEL for test data."
    )

    @field_validator("provider", "model", "endpoint_host", "prompt_version", "label")
    @classmethod
    def _no_secrets(cls, value: str | None) -> str | None:
        if value is not None and _SECRET_LOOKING.search(value):
            raise ValueError("this looks like a secret; provenance never holds keys")
        return value


class AgentStartRequest(StartRequest):
    participant_type: Literal["bot", "llm_agent"] = Field(
        default="bot",
        description="bot (a scripted bot) or llm_agent (a language model; needs agent_info).",
    )
    agent_info: AgentInfo | None = Field(
        default=None, description="Provider, model and settings; for llm_agent sessions only."
    )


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
    response_model=AgentStartResponse,
    status_code=201,
    responses={
        404: {"model": ErrorBody, "description": "Unknown study."},
        429: {"model": ErrorBody, "description": "Too many agent starts from this address."},
        **_AGENT_ERRORS,
    },
    summary="Start an agent session",
    description="Like the participant start, but needs the agent token and stores the session "
    "as `bot`, or as `llm_agent` with its provenance. The same caps, assignment and engine "
    "apply. Agent ids may repeat.",
)
def start_agent_session(
    study_id: str, body: AgentStartRequest, request: Request, response: Response, db: DbSession
) -> AgentStartResponse:
    if (body.participant_type == "llm_agent") != (body.agent_info is not None):
        raise HTTPException(
            status_code=422, detail="agent_info goes with llm_agent sessions, and only with them"
        )
    loaded = loaded_study(request, study_id)
    ip = client_ip(request)
    limit = request.app.state.settings.agent_start_limit(loaded.config.mode)
    if not request.app.state.start_limiter.allow(f"agent|{study_id}|{ip}", limit):
        raise HTTPException(
            status_code=429, detail="too many agent session starts from this address"
        )
    info = body.agent_info.model_dump(mode="json") if body.agent_info else None
    return create_participant_session(
        request,
        response,
        db,
        loaded,
        StartRequest.model_validate(body.model_dump(include=set(StartRequest.model_fields))),
        body.participant_type,
        info,
        with_seed=True,
    )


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
