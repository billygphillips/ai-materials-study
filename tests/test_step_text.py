"""The drafted text of the participant steps (engine/step_text.py) and the demo questions."""

import re
from datetime import UTC, datetime

import pytest

from engine.instructions import build_instructions
from engine.state import make_state, public_state
from tests.session_builders import ROOT, load

T0 = datetime(2026, 12, 6, 12, 0, tzinfo=UTC)
# Words that would tell an unaided participant that an aid exists (the hints demo's aid is a hint).
AID_WORDS = re.compile(
    r"\b(hints?|aids?|strateg(?:y|ies)|tips?|clues?|assist(?:ance)?|guidance)\b", re.I
)
HOPE_WORDS = ("better", "improve", "helps", "helpful", "hypothes", "expect", "raise")


def _states(name: str, *, aided: bool):
    config, cells = load(name)
    cell = next(c for c in cells if bool(c.aided) == aided)
    return config, make_state(config, cell, 1, root=ROOT, now=T0)


def _all_texts(state) -> list[str]:
    """The text of every step in the session, plus the screened-out text."""
    texts = []
    for i in range(len(state.steps)):
        shown = public_state(state.model_copy(update={"current": i}))
        if shown.text:
            texts.append(shown.text)
    out = state.model_copy(update={"status": "screened_out"})
    texts.append(public_state(out).text)
    return texts


def test_hints_demo_questions_and_unaided_texts_never_mention_an_aid() -> None:
    # Between design: the comprehension questions are shared by both conditions, and the
    # unaided group is never told an aid exists.
    config, state = _states("hints_demo", aided=False)
    texts = [config.participant_title, build_instructions(config, aided=False), *_all_texts(state)]
    for q in config.flow.comprehension_check.questions:
        texts.append(q.prompt)
        texts.extend(o.text for o in q.options)
    for text in texts:
        assert not AID_WORDS.search(text), text
        assert not any(w in text.lower() for w in HOPE_WORDS), text


def test_the_aid_word_check_can_fail() -> None:
    assert AID_WORDS.search("You may use the hint.")
    assert AID_WORDS.search("Some puzzles come with a strategy.")


@pytest.mark.parametrize("name", ["strategy_demo", "hints_demo"])
def test_questions_have_four_options_one_answer_and_no_placeholder(name: str) -> None:
    config, state = _states(name, aided=True)
    for q in config.flow.comprehension_check.questions:
        assert [o.id for o in q.options] == ["A", "B", "C", "D"]
        assert q.answer in {"A", "B", "C", "D"}
    for text in _all_texts(state):
        assert "TODO" not in text


def test_questions_are_true_of_the_generated_instructions() -> None:
    hints, _ = load("hints_demo")
    q = {x.id: x for x in hints.flow.comprehension_check.questions}
    right = {k: next(o.text for o in v.options if o.id == v.answer) for k, v in q.items()}
    instructions = build_instructions(hints, aided=True)
    assert "exactly one is correct" in instructions and right["q1"] == "Exactly one"
    assert "1 practice puzzle (not counted" in instructions
    assert right["q2"] == "One, and it is not counted"

    strategy, _ = load("strategy_demo")
    q = {x.id: x for x in strategy.flow.comprehension_check.questions}
    right = {k: next(o.text for o in v.options if o.id == v.answer) for k, v in q.items()}
    instructions = build_instructions(strategy)
    assert "if you do not pass, the study ends" in instructions and right["q1"] == "The study ends"
    assert right["q2"] == "You can decide for yourself whether to use it"
    assert "You may use it or not" in instructions
    assert strategy.flow.comprehension_check.questions[1].prompt.startswith(
        "Some groups of puzzles come with a strategy"
    )


def test_text_steps_have_text_and_live_consent_has_no_demo_note() -> None:
    config, state = _states("strategy_demo", aided=True)
    kinds = {s.kind for s in state.steps}
    assert {"consent", "comprehension", "recall", "feedback", "final", "complete"} <= kinds
    texts = _all_texts(state)
    assert all(t.strip() for t in texts)
    live = config.model_copy(update={"mode": "live"})
    from engine.step_text import complete_text, consent_text

    assert "demonstration" in consent_text(config)
    assert "deleted after 24 hours" in consent_text(config)  # the cleanup job (#54)
    assert consent_text(config).count("demonstration") == 1
    assert complete_text(config).count("demonstration") == 1
    assert "Nothing you enter is used in research" in consent_text(config)
    assert "demonstration" not in consent_text(live)
    assert "24 hours" not in consent_text(live)
    assert "invited to take part" in consent_text(live)
    assert "demonstration" not in complete_text(live)


