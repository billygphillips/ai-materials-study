"""Scripted bots through the API: the agent route, labels, quality flags, determinism and the
demo dataset builder. The batch tests are the CI check that bots, labels and flags still agree
(a few seconds: a virtual clock means bots do not wait)."""

import json
import logging
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from agents.harness import (
    BOT_KINDS,
    DemoDatasetError,
    build_demo_dataset,
    make_app,
    run_batch,
    session_reports,
)
from agents.scripted_bots import BotError, run_bot
from api.models import ResponseRow, StudySession
from api.settings import Settings
from tests.test_api_participant import START, auth, check_response

TOKEN = "a-long-agent-token-for-tests-0123456789"
H = {"X-Agent-Token": TOKEN}
STUDIES = ["strategy_demo", "hints_demo"]


@pytest.fixture
def bots(tmp_path: Path):
    return make_app(f"sqlite:///{tmp_path / 'bots.db'}", agent_token=TOKEN)


def by_kind(reports, runs):
    lookup = {r.participant_id: r for r in reports}
    out: dict[str, list] = {}
    for run in runs:
        out.setdefault(run.kind, []).append(lookup[run.participant_id])
    return out


# The setting -----------------------------------------------------------------------------


def make_settings(**kw) -> Settings:
    return Settings(_env_file=None, database_url="sqlite://", **kw)


def test_agent_token_is_a_stripped_secret_with_a_minimum_length() -> None:
    assert make_settings().agent_token is None
    assert make_settings(agent_token="   ").agent_token is None  # blank means unset
    padded = make_settings(agent_token=f"  {TOKEN}  ")
    assert padded.agent_token.get_secret_value() == TOKEN
    assert TOKEN not in repr(padded) and TOKEN not in str(padded)
    with pytest.raises(ValueError) as error:
        make_settings(agent_token="too-short")
    assert "AGENT_TOKEN" in str(error.value) and "too-short" not in str(error.value)


def test_the_researcher_token_message_still_names_its_variable() -> None:
    with pytest.raises(ValueError, match="RESEARCHER_TOKEN is too short"):
        make_settings(researcher_token="short")


# The route ---------------------------------------------------------------------------------


def start(client: TestClient, headers=None, study="strategy_demo", **body):
    return client.post(
        f"/api/agent/studies/{study}/sessions", json={**START, **body}, headers=headers or {}
    )


def test_agent_routes_refuse_everyone_when_no_token_is_set(tmp_path: Path) -> None:
    api = make_app(f"sqlite:///{tmp_path / 'x.db'}")
    api.app.state.settings.agent_token = None
    for headers in ({}, {"X-Agent-Token": ""}, {"X-Agent-Token": "anything-at-all-1234567"}):
        response = start(api.client, headers)
        assert response.status_code == 401
        check_response(response)
        assert response.headers["www-authenticate"] == "X-Agent-Token"


def test_wrong_missing_and_researcher_tokens_are_refused(bots, tmp_path: Path) -> None:
    for headers in ({}, {"X-Agent-Token": TOKEN + "x"}, {"X-Researcher-Token": TOKEN}):
        assert start(bots.client, headers).status_code == 401
    # a researcher token is a different secret: it opens nothing here
    bots.app.state.settings.researcher_token = type(bots.app.state.settings.agent_token)(
        "researcher-token-0123456789"
    )
    assert start(bots.client, {"X-Agent-Token": "researcher-token-0123456789"}).status_code == 401
    assert bots.client.get("/api/studies").status_code == 200  # demo copy: list is public
    with Session(bots.app.state.engine) as db:
        assert db.scalars(select(StudySession)).first() is None  # nothing was created


def test_agent_token_is_compared_in_constant_time(bots, monkeypatch) -> None:
    from api import routes_agent

    calls = []
    real = routes_agent.secrets.compare_digest
    monkeypatch.setattr(
        routes_agent.secrets,
        "compare_digest",
        lambda a, b: calls.append(1) or real(a, b),
    )
    start(bots.client, {})  # even a missing token costs a comparison
    start(bots.client, H)
    assert len(calls) == 2


def test_the_token_is_never_logged(bots, caplog) -> None:
    with caplog.at_level(logging.DEBUG):
        start(bots.client, {"X-Agent-Token": "wrong-token-0123456789"})
        start(bots.client, H)
    assert "wrong-token-0123456789" not in caplog.text and TOKEN not in caplog.text


