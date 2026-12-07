"""Dashboard Setup, Data and Export (#114): token checks, never-pooled types, bundle, secrets."""

import csv
import io
import json
import zipfile
from pathlib import Path

import pytest
from sqlalchemy import select

from api import export
from api.models import StudySession
from engine.config import config_hash, load_config
from engine.state import Response
from tests.session_builders import ROOT
from tests.test_api_participant import Api, build_api
from tests.test_api_studies import HEADER, live_api
from tests.test_demo_cleanup import OLD, add_session

ROUTES = ("setup", "data", "export")


@pytest.fixture
def api(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Api:
    return build_api(tmp_path, monkeypatch, GIT_COMMIT="abc123")


def fill(api: Api) -> None:
    add_session(api, "visitor", OLD)
    add_session(api, "bot-1", OLD, participant_type="bot")
    add_session(api, "bot-2", OLD, participant_type="bot", finished=False)
    add_session(api, "person", OLD, participant_type="human")


def read_zip(data: bytes) -> dict[str, str]:
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        assert z.testzip() is None
        return {n: z.read(n).decode() for n in z.namelist()}


def rows(text: str) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO(text)))


# Tokens ---------------------------------------------------------------------------------


@pytest.mark.parametrize("route", ROUTES)
def test_live_copy_needs_the_researcher_token(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, route: str
) -> None:
    live = live_api(tmp_path, monkeypatch, "researcher-secret-for-tests")
    url = f"/api/studies/strategy_demo/{route}"
    assert live.client.get(url).status_code == 401
    assert live.client.get(url, headers={"X-Researcher-Token": "wrong"}).status_code == 401
    assert live.client.get(url, headers=HEADER).status_code == 200


@pytest.mark.parametrize("route", ROUTES)
def test_demo_copy_is_open_and_unknown_study_is_404(api: Api, route: str) -> None:
    assert api.client.get(f"/api/studies/strategy_demo/{route}").status_code == 200
    assert api.client.get(f"/api/studies/nope/{route}").status_code == 404


# Setup ----------------------------------------------------------------------------------


def test_setup_summarises_the_config_and_validates_it(api: Api) -> None:
    body = api.client.get("/api/studies/strategy_demo/setup").json()
    config, _ = load_config(ROOT / "config/strategy_demo.yaml")
    assert body["config_hash"] == config_hash(config)
    assert body["version"] == config.version and body["mode"] == "demo"
    assert body["validation"] == {"ok": True, "errors": [], "warnings": []}
    assert [t["task_type"] for t in body["task_types"]] == list(config.design.task_types)
    assert all(t["scored_items"] > 0 and t["aids"] > 0 for t in body["task_types"])
    assert body["materials_fake"] is True
    assert body["caps"]["max_sessions"] == config.caps.max_sessions
    assert [c["label"] for c in body["conditions"]] == ["AI-written strategy", "No aid"]
    assert body["flow"][0]["kind"] == "consent" and body["flow"][-1]["kind"] == "complete"
    assert "failed_attention_item" in body["exclusions"]
    assert body["planned_n"] == config.analysis.planned_n


def test_setup_reports_a_broken_materials_file(api: Api, tmp_path: Path) -> None:
    root = tmp_path / "broken"
    for folder in ("config", "materials", "aids"):
        (root / folder).mkdir(parents=True)
        for path in (ROOT / folder).iterdir():
            if path.is_file():
                (root / folder / path.name).write_bytes(path.read_bytes())
    api.app.state.settings = api.settings.model_copy(update={"study_root": str(root)})
    (root / "aids/demo_strategies_v1.jsonl").write_text("not json\n")
    body = api.client.get("/api/studies/strategy_demo/setup").json()
    assert body["validation"]["ok"] is False and body["validation"]["errors"]


# Data -----------------------------------------------------------------------------------


def test_data_is_empty_without_sessions(api: Api) -> None:
    body = api.client.get("/api/studies/strategy_demo/data").json()
    assert body["sessions"] == [] and body["reasons"] == [] and body["accuracy"] == []
    assert body["data"] == "demo"


def test_data_counts_each_participant_type_separately(api: Api) -> None:
    fill(api)
    body = api.client.get("/api/studies/strategy_demo/data").json()
    by_type = {r["participant_type"]: r for r in body["sessions"]}
    assert set(by_type) == {"human_demo", "bot", "human"}  # no pooled row
    assert by_type["bot"]["total"] == 2 and by_type["bot"]["in_progress"] == 1
    assert by_type["bot"]["complete"] == 1
    assert by_type["human"]["total"] == 1
    for row in by_type.values():
        assert row["kept"] + row["excluded"] == row["total"]
    # the unfinished bot is excluded by the incomplete-session rule
    assert {
        "participant_type": "bot",
        "kind": "exclusion",
        "name": "incomplete_session",
        "sessions": 1,
    } in body["reasons"]
    # accuracy is per participant type; every row names its type, and the unfinished bot adds none
    assert {a["participant_type"] for a in body["accuracy"]} <= set(by_type)
    assert len({a["participant_type"] for a in body["accuracy"]}) >= 2
    assert {a["condition"] for a in body["accuracy"]} == {"AI-written strategy", "No aid"}
    text = json.dumps(body)
    for forbidden in ("visitor", "person", "bot-1", "token"):
        assert forbidden not in text  # no participant identifiers


