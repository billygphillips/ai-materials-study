"""Participant routes: start a session, resume it, advance it one step.

A participant starts a session with an id and gets back a secret token, shown once. After
that every request carries the token in the `Authorization: Bearer <token>` header; the token
is how we know which session the request is about. All scoring and rules live in the engine;
these routes load the stored state, call the engine, save, and return the engine's *public*
state (which never contains answer keys).

Error bodies are always `{"detail": "<message>"}` and never contain session state or answer
keys; the messages come from our own checks and the engine's error messages.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field, StrictInt, field_validator
from sqlalchemy.orm import Session

from api import repository as repo
from api.clientip import client_ip
from api.completion import CompletionInfo, completion_info
from api.errors import CodedHTTPException
from api.models import Study, StudySession
from api.studies import LoadedStudy
from engine.assign import AssignmentError, assign
from engine.state import (
    PayloadError,
    PublicState,
    SessionClosedError,
    SessionState,
    StaleRevisionError,
    StartError,
    StateError,
    advance,
    make_state,
    public_state,
)
from engine.step_text import explain_decisions, explain_decisions_by_kind, explain_purpose

router = APIRouter(prefix="/api", tags=["participant"])
bearer = HTTPBearer(auto_error=False, description="The session token returned by the start route.")

# Participant types that belong to the agent routes. Drafted text, listed on tracking issue #69.
AGENT_TYPES = ("bot", "llm_agent")
AGENT_SESSION_ON_PARTICIPANT_ROUTE = "this session belongs to an agent: use the agent route"

STUDY_KEY_PARAM = "study_key"  # the fixed third link parameter
MAX_ID_CHARS = 200  # the width of the database columns
MAX_TOKEN_CHARS = 200  # real tokens are 43 characters; longer is junk, refused early


# Request and response shapes ---------------------------------------------------------


NOT_ALLOWED = "this study is not open to this participant id"


def _clean_id(value: str) -> str:
    """Trim, then require 1 to 200 printable characters (no control characters or newlines)."""
    value = value.strip()
    if not value:
        raise ValueError("must not be empty")
    if len(value) > MAX_ID_CHARS:
        raise ValueError(f"must be at most {MAX_ID_CHARS} characters")
    if not value.isprintable():
        raise ValueError("must contain only printable characters")
    return value


class StartRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    participant_id: str = Field(description="The participant's id, from the study link.")
    experiment_id: str = Field(description="The experiment id, from the study link.")
    study_key: str | None = Field(
        default=None,
        description="Optional key from the study link. Stored with the session and exported; "
        "it is part of the link the participant sees, not a secret.",
    )
    chosen_condition: str | None = Field(
        default=None,
        description="Demo mode only (between designs): the condition the visitor picked. "
        "Refused in live mode.",
    )

    @field_validator("participant_id", "experiment_id")
    @classmethod
    def _ids(cls, value: str) -> str:
        return _clean_id(value)

    @field_validator("study_key")
    @classmethod
    def _key(cls, value: str | None) -> str | None:
        return None if value is None else _clean_id(value)


class AdvanceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    revision: StrictInt = Field(description="The revision of the state the client is answering.")
    payload: Any = Field(
        description="The answer for the current step (an empty object {} for steps without "
        "input). Its shape depends on the step kind."
    )


class SessionResponse(BaseModel):
    revision: int = Field(description="Send this back with the next advance request.")
    state: PublicState = Field(description="What the client shows now. No answer keys.")
    completion: CompletionInfo | None = Field(
        default=None,
        description="Only once the session is complete: the completion code, and the redirect "
        "URL when the study redirects. Never for a screened-out session.",
    )


class StartResponse(SessionResponse):
    token: str = Field(
        description="The session token. Shown only once: keep it to resume the session."
    )


class AgentStartResponse(StartResponse):
    seed: int = Field(
        description="The session's selection seed, for the runner's record of the run (agent "
        "route only). It fixes which items and aids the session shows, not the answers."
    )


class EntryInfo(BaseModel):
    """What a study link must carry, so the page can read it from the address bar."""

    participant_param: str = Field(description="URL parameter with the participant id.")
    experiment_param: str = Field(description="URL parameter with the experiment id.")
    study_key_param: str = Field(description="URL parameter with the optional study key.")


class ExplainRecord(BaseModel):
    """One recorded response, as explain mode shows it. Never the answer key or the score."""

    step_kind: str
    step: Literal["attention"] | None = Field(
        default=None,
        description='"attention" once the attention item has been answered. Explain mode is a '
        "demo-only view of how a study works, so it names the check after the fact; it never "
        "appears before the item is answered or outside this route.",
    )
    task_type: str | None
    aided: bool | None
    aid_source: str | None = Field(
        default=None,
        description="Where the aid came from, in a study without aid arms. Always null in a "
        "study with arms: the source would tell a participant which arm they are in.",
    )
    response_ms: int | None


class ExplainResponse(BaseModel):
    step_kind: str = Field(description="The step the participant is on.")
    purpose: str = Field(description="What this step is for, in plain words.")
    decisions: list[str] = Field(
        description="The design decisions this step reflects, from the study's config, in plain "
        "words. Never about answers, and the same for every item of a kind of step."
    )
    decisions_by_kind: dict[str, list[str]] = Field(
        description="The same lists for every kind of step, so the panel can describe a screen "
        "the server has already moved past (the practice-feedback screen)."
    )
    arms_hidden: bool = Field(
        description="True in a study with aid arms: the arm and the source of each answered "
        "response are recorded but left out of `recorded`, so they cannot tell the participant "
        "which arm they are in."
    )
    recorded: list[ExplainRecord] = Field(description="What has been recorded so far.")


class ErrorBody(BaseModel):
    detail: str
    code: str | None = Field(
        default=None,
        description="A stable machine-readable code, present only for errors a client acts on "
        "(`session_from_older_version`). The wording of `detail` may change; the code does not.",
    )


# Stable error codes (the web client's OLDER_VERSION_CODE must match).
OLDER_VERSION_CODE = "session_from_older_version"


_ERRORS = {
    401: {"model": ErrorBody, "description": "Missing or unknown session token."},
    409: {"model": ErrorBody, "description": "Conflict: see the message."},
    413: {"model": ErrorBody, "description": "Request body too large."},
    422: {
        "model": ErrorBody,
        "description": "The request or the payload is not valid. Our own checks (bad payload, "
        'unknown condition) return {"detail": "<message>"}; FastAPI\'s request validation '
        '(wrong shape or type) returns {"detail": [{"loc": [...], "msg": "...", "type": '
        '"..."}]}, a list.',
    },
}


# Dependencies ------------------------------------------------------------------------


def get_db(request: Request) -> Iterator[Session]:
    """One database session per request. Handlers commit; any error rolls everything back."""
    with Session(request.app.state.engine) as db:
        try:
            yield db
        except BaseException:
            db.rollback()
            raise


DbSession = Annotated[Session, Depends(get_db)]


def get_any_session_row(
    db: DbSession,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> StudySession:
    """The session for the bearer token, of any type, or 401. (Never logs or echoes it.)"""
    token = credentials.credentials if credentials else ""
    row = repo.load_session_by_token(db, token) if 0 < len(token) <= MAX_TOKEN_CHARS else None
    if row is None:
        raise HTTPException(
            status_code=401,
            detail="missing or invalid session token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return row


AnySessionRow = Annotated[StudySession, Depends(get_any_session_row)]


def get_session_row(row: AnySessionRow) -> StudySession:
    """The session for the participant routes: not an agent's (403), the mirror of the agent
    routes refusing a person's session. A declared agent only plays through its own door."""
    if row.participant_type in AGENT_TYPES:
        raise HTTPException(status_code=403, detail=AGENT_SESSION_ON_PARTICIPANT_ROUTE)
    return row


