"""The planned analysis: turn sessions into a table, then estimate the aid effect.

Two steps, kept apart on purpose:

1. `sessions_to_frame` turns finished (or abandoned) sessions into one table with one row per
   scored item response. Exclusions come from the engine (`apply_exclusions`), the rules the
   study config fixed before data collection. The analysis never invents its own rules.
2. `analyze` runs the primary analysis of the study's design on that table, with and without
   the exclusions, separately for each participant type. Types are never pooled: a result for
   simulated participants says nothing about people.

Primary analysis (design section 9):

* within design: each person's accuracy with the aid minus their accuracy without it; the
  estimate is the mean of those differences, with a 95% percentile bootstrap CI that
  resamples participants.
* between design: accuracy (share of correct scored responses) in the aided group minus the
  unaided group, with a 95% percentile bootstrap CI that resamples participants within each
  group (so a participant's items stay together).

All effects are in percentage points. Every bootstrap is seeded, so a run can be repeated.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
import pandas as pd

from engine.quality import ExclusionResult, apply_exclusions
from engine.state import SessionState

# Columns of the response table (one row per scored item response).
FRAME_COLUMNS = [
    "participant_id",
    "participant_type",
    "profile",
    "design",
    "cell_id",
    "task_type",
    "item_id",
    "aided",
    "correct",
    "response_ms",
    "status",
    "excluded",
    "exclusion_reasons",
    "bot_flag_score",
    "true_effect_pp",
    "arm",
    "aid_source",
]

RESULT_COLUMNS = [
    "design",
    "participant_type",
    "exclusions",
    "estimate_pp",
    "ci_low_pp",
    "ci_high_pp",
    "n",
    "n_aided",
    "n_unaided",
    "n_excluded",
    "true_effect_pp",
    "note",
]


@dataclass(frozen=True)
class SessionRecord:
    """One session with the label that says who took it."""

    participant_id: str
    participant_type: str
    state: SessionState
    profile: str = ""  # simulated behaviour profile; empty for real sessions
    true_effect_pp: float | None = None  # known only for simulated data
    # Studies with aid arms, simulated data only: the true effect (pp) of each aid arm.
    true_arm_effects_pp: dict | None = None


def record_rows(record: SessionRecord, verdict: ExclusionResult) -> list[dict]:
    """The frame rows of one session: one per scored item response, each carrying the
    session's exclusion verdict. Practice and attention items do not appear."""
    state = record.state
    rows: list[dict] = []
    for response in state.responses:
        if response.step_kind != "item" or response.is_attention or response.is_practice:
            continue
        rows.append(
            {
                "participant_id": record.participant_id,
                "participant_type": record.participant_type,
                "profile": record.profile,
                "design": state.config.design.type,
                "cell_id": state.cell.id,
                "task_type": response.task_type,
                "item_id": response.item_id,
                "aided": bool(response.aided),
                "correct": bool(response.correct),
                "response_ms": response.response_ms,
                "status": state.status,
                "excluded": verdict.excluded,
                "exclusion_reasons": "; ".join(r.split(":")[0] for r in verdict.reasons),
                "bot_flag_score": verdict.quality.bot_flag_score,
                "true_effect_pp": record.true_effect_pp,
                "arm": response.arm,
                "aid_source": response.aid_source,
            }
        )
    return rows


def rows_to_frame(rows: Sequence[dict]) -> pd.DataFrame:
    return pd.DataFrame(list(rows), columns=FRAME_COLUMNS)


def sessions_to_frame(records: Sequence[SessionRecord]) -> pd.DataFrame:
    """One row per scored item response, with the engine's exclusion verdict on every row.

    Practice and attention items are not scored and do not appear (the engine already leaves
    `correct` empty for them). A session without a scored response has no rows."""
    by_hash: dict[str, list[SessionRecord]] = {}
    for record in records:
        by_hash.setdefault(record.state.config_hash, []).append(record)
    rows: list[dict] = []
    for group in by_hash.values():
        verdicts = apply_exclusions([r.state for r in group])
        for record, verdict in zip(group, verdicts, strict=True):
            rows.extend(record_rows(record, verdict))
    return rows_to_frame(rows)


def _percentile_ci(draws: np.ndarray, level: float) -> tuple[float, float]:
    alpha = (1 - level) / 2
    low, high = np.quantile(draws, [alpha, 1 - alpha])
    return float(low), float(high)


