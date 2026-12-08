"""Language models as participants: prompts, parsing, caps, dry runs, keys, records, comparison.

Everything here uses a fake model or an `httpx.MockTransport`: nothing touches the network and
no real key exists. The planted key is a made-up string that the tests look for everywhere."""

from __future__ import annotations

import io
import json
import logging
import random
import socket
import subprocess
import sys
import zipfile
from pathlib import Path

import httpx
import pandas as pd
import pytest
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from agents.harness import make_app
from agents.llm_participant import (
    HARD_MAX_SESSIONS,
    LlmRunError,
    RecordError,
    RunSettings,
    agent_info,
    import_run,
    load_record,
    run_sessions,
    write_record,
)
from agents.llm_prompts import (
    FIELDS_USED,
    build_step,
    parse_answers,
    parse_option,
)
from agents.llm_providers import Message, ProviderError, make_provider, read_key, redact
from analysis.compare import compare_people_and_models, comparison_frame
from api.models import ResponseRow, StudySession
from cli.__main__ import main as cli_main
from engine.state import PublicState
from tests.llm_fakes import FAKE_LABEL, FakeProvider

ROOT = Path(__file__).resolve().parent.parent
CONFIG = "config/strategy_demo.yaml"
STUDY = "strategy_demo"
PLANTED = "sk-ant-PLANTED-test-key-0123456789abcdef"
COMPREHENSION = {"q1": "C", "q2": "A", "q3": "B"}  # filled in from the config below


def comprehension_answers() -> dict[str, str]:
    from engine.config import load_config

    config, _ = load_config(ROOT / CONFIG)
    return {q.id: q.answer for q in config.flow.comprehension_check.questions}


@pytest.fixture
def api(tmp_path: Path):
    return make_app(f"sqlite:///{tmp_path / 'llm.db'}", configs=[CONFIG], unlimited_starts=True)


def run(api, provider, **settings):
    settings.setdefault("max_sessions", 1)
    return run_sessions(
        api.client,
        STUDY,
        provider,
        RunSettings(**settings),
        agent_token=api.agent_token,
        clock=api.clock,
        run_id="t",
    )


def rows(api, model=StudySession):
    with Session(api.app.state.engine) as db:
        return list(db.scalars(select(model)))


# Reading answers ---------------------------------------------------------------------------

OPTIONS = (("A", "Ann"), ("B", "Bob"), ("C", "Cy"))


def test_option_is_read_from_the_last_answer_line() -> None:
    assert parse_option("Hmm.\nANSWER: B", OPTIONS) == "B"
    assert parse_option("ANSWER: A\nOn reflection:\nANSWER: [c]", OPTIONS) == "C"
    assert parse_option("**ANSWER: Bob**", OPTIONS) == "B"
    assert parse_option("ANSWER: B) the second", OPTIONS) == "B"


@pytest.mark.parametrize(
    "reply",
    ["I think it is B", "ANSWER: D", "ANSWER: A or B", "", "answer is B", "ANSWER:"],
)
def test_unclear_replies_are_not_guessed(reply: str) -> None:
    assert parse_option(reply, OPTIONS) is None


def test_comprehension_answers_need_every_question() -> None:
    questions = (("q1", OPTIONS), ("q2", OPTIONS))
    assert parse_answers("ANSWER q1: A\nANSWER q2: C", questions) == {"q1": "A", "q2": "C"}
    assert parse_answers("ANSWER q1: A", questions) is None
    assert parse_answers("ANSWER q1: A\nANSWER q2: nope", questions) is None


# The prompt is built from what the screens get ------------------------------------------------


def test_prompt_fields_are_public_state_fields_that_the_web_screens_read() -> None:
    public = set(PublicState.model_fields)
    # The step components and the page that hands them the state.
    screens = "".join(
        p.read_text()
        for p in [*(ROOT / "web/src/screens").glob("*.jsx"), ROOT / "web/src/pages/SessionPage.jsx"]
    )
    nested = {
        "item": "PublicItem",
        "worked_example": "PublicWorkedExample",
    }
    from engine import state as engine_state

    for field in FIELDS_USED:
        top, _, leaf = field.partition(".")
        assert top in public, field
        if leaf:
            assert leaf in getattr(engine_state, nested[top]).model_fields, field
        assert (leaf or top) in screens, f"the web screens never read {field}"


