"""The planned analysis of a study with aid arms (several aids compared in one study).

What is computed, and nothing else: each aid arm against the arm without an aid (when the study
has one), and the pairwise comparisons between aid arms that the config declared before data
collection (`arms.contrasts`). A comparison that was not planned is never computed here, so the
number of comparisons is fixed in advance and the correction below is honest.

Each comparison is an accuracy difference in percentage points (first arm minus second):

* within design: every participant has every arm, so a comparison is the mean of the
  per-person differences (their accuracy with one arm minus with the other), over the people
  who have both.
* between design: a participant has one arm, so a comparison is the difference in the share of
  correct scored responses between the two groups. A person's answers stay together.

Uncertainty: a 95% percentile bootstrap CI that resamples participants (within each group in a
between design), seeded. The same resamples give a two-sided bootstrap p-value: twice the
smaller of the shares of resamples at or below 0 and at or above 0, each counted with one
extra resample so a p-value is never exactly 0 (the smallest possible is about 2 / (n_boot + 1)).

Correction for several comparisons: Holm's step-down method over every planned comparison,
separately for each participant type and exclusion setting. Holm keeps the chance of any false
positive at 5% across the family, for any dependence between the comparisons (they share
participants, so they are dependent), and it is never less powerful than Bonferroni. The
family is all planned comparisons: the arm-against-no-aid ones and the declared ones. A
comparison is called significant when its Holm-adjusted p-value is below 0.05. The CI shown is
the ordinary (unadjusted) 95% interval: it can exclude 0 while `significant` is False,
because significance is decided by the Holm-adjusted p-value (`p_holm`), not by the CI.

Participant types are never pooled: every row belongs to one type (a result for simulated
participants says nothing about people).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from analysis.analyze import MIN_PER_GROUP, _percentile_ci
from engine.config import NO_AID, Arms

ALPHA = 0.05

ARM_RESULT_COLUMNS = [
    "participant_type",
    "exclusions",
    "kind",
    "contrast",
    "arm_a",
    "arm_b",
    "estimate_pp",
    "ci_low_pp",
    "ci_high_pp",
    "p_boot",
    "p_holm",
    "significant",
    "n_a",
    "n_b",
    "n",
    "n_excluded",
    "true_contrast_pp",
    "note",
]


def bootstrap_p(draws: np.ndarray) -> float:
    """Two-sided bootstrap p-value from resampled estimates: twice the smaller tail share
    around 0, each tail counted with one extra resample (never exactly 0, at most 1)."""
    n = len(draws)
    low = (np.sum(draws <= 0) + 1) / (n + 1)
    high = (np.sum(draws >= 0) + 1) / (n + 1)
    return float(min(1.0, 2 * min(low, high)))


def holm_adjust(p_values: list[float]) -> list[float]:
    """Holm's step-down adjusted p-values, in the order given.

    Sort the m p-values ascending; the j-th smallest (j from 1) is multiplied by m - j + 1,
    each adjusted value is at least the one before it, and none exceeds 1. NaN counts as 1
    (its comparison could not be tested, but it stays in the family) and stays NaN."""
    m = len(p_values)
    filled = [1.0 if np.isnan(p) else p for p in p_values]
    adjusted = [0.0] * m
    running = 0.0
    for rank, i in enumerate(sorted(range(m), key=lambda k: filled[k])):
        running = max(running, min(1.0, (m - rank) * filled[i]))
        adjusted[i] = running
    return [np.nan if np.isnan(p) else a for p, a in zip(p_values, adjusted, strict=True)]


def _per_person(data: pd.DataFrame) -> pd.DataFrame:
    """Per participant and arm: correct answers and scored responses."""
    grouped = data.groupby(["participant_id", "arm"])["correct"].agg(["sum", "count"])
    return grouped.rename(columns={"sum": "correct", "count": "n"})


def _within(people: pd.DataFrame, a: str, b: str, rng: np.random.Generator, n_boot: int) -> dict:
    ids_a = set(people.xs(a, level="arm").index) if a in people.index.get_level_values(1) else set()
    ids_b = set(people.xs(b, level="arm").index) if b in people.index.get_level_values(1) else set()
    both = sorted(ids_a & ids_b)
    if not both:
        return {"estimate": np.nan, "draws": None, "n_a": 0, "n_b": 0, "n": 0}
    pa = people.xs(a, level="arm").loc[both]
    pb = people.xs(b, level="arm").loc[both]
    diffs = (pa["correct"] / pa["n"] - pb["correct"] / pb["n"]).to_numpy(float)
    draws = None
    if len(diffs) >= 2:
        draws = diffs[rng.integers(0, len(diffs), size=(n_boot, len(diffs)))].mean(axis=1)
    return {
        "estimate": float(diffs.mean()),
        "draws": draws,
        "n_a": len(both),
        "n_b": len(both),
        "n": len(both),
    }


def _between(people: pd.DataFrame, a: str, b: str, rng: np.random.Generator, n_boot: int) -> dict:
    arms_present = set(people.index.get_level_values("arm"))
    if a not in arms_present or b not in arms_present:
        return {"estimate": np.nan, "draws": None, "n_a": 0, "n_b": 0, "n": 0}
    groups = [people.xs(arm, level="arm") for arm in (a, b)]
    correct = [g["correct"].to_numpy(float) for g in groups]
    total = [g["n"].to_numpy(float) for g in groups]
    estimate = correct[0].sum() / total[0].sum() - correct[1].sum() / total[1].sum()
    draws = None
    if min(len(g) for g in groups) >= 2:
        shares = []
        for c, t in zip(correct, total, strict=True):
            idx = rng.integers(0, len(c), size=(n_boot, len(c)))
            shares.append(c[idx].sum(axis=1) / t[idx].sum(axis=1))
        draws = shares[0] - shares[1]
    return {
        "estimate": float(estimate),
        "draws": draws,
        "n_a": len(groups[0]),
        "n_b": len(groups[1]),
        "n": len(groups[0]) + len(groups[1]),
    }


def _note(res: dict, design: str) -> str:
    if res["n"] == 0:
        return (
            "no participants with both arms" if design == "within" else "an arm has no participants"
        )
    if res["draws"] is None:
        return "too few participants for a CI"
    if min(res["n_a"], res["n_b"]) < MIN_PER_GROUP:
        return f"fewer than {MIN_PER_GROUP} participants per group: the CI is unreliable"
    return ""


def analyze_arms(
    frame: pd.DataFrame,
    arms: Arms,
    *,
    n_boot: int = 2000,
    seed: int = 0,
    true_effects_pp: dict[str, float] | None = None,
) -> pd.DataFrame:
    """The planned arm comparisons for every participant type, without and with exclusions.

    One row per planned comparison, participant type and exclusion setting (`without` first).
    `true_effects_pp` (simulated data: the true effect of each aid arm, no_aid is 0) fills
    `true_contrast_pp`. Seeded: the same data, config and seed give the same table."""
    if frame.empty:
        return pd.DataFrame(columns=ARM_RESULT_COLUMNS)
    if n_boot < 1:
        raise ValueError("n_boot must be at least 1")
    if "arm" not in frame.columns or frame["arm"].isna().all():
        raise ValueError("the data has no aid arms: analyze_arms needs a study with arms")
    designs = frame["design"].unique()
    if len(designs) != 1:
        raise ValueError(f"the data mixes designs {sorted(designs)}; analyse one study at a time")
    design = str(designs[0])
    planned = arms.planned_contrasts()
    truth = {**(true_effects_pp or {}), NO_AID: 0.0} if true_effects_pp is not None else None
    estimate_one = _within if design == "within" else _between
    seeds = np.random.SeedSequence(seed)
    rows: list[dict] = []
    for ptype in sorted(frame["participant_type"].unique()):
        of_type = frame[frame["participant_type"] == ptype]
        n_excluded = of_type.loc[of_type["excluded"], "participant_id"].nunique()
        for setting in ("without", "with"):
            data = of_type if setting == "without" else of_type[~of_type["excluded"]]
            data = data[data["arm"].notna()]
            people = _per_person(data) if not data.empty else None
            family: list[dict] = []
            for kind, a, b in planned:
                rng = np.random.default_rng(seeds.spawn(1)[0])
                if people is None:
                    res = {"estimate": np.nan, "draws": None, "n_a": 0, "n_b": 0, "n": 0}
                else:
                    res = estimate_one(people, a, b, rng, n_boot)
                low = high = p = np.nan
                if res["draws"] is not None:
                    low, high = _percentile_ci(res["draws"], 0.95)
                    p = bootstrap_p(res["draws"])
                family.append({"kind": kind, "a": a, "b": b, "res": res, "ci": (low, high), "p": p})
            adjusted = holm_adjust([f["p"] for f in family])
            for f, p_holm in zip(family, adjusted, strict=True):
                res = f["res"]
                rows.append(
                    {
                        "participant_type": ptype,
                        "exclusions": setting,
                        "kind": f["kind"],
                        "contrast": f"{f['a']} vs {f['b']}",
                        "arm_a": f["a"],
                        "arm_b": f["b"],
                        "estimate_pp": res["estimate"] * 100,
                        "ci_low_pp": f["ci"][0] * 100,
                        "ci_high_pp": f["ci"][1] * 100,
                        "p_boot": f["p"],
                        "p_holm": p_holm,
                        "significant": bool(p_holm < ALPHA) if not np.isnan(p_holm) else False,
                        "n_a": res["n_a"],
                        "n_b": res["n_b"],
                        "n": res["n"],
                        "n_excluded": n_excluded if setting == "with" else 0,
                        "true_contrast_pp": (
                            truth[f["a"]] - truth[f["b"]] if truth is not None else np.nan
                        ),
                        "note": _note(res, design),
                    }
                )
    return pd.DataFrame(rows, columns=ARM_RESULT_COLUMNS)


def smallest_declared_contrast(
    arms: Arms, true_effects_pp: dict[str, float]
) -> tuple[str, str, float]:
    """The declared contrast with the smallest true difference: (arm a, arm b, a minus b).

    Power is computed for this one: if the analysis can detect the smallest difference the
    study cares about, it can detect the larger ones. A declared contrast whose true
    difference is 0 is refused: it has no effect to detect (its rate of false positives is
    a separate question)."""
    if not arms.contrasts:
        raise ValueError("the study declares no contrasts between aid arms")
    truth = {**true_effects_pp, NO_AID: 0.0}
    sized = [(c.a, c.b, truth[c.a] - truth[c.b]) for c in arms.contrasts]
    smallest = min(sized, key=lambda t: abs(t[2]))
    if smallest[2] == 0:
        raise ValueError(
            f"the declared contrast {smallest[0]} vs {smallest[1]} has a true difference of 0: "
            "give the arms different effects (there is nothing to detect)"
        )
    return smallest


ARM_ACCURACY_COLUMNS = [
    "participant_type",
    "arm",
    "accuracy_pp",
    "ci_low_pp",
    "ci_high_pp",
    "n",
    "n_responses",
]


def accuracy_by_arm(frame: pd.DataFrame, *, n_boot: int = 2000, seed: int = 0) -> pd.DataFrame:
    """Accuracy (% of scored responses correct) per participant type and aid arm, with a 95%
    percentile bootstrap CI that resamples participants.

    Uses the participants the study's exclusion rules keep, like `accuracy_by_condition`.
    Participant types are never pooled and arms are never merged: one row per type and arm
    (`no_aid` included). All task types of an arm are counted together, so in a within design
    the arms are met on different task types by different people; the planned comparisons
    (`analyze_arms`) are the fair contrasts, this table is a description. `n` is the number
    of participants, `n_responses` the number of responses. Groups with fewer than two
    participants have no CI. Seeded, so a run can be repeated."""
    if frame.empty or "arm" not in frame.columns:
        return pd.DataFrame(columns=ARM_ACCURACY_COLUMNS)
    kept = frame[~frame["excluded"] & frame["arm"].notna()]
    if kept.empty:
        return pd.DataFrame(columns=ARM_ACCURACY_COLUMNS)
    seeds = np.random.SeedSequence(seed)
    rows: list[dict] = []
    for (ptype, arm), data in kept.groupby(["participant_type", "arm"]):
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
                "arm": arm,
                "accuracy_pp": float(correct.sum() / total.sum() * 100),
                "ci_low_pp": low * 100,
                "ci_high_pp": high * 100,
                "n": len(per_person),
                "n_responses": int(total.sum()),
            }
        )
    return pd.DataFrame(rows, columns=ARM_ACCURACY_COLUMNS)