def _flow(config, **scratch):
    pad = config.flow.scratch_pad.model_copy(update=scratch)
    return config.model_copy(update={"flow": config.flow.model_copy(update={"scratch_pad": pad})})


def test_consent_lists_what_is_recorded_from_the_config() -> None:
    from engine.step_text import consent_text

    strategy, _ = load("strategy_demo")
    text = consent_text(strategy)
    assert "ID from the link" in text and "how long each took" in text
    assert "pasting text, copying text or leaving this page" in text
    assert "scratch pad is stored" in text  # strategy_demo records the scratch pad
    assert "scratch pad is stored" not in consent_text(_flow(strategy, record=False))
    assert "scratch pad is stored" not in consent_text(_flow(strategy, enabled=False))

    hints, _ = load("hints_demo")
    assert hints.flow.scratch_pad.record is False
    assert "scratch pad is stored" not in consent_text(hints)

    quiet = strategy.model_copy(
        update={"checks": strategy.checks.model_copy(update={"log_events": ()})}
    )
    assert "browser activity" not in consent_text(quiet)
    some = strategy.model_copy(
        update={"checks": strategy.checks.model_copy(update={"log_events": ("paste",)})}
    )
    assert "browser activity: pasting text." in consent_text(some)


def test_instructions_promise_what_the_feedback_step_gives() -> None:
    from engine.step_text import feedback_text

    config, _ = load("strategy_demo")
    assert "a short question and a short message" in build_instructions(config)
    assert feedback_text(config)  # a message, not scores


# Studies supply their own step text (#83) --------------------------------------------------

from engine.config import ConfigError, config_hash, validate_config  # noqa: E402
from engine.step_text import (  # noqa: E402
    DEMO_DELETION,
    DEMO_NOTE,
    complete_text,
    comprehension_text,
    consent_text,
    feedback_text,
    final_text,
    recall_text,
    screened_out_text,
)
from engine.validate import _launch_guard  # noqa: E402

OWN = "Text written by the researcher and approved by the ethics board."


def _raw(name: str) -> dict:
    import yaml

    return yaml.safe_load((ROOT / "config" / f"{name}.yaml").read_text())


def _with_text(name: str = "strategy_demo", *, mode: str = "demo", **texts):
    data = _raw(name)
    data["mode"] = mode
    if mode == "live":
        data["explain_mode"] = False
    data["flow"]["step_text"] = texts
    return validate_config(data)


def test_defaults_are_used_without_overrides() -> None:
    config, _ = load("strategy_demo")
    assert config.flow.step_text.model_dump(exclude_defaults=True) == {}
    assert "voluntary" in consent_text(config)
    assert "Thank you for taking part" in complete_text(config)


def test_every_override_replaces_its_step_text_unchanged() -> None:
    config, _ = _with_text(
        consent=OWN + " consent",
        comprehension=OWN + " comprehension",
        recall=OWN + " recall",
        feedback=OWN + " feedback",
        complete=OWN + " complete",
        screened_out=OWN + " screened",
    )
    assert consent_text(config) == OWN + " consent"
    assert comprehension_text(config) == OWN + " comprehension"
    assert recall_text(config) == OWN + " recall"
    assert feedback_text(config) == OWN + " feedback"
    assert complete_text(config) == OWN + " complete"
    assert screened_out_text(config) == OWN + " screened"


def test_overrides_reach_the_public_state_unchanged() -> None:
    config, cells = _with_text(
        consent="  Paragraph one of the consent.\n\nParagraph two, with <b>tags</b> & symbols.  ",
        complete=OWN + " complete",
        recall=OWN + " recall",
        feedback=OWN + " feedback",
        comprehension=OWN + " comprehension",
        screened_out=OWN + " screened",
    )
    from engine.design import build_cells

    state = make_state(config, build_cells(config)[0], 1, root=ROOT, now=T0)
    shown = {}
    for i, step in enumerate(state.steps):
        shown.setdefault(step.kind, public_state(state.model_copy(update={"current": i})).text)
    assert shown["consent"] == config.flow.step_text.consent
    assert shown["complete"] == OWN + " complete"
    assert shown["recall"] == OWN + " recall"
    assert shown["feedback"] == OWN + " feedback"
    assert shown["comprehension"] == OWN + " comprehension"
    out = state.model_copy(update={"status": "screened_out"})
    assert public_state(out).text == OWN + " screened"


