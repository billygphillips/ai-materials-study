"""Dashboard Setup, Data and Export (#114): token checks, never-pooled types, bundle, secrets."""

import csv
import io
import json
import zipfile
from pathlib import Path

import pytest
from sqlalchemy import select

from api import export
from api.models import ResponseRow, StudySession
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


def mark_shared(api: Api, *session_ids: str) -> None:
    with api.db() as db, db.begin():
        for sid in session_ids:
            db.get(StudySession, sid).shared_dataset = True


def fill(api: Api) -> list[str]:
    """Four sessions of the shared demo dataset (a demo copy shows only these)."""
    ids = [
        add_session(api, "visitor", OLD),
        add_session(api, "bot-1", OLD, participant_type="bot"),
        add_session(api, "bot-2", OLD, participant_type="bot", finished=False),
        add_session(api, "person", OLD, participant_type="human"),
    ]
    mark_shared(api, *ids)
    return ids


PRIVATE_ID = "jane.doe@example.com"
PRIVATE_TEXT = "my phone is 555-0100 PRIVATE-FREE-TEXT"


def add_private_visitor(api: Api) -> str:
    """Another visitor's session: a typed id, free text, scratch text and an event."""
    sid = add_session(api, PRIVATE_ID, OLD)
    with api.db() as db, db.begin():
        for r in db.scalars(select(ResponseRow).where(ResponseRow.session_id == sid)):
            r.value = PRIVATE_TEXT
            r.scratch_text = PRIVATE_TEXT
            r.honeypot = PRIVATE_TEXT
            r.events = [{"kind": "paste", "at": "2026-01-01T00:00:00+00:00"}]
    return sid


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
    snapshot = json.loads(files["config_snapshot.json"])
    questions = snapshot["flow"]["comprehension_check"]["questions"]
    assert all(q["answer"] == export.WITHHELD for q in questions)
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


# Privacy on a demo copy -------------------------------------------------------------------


def test_demo_copy_never_exports_or_lists_another_visitors_session(api: Api) -> None:
    fill(api)
    private = add_private_visitor(api)
    export_response = api.client.get("/api/studies/strategy_demo/export")  # no token
    files = read_zip(export_response.content)
    data_text = json.dumps(api.client.get("/api/studies/strategy_demo/data").json())
    for text in ("\n".join(files.values()), data_text):
        for secret in (PRIVATE_ID, "PRIVATE-FREE-TEXT", "555-0100", private):
            assert secret not in text
    sessions = rows(files["sessions.csv"])
    assert len(sessions) == 4 and all(s["shared_dataset"] == "true" for s in sessions)
    assert json.loads(files["provenance.json"])["scope"] == "shared_dataset_only"
    assert "shared demo dataset only" in files["README.txt"]
    # the data page counts only the shared sessions too
    by_type = {r["participant_type"]: r for r in json.loads(data_text)["sessions"]}
    assert sum(r["total"] for r in by_type.values()) == 4


