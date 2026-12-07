"""Simulation-based power for the configured design.

Power is the share of simulated studies that find the effect. Here a simulated study is
a run of `n` participants through the real engine (`analysis/simulate.py`), analysed with
the planned primary analysis (`analysis/analyze.py`, the study's exclusions applied): the
design decides the analysis, so a within design is analysed as per-person differences, never
as two independent groups.

Rule (stated once, used everywhere): a run is a detection when its 95% bootstrap CI excludes 0
in the direction of the true effect (above 0 for a positive effect, below 0 for a negative
one). For an effect of exactly 0 there is no right direction, so a CI excluding 0 on either
side counts; that share is the false-positive rate and should be near 5%.

How it is computed: for each repetition one seeded simulation of the largest n is made, and
the first n participants of it are analysed for every n on the grid (a larger n keeps the
first participants, see simulate.py). So a curve costs `reps` simulations, not
`reps * len(grid)`, and the curve is smoother across n. Everything is seeded from `seed`:
the same arguments give the same curve. `n_for_power` is the smallest n on the grid whose
power is at least the target (default 80%), or None when no n on the grid reaches it.

Speed and accuracy: the defaults are 40 repetitions and 1000 bootstrap resamples. The
resamples are cheap next to the simulation, and they matter: with few resamples (for example
200) the percentile CI tails are noisy and the false-positive rate rises above 5% (about 7.5%
at 200), which makes power look better than it is. Forty repetitions suit CI and a first look,
but power then has a Monte Carlo standard error of up to about 8 pp; for a number to plan with
use `--reps 500` or more (minutes).

Aid arms: `arms_power_curve` (see its docstring) gives the power to detect the smallest
declared contrast with the planned arm analysis (bootstrap CIs and Holm's correction).
"""

from __future__ import annotations

import contextlib
import copy
import functools
from collections.abc import Iterator, Sequence
from dataclasses import dataclass

import numpy as np
import pandas as pd

import engine.examples
import engine.materials
import engine.yaml_io
from analysis.analyze import analyze, sessions_to_frame
from analysis.arms import analyze_arms, smallest_declared_contrast
from analysis.simulate import MAX_N, SimParams, simulate
from engine.config import NO_AID, StudyConfig

ALPHA = 0.05  # the CI is 95% (alpha 0.05, two-sided)
CURVE_COLUMNS = ["n", "power", "mc_se", "reps", "detections"]


@dataclass(frozen=True)
class PowerResult:
    """The power curve and the smallest n that reaches the target."""

    curve: pd.DataFrame  # columns CURVE_COLUMNS
    n_for_power: int | None
    target: float
    effect_pp: float
    reps: int
    n_boot: int
    seed: int


@contextlib.contextmanager
def cached_yaml() -> Iterator[None]:
    """Parse each material file once during a power run.

    Every simulated session reads the same material files and the pure-Python YAML parser is
    most of the run time. Only speed changes: a copy is returned each time, so no session can
    alter another's data. The original parser is restored afterwards."""
    cached = functools.lru_cache(maxsize=None)(engine.yaml_io.parse_yaml)

    def fast(text: str):
        return copy.deepcopy(cached(text))

    saved = engine.materials.parse_yaml, engine.examples.parse_yaml
    engine.materials.parse_yaml = engine.examples.parse_yaml = fast
    try:
        yield
    finally:
        engine.materials.parse_yaml, engine.examples.parse_yaml = saved


def default_grid(n_max: int = 120, step: int = 20) -> list[int]:
    """n from `step` to `n_max` in steps of `step`."""
    return list(range(step, n_max + 1, step))


def _detects(row: pd.Series, effect_pp: float) -> bool:
    low, high = row["ci_low_pp"], row["ci_high_pp"]
    if np.isnan(low) or np.isnan(high):
        return False
    if effect_pp > 0:
        return bool(low > 0)
    if effect_pp < 0:
        return bool(high < 0)
    return bool(low > 0 or high < 0)


def power_curve(
    config: StudyConfig,
    *,
    root,
    effect_pp: float,
    grid: Sequence[int] | None = None,
    reps: int = 40,
    n_boot: int = 1000,
    seed: int = 1,
    target: float = 0.8,
    params: SimParams | None = None,
) -> PowerResult:
    """Power at each n on `grid` for a true effect of `effect_pp` percentage points.

    `params` gives the other simulation settings (baseline, person SD, share of bad
    participants...); its `n`, `seed` and `aid_effect_pp` are replaced."""
    grid = sorted(set(grid if grid is not None else default_grid()))
    if not grid or grid[0] < 4 or grid[-1] > MAX_N:
        raise ValueError(f"every n must be between 4 and {MAX_N}")
    if reps < 1 or n_boot < 1:
        raise ValueError("reps and n_boot must be at least 1")
    if not 0 < target < 1:
        raise ValueError("target must be between 0 and 1")
    base = (params or SimParams()).model_dump()
    base.update(aid_effect_pp=effect_pp)
    detections = dict.fromkeys(grid, 0)
    seeds = np.random.SeedSequence(seed).generate_state(reps)
    with cached_yaml():
        for rep in range(reps):
            sim = simulate(
                config, SimParams(**{**base, "n": grid[-1], "seed": int(seeds[rep])}), root=root
            )
            for n in grid:
                frame = sessions_to_frame(sim.records[:n])
                if frame.empty:
                    continue
                res = analyze(frame, n_boot=n_boot, seed=int(seeds[rep]))
                row = res[res["exclusions"] == "with"].iloc[0]
                detections[n] += _detects(row, effect_pp)
    rows = []
    for n in grid:
        p = detections[n] / reps
        rows.append(
            {
                "n": n,
                "power": p,
                "mc_se": float(np.sqrt(p * (1 - p) / reps)),
                "reps": reps,
                "detections": detections[n],
            }
        )
    curve = pd.DataFrame(rows, columns=CURVE_COLUMNS)
    reached = curve[curve["power"] >= target]
    return PowerResult(
        curve=curve,
        n_for_power=int(reached["n"].iloc[0]) if len(reached) else None,
        target=target,
        effect_pp=effect_pp,
        reps=reps,
        n_boot=n_boot,
        seed=seed,
    )