def test_final_question_override_by_name() -> None:
    data = _raw("strategy_demo")
    assert data["flow"]["final_questions"]
    name = data["flow"]["final_questions"][0]
    data["flow"]["step_text"] = {"final": {name: OWN + " final"}}
    config, _ = validate_config(data)
    assert final_text(config, name) == OWN + " final"
    data["flow"]["step_text"] = {"final": {"not_asked": OWN + " final"}}
    with pytest.raises(ConfigError, match="not_asked"):
        validate_config(data)


@pytest.mark.parametrize("field", ["consent", "complete", "recall"])
@pytest.mark.parametrize("bad", ["", "   \n ", "too short", "x" * 3001])
def test_step_text_is_validated_like_instructions(field: str, bad: str) -> None:
    data = _raw("strategy_demo")
    data["flow"]["step_text"] = {field: bad}
    with pytest.raises(ConfigError, match=field):
        validate_config(data)


def test_unknown_step_text_field_is_refused() -> None:
    data = _raw("strategy_demo")
    data["flow"]["step_text"] = {"consnet": OWN}
    with pytest.raises(ConfigError):
        validate_config(data)


def test_unset_step_text_leaves_the_config_hash_unchanged() -> None:
    config, _ = load("strategy_demo")
    with_text, _ = _with_text(consent=OWN)
    assert config_hash(config) != config_hash(with_text)
    # The demo hash moved only with the sample sizes (#104); an unset step_text adds nothing.
    assert config_hash(config).startswith("9e181d279e85")


def test_demo_note_not_added_to_an_override_in_either_mode() -> None:
    demo, _ = _with_text(consent=OWN, complete=OWN + " complete")
    live, _ = _with_text(mode="live", consent=OWN, complete=OWN + " complete")
    for config in (demo, live):
        assert DEMO_NOTE not in consent_text(config)
        assert DEMO_NOTE not in complete_text(config)
    # and the built-in live text has none either
    built_in = load("strategy_demo")[0].model_copy(update={"mode": "live"})
    assert DEMO_NOTE not in consent_text(built_in) + complete_text(built_in)


def test_launch_guard_refuses_live_with_default_consent_or_debrief() -> None:
    both, _ = _with_text(mode="live")
    errors = _launch_guard(both, None, None)
    assert len(errors) == 2
    assert "consent text is still the built-in default" in errors[0]
    assert "flow.step_text.consent" in errors[0]
    assert "debrief text is still the built-in default" in errors[1]
    only_debrief, _ = _with_text(mode="live", consent=OWN)
    assert len(_launch_guard(only_debrief, None, None)) == 1
    only_consent, _ = _with_text(mode="live", complete=OWN)
    assert "consent" in _launch_guard(only_consent, None, None)[0]
    ok, _ = _with_text(mode="live", consent=OWN, complete=OWN)
    assert _launch_guard(ok, None, None) == []


def test_launch_guard_does_not_ask_for_consent_text_when_there_is_no_consent_step() -> None:
    data = _raw("strategy_demo")
    data.update(mode="live", explain_mode=False)
    data["flow"].update(consent=False, step_text={"complete": OWN})
    config, _ = validate_config(data)
    assert _launch_guard(config, None, None) == []


def test_launch_guard_refuses_the_demo_note_in_a_live_override() -> None:
    config, _ = _with_text(
        mode="live", consent=OWN + " " + DEMO_NOTE, complete=OWN + " " + DEMO_NOTE
    )
    errors = _launch_guard(config, None, None)
    assert len(errors) == 2 and all("demonstration note" in e for e in errors)


def test_demo_mode_never_needs_overrides() -> None:
    config, _ = load("strategy_demo")
    assert _launch_guard(config, None, None) == []


