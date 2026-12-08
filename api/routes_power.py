"""The dashboard's Power section (#115): the power curve for the study's planned analysis.

`GET /api/studies/{id}/power` returns the precomputed curve from
`analysis/power_results/<study_id>_power.csv` (written by `cli power`; copied into the image),
the assumptions it was computed with (from the params file `cli power` writes beside it,
`<study_id>_power.params.json`) and the planned n. tests/test_power_results.py checks the params
file and the curve against the `Reproduce:` command in the study's config; see
`analysis/power_plan.py`. Power is a share of simulated studies, so every point comes with a 95%
Wilson interval for the Monte Carlo error. For a study with aid arms there is one series per
planned comparison and the smallest declared contrast is marked: the one the sample size has to
be big enough for.

`POST /api/studies/{id}/power` runs a small, bounded power curve. It is a rough look only, never
the basis of a sample size: with at most 12 runs per n its intervals are wide, and the page says
so. It has the same protections as the Results simulation: bounds checked before any work
(`POWER_MAX_N`, `POWER_MAX_POINTS`, `POWER_MAX_REPS`, a fixed 1000 bootstrap resamples), a
per-address limit (`power_runs_per_hour`, counted apart from simulations; a refused request
still counts against it, as for the simulation route), one run at a time on the server (the
lock is the simulation's: both swap the module-level parser in `cached_yaml`) and a seed.

Same access rule as every dashboard route: the researcher token on live copies.
"""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from typing import Literal

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator

from analysis.power import ArmsPowerResult, arms_power_curve, cached_yaml, power_curve
from analysis.power_plan import PowerNotes, power_notes, read_curve, read_params, wilson
from analysis.simulate import SimParams
from api.clientip import client_ip
from api.routes_dashboard import TOO_MANY, BusyError, _loaded, _number, _one_run_at_a_time
from api.routes_studies import require_researcher
from api.studies import LoadedStudy
from engine.config import StudyConfig, config_hash

# Bounds of the on-demand run, set from the measured time and memory (docs/architecture.md,
# "The Power section"). Drafted text is listed on tracking issue #69.
POWER_MAX_N = 160  # participants in the largest simulated study
POWER_MIN_N = 20
POWER_MAX_POINTS = 4  # values of n on the curve
POWER_MAX_REPS = 12  # simulated studies per n (the page says what that means for the error)
POWER_BOOTSTRAP = 1000  # fewer resamples would make power look better than it is
TARGET = 0.8
# What an on-demand run assumes. The demos' own curves use the same values.
BASELINE = 0.6
PERSON_SD_PP = 8.0
SHARES = {"inattentive": 0.05, "too_fast": 0.03, "quitting": 0.05, "undeclared_bot": 0.02}

RULE_SINGLE = (
    "A simulated study counts as finding the effect when its 95% bootstrap interval for the aid "
    "effect lies wholly on the side of the true effect (above 0 for a positive effect), after "
    "the study's exclusion rules. Power is the share of simulated studies that do."
)
RULE_ARMS = (
    "A simulated study counts as finding a difference between two arms when its "
    "Holm-adjusted p-value is below 0.05 and the estimate is on the side of the true "
    "difference. Holm's correction covers every planned comparison, as in the real analysis. "
    "Power is the share of simulated studies that do."
)

# Drafted text, listed on tracking issue #69.
STALE_CURVE = (
    "The stored power curve has a comparison, '{name}', that this study's config no longer "
    "plans. The curve is out of date: rerun the Reproduce command in the config and replace "
    "the files in analysis/power_results."
)

router = APIRouter(
    prefix="/api/studies/{study_id}",
    tags=["researcher"],
    dependencies=[Depends(require_researcher)],
    responses={401: {"description": "Live copy: the researcher token is missing or wrong."}},
)


class PowerPoint(BaseModel):
    n: int = Field(description="Planned number of sessions started.")
    power: float = Field(description="Share of simulated studies that found the effect (0 to 1).")
    ci_low: float = Field(description="Lower end of the 95% Monte Carlo interval for power.")
    ci_high: float = Field(description="Upper end of the 95% Monte Carlo interval for power.")
    detections: int = Field(description="Simulated studies that found the effect.")
    reps: int = Field(description="Simulated studies at this n.")


