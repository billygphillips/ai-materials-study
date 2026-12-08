"""Participant API over HTTP (TestClient + SQLite built by the real migrations)."""

import json
import logging
import re
from pathlib import Path
from typing import Any

import pytest
import yaml
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from api import repository as repo
from api import routes_participant
from api.db import make_engine
from api.main import create_app
from api.models import ResponseRow, StudySession
from api.ratelimit import SlidingWindowLimiter
from api.settings import Settings
from api.studies import StudyLoadError
from engine.assign import assign
from engine.config import Caps, load_config
from engine.provenance import provenance
from engine.state import advance, make_state
from engine.validate import validate_study
from tests.session_builders import ROOT, T0, load

DEMOS = ["strategy_demo", "hints_demo"]
CONFIGS = "config/strategy_demo.yaml,config/hints_demo.yaml"
START = {"participant_id": "p1", "experiment_id": "e1"}


class Api:
    """The app, its settings and a database URL, for tests that need more than a client."""

    def __init__(self, url: str, **overrides: Any) -> None:
        self.url = url
        self.settings = Settings(
            _env_file=None,
            database_url=url,
            **({"study_configs": CONFIGS, "study_root": str(ROOT)} | overrides),
        )
        self.app = create_app(self.settings)
        self.client = TestClient(self.app)

    def db(self) -> Session:
        return Session(self.app.state.engine)

    def start(self, study: str = "strategy_demo", **body: Any) -> Any:
        return self.client.post(f"/api/studies/{study}/sessions", json={**START, **body})


def build_api(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, **overrides: Any) -> Api:
    url = f"sqlite:///{tmp_path / 'api.db'}"
    monkeypatch.setenv("DATABASE_URL", url)
    command.upgrade(Config(str(ROOT / "alembic.ini")), "head")
    return Api(url, **overrides)


