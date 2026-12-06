"""Tests for engine/quality.py: flags, profiles and the bot flag score."""

from session_builders import load, play

from engine.quality import LENIENT, STRICT, assess, profile_for_mode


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
