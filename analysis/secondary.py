"""Secondary analysis: logistic regression of correctness on condition.

Model (per participant type, never pooled; with and without the study's exclusions):

    correct ~ aided + task type          (task type dropped when there is only one)

fitted as a logistic regression (statsmodels) with standard errors clustered by participant,
because one person's answers are not independent of each other. The reported effect is the
odds ratio for `aided`; its CI is the Wald interval on the log-odds scale, using the
clustered standard error. It is secondary: the primary estimate is the bootstrap difference
in percentage points (`analysis/analyze.py`).

A model that cannot be fitted (too few participants, one condition only, all answers right
or all wrong, no convergence, perfect separation) gives a row with empty numbers and a `note`
that says why. It never raises.
"""

from __future__ import annotations

import warnings

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
from scipy.stats import norm
from statsmodels.tools.sm_exceptions import (
    ConvergenceWarning,
    HessianInversionWarning,
    PerfectSeparationWarning,
)

SECONDARY_COLUMNS = [
    "participant_type",
    "exclusions",
    "log_odds",
    "odds_ratio",
    "se_clustered",
    "ci_low_or",
    "ci_high_or",
    "p_value",
    "n_participants",
    "n_responses",
    "note",
]

MIN_PARTICIPANTS = 10  # below this the model is not fitted
FEW_CLUSTERS = 30  # below this clustered SEs tend to be too small
# Only these warnings mean the fit cannot be trusted; any other warning (for example a
# deprecation notice after a library upgrade) must pass through untouched.
FIT_WARNINGS = (
    ConvergenceWarning,
    PerfectSeparationWarning,
    HessianInversionWarning,
    RuntimeWarning,
)
Z_975 = float(norm.ppf(0.975))


POOLED_NOTE = "all aid arms pooled as 'aided' (this model is not arm-aware)"


def has_arms(frame: pd.DataFrame) -> bool:
    """True when the data come from a study with aid arms."""
    return "arm" in frame.columns and bool(frame["arm"].notna().any())


def _empty(ptype: str, setting: str, data: pd.DataFrame, note: str) -> dict:
    row = dict.fromkeys(SECONDARY_COLUMNS, np.nan)
    row.update(
        participant_type=ptype,
        exclusions=setting,
        n_participants=int(data["participant_id"].nunique()),
        n_responses=len(data),
        note=note,
    )
    return row


def fit_logistic(data: pd.DataFrame) -> tuple[dict | None, str]:
    """Fit the model on one table (one participant type). Returns (numbers, note); the
    numbers are None when the model could not be fitted."""
    n_people = data["participant_id"].nunique()
    if n_people < MIN_PARTICIPANTS:
        return None, f"fewer than {MIN_PARTICIPANTS} participants: model not fitted"
    if data["aided"].nunique() < 2:
        return None, "only one condition in the data: model not fitted"
    if data["correct"].nunique() < 2:
        return None, "every response has the same outcome: model not fitted"
    work = pd.DataFrame(
        {
            "correct": data["correct"].astype(int).to_numpy(),
            "aided": data["aided"].astype(int).to_numpy(),
            "task_type": data["task_type"].astype(str).to_numpy(),
            "pid": data["participant_id"].astype(str).to_numpy(),
        }
    )
    formula = (
        "correct ~ aided + C(task_type)" if work["task_type"].nunique() > 1 else "correct ~ aided"
    )
    try:
        with warnings.catch_warnings():
            for category in FIT_WARNINGS:  # these become errors, caught below
                warnings.simplefilter("error", category)
            fit = smf.logit(formula, data=work).fit(
                disp=0,
                maxiter=100,
                cov_type="cluster",
                cov_kwds={"groups": pd.factorize(work["pid"])[0]},
            )
    except Exception as exc:  # statsmodels raises several kinds; none should crash a report
        return None, f"model did not converge or is not estimable ({type(exc).__name__}: {exc})"
    beta, se = float(fit.params["aided"]), float(fit.bse["aided"])
    if not np.isfinite(beta) or not np.isfinite(se) or se <= 0:
        return None, "model gave no usable standard error (possible separation)"
    low, high = beta - Z_975 * se, beta + Z_975 * se
    note = ""
    if n_people < FEW_CLUSTERS:
        note = (
            f"fewer than {FEW_CLUSTERS} participants: clustered standard errors may be too "
            "small; prefer the bootstrap result"
        )
    return {
        "log_odds": beta,
        "odds_ratio": float(np.exp(beta)),
        "se_clustered": se,
        "ci_low_or": float(np.exp(low)),
        "ci_high_or": float(np.exp(high)),
        "p_value": float(fit.pvalues["aided"]),
        "n_participants": int(n_people),
        "n_responses": len(work),
    }, note


def secondary_analysis(frame: pd.DataFrame) -> pd.DataFrame:
    """The logistic model for every participant type, without and with exclusions."""
    rows: list[dict] = []
    if frame.empty:
        return pd.DataFrame(columns=SECONDARY_COLUMNS)
    for ptype in sorted(frame["participant_type"].unique()):
        of_type = frame[frame["participant_type"] == ptype]
        for setting in ("without", "with"):
            data = of_type if setting == "without" else of_type[~of_type["excluded"]]
            if data.empty:
                rows.append(_empty(ptype, setting, data, "no participants"))
                continue
            numbers, note = fit_logistic(data)
            if numbers is None:
                rows.append(_empty(ptype, setting, data, note))
            else:
                rows.append(
                    {"participant_type": ptype, "exclusions": setting, **numbers, "note": note}
                )
    result = pd.DataFrame(rows, columns=SECONDARY_COLUMNS)
    if has_arms(frame):
        result["note"] = POOLED_NOTE + result["note"].map(lambda n: f" ({n})" if n else "")
    return result