SessionRow = Annotated[StudySession, Depends(get_session_row)]


# Routes ------------------------------------------------------------------------------


@router.post(
    "/studies/{study_id}/sessions",
    response_model=StartResponse,
    status_code=201,
    responses={
        403: {
            "model": ErrorBody,
            "description": "Choosing a condition is not allowed in live mode, or the "
            "participant id is not on the study's allowlist.",
        },
        404: {"model": ErrorBody, "description": "Unknown study."},
        429: {"model": ErrorBody, "description": "Too many starts from this address."},
        **_ERRORS,
    },
    summary="Start a session",
    description="Checks the caps and the per-IP start rate limit, assigns a counterbalancing "
    "cell, stores the session and returns the token (once) with the first public state. A "
    "second start with the same participant_id is refused (409).",
)
def start_session(
    study_id: str, body: StartRequest, request: Request, response: Response, db: DbSession
) -> StartResponse:
    app = request.app
    loaded = loaded_study(request, study_id)
    ip = client_ip(request)
    if not app.state.start_limiter.allow(
        f"{study_id}|{ip}", loaded.config.caps.starts_per_ip_per_hour
    ):
        raise HTTPException(
            status_code=429, detail="too many session starts from this address; try again later"
        )
    # After the rate limit, so guessing ids is limited too. The same neutral answer for every
    # id that is not listed: no hint about the list, its size or near misses.
    if loaded.allowed_ids is not None and body.participant_id not in loaded.allowed_ids:
        raise HTTPException(status_code=403, detail=NOT_ALLOWED)
    participant_type = "human_demo" if loaded.config.mode == "demo" else "human"
    return create_participant_session(request, response, db, loaded, body, participant_type)