class PowerSeries(BaseModel):
    name: str = Field(description="What is compared, for example ai_strategy vs generic_tip.")
    kind: Literal["single", "arm_vs_no_aid", "declared"] = Field(
        description="single: aid against no aid; otherwise a planned comparison between arms."
    )
    true_pp: float | None = Field(description="The true difference put into the simulation.")
    smallest: bool = Field(description="The smallest declared contrast: the one to size for.")
    points: list[PowerPoint] = Field(description="Power at each n on the grid.")
    n_for_target: int | None = Field(
        description="Smallest n on the grid whose estimated power reaches the target."
    )
    at_planned: PowerPoint | None = Field(
        description="The point at the planned n, when the planned n is on the grid."
    )


class PowerAssumptionsOut(BaseModel):
    effect_pp: float | None = Field(description="True effect of the aid, in points (no arms).")
    arm_effects_pp: dict[str, float] | None = Field(description="True effect of each aid arm.")
    baseline: str = Field(description="Accuracy without the aid, as text.")
    person_sd_pp: float = Field(description="Between-person SD of accuracy, in points.")
    inattentive: float = Field(description="Share of inattentive participants simulated.")
    too_fast: float = Field(description="Share of too-fast participants simulated.")
    quitting: float = Field(description="Share who quit partway simulated.")
    undeclared_bot: float = Field(description="Share of undeclared bots simulated.")
    reps: int = Field(description="Simulated studies at each n, in all.")
    runs_per_seed: int = Field(description="Simulated studies per n in one run of the command.")
    seeds: list[int] = Field(description="The seeds of the runs that were added up.")
    n_boot: int = Field(description="Bootstrap resamples per interval.")


class OnDemandLimits(BaseModel):
    max_n: int = Field(description="Largest n a run may use.")
    min_n: int = Field(description="Smallest n a run may use.")
    max_points: int = Field(description="Most values of n on one curve.")
    max_reps: int = Field(description="Most simulated studies per n.")
    n_boot: int = Field(description="Bootstrap resamples (fixed).")
    default_ns: list[int] = Field(description="A suggested grid.")
    arms: list[str] = Field(description="The aid arms that need a true effect (empty: no arms).")


class PowerResponse(BaseModel):
    study_id: str = Field(description="The study's id.")
    version: str = Field(description="The config's version.")
    mode: Literal["demo", "live"] = Field(description="The study's mode.")
    config_hash: str = Field(description="SHA-256 of the normalised config.")
    design: Literal["within", "between"] = Field(description="Within or between design.")
    planned_n: int = Field(description="Planned sessions, from the config.")
    target: float = Field(description="Target power (0 to 1).")
    source: Literal["precomputed", "none", "on_demand"] = Field(
        description="precomputed: the stored curve; on_demand: a run just made; none: no curve."
    )
    curve_file: str | None = Field(description="The precomputed file, relative to the repo.")
    rule: str = Field(description="What counts as finding the effect.")
    series: list[PowerSeries] = Field(description="The power curves.")
    assumptions: PowerAssumptionsOut | None = Field(description="What the curve assumed.")
    reproduce: list[str] = Field(description="The config's own Reproduce comment, line by line.")
    command: str | None = Field(description="The command that makes the curve, from the config.")
    on_demand: OnDemandLimits = Field(description="What a small check on this server may ask.")


