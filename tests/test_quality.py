"""Tests for engine/quality.py: flags, profiles and the bot flag score."""

import pytest
from session_builders import ROOT, T0, load, play

from engine.config import BotFlagScoreAtLeast, FractionFastAbove
from engine.quality import (
    LENIENT,
    STRICT,
    ExclusionError,
    apply_exclusions,
    assess,
    profile_for_mode,
)
from engine.state import make_state


def names(report) -> set[str]:
    return {f.name for f in report.flags}


def make(**kwargs):
    config, cells = load()
    return play(config, cells[0], **kwargs)


def test_clean_session_has_no_flags() -> None:
    report = assess(make())
    assert report.flags == ()
    assert report.bot_flag_score == 0
    assert report.complete and not report.attention_failed
    assert report.scored_items == 6 and report.timed_items == 6
    assert report.fraction_fast == 0.0


def test_attention_item_failed_flag() -> None:
    report = assess(make(attention_correct=False))
    assert names(report) == {"attention_failed"}
    assert report.attention_failed


def test_too_fast_flag_names_the_numbers() -> None:
    # items 0..5 (item 6 is the attention item or not, whichever the seed gives)
    report = assess(make(seconds=[1.0, 1.0, 1.0, 1.0, 30.0, 45.0, 20.0]))
    flag = next(f for f in report.flags if f.name == "too_fast")
    assert "under 3 s" in flag.reason and " of 6 " in flag.reason
    assert report.fraction_fast is not None and report.fraction_fast > 0.5


def test_uniform_timing_flag() -> None:
    report = assess(make(seconds=20.0))
    assert names(report) == {"uniform_timing"}
    assert "vary by only 0%" in report.flags[0].reason


def test_uniform_timing_needs_enough_items() -> None:
    state = make(seconds=20.0, stop_after_items=4)  # only 4 scored at most
    assert "uniform_timing" not in names(assess(state))


def test_honeypot_flag_any_non_empty_value_and_weight() -> None:
    assert assess(make(honeypot="")).flags == ()
    report = assess(make(honeypot="x"))
    assert names(report) == {"honeypot_filled"}
    assert report.bot_flag_score == LENIENT.weight_honeypot == 2


def test_paste_and_tab_switch_flags_under_the_strict_profile() -> None:
    state = make(events={1: ["paste"], 2: ["blur", "visibility"]})
    report = assess(state, STRICT)
    assert names(report) == {"paste", "tab_switch"}
    assert report.bot_flag_score == 2


def test_clock_skew_responses_and_the_next_one_are_not_timed() -> None:
    # Items 0 and 1 are skewed / right after a skew; both would be "too fast" otherwise.
    state = make(seconds=[1.0, 1.0, 20.0, 35.0, 12.0, 28.0, 17.0], skew_items=frozenset({0}))
    report = assess(state)
    assert any(r.clock_skew for r in state.responses)
    assert report.timed_items == 4  # six scored: one skewed, one after it, four timed
    assert "too_fast" not in names(report)
    assert report.fraction_fast == 0.0


def test_a_skewed_attention_response_makes_the_next_scored_item_uncertain() -> None:
    state = make()
    shown = [s for s in state.steps if s.kind == "item"]
    position = next(n for n, s in enumerate(shown) if s.is_attention)
    skewed = make(skew_items=frozenset({position}))
    lost = 1 if position < len(shown) - 1 else 0  # nothing follows a last attention item
    assert assess(skewed).timed_items == 6 - lost


def test_borderline_session_is_flagged_under_strict_but_not_lenient() -> None:
    # 2 of 6 scored items fast: 33% is above strict (25%) and below lenient (50%).
    state = make(seconds=[1.0, 1.0, 30.0, 45.0, 20.0, 38.0, 25.0])
    assert state.mode == "demo"
    assert assess(state, LENIENT).fraction_fast is not None
    assert "too_fast" not in names(assess(state, LENIENT))
    assert "too_fast" in names(assess(state, STRICT))
    # And the default profile follows the frozen mode.
    assert assess(state).profile == "lenient"


def test_profile_follows_the_frozen_mode() -> None:
    assert profile_for_mode("demo") is LENIENT
    assert profile_for_mode("live") is STRICT


def test_incomplete_session_is_assessed_on_what_exists() -> None:
    state = make(stop_after_items=3)
    report = assess(state)
    assert not report.complete
    assert report.scored_items == 3


# ---------------------------------------------------------------- exclusions


def with_exclusions(config, *rules):
    return config.model_copy(update={"exclusions": rules})


def test_clean_complete_session_is_not_excluded() -> None:
    (result,) = apply_exclusions([make()])
    assert result.excluded is False and result.reasons == ()


