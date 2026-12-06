"""Data-quality flags for one session, and the bot flag score.

Detection here is probabilistic: every flag is a hint that something looks odd, never proof
that a participant is a bot or inattentive. Flags are recorded and combined into a
`bot_flag_score`; nothing is blocked. What to do with a flagged session is decided by the
exclusion rules in the study config, fixed before data collection (see `apply_exclusions`).

Two profiles hold every threshold and weight in one place (`QualityProfile`). The profile
comes from the session's frozen mode: `demo` uses the lenient one (the public site should
not scare off curious visitors), `live` the strict one (a real study wants to catch more,
at the price of more false alarms).

Timing flags look only at scored items with a known response time. A response with
`clock_skew` has no time, and the response right after it is uncertain (its start time was
the skewed submit), so neither counts as fast or uniform.

The bot flag score is the sum of the weights of the flags that fired.

The thresholds and weights are unvalidated defaults, not measured on real participants:
revisit them after a pilot.
"""

from __future__ import annotations

import statistics
from collections.abc import Sequence
from typing import Literal

from pydantic import Field

from engine.base import FrozenModel
from engine.config import BotFlagScoreAtLeast, FractionFastAbove, StudyConfig, config_hash
from engine.state import Response, SessionState

FlagName = Literal[
    "attention_failed", "too_fast", "uniform_timing", "honeypot_filled", "paste", "tab_switch"
]


class QualityProfile(FrozenModel):
    """Every threshold and weight used to flag sessions. One profile per mode."""

    name: Literal["lenient", "strict"] = Field(description="Profile name.")
    # Too fast: flag when more than this fraction of timed scored items are answered in under
    # checks.min_seconds_per_item. Strict flags a third of items; lenient needs half.
    fast_fraction_above: float = Field(ge=0, le=1)
    # Fewer timed items than this give too little evidence for the fraction (1 of 1 is 100%).
    min_timed_items: int = Field(ge=1)
    # Uniform timing: coefficient of variation (standard deviation / mean) of the response
    # times below this. People vary a lot from item to item (typically 0.3 or more); a script
    # with a fixed delay or tiny jitter does not.
    uniform_cv_below: float = Field(gt=0)
    # Uniform timing needs at least this many timed items, or chance alone can look uniform.
    uniform_min_items: int = Field(ge=2)
    # Paste events on item steps: a pasted answer or pasted puzzle text. Real people paste
    # sometimes (their own scratch text), so lenient tolerates a couple.
    paste_events_at_least: int = Field(ge=1)
    # Tab switches (blur or visibility events) on item steps: looking something up. Phone
    # users switch apps often, so lenient tolerates more.
    tab_switch_events_at_least: int = Field(ge=1)
    # Weights added to bot_flag_score when a flag fires. The honeypot is the strongest signal:
    # a person cannot see the field, so one filled field alone reaches a typical exclusion
    # score of 2. The others are weak on their own and only add up together.
    weight_honeypot: int = Field(ge=0)
    weight_attention: int = Field(ge=0)
    weight_too_fast: int = Field(ge=0)
    weight_uniform: int = Field(ge=0)
    weight_paste: int = Field(ge=0)
    weight_tab_switch: int = Field(ge=0)


LENIENT = QualityProfile(
    name="lenient",
    fast_fraction_above=0.5,
    min_timed_items=3,
    uniform_cv_below=0.05,
    uniform_min_items=6,
    paste_events_at_least=3,
    tab_switch_events_at_least=5,
    weight_honeypot=2,
    weight_attention=1,
    weight_too_fast=1,
    weight_uniform=1,
    weight_paste=1,
    weight_tab_switch=1,
)
STRICT = QualityProfile(
    name="strict",
    fast_fraction_above=0.25,
    min_timed_items=3,
    uniform_cv_below=0.10,
    uniform_min_items=5,
    paste_events_at_least=1,
    tab_switch_events_at_least=2,
    weight_honeypot=2,
    weight_attention=1,
    weight_too_fast=1,
    weight_uniform=1,
    weight_paste=1,
    weight_tab_switch=1,
)


def profile_for_mode(mode: str) -> QualityProfile:
    """Lenient for demo, strict for live."""
    return STRICT if mode == "live" else LENIENT