def test_agent_sessions_are_labelled_bot_and_the_participant_route_cannot_make_one(bots) -> None:
    response = start(bots.client, H)
    assert response.status_code == 201
    check_response(response)
    human = bots.client.post(
        "/api/studies/strategy_demo/sessions", json={**START, "participant_id": "h1"}
    )
    # the participant route has no way to ask for a label
    assert (
        bots.client.post(
            "/api/studies/strategy_demo/sessions",
            json={**START, "participant_id": "h2", "participant_type": "bot"},
        ).status_code
        == 422
    )
    with Session(bots.app.state.engine) as db:
        types = {r.participant_id: r.participant_type for r in db.scalars(select(StudySession))}
    assert types == {"p1": "bot", "h1": "human_demo"}
    assert human.status_code == 201
    # an agent id may repeat (bots are not people)
    assert start(bots.client, H).status_code == 201


def test_agent_advance_needs_both_tokens_and_an_agent_session(bots) -> None:
    agent = start(bots.client, H).json()
    human = bots.client.post(
        "/api/studies/strategy_demo/sessions", json={**START, "participant_id": "h1"}
    ).json()
    body = {"revision": agent["revision"], "payload": {"consent": True}}
    url = "/api/agent/session/advance"
    # session token alone, agent token alone, wrong agent token
    assert bots.client.post(url, json=body, headers=auth(agent["token"])).status_code == 401
    assert bots.client.post(url, json=body, headers=H).status_code == 401
    wrong = {**auth(agent["token"]), "X-Agent-Token": "nope-nope-nope-nope-1"}
    assert bots.client.post(url, json=body, headers=wrong).status_code == 401
    # a person's session cannot be driven through the agent door
    hb = {"revision": human["revision"], "payload": {"consent": True}}
    refused = bots.client.post(url, json=hb, headers={**auth(human["token"]), **H})
    assert refused.status_code == 403
    check_response(refused)
    assert (
        bots.client.get("/api/agent/session", headers={**auth(human["token"]), **H}).status_code
        == 403
    )
    # the right pair works, and resuming gives the same state
    ok = bots.client.post(url, json=body, headers={**auth(agent["token"]), **H})
    assert ok.status_code == 200
    check_response(ok)
    resumed = bots.client.get("/api/agent/session", headers={**auth(agent["token"]), **H})
    assert resumed.json() == ok.json()


def test_agents_never_receive_answer_keys(bots) -> None:
    """Every response a whole bot session produces is free of answer keys."""
    seen: list[dict] = []
    real_post = bots.client.post

    def spy(*args, **kwargs):
        response = real_post(*args, **kwargs)
        check_response(response)
        seen.append(response.json())
        return response

    bots.client.post = spy  # type: ignore[method-assign]
    run = run_batch(bots, "strategy_demo", {"attentive": 1})[0]
    assert run.status == "complete" and len(seen) > 20
    assert not any('"answer' in json.dumps(body) for body in seen)


def test_declared_bots_need_the_agent_token(bots) -> None:
    with pytest.raises(BotError, match="needs the agent token"):
        run_bot(bots.client, "strategy_demo", "attentive", index=0, seed=1, clock=bots.clock)
    with pytest.raises(BotError, match="HTTP 401") as error:
        run_bot(
            bots.client,
            "strategy_demo",
            "attentive",
            index=0,
            seed=1,
            clock=bots.clock,
            agent_token="not-the-token-0123456789",
        )
    assert "not-the-token" not in str(error.value)


def test_agent_starts_are_rate_limited(bots) -> None:
    bots.app.state.settings.agent_starts_per_hour = 2
    codes = [start(bots.client, H, participant_id=f"a{i}").status_code for i in range(3)]
    assert codes == [201, 201, 429]


def test_agent_sessions_count_towards_the_study_cap(bots) -> None:
    from engine.config import Caps

    loaded = bots.app.state.studies["strategy_demo"]
    object.__setattr__(loaded.config, "caps", Caps(max_sessions=1, starts_per_ip_per_hour=20))
    assert start(bots.client, H, participant_id="a").status_code == 201
    assert start(bots.client, H, participant_id="b").status_code == 409


# The batch: what the quality flags caught ---------------------------------------------------


