"""Embeddable mode: the link's parameter names, the completion code and the redirect URL."""

import shutil
from pathlib import Path
from typing import Any

import pytest
import yaml
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import select

from api.completion import add_code, completion_code
from api.main import create_app
from api.models import StudySession
from api.settings import Settings
from engine.config import Completion, Participants, check_redirect_url, load_config
from tests.session_builders import ROOT
from tests.test_api_participant import (
    Api,
    auth,
    build_api,
    check_response,
    payload_for,
)


@pytest.fixture
def api(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Api:
    return build_api(tmp_path, monkeypatch)


def make_root(tmp_path: Path, participants: dict[str, Any]) -> Path:
    """A copy of the study files whose `participants` section is replaced."""
    root = tmp_path / "embed_root"
    for folder in ("config", "materials", "aids"):
        shutil.copytree(ROOT / folder, root / folder)
    for path in (root / "config").glob("*.yaml"):
        data = yaml.safe_load(path.read_text())
        data["participants"] = participants
        path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True))
    return root


def api_with(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, participants: dict) -> Api:
    api = build_api(tmp_path, monkeypatch)
    settings = Settings(
        _env_file=None,
        database_url=api.url,
        study_configs="config/strategy_demo.yaml,config/hints_demo.yaml",
        study_root=str(make_root(tmp_path, participants)),
    )
    api.app = create_app(settings)
    api.client = TestClient(api.app)
    return api


def finish(api: Api, participant: str = "p1", study: str = "strategy_demo") -> dict:
    """Start a session and answer every step. Returns the last response body and the token."""
    body = api.start(study, participant_id=participant).json()
    config = api.app.state.studies[study].config
    token = body["token"]
    state, revision = body["state"], body["revision"]
    while state["status"] == "in_progress":
        assert body["completion"] is None  # nothing before the end
        response = api.client.post(
            "/api/session/advance",
            headers=auth(token),
            json={"revision": revision, "payload": payload_for(state, config)},
        )
        assert response.status_code == 200, response.text
        body = response.json()
        state, revision = body["state"], body["revision"]
    body["token"] = token
    return body


# The completion code --------------------------------------------------------------------


def test_code_mode_returns_a_code_with_the_prefix_and_no_redirect(api: Api) -> None:
    body = finish(api)
    completion = body["completion"]
    assert completion["mode"] == "code" and completion["redirect_url"] is None
    assert completion["code"].startswith("DEMO-")  # code_prefix in the demo configs
    assert len(completion["code"]) == len("DEMO-XXXXX-XXXXX")
    check_response(api.client.get("/api/session", headers=auth(body["token"])), body["token"])


def test_code_is_the_same_on_resume_and_differs_between_sessions(api: Api) -> None:
    first, second = finish(api, "p1"), finish(api, "p2")
    resumed = api.client.get("/api/session", headers=auth(first["token"])).json()
    assert resumed["completion"] == first["completion"]
    assert first["completion"]["code"] != second["completion"]["code"]


def test_code_needs_the_secret_token_hash(api: Api) -> None:
    """The code is not a function of public values: another hash gives another code."""
    body = finish(api)
    with api.db() as db:
        row = db.scalars(select(StudySession)).one()
        real = completion_code(row, "DEMO")
        assert real == body["completion"]["code"]
        row.token_hash = "0" * 64
        assert completion_code(row, "DEMO") != real
        db.rollback()


def test_no_code_before_the_end(api: Api) -> None:
    started = api.start().json()
    assert started["completion"] is None
    resumed = api.client.get("/api/session", headers=auth(started["token"])).json()
    assert resumed["completion"] is None