@dataclass(frozen=True)
class ArmsPowerResult:
    """Power for a study with aid arms: the smallest declared contrast, and every comparison."""

    curve: pd.DataFrame  # CURVE_COLUMNS, for the smallest declared contrast
    by_contrast: pd.DataFrame  # columns n, contrast, true_pp, power
    n_for_power: int | None
    target: float
    contrast: str  # the smallest declared contrast, "arm_a vs arm_b"
    contrast_pp: float  # its true difference (a minus b)
    arm_effects_pp: dict[str, float]
    reps: int
    n_boot: int
    seed: int


def arms_power_curve(
    config: StudyConfig,
    *,
    root,
    arm_effects_pp: dict[str, float],
    grid: Sequence[int] | None = None,
    reps: int = 40,
    n_boot: int = 1000,
    seed: int = 1,
    target: float = 0.8,
    params: SimParams | None = None,
) -> ArmsPowerResult:
    """Power of the planned arm analysis at each n on `grid`.

    Assumptions are the true effect of every aid arm (`arm_effects_pp`, no_aid is 0) plus the
    other simulation settings in `params`. Power is reported for the smallest declared contrast
    (`smallest_declared_contrast`): the share of simulated studies in which its Holm-adjusted
    p-value is below 0.05 with the estimate on the side of the true difference. Holm is applied
    over the whole planned family (every arm against no aid, every declared contrast), exactly
    as in the real analysis, so the number is for the study as it will be analysed. The same
    share is also reported for every other planned comparison. Everything else works as in
    `power_curve`: the first n participants of one simulation per repetition, seeded."""
    arms = config.arms
    if arms is None:
        raise ValueError("the study has no aid arms: use power_curve")
    missing = sorted(set(a.name for a in arms.aid_arms) - set(arm_effects_pp))
    if missing:
        raise ValueError(f"give a true effect for every aid arm; missing {missing}")
    a, b, diff = smallest_declared_contrast(arms, arm_effects_pp)
    target_name = f"{a} vs {b}"
    grid = sorted(set(grid if grid is not None else default_grid()))
    if not grid or grid[0] < 4 or grid[-1] > MAX_N:
        raise ValueError(f"every n must be between 4 and {MAX_N}")
    if reps < 1 or n_boot < 1:
        raise ValueError("reps and n_boot must be at least 1")
    if not 0 < target < 1:
        raise ValueError("target must be between 0 and 1")
    base = (params or SimParams()).model_dump()
    base.update(arm_effects_pp=dict(arm_effects_pp))
    truth = {**arm_effects_pp, NO_AID: 0.0}
    planned = [f"{x} vs {y}" for _, x, y in arms.planned_contrasts()]
    detections = {(n, c): 0 for n in grid for c in planned}
    seeds = np.random.SeedSequence(seed).generate_state(reps)
    with cached_yaml():
        for rep in range(reps):
            sim = simulate(
                config, SimParams(**{**base, "n": grid[-1], "seed": int(seeds[rep])}), root=root
            )
            for n in grid:
                frame = sessions_to_frame(sim.records[:n])
                if frame.empty:
                    continue
                res = analyze_arms(frame, arms, n_boot=n_boot, seed=int(seeds[rep]))
                res = res[res["exclusions"] == "with"]
                for row in res.itertuples(index=False):
                    true = truth[row.arm_a] - truth[row.arm_b]
                    hit = row.significant and (row.estimate_pp * true > 0)
                    # A contrast with no true difference has no right direction: any
                    # significant result is a false positive.
                    if true == 0:
                        hit = bool(row.significant)
                    detections[(n, row.contrast)] += bool(hit)
    rows, long_rows = [], []
    for n in grid:
        p = detections[(n, target_name)] / reps
        rows.append(
            {
                "n": n,
                "power": p,
                "mc_se": float(np.sqrt(p * (1 - p) / reps)),
                "reps": reps,
                "detections": detections[(n, target_name)],
            }
        )
        for _, x, y in arms.planned_contrasts():
            name = f"{x} vs {y}"
            long_rows.append(
                {
                    "n": n,
                    "contrast": name,
                    "true_pp": truth[x] - truth[y],
                    "power": detections[(n, name)] / reps,
                }
            )
    curve = pd.DataFrame(rows, columns=CURVE_COLUMNS)
    reached = curve[curve["power"] >= target]
    return ArmsPowerResult(
        curve=curve,
        by_contrast=pd.DataFrame(long_rows),
        n_for_power=int(reached["n"].iloc[0]) if len(reached) else None,
        target=target,
        contrast=target_name,
        contrast_pp=diff,
        arm_effects_pp=dict(arm_effects_pp),
        reps=reps,
        n_boot=n_boot,
        seed=seed,
    )
