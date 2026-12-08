"""Embeddable mode: the link's parameter names, the completion code and the redirect URL."""

import shutil
from pathlib import Path
from typing import Any

import pytest
import yaml
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import select

from api.completion import add_code, completion_code, session_code
from api.main import create_app
from api.models import StudySession
from api.settings import Settings
from api.studies import StudyLoadError
from cli.__main__ import main as cli_main
from engine.config import Completion, Participants, check_redirect_url, load_config
from tests.session_builders import ROOT
from tests.test_api_participant import (
    Api,
    auth,
    build_api,
    check_response,
    make_live_root,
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


def api_with(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, participants: dict, **overrides: Any
) -> Api:
    api = build_api(tmp_path, monkeypatch)
    settings = Settings(
        _env_file=None,
        database_url=api.url,
        study_configs="config/strategy_demo.yaml,config/hints_demo.yaml",
        study_root=str(make_root(tmp_path, participants)),
        **overrides,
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
        "https://xn--bcher-kva.example/done",  # punycode is fine
        "https://example.org:65535/done",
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
        "https://gооd.example/",  # Cyrillic look-alike letters (not punycode)
        "https://bücher.example/",
        "https://example.org/pä",
        "https://example.org:99999/done",
        "https://example.org:-1/done",
        "https://example.org:abc/done",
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


# Screened-out sessions -------------------------------------------------------------------


def wrong_answers(config, state: dict) -> dict:
    """For every question, an option that is not the study's answer."""
    keys = {q.id: q.answer for q in config.flow.comprehension_check.questions}
    return {
        q["id"]: next(o["id"] for o in q["options"] if o["id"] != keys[q["id"]])
        for q in state["comprehension_questions"]
    }


def fail_comprehension(api: Api, participant: str = "so1") -> tuple[dict, str]:
    """Walk to the comprehension check and fail it until the study screens the person out."""
    body = api.start("strategy_demo", participant_id=participant).json()
    config = api.app.state.studies["strategy_demo"].config
    token, state, revision = body["token"], body["state"], body["revision"]
    for _ in range(100):
        if state["status"] != "in_progress":
            break
        payload = (
            {"answers": wrong_answers(config, state)}
            if state["kind"] == "comprehension"
            else payload_for(state, config)
        )
        response = api.client.post(
            "/api/session/advance",
            headers=auth(token),
            json={"revision": revision, "payload": payload},
        )
        assert response.status_code == 200, response.text
        body = response.json()
        state, revision = body["state"], body["revision"]
    return body, token


def test_a_screened_out_session_gets_no_code(api: Api) -> None:
    body, token = fail_comprehension(api)
    assert body["state"]["status"] == "screened_out" and body["state"]["kind"] == "screened_out"
    assert body["completion"] is None
    later = api.client.get("/api/session", headers=auth(token)).json()
    assert later["state"]["status"] == "screened_out" and later["completion"] is None


# The study-wide code ---------------------------------------------------------------------


def test_study_code_is_shown_to_everyone_who_completes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    api = api_with(
        tmp_path, monkeypatch, {"completion": {"mode": "code", "study_code": "C1ABCD2E"}}
    )
    first, second = finish(api, "a"), finish(api, "b")
    assert first["completion"]["code"] == second["completion"]["code"] == "C1ABCD2E"
    assert first["completion"]["redirect_url"] is None


def test_study_code_in_redirect_mode_is_the_code_added_to_the_address(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    participants = {
        "completion": {
            "mode": "redirect",
            "study_code": "C1ABCD2E",
            "redirect_url": "https://app.prolific.com/submissions/complete?cc=C1ABCD2E",
        }
    }
    api = api_with(tmp_path, monkeypatch, participants)
    completion = finish(api)["completion"]
    assert completion["redirect_url"].endswith("?cc=C1ABCD2E&code=C1ABCD2E")


def test_study_code_is_not_given_before_the_end_or_when_screened_out(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    api = api_with(tmp_path, monkeypatch, {"completion": {"study_code": "C1ABCD2E"}})
    assert api.start().json()["completion"] is None
    body, _ = fail_comprehension(api, "so2")
    assert body["completion"] is None


@pytest.mark.parametrize("bad", ["ab", "has space", "a" * 41, "semi;colon", "é" * 5])
def test_study_code_is_validated(bad: str) -> None:
    with pytest.raises(ValidationError):
        Completion(study_code=bad)


# The server secret ----------------------------------------------------------------------


def test_the_secret_changes_the_code(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    api = api_with(tmp_path, monkeypatch, {"completion": {"code_prefix": "X"}})
    body = finish(api)
    with api.db() as db:
        row = db.scalars(select(StudySession)).one()
        none = completion_code(row, "X")
        assert none == body["completion"]["code"]  # no secret set in this app
        assert completion_code(row, "X", "a-secret-of-16-chars") != none
        assert completion_code(row, "X", "a-secret-of-16-chars") == completion_code(
            row, "X", "a-secret-of-16-chars"
        )


def test_a_demo_app_without_the_secret_starts_with_a_warning(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import logging

    base = build_api(tmp_path, monkeypatch)
    logging.getLogger("api.main").disabled = False  # alembic's logging setup disables it
    settings = Settings(
        _env_file=None,
        database_url=base.url,
        study_configs="config/strategy_demo.yaml",
        study_root=str(ROOT),
    )
    records: list[str] = []

    class Collect(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            records.append(record.getMessage())

    handler = Collect()
    logging.getLogger("api.main").addHandler(handler)
    try:
        create_app(settings)
    finally:
        logging.getLogger("api.main").removeHandler(handler)
    assert any("COMPLETION_SECRET is not set" in r for r in records)


def test_a_live_app_refuses_to_start_without_the_secret(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = make_live_root(tmp_path, "strategy_demo.yaml")
    base = build_api(tmp_path, monkeypatch)
    settings = Settings(
        _env_file=None,
        database_url=base.url,
        study_configs="config/strategy_demo.yaml",
        study_root=str(root),
    )
    with pytest.raises(StudyLoadError, match="COMPLETION_SECRET"):
        create_app(settings)
    with_secret = Settings(
        _env_file=None,
        database_url=base.url,
        study_configs="config/strategy_demo.yaml",
        study_root=str(root),
        completion_secret="a-long-enough-secret",
    )
    create_app(with_secret)


def test_the_secret_is_checked_stripped_and_hidden() -> None:
    assert (
        Settings(_env_file=None, database_url="sqlite://", completion_secret="  ").completion_secret
        is None
    )
    with pytest.raises(ValueError) as error:
        Settings(_env_file=None, database_url="sqlite://", completion_secret="short")
    assert "short" not in str(error.value).replace("too short", "")
    ok = Settings(
        _env_file=None, database_url="sqlite://", completion_secret="  a-long-enough-secret "
    )
    assert ok.completion_secret.get_secret_value() == "a-long-enough-secret"
    assert "a-long-enough-secret" not in repr(ok)


# The researcher's list of codes ------------------------------------------------------------


def test_completion_codes_command_matches_what_the_api_returned(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    secret = "a-long-enough-secret"
    api = api_with(
        tmp_path,
        monkeypatch,
        {"completion": {"code_prefix": "RS"}},
        completion_secret=secret,
    )
    done = finish(api, "done-1")
    unfinished = api.start("strategy_demo", participant_id="half-1")
    assert unfinished.status_code == 201
    screened, _ = fail_comprehension(api, "out-1")
    assert screened["completion"] is None

    monkeypatch.setenv("COMPLETION_SECRET", secret)
    assert (
        cli_main(["completion-codes", "--study", "strategy_demo", "--database-url", api.url]) == 0
    )
    rows = [line.split(",") for line in capsys.readouterr().out.strip().splitlines()]
    assert rows[0] == ["participant_id", "experiment_id", "participant_type", "status", "code"]
    by_id = {r[0]: r for r in rows[1:]}
    assert by_id["done-1"][3] == "complete" and by_id["done-1"][4] == done["completion"]["code"]
    assert by_id["half-1"][3] == "in_progress" and by_id["half-1"][4] == ""
    assert by_id["out-1"][3] == "screened_out" and by_id["out-1"][4] == ""

    assert (
        cli_main(
            [
                "completion-codes",
                "--study",
                "strategy_demo",
                "--database-url",
                api.url,
                "--complete-only",
            ]
        )
        == 0
    )
    assert {r.split(",")[0] for r in capsys.readouterr().out.strip().splitlines()[1:]} == {"done-1"}

    # A different secret gives different codes: the list needs the server's secret.
    monkeypatch.setenv("COMPLETION_SECRET", "another-long-enough-secret")
    cli_main(
        [
            "completion-codes",
            "--study",
            "strategy_demo",
            "--database-url",
            api.url,
            "--complete-only",
        ]
    )
    assert done["completion"]["code"] not in capsys.readouterr().out


def test_completion_codes_command_gives_the_study_code(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    api = api_with(tmp_path, monkeypatch, {"completion": {"study_code": "C1ABCD2E"}})
    finish(api, "p9")
    monkeypatch.delenv("COMPLETION_SECRET", raising=False)
    cli_main(["completion-codes", "--study", "strategy_demo", "--database-url", api.url])
    assert "p9,e1,human_demo,complete,C1ABCD2E" in capsys.readouterr().out
    with api.db() as db:
        row = db.scalars(select(StudySession)).one()
        assert session_code(row, Completion(study_code="C1ABCD2E")) == "C1ABCD2E"


# The study key (#55) --------------------------------------------------------------------


def test_the_study_key_is_stored_trimmed_and_exported(api: Api) -> None:
    assert api.start(participant_id="a", study_key="  KEY-1  ").status_code == 201
    assert api.start(participant_id="b").status_code == 201  # no key: stays empty
    with api.db() as db:
        keys = {r.participant_id: r.study_key for r in db.scalars(select(StudySession))}
    assert keys == {"a": "KEY-1", "b": None}
    from api import export

    assert "study_key" in [c.name for c in export.SESSION_COLUMNS]
    with api.db() as db:
        rows = {r.participant_id: r for r in db.scalars(select(StudySession))}
        judged = [export.Judged(rows["a"], None, None), export.Judged(rows["b"], None, None)]
        out = [export._session_row(j)["study_key"] for j in judged]
    assert out == ["KEY-1", None]


@pytest.mark.parametrize("bad", ["", "   ", "x" * 201, "a\nb"])
def test_a_bad_study_key_is_refused_as_before(api: Api, bad: str) -> None:
    assert api.start(participant_id="a", study_key=bad).status_code == 422


def test_completion_codes_command_refuses_a_live_study_without_the_secret(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    api = api_with(tmp_path, monkeypatch, {"completion": {"code_prefix": "RS"}})
    finish(api, "live-1")
    with api.db() as db:  # the stored state says live, as it would on a live copy
        row = db.scalars(select(StudySession)).one()
        row.state = {**row.state, "config": {**row.state["config"], "mode": "live"}}
        db.commit()
    monkeypatch.delenv("COMPLETION_SECRET", raising=False)
    args = ["completion-codes", "--study", "strategy_demo", "--database-url", api.url]
    assert cli_main(args) == 1
    out = capsys.readouterr()
    assert "COMPLETION_SECRET" in out.out and "live-1" not in out.out
    monkeypatch.setenv("COMPLETION_SECRET", "a-long-enough-secret")
    assert cli_main(args) == 0


def test_completion_codes_skips_unreadable_sessions_when_it_only_checks_the_mode(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    api = api_with(tmp_path, monkeypatch, {"completion": {"code_prefix": "RS"}})
    finish(api, "ok-1")
    half = api.start("strategy_demo", participant_id="old-1")
    assert half.status_code == 201
    with api.db() as db:  # an unreadable stored state on an unfinished session
        row = db.scalars(select(StudySession).where(StudySession.participant_id == "old-1")).one()
        row.state = {"nonsense": True}
        db.commit()
    monkeypatch.delenv("COMPLETION_SECRET", raising=False)
    args = ["completion-codes", "--study", "strategy_demo", "--database-url", api.url]
    assert cli_main(args) == 0
    out = capsys.readouterr()
    assert "1 session(s)" in out.err and "old-1,e1,human_demo,in_progress," in out.out