@router.get(
    "/studies/{study_id}/entry",
    response_model=EntryInfo,
    responses={404: {"model": ErrorBody, "description": "Unknown study."}},
    summary="Names of the study link's parameters",
    description="Public. Tells the page which URL parameters carry the participant id, the "
    "experiment id and the study key (from the study's `participants` config).",
)
def get_entry(study_id: str, request: Request) -> EntryInfo:
    participants = loaded_study(request, study_id).config.participants
    return EntryInfo(
        participant_param=participants.id_param,
        experiment_param=participants.experiment_param,
        study_key_param=STUDY_KEY_PARAM,
    )


def loaded_study(request: Request, study_id: str) -> LoadedStudy:
    """The loaded study, or a 404. Shared with the agent routes."""
    loaded: LoadedStudy | None = request.app.state.studies.get(study_id)
    if loaded is None:
        raise HTTPException(status_code=404, detail="unknown study")
    return loaded


def now_utc(request: Request) -> datetime:
    """The current time from the app's clock (the real clock unless a caller replaced it).

    Scoring times answers with this, so scripted bots in tests and in the demo dataset builder
    can give a virtual clock and take "14 seconds" per item without waiting.
    """
    return request.app.state.clock()


def create_participant_session(
    request: Request,
    response: Response,
    db: Session,
    loaded: LoadedStudy,
    body: StartRequest,
    participant_type: str,
    agent_info: dict | None = None,
    with_seed: bool = False,
) -> StartResponse:
    """Everything a start does after the caller has checked who may start and at what rate:
    the caps, assignment, the frozen state, storage and the token. One code path for people
    (this module) and declared agents (`routes_agent`), so both go through the same engine."""
    app = request.app
    config = loaded.config

    # Defence in depth beside `assign`, which also refuses it.
    if body.chosen_condition is not None and config.mode != "demo":
        raise HTTPException(
            status_code=403, detail="choosing a condition is only allowed in demo mode"
        )

    now = now_utc(request)
    study = db.get(Study, loaded.study_pk)
    assert study is not None  # registered at startup
    # Short transaction: allocate (takes the counter row lock, held until commit), check the
    # cap, build and store the session, commit.
    counter = repo.allocate_counter(db, study)
    # Caps are decided by counting sessions of the study, never by the counter.
    taken = repo.count_sessions(db, loaded.config.study_id, exclude_shared=config.mode == "demo")
    if taken >= config.caps.max_sessions:
        raise HTTPException(status_code=409, detail="the study is full: no more sessions allowed")
    try:
        assignment = assign(
            loaded.cells, counter, config=config, chosen_condition=body.chosen_condition
        )
    except AssignmentError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if assignment.demo_chosen and config.mode != "demo":
        raise HTTPException(
            status_code=403, detail="a chosen condition is not allowed in live mode"
        )
    try:
        state = make_state(
            config,
            assignment.cell,
            app.state.session_seed(),
            root=app.state.settings.study_root,
            now=now,
            demo_chosen=assignment.demo_chosen,
            materials=loaded.materials,
        )
    except StartError as exc:  # the launch guard, among others
        raise HTTPException(status_code=409, detail=f"cannot start this study: {exc}") from exc
    commit = app.state.settings.git_commit
    try:
        row, token = repo.create_session(
            db,
            study,
            state,
            participant_id=body.participant_id,
            experiment_id=body.experiment_id,
            study_key=body.study_key,
            participant_type=participant_type,
            now=now,
            git_commit=None if commit == "unknown" else commit,
            agent_info=agent_info,
        )
    except repo.DuplicateParticipantError as exc:
        raise HTTPException(
            status_code=409, detail="this participant id already has a session in this study"
        ) from exc
    db.commit()
    response.headers["Cache-Control"] = "no-store"
    fields: dict[str, Any] = {
        "token": token,
        "revision": state.revision,
        "state": public_state(state),
        "completion": completion_info(
            row, config.participants.completion, state.status, _secret(request)
        ),
    }
    if with_seed:
        return AgentStartResponse(**fields, seed=state.seed)
    return StartResponse(**fields)