def bootstrap_within(
    diffs: np.ndarray, rng: np.random.Generator, n_boot: int, level: float = 0.95
) -> tuple[float, float, float]:
    """Mean of per-person differences and its percentile bootstrap CI (resampling people)."""
    n = len(diffs)
    if n < 2:
        return (float(diffs.mean()) if n else np.nan), np.nan, np.nan
    means = diffs[rng.integers(0, n, size=(n_boot, n))].mean(axis=1)
    return (float(diffs.mean()), *_percentile_ci(means, level))


def bootstrap_between(
    aided: tuple[np.ndarray, np.ndarray],
    unaided: tuple[np.ndarray, np.ndarray],
    rng: np.random.Generator,
    n_boot: int,
    level: float = 0.95,
) -> tuple[float, float, float]:
    """Difference in proportions correct (aided minus unaided) and its percentile bootstrap
    CI. Each group is a pair (correct counts, item counts) with one entry per participant;
    participants are resampled within their group."""

    def proportion(correct: np.ndarray, total: np.ndarray) -> float:
        return correct.sum() / total.sum()

    est = proportion(*aided) - proportion(*unaided)
    if len(aided[0]) < 2 or len(unaided[0]) < 2:
        return float(est), np.nan, np.nan
    draws = []
    for correct, total in (aided, unaided):
        idx = rng.integers(0, len(correct), size=(n_boot, len(correct)))
        draws.append(correct[idx].sum(axis=1) / total[idx].sum(axis=1))
    return float(est), *_percentile_ci(draws[0] - draws[1], level)


def _person_table(data: pd.DataFrame) -> pd.DataFrame:
    """Per participant: correct and total scored responses, aided and unaided."""
    out = pd.DataFrame(index=pd.Index(data["participant_id"].unique(), name="participant_id"))
    for flag, name in ((True, "aided"), (False, "unaided")):
        part = data[data["aided"] == flag].groupby("participant_id")["correct"]
        out[f"{name}_correct"] = part.sum().reindex(out.index, fill_value=0).astype(int)
        out[f"{name}_n"] = part.count().reindex(out.index, fill_value=0).astype(int)
    return out


def _estimate(
    data: pd.DataFrame, design: str, rng: np.random.Generator, n_boot: int
) -> dict[str, float | int]:
    people = _person_table(data)
    n_aided = int((people["aided_n"] > 0).sum())
    n_unaided = int((people["unaided_n"] > 0).sum())
    if design == "within":
        both = people[(people["aided_n"] > 0) & (people["unaided_n"] > 0)]
        diffs = (
            both["aided_correct"] / both["aided_n"] - both["unaided_correct"] / both["unaided_n"]
        ).to_numpy(float)
        est, low, high = bootstrap_within(diffs, rng, n_boot)
        n = len(both)
    else:
        a = people[people["aided_n"] > 0]
        u = people[(people["unaided_n"] > 0) & (people["aided_n"] == 0)]
        if len(a) == 0 or len(u) == 0:
            est = low = high = np.nan
        else:
            est, low, high = bootstrap_between(
                (a["aided_correct"].to_numpy(float), a["aided_n"].to_numpy(float)),
                (u["unaided_correct"].to_numpy(float), u["unaided_n"].to_numpy(float)),
                rng,
                n_boot,
            )
        n = len(a) + len(u)
        n_aided, n_unaided = len(a), len(u)
    return {
        "estimate_pp": est * 100,
        "ci_low_pp": low * 100,
        "ci_high_pp": high * 100,
        "n": n,
        "n_aided": n_aided,
        "n_unaided": n_unaided,
    }


MIN_PER_GROUP = 10  # below this the interval rests on very few distinct resamples


def _note(est: dict) -> str:
    """A warning for results that should not be over-read (empty when there is none)."""
    sizes = [est["n"]] if est.get("design") == "within" else [est["n_aided"], est["n_unaided"]]
    if est["n"] == 0:
        return "no participants"
    if np.isnan(est["ci_low_pp"]):
        return "too few participants for a CI"
    if min(sizes) < MIN_PER_GROUP:
        return f"fewer than {MIN_PER_GROUP} participants per group: the CI is unreliable"
    return ""