def test_prompts_come_from_the_public_state_and_never_carry_a_key(api) -> None:
    start = api.client.post(
        f"/api/agent/studies/{STUDY}/sessions",
        json={"participant_id": "x", "experiment_id": "e"},
        headers={"X-Agent-Token": api.agent_token},
    ).json()
    state = start["state"]
    seen = set()
    token = start["token"]
    revision = start["revision"]
    # Walk the session with scripted answers and check every question step's prompt.
    from agents.scripted_bots import attention_choice

    comprehension = comprehension_answers()
    while state["status"] == "in_progress":
        prompt = build_step(state)
        seen.add(prompt.kind)
        if state.get("item"):
            item = state["item"]
            assert item["prompt"] in prompt.body
            for option in item["options"]:
                assert f"[{option['id']}] {option['text']}" in prompt.body
            if item.get("aid_text"):
                assert item["aid_text"] in prompt.body and item["aid_label"] in prompt.body
        if state.get("text"):
            assert state["text"] in prompt.body
        if state.get("aid_text") and prompt.kind == "aid":
            assert state["aid_text"] in prompt.body
        if state.get("worked_example"):
            assert state["worked_example"]["solution"] in prompt.body
        payload: dict = {}
        if prompt.kind in ("practice", "item"):
            options = state["item"]["options"]
            payload = {
                "option": attention_choice(state["item"]["prompt"], options) or options[0]["id"]
            }
        elif prompt.kind == "consent":
            payload = {"consent": True}
        elif prompt.kind == "comprehension":
            payload = {"answers": comprehension}
        elif prompt.kind in ("recall", "final"):
            payload = {"text": "ok"}
        api.clock.wait(5)
        body = api.client.post(
            "/api/agent/session/advance",
            json={"revision": revision, "payload": payload},
            headers={
                "Authorization": f"Bearer {token}",
                "X-Agent-Token": api.agent_token,
            },
        ).json()
        revision, state = body["revision"], body["state"]
    assert {"consent", "instructions", "practice", "item", "comprehension", "aid"} <= seen


# A full run ---------------------------------------------------------------------------------


def test_a_run_goes_through_the_agent_route_and_is_labelled(api) -> None:
    provider = FakeProvider(comprehension_answers())
    report = run(api, provider, max_sessions=2)
    assert [r.status for r in report.results] == ["complete", "complete"]
    sessions = rows(api)
    assert {s.participant_type for s in sessions} == {"llm_agent"}
    info = sessions[0].agent_info
    assert info["provider"] == "fake" and info["model"] == "fake-model-1"
    assert info["context"] == "session" and info["prompt_version"]
    assert info["temperature"] == 1.0 and info["max_tokens_per_call"] == 400
    responses = rows(api, ResponseRow)
    scored = [r for r in responses if r.kind == "item" and not r.is_attention]
    assert scored and all(r.correct in (True, False) for r in scored)  # scored by the server
    # The model's reply is stored as the scratch text (this study records the scratch pad).
    assert any(r.scratch_text and "ANSWER:" in r.scratch_text for r in responses)


def test_scratch_text_is_capped(api) -> None:
    class Wordy(FakeProvider):
        def _reply(self, prompt: str) -> str:
            return "x" * 9000 + "\n" + super()._reply(prompt)

    run(api, Wordy(comprehension_answers()))
    lengths = [len(r.scratch_text) for r in rows(api, ResponseRow) if r.scratch_text]
    assert lengths and max(lengths) == 5000