@pytest.fixture
def api(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Api:
    return build_api(tmp_path, monkeypatch, GIT_COMMIT="abc123")


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


# Answer keys ----------------------------------------------------------------------------

# Keys that must never appear in any response. `correct_option` is allowed in exactly two
# places: practice feedback (feedback is the point of practice) and the worked example.
FORBIDDEN_KEYS = {"answer", "answers", "answer_key", "correct_answer", "is_correct", "correct"}
ALLOWED_PARENTS_OF_CORRECT_OPTION = {"practice_feedback", "worked_example"}


def check_no_answer_keys(node: Any, parent: str = "") -> None:
    if isinstance(node, dict):
        for key, value in node.items():
            assert key not in FORBIDDEN_KEYS, f"answer key {key!r} in a response"
            if key == "correct_option":
                assert parent in ALLOWED_PARENTS_OF_CORRECT_OPTION
            check_no_answer_keys(value, key)
    elif isinstance(node, list):
        for value in node:
            check_no_answer_keys(value, parent)


def check_response(response: Any, token: str | None = None) -> None:
    """Every body: no answer keys; errors are only {"detail": ...}; no state; no token echo."""
    body = response.json()
    check_no_answer_keys(body)
    if response.status_code >= 400:
        assert set(body) == {"detail"}
    text = response.text
    assert '"steps"' not in text and '"responses"' not in text
    if token is not None and "token" not in body:
        assert token not in text


# Walking a session ---------------------------------------------------------------------


def payload_for(public: dict, config) -> dict:
    kind = public["kind"]
    if kind in ("practice", "item"):
        return {"option": public["item"]["options"][0]["id"]}
    if kind == "consent":
        return {"consent": True}
    if kind == "comprehension":
        return {"answers": {q.id: q.answer for q in config.flow.comprehension_check.questions}}
    if kind in ("recall", "final"):
        return {"text": "some words"}
    return {}


def walk(
    api: Api, study: str, token: str, state: dict, revision: int, *, resume_after: int = 12
) -> tuple[int, list[str]]:
    """Advance to the end over HTTP, resuming once in the middle. Returns steps and kinds."""
    config = api.app.state.studies[study].config
    kinds = [state["kind"]]
    steps = 0
    while state["status"] == "in_progress":
        response = api.client.post(
            "/api/session/advance",
            headers=auth(token),
            json={"revision": revision, "payload": payload_for(state, config)},
        )
        assert response.status_code == 200, response.text
        check_response(response, token)
        state, revision = response.json()["state"], response.json()["revision"]
        kinds.append(state["kind"])
        steps += 1
        if steps == resume_after:  # a "page reload": resume must show the same state
            resumed = api.client.get("/api/session", headers=auth(token))
            assert resumed.status_code == 200
            check_response(resumed, token)
            assert resumed.json() == {"revision": revision, "state": state, "completion": None}
    return steps, kinds


@pytest.mark.parametrize("study", DEMOS)
def test_full_walk_to_complete_with_resume(api: Api, study: str) -> None:
    started = api.start(study)
    assert started.status_code == 201
    check_response(started)
    body = started.json()
    assert body["revision"] == 0 and body["state"]["revision"] == 0
    assert body["state"]["mode"] == "demo" and body["state"]["is_demo"] is True
    assert started.headers["cache-control"] == "no-store"
    steps, kinds = walk(api, study, body["token"], body["state"], body["revision"])
    assert kinds[-1] == "complete" and "item" in kinds and "practice" in kinds

    with api.db() as db:
        row = db.scalars(select(StudySession)).one()
        assert row.status == "complete" and row.ended_at is not None
        assert row.participant_type == "human_demo"
        assert row.revision == steps
        assert db.scalars(select(ResponseRow)).all()  # responses stored
        # the token itself is never stored
        assert body["token"] not in json.dumps([row.token_hash, row.state])
        assert row.git_commit == "abc123"
        state = repo.session_state(row)
        assert provenance(state, row.git_commit).git_commit == "abc123"


def test_item_steps_expose_only_prompt_and_options(api: Api) -> None:
    body = api.start().json()
    state, revision, token = body["state"], body["revision"], body["token"]
    config = api.app.state.studies["strategy_demo"].config
    seen = False
    while state["status"] == "in_progress":
        if state["kind"] == "item":
            seen = True
            assert set(state["item"]) == {"prompt", "options", "aid_text", "aid_label"}
            assert all(set(o) == {"id", "text"} for o in state["item"]["options"])
        r = api.client.post(
            "/api/session/advance",
            headers=auth(token),
            json={"revision": revision, "payload": payload_for(state, config)},
        )
        state, revision = r.json()["state"], r.json()["revision"]
    assert seen


# Start ---------------------------------------------------------------------------------


def test_duplicate_participant_is_refused_after_trimming(api: Api) -> None:
    assert api.start().status_code == 201
    again = api.start(participant_id="  p1 ")
    assert again.status_code == 409
    check_response(again)
    assert "already has a session" in again.json()["detail"]
    with api.db() as db:
        assert len(db.scalars(select(StudySession)).all()) == 1
    # the failed start rolled its counter back, so the next session is fine
    assert api.start(participant_id="p2").status_code == 201


@pytest.mark.parametrize("bad", ["", "   ", "x" * 201, "a\nb", "tab\there", "bell\x07"], ids=repr)
def test_participant_id_is_validated(api: Api, bad: str) -> None:
    response = api.start(participant_id=bad)
    assert response.status_code == 422
    assert not api.db().scalars(select(StudySession)).all()


def test_participant_id_is_trimmed_before_storing(api: Api) -> None:
    assert api.start(participant_id="  abc  ", experiment_id=" ex ").status_code == 201
    with api.db() as db:
        row = db.scalars(select(StudySession)).one()
        assert (row.participant_id, row.experiment_id) == ("abc", "ex")


def test_unknown_study_and_unknown_fields(api: Api) -> None:
    assert api.start("nope").status_code == 404
    assert api.start(surprise=1).status_code == 422


def test_cells_rotate_with_the_counter(api: Api) -> None:
    for i in range(3):
        assert api.start(participant_id=f"q{i}").status_code == 201
    with api.db() as db:
        rows = db.scalars(select(StudySession).order_by(StudySession.created_at)).all()
        cells = [r.cell_id for r in rows]
    study = api.app.state.studies["strategy_demo"]
    assert cells == [c.id for c in study.cells[:3]]


def test_demo_condition_choice_works_in_demo_and_marks_session(api: Api) -> None:
    response = api.start("hints_demo", chosen_condition="no_hint")
    assert response.status_code == 201
    with api.db() as db:
        row = db.scalars(select(StudySession)).one()
        assert row.demo_chosen is True
        cells = api.app.state.studies["hints_demo"].cells
        assert next(c for c in cells if c.id == row.cell_id).condition == "no_hint"


def test_unknown_condition_is_422(api: Api) -> None:
    assert api.start("hints_demo", chosen_condition="nope").status_code == 422


def test_live_mode_refuses_a_chosen_condition(api: Api) -> None:
    study = api.app.state.studies["hints_demo"]
    api.app.state.studies["hints_demo"] = type(study)(
        study.config.model_copy(update={"mode": "live"}), study.cells, study.study_pk
    )
    response = api.start("hints_demo", chosen_condition="hint")
    assert response.status_code == 403
    check_response(response)
    assert not api.db().scalars(select(StudySession)).all()


def test_start_refused_by_launch_guard_when_live_with_fake_materials(api: Api) -> None:
    study = api.app.state.studies["strategy_demo"]
    api.app.state.studies["strategy_demo"] = type(study)(
        study.config.model_copy(update={"mode": "live"}), study.cells, study.study_pk
    )
    response = api.start()
    assert response.status_code == 409
    assert "launch guard" in response.json()["detail"]
    check_response(response)
    with api.db() as db:
        assert not db.scalars(select(StudySession)).all()


@pytest.mark.parametrize(
    ("configs", "message"),
    [
        ("config/does_not_exist.yaml", "does_not_exist"),
        ("config/hints_demo.yaml,config/hints_demo.yaml", "more than once"),
    ],
)
def test_app_refuses_to_start_on_invalid_study(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, configs: str, message: str
) -> None:
    url = f"sqlite:///{tmp_path / 'x.db'}"
    monkeypatch.setenv("DATABASE_URL", url)
    command.upgrade(Config(str(ROOT / "alembic.ini")), "head")
    settings = Settings(
        _env_file=None, database_url=url, study_configs=configs, study_root=str(ROOT)
    )
    with pytest.raises(StudyLoadError, match=message):
        create_app(settings)


def test_app_refuses_to_start_on_live_config_with_fake_materials(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    url = f"sqlite:///{tmp_path / 'x.db'}"
    monkeypatch.setenv("DATABASE_URL", url)
    command.upgrade(Config(str(ROOT / "alembic.ini")), "head")
    text = (ROOT / "config/strategy_demo.yaml").read_text()
    live = tmp_path / "live.yaml"
    live.write_text(
        text.replace("mode: demo ", "mode: live ", 1).replace(
            "explain_mode: true", "explain_mode: false"
        )
    )
    with pytest.raises(StudyLoadError, match="launch guard"):
        create_app(
            Settings(
                _env_file=None, database_url=url, study_configs=str(live), study_root=str(ROOT)
            )
        )


# Caps and rate limits ----------------------------------------------------------------


def set_caps(api: Api, study: str, **caps: int) -> None:
    loaded = api.app.state.studies[study]
    values = {"max_sessions": 300, "starts_per_ip_per_hour": 100} | caps
    api.app.state.studies[study] = type(loaded)(
        loaded.config.model_copy(update={"caps": Caps(**values)}), loaded.cells, loaded.study_pk
    )


def test_cap_counts_sessions_across_config_versions(api: Api) -> None:
    # An older version of the same study (different config hash) already has one session.
    config, cells = load("strategy_demo")
    older = config.model_copy(update={"caps": Caps(max_sessions=299, starts_per_ip_per_hour=20)})
    with api.db() as db, db.begin():
        study = repo.create_study(db, older, root=ROOT, now=T0)
        state = make_state(older, assign(cells, 0, config=older).cell, 1, root=ROOT, now=T0)
        repo.create_session(
            db,
            study,
            state,
            participant_id="old",
            experiment_id="e",
            participant_type="human_demo",
            now=T0,
        )
    set_caps(api, "strategy_demo", max_sessions=2)
    assert api.start(participant_id="a").status_code == 201
    full = api.start(participant_id="b")
    assert full.status_code == 409 and "full" in full.json()["detail"]
    check_response(full)
    with api.db() as db:
        assert repo.count_sessions(db, "strategy_demo") == 2


def test_start_rate_limit_per_ip_and_study(api: Api) -> None:
    set_caps(api, "strategy_demo", starts_per_ip_per_hour=2)
    assert api.start(participant_id="a").status_code == 201
    assert api.start(participant_id="b").status_code == 201
    limited = api.start(participant_id="c")
    assert limited.status_code == 429
    check_response(limited)
    assert api.start("hints_demo", participant_id="a").status_code == 201  # own window
    # Reading and advancing are not rate limited by this rule.
    assert api.client.get("/api/session", headers=auth("x")).status_code == 401


def test_sliding_window_limiter() -> None:
    limiter = SlidingWindowLimiter(window_seconds=10)
    assert limiter.allow("k", 2, now=0)
    assert limiter.allow("k", 2, now=1)
    assert not limiter.allow("k", 2, now=2)
    assert limiter.allow("other", 2, now=2)
    assert limiter.allow("k", 2, now=10.5)  # the first hit has left the window
    assert not limiter.allow("k", 2, now=10.6)


# Advance: revisions, retries, payloads, closed sessions ------------------------------


def started(api: Api) -> tuple[str, dict, int]:
    body = api.start().json()
    return body["token"], body["state"], body["revision"]


def post_advance(api: Api, token: str, revision: Any, payload: Any) -> Any:
    return api.client.post(
        "/api/session/advance", headers=auth(token), json={"revision": revision, "payload": payload}
    )


def test_stale_revision_is_409(api: Api) -> None:
    token, state, revision = started(api)
    assert post_advance(api, token, revision, {"consent": True}).status_code == 200
    stale = post_advance(api, token, revision + 7, {})
    assert stale.status_code == 409
    check_response(stale, token)


def test_retried_identical_submit_returns_same_state_and_saves_nothing(api: Api) -> None:
    token, state, revision = started(api)
    first = post_advance(api, token, revision, {"consent": True})
    again = post_advance(api, token, revision, {"consent": True})
    assert first.status_code == again.status_code == 200
    assert first.json() == again.json()
    with api.db() as db:
        row = db.scalars(select(StudySession)).one()
        assert row.revision == 1
        assert len(db.scalars(select(ResponseRow)).all()) == 1
    # a different payload at the old revision is stale, not a retry
    assert post_advance(api, token, revision, {"consent": False}).status_code in (409, 422)


def test_bad_payload_is_422_with_message_and_changes_nothing(api: Api) -> None:
    token, state, revision = started(api)
    for payload in [{"consent": "maybe"}, "text", None, {"consent": True, "extra": 1}]:
        response = post_advance(api, token, revision, payload)
        assert response.status_code == 422, payload
        check_response(response, token)
    with api.db() as db:
        assert db.scalars(select(StudySession)).one().revision == 0
    assert (
        "invalid payload"
        in post_advance(api, token, revision, {"consent": "maybe"}).json()["detail"]
    )


@pytest.mark.parametrize("revision", ["0", 0.5, True, None])
def test_revision_must_be_an_integer(api: Api, revision: Any) -> None:
    token, _, _ = started(api)
    assert post_advance(api, token, revision, {"consent": True}).status_code == 422


def test_closed_session_is_409(api: Api) -> None:
    body = api.start().json()
    walk(api, "strategy_demo", body["token"], body["state"], body["revision"])
    final = api.client.get("/api/session", headers=auth(body["token"])).json()
    assert final["state"]["status"] == "complete"
    closed = post_advance(api, body["token"], final["revision"], {})
    assert closed.status_code == 409
    check_response(closed, body["token"])


def test_concurrent_save_of_the_same_submit_counts_as_a_retry(
    api: Api, monkeypatch: pytest.MonkeyPatch
) -> None:
    token, _, revision = started(api)
    real = repo.save_advanced_session
    calls = []

    def racing_save(db, session_id, state, *, expected_revision):
        # Another request applies the very same submit first, then ours loses the race.
        if not calls:
            calls.append(1)
            with api.db() as other, other.begin():
                real(other, session_id, state, expected_revision=expected_revision)
        return real(db, session_id, state, expected_revision=expected_revision)

    monkeypatch.setattr(routes_participant.repo, "save_advanced_session", racing_save)
    response = post_advance(api, token, revision, {"consent": True})
    assert response.status_code == 200 and response.json()["revision"] == 1
    with api.db() as db:
        assert db.scalars(select(StudySession)).one().revision == 1


def test_concurrent_save_of_a_different_submit_is_409(
    api: Api, monkeypatch: pytest.MonkeyPatch
) -> None:
    token, state, revision = started(api)
    config = api.app.state.studies["strategy_demo"].config
    while state["kind"] != "practice":  # get to a step where two answers are possible
        r = post_advance(api, token, revision, payload_for(state, config))
        state, revision = r.json()["state"], r.json()["revision"]
    first, second = (o["id"] for o in state["item"]["options"][:2])
    real = repo.save_advanced_session
    calls = []

    def racing_save(db, session_id, new_state, *, expected_revision):
        if not calls:  # another request saves a different answer first
            calls.append(1)
            with api.db() as other, other.begin():
                loaded = repo.session_state(other.get(StudySession, session_id))
                other_new = advance(loaded, {"option": second}, revision=revision, now=T0)
                real(other, session_id, other_new, expected_revision=expected_revision)
        return real(db, session_id, new_state, expected_revision=expected_revision)

    monkeypatch.setattr(routes_participant.repo, "save_advanced_session", racing_save)
    response = post_advance(api, token, revision, {"option": first})
    assert response.status_code == 409
    check_response(response, token)


# Tokens and size limit ---------------------------------------------------------------


def test_missing_or_wrong_token_is_401_on_get(api: Api) -> None:
    path = "/api/session"
    started(api)
    for headers in [
        {},
        auth("wrong"),
        auth(""),
        {"Authorization": "Basic abc"},
        {"Authorization": "Bearer"},
        auth("x" * 5000),
    ]:
        response = api.client.get(path, headers=headers)
        assert response.status_code == 401, headers
        assert response.headers["www-authenticate"] == "Bearer"
        check_response(response)


def test_missing_or_wrong_token_is_401_on_advance(api: Api) -> None:
    started(api)
    for headers in [{}, auth("wrong")]:
        response = api.client.post(
            "/api/session/advance", headers=headers, json={"revision": 0, "payload": {}}
        )
        assert response.status_code == 401
        check_response(response)


def test_token_of_one_session_does_not_open_another(api: Api) -> None:
    a = api.start(participant_id="a").json()
    b = api.start(participant_id="b").json()
    assert a["token"] != b["token"]
    got = api.client.get("/api/session", headers=auth(b["token"])).json()
    assert got["state"] == b["state"]


def test_oversized_body_is_413(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    api = build_api(tmp_path, monkeypatch, max_body_bytes=500)
    big = {"participant_id": "p" * 100, "experiment_id": "e", "chosen_condition": "x" * 600}
    response = api.client.post("/api/studies/strategy_demo/sessions", json=big)
    assert response.status_code == 413
    assert response.json() == {"detail": "request body is larger than 500 bytes"}
    # A chunked body has no Content-Length: the byte count is what catches it.
    chunks = (b"x" * 100 for _ in range(10))
    chunked = api.client.post(
        "/api/studies/strategy_demo/sessions",
        content=chunks,
        headers={"Content-Type": "application/json"},
    )
    assert chunked.status_code == 413
    assert api.start().status_code == 201  # normal requests still work
    token = api.client.get("/health")  # other routes are unaffected
    assert token.status_code == 200


def test_oversized_advance_body_is_413_and_changes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    api = build_api(tmp_path, monkeypatch, max_body_bytes=1000)
    token, _, revision = started(api)
    response = post_advance(api, token, revision, {"text": "x" * 5000})
    assert response.status_code == 413
    assert post_advance(api, token, revision, {"consent": True}).status_code == 200


def test_default_body_limit_is_64kb() -> None:
    assert Settings(_env_file=None, database_url="sqlite://").max_body_bytes == 65536


# OpenAPI and migration -----------------------------------------------------------------


def test_openapi_documents_the_routes(api: Api) -> None:
    spec = api.client.get("/openapi.json").json()
    start = spec["paths"]["/api/studies/{study_id}/sessions"]["post"]
    assert start["summary"] and start["description"]
    assert {"201", "403", "404", "409", "413", "422", "429"} <= set(start["responses"])
    assert "/api/session" in spec["paths"] and "/api/session/advance" in spec["paths"]
    schemas = spec["components"]["schemas"]
    assert {
        "StartRequest",
        "StartResponse",
        "SessionResponse",
        "AdvanceRequest",
        "PublicState",
    } <= set(schemas)
    assert "token" in schemas["StartResponse"]["properties"]
    assert "participant_id" in schemas["StartRequest"]["properties"]


def test_migration_0003_adds_git_commit_and_reverses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    url = f"sqlite:///{tmp_path / 'm.db'}"
    monkeypatch.setenv("DATABASE_URL", url)
    cfg = Config(str(ROOT / "alembic.ini"))
    command.upgrade(cfg, "head")
    from sqlalchemy import inspect

    def columns() -> set[str]:
        return {c["name"] for c in inspect(make_engine(url)).get_columns("sessions")}

    assert "git_commit" in columns()
    command.downgrade(cfg, "0002")
    assert "git_commit" not in columns()
    command.upgrade(cfg, "head")
    assert "git_commit" in columns()


def test_git_commit_unknown_is_stored_as_null(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("GIT_COMMIT", raising=False)
    monkeypatch.delenv("RENDER_GIT_COMMIT", raising=False)
    api = build_api(tmp_path, monkeypatch)
    api.start()
    with api.db() as db:
        assert db.scalars(select(StudySession)).one().git_commit is None


# Sessions frozen before the aid source field ----------------------------------------------


def make_legacy(api: Api, author_type: str | None) -> None:
    """Rewrite the stored state the way the previous version froze it."""
    with api.db() as db, db.begin():
        row = db.scalars(select(StudySession)).one()
        state = json.loads(json.dumps(row.state))
        for aid in state["aids"]:
            aid["source"] = aid.pop("source_run")  # the run id used to be called source
            if author_type is not None:
                aid["author_type"] = author_type
        row.state = state


def test_legacy_frozen_session_resumes_and_advances(api: Api) -> None:
    started = api.start("strategy_demo").json()
    token = started["token"]
    config = api.app.state.studies["strategy_demo"].config
    state, revision = started["state"], started["revision"]
    for _ in range(3):  # a few responses recorded by the "old version"
        step = api.client.post(
            "/api/session/advance",
            headers=auth(token),
            json={"revision": revision, "payload": payload_for(state, config)},
        ).json()
        state, revision = step["state"], step["revision"]
    with api.db() as db, db.begin():  # the old version had no aid_source anywhere
        row = db.scalars(select(StudySession)).one()
        stored = json.loads(json.dumps(row.state))
        for response in stored["responses"]:
            del response["aid_source"]
        row.state = stored
        for r in db.scalars(select(ResponseRow)):
            r.aid_source = None
    make_legacy(api, "ai")
    resumed = api.client.get("/api/session", headers=auth(token))
    assert resumed.status_code == 200
    assert "source" not in json.dumps(resumed.json())
    advanced = api.client.post(
        "/api/session/advance",
        headers=auth(token),
        json={"revision": revision, "payload": payload_for(state, config)},
    )
    assert advanced.status_code == 200, advanced.text
    with api.db() as db:
        stored = repo.session_state(db.scalars(select(StudySession)).one())
        assert {a.source for a in stored.aids} == {"ai"}  # converted and saved in the new form
        assert all(a.source_run for a in stored.aids)
        assert [r.aid_source for r in stored.responses[:3]] == [None, None, None]
        assert [r.aid_source for r in stored.responses[3:]] == ["none"]  # real value, no aid yet
        rows = db.scalars(select(ResponseRow).order_by(ResponseRow.step_index)).all()
        assert [r.aid_source for r in rows] == [None, None, None, "none"]


@pytest.mark.parametrize("author_type", ["mixed", None])
def test_legacy_session_that_cannot_be_converted_gets_409(
    api: Api, author_type: str | None
) -> None:
    started = api.start("strategy_demo").json()
    token = started["token"]
    make_legacy(api, author_type)
    if author_type is None:  # an old aid without author_type: only the old run id remains
        with api.db() as db, db.begin():
            row = db.scalars(select(StudySession)).one()
            state = json.loads(json.dumps(row.state))
            for aid in state["aids"]:
                aid["author_type"] = None
            row.state = state
    for response in (
        api.client.get("/api/session", headers=auth(token)),
        api.client.post(
            "/api/session/advance",
            headers=auth(token),
            json={"revision": 0, "payload": {}},
        ),
    ):
        assert response.status_code == 409
        assert "older version" in response.json()["detail"]
        assert "start a new session" in response.json()["detail"]
        # The web client goes by this code, not by the wording.
        assert response.json()["code"] == "session_from_older_version"


# Demo and live mode (#25) --------------------------------------------------------------

MODE_FIELDS = {"mode", "is_demo", "explain_mode"}
DEMO_ONLY_WORDS = ("demonstration", "Nothing you enter is used in research", "invented")
DEMO_ONLY_WORDS += ("Demo data is deleted",)


def make_live_root(tmp_path: Path, config_name: str, own_text: bool = True) -> Path:
    """A copy of the repo's study files where nothing is flagged fake and the mode is live.

    This is test scaffolding only: the puzzles are still the invented demo ones, but they
    pass the launch guard so a live session can be walked. With `own_text` the configs also
    supply their own consent and debrief (the launch guard refuses live without them).
    """
    root = tmp_path / "live_root"
    for folder in ("config", "materials", "aids"):
        (root / folder).mkdir(parents=True)
        for path in (ROOT / folder).iterdir():
            if path.is_file():
                text = path.read_text()
                text = text.replace("is_fake: true", "is_fake: false")
                text = text.replace('"is_fake": true', '"is_fake": false')
                if folder == "config":
                    # parse and set the fields, so the result does not depend on how the
                    # file is formatted (a text replace missed configs without a trailing space)
                    data = yaml.safe_load(text)
                    data["mode"] = "live"
                    data["explain_mode"] = False
                    if own_text:
                        data["flow"]["step_text"] = {
                            "consent": "Consent wording supplied by the study. Press continue.",
                            "complete": "Debrief wording supplied by the study. Thank you.",
                        }
                    text = yaml.safe_dump(data, sort_keys=False, allow_unicode=True)
                (root / folder / path.name).write_text(text)
    for path in (root / "config").glob("*.yaml"):
        config, _ = load_config(path)
        assert config.mode == "live" and config.explain_mode is False
    assert (root / "config" / config_name).exists()
    return root


@pytest.fixture
def live_api(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Api:
    root = make_live_root(tmp_path, "strategy_demo.yaml")
    api = build_api(tmp_path, monkeypatch)
    # build_api's app used the repo root; rebuild the app against the live copy
    settings = Settings(
        _env_file=None,
        database_url=api.url,
        study_configs="config/strategy_demo.yaml,config/hints_demo.yaml",
        study_root=str(root),
        completion_secret="COMPLETION_SECRET_FOR_TESTS_0123456789",
    )
    api.settings = settings
    api.app = create_app(settings)
    api.client = TestClient(api.app)
    return api


def test_every_participant_response_says_the_mode_in_demo(api: Api) -> None:
    started = api.start()
    token = started.json()["token"]
    for response in (
        started,
        api.client.get("/api/session", headers=auth(token)),
        api.client.post(
            "/api/session/advance",
            headers=auth(token),
            json={"revision": 0, "payload": {"consent": True}},
        ),
    ):
        state = response.json()["state"]
        assert set(state) >= MODE_FIELDS
        assert state["mode"] == "demo" and state["is_demo"] is True
        assert state["explain_mode"] is True


def test_explain_data_works_in_demo_and_has_no_answer_keys(api: Api) -> None:
    started = api.start()
    body = started.json()
    token = body["token"]
    state = body["state"]
    config = api.app.state.studies["strategy_demo"].config
    # answer the first steps so there is something recorded, then ask at each step
    for _ in range(14):
        explain = api.client.get("/api/session/explain", headers=auth(token))
        assert explain.status_code == 200
        check_response(explain, token)
        data = explain.json()
        assert data["step_kind"] == state["kind"] and data["purpose"]
        assert data["decisions"] == data["decisions_by_kind"][state["kind"]]
        assert "item" in data["decisions_by_kind"]
        # Never anything about answers or which condition does better.
        text = " ".join(x for lines in data["decisions_by_kind"].values() for x in lines)
        assert not re.search(r"\b(better|worse|improve|chosen_option|correct option)\b", text)
        assert any("Attention item" in x for x in data["decisions_by_kind"]["item"])
        assert explain.headers["cache-control"] == "no-store"
        for record in data["recorded"]:
            assert set(record) == {
                "step_kind",
                "step",
                "task_type",
                "aided",
                "aid_source",
                "response_ms",
            }
        advanced = api.client.post(
            "/api/session/advance",
            headers=auth(token),
            json={"revision": body["revision"], "payload": payload_for(state, config)},
        )
        body = advanced.json()
        state = body["state"]
    assert data["recorded"]  # something was recorded along the way


def test_explain_names_the_attention_item_only_after_it_is_answered(api: Api) -> None:
    """Explain mode (demo only) labels the attention record once it exists, never before;
    the participant routes never mark it."""
    started = api.start()
    body = started.json()
    token = body["token"]
    state = body["state"]
    config = api.app.state.studies["strategy_demo"].config
    seen = 0
    for _ in range(200):
        explain = api.client.get("/api/session/explain", headers=auth(token)).json()
        labelled = [r for r in explain["recorded"] if r["step"] == "attention"]
        assert len(labelled) in (seen, seen + 1)  # appears once, after answering, then stays
        seen = len(labelled)
        if state["kind"] == "complete":
            break
        advanced = api.client.post(
            "/api/session/advance",
            headers=auth(token),
            json={"revision": body["revision"], "payload": payload_for(state, config)},
        )
        assert advanced.status_code == 200
        assert '"attention"' not in advanced.text and "is_attention" not in advanced.text
        body = advanced.json()
        state = body["state"]
    assert state["kind"] == "complete"
    assert seen == 1


def test_explain_needs_a_token_and_the_study_flag(api: Api) -> None:
    assert api.client.get("/api/session/explain").status_code == 401
    # a demo study with explain_mode off also refuses
    study = api.app.state.studies["strategy_demo"]
    api.app.state.studies["strategy_demo"] = type(study)(
        study.config.model_copy(update={"explain_mode": False}), study.cells, study.study_pk
    )
    token = api.start().json()["token"]
    response = api.client.get("/api/session/explain", headers=auth(token))
    assert response.status_code == 403
    check_response(response)


def test_live_mode_refuses_explain_with_403(live_api: Api) -> None:
    started = live_api.start()
    assert started.status_code == 201
    token = started.json()["token"]
    response = live_api.client.get("/api/session/explain", headers=auth(token))
    assert response.status_code == 403
    assert "not available" in response.json()["detail"]
    check_response(response)


def test_live_session_walk_has_no_demo_only_content(live_api: Api) -> None:
    study = live_api.app.state.studies["strategy_demo"]
    assert study.config.mode == "live" and study.config.explain_mode is False
    started = live_api.start()
    assert started.status_code == 201
    body = started.json()
    token = body["token"]
    seen: list[dict] = [body]
    state, revision = body["state"], body["revision"]
    while state["status"] == "in_progress":
        response = live_api.client.post(
            "/api/session/advance",
            headers=auth(token),
            json={"revision": revision, "payload": payload_for(state, study.config)},
        )
        assert response.status_code == 200, response.text
        seen.append(response.json())
        state, revision = response.json()["state"], response.json()["revision"]
        assert live_api.client.get("/api/session/explain", headers=auth(token)).status_code == 403
    assert state["kind"] == "complete"
    for response_body in seen:
        public = response_body["state"]
        assert public["mode"] == "live" and public["is_demo"] is False
        assert public["explain_mode"] is False
        assert not any("explain" in key for key in public if key != "explain_mode")
        text = json.dumps(response_body)
        for word in DEMO_ONLY_WORDS:
            assert word.lower() not in text.lower(), word
    with live_api.db() as db:
        assert db.scalars(select(StudySession)).one().participant_type == "human"


def test_live_mode_refuses_a_chosen_condition_in_a_within_design(live_api: Api) -> None:
    response = live_api.start("strategy_demo", chosen_condition="aided")
    assert response.status_code == 403
    check_response(response)


def test_demo_refuses_a_chosen_condition_in_a_within_design(api: Api) -> None:
    response = api.start("strategy_demo", chosen_condition="aided")
    assert response.status_code == 422  # the engine's rule: between designs only
    check_response(response)


def test_refused_launch_is_logged_at_startup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    url = f"sqlite:///{tmp_path / 'x.db'}"
    monkeypatch.setenv("DATABASE_URL", url)
    command.upgrade(Config(str(ROOT / "alembic.ini")), "head")
    live = tmp_path / "live.yaml"
    live.write_text(
        (ROOT / "config/strategy_demo.yaml")
        .read_text()
        .replace("mode: demo ", "mode: live ", 1)
        .replace("explain_mode: true", "explain_mode: false")
    )
    settings = Settings(
        _env_file=None, database_url=url, study_configs=str(live), study_root=str(ROOT)
    )
    # alembic's logging setup (run above) switches off existing loggers; turn this one back on
    # and may stop records reaching the root logger, so listen on the logger itself
    logger = logging.getLogger("api.studies")
    monkeypatch.setattr(logger, "disabled", False)
    records: list[logging.LogRecord] = []

    class Collect(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            records.append(record)

    handler = Collect(level=logging.ERROR)
    logger.addHandler(handler)
    try:
        with pytest.raises(StudyLoadError, match="launch guard"):
            create_app(settings)
    finally:
        logger.removeHandler(handler)
    # one ERROR line per launch-guard problem, each naming the study and on a single line
    expected = validate_study(live, ROOT).errors
    assert len(expected) > 1  # fake puzzles, aids and worked examples are all refused
    messages = [r.getMessage() for r in records if r.levelname == "ERROR"]
    assert len(messages) == len(expected)
    for message, error in zip(messages, expected, strict=True):
        assert "\n" not in message
        assert str(live) in message and error in message


def test_app_refuses_live_study_with_the_built_in_consent_and_debrief(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Everything else is fine (real-looking materials, live, explain off): only the text is default.
    root = make_live_root(tmp_path, "strategy_demo.yaml", own_text=False)
    url = f"sqlite:///{tmp_path / 'x.db'}"
    monkeypatch.setenv("DATABASE_URL", url)
    command.upgrade(Config(str(ROOT / "alembic.ini")), "head")
    settings = Settings(
        _env_file=None,
        database_url=url,
        study_configs="config/strategy_demo.yaml",
        study_root=str(root),
    )
    with pytest.raises(StudyLoadError) as raised:
        create_app(settings)
    assert "consent text is still the built-in default" in str(raised.value)
    assert "debrief text is still the built-in default" in str(raised.value)


def test_live_session_shows_the_studys_own_consent_and_debrief_unchanged(live_api: Api) -> None:
    study = live_api.app.state.studies["strategy_demo"]
    started = live_api.start().json()
    assert started["state"]["kind"] == "consent"
    assert started["state"]["text"] == study.config.flow.step_text.consent
    token, state, revision = started["token"], started["state"], started["revision"]
    while state["status"] == "in_progress":
        response = live_api.client.post(
            "/api/session/advance",
            headers=auth(token),
            json={"revision": revision, "payload": payload_for(state, study.config)},
        ).json()
        state, revision = response["state"], response["revision"]
    assert state["kind"] == "complete"
    assert state["text"] == study.config.flow.step_text.complete


def test_explain_decisions_are_the_same_at_every_item_so_the_attention_item_is_not_named(
    api: Api,
) -> None:
    body = api.start().json()
    token, state = body["token"], body["state"]
    config = api.app.state.studies["strategy_demo"].config
    lists = []
    for _ in range(200):
        if state["kind"] == "complete":
            break
        if state["kind"] == "item":
            explain = api.client.get("/api/session/explain", headers=auth(token)).json()
            lists.append(explain["decisions"])
        advanced = api.client.post(
            "/api/session/advance",
            headers=auth(token),
            json={"revision": body["revision"], "payload": payload_for(state, config)},
        ).json()
        body = {**body, "revision": advanced["revision"]}
        state = advanced["state"]
    assert len(lists) > 2 and all(x == lists[0] for x in lists)


def test_explain_decisions_use_the_session_state_for_a_chosen_condition(api: Api) -> None:
    chosen = api.start("hints_demo", chosen_condition="no_hint").json()
    plain = api.start("hints_demo", participant_id="other-person").json()
    for body, expect_chosen in ((chosen, True), (plain, False)):
        data = api.client.get("/api/session/explain", headers=auth(body["token"])).json()
        text = " ".join(data["decisions_by_kind"]["instructions"])
        assert ("was chosen" in text) is expect_chosen
        assert ("not a choice made by the participant" in text) is not expect_chosen


def _fill_with_shared(api: Api, study: str, n: int) -> None:
    """Store `n` sessions of the shared demo dataset for the study (as the startup load does)."""
    config, cells = load(study)
    with api.db() as db, db.begin():
        row = repo.create_study(db, config, root=ROOT, now=T0)
        for i in range(n):
            state = make_state(config, assign(cells, i, config=config).cell, i, root=ROOT, now=T0)
            session, _token = repo.create_session(
                db,
                row,
                state,
                participant_id=f"shared-{i}",
                experiment_id="e",
                participant_type="simulated",
                now=T0,
            )
            session.shared_dataset = True


def test_a_demo_cap_ignores_the_shared_dataset(api: Api) -> None:
    _fill_with_shared(api, "strategy_demo", 3)
    set_caps(api, "strategy_demo", max_sessions=2)
    assert api.start(participant_id="a").status_code == 201
    assert api.start(participant_id="b").status_code == 201
    assert api.start(participant_id="c").status_code == 409  # visitors fill the cap, not the data


def test_a_live_cap_counts_every_session(api: Api) -> None:
    _fill_with_shared(api, "strategy_demo", 2)
    loaded = api.app.state.studies["strategy_demo"]
    live = loaded.config.model_copy(
        update={"mode": "live", "caps": Caps(max_sessions=2, starts_per_ip_per_hour=100)}
    )
    api.app.state.studies["strategy_demo"] = type(loaded)(live, loaded.cells, loaded.study_pk)
    full = api.start(participant_id="a")
    assert full.status_code == 409 and "full" in full.json()["detail"]