class PowerRequest(BaseModel):
    """What to run. Every bound is checked before any work starts."""

    model_config = ConfigDict(extra="forbid")

    effect_pp: float = Field(default=10.0, ge=-30, le=30, description="True aid effect (points).")
    arm_effects_pp: dict[str, float] | None = Field(
        default=None, description="Studies with aid arms: the true effect of each arm (points)."
    )
    ns: list[int] = Field(
        default_factory=list,
        max_length=POWER_MAX_POINTS,
        description=f"Values of n, each from {POWER_MIN_N} to {POWER_MAX_N}; empty: default grid.",
    )
    reps: int = Field(default=8, ge=1, le=POWER_MAX_REPS, description="Simulated studies per n.")
    seed: int = Field(default=1, ge=0, le=2**31 - 1, description="Seed for everything random.")

    @field_validator("ns")
    @classmethod
    def _ns_in_range(cls, ns: list[int]) -> list[int]:
        if any(not POWER_MIN_N <= n <= POWER_MAX_N for n in ns):
            raise ValueError(f"every n must be from {POWER_MIN_N} to {POWER_MAX_N}")
        return sorted(set(ns))

    @field_validator("arm_effects_pp")
    @classmethod
    def _arm_effects_in_range(cls, effects: dict[str, float] | None) -> dict[str, float] | None:
        if effects is not None and (
            len(effects) > 8 or any(not -30 <= v <= 30 for v in effects.values())
        ):
            raise ValueError("give at most 8 arms, each from -30 to 30 points")
        return effects


# ---------------------------------------------------------------- reading the config's notes


@lru_cache(maxsize=32)
def _notes_for(path: str, mtime_ns: int) -> tuple[str | None, PowerNotes]:
    """(study id, power notes) of one config file. The mtime is part of the cache key."""
    text = Path(path).read_text(encoding="utf-8")
    found = re.search(r"^study_id:\s*(\S+)", text, flags=re.MULTILINE)
    return (found.group(1) if found else None), power_notes(text)


def _config_notes(request: Request, study_id: str) -> PowerNotes:
    settings = request.app.state.settings
    for name in settings.study_config_list:
        path = Path(settings.study_root) / name
        try:
            sid, notes = _notes_for(str(path), path.stat().st_mtime_ns)
        except OSError:
            continue
        if sid == study_id:
            return notes
    return PowerNotes(lines=(), command=None, assumptions=None)


# ---------------------------------------------------------------- building the answer


def _points(frame: pd.DataFrame, reps: int, powers: pd.Series | None = None) -> list[PowerPoint]:
    out = []
    for row in frame.itertuples(index=False):
        power = float(row.power)
        hits = int(row.detections) if powers is None else round(power * reps)
        low, high = wilson(hits, reps)
        out.append(
            PowerPoint(
                n=int(row.n), power=power, ci_low=low, ci_high=high, detections=hits, reps=reps
            )
        )
    return out


def _series(
    name: str,
    kind: str,
    true_pp: float | None,
    points: list[PowerPoint],
    planned_n: int,
    smallest: bool = False,
) -> PowerSeries:
    reached = [p.n for p in points if p.power >= TARGET]
    return PowerSeries(
        name=name,
        kind=kind,  # type: ignore[arg-type]
        true_pp=true_pp,
        smallest=smallest,
        points=points,
        n_for_target=reached[0] if reached else None,
        at_planned=next((p for p in points if p.n == planned_n), None),
    )


def _baseline_text(value: float | dict[str, float]) -> str:
    if isinstance(value, dict):
        return ", ".join(f"{k} {v:g}" for k, v in value.items())
    return f"{value:g}"


def _assumptions_out(p: dict) -> PowerAssumptionsOut:
    """The assumptions in a curve's params file (written by `cli power`)."""
    return PowerAssumptionsOut(
        effect_pp=p["effect_pp"],
        arm_effects_pp=p["arm_effects_pp"],
        baseline=_baseline_text(p["baseline"]),
        person_sd_pp=p["person_sd_pp"],
        inattentive=p["inattentive"],
        too_fast=p["too_fast"],
        quitting=p["quitting"],
        undeclared_bot=p["undeclared_bot"],
        reps=p["runs_total"],
        runs_per_seed=p["runs_per_seed"],
        seeds=p["seeds"],
        n_boot=p["n_boot"],
    )


