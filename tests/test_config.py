"""Tests for engine/config.py. Configs are inline YAML written to tmp_path."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from engine.config import (
    ConfigError,
    StudyConfig,
    config_hash,
    config_json_schema,
    load_config,
)

MINIMAL = """
study_id: t
version: 0.1.0
title: Test
design:
  type: within
  task_types: [truth_chain]
materials:
  problems: materials/puzzles.yaml
  aid_library: aids/demo_strategies_v1.jsonl
  aid_display: both
  aid_label: Aid
caps: {max_sessions: 10, starts_per_ip_per_hour: 5}
analysis: {primary: p, planned_n: 20}
"""


def write(tmp_path: Path, text: str, name: str = "study.yaml") -> Path:
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def test_minimal_config_loads_with_defaults(tmp_path: Path) -> None:
    config, warnings = load_config(write(tmp_path, MINIMAL))
    assert config.mode == "demo"
    assert config.explain_mode is False
    assert config.practice_items == 1
    assert config.materials.problems == "materials/puzzles.yaml"  # stored as given
    assert warnings == []


def test_full_section_6_style_config_loads(tmp_path: Path) -> None:
    text = (
        MINIMAL
        + """
explain_mode: true
exclusions:
  - failed_attention_item
  - fraction_fast_above: 0.5
  - incomplete_session
  - bot_flag_score_at_least: 2
flow:
  comprehension_check:
    must_pass: true
    max_attempts: 3
    questions:
      - id: q1
        prompt: "TODO(Billy): comprehension question 1"
        options: [{id: A, text: "TODO(Billy): option A"}, {id: B, text: "TODO(Billy): option B"}]
        answer: A
checks: {log_events: [paste, copy, blur, visibility]}
participants:
  allowlist: null
  completion: {mode: code, code_prefix: DEMO, redirect_url: null}
"""
    )
    config, _ = load_config(write(tmp_path, text))
    assert config.exclusions[1].fraction_fast_above == 0.5
    assert config.exclusions[0] == "failed_attention_item"


def test_unknown_field_rejected_naming_it(tmp_path: Path) -> None:
    with pytest.raises(ConfigError) as exc:
        load_config(write(tmp_path, MINIMAL + "bogus_field: 1\n"))
    assert "bogus_field" in str(exc.value)
    assert "study.yaml" in str(exc.value)


def test_unknown_field_in_nested_block_rejected(tmp_path: Path) -> None:
    text = MINIMAL.replace("planned_n: 20", "planned_n: 20, extra_thing: 1")
    with pytest.raises(ConfigError, match=r"analysis\.extra_thing"):
        load_config(write(tmp_path, text))


def test_live_mode_forces_explain_mode_off_with_warning(tmp_path: Path) -> None:
    config, warnings = load_config(write(tmp_path, MINIMAL + "mode: live\nexplain_mode: true\n"))
    assert config.explain_mode is False
    assert len(warnings) == 1
    assert "explain_mode" in warnings[0]


def test_live_mode_without_explain_mode_has_no_warning(tmp_path: Path) -> None:
    _, warnings = load_config(write(tmp_path, MINIMAL + "mode: live\n"))
    assert warnings == []


def test_demo_mode_keeps_explain_mode(tmp_path: Path) -> None:
    config, warnings = load_config(write(tmp_path, MINIMAL + "explain_mode: true\n"))
    assert config.explain_mode is True
    assert warnings == []


def test_hash_ignores_key_order_and_whitespace(tmp_path: Path) -> None:
    reordered = """
analysis:   {planned_n: 20,   primary: p}
caps: {starts_per_ip_per_hour: 5, max_sessions: 10}


materials:
    problems: materials/puzzles.yaml
    aid_library: aids/demo_strategies_v1.jsonl
    aid_label: Aid
    aid_display: both
design:
    task_types: [truth_chain]
    type: within
