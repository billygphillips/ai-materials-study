"""Behaviour tests for what the config reference page says.

`LIVE_NOTES`, `CROSS_FIELD_RULES` and `WARNING_RULES` in `engine/config_reference.py` are written
by hand. Each entry has a test here that builds a config (or settings) which actually triggers
the rule, and a test fails when an entry has none, so the page cannot say what the code no
longer does.
"""

from __future__ import annotations

import copy
import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from pydantic import ValidationError
from session_builders import load, play

from api.main import create_app
from api.settings import Settings
from api.studies import StudyLoadError
from engine.assign import AssignmentError, assign
from engine.config import BotFlagScoreAtLeast, ConfigError, validate_config
from engine.config_reference import CROSS_FIELD_RULES, LIVE_NOTES, WARNING_RULES
from engine.quality import STRICT, apply_exclusions, assess, profile_for_mode
from engine.step_text import DEMO_NOTE
from engine.validate import validate_study
from engine.yaml_io import load_yaml

ROOT = Path(__file__).resolve().parent.parent
STRATEGY, HINTS, ARMS = (f"config/{n}_demo.yaml" for n in ("strategy", "hints", "arms"))
CONSENT = "This is the ethics-approved consent wording, supplied by the study."
DEBRIEF = "This is the approved debrief wording, supplied by the study."
FAKE_FILES = [
    "materials/puzzles.yaml",
    "materials/hints_puzzles.yaml",
    "materials/worked_examples.yaml",
    "aids/demo_strategies_v1.jsonl",
    "aids/demo_hints_v1.jsonl",
    "aids/arms_demo_tips_v1.jsonl",
]

# ------------------------------------------------------------------ helpers


def copy_root(tmp_path: Path, *, real: bool = True) -> Path:
    """A copy of the demo configs and materials; with real=True nothing is marked fake."""
    for folder in ("config", "materials", "aids"):
        shutil.copytree(ROOT / folder, tmp_path / folder, ignore=shutil.ignore_patterns("__*"))
    if real:
        for rel in FAKE_FILES:
            set_fake(tmp_path, rel, False)
    return tmp_path


def set_fake(root: Path, rel: str, fake: bool) -> None:
    path = root / rel
    text = path.read_text(encoding="utf-8")
    for key in ("is_fake: ", '"is_fake": '):
        text = text.replace(key + str(not fake).lower(), key + str(fake).lower())
    path.write_text(text, encoding="utf-8")


def go_live(root: Path, config: str = STRATEGY, *, consent: str | None = CONSENT) -> Path:
    """Switch a config to live mode with its own consent (None: no consent text) and debrief."""
    path = root / config
    text = path.read_text(encoding="utf-8").replace("mode: demo ", "mode: live ", 1)
    own = f"    consent: {consent}\n" if consent else ""
    text = text.replace(
        "flow:\n  consent: true\n",
        f"flow:\n  consent: true\n  step_text:\n{own}    complete: {DEBRIEF}\n",
        1,
    )
    path.write_text(text, encoding="utf-8")
    return path


def errors_of(root: Path, config: str) -> list[str]:
    return list(validate_study(root / config, root=root).errors)


def data_of(config: str) -> dict[str, Any]:
    return copy.deepcopy(load_yaml(ROOT / config))


def settings_for(tmp_path: Path, root: Path, config: str, **kwargs: Any) -> Settings:
    return Settings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path / 'x.db'}",
        study_configs=config,
        study_root=str(root),
        **kwargs,
    )


def migrate(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'x.db'}")
    command.upgrade(Config(str(ROOT / "alembic.ini")), "head")


# ------------------------------------------------------------------ one test per live note

LIVE_TESTS: dict[str, Callable[[Path, pytest.MonkeyPatch], None]] = {}


def live_note(key: str):
    def register(fn):
        LIVE_TESTS[key] = fn
        return fn

    return register