def test_live_copy_exports_every_session_with_the_token(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    live = live_api(tmp_path, monkeypatch, "researcher-secret-for-tests")
    started = live.client.post(
        "/api/studies/strategy_demo/sessions",
        json={"participant_id": "live-person-17", "experiment_id": "e1"},
    )
    assert started.status_code == 201
    files = read_zip(live.client.get("/api/studies/strategy_demo/export", headers=HEADER).content)
    assert "live-person-17" in files["sessions.csv"]
    assert json.loads(files["provenance.json"])["scope"] == "all_sessions"
    data = live.client.get("/api/studies/strategy_demo/data", headers=HEADER).json()
    assert sum(r["total"] for r in data["sessions"]) == 1


# Secrets and formulas -----------------------------------------------------------------------


def test_comprehension_answer_keys_are_withheld_for_current_and_older_configs() -> None:
    config, _ = load_config(ROOT / "config/strategy_demo.yaml")
    answers = {q.answer for q in config.flow.comprehension_check.questions}
    assert answers
    older = type(config).model_validate(config.model_dump(mode="json"))  # as stored per version
    for candidate in (config, older):
        snapshot = export.redacted_config(candidate)
        questions = snapshot["flow"]["comprehension_check"]["questions"]
        assert [q["answer"] for q in questions] == [export.WITHHELD] * len(questions)


def test_formula_like_text_gets_a_leading_apostrophe(api: Api) -> None:
    ids = fill(api)
    with api.db() as db, db.begin():
        row = db.scalars(select(ResponseRow).where(ResponseRow.session_id == ids[0])).first()
        row.value = '=HYPERLINK("http://x","y")'
        row.scratch_text = "-2+3"
        row.honeypot = "@SUM(A1)"
        db.get(StudySession, ids[0]).participant_id = "+cmd"
        key = row.step_index
    files = read_zip(api.client.get("/api/studies/strategy_demo/export").content)
    got = next(
        r
        for r in rows(files["responses.csv"])
        if r["session_id"] == ids[0] and r["step_index"] == str(key)
    )
    assert got["value"] == '\'=HYPERLINK("http://x","y")'
    assert got["scratch_text"] == "'-2+3" and got["honeypot"] == "'@SUM(A1)"
    assert any(s["participant_id"] == "'+cmd" for s in rows(files["sessions.csv"]))
    assert "leading apostrophe" in " ".join(files["README.txt"].split())
    assert export._cell(-3) == "-3" and export._cell("plain") == "plain"  # numbers untouched


def test_dictionary_separator_matches_the_csv(api: Api) -> None:
    dictionary = export.data_dictionary_markdown()
    for name in ("exclusion_reasons", "quality_flags"):
        line = next(x for x in dictionary.splitlines() if x.startswith(f"| `{name}`"))
        assert f"separated by '{export.SEP.replace('|', chr(92) + '|')}'" in line
    assert export.SEP == " | "
    fill(api)
    with api.db() as db:
        judged = next(export.iter_judged(db, "strategy_demo", shared_only=True))
        two = judged.verdict.model_copy(update={"reasons": ("one: a", "two: b")})
        row = export._session_row(export.Judged(judged.row, judged.state, two))
    assert row["exclusion_reasons"] == "one: a | two: b"


# Load limits ----------------------------------------------------------------------------------


def test_only_one_data_page_or_export_at_a_time(api: Api) -> None:
    from api import routes_dashboard

    assert routes_dashboard._read_lock.acquire(blocking=False)
    try:
        for route in ("data", "export"):
            response = api.client.get(f"/api/studies/strategy_demo/{route}")
            assert response.status_code == 503 and response.headers["retry-after"] == "5"
    finally:
        routes_dashboard._read_lock.release()
    assert api.client.get("/api/studies/strategy_demo/data").status_code == 200  # lock freed


def test_setup_is_cached_and_does_not_use_the_data_allowance(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from api import routes_dashboard

    limited = build_api(tmp_path, monkeypatch, reads_per_hour=1)
    url = "/api/studies/strategy_demo/setup"
    calls: list[int] = []
    real = routes_dashboard._setup
    monkeypatch.setattr(routes_dashboard, "_setup", lambda *a: calls.append(1) or real(*a))
    bodies = [limited.client.get(url) for _ in range(5)]
    assert [b.status_code for b in bodies] == [200] * 5
    assert len({b.text for b in bodies}) == 1 and len(calls) == 1  # worked out once
    # The Data allowance (one an hour here) is still whole.
    assert limited.client.get("/api/studies/strategy_demo/data").status_code == 200
    assert limited.client.get("/api/studies/strategy_demo/data").status_code == 429


def test_a_busy_refusal_does_not_use_the_read_allowance(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from api import routes_dashboard

    limited = build_api(tmp_path, monkeypatch, reads_per_hour=1)
    assert routes_dashboard._read_lock.acquire(blocking=False)
    try:
        for _ in range(3):
            assert limited.client.get("/api/studies/strategy_demo/data").status_code == 503
    finally:
        routes_dashboard._read_lock.release()
    assert limited.client.get("/api/studies/strategy_demo/data").status_code == 200
    assert limited.client.get("/api/studies/strategy_demo/data").status_code == 429


def test_researcher_reads_on_a_live_copy_are_not_limited_per_address(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    live = live_api(tmp_path, monkeypatch, "researcher-secret-for-tests")
    live.settings.reads_per_hour = 1
    for route in ("data", "export", "data"):
        response = live.client.get(f"/api/studies/strategy_demo/{route}", headers=HEADER)
        assert response.status_code == 200, route
    # Still locked: one data page or export at a time.
    from api import routes_dashboard

    assert routes_dashboard._read_lock.acquire(blocking=False)
    try:
        busy = live.client.get("/api/studies/strategy_demo/data", headers=HEADER)
        assert busy.status_code == 503
    finally:
        routes_dashboard._read_lock.release()
    # And the token is still needed.
    assert live.client.get("/api/studies/strategy_demo/data").status_code == 401


def test_data_and_export_are_rate_limited_per_address(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    limited = build_api(tmp_path, monkeypatch, reads_per_hour=2)
    assert limited.client.get("/api/studies/strategy_demo/data").status_code == 200
    assert limited.client.get("/api/studies/strategy_demo/export").status_code == 200
    assert limited.client.get("/api/studies/strategy_demo/export").status_code == 429
    assert limited.client.get("/api/studies/strategy_demo/data").status_code == 429