title: Test
version: 0.1.0
study_id: t
"""
    a, _ = load_config(write(tmp_path, MINIMAL, "a.yaml"))
    b, _ = load_config(write(tmp_path, reordered, "b.yaml"))
    assert config_hash(a) == config_hash(b)


def test_hash_changes_when_a_value_changes(tmp_path: Path) -> None:
    a, _ = load_config(write(tmp_path, MINIMAL, "a.yaml"))
    b, _ = load_config(write(tmp_path, MINIMAL.replace("planned_n: 20", "planned_n: 21"), "b.yaml"))
    assert config_hash(a) != config_hash(b)
    assert len(config_hash(a)) == 64


@pytest.mark.parametrize(
    ("extra", "field"),
    [
        ("mode: staging\n", "mode"),
        ("practice_items: -1\n", "practice_items"),
        ("explain_mode: maybe\n", "explain_mode"),
        ("mode: live\nexplain_mode: maybe\n", "explain_mode"),
        ("exclusions: [made_up_rule]\n", "exclusions"),
        (
            "exclusions:\n  - fraction_fast_above: 0.5\n    bot_flag_score_at_least: 2\n",
            "exclusions",
        ),
        ("exclusions:\n  - unknown_rule: 1\n", "exclusions"),
    ],
)
def test_invalid_values_rejected(tmp_path: Path, extra: str, field: str) -> None:
    with pytest.raises(ConfigError, match=field):
        load_config(write(tmp_path, MINIMAL + extra))


def test_invalid_design_type_and_missing_required_field(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match=r"design\.type"):
        load_config(write(tmp_path, MINIMAL.replace("within", "sideways")))
    with pytest.raises(ConfigError, match="caps"):
        load_config(write(tmp_path, MINIMAL.replace("caps:", "caps_x:")))


def test_file_level_errors_name_the_file(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="missing.yaml"):
        load_config(tmp_path / "missing.yaml")
    with pytest.raises(ConfigError, match="bad.yaml"):
        load_config(write(tmp_path, "a: [unclosed", "bad.yaml"))
    with pytest.raises(ConfigError, match="mapping"):
        load_config(write(tmp_path, "- just\n- a list\n", "list.yaml"))


def test_json_schema_describes_config() -> None:
    schema = config_json_schema()
    assert schema["additionalProperties"] is False
    assert "mode" in schema["properties"]
    assert schema["properties"]["mode"]["enum"] == ["demo", "live"]


def test_every_field_has_a_description() -> None:
    schema = config_json_schema()
    missing = [
        f"{name}.{field}"
        for name, definition in {"StudyConfig": schema, **schema["$defs"]}.items()
        for field, spec in definition.get("properties", {}).items()
        if "description" not in spec
    ]
    assert missing == []


def _demo_config(tmp_path: Path, extra: str = "") -> StudyConfig:
    return load_config(write(tmp_path, MINIMAL + extra))[0]


def test_constructor_enforces_live_rule(tmp_path: Path) -> None:
    data = _demo_config(tmp_path).model_dump()
    assert StudyConfig(**{**data, "mode": "live", "explain_mode": True}).explain_mode is False


def test_model_copy_cannot_bypass_live_rule(tmp_path: Path) -> None:
    demo = _demo_config(tmp_path, "explain_mode: true\n")
    assert demo.explain_mode is True
    assert demo.model_copy(update={"mode": "live"}).explain_mode is False
    live = _demo_config(tmp_path, "mode: live\n")
    assert live.model_copy(update={"explain_mode": True}).explain_mode is False


def test_config_is_read_only(tmp_path: Path) -> None:
    live = _demo_config(tmp_path, "mode: live\n")
    with pytest.raises(ValidationError):
        live.explain_mode = True  # type: ignore[misc]


@pytest.mark.parametrize("value", ['"yes"', "1", "true"])
def test_warning_for_any_truthy_explain_mode_in_live(tmp_path: Path, value: str) -> None:
    _, warnings = load_config(write(tmp_path, MINIMAL + f"mode: live\nexplain_mode: {value}\n"))
    assert len(warnings) == 1


def test_duplicate_task_types_rejected(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="duplicates"):
        load_config(write(tmp_path, MINIMAL.replace("[truth_chain]", "[a, a]")))


def test_between_requires_conditions(tmp_path: Path) -> None:
    between = MINIMAL.replace("within", "between")
    with pytest.raises(ConfigError, match="at least 2"):
        load_config(write(tmp_path, between))
    with pytest.raises(ConfigError, match="unique"):
        load_config(
            write(tmp_path, between.replace("task_types:", "conditions: [x, x]\n  task_types:"))
        )
    ok = between.replace(
        "task_types:", "conditions: [hint, no_hint]\n  aided_condition: hint\n  task_types:"
    )
    assert load_config(write(tmp_path, ok))[0].design.conditions == ("hint", "no_hint")


def test_within_must_not_set_conditions(tmp_path: Path) -> None:
    text = MINIMAL.replace("task_types:", "conditions: [a, b]\n  task_types:")
    with pytest.raises(ConfigError, match="within design must not"):
        load_config(write(tmp_path, text))


def test_redirect_requires_url(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="redirect_url"):
        load_config(write(tmp_path, MINIMAL + "participants: {completion: {mode: redirect}}\n"))


def test_duplicate_yaml_key_rejected_naming_key_and_file(tmp_path: Path) -> None:
    with pytest.raises(ConfigError) as exc:
        load_config(write(tmp_path, MINIMAL + "mode: demo\nmode: live\n", "dup.yaml"))
    assert "mode" in str(exc.value)
    assert "dup.yaml" in str(exc.value)


def test_unhashable_yaml_key_is_a_config_error(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="keys.yaml"):
        load_config(write(tmp_path, MINIMAL + "? [a, b]\n: 1\n", "keys.yaml"))


def test_list_fields_are_immutable(tmp_path: Path) -> None:
    config = _demo_config(tmp_path, "exclusions: [failed_attention_item]\n")
    for items in (config.design.task_types, config.exclusions, config.checks.log_events):
        assert isinstance(items, tuple)
        assert not hasattr(items, "append")


def test_scratch_pad_is_a_model_with_defaults_and_rejects_a_bare_bool(tmp_path: Path) -> None:
    config = _demo_config(tmp_path)
    assert config.flow.scratch_pad.enabled is True and config.flow.scratch_pad.record is True
    config = _demo_config(tmp_path, "flow: {scratch_pad: {enabled: true, record: false}}\n")
    assert config.flow.scratch_pad.record is False
    with pytest.raises(ConfigError, match="flow.scratch_pad"):
        _demo_config(tmp_path, "flow: {scratch_pad: true}\n")


def test_aid_selection_accepts_per_item(tmp_path: Path) -> None:
    text = MINIMAL.replace(
        "problems: materials/puzzles.yaml",
        "problems: x.yaml\n  aid_selection: per_item\n  aid_display: with_each_item",
    ).replace("  aid_display: both\n", "")
    assert load_config(write(tmp_path, text))[0].materials.aid_selection == "per_item"


@pytest.mark.parametrize("display", ["before_block", "both"])
def test_per_item_aids_reject_other_displays(tmp_path: Path, display: str) -> None:
    text = MINIMAL.replace(
        "aid_display: both", f"aid_display: {display}\n  aid_selection: per_item"
    )
    with pytest.raises(ConfigError, match="per_item needs aid_display with_each_item"):
        load_config(write(tmp_path, text))


@pytest.mark.parametrize("display", ["before_block", "with_each_item", "both"])
def test_each_aid_display_loads_for_general_aids(tmp_path: Path, display: str) -> None:
    text = MINIMAL.replace("aid_display: both", f"aid_display: {display}")
    assert load_config(write(tmp_path, text))[0].materials.aid_display == display


def test_aid_display_and_label_are_required_and_checked(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="materials.aid_display"):
        load_config(write(tmp_path, MINIMAL.replace("  aid_display: both\n", "")))
    with pytest.raises(ConfigError, match="materials.aid_label"):
        load_config(write(tmp_path, MINIMAL.replace("  aid_label: Aid\n", "")))
    with pytest.raises(ConfigError, match="materials.aid_display"):
        load_config(write(tmp_path, MINIMAL.replace("aid_display: both", "aid_display: always")))


def test_aid_kind_accepts_generic_text(tmp_path: Path) -> None:
    text = MINIMAL.replace("aid_display: both", "aid_display: both\n  aid_kind: text")
    assert load_config(write(tmp_path, text))[0].materials.aid_kind == "text"


def comprehension_text(questions: str) -> str:
    return (
        MINIMAL
        + "flow:\n  comprehension_check:\n    must_pass: true\n    max_attempts: 2\n"
        + questions
    )


QUESTION = (
    '      - {id: q1, prompt: "p", options: [{id: A, text: "a"}, {id: B, text: "b"}], answer: A}\n'
)


def test_comprehension_questions_load(tmp_path: Path) -> None:
    config, _ = load_config(write(tmp_path, comprehension_text("    questions:\n" + QUESTION)))
    assert config.flow.comprehension_check.questions[0].answer == "A"


def test_comprehension_duplicate_question_id_rejected(tmp_path: Path) -> None:
    text = comprehension_text("    questions:\n" + QUESTION + QUESTION)
    with pytest.raises(ConfigError, match="question ids must be unique"):
        load_config(write(tmp_path, text))


def test_comprehension_answer_not_an_option_rejected(tmp_path: Path) -> None:
    text = comprehension_text("    questions:\n" + QUESTION.replace("answer: A", "answer: Z"))
    with pytest.raises(ConfigError, match="answer 'Z' is not one of"):
        load_config(write(tmp_path, text))


def test_comprehension_duplicate_option_id_rejected(tmp_path: Path) -> None:
    text = comprehension_text("    questions:\n" + QUESTION.replace("id: B", "id: A"))
    with pytest.raises(ConfigError, match="option ids must be unique"):
        load_config(write(tmp_path, text))


def test_enabled_comprehension_check_needs_a_question(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="questions"):
        load_config(write(tmp_path, comprehension_text("    questions: []\n")))
    with pytest.raises(ConfigError, match="questions"):
        load_config(write(tmp_path, comprehension_text("")))


def test_comprehension_empty_prompt_or_option_text_rejected(tmp_path: Path) -> None:
    empty_prompt = QUESTION.replace('prompt: "p"', 'prompt: ""')
    with pytest.raises(ConfigError, match="prompt"):
        load_config(write(tmp_path, comprehension_text("    questions:\n" + empty_prompt)))
    empty_option = QUESTION.replace('text: "a"', 'text: ""')
    with pytest.raises(ConfigError, match="text"):
        load_config(write(tmp_path, comprehension_text("    questions:\n" + empty_option)))


def check_text(max_attempts: int, show: str, options: int) -> str:
    opts = ", ".join(f'{{id: O{i}, text: "t"}}' for i in range(options))
    return (
        MINIMAL
        + f"flow:\n  comprehension_check:\n    must_pass: true\n    max_attempts: {max_attempts}\n"
        + show
        + f'    questions:\n      - {{id: q1, prompt: "p", options: [{opts}], answer: O0}}\n'
    )


SHOWN = "    show_wrong_questions: true\n"


def test_show_wrong_questions_defaults_to_false(tmp_path: Path) -> None:
    config, warnings = load_config(write(tmp_path, check_text(3, "", 3)))
    assert config.flow.comprehension_check.show_wrong_questions is False
    assert warnings == []


@pytest.mark.parametrize(
    ("attempts", "show", "options", "warns"),
    [
        (3, SHOWN, 3, True),
        (4, SHOWN, 3, True),
        (2, SHOWN, 4, False),
        (3, "    show_wrong_questions: false\n", 3, False),
        (3, "", 3, False),
    ],
)
def test_elimination_warning(
    tmp_path: Path, attempts: int, show: str, options: int, warns: bool
) -> None:
    _, warnings = load_config(write(tmp_path, check_text(attempts, show, options)))
    if warns:
        assert len(warnings) == 1 and "show_wrong_questions" in warnings[0]
    else:
        assert warnings == []


def test_whitespace_only_text_is_rejected(tmp_path: Path) -> None:
    blank_prompt = QUESTION.replace('prompt: "p"', 'prompt: "   "')
    with pytest.raises(ConfigError, match="prompt"):
        load_config(write(tmp_path, comprehension_text("    questions:\n" + blank_prompt)))
    blank_option = QUESTION.replace('text: "a"', 'text: " \\t "')
    with pytest.raises(ConfigError, match="text"):
        load_config(write(tmp_path, comprehension_text("    questions:\n" + blank_option)))
    with pytest.raises(ConfigError, match="aid_label"):
        load_config(write(tmp_path, MINIMAL.replace("aid_label: Aid", 'aid_label: "  "')))