def test_session_context_remembers_earlier_steps_and_item_context_does_not(tmp_path: Path) -> None:
    sizes = {}
    for context in ("session", "item"):
        api = make_app(f"sqlite:///{tmp_path / (context + '.db')}", configs=[CONFIG])
        provider = FakeProvider(comprehension_answers())
        run(api, provider, context=context)
        sizes[context] = [len(messages) for _, messages in provider.calls]
        assert rows(api)[0].agent_info["context"] == context
    assert sizes["item"] == [1] * len(sizes["item"])
    assert max(sizes["session"]) > 3
    assert len(sizes["session"]) == len(sizes["item"])
    # In session mode the instructions text is carried into the first question's message.
    api = make_app(f"sqlite:///{tmp_path / 'again.db'}", configs=[CONFIG])
    provider = FakeProvider(comprehension_answers())
    run(api, provider, context="session")
    first = provider.calls[0][1][0].content
    assert "Part of a research study" in first or len(first) > 400


def test_unparseable_answers_are_recorded_and_not_guessed(api) -> None:
    provider = FakeProvider(comprehension_answers(), mode="garbled")
    report = run(api, provider)
    assert report.unparseable and report.stopped
    result = report.results[0]
    assert result.status == "in_progress" and result.stopped
    assert result.steps[-1]["parsed"] is False
    assert all(r.chosen_option is None for r in rows(api, ResponseRow) if r.kind == "item")
    assert len(provider.calls) == 2  # asked once more, then stopped

    prose = FakeProvider(comprehension_answers(), mode="prose")
    report = run(api, prose)
    assert report.unparseable  # "I would go with B." is not an answer line


def test_caps(api) -> None:
    report = run(api, FakeProvider(comprehension_answers()), max_total_tokens=1500)
    assert report.stopped and "cap" in report.stopped
    assert report.budget.total <= 1500
    with pytest.raises(LlmRunError):
        run(api, FakeProvider(), max_sessions=HARD_MAX_SESSIONS + 1)
    with pytest.raises(LlmRunError):
        run(api, FakeProvider(), context="forever")


def test_dry_run_calls_nothing_and_needs_no_key(
    api, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    def no_network(*a, **k):
        raise AssertionError("a dry run must not touch the network")

    monkeypatch.setattr(socket.socket, "connect", no_network)
    for name in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "AGENT_TOKEN"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(ROOT)
    code = cli_main(["llm-run", "--study", STUDY, "--dry-run", "--sessions", "2", "--show-prompts"])
    out = capsys.readouterr().out
    assert code == 0
    assert "DRY RUN" in out and "[user]" in out and "model calls:" in out
    assert "sessions started: 2" in out


def test_a_remote_api_address_needs_an_explicit_flag(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", PLANTED)
    monkeypatch.setenv("AGENT_TOKEN", "x" * 24)
    code = cli_main(["llm-run", "--study", STUDY, "--api-url", "https://demo.example.org"])
    out = capsys.readouterr().out
    assert code == 1 and "not on this machine" in out and PLANTED not in out


# Providers and keys ----------------------------------------------------------------------------


def wire(kind: str, key: str | None, seen: list, *, echo_key: bool = False):
    """A fake provider server speaking the real wire format of `kind`."""
    fake = FakeProvider(comprehension_answers())

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        seen.append((str(request.url), dict(request.headers), body))
        if echo_key:
            return httpx.Response(401, text=f"bad credentials {key}")
        if kind == "anthropic":
            assert request.headers["x-api-key"] == key
            last = body["messages"][-1]["content"]
            reply = fake._reply(last)
            return httpx.Response(
                200,
                json={
                    "content": [{"type": "text", "text": reply}],
                    "usage": {"input_tokens": 120, "output_tokens": 30},
                },
            )
        if key:
            assert request.headers["authorization"] == f"Bearer {key}"
        else:
            assert "authorization" not in request.headers
        reply = fake._reply(body["messages"][-1]["content"])
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": reply}}],
                "usage": {"prompt_tokens": 100, "completion_tokens": 20},
            },
        )

    return httpx.MockTransport(handler)


@pytest.fixture(autouse=True)
def clean_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    for name in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "CUSTOM_KEY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path)  # no stray .env