def test_code_without_prefix(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    api = api_with(tmp_path, monkeypatch, {"completion": {"mode": "code"}})
    code = finish(api)["completion"]["code"]
    assert len(code) == len("XXXXX-XXXXX") and code.count("-") == 1


# The redirect ---------------------------------------------------------------------------


def test_redirect_mode_returns_the_url_with_the_code(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    participants = {
        "completion": {
            "mode": "redirect",
            "code_prefix": "RS",
            "redirect_url": "https://app.prolific.com/submissions/complete?cc=ABC123",
        }
    }
    api = api_with(tmp_path, monkeypatch, participants)
    completion = finish(api)["completion"]
    assert completion["mode"] == "redirect"
    assert completion["redirect_url"] == (
        "https://app.prolific.com/submissions/complete?cc=ABC123&code=" + completion["code"]
    )


def test_add_code_keeps_the_query_and_replaces_an_old_code() -> None:
    assert add_code("https://a.example/done", "X-1") == "https://a.example/done?code=X-1"
    assert add_code("https://a.example/d?x=1&code=old", "X-1") == (
        "https://a.example/d?x=1&code=X-1"
    )


# The link's parameter names -------------------------------------------------------------


def test_entry_route_gives_default_names(api: Api) -> None:
    body = api.client.get("/api/studies/strategy_demo/entry").json()
    assert body == {
        "participant_param": "participant_id",
        "experiment_param": "experiment_id",
        "study_key_param": "study_key",
    }
    assert api.client.get("/api/studies/nope/entry").status_code == 404


def test_entry_route_follows_the_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    api = api_with(tmp_path, monkeypatch, {"id_param": "PROLIFIC_PID", "experiment_param": "sid"})
    body = api.client.get("/api/studies/hints_demo/entry").json()
    assert body["participant_param"] == "PROLIFIC_PID" and body["experiment_param"] == "sid"


def test_start_stores_the_ids_from_the_link(api: Api) -> None:
    response = api.start(participant_id="PID-9", experiment_id="EXP-3", study_key="k1")
    assert response.status_code == 201
    with api.db() as db:
        row = db.scalars(select(StudySession)).one()
        assert (row.participant_id, row.experiment_id) == ("PID-9", "EXP-3")


# Config checks --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "url",
    [
        "https://example.org/done",
        "https://example.org:8443/done?a=1",
        "http://localhost:3000/done",
        "http://127.0.0.1/done",
        "http://[::1]:8000/done",
    ],
)
def test_redirect_url_accepts_https_and_local_http(url: str) -> None:
    assert check_redirect_url(url) == url


@pytest.mark.parametrize(
    "url",
    [
        "http://example.org/done",  # http away from localhost
        "javascript:alert(1)",
        "data:text/html,hi",
        "//example.org/done",  # no scheme
        "/relative/path",
        "https:///nohost",
        "https://user:pw@example.org/",
        "https://example.org@evil.example/",
        "https://example.org/done#frag",
        "https://exam ple.org/",
        " https://example.org/",
        "http://localhost.evil.example/",
        "ftp://example.org/",
    ],
)
def test_redirect_url_refuses_unsafe_urls(url: str) -> None:
    with pytest.raises(ValueError):
        check_redirect_url(url)
    with pytest.raises(ValidationError):
        Completion(mode="redirect", redirect_url=url)


def test_unsafe_redirect_url_is_refused_even_in_code_mode() -> None:
    with pytest.raises(ValidationError):
        Completion(mode="code", redirect_url="http://example.org/")


def test_a_config_with_an_unsafe_redirect_does_not_load(tmp_path: Path) -> None:
    data = yaml.safe_load((ROOT / "config" / "strategy_demo.yaml").read_text())
    data["participants"] = {"completion": {"mode": "redirect", "redirect_url": "http://evil.test"}}
    path = tmp_path / "bad.yaml"
    path.write_text(yaml.safe_dump(data))
    with pytest.raises(Exception, match="https"):
        load_config(path)


def test_param_names_must_be_plain_and_different() -> None:
    with pytest.raises(ValidationError):
        Participants(id_param="a b")
    with pytest.raises(ValidationError):
        Participants(id_param="x", experiment_param="x")
    with pytest.raises(ValidationError):
        Participants(id_param="study_key")
    with pytest.raises(ValidationError):
        Completion(code_prefix="has space")


# Framing and CORS -----------------------------------------------------------------------


def test_cors_allows_only_the_configured_origin_for_the_study_calls(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The framed page runs on the study site's origin, so that is the origin the API must
    allow; an embedding platform's own origin gets nothing."""
    api = build_api(tmp_path, monkeypatch, CORS_ORIGINS="https://study.example")
    ask = {
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "authorization",
    }
    ok = api.client.options(
        "/api/session/advance", headers={"Origin": "https://study.example", **ask}
    )
    assert ok.headers["access-control-allow-origin"] == "https://study.example"
    other = api.client.options(
        "/api/session/advance", headers={"Origin": "https://platform.example", **ask}
    )
    assert "access-control-allow-origin" not in other.headers
    # A real response from a disallowed origin has no CORS header either (and no wildcard).
    get = api.client.get("/health", headers={"Origin": "https://platform.example"})
    assert "access-control-allow-origin" not in get.headers


def test_the_api_does_not_set_frame_blocking_headers(api: Api) -> None:
    """Nothing in the API stops the page being framed (and nothing tries to break out)."""
    headers = {k.lower() for k in api.client.get("/health").headers}
    assert "x-frame-options" not in headers


def test_render_blueprint_limits_framing_to_listed_origins() -> None:
    blueprint = yaml.safe_load((ROOT / "render.yaml").read_text())
    web = next(s for s in blueprint["services"] if s["name"] == "ams-web")
    csp = [h for h in web["headers"] if h["name"] == "Content-Security-Policy"]
    assert len(csp) == 1 and csp[0]["value"].startswith("frame-ancestors 'self'")
    assert "*" not in csp[0]["value"]
    assert all(h["name"].lower() != "x-frame-options" for h in web["headers"])