# Export ---------------------------------------------------------------------------------


def test_bundle_has_every_file_and_its_headers_match_the_dictionary(api: Api) -> None:
    fill(api)
    response = api.client.get("/api/studies/strategy_demo/export")
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/zip"
    assert "attachment" in response.headers["content-disposition"]
    assert response.headers["cache-control"] == "no-store"
    files = read_zip(response.content)
    assert set(files) == {
        "sessions.csv",
        "responses.csv",
        "events.csv",
        "data_dictionary.md",
        "config_snapshot.json",
        "config_hash.txt",
        "analysis_plan.md",
        "provenance.json",
        "README.txt",
    }
    config, _ = load_config(ROOT / "config/strategy_demo.yaml")
    assert files["config_hash.txt"].strip() == config_hash(config)
    assert json.loads(files["config_snapshot.json"])["study_id"] == "strategy_demo"
    sessions = rows(files["sessions.csv"])
    assert len(sessions) == 4
    assert {s["participant_type"] for s in sessions} == {"human_demo", "bot", "human"}
    assert [c.name for c in export.SESSION_COLUMNS] == list(sessions[0])
    assert {s["excluded"] for s in sessions} == {"true", "false"}
    responses = rows(files["responses.csv"])
    assert [c.name for c in export.RESPONSE_COLUMNS] == list(responses[0])
    assert {r["session_id"] for r in responses} <= {s["session_id"] for s in sessions}
    assert any(r["correct"] == "true" for r in responses)
    assert [c.name for c in export.EVENT_COLUMNS] == list(
        csv.reader(io.StringIO(files["events.csv"])).__next__()
    )
    dictionary = files["data_dictionary.md"]
    for column in (*export.SESSION_COLUMNS, *export.RESPONSE_COLUMNS, *export.EVENT_COLUMNS):
        assert f"| `{column.name}` |" in dictionary
    prov = json.loads(files["provenance.json"])
    assert prov["git_commit"] == "abc123" and prov["config_hash"] == config_hash(config)
    assert prov["sessions_by_participant_type_and_status"]["bot"] == {
        "complete": 1,
        "in_progress": 1,
    }
    assert "never pool" in files["analysis_plan.md"].lower()
    assert "participant types are never pooled" in files["README.txt"].lower()


def test_every_column_has_a_description_from_a_model() -> None:
    for column in (*export.SESSION_COLUMNS, *export.RESPONSE_COLUMNS, *export.EVENT_COLUMNS):
        assert export.describe(column).strip()
    # response columns take their words from the engine's Response model
    assert Response.model_fields["correct"].description in export.data_dictionary_markdown()


def test_the_bundle_never_holds_a_secret(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    live = live_api(tmp_path, monkeypatch, "researcher-secret-for-tests")
    # a study-wide completion code and an allowlist in the config of the study being exported
    config = live.app.state.studies["strategy_demo"].config
    marked = config.model_copy(
        update={
            "participants": config.participants.model_copy(
                update={
                    "allowlist": ("ALLOWED-ID-123",),
                    "completion": config.participants.completion.model_copy(
                        update={"study_code": "STUDYWIDE-CODE-9"}
                    ),
                }
            )
        }
    )
    snapshot = export.redacted_config(marked)
    assert "STUDYWIDE-CODE-9" not in json.dumps(snapshot)
    assert "ALLOWED-ID-123" not in json.dumps(snapshot)
    assert snapshot["participants"]["completion"]["study_code"] == export.WITHHELD

    started = live.client.post(
        "/api/studies/strategy_demo/sessions", json={"participant_id": "p1", "experiment_id": "e1"}
    )
    assert started.status_code == 201
    session_token = started.json()["token"]
    with live.db() as db:
        token_hash = db.scalars(select(StudySession)).one().token_hash
    data = live.client.get("/api/studies/strategy_demo/export", headers=HEADER).content
    files = read_zip(data)
    blob = "\n".join(files.values())
    for secret in (
        session_token,
        token_hash,
        "researcher-secret-for-tests",
        "COMPLETION_SECRET_FOR_TESTS_0123456789",
        "token_hash",
    ):
        assert secret not in blob
    assert "completion_code" not in blob
    # the puzzles (and so their answer keys) are not exported; the config only names the file
    from engine.materials import load_items

    for item in load_items(ROOT / "materials/puzzles.yaml")[:5]:
        assert item.prompt not in blob