def load_state(row: StudySession) -> SessionState:
    """The stored state, or a 409 for a session an older version froze and cannot be read."""
    try:
        return repo.session_state(row)
    except repo.LegacySessionError:
        raise CodedHTTPException(
            status_code=409,
            detail="this session was created by an older version; please start a new session",
            code=OLDER_VERSION_CODE,
        ) from None


@router.get(
    "/session",
    response_model=SessionResponse,
    responses=_ERRORS,
    summary="Resume a session",
    description="Returns the current public state for the bearer token (use after a reload).",
)
def get_session(request: Request, row: SessionRow, response: Response) -> SessionResponse:
    response.headers["Cache-Control"] = "no-store"
    state = load_state(row)
    return _session_response(request, row, state)


def _secret(request: Request) -> str:
    """The completion secret ("" when unset, which only a demo copy may do)."""
    secret = request.app.state.settings.completion_secret
    return secret.get_secret_value() if secret else ""


def _session_response(request: Request, row: StudySession, state: SessionState) -> SessionResponse:
    return SessionResponse(
        revision=state.revision,
        state=public_state(state),
        completion=completion_info(
            row, state.config.participants.completion, state.status, _secret(request)
        ),
    )


@router.get(
    "/session/explain",
    response_model=ExplainResponse,
    responses={
        403: {"model": ErrorBody, "description": "Explain mode is off (always in live mode)."},
        **_ERRORS,
    },
    summary="Explain mode data for the current step",
    description="Demo mode only, and only when the study has explain_mode on: what the current "
    "step is for and what has been recorded so far (no answer keys, no scores). In live mode "
    "this is always 403, whatever the stored state says.",
)
def get_explain(row: SessionRow, response: Response) -> ExplainResponse:
    response.headers["Cache-Control"] = "no-store"
    state = load_state(row)
    # The engine already forces explain_mode off in live mode; the mode check is a second lock
    # in case a state ever says otherwise.
    if state.config.mode != "demo" or not state.config.explain_mode:
        raise HTTPException(status_code=403, detail="explain mode is not available in this study")
    return ExplainResponse(
        step_kind=state.current_step.kind,
        purpose=explain_purpose(state.current_step.kind),
        decisions=explain_decisions(state.config, state.current_step.kind, state.demo_chosen),
        decisions_by_kind=explain_decisions_by_kind(state.config, state.demo_chosen),
        arms_hidden=state.config.arms is not None,
        recorded=[
            ExplainRecord(
                step_kind=r.step_kind,
                step="attention" if r.is_attention else None,
                task_type=r.task_type,
                aided=r.aided,
                # With aid arms the source would reveal the arm: leave it out.
                aid_source=None if state.config.arms is not None else r.aid_source,
                response_ms=r.response_ms,
            )
            for r in state.responses
        ],
    )


@router.post(
    "/session/advance",
    response_model=SessionResponse,
    responses=_ERRORS,
    summary="Submit the current step",
    description="Applies the answer for the current step and returns the next public state. "
    "A stale revision, or a closed session, is 409; a payload that does not fit the step is "
    "422. Repeating the submit that was just applied (same revision and payload) returns "
    "the same state again with 200.",
)
def advance_session(
    body: AdvanceRequest, request: Request, row: SessionRow, response: Response, db: DbSession
) -> SessionResponse:
    return advance_row(request, row, body, response, db)


def advance_row(
    request: Request, row: StudySession, body: AdvanceRequest, response: Response, db: Session
) -> SessionResponse:
    """Apply one answer to a stored session and save it. Shared with the agent routes."""
    response.headers["Cache-Control"] = "no-store"
    old = load_state(row)
    new = _advance_or_http_error(old, body, now_utc(request))
    if new is not old:  # a retried submit returns the old state unchanged: nothing to save
        try:
            repo.save_advanced_session(db, row.id, new, expected_revision=old.revision)
            db.commit()
        except repo.StaleRevisionSaveError:
            # Someone saved between our load and our save (a double click, two tabs).
            db.rollback()
            fresh = load_state(_reload(db, row.id))
            if _advance_or_http_error(fresh, body, now_utc(request)) is not fresh:
                raise HTTPException(
                    status_code=409, detail="the session changed; reload and try again"
                ) from None
            new = fresh  # the other request applied this very submit: this is a retry
    return _session_response(request, row, new)


def _reload(db: Session, session_id: str) -> StudySession:
    row = db.get(StudySession, session_id, populate_existing=True)
    assert row is not None
    return row


def _advance_or_http_error(
    state: SessionState, body: AdvanceRequest, now: datetime
) -> SessionState:
    try:
        return advance(state, body.payload, revision=body.revision, now=now)
    except (StaleRevisionError, SessionClosedError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except (PayloadError, StateError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