def test_live_consent_override_without_scratch_pad_warns() -> None:
    _, warnings = _with_text(mode="live", consent=OWN, complete=OWN)
    assert any("scratch pad is recorded" in w for w in warnings)
    _, ok = _with_text(
        mode="live", consent=OWN + " What you type in the scratch pad is kept.", complete=OWN
    )
    assert not any("scratch pad" in w for w in ok)
    _, demo = _with_text(consent=OWN)
    assert not any("scratch pad" in w for w in demo)  # only a live study is warned


def test_consent_override_with_no_consent_step_warns() -> None:
    data = _raw("strategy_demo")
    data["flow"].update(consent=False, step_text={"consent": OWN})
    _, warnings = validate_config(data)
    assert any("flow.consent is false" in w for w in warnings)


def test_demo_consent_and_debrief_say_data_is_deleted_after_24_hours() -> None:
    config, _ = load("strategy_demo")
    assert DEMO_DELETION == "Demo data is deleted after 24 hours."
    assert DEMO_DELETION in consent_text(config)
    assert DEMO_DELETION in complete_text(config)


def test_live_texts_and_overrides_never_promise_deletion() -> None:
    live = load("strategy_demo")[0].model_copy(update={"mode": "live"})
    own, _ = _with_text(consent=OWN, complete=OWN)
    for config in (live, own):
        assert DEMO_DELETION not in consent_text(config) + complete_text(config)


# Explain mode: design decisions per step kind (issue #107) -----------------------------------
from engine.step_text import STEP_KINDS, explain_decisions, explain_decisions_by_kind  # noqa: E402

WORSE_WORDS = re.compile(r"\b(better|worse|improve|helps?|hypothes\w*|should|expect\w*)\b", re.I)


def test_decisions_exist_for_every_kind_and_use_plain_words() -> None:
    for name in ("strategy_demo", "hints_demo"):
        config, _ = load(name)
        by_kind = explain_decisions_by_kind(config)
        assert set(by_kind) == set(STEP_KINDS)
        for kind, lines in by_kind.items():
            assert all(line and line.endswith((".", ")")) for line in lines), kind
            assert not any(WORSE_WORDS.search(line) for line in lines), (name, kind, lines)
        assert by_kind["item"] and by_kind["practice"] and by_kind["complete"]


def test_decisions_differ_between_the_within_and_between_studies() -> None:
    within, _ = load("strategy_demo")
    between, _ = load("hints_demo")
    w = " ".join(explain_decisions(within, "instructions"))
    b = " ".join(explain_decisions(between, "instructions"))
    assert "Within-subjects" in w and "Latin square" in w
    assert "Between-subjects" in b and "Latin square" not in b


def test_scratch_pad_decision_only_when_recorded() -> None:
    recorded, _ = load("strategy_demo")  # scratch pad recorded
    not_recorded, _ = load("hints_demo")  # offered, not stored
    assert any("Scratch pad" in x for x in explain_decisions(recorded, "item"))
    assert not any("cratch" in x for x in explain_decisions(not_recorded, "item"))
    off = recorded.model_copy(
        update={
            "flow": recorded.flow.model_copy(
                update={
                    "scratch_pad": recorded.flow.scratch_pad.model_copy(update={"enabled": False})
                }
            )
        }
    )
    assert not any("cratch" in x for x in explain_decisions(off, "item"))


def test_item_decisions_are_the_same_for_every_item_and_name_no_answer() -> None:
    config, _ = load("strategy_demo")
    lines = explain_decisions(config, "item")
    assert any("Attention item" in x for x in lines)
    assert any("never reaches the browser" in x for x in lines)
    # The lists depend on the config and the kind only, so the attention item cannot be told
    # apart from any other item.
    assert lines == explain_decisions(config, "item")
    no_check = config.model_copy(
        update={"checks": config.checks.model_copy(update={"attention_item": False})}
    )
    assert not any("Attention" in x for x in explain_decisions(no_check, "item"))


def test_comprehension_attempt_limit_and_exclusions_come_from_the_config() -> None:
    config, _ = load("strategy_demo")
    limit = config.flow.comprehension_check.max_attempts
    assert any(f"{limit} attempt" in x for x in explain_decisions(config, "comprehension"))
    assert any("fixed in advance" in x for x in explain_decisions(config, "complete"))
    none = config.model_copy(update={"exclusions": ()})
    assert not any("fixed in advance" in x for x in explain_decisions(none, "complete"))