def test_providers_speak_their_wire_formats(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list = []
    monkeypatch.setenv("ANTHROPIC_API_KEY", PLANTED)
    claude = make_provider("anthropic", "m", transport=wire("anthropic", PLANTED, seen))
    local = make_provider(
        "openai_compatible",
        "m",
        base_url="http://localhost:11434/v1",
        transport=wire("openai_compatible", None, seen),
    )
    for provider, url_end in ((claude, "/v1/messages"), (local, "/chat/completions")):
        reply = provider.send("sys", [Message("user", "hi")], max_tokens=7, temperature=0.5)
        assert reply.text and reply.input_tokens > 0 and not reply.estimated
        assert seen[-1][0].endswith(url_end)
        assert seen[-1][2]["temperature"] == 0.5
    assert seen[0][2]["max_tokens"] == 7 and seen[0][2]["system"] == "sys"
    assert seen[1][2]["messages"][0] == {"role": "system", "content": "sys"}


def test_openai_host_uses_the_newer_token_parameter(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", PLANTED)
    seen: list = []
    provider = make_provider("openai_compatible", "gpt-x", transport=wire("o", PLANTED, seen))
    provider.send("s", [Message("user", "hi")], max_tokens=9, temperature=0)
    assert seen[0][0] == "https://api.openai.com/v1/chat/completions"
    assert seen[0][2]["max_completion_tokens"] == 9 and "max_tokens" not in seen[0][2]


def test_key_rules(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    with pytest.raises(ProviderError, match="ANTHROPIC_API_KEY"):
        make_provider("anthropic", "m")
    with pytest.raises(ProviderError, match="no key"):
        make_provider("openai_compatible", "m")  # the OpenAI address needs one
    make_provider("openai_compatible", "m", base_url="http://localhost:11434/v1")  # local: none
    with pytest.raises(ProviderError, match="unknown provider"):
        make_provider("other", "m")
    env = tmp_path / ".env"
    env.write_text(f"# comment\nCUSTOM_KEY='{PLANTED}'\n")
    assert read_key("CUSTOM_KEY", dotenv=env) == PLANTED
    provider = make_provider("openai_compatible", "m", api_key_env="CUSTOM_KEY", dotenv=str(env))
    assert PLANTED not in repr(provider) and PLANTED not in str(vars(provider).get("_base"))
    assert redact(f"oops {PLANTED}", PLANTED) == "oops [key removed]"


@pytest.mark.parametrize(
    "url",
    [
        f"https://api.example.com/v1?api_key={PLANTED}",
        f"https://user:{PLANTED}@api.example.com/v1",
        "https://api.example.com/v1#frag",
        "ftp://api.example.com",
        "api.example.com",
    ],
)
def test_base_urls_that_could_carry_a_key_are_refused(
    url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "k" * 20)
    with pytest.raises(ProviderError) as error:
        make_provider("openai_compatible", "m", base_url=url)
    assert PLANTED not in str(error.value)


def test_a_server_that_echoes_the_key_is_redacted(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", PLANTED)
    provider = make_provider(
        "anthropic", "m", transport=wire("anthropic", PLANTED, [], echo_key=True)
    )
    with pytest.raises(ProviderError) as error:
        provider.send("s", [Message("user", "hi")], max_tokens=5, temperature=0)
    assert PLANTED not in str(error.value) and "[key removed]" in str(error.value)


def bundle_text(api) -> str:
    """Every file of the export bundle, as text."""
    client = api.client
    api.app.state.settings.researcher_token = None
    response = client.get(f"/api/studies/{STUDY}/export")
    assert response.status_code == 200, response.text
    out = []
    with zipfile.ZipFile(io.BytesIO(response.content)) as bundle:
        for name in bundle.namelist():
            out.append(bundle.read(name).decode("utf-8", "replace"))
    return "\n".join(out)


@pytest.mark.parametrize("kind", ["anthropic", "openai_compatible"])
def test_a_planted_key_never_reaches_logs_database_provenance_or_export(
    kind: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    capsys: pytest.CaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    variable = "ANTHROPIC_API_KEY" if kind == "anthropic" else "OPENAI_API_KEY"
    monkeypatch.setenv(variable, PLANTED)
    api = make_app(f"sqlite:///{tmp_path / 'k.db'}", configs=[CONFIG], unlimited_starts=True)
    seen: list = []
    provider = make_provider(kind, "some-model", transport=wire(kind, PLANTED, seen))
    report = run_sessions(
        api.client,
        STUDY,
        provider,
        RunSettings(max_sessions=1),
        agent_token=api.agent_token,
        clock=api.clock,
        run_id="k",
    )
    assert report.results[0].status == "complete"
    record = tmp_path / "record.json"
    write_record(
        record, report, provider, RunSettings(), study_id=STUDY, label="test", is_fake=True
    )
    # The key was really sent (so the scan below means something) ...
    assert seen
    # ... and is nowhere else.
    with Session(api.app.state.engine) as db:
        dump = "\n".join(
            str(row)
            for table in ("sessions", "responses", "studies")
            for row in db.execute(text(f"select * from {table}")).all()
        )
    haystacks = {
        "logs": caplog.text,
        "output": "".join(capsys.readouterr()),
        "database": dump,
        "export": bundle_text(api),
        "record": record.read_text(),
        "repr": repr(provider) + repr(report) + str(vars(provider).get("endpoint_host")),
        "agent_info": json.dumps(agent_info(provider, RunSettings())),
    }
    for name, text_ in haystacks.items():
        assert PLANTED not in text_, f"the key leaked into the {name}"
    assert "openai" not in haystacks["export"].lower() or kind == "openai_compatible"


def test_provenance_records_host_and_settings_but_not_a_path(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "k" * 20)
    provider = make_provider(
        "openai_compatible",
        "meta/llama",
        base_url="https://openrouter.example/secret-path/v1",
        transport=wire("o", "k" * 20, []),
    )
    info = agent_info(provider, RunSettings(context="item", temperature=0.2))
    assert info["endpoint_host"] == "openrouter.example"
    assert "secret-path" not in json.dumps(info)
    assert info["context"] == "item" and info["temperature"] == 0.2


# The agent route -------------------------------------------------------------------------------


def start(api, **body):
    return api.client.post(
        f"/api/agent/studies/{STUDY}/sessions",
        json={"participant_id": "p", "experiment_id": "e", **body},
        headers={"X-Agent-Token": api.agent_token},
    )


def test_agent_info_goes_with_llm_agent_sessions_only(api) -> None:
    info = {"provider": "fake", "model": "m", "prompt_version": "1"}
    assert start(api, participant_type="llm_agent").status_code == 422
    assert start(api, agent_info=info).status_code == 422
    assert start(api, participant_type="llm_agent", agent_info=info).status_code == 201
    assert start(api).status_code == 201  # a scripted bot as before
    bad = {**info, "model": f"sk-ant-{'a' * 30}"}
    assert start(api, participant_type="llm_agent", agent_info=bad).status_code == 422
    extra = {**info, "api_key": "x"}
    assert start(api, participant_type="llm_agent", agent_info=extra).status_code == 422
    # The participant route can never create one.
    refused = api.client.post(
        f"/api/studies/{STUDY}/sessions",
        json={"participant_id": "q", "experiment_id": "e", "participant_type": "llm_agent"},
    )
    assert refused.status_code == 422


def test_the_api_does_not_import_a_provider_client() -> None:
    code = (
        "import sys, os; os.environ['DATABASE_URL']='sqlite://'; import api.main; "
        "bad=[m for m in sys.modules if m.startswith(('agents.llm_providers',"
        "'agents.llm_participant','anthropic','openai'))]; print(bad)"
    )
    out = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, cwd=ROOT, check=True
    )
    assert out.stdout.strip() == "[]"


# Records, imports and the comparison -----------------------------------------------------------

FIXTURE = ROOT / "tests" / "fixtures" / "llm_run_fake.json"


def make_fixture(path: Path, tmp_path: Path) -> None:
    """Record a tiny run of the FAKE model (used to build the committed fixture)."""
    seeds = random.Random(7)
    api = make_app(
        f"sqlite:///{tmp_path / 'rec.db'}",
        configs=[CONFIG],
        unlimited_starts=True,
        session_seed=lambda: seeds.getrandbits(62),
    )
    provider = FakeProvider(comprehension_answers())
    settings = RunSettings(max_sessions=4, temperature=0.0)
    report = run_sessions(
        api.client,
        STUDY,
        provider,
        settings,
        agent_token=api.agent_token,
        clock=api.clock,
        run_id="fixture",
        label=FAKE_LABEL,
    )
    write_record(path, report, provider, settings, study_id=STUDY, label=FAKE_LABEL, is_fake=True)


def test_the_committed_fixture_is_marked_fake_and_imports(tmp_path: Path) -> None:
    record = load_record(FIXTURE)
    assert record["is_fake"] is True and "FAKE" in record["label"]
    assert record["agent_info"]["provider"] == "fake" and record["agent_info"]["recorded"]
    summary = import_run(f"sqlite:///{tmp_path / 'imp.db'}", FIXTURE, CONFIG, study_root=ROOT)
    assert summary["sessions"] == {"complete": 4}
    engine_url = f"sqlite:///{tmp_path / 'imp.db'}"
    from sqlalchemy import create_engine

    with Session(create_engine(engine_url)) as db:
        sessions = list(db.scalars(select(StudySession)))
    assert len(sessions) == 4
    assert {s.participant_type for s in sessions} == {"llm_agent"}
    assert all(s.agent_info["recorded"] and "FAKE" in s.agent_info["label"] for s in sessions)
    assert not any(s.shared_dataset for s in sessions)  # never part of the public demo dataset


def test_importing_the_same_record_twice_gives_the_same_scores(tmp_path: Path) -> None:
    from sqlalchemy import create_engine

    results = []
    for name in ("a", "b"):
        url = f"sqlite:///{tmp_path / (name + '.db')}"
        import_run(url, FIXTURE, CONFIG, study_root=ROOT)
        with Session(create_engine(url)) as db:
            results.append(
                sorted(
                    (r.session_id[:0], r.item_id, r.chosen_option, r.correct)
                    for r in db.scalars(select(ResponseRow))
                    if r.kind == "item"
                )
            )
    assert results[0] == results[1] and results[0]


def test_import_refuses_what_does_not_fit(tmp_path: Path) -> None:
    with pytest.raises(RecordError, match="not SQLite"):
        import_run("postgresql://x/y", FIXTURE, CONFIG, study_root=ROOT)
    with pytest.raises(RecordError, match="is for study"):
        import_run(
            f"sqlite:///{tmp_path / 'x.db'}", FIXTURE, "config/hints_demo.yaml", study_root=ROOT
        )
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"format": "other"}))
    with pytest.raises(RecordError):
        load_record(bad)
    nolabel = json.loads(FIXTURE.read_text()) | {"label": ""}
    bad.write_text(json.dumps(nolabel))
    with pytest.raises(RecordError, match="label"):
        load_record(bad)


def test_the_fixture_still_matches_a_fresh_fake_run(tmp_path: Path) -> None:
    fresh = tmp_path / "fresh.json"
    make_fixture(fresh, tmp_path)
    a, b = json.loads(fresh.read_text()), json.loads(FIXTURE.read_text())

    def steps(record):
        return [[(s["kind"], s["key"], s["reply"]) for s in x["steps"]] for x in record["sessions"]]

    assert steps(a) == steps(b)  # same prompts, same answers: the fixture is not stale


def test_llm_sessions_are_reported_by_type_and_exported_separately(tmp_path: Path) -> None:
    api = make_app(f"sqlite:///{tmp_path / 'r.db'}", configs=[CONFIG], unlimited_starts=True)
    run(api, FakeProvider(comprehension_answers()), max_sessions=2)
    from agents.harness import run_batch

    run_batch(api, STUDY, {"attentive": 2})
    api.app.state.settings.researcher_token = None
    data = api.client.get(f"/api/studies/{STUDY}/data")
    # On a demo copy only the shared dataset is shown; mark everything shared for this test.
    with Session(api.app.state.engine) as db, db.begin():
        db.execute(text("update sessions set shared_dataset = 1"))
    data = api.client.get(f"/api/studies/{STUDY}/data").json()
    by_type = {s["participant_type"]: s["total"] for s in data["sessions"]}
    assert by_type == {"llm_agent": 2, "bot": 2}
    assert {a["participant_type"] for a in data["accuracy"]} == {"llm_agent", "bot"}
    files = bundle_text(api)
    assert "llm_agent" in files and '"language_model_settings"' in files
    assert "fake-model-1" in files and "agent_info" in files


def synthetic(group: str, n: int, p: float, used: bool = True) -> pd.DataFrame:
    rows = []
    for i in range(n):
        for k in range(8):
            rows.append(
                {
                    "participant_id": f"{group}{i}",
                    "aided": k % 2 == 0,
                    "arm": None,
                    "correct": (i * 8 + k) % 10 < p * 10,
                    "group": group,
                    "used": used,
                }
            )
    return pd.DataFrame(rows)


def test_comparison_is_labelled_per_model_and_never_pools() -> None:
    model_a = "llm_agent: fake/a (context=session, temperature=1.0)"
    model_b = "llm_agent: fake/b (context=item, temperature=0.0)"
    frame = pd.concat(
        [
            synthetic("human", 12, 0.6),
            synthetic("bot", 5, 0.5),
            synthetic(model_a, 12, 0.9),
            synthetic(model_b, 12, 0.3),
        ]
    )
    table = compare_people_and_models(frame, n_boot=200, seed=1)
    assert set(table["model_group"]) == {model_a, model_b}
    assert set(table["people_group"]) == {"human"}  # bots are not people
    assert set(table["condition"]) == {"aided", "unaided"}
    a = table[(table["model_group"] == model_a)].iloc[0]
    assert a["difference_pp"] == pytest.approx(a["model_accuracy_pct"] - a["people_accuracy_pct"])
    assert a["ci_low_pp"] <= a["difference_pp"] <= a["ci_high_pp"]
    assert compare_people_and_models(synthetic("human", 3, 0.5)).empty
    excluded = pd.concat([synthetic("human", 12, 0.6, used=False), synthetic(model_a, 12, 0.9)])
    assert compare_people_and_models(excluded).empty  # excluded people do not count


def test_comparison_from_a_database_keeps_models_apart(tmp_path: Path, capsys) -> None:
    from analysis.simulate import SimParams, simulate_file
    from api import repository as repo
    from api.models import Study

    api = make_app(f"sqlite:///{tmp_path / 'c.db'}", configs=[CONFIG], unlimited_starts=True)
    run(api, FakeProvider(comprehension_answers()), max_sessions=2)
    simulation = simulate_file(ROOT / CONFIG, SimParams(n=12, seed=3), root=ROOT)
    loaded = api.app.state.studies[STUDY]
    with Session(api.app.state.engine) as db, db.begin():
        study = db.get(Study, loaded.study_pk)
        for record in simulation.records:
            repo.create_session(
                db,
                study,
                record.state,
                participant_id=record.participant_id,
                experiment_id="people",
                participant_type="human",
                now=record.state.started_at,
            )
    with Session(api.app.state.engine) as db:
        frame = comparison_frame(db, STUDY)
    assert {"human"} < set(frame["group"]) and any(
        g.startswith("llm_agent: fake/") for g in frame["group"]
    )
    table = compare_people_and_models(frame, n_boot=100)
    assert not table.empty and table["model_group"].str.contains("context=session").all()
    api.app.state.engine.dispose()

    code = cli_main(
        [
            "llm-compare",
            "--study",
            STUDY,
            "--database-url",
            f"sqlite:///{tmp_path / 'c.db'}",
            "--n-boot",
            "50",
        ]
    )
    out = capsys.readouterr().out
    assert code == 0 and "never pooled" in out and "not people or models in general" in out