def analyze(frame: pd.DataFrame, *, n_boot: int = 2000, seed: int = 0) -> pd.DataFrame:
    """The primary analysis, for every participant type, without and with exclusions.

    Returns one row per participant type and exclusion setting (`without` first, then
    `with`), with the estimate, its 95% bootstrap CI, the number of participants used `n`
    and how many were left out by the exclusion rules (`n_excluded` counts only participants
    with at least one scored response; a session that ended before its first scored item is not
    in the table at all). `note` warns when a group has fewer than 10 participants.
    `true_effect_pp` is filled for simulated data and empty otherwise."""
    if frame.empty:
        return pd.DataFrame(columns=RESULT_COLUMNS)
    designs = frame["design"].unique()
    if len(designs) != 1:
        raise ValueError(f"the data mixes designs {sorted(designs)}; analyse one study at a time")
    design = str(designs[0])
    if n_boot < 1:
        raise ValueError("n_boot must be at least 1")
    rows: list[dict] = []
    seeds = np.random.SeedSequence(seed)
    for ptype in sorted(frame["participant_type"].unique()):
        of_type = frame[frame["participant_type"] == ptype]
        n_excluded = of_type.loc[of_type["excluded"], "participant_id"].nunique()
        true = of_type["true_effect_pp"].dropna()
        for setting in ("without", "with"):
            data = of_type if setting == "without" else of_type[~of_type["excluded"]]
            rng = np.random.default_rng(seeds.spawn(1)[0])
            if data.empty:
                est = dict.fromkeys(("estimate_pp", "ci_low_pp", "ci_high_pp"), np.nan) | {
                    "n": 0,
                    "n_aided": 0,
                    "n_unaided": 0,
                }
            else:
                est = _estimate(data, design, rng, n_boot)
            est["design"] = design
            rows.append(
                {
                    "design": design,
                    "participant_type": ptype,
                    "exclusions": setting,
                    **{k: v for k, v in est.items() if k != "design"},
                    "note": _note(est),
                    "n_excluded": n_excluded if setting == "with" else 0,
                    "true_effect_pp": float(true.iloc[0]) if len(true) else np.nan,
                }
            )
    result = pd.DataFrame(rows, columns=RESULT_COLUMNS)
    if "arm" in frame.columns and frame["arm"].notna().any():
        # Several aids in one study: this table compares all aid arms together with no aid,
        # which is not the planned analysis. Say so on every row.
        result["note"] = (
            "all aid arms pooled; the planned analysis is analysis.arms.analyze_arms"
            + result["note"].map(lambda n: f" ({n})" if n else "")
        )
    return result


ACCURACY_COLUMNS = [
    "participant_type",
    "task_type",
    "aided",
    "accuracy_pp",
    "ci_low_pp",
    "ci_high_pp",
    "n",
    "n_responses",
]


def accuracy_by_condition(
    frame: pd.DataFrame, *, n_boot: int = 2000, seed: int = 0
) -> pd.DataFrame:
    """Accuracy (% of scored responses correct) per participant type, task type and condition
    (aided or not), with a 95% percentile bootstrap CI that resamples participants.

    It uses the participants the study's exclusion rules keep, like the primary result "with
    exclusions". `n` is the number of participants, `n_responses` the number of responses.
    Groups with fewer than two participants have no CI. Seeded, so a run can be repeated."""
    kept = frame[~frame["excluded"]]
    if kept.empty:
        return pd.DataFrame(columns=ACCURACY_COLUMNS)
    seeds = np.random.SeedSequence(seed)
    rows: list[dict] = []
    for (ptype, task, aided), data in kept.groupby(["participant_type", "task_type", "aided"]):
        per_person = data.groupby("participant_id")["correct"].agg(["sum", "count"])
        correct = per_person["sum"].to_numpy(float)
        total = per_person["count"].to_numpy(float)
        low = high = np.nan
        if len(per_person) >= 2:
            rng = np.random.default_rng(seeds.spawn(1)[0])
            idx = rng.integers(0, len(per_person), size=(n_boot, len(per_person)))
            low, high = _percentile_ci(correct[idx].sum(axis=1) / total[idx].sum(axis=1), 0.95)
        rows.append(
            {
                "participant_type": ptype,
                "task_type": task,
                "aided": bool(aided),
                "accuracy_pp": float(correct.sum() / total.sum() * 100),
                "ci_low_pp": low * 100,
                "ci_high_pp": high * 100,
                "n": len(per_person),
                "n_responses": int(total.sum()),
            }
        )
    return pd.DataFrame(rows, columns=ACCURACY_COLUMNS)