def test_aid_label_is_shown_and_source_is_not_named() -> None:
    config, _ = load("hints_demo")
    line = next(x for x in explain_decisions(config, "aid") if x.startswith("Aid and its origin"))
    assert f"'{config.materials.aid_label}'" in line
    assert "not shown to them" in line


def _with(config, **flow_updates):
    return config.model_copy(update={"flow": config.flow.model_copy(update=flow_updates)})


def test_attention_line_is_true_and_never_calls_the_item_scored_or_hidden() -> None:
    config, _ = load("strategy_demo")
    line = next(x for x in explain_decisions(config, "item") if x.startswith("Attention item"))
    assert "It is not scored" in line and "scored puzzle" not in line
    assert "does not stand out" not in line and "looks like" not in line
    assert "exclusion" in line  # strategy_demo lists failed_attention_item


def test_comprehension_line_claims_only_passing_the_check() -> None:
    config, _ = load("strategy_demo")
    text = " ".join(explain_decisions(config, "comprehension"))
    assert "without passing the check" in text and "understood" not in text
    one = _with(
        config,
        comprehension_check=config.flow.comprehension_check.model_copy(update={"max_attempts": 1}),
    )
    assert "after 1 attempt is stopped" in " ".join(explain_decisions(one, "comprehension"))


def test_demo_chosen_between_session_does_not_claim_no_choice() -> None:
    config, _ = load("hints_demo")
    normal = " ".join(explain_decisions(config, "instructions"))
    chosen = " ".join(explain_decisions(config, "instructions", demo_chosen=True))
    assert "not a choice made by the participant" in normal
    assert "not a choice" not in chosen and "was chosen" in chosen


def test_overridden_feedback_and_instructions_get_neutral_lines() -> None:
    config, _ = load("strategy_demo")
    text = "A study's own words that are long enough to pass validation."
    over = _with(
        config,
        instructions_text=text,
        step_text=config.flow.step_text.model_copy(update={"feedback": text}),
    )
    assert any("written by the study" in x for x in explain_decisions(over, "instructions"))
    assert not any("built-in" in x for x in explain_decisions(over, "instructions"))
    assert explain_decisions(over, "feedback") == ["The feedback text is written by the study."]
    assert "built-in" in explain_decisions(config, "feedback")[0]


def test_counterbalancing_wording_for_one_task_type_and_fixed_order() -> None:
    config, _ = load("strategy_demo")
    fixed = config.model_copy(
        update={"design": config.design.model_copy(update={"task_order": "fixed"})}
    )
    assert any("always come in the same order" in x for x in explain_decisions(fixed, "aid"))
    one = config.model_copy(
        update={
            "design": config.design.model_copy(
                update={"task_order": "fixed", "task_types": config.design.task_types[:1]}
            )
        }
    )
    text = " ".join(explain_decisions(one, "aid"))
    assert "order" not in text.split("Counterbalancing")[1].split("Aid display")[0]


def test_explain_decisions_describe_aid_arms_without_naming_an_arm_or_a_source() -> None:
    """Explain mode for a study with arms says what arms are and how they are assigned, that the
    comparisons were fixed in advance and are corrected, and never names an arm or a source."""
    from engine.step_text import explain_decisions_by_kind

    config, _ = load("arms_demo")
    by_kind = explain_decisions_by_kind(config)
    text = " ".join(line for lines in by_kind.values() for line in lines)
    assert "Aid arms: this study compares 2 different aids and one arm without an aid" in text
    assert "rotates which task type gets which arm" in text
    assert "3 comparisons are planned before any data are collected" in text and "Holm" in text
    for secret in ("ai_strategy", "generic_tip", "AI-written", "generic", "human-written"):
        assert secret not in text
    # A study without arms says nothing about arms.
    plain, _ = load("strategy_demo")
    assert "Aid arms" not in " ".join(
        line for lines in explain_decisions_by_kind(plain).values() for line in lines
    )


def test_a_between_arms_study_is_described_by_its_counter_not_a_rotation() -> None:
    from engine.config import StudyConfig
    from engine.step_text import _arms_line

    config, _ = load("arms_demo")
    data = config.model_dump(mode="json")
    data["design"].update(type="between", condition_assignment="balanced", task_order="fixed")
    data["design"].pop("conditions", None)
    between = StudyConfig.model_validate(data)
    line = _arms_line(between)
    assert "puts each participant into one arm" in line and "rotates" not in line