class QualityFlag(FrozenModel):
    name: FlagName = Field(description="Which check fired.")
    reason: str = Field(description="Short human-readable reason, with the numbers.")
    weight: int = Field(ge=0, description="What this flag adds to bot_flag_score.")


class QualityReport(FrozenModel):
    profile: Literal["lenient", "strict"] = Field(description="Profile the flags were made with.")
    flags: tuple[QualityFlag, ...] = Field(description="Flags that fired, in a fixed order.")
    bot_flag_score: int = Field(ge=0, description="Sum of the weights of the flags.")
    complete: bool = Field(description="True if the session reached the end.")
    attention_failed: bool = Field(description="True if the attention item was answered wrongly.")
    scored_items: int = Field(ge=0, description="Scored items answered.")
    timed_items: int = Field(ge=0, description="Scored items with a trustworthy response time.")
    fraction_fast: float | None = Field(
        description="Share of timed items under min_seconds_per_item; null with fewer timed "
        "items than the profile's min_timed_items (too little evidence)."
    )


def timed_scored_responses(responses: tuple[Response, ...]) -> list[Response]:
    """Scored item responses with a response time that can be trusted: not skewed, and not
    the response right after a skewed one."""
    timed: list[Response] = []
    previous_skewed = False
    for response in responses:
        usable = (
            response.step_kind == "item"
            and not response.is_attention
            and response.response_ms is not None
            and not response.clock_skew
            and not previous_skewed
        )
        if usable:
            timed.append(response)
        previous_skewed = response.clock_skew
    return timed


def assess(state: SessionState, profile: QualityProfile | None = None) -> QualityReport:
    """Compute the quality flags and bot flag score of one session.

    The profile defaults to the one for the session's own frozen mode, and the thresholds
    from the session's own frozen `checks` are used, never a global config.
    """
    profile = profile or profile_for_mode(state.mode)
    checks = state.config.checks
    responses = state.responses
    item_responses = [r for r in responses if r.step_kind == "item"]
    scored = [r for r in item_responses if not r.is_attention]
    flags: list[QualityFlag] = []

    wrong_attention = [
        r
        for r in item_responses
        if r.is_attention and r.chosen_option != state.item(r.item_id).answer
    ]
    attention_failed = bool(wrong_attention)
    if attention_failed:  # one flag per session, whatever the number of attention items
        flags.append(
            QualityFlag(
                name="attention_failed",
                reason=f"{len(wrong_attention)} attention item(s) answered wrongly",
                weight=profile.weight_attention,
            )
        )

    timed = timed_scored_responses(responses)
    ms = [r.response_ms for r in timed if r.response_ms is not None]
    limit_ms = checks.min_seconds_per_item * 1000
    fast = sum(1 for t in ms if t < limit_ms)
    # Below min_timed_items the fraction is null, so neither the flag nor the exclusion rule
    # `fraction_fast_above` can fire on one or two lucky timings (1 of 1 is 100%).
    fraction_fast = fast / len(ms) if len(ms) >= profile.min_timed_items else None
    if fraction_fast is not None and fraction_fast > profile.fast_fraction_above:
        flags.append(
            QualityFlag(
                name="too_fast",
                reason=f"{fast} of {len(ms)} scored items under {checks.min_seconds_per_item:g} s",
                weight=profile.weight_too_fast,
            )
        )
    if len(ms) >= profile.uniform_min_items:
        mean = statistics.fmean(ms)
        cv = statistics.stdev(ms) / mean if mean > 0 else 0.0
        if cv < profile.uniform_cv_below:
            flags.append(
                QualityFlag(
                    name="uniform_timing",
                    reason=(
                        f"response times of {len(ms)} scored items vary by only "
                        f"{cv:.0%} (below {profile.uniform_cv_below:.0%})"
                    ),
                    weight=profile.weight_uniform,
                )
            )

    filled = [r for r in item_responses if r.honeypot]
    if filled:
        flags.append(
            QualityFlag(
                name="honeypot_filled",
                reason=f"the hidden field was filled on {len(filled)} item(s)",
                weight=profile.weight_honeypot,
            )
        )
    pastes = sum(1 for r in item_responses for e in r.events if e.kind == "paste")
    if pastes >= profile.paste_events_at_least:
        flags.append(
            QualityFlag(
                name="paste",
                reason=f"{pastes} paste event(s) on items (flagged from "
                f"{profile.paste_events_at_least})",
                weight=profile.weight_paste,
            )
        )
    switches = sum(1 for r in item_responses for e in r.events if e.kind in ("blur", "visibility"))
    if switches >= profile.tab_switch_events_at_least:
        flags.append(
            QualityFlag(
                name="tab_switch",
                reason=f"{switches} tab-switch event(s) on items (flagged from "
                f"{profile.tab_switch_events_at_least})",
                weight=profile.weight_tab_switch,
            )
        )

    return QualityReport(
        profile=profile.name,
        flags=tuple(flags),
        bot_flag_score=sum(f.weight for f in flags),
        complete=state.status == "complete",
        attention_failed=attention_failed,
        scored_items=len(scored),
        timed_items=len(ms),
        fraction_fast=fraction_fast,
    )