@pytest.mark.parametrize("study", STUDIES)
def test_each_bot_kind_gets_its_label_and_its_flags(study: str, tmp_path: Path) -> None:
    api = make_app(f"sqlite:///{tmp_path / 'b.db'}", agent_token=TOKEN)
    runs = run_batch(api, study, dict.fromkeys(BOT_KINDS, 3), seed=7)
    kinds = by_kind(session_reports(api, study), runs)

    for report in kinds["attentive"]:
        assert report.participant_type == "bot" and report.status == "complete"
        assert report.flags == () and report.bot_flag_score == 0 and not report.excluded
    for report in kinds["inattentive"]:
        assert report.participant_type == "bot" and report.status == "complete"
        assert report.flags == ("attention_failed",)
        assert report.reasons == ("failed_attention_item",)
    for report in kinds["too_fast"]:
        assert report.participant_type == "bot" and report.status == "complete"
        assert report.flags == ("too_fast",) and report.excluded
    for report in kinds["quitter"]:
        assert report.participant_type == "bot" and report.status == "in_progress"
        assert report.reasons == ("incomplete_session",)
    # The undeclared bot says "human" (the demo label) and only the flags give it away.
    for report in kinds["undeclared"]:
        assert report.participant_type == "human_demo"
        assert set(report.flags) == {
            "attention_failed",
            "too_fast",
            "uniform_timing",
            "honeypot_filled",
            "paste",
        }
        assert report.bot_flag_score >= 2 and "bot_flag_score_at_least" in report.reasons
    # declared bots are the only rows labelled bot
    labels = [r.participant_type for rs in kinds.values() for r in rs]
    assert labels.count("bot") == 12 and labels.count("human_demo") == 3


def test_bots_go_through_the_same_scoring(bots) -> None:
    """Items are scored by the server: every scored response has a correct flag and a time."""
    run_batch(bots, "strategy_demo", {"attentive": 2}, seed=3)
    with Session(bots.app.state.engine) as db:
        rows = list(
            db.scalars(
                select(ResponseRow).where(
                    ResponseRow.kind == "item", ResponseRow.is_attention.is_(False)
                )
            )
        )
    assert rows and all(r.correct is not None and r.response_ms >= 4000 for r in rows)


def test_a_seed_gives_the_same_bots_and_another_seed_does_not(tmp_path: Path) -> None:
    """The bots' own choices (timing, who quits) repeat; the server's random item order may not."""

    def play(name: str, seed: int):
        api = make_app(f"sqlite:///{tmp_path / name}", agent_token=TOKEN)
        runs = run_batch(api, "strategy_demo", dict.fromkeys(BOT_KINDS, 1), seed=seed)
        with Session(api.app.state.engine) as db:
            times = db.execute(
                select(StudySession.participant_id, ResponseRow.response_ms)
                .join(ResponseRow, ResponseRow.session_id == StudySession.id)
                .where(ResponseRow.kind == "item")
                .order_by(StudySession.participant_id, ResponseRow.step_index)
            ).all()
        return [(r.kind, r.participant_id, r.status, r.items_answered) for r in runs], [
            tuple(t) for t in times
        ]

    first = play("a.db", 5)
    assert first == play("b.db", 5)
    assert first != play("c.db", 6)


def test_bot_timings_come_from_the_virtual_clock(bots) -> None:
    before = bots.clock.now()
    run_batch(bots, "strategy_demo", {"attentive": 1})
    assert (bots.clock.now() - before).total_seconds() > 60  # minutes passed, none waited


# The demo dataset --------------------------------------------------------------------------


def test_demo_dataset_has_simulated_people_and_bots_with_the_right_labels(tmp_path: Path) -> None:
    url = f"sqlite:///{tmp_path / 'demo.db'}"
    summary = build_demo_dataset(url, n_simulated=8, bots_per_kind=1)
    assert set(summary) == set(STUDIES)
    for counts in summary.values():
        assert counts == {"simulated": 8, "bot": 4, "human_demo": 1}
    # reopen it as the demo copy would: the studies list shows the counts by type
    api = make_app(url, unlimited_starts=True)
    studies = {s["study_id"]: s for s in api.client.get("/api/studies").json()["studies"]}
    assert studies["strategy_demo"]["sessions"] == {
        "human": 0,
        "human_demo": 1,
        "bot": 4,
        "llm_agent": 0,
        "simulated": 8,
    }


def test_a_refused_file_is_left_byte_for_byte_unchanged(tmp_path: Path) -> None:
    path = tmp_path / "demo.db"
    build_demo_dataset(
        f"sqlite:///{path}", n_simulated=2, bots_per_kind=1, configs=["config/strategy_demo.yaml"]
    )
    before = path.read_bytes()
    with pytest.raises(DemoDatasetError, match="already holds sessions"):
        build_demo_dataset(f"sqlite:///{path}", n_simulated=2, bots_per_kind=1)  # both studies
    assert path.read_bytes() == before


def test_two_demo_dataset_builds_are_identical(tmp_path: Path) -> None:
    import sqlite3

    def dump(name: str) -> list[str]:
        path = tmp_path / name
        build_demo_dataset(f"sqlite:///{path}", n_simulated=4, bots_per_kind=1, seed=2)
        con = sqlite3.connect(path)
        sessions = (
            "SELECT participant_id, participant_type, cell_id, seed, status, revision, "
            "created_at, ended_at, state FROM sessions ORDER BY study_id, participant_id"
        )
        responses = (
            "SELECT s.participant_id, r.step_index, r.kind, r.item_id, r.chosen_option, "
            "r.correct, r.response_ms, r.events, r.honeypot, r.recorded_at FROM responses r "
            "JOIN sessions s ON s.id = r.session_id "
            "ORDER BY s.study_id, s.participant_id, r.step_index"
        )
        return [repr(row) for q in (sessions, responses) for row in con.execute(q)]

    assert dump("a.db") == dump("b.db")