@live_note("mode")
def _mode(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # A chosen condition: refused live, allowed in demo.
    config, cells = load("hints_demo")
    live = config.model_copy(update={"mode": "live"})
    with pytest.raises(AssignmentError, match="only allowed in mode: demo"):
        assign(cells, 0, config=live, chosen_condition="hint")
    assert assign(cells, 0, config=config, chosen_condition="hint").demo_chosen
    # The launch guard: `cli validate` and the API both refuse built-in consent and debrief.
    root = copy_root(tmp_path)
    path = root / STRATEGY
    path.write_text(path.read_text().replace("mode: demo ", "mode: live ", 1))
    assert any("launch guard" in e for e in errors_of(root, STRATEGY))
    migrate(tmp_path, monkeypatch)
    with pytest.raises(StudyLoadError, match="launch guard"):
        create_app(settings_for(tmp_path, root, STRATEGY))
    # The strict quality profile belongs to live sessions.
    assert profile_for_mode("live") is STRICT and profile_for_mode("demo") is not STRICT


@live_note("explain_mode")
def _explain_mode(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    data = data_of(STRATEGY)
    assert data["explain_mode"] is True
    demo, _ = validate_config(data)
    assert demo.explain_mode is True
    live, warnings = validate_config({**data, "mode": "live"})
    assert live.explain_mode is False
    assert any("explain_mode was forced to false" in w for w in warnings)


def fake_only(tmp_path: Path, config: str, fake_file: str, *, live: bool) -> list[str]:
    root = copy_root(tmp_path)
    if live:
        go_live(root, config)
    set_fake(root, fake_file, True)
    return errors_of(root, config)


def fake_file_note(config: str, fake_file: str):
    def run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        errors = fake_only(tmp_path / "live", config, fake_file, live=True)
        assert len(errors) == 1, errors
        assert "launch guard" in errors[0] and fake_file in errors[0] and "is_fake" in errors[0]
        assert fake_only(tmp_path / "demo", config, fake_file, live=False) == []

    return run


for _key, _config, _file in (
    ("materials.problems", STRATEGY, "materials/puzzles.yaml"),
    ("materials.aid_library", STRATEGY, "aids/demo_strategies_v1.jsonl"),
    ("materials.worked_examples", STRATEGY, "materials/worked_examples.yaml"),
    ("arms.aid_arms[].aid_library", ARMS, "aids/arms_demo_tips_v1.jsonl"),
):
    LIVE_TESTS[_key] = fake_file_note(_config, _file)


@live_note("flow.consent")
def _flow_consent(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = copy_root(tmp_path / "a")
    go_live(root, consent=None)  # consent on, no consent text: refused
    assert any("flow.step_text.consent" in e for e in errors_of(root, STRATEGY))
    root = copy_root(tmp_path / "b")
    path = go_live(root, consent=None)
    path.write_text(path.read_text().replace("  consent: true\n", "  consent: false\n", 1))
    assert errors_of(root, STRATEGY) == []  # no consent step, so no consent text is needed


def step_text_cases(field: str):
    def run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        root = copy_root(tmp_path / "missing")
        go_live(root, consent=None if field == "consent" else CONSENT)
        path = root / STRATEGY
        if field == "complete":
            path.write_text(path.read_text().replace(f"    complete: {DEBRIEF}\n", ""))
        missing = errors_of(root, STRATEGY)
        assert any(f"flow.step_text.{field}" in e and "built-in default" in e for e in missing)
        root = copy_root(tmp_path / "note")
        go_live(root)
        path = root / STRATEGY
        old = CONSENT if field == "consent" else DEBRIEF
        path.write_text(path.read_text().replace(old, f"{old} {DEMO_NOTE}"))
        noted = errors_of(root, STRATEGY)
        assert any(f"flow.step_text.{field} contains the demonstration note" in e for e in noted)
        root = copy_root(tmp_path / "ok")
        go_live(root)
        assert errors_of(root, STRATEGY) == []

    return run


LIVE_TESTS["flow.step_text.consent"] = step_text_cases("consent")
LIVE_TESTS["flow.step_text.complete"] = step_text_cases("complete")


@live_note("flow.scratch_pad.record")
def _scratch_pad(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def warnings(mode: str, consent: str, record: bool = True) -> list[str]:
        data = data_of(STRATEGY)
        data["mode"] = mode
        data["flow"]["step_text"] = {"consent": consent, "complete": DEBRIEF}
        data["flow"]["scratch_pad"] = {"enabled": True, "record": record}
        return [w for w in validate_config(data)[1] if "scratch pad" in w]

    plain = "This consent text says what we store but never names that one thing."
    assert len(warnings("live", plain)) == 1
    assert warnings("live", plain, record=False) == []
    assert warnings("live", plain + " Your scratch notes are stored.") == []
    assert warnings("demo", plain) == []


@live_note("checks.log_events")
def _log_events(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    config, cells = load()
    state = play(config, cells[0], events={1: ["paste"], 2: ["blur"], 3: ["blur"]})
    # The session's mode picks the profile (a live session cannot be built here: the launch
    # guard refuses the fake demo materials), so ask for each profile by the mode's name.
    demo = assess(state, profile_for_mode("demo"))
    live = assess(state, profile_for_mode("live"))
    assert "paste" not in {f.name for f in demo.flags}  # demo needs 3 paste events
    assert "paste" in {f.name for f in live.flags}  # strict needs 1
    assert STRICT.paste_events_at_least == 1 and STRICT.tab_switch_events_at_least == 2


@live_note("caps.max_sessions")
def _max_sessions(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    config, cells = load()
    cap = config.caps.max_sessions
    # The counter keeps growing when sessions are deleted. Live: it is the count that matters.
    live = config.model_copy(update={"mode": "live"})
    assign(cells, cap - 1, config=live)
    with pytest.raises(AssignmentError, match="the study is full"):
        assign(cells, cap, config=live)
    assign(cells, cap + 5, config=config)  # demo: the cap counts existing sessions instead


@live_note("exclusions[].bot_flag_score_at_least")
def _bot_flag_score(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    config, cells = load()
    seconds = [1.0, 1.0, 30.0, 45.0, 20.0, 38.0, 25.0]  # 2 of 6 answers too fast
    state = play(config, cells[0], seconds=seconds)
    demo = assess(state, profile_for_mode("demo")).bot_flag_score
    live = assess(state, profile_for_mode("live")).bot_flag_score
    assert demo == 0 and live >= 1  # the same rule `bot_flag_score_at_least: 1` excludes only live
    # And the session's own mode decides which profile `apply_exclusions` uses.
    assert state.mode == "demo"
    rule = {"exclusions": (BotFlagScoreAtLeast(bot_flag_score_at_least=1),)}
    demo_state = play(config.model_copy(update=rule), cells[0], seconds=seconds)
    assert apply_exclusions([demo_state])[0].excluded is False


@live_note("env:COMPLETION_SECRET")
def _completion_secret(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = copy_root(tmp_path)
    go_live(root)
    migrate(tmp_path, monkeypatch)
    with pytest.raises(StudyLoadError, match="COMPLETION_SECRET is not set"):
        create_app(settings_for(tmp_path, root, STRATEGY))
    with pytest.raises(ValidationError, match="too short"):
        settings_for(tmp_path, root, STRATEGY, completion_secret="x" * 15)
    create_app(settings_for(tmp_path, root, STRATEGY, completion_secret="x" * 16))


@live_note("env:RESEARCHER_TOKEN")
def _researcher_token(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(ValidationError, match="too short"):
        Settings(_env_file=None, researcher_token="x" * 15)
    assert Settings(_env_file=None, researcher_token="x" * 16).researcher_token is not None
    assert Settings(_env_file=None).researcher_token is None


def test_every_live_note_has_a_behavioural_test() -> None:
    assert set(LIVE_TESTS) == set(LIVE_NOTES)


@pytest.mark.parametrize("key", sorted(LIVE_NOTES))
def test_live_note_is_true(key: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    LIVE_TESTS[key](tmp_path, monkeypatch)


# ------------------------------------------------------------------ cross-field rules

Mutation = Callable[[dict[str, Any]], None]
CROSS_CASES: dict[str, list[tuple[str, Mutation, str]]] = {}


def rule(key: str, base: str, reason: str):
    def register(fn: Mutation) -> Mutation:
        CROSS_CASES.setdefault(key, []).append((base, fn, reason))
        return fn

    return register


def _set(path: str, value: Any) -> Mutation:
    def mutate(d: dict[str, Any]) -> None:
        *parents, last = path.split(".")
        for part in parents:
            d = d[int(part)] if isinstance(d, list) else d[part]
        if isinstance(d, list):
            d[int(last)] = value
        else:
            d[last] = value

    return mutate


def _drop(path: str) -> Mutation:
    def mutate(d: dict[str, Any]) -> None:
        *parents, last = path.split(".")
        for part in parents:
            d = d[part]
        del d[last]

    return mutate


def _many(*mutations: Mutation) -> Mutation:
    def mutate(d: dict[str, Any]) -> None:
        for m in mutations:
            m(d)

    return mutate


def case(key: str, base: str, reason: str, mutation: Mutation) -> None:
    CROSS_CASES.setdefault(key, []).append((base, mutation, reason))


case("per_item_display", HINTS, "per_item needs aid_display", _set("materials.aid_display", "both"))
case("between_conditions", HINTS, "at least 2 names", _set("design.conditions", ["hint"]))
case("between_conditions", HINTS, "needs conditions", _drop("design.conditions"))
case("between_conditions", HINTS, "conditions must be unique", _set("design.conditions", ["a"] * 2))
case("between_conditions", HINTS, "needs aided_condition", _drop("design.aided_condition"))
case("between_conditions", HINTS, "is not one of", _set("design.aided_condition", "zzz"))
case(
    "within_no_conditions",
    STRATEGY,
    "must not set conditions",
    _set("design.conditions", list("ab")),
)
case(
    "within_no_conditions",
    STRATEGY,
    "must not set aided_condition",
    _set("design.aided_condition", "a"),
)
case("aid_library_required", STRATEGY, "aid_library is required", _drop("materials.aid_library"))
case(
    "arms_between_conditions",
    ARMS,
    "takes its conditions from the arms",
    _many(
        _set("design.type", "between"),
        _set("design.conditions", ["a", "b"]),
        _set("design.aided_condition", "a"),
    ),
)
case(
    "arms_between_conditions",
    ARMS,
    "takes its conditions from the arms",
    _many(_set("design.type", "between"), _set("design.aided_condition", "ai_strategy")),
)
case(
    "arms_within_task_types",
    ARMS,
    "at least as many task types",
    _set("design.task_types", ["truth_chain", "swap_tracking"]),
)
case("arms_unique", ARMS, "arm names must be unique", _set("arms.aid_arms.1.name", "ai_strategy"))
case(
    "arms_unique",
    ARMS,
    "share one aid library",
    _set("arms.aid_arms.1.aid_library", "aids/demo_strategies_v1.jsonl"),
)
case("arms_reserved", ARMS, "reserved", _set("arms.aid_arms.1.name", "no_aid"))
case(
    "arms_contrasts",
    ARMS,
    "cannot be compared with itself",
    _set("arms.contrasts", [{"a": "ai_strategy", "b": "ai_strategy"}]),
)
case(
    "arms_contrasts",
    ARMS,
    "computed automatically",
    _set("arms.contrasts", [{"a": "ai_strategy", "b": "no_aid"}]),
)
case(
    "arms_contrasts",
    ARMS,
    "is not an aid arm",
    _set("arms.contrasts", [{"a": "ai_strategy", "b": "nope"}]),
)
case(
    "arms_contrasts",
    ARMS,
    "declared twice",
    _set(
        "arms.contrasts",
        [{"a": "ai_strategy", "b": "generic_tip"}, {"a": "generic_tip", "b": "ai_strategy"}],
    ),
)
case(
    "arms_minimum",
    ARMS,
    "at least 2 arms",
    _many(
        _set("arms.include_no_aid", False),
        _set("arms.contrasts", []),
        lambda d: d["arms"]["aid_arms"].pop(),
    ),
)
case(
    "arms_contrast_needed",
    ARMS,
    "declare at least one contrast",
    _many(_set("arms.include_no_aid", False), _set("arms.contrasts", [])),
)
case(
    "step_text_final_names",
    STRATEGY,
    "not in final_questions",
    _set("flow.step_text", {"final": {"x": "A question text that is long enough."}}),
)
case(
    "redirect_needs_url",
    STRATEGY,
    "redirect_url is required",
    _set("participants.completion", {"mode": "redirect"}),
)
case(
    "allowlist_exclusive",
    STRATEGY,
    "not both",
    _set("participants", {"allowlist": ["p1"], "allowlist_file": "ids.txt"}),
)
case(
    "link_params_differ",
    STRATEGY,
    "three different names",
    _set("participants", {"id_param": "x", "experiment_param": "x"}),
)
case(
    "link_params_differ",
    STRATEGY,
    "three different names",
    _set("participants", {"id_param": "study_key"}),
)
case(
    "comprehension_options",
    STRATEGY,
    "option ids must be unique",
    lambda d: d["flow"]["comprehension_check"]["questions"][0]["options"][1].update(
        id=d["flow"]["comprehension_check"]["questions"][0]["options"][0]["id"]
    ),
)
case(
    "comprehension_options",
    STRATEGY,
    "is not one of",
    lambda d: d["flow"]["comprehension_check"]["questions"][0].update(answer="ZZ"),
)
case(
    "comprehension_ids",
    STRATEGY,
    "question ids must be unique",
    lambda d: d["flow"]["comprehension_check"]["questions"].append(
        copy.deepcopy(d["flow"]["comprehension_check"]["questions"][0])
    ),
)

BAD_URLS = [
    ("http://example.com/done", "must use https"),
    ("https://user:pw@example.com/done", "user name or password"),
    ("https://example.com/done#x", "fragment"),
    ("https://example.com:99999/done", "invalid port"),
    ("https://example.com:0/done", "invalid port"),
    ("https://exämple.com/done", "ASCII"),
    ("https://exa mple.com/done", "spaces"),
    ("/done", "full URL with a host name"),
]
for _url, _reason in BAD_URLS:
    # Checked whenever it is set, in code mode too.
    case(
        "redirect_url_checks",
        STRATEGY,
        _reason,
        _set("participants.completion", {"mode": "code", "redirect_url": _url}),
    )


def test_every_cross_field_rule_has_a_failing_config() -> None:
    assert set(CROSS_CASES) == set(CROSS_FIELD_RULES)


@pytest.mark.parametrize("key", sorted(CROSS_FIELD_RULES))
def test_cross_field_rule_is_enforced(key: str) -> None:
    for base, mutation, reason in CROSS_CASES[key]:
        assert validate_config(data_of(base))[0]  # the unchanged demo is valid
        data = data_of(base)
        mutation(data)
        with pytest.raises(ConfigError, match=reason):
            validate_config(data)


def test_valid_arms_and_redirect_variants_pass() -> None:
    data = data_of(ARMS)
    _many(_set("arms.include_no_aid", False))(data)  # two aid arms and one contrast remain
    validate_config(data)
    for url in ("https://example.com/done?a=1", "http://localhost:8000/done"):
        data = data_of(STRATEGY)
        _set("participants.completion", {"mode": "redirect", "redirect_url": url})(data)
        validate_config(data)


# ------------------------------------------------------------------ non-live warnings


def _warnings(base: str, *mutations: Mutation) -> list[str]:
    data = data_of(base)
    _many(*mutations)(data)
    return validate_config(data)[1]


WARNING_CASES: dict[str, Callable[[], list[str]]] = {
    "consent_ignored": lambda: _warnings(
        STRATEGY,
        _set("flow.consent", False),
        _set("flow.step_text", {"consent": "Consent wording that is long enough."}),
    ),
    "elimination": lambda: _warnings(
        STRATEGY,
        _set("flow.comprehension_check.show_wrong_questions", True),
        _set("flow.comprehension_check.max_attempts", 9),
    ),
    "arm_labels": lambda: _warnings(ARMS, _set("arms.aid_arms.0.label", "Strategy")),
}
WARNING_TEXT = {
    "consent_ignored": "is ignored",
    "elimination": "pass by elimination",
    "arm_labels": "different labels",
}


def test_every_warning_rule_has_a_test() -> None:
    assert set(WARNING_CASES) == set(WARNING_RULES)


@pytest.mark.parametrize("key", sorted(WARNING_RULES))
def test_warning_rule_is_real(key: str) -> None:
    assert any(WARNING_TEXT[key] in w for w in WARNING_CASES[key]())
    base = ARMS if key == "arm_labels" else STRATEGY
    assert not any(WARNING_TEXT[key] in w for w in validate_config(data_of(base))[1])


def test_live_session_is_flagged_with_the_strict_profile(tmp_path: Path) -> None:
    """A real live session (built from a real-materials live config) gets the strict profile
    from its own mode, so one score threshold excludes it but not the same demo answers."""
    from session_builders import T0

    from engine.config import load_config
    from engine.design import build_cells
    from engine.state import make_state

    root = copy_root(tmp_path)
    go_live(root)
    live_config, _ = load_config(root / STRATEGY)
    demo_config, _ = load_config(ROOT / STRATEGY)
    assert live_config.mode == "live"
    rule = (BotFlagScoreAtLeast(bot_flag_score_at_least=1),)
    live_config = live_config.model_copy(update={"exclusions": rule})
    demo_config = demo_config.model_copy(update={"exclusions": rule})
    seconds = [1.0, 1.0, 30.0, 45.0, 20.0, 38.0, 25.0]  # 2 of 6 answers too fast

    live_state = make_state(live_config, build_cells(live_config)[0], 1, root=root, now=T0)
    demo_state = make_state(demo_config, build_cells(demo_config)[0], 1, root=ROOT, now=T0)
    live = play(live_config, build_cells(live_config)[0], seconds=seconds, state=live_state)
    demo = play(demo_config, build_cells(demo_config)[0], seconds=seconds, state=demo_state)
    assert live.mode == "live" and demo.mode == "demo"
    assert assess(live).profile == "strict" and assess(demo).profile == "lenient"
    assert apply_exclusions([live])[0].excluded is True
    assert apply_exclusions([demo])[0].excluded is False
