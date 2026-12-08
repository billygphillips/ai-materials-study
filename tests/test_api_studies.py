"""The studies list and About routes (#87): both modes, the researcher token, no leaks."""

import json
import logging
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from api.main import create_app
from api.models import StudySession
from api.settings import Settings
from tests.test_api_participant import Api, auth, build_api, check_no_answer_keys, make_live_root

TOKEN = "researcher-secret-for-tests"
HEADER = {"X-Researcher-Token": TOKEN}

COMPLETION_SECRET = "COMPLETION_SECRET_FOR_TESTS_0123456789"  # live studies need one


@pytest.fixture
def api(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Api:
    return build_api(tmp_path, monkeypatch, GIT_COMMIT="abc123")


def live_api(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, token: str | None) -> Api:
    root = make_live_root(tmp_path, "strategy_demo.yaml")
    api = build_api(tmp_path, monkeypatch, GIT_COMMIT="abc123")
    extra = {} if token is None else {"researcher_token": token}
    api.settings = Settings(
        _env_file=None,
        database_url=api.url,
        study_configs="config/strategy_demo.yaml,config/hints_demo.yaml",
        study_root=str(root),
        git_commit="abc123",
        completion_secret=COMPLETION_SECRET,
        **extra,
    )
    api.app = create_app(api.settings)
    api.client = TestClient(api.app)
    return api


def by_id(body: dict) -> dict:
    return {s["study_id"]: s for s in body["studies"]}


# Demo mode ----------------------------------------------------------------------------


def test_the_list_reads_no_aid_file_per_request(
    api: Api, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The aid libraries were read and parsed at startup (#128); the list reuses them.
    import api.routes_studies as routes

    def refuse(*args, **kwargs):
        raise AssertionError("an aid file was read while serving /api/studies")

    monkeypatch.setattr(routes, "load_aids", refuse)
    studies = by_id(api.client.get("/api/studies").json())
    assert studies["hints_demo"]["conditions"][0]["aid_source"] != "none"


def test_demo_list_is_public_and_describes_each_study(api: Api) -> None:
    response = api.client.get("/api/studies")
    assert response.status_code == 200
    studies = by_id(response.json())
    assert set(studies) == {"strategy_demo", "hints_demo"}
    hints = studies["hints_demo"]
    assert hints["design"] == "between" and hints["mode"] == "demo"
    assert hints["title"] and hints["research_question"]
    assert [(c["name"], c["aided"], c["aid_source"], c["label"]) for c in hints["conditions"]] == [
        ("hint", True, "ai", "AI-written hint"),
        ("no_hint", False, "none", "No aid"),
    ]
    strategy = studies["strategy_demo"]
    assert strategy["design"] == "within"
    assert [c["name"] for c in strategy["conditions"]] == ["aided", "unaided"]
    assert strategy["conditions"][0]["label"].endswith("strategy")


def test_session_counts_by_participant_type(api: Api) -> None:
    empty = by_id(api.client.get("/api/studies").json())["strategy_demo"]["sessions"]
    assert empty == dict.fromkeys(("human", "human_demo", "bot", "llm_agent", "simulated"), 0)
    for pid in ("a", "b"):
        assert api.start(participant_id=pid).status_code == 201
    assert api.start("hints_demo", participant_id="c").status_code == 201
    with api.db() as db, db.begin():
        row = db.query(StudySession).filter_by(participant_id="b").one()
        row.participant_type = "bot"
    studies = by_id(api.client.get("/api/studies").json())
    assert studies["strategy_demo"]["sessions"] == {
        "human": 0,
        "human_demo": 1,
        "bot": 1,
        "llm_agent": 0,
        "simulated": 0,
    }
    assert studies["hints_demo"]["sessions"]["human_demo"] == 1


def test_about_in_demo(api: Api) -> None:
    body = api.client.get("/api/about").json()
    assert set(body) == {"version", "mode", "data_policy", "source_url", "engine_commit"}
    assert body["mode"] == "demo" and body["engine_commit"] == "abc123"
    assert body["version"] == api.settings.app_version
    assert body["source_url"].startswith("https://")
    assert "demo" in body["data_policy"]
    assert "deleted after 24 hours" in body["data_policy"]


def test_a_token_is_not_needed_in_demo_even_if_one_is_set(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    api = build_api(tmp_path, monkeypatch, researcher_token=TOKEN)
    assert api.client.get("/api/studies").status_code == 200


def test_nothing_secret_is_returned(api: Api) -> None:
    started = api.start(participant_id="secret-person-id")
    token = started.json()["token"]
    text = api.client.get("/api/studies").text + api.client.get("/api/about").text
    assert "secret-person-id" not in text and token not in text
    check_no_answer_keys(api.client.get("/api/studies").json())
    check_no_answer_keys(api.client.get("/api/about").json())
    assert "token" not in text.lower() and "database" not in text.lower()
    assert "sqlite" not in text


# Live mode and the token --------------------------------------------------------------


def test_live_list_needs_the_token(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    api = live_api(tmp_path, monkeypatch, TOKEN)
    assert api.client.get("/api/studies").status_code == 401
    wrong = api.client.get("/api/studies", headers={"X-Researcher-Token": "nope"})
    assert wrong.status_code == 401
    assert "detail" in wrong.json() and TOKEN not in wrong.text
    # a participant's bearer token is not the researcher token
    assert api.client.get("/api/studies", headers=auth(TOKEN)).status_code == 401
    ok = api.client.get("/api/studies", headers=HEADER)
    assert ok.status_code == 200
    assert {s["mode"] for s in ok.json()["studies"]} == {"live"}


def test_live_without_a_configured_token_refuses_everyone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # alembic's logging setup (run by build_api) disables loggers that already exist, so
    # re-enable api.main's logger once the database is built
    root = make_live_root(tmp_path, "strategy_demo.yaml")
    base = build_api(tmp_path, monkeypatch)
    logger = logging.getLogger("api.main")
    logger.disabled = False
    records: list[str] = []

    class Collect(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            records.append(record.getMessage())

    logger.addHandler(Collect())
    settings = Settings(
        _env_file=None,
        database_url=base.url,
        study_configs="config/strategy_demo.yaml",
        study_root=str(root),
        completion_secret=COMPLETION_SECRET,
    )
    app = create_app(settings)
    api = base
    api.client = TestClient(app)
    assert any("RESEARCHER_TOKEN is not set" in r for r in records)
    assert api.client.get("/api/studies").status_code == 401
    assert api.client.get("/api/studies", headers={"X-Researcher-Token": ""}).status_code == 401
    assert api.client.get("/api/studies", headers=HEADER).status_code == 401


def test_live_about_is_public_and_says_live(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    api = live_api(tmp_path, monkeypatch, TOKEN)
    body = api.client.get("/api/about").json()
    assert body["mode"] == "live" and "live" in body["data_policy"]
    assert TOKEN not in json.dumps(body)


def test_the_token_is_never_logged_or_shown(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.DEBUG):
        api = live_api(tmp_path, monkeypatch, TOKEN)
        api.client.get("/api/studies", headers=HEADER)
        api.client.get("/api/studies", headers={"X-Researcher-Token": "wrong"})
    assert TOKEN not in caplog.text
    assert TOKEN not in repr(api.settings) and TOKEN not in str(api.settings)


def test_the_token_is_compared_in_constant_time(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from api import routes_studies

    calls: list[tuple[bytes, bytes]] = []
    real = routes_studies.secrets.compare_digest
    monkeypatch.setattr(
        routes_studies.secrets,
        "compare_digest",
        lambda a, b: calls.append((a, b)) or real(a, b),
    )
    api = live_api(tmp_path, monkeypatch, TOKEN)
    api.client.get("/api/studies", headers={"X-Researcher-Token": "wrong"})
    assert calls and calls[-1][0] == b"wrong"


def test_non_ascii_token_header_is_a_401_not_a_crash(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    api = live_api(tmp_path, monkeypatch, TOKEN)
    response = api.client.get("/api/studies", headers={"X-Researcher-Token": "tökén".encode()})
    assert response.status_code == 401


# OpenAPI ------------------------------------------------------------------------------


def test_openapi_documents_both_routes(api: Api) -> None:
    spec = api.client.get("/openapi.json").json()
    studies = spec["paths"]["/api/studies"]["get"]
    assert "401" in studies["responses"] and studies["security"]
    assert "researcher" in studies["tags"]
    assert "/api/about" in spec["paths"]
    assert "StudySummary" in spec["components"]["schemas"]


# Blank and short tokens ---------------------------------------------------------------


def _live_app_with(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, token: str):
    root = make_live_root(tmp_path, "strategy_demo.yaml")
    base = build_api(tmp_path, monkeypatch)
    logger = logging.getLogger("api.main")
    logger.disabled = False  # alembic's logging setup (in build_api) disables it
    records: list[str] = []

    class Collect(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            records.append(record.getMessage())

    handler = Collect()
    logger.addHandler(handler)
    try:
        settings = Settings(
            _env_file=None,
            database_url=base.url,
            study_configs="config/strategy_demo.yaml",
            study_root=str(root),
            researcher_token=token,
            completion_secret=COMPLETION_SECRET,
        )
        app = create_app(settings)
    finally:
        logger.removeHandler(handler)
    return TestClient(app), records


@pytest.mark.parametrize("blank", ["", "   ", "\t\n"])
def test_blank_token_is_unset(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, blank: str) -> None:
    assert (
        Settings(_env_file=None, database_url="sqlite://", researcher_token=blank).researcher_token
        is None
    )
    client, records = _live_app_with(tmp_path, monkeypatch, blank)
    assert any("RESEARCHER_TOKEN is not set" in r for r in records)
    for header in (blank, "   ", TOKEN, ""):
        response = client.get("/api/studies", headers={"X-Researcher-Token": header})
        assert response.status_code == 401
    assert client.get("/api/studies").status_code == 401


@pytest.mark.parametrize("short", ["Zq7!", "x7Q" * 5, "  " + "y" * 10 + "  "])
def test_short_token_stops_startup_without_showing_it(short: str) -> None:
    with pytest.raises(ValidationError) as caught:
        Settings(_env_file=None, database_url="sqlite://", researcher_token=short)
    text = str(caught.value)
    assert "at least 16 characters" in text and short.strip() not in text


def test_a_token_is_stripped_and_a_good_one_works(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, records = _live_app_with(tmp_path, monkeypatch, f"  {TOKEN}  ")
    assert not any("RESEARCHER_TOKEN" in r for r in records)
    assert client.get("/api/studies", headers=HEADER).status_code == 200


def test_401_names_the_scheme(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    api = live_api(tmp_path, monkeypatch, TOKEN)
    response = api.client.get("/api/studies")
    assert response.headers["www-authenticate"] == "X-Researcher-Token"