def test_participant_routes_refuse_agent_sessions(bots) -> None:
    agent = start(bots.client, H).json()
    headers = auth(agent["token"])
    body = {"revision": agent["revision"], "payload": {"consent": True}}
    for response in (
        bots.client.get("/api/session", headers=headers),
        bots.client.get("/api/session/explain", headers=headers),
        bots.client.post("/api/session/advance", json=body, headers=headers),
    ):
        assert response.status_code == 403
        check_response(response)
    # and the agent door still works for it
    assert bots.client.get("/api/agent/session", headers={**headers, **H}).status_code == 200


def test_demo_dataset_builder_refuses_bad_targets(tmp_path: Path) -> None:
    with pytest.raises(DemoDatasetError, match="not SQLite"):
        build_demo_dataset("postgresql+psycopg://user:secret@host/db")
    url = f"sqlite:///{tmp_path / 'demo.db'}"
    build_demo_dataset(url, n_simulated=2, bots_per_kind=1)
    with pytest.raises(DemoDatasetError, match="already holds sessions"):
        build_demo_dataset(url, n_simulated=2, bots_per_kind=1)


def test_demo_dataset_builder_never_leaves_the_environment_changed(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setenv("DATABASE_URL", "sqlite:///elsewhere.db")
    monkeypatch.setenv("STUDY_CONFIGS", "config/strategy_demo.yaml")
    build_demo_dataset(f"sqlite:///{tmp_path / 'd.db'}", n_simulated=2, bots_per_kind=1)
    import os

    assert os.environ["DATABASE_URL"] == "sqlite:///elsewhere.db"
    assert os.environ["STUDY_CONFIGS"] == "config/strategy_demo.yaml"
    assert not (tmp_path / "elsewhere.db").exists() and not Path("elsewhere.db").exists()


def test_demo_dataset_refuses_a_live_study(tmp_path: Path) -> None:
    import shutil

    root = tmp_path / "repo"
    shutil.copytree(Path("config"), root / "config")
    shutil.copytree(Path("materials"), root / "materials")
    shutil.copytree(Path("aids"), root / "aids")
    live = root / "config" / "strategy_demo.yaml"
    live.write_text(live.read_text().replace("mode: demo", "mode: live"))
    with pytest.raises(DemoDatasetError, match="demo only"):
        build_demo_dataset(
            f"sqlite:///{tmp_path / 'd.db'}", configs=["config/strategy_demo.yaml"], study_root=root
        )


# The command line ---------------------------------------------------------------------------


def test_cli_bots_prints_labels_and_flags(capsys) -> None:
    from cli.__main__ import main

    assert main(["bots", "config/hints_demo.yaml", "--n", "5"]) == 0
    out = capsys.readouterr().out
    assert "attentive   bot" in out and "undeclared  human_demo" in out
    assert "honeypot_filled" in out


def test_agent_start_limit_is_stricter_for_a_live_study_unless_set() -> None:
    from api.settings import Settings

    default = Settings(_env_file=None, database_url="sqlite://")
    assert default.agent_start_limit("demo") == 500
    assert default.agent_start_limit("live") == 60
    set_by_hand = Settings(_env_file=None, database_url="sqlite://", agent_starts_per_hour=7)
    assert set_by_hand.agent_start_limit("demo") == set_by_hand.agent_start_limit("live") == 7


def test_a_live_study_uses_the_live_agent_limit(bots) -> None:
    loaded = bots.app.state.studies["strategy_demo"]
    object.__setattr__(loaded.config, "mode", "live")
    seen: list[int] = []
    allow = bots.app.state.start_limiter.allow
    bots.app.state.start_limiter.allow = lambda key, limit: seen.append(limit) or allow(key, limit)
    start(bots.client, H, participant_id="live-a")
    assert seen == [60]


def test_a_file_that_is_not_a_database_is_refused_and_left_alone(tmp_path: Path) -> None:
    path = tmp_path / "notes.db"
    path.write_text("this is a text file, not a database\n" * 20)
    before = path.read_bytes()
    with pytest.raises(DemoDatasetError, match="not an empty SQLite database"):
        build_demo_dataset(f"sqlite:///{path}", n_simulated=2, bots_per_kind=1)
    assert path.read_bytes() == before