# ---------------------------------------------------------------- exclusions


class ExclusionError(ValueError):
    """The sessions or config passed to `apply_exclusions` do not belong together."""


class ExclusionResult(FrozenModel):
    excluded: bool = Field(description="True if any rule matched.")
    reasons: tuple[str, ...] = Field(description="One short reason per matching rule.")
    quality: QualityReport = Field(description="The quality report the rules were applied to.")


def apply_exclusions(
    sessions: Sequence[SessionState], config: StudyConfig | None = None
) -> tuple[ExclusionResult, ...]:
    """Apply the exclusion rules, one result per session, in the same order.

    The rules are exactly those in `exclusions` of the config the sessions were frozen with;
    nothing else. Rules are fixed before data collection, so a caller cannot swap in other
    rules afterwards. `config` is optional and only a safety check: if given, its hash must
    equal every session's `config_hash`. All sessions in one call must share one config hash;
    both mismatches raise `ExclusionError`. (To judge sessions from different configs, call
    this once per config.) The quality report uses the session's own frozen mode and `checks`.

    Rules: `failed_attention_item` (wrong answer on the attention item; a session without one
    is not excluded by it), `incomplete_session` (status is not complete, screened-out
    included), `fraction_fast_above` (fraction of too-fast scored items is above the value;
    never fires with fewer timed items than the profile's `min_timed_items`),
    `bot_flag_score_at_least` (score reaches the value).

    One more exclusion is not a config rule but fixed by the design: a session whose
    condition was chosen by a demo visitor (`demo_chosen`) is always excluded, reason
    `demo_chosen`, because its condition was not randomised.
    """
    hashes = {state.config_hash for state in sessions}
    if len(hashes) > 1:
        raise ExclusionError(
            f"the sessions were started with {len(hashes)} different configs "
            f"({', '.join(sorted(h[:12] for h in hashes))}); judge each config separately"
        )
    if config is not None and hashes and hashes != {config_hash(config)}:
        raise ExclusionError(
            f"the given config (hash {config_hash(config)[:12]}) is not the config the sessions "
            f"were started with (hash {sorted(hashes)[0][:12]}); exclusion rules are fixed with "
            "the session's config and cannot be replaced"
        )
    results: list[ExclusionResult] = []
    for state in sessions:
        report = assess(state)
        reasons: list[str] = []
        if state.demo_chosen:
            reasons.append("demo_chosen: a demo visitor chose the condition")
        for rule in state.config.exclusions:
            if rule == "failed_attention_item" and report.attention_failed:
                reasons.append("failed_attention_item: the attention item was answered wrongly")
            elif rule == "incomplete_session" and not report.complete:
                reasons.append(f"incomplete_session: the session is {state.status}")
            elif isinstance(rule, FractionFastAbove):
                fraction = report.fraction_fast
                if fraction is not None and fraction > rule.fraction_fast_above:
                    reasons.append(
                        f"fraction_fast_above: {fraction:.2f} of scored items were too fast "
                        f"(rule: above {rule.fraction_fast_above:g})"
                    )
            elif (
                isinstance(rule, BotFlagScoreAtLeast)
                and report.bot_flag_score >= rule.bot_flag_score_at_least
            ):
                reasons.append(
                    f"bot_flag_score_at_least: score {report.bot_flag_score} "
                    f"(rule: at least {rule.bot_flag_score_at_least})"
                )
        results.append(
            ExclusionResult(excluded=bool(reasons), reasons=tuple(reasons), quality=report)
        )
    return tuple(results)