def _limits(config: StudyConfig) -> OnDemandLimits:
    arms = [a.name for a in config.arms.aid_arms] if config.arms else []
    planned = config.analysis.planned_n
    grid = sorted(
        {
            max(POWER_MIN_N, min(POWER_MAX_N, round(planned * f / 10) * 10))
            for f in (0.4, 0.6, 0.8, 1.0)
        }
    )
    return OnDemandLimits(
        max_n=POWER_MAX_N,
        min_n=POWER_MIN_N,
        max_points=POWER_MAX_POINTS,
        max_reps=POWER_MAX_REPS,
        n_boot=POWER_BOOTSTRAP,
        default_ns=grid[:POWER_MAX_POINTS],
        arms=arms,
    )


def _envelope(
    loaded: LoadedStudy,
    source: str,
    series: list[PowerSeries],
    assumptions: PowerAssumptionsOut | None,
    notes: PowerNotes,
    curve_file: str | None,
) -> PowerResponse:
    config = loaded.config
    return PowerResponse(
        study_id=config.study_id,
        version=config.version,
        mode=config.mode,
        config_hash=config_hash(config),
        design=config.design.type,
        planned_n=config.analysis.planned_n,
        target=TARGET,
        source=source,  # type: ignore[arg-type]
        curve_file=curve_file,
        rule=RULE_ARMS if config.arms else RULE_SINGLE,
        series=series,
        assumptions=assumptions,
        reproduce=list(notes.lines),
        command=notes.command,
        on_demand=_limits(config),
    )


def precomputed(loaded: LoadedStudy, root: str, notes: PowerNotes) -> PowerResponse:
    """The stored curve with the assumptions in its params file (`cli power` writes it)."""
    config = loaded.config
    planned = config.analysis.planned_n
    found = read_curve(root, config.study_id)
    if found is None:
        return _envelope(loaded, "none", [], None, PowerNotes((), None, None), None)
    curve, by_contrast = found
    reps = int(curve["reps"].iloc[0])
    file = f"analysis/power_results/{config.study_id}_power.csv"
    params = read_params(root, config.study_id)
    assumptions = _assumptions_out(params) if params else None
    if params:
        notes = PowerNotes(notes.lines, params["command"], notes.assumptions)
    if config.arms is None or by_contrast is None:
        series = [_series("aid vs no aid", "single", None, _points(curve, reps), planned)]
        if assumptions and assumptions.effect_pp is not None:
            series[0].true_pp = assumptions.effect_pp
        return _envelope(loaded, "precomputed", series, assumptions, notes, file)
    kinds = {f"{a} vs {b}": kind for kind, a, b in config.arms.planned_contrasts()}
    truth = {c["name"]: c["true_pp"] for c in (params or {}).get("contrasts", [])}
    smallest = (params or {}).get("smallest_declared_contrast")
    out = []
    for name, group in by_contrast.groupby("contrast", sort=False):
        group = group.sort_values("n")
        if str(name) not in kinds:
            # The stored curve is older than the config's planned comparisons: say so (a guess
            # at its kind would label a number wrongly) instead of failing with a 500.
            raise HTTPException(status_code=409, detail=STALE_CURVE.format(name=name))
        out.append(
            _series(
                str(name),
                kinds[str(name)],
                float(truth.get(str(name), group["true_pp"].iloc[0])),
                _points(group, reps, powers=group["power"]),
                planned,
                smallest=name == smallest,
            )
        )
    # The declared contrasts first (the smallest at the top), then each arm against no aid.
    out.sort(key=lambda s: (s.kind != "declared", not s.smallest, s.name))
    return _envelope(loaded, "precomputed", out, assumptions, notes, file)


@router.get(
    "/power",
    response_model=PowerResponse,
    summary="The power curve for the planned analysis",
    description="The precomputed power curve from analysis/power_results (no simulation runs), "
    "the assumptions read from the config's own Reproduce command, the planned n, and the "
    "limits of the small on-demand check. Every point has a 95% Monte Carlo interval.",
)
def get_power(study_id: str, request: Request) -> PowerResponse:
    loaded = _loaded(request, study_id)
    notes = _config_notes(request, study_id)
    return precomputed(loaded, request.app.state.settings.study_root, notes)