def test_each_rule_excludes_with_its_reason() -> None:
    cases = {
        "failed_attention_item": make(attention_correct=False),
        "incomplete_session": make(stop_after_items=2),
        "fraction_fast_above": make(seconds=[1.0, 1.0, 1.0, 1.0, 30.0, 45.0, 20.0]),
        "bot_flag_score_at_least": make(honeypot="x"),
    }
    for rule, state in cases.items():
        (result,) = apply_exclusions([state])
        assert result.excluded, rule
        assert any(r.startswith(rule) for r in result.reasons), (rule, result.reasons)


def with_rules(*rules):
    config, cells = load()
    return config.model_copy(update={"exclusions": rules}), cells


def test_changing_the_config_changes_the_result() -> None:
    # The same suspicious behaviour, judged by the rules each session was frozen with.
    none, cells = with_rules()
    only_attention, _ = with_rules("failed_attention_item")
    score2, _ = with_rules(BotFlagScoreAtLeast(bot_flag_score_at_least=2))
    score3, _ = with_rules(BotFlagScoreAtLeast(bot_flag_score_at_least=3))
    excluded = {}
    for name, config in (("none", none), ("att", only_attention), ("s2", score2), ("s3", score3)):
        state = play(config, cells[0], honeypot="x")  # score 2, attention right
        excluded[name] = apply_exclusions([state])[0].excluded
    assert excluded == {"none": False, "att": False, "s2": True, "s3": False}


def test_thresholds_in_rules_are_used_exactly() -> None:
    below, cells = with_rules(FractionFastAbove(fraction_fast_above=0.3))
    above, _ = with_rules(FractionFastAbove(fraction_fast_above=0.4))
    seconds = [1.0, 1.0, 30.0, 45.0, 20.0, 38.0, 25.0]  # 2 of 6 fast
    assert apply_exclusions([play(below, cells[0], seconds=seconds)])[0].excluded is True
    assert apply_exclusions([play(above, cells[0], seconds=seconds)])[0].excluded is False


def test_a_passed_config_must_match_the_sessions_config() -> None:
    config, cells = load()
    state = play(config, cells[0], honeypot="x")
    assert apply_exclusions([state], config)[0].excluded is True  # same config: fine
    other = config.model_copy(update={"exclusions": ()})
    with pytest.raises(ExclusionError, match="cannot be replaced"):
        apply_exclusions([state], other)


def test_sessions_with_different_configs_in_one_call_are_refused() -> None:
    a, cells = with_rules("incomplete_session")
    b, _ = with_rules()
    with pytest.raises(ExclusionError, match="2 different configs"):
        apply_exclusions([play(a, cells[0]), play(b, cells[0])])


def test_demo_chosen_sessions_are_always_excluded_even_without_rules() -> None:
    config, cells = with_rules()
    chosen = play(
        config, cells[0], state=make_state(config, cells[0], 1, root=ROOT, now=T0, demo_chosen=True)
    )
    plain = play(config, cells[0])
    assert chosen.demo_chosen and not plain.demo_chosen
    first, second = apply_exclusions([chosen]), apply_exclusions([plain])
    assert first[0].excluded and first[0].reasons[0].startswith("demo_chosen")
    assert not second[0].excluded


def test_too_few_timed_items_never_trigger_the_fast_rule() -> None:
    config, cells = load()
    # Alternate scored items skewed: the skewed ones and the ones after them are untimed.
    state = play(config, cells[0], seconds=1.0, skew_items=frozenset({0, 2, 4}))
    report = assess(state)
    assert report.timed_items < LENIENT.min_timed_items
    assert report.fraction_fast is None
    assert "too_fast" not in names(report)
    result = apply_exclusions([state])[0]
    assert not any(r.startswith("fraction_fast_above") for r in result.reasons)


def test_attention_failure_is_one_flag_per_session() -> None:
    report = assess(make(attention_correct=False))
    assert [f.name for f in report.flags].count("attention_failed") == 1


def test_clean_session_has_no_flags_under_strict_either() -> None:
    assert assess(make(), STRICT).flags == ()


def test_without_a_config_the_sessions_own_frozen_rules_apply_and_order_is_kept() -> None:
    sessions = [make(), make(attention_correct=False), make(stop_after_items=1)]
    results = apply_exclusions(sessions)
    assert [r.excluded for r in results] == [False, True, True]


def test_session_without_attention_item_is_not_excluded_by_the_attention_rule() -> None:
    config, cells = load()
    off = config.model_copy(
        update={"checks": {**config.checks.model_dump(), "attention_item": False}}
    )
    state = play(off, cells[0])
    assert apply_exclusions([state])[0].quality.attention_failed is False
    assert apply_exclusions([state])[0].excluded is False