def run_power(loaded: LoadedStudy, body: PowerRequest, root: str) -> PowerResponse:
    """A small power curve, run now. The caller has checked the bounds and the rate limit."""
    config = loaded.config
    grid = body.ns or _limits(config).default_ns
    params = SimParams(baseline=BASELINE, person_sd_pp=PERSON_SD_PP, **SHARES)
    planned = config.analysis.planned_n
    try:
        with _one_run_at_a_time(), cached_yaml():
            if config.arms is not None:
                if body.arm_effects_pp is None:
                    raise ValueError("this study has aid arms: give each arm's true effect")
                arms = arms_power_curve(
                    config,
                    root=root,
                    arm_effects_pp=body.arm_effects_pp,
                    grid=grid,
                    reps=body.reps,
                    n_boot=POWER_BOOTSTRAP,
                    seed=body.seed,
                    target=TARGET,
                    params=params,
                )
                series = _arms_series(arms, config, planned)
                effects = body.arm_effects_pp
                effect = None
            else:
                single = power_curve(
                    config,
                    root=root,
                    effect_pp=body.effect_pp,
                    grid=grid,
                    reps=body.reps,
                    n_boot=POWER_BOOTSTRAP,
                    seed=body.seed,
                    target=TARGET,
                    params=params,
                )
                series = [
                    _series(
                        "aid vs no aid",
                        "single",
                        body.effect_pp,
                        _points(single.curve, body.reps),
                        planned,
                    )
                ]
                effects = None
                effect = body.effect_pp
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    assumptions = PowerAssumptionsOut(
        effect_pp=effect,
        arm_effects_pp=effects,
        baseline=_baseline_text(BASELINE),
        person_sd_pp=PERSON_SD_PP,
        reps=body.reps,
        runs_per_seed=body.reps,
        seeds=[body.seed],
        n_boot=POWER_BOOTSTRAP,
        **SHARES,
    )
    return _envelope(loaded, "on_demand", series, assumptions, PowerNotes((), None, None), None)


def _arms_series(result: ArmsPowerResult, config: StudyConfig, planned: int) -> list[PowerSeries]:
    assert config.arms is not None
    kinds = {f"{a} vs {b}": kind for kind, a, b in config.arms.planned_contrasts()}
    reps = result.reps
    out = []
    for name, group in result.by_contrast.groupby("contrast", sort=False):
        group = group.sort_values("n")
        out.append(
            _series(
                str(name),
                kinds[str(name)],
                float(_number(group["true_pp"].iloc[0]) or 0.0),
                _points(group, reps, powers=group["power"]),
                planned,
                smallest=name == result.contrast,
            )
        )
    out.sort(key=lambda s: (s.kind != "declared", not s.smallest, s.name))
    return out


@router.post(
    "/power",
    response_model=PowerResponse,
    summary="Run a small power curve now",
    description="Bounded on purpose: at most "
    f"{POWER_MAX_POINTS} values of n between {POWER_MIN_N} and {POWER_MAX_N}, at most "
    f"{POWER_MAX_REPS} simulated studies per n, a per-address rate limit and one run at a time. "
    "Seeded: the same request gives the same numbers. A curve this small is rough; read the "
    "intervals.",
    responses={
        422: {"description": "A bound or an assumption is not accepted."},
        429: {"description": "Too many power runs from this address."},
        503: {"description": "Another simulation is running."},
    },
)
def post_power(study_id: str, body: PowerRequest, request: Request) -> PowerResponse:
    loaded = _loaded(request, study_id)
    settings = request.app.state.settings
    key = f"power:{client_ip(request)}"
    if not request.app.state.simulation_limiter.allow(key, settings.power_runs_per_hour):
        raise HTTPException(status_code=429, detail=TOO_MANY)
    try:
        return run_power(loaded, body, settings.study_root)
    except BusyError:
        request.app.state.simulation_limiter.refund(key)  # a refused request costs no allowance
        raise
