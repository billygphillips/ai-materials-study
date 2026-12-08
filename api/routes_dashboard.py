"""Researcher routes for one study's dashboard: its design, and a simulation on demand.

`GET /api/studies/{id}/design` returns the counterbalancing cells and the engine's balance
report. `POST /api/studies/{id}/simulation` simulates participants in memory (nothing is
stored), runs the study's planned analysis on them and returns the estimates, the accuracy by
condition and task type, and a provenance record. The simulation and the analysis are
`analysis/simulate.py` and `analysis/analyze.py`: this file only bounds, calls and reshapes.

Access: both routes need the researcher token while any loaded study is live (the same rule
as the studies list). The dependency runs first, so a visitor without the token cannot even
learn whether a study id exists.

Bounds, because the simulation is real CPU time on a small server and the public demo is open
to everyone: at most `MAX_N` participants and `MAX_BOOTSTRAP` resamples (checked before any
work starts), at most `SIMULATIONS_PER_HOUR` runs per address, and one run at a time on the
server (a second request while one is running gets a 503, not a queue). Seeded: the same
study, parameters and seed give the same numbers.

`GET /setup`, `GET /data` and `GET /export` (#114) read the study's config and its stored
sessions. `/data` reports every participant type on its own, never pooled. `/export` is the zip
built by `api/export.py`. All three sit behind the same researcher-token dependency.

The JSON routes return no item, answer key or participant's answers: only design cells
and aggregate numbers.
"""

from __future__ import annotations

import math
import threading
from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Literal

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy.orm import Session

import engine
from analysis.analyze import (
    SessionRecord,
    accuracy_by_condition,
    analyze,
    record_rows,
    sessions_to_frame,
)
from analysis.arms import ALPHA, accuracy_by_arm, analyze_arms
from analysis.power import cached_yaml
from analysis.simulate import SimParams, arm_effects, simulate
from api import export as export_bundle
from api.clientip import client_ip
from api.routes_studies import (
    ArmInfo,
    ComparisonInfo,
    ConditionInfo,
    any_live,
    require_researcher,
    study_aid_source,
    study_arms,
    study_comparisons,
    study_conditions,
)
from api.studies import LoadedStudy
from engine.aids import aid_libraries, load_aids
from engine.config import StudyConfig, config_hash
from engine.design import BalanceReport, Cell, balance_report
from engine.materials import MaterialsError, load_items
from engine.validate import validate_loaded_study

MAX_N = 500  # simulated participants per run (the engine itself allows 5000)
MAX_BOOTSTRAP = 2000  # bootstrap resamples per interval
DEFAULT_BOOTSTRAP = 1000
MAX_SHARE = 0.5  # largest share of any one kind of problem participant

# Drafted text, listed on tracking issue #69.
BUSY = "A simulation is already running on this server. Try again in a moment."
TOO_MANY = "Too many simulations from this address. Try again later."
NOT_FOUND = "No study with that id."
ARMS_UNKNOWN = "arm_effects_pp names {names}, which are not aid arms of this study ({arms})."
ARMS_NOT_HERE = "arm_effects_pp is for studies with aid arms; this study has none."

router = APIRouter(
    prefix="/api/studies/{study_id}",
    tags=["researcher"],
    dependencies=[Depends(require_researcher)],
    responses={401: {"description": "Live copy: the researcher token is missing or wrong."}},
)

# One simulation at a time: the work is CPU-bound, and `cached_yaml` swaps a module-level
# parser for the duration of a run, which two overlapping runs must not do.
_run_lock = threading.Lock()


class CellInfo(BaseModel):
    id: str = Field(description="Cell id such as c07.")
    task_order: list[str] = Field(description="Task types in the order the blocks appear.")
    aided: list[str] = Field(description="Task types shown with the aid in this cell.")
    unaided: list[str] = Field(description="Task types shown without the aid in this cell.")
    condition: str | None = Field(description="Condition name (between designs); null for within.")
    first_block_aided: bool = Field(description="Whether the first block is aided.")
    arm: str | None = Field(
        default=None, description="Aid arm of the cell (between design with arms); else null."
    )
    arm_by_task: dict[str, str] | None = Field(
        default=None,
        description="Within design with arms: the arm of each task type's block, in block "
        "order (`no_aid` for an unaided block); else null.",
    )


class DesignRules(BaseModel):
    condition_assignment: str = Field(description="The config's condition_assignment.")
    task_order: str = Field(description="The config's task_order.")
    starting_condition: str = Field(description="The config's starting_condition.")
    items_per_block: int = Field(description="Scored items per block.")
    planned_n: int | None = Field(description="Planned number of sessions, if the config has one.")


class DesignResponse(BaseModel):
    study_id: str = Field(description="The study's id.")
    version: str = Field(description="The config's version.")
    title: str = Field(description="Researcher-facing title.")
    design: Literal["within", "between"] = Field(description="Within or between design.")
    mode: Literal["demo", "live"] = Field(description="The study's mode.")
    config_hash: str = Field(description="SHA-256 of the normalised config.")
    task_types: list[str] = Field(description="Task types, in config order.")
    conditions: list[ConditionInfo] = Field(description="Conditions, labelled by aid source.")
    rules: DesignRules = Field(description="The design settings that shape the cells.")
    arms: list[ArmInfo] = Field(
        default_factory=list, description="The aid arms (none for a study without arms)."
    )
    comparisons: list[ComparisonInfo] = Field(
        default_factory=list,
        description="The planned comparisons of an arm study: each aid arm against no aid and "
        "the contrasts declared in the config. Holm's correction covers all of them.",
    )
    cells: list[CellInfo] = Field(description="Every counterbalancing cell, in assignment order.")
    balance: BalanceReport = Field(description="The engine's balance report for the cells.")


class SimulationRequest(BaseModel):
    """What to simulate. Every bound is checked before any work starts."""

    model_config = ConfigDict(extra="forbid")

    n: int = Field(default=200, ge=2, le=MAX_N, description="Simulated participants.")
    seed: int = Field(default=42, ge=0, le=2**31 - 1, description="Seed for everything random.")
    aid_effect_pp: float = Field(
        default=10.0, ge=-30, le=30, description="True aid effect, percentage points."
    )
    arm_effects_pp: dict[str, float] | None = Field(
        default=None,
        description="Studies with aid arms: the true effect of each aid arm in percentage "
        "points, by arm name (an arm left out gets aid_effect_pp; no_aid is 0 by definition).",
    )
    undeclared_bot: float = Field(default=0.04, ge=0, le=MAX_SHARE, description="Share of bots.")
    inattentive: float = Field(default=0.0, ge=0, le=MAX_SHARE, description="Share inattentive.")
    too_fast: float = Field(
        default=0.0, ge=0, le=MAX_SHARE, description="Share answering too fast."
    )
    quitting: float = Field(default=0.0, ge=0, le=MAX_SHARE, description="Share who quit partway.")
    bootstrap: int = Field(
        default=DEFAULT_BOOTSTRAP,
        ge=100,
        le=MAX_BOOTSTRAP,
        description="Bootstrap resamples per confidence interval.",
    )

    @model_validator(mode="after")
    def _shares_fit(self) -> SimulationRequest:
        if self.arm_effects_pp is not None:
            if len(self.arm_effects_pp) > 20:
                raise ValueError("arm_effects_pp names too many arms")
            if any(not -30 <= v <= 30 for v in self.arm_effects_pp.values()):
                raise ValueError("each arm effect must be between -30 and 30 points")
        if self.undeclared_bot + self.inattentive + self.too_fast + self.quitting > 1:
            raise ValueError("the shares of problem participants add up to more than 1")
        return self


class EstimateRow(BaseModel):
    participant_type: str = Field(description="Who the rows are about (simulated here).")
    exclusions: Literal["without", "with"] = Field(
        description="Whether the study's exclusion rules were applied."
    )
    estimate_pp: float | None = Field(description="Estimated aid effect, percentage points.")
    ci_low_pp: float | None = Field(description="Lower end of the 95% bootstrap CI.")
    ci_high_pp: float | None = Field(description="Upper end of the 95% bootstrap CI.")
    n: int = Field(description="Participants used.")
    n_aided: int = Field(description="Participants with aided responses.")
    n_unaided: int = Field(description="Participants with unaided responses.")
    n_excluded: int = Field(description="Participants the exclusion rules left out.")
    note: str = Field(description="A warning about over-reading this row; empty if none.")


class AccuracyRow(BaseModel):
    participant_type: str = Field(description="Who the row is about (simulated here).")
    task_type: str = Field(description="Task type.")
    aided: bool = Field(description="Whether this row is the aided condition.")
    condition: str = Field(description="Condition label by aid source, e.g. AI-written strategy.")
    accuracy_pp: float = Field(description="Share of scored responses right, in percent.")
    ci_low_pp: float | None = Field(description="Lower end of the 95% bootstrap CI.")
    ci_high_pp: float | None = Field(description="Upper end of the 95% bootstrap CI.")
    n: int = Field(description="Participants in the row (after exclusions).")
    n_responses: int = Field(description="Scored responses in the row.")


class ArmTruth(BaseModel):
    arm: ArmInfo = Field(description="The arm.")
    true_effect_pp: float = Field(
        description="The effect put into the simulated data for this arm, against no aid "
        "(0 for no_aid)."
    )


class ComparisonRow(BaseModel):
    participant_type: str = Field(description="Who the row is about (simulated here).")
    exclusions: Literal["without", "with"] = Field(
        description="Whether the study's exclusion rules were applied."
    )
    kind: Literal["arm_vs_no_aid", "declared"] = Field(
        description="Where the comparison comes from."
    )
    name: str = Field(description="'a vs b': the estimate is a minus b.")
    arm_a: str = Field(description="Name of the first arm.")
    arm_b: str = Field(description="Name of the second arm.")
    true_difference_pp: float | None = Field(description="True a minus b put into the data.")
    estimate_pp: float | None = Field(description="Estimated a minus b, percentage points.")
    ci_low_pp: float | None = Field(
        description="Lower end of the 95% bootstrap CI. Not adjusted for the number of "
        "comparisons: significance is decided by p_holm."
    )
    ci_high_pp: float | None = Field(description="Upper end of the 95% bootstrap CI (unadjusted).")
    p_holm: float | None = Field(
        description="Holm-adjusted p-value over every planned comparison of this participant "
        "type and exclusion setting."
    )
    significant: bool = Field(description="True when p_holm is below 0.05.")
    n: int = Field(description="Participants used.")
    n_excluded: int = Field(description="Participants the exclusion rules left out.")
    note: str = Field(description="A warning about over-reading this row; empty if none.")


class ArmAccuracyRow(BaseModel):
    participant_type: str = Field(description="Who the row is about. Types are never pooled.")
    arm: str = Field(description="Arm name (`no_aid` for no aid).")
    short_label: str = Field(description="Short distinct label for charts.")
    label: str = Field(description="Researcher-facing label, e.g. AI-written strategy.")
    accuracy_pp: float = Field(description="Share of scored responses right, in percent.")
    ci_low_pp: float | None = Field(description="Lower end of the 95% bootstrap CI.")
    ci_high_pp: float | None = Field(description="Upper end of the 95% bootstrap CI.")
    n: int = Field(description="Participants in the row (after exclusions).")
    n_responses: int = Field(description="Scored responses in the row.")


class ArmsResult(BaseModel):
    arms: list[ArmTruth] = Field(description="Each arm with the true effect that was simulated.")
    comparisons: list[ComparisonRow] = Field(
        description="The planned comparisons only, per participant type and exclusion setting."
    )
    accuracy: list[ArmAccuracyRow] = Field(
        description="Accuracy per arm after exclusions, per participant type."
    )
    family_size: int = Field(description="Number of planned comparisons Holm's correction covers.")
    alpha: float = Field(description="Significance level applied to the Holm-adjusted p-values.")


class RunProvenance(BaseModel):
    data: Literal["demo", "simulated"] = Field(
        description="demo when the study is a demo, otherwise simulated: never study data."
    )
    participant_type: str = Field(description="Always simulated here.")
    n: int = Field(description="Simulated participants.")
    seed: int = Field(description="Seed of the simulation and the bootstrap.")
    study_id: str = Field(description="The study's id.")
    version: str = Field(description="The config's version.")
    config_hash: str = Field(description="SHA-256 of the normalised config.")
    aid_source: str = Field(
        description="Source of the aids (ai, human, generic, mixed) or none without an aid."
    )
    git_commit: str = Field(description="Commit of the code served, or unknown.")
    engine_version: str = Field(description="Version of the engine.")


class SimulationResponse(BaseModel):
    params: SimulationRequest = Field(description="What was run.")
    design: Literal["within", "between"] = Field(description="Within or between design.")
    true_effect_pp: float | None = Field(
        description="The effect put into the simulated data; null for a study with aid arms "
        "(it has one true effect per arm, in `arms`)."
    )
    estimates: list[EstimateRow] = Field(description="Without and with exclusions, per type.")
    accuracy: list[AccuracyRow] = Field(description="Accuracy by condition and task type.")
    provenance: RunProvenance = Field(description="What produced these numbers.")
    arms: ArmsResult | None = Field(
        default=None,
        description="Studies with aid arms: the per-arm results. Then `estimates` and `accuracy` "
        "are empty, because pooling all aid arms into 'aided' would not be a planned analysis.",
    )


def _loaded(request: Request, study_id: str) -> LoadedStudy:
    loaded: LoadedStudy | None = request.app.state.studies.get(study_id)
    if loaded is None:
        raise HTTPException(status_code=404, detail=NOT_FOUND)
    return loaded


def _number(value: object) -> float | None:
    """A float for JSON, or None for NaN (JSON has no NaN)."""
    number = float(value)  # type: ignore[arg-type]
    return None if math.isnan(number) else number


@router.get("/design", response_model=DesignResponse, summary="Counterbalancing cells and balance")
def get_design(study_id: str, request: Request) -> DesignResponse:
    loaded = _loaded(request, study_id)
    config, root = loaded.config, request.app.state.settings.study_root
    cells = [_cell_info(cell, config.design.task_types) for cell in loaded.cells]
    design = config.design
    return DesignResponse(
        study_id=config.study_id,
        version=config.version,
        title=config.title,
        design=design.type,
        mode=config.mode,
        config_hash=config_hash(config),
        task_types=list(design.task_types),
        conditions=study_conditions(config, root),
        arms=study_arms(config),
        comparisons=study_comparisons(config),
        rules=DesignRules(
            condition_assignment=design.condition_assignment,
            task_order=design.task_order,
            starting_condition=design.starting_condition,
            items_per_block=design.items_per_block,
            planned_n=config.analysis.planned_n,
        ),
        cells=cells,
        balance=balance_report(loaded.cells),
    )


def _cell_info(cell: Cell, task_types: tuple[str, ...]) -> CellInfo:
    return CellInfo(
        id=cell.id,
        task_order=list(cell.task_order),
        aided=list(cell.aided),
        unaided=[t for t in task_types if t not in cell.aided],
        condition=cell.condition,
        first_block_aided=cell.first_block_aided,
        arm=cell.arm,
        arm_by_task=(
            {task: cell.arm_for(task) for task in cell.task_order}  # type: ignore[misc]
            if cell.arm_by_task is not None
            else None
        ),
    )


class BusyError(HTTPException):
    """503: the server is already doing one run. Routes give the caller's allowance back."""

    def __init__(self, detail: str) -> None:
        super().__init__(status_code=503, detail=detail, headers={"Retry-After": "5"})


@contextmanager
def _one_run_at_a_time() -> Iterator[None]:
    if not _run_lock.acquire(blocking=False):
        raise BusyError(BUSY)
    try:
        yield
    finally:
        _run_lock.release()


def _check_arm_effects(config: StudyConfig, body: SimulationRequest) -> None:
    """The arm effects must name aid arms of this study; refused before any work starts."""
    if body.arm_effects_pp is None:
        return
    if config.arms is None:
        raise HTTPException(status_code=422, detail=ARMS_NOT_HERE)
    aid_arms = [a.name for a in config.arms.aid_arms]
    unknown = sorted(set(body.arm_effects_pp) - set(aid_arms))
    if unknown:
        raise HTTPException(
            status_code=422,
            detail=ARMS_UNKNOWN.format(names=", ".join(unknown), arms=", ".join(aid_arms)),
        )


def run_simulation(
    loaded: LoadedStudy, body: SimulationRequest, root: str, git_commit: str
) -> SimulationResponse:
    """Simulate, analyse and reshape. The caller has checked the bounds and the rate limit."""
    config = loaded.config
    _check_arm_effects(config, body)
    params = SimParams(
        n=body.n,
        seed=body.seed,
        aid_effect_pp=body.aid_effect_pp,
        arm_effects_pp=body.arm_effects_pp,
        undeclared_bot=body.undeclared_bot,
        inattentive=body.inattentive,
        too_fast=body.too_fast,
        quitting=body.quitting,
    )
    # The one-run lock covers the analysis too (bootstrap resampling is the heavier part), so a
    # second request cannot start while the first is still being analysed.
    with _one_run_at_a_time():
        return _simulate_and_analyse(config, params, body, root, git_commit)


def _simulate_and_analyse(
    config: StudyConfig,
    params: SimParams,
    body: SimulationRequest,
    root: str,
    git_commit: str,
) -> SimulationResponse:
    with cached_yaml():
        simulation = simulate(config, params, root=root)
    frame = sessions_to_frame(simulation.records)
    provenance = RunProvenance(
        data="demo" if config.mode == "demo" else "simulated",
        participant_type="simulated",
        n=params.n,
        seed=params.seed,
        study_id=config.study_id,
        version=config.version,
        config_hash=simulation.config_hash,
        aid_source=study_aid_source(config, root),
        git_commit=git_commit,
        engine_version=engine.__version__,
    )
    if config.arms is not None:
        return SimulationResponse(
            params=body,
            design=config.design.type,
            true_effect_pp=None,
            estimates=[],
            accuracy=[],
            arms=_arms_result(config, params, frame, body),
            provenance=provenance,
        )
    results = analyze(frame, n_boot=body.bootstrap, seed=body.seed)
    accuracy = accuracy_by_condition(frame, n_boot=body.bootstrap, seed=body.seed)
    conditions = study_conditions(config, root)
    label = {c.aided: c.label for c in conditions}  # aided and unaided labels
    order = {t: i for i, t in enumerate(config.design.task_types)}
    accuracy = accuracy.assign(order=accuracy["task_type"].map(order)).sort_values(
        ["participant_type", "order", "aided"], ascending=[True, True, True]
    )
    return SimulationResponse(
        params=body,
        design=config.design.type,
        true_effect_pp=params.aid_effect_pp,
        estimates=[_estimate_row(r) for r in results.itertuples(index=False)],
        accuracy=[_accuracy_row(r, label) for r in accuracy.itertuples(index=False)],
        provenance=provenance,
    )


def _arms_result(
    config: StudyConfig, params: SimParams, frame: pd.DataFrame, body: SimulationRequest
) -> ArmsResult:
    """The planned arm comparisons and the accuracy per arm for a simulated arm study."""
    assert config.arms is not None
    truth = {str(k): v for k, v in arm_effects(config, params).items()}
    table = analyze_arms(
        frame, config.arms, n_boot=body.bootstrap, seed=body.seed, true_effects_pp=truth
    )
    info = {a.name: a for a in study_arms(config)}
    return ArmsResult(
        arms=[ArmTruth(arm=a, true_effect_pp=truth.get(a.name, 0.0)) for a in info.values()],
        comparisons=[_comparison_row(r) for r in table.itertuples(index=False)],
        accuracy=_arm_accuracy_rows(
            accuracy_by_arm(frame, n_boot=body.bootstrap, seed=body.seed), info
        ),
        family_size=len(config.arms.planned_contrasts()),
        alpha=ALPHA,
    )


def _comparison_row(row: tuple) -> ComparisonRow:
    d = row._asdict()
    return ComparisonRow(
        participant_type=d["participant_type"],
        exclusions=d["exclusions"],
        kind=d["kind"],
        name=d["contrast"],
        arm_a=d["arm_a"],
        arm_b=d["arm_b"],
        true_difference_pp=_number(d["true_contrast_pp"]),
        estimate_pp=_number(d["estimate_pp"]),
        ci_low_pp=_number(d["ci_low_pp"]),
        ci_high_pp=_number(d["ci_high_pp"]),
        p_holm=_number(d["p_holm"]),
        significant=bool(d["significant"]),
        n=int(d["n"]),
        n_excluded=int(d["n_excluded"]),
        note=str(d["note"]),
    )


def _arm_accuracy_rows(table: pd.DataFrame, info: dict[str, ArmInfo]) -> list[ArmAccuracyRow]:
    """Rows in the study's arm order, per participant type."""
    order = {name: i for i, name in enumerate(info)}
    table = table.assign(order=table["arm"].map(order)).sort_values(["participant_type", "order"])
    return [
        ArmAccuracyRow(
            participant_type=r.participant_type,
            arm=r.arm,
            short_label=info[r.arm].short_label,
            label=info[r.arm].label,
            accuracy_pp=float(r.accuracy_pp),
            ci_low_pp=_number(r.ci_low_pp),
            ci_high_pp=_number(r.ci_high_pp),
            n=int(r.n),
            n_responses=int(r.n_responses),
        )
        for r in table.itertuples(index=False)
        if r.arm in info
    ]


def _estimate_row(row: tuple) -> EstimateRow:
    d = row._asdict()
    return EstimateRow(
        participant_type=d["participant_type"],
        exclusions=d["exclusions"],
        estimate_pp=_number(d["estimate_pp"]),
        ci_low_pp=_number(d["ci_low_pp"]),
        ci_high_pp=_number(d["ci_high_pp"]),
        n=int(d["n"]),
        n_aided=int(d["n_aided"]),
        n_unaided=int(d["n_unaided"]),
        n_excluded=int(d["n_excluded"]),
        note=str(d["note"]),
    )


def _accuracy_row(row: tuple, label: dict[bool, str]) -> AccuracyRow:
    d = row._asdict()
    return AccuracyRow(
        participant_type=d["participant_type"],
        task_type=d["task_type"],
        aided=bool(d["aided"]),
        condition=label[bool(d["aided"])],
        accuracy_pp=float(d["accuracy_pp"]),
        ci_low_pp=_number(d["ci_low_pp"]),
        ci_high_pp=_number(d["ci_high_pp"]),
        n=int(d["n"]),
        n_responses=int(d["n_responses"]),
    )


@router.post(
    "/simulation",
    response_model=SimulationResponse,
    summary="Simulate participants and run the planned analysis",
    description="For planning and demos only. Simulates participants in memory (nothing is "
    "stored) with the given parameters and seed, runs the study's planned analysis and returns "
    "the estimates, the accuracy by condition and task type and a provenance record. Bounded: "
    f"at most {MAX_N} participants and {MAX_BOOTSTRAP} bootstrap resamples, a per-address rate "
    "limit, and one run at a time.",
    responses={
        429: {"description": "Too many simulations from this address."},
        503: {"description": "Another simulation is running."},
    },
)
def post_simulation(study_id: str, body: SimulationRequest, request: Request) -> SimulationResponse:
    loaded = _loaded(request, study_id)
    _check_arm_effects(loaded.config, body)  # a refused request costs no allowance
    ip = client_ip(request)
    if not request.app.state.simulation_limiter.allow(
        ip, request.app.state.settings.simulations_per_hour
    ):
        raise HTTPException(status_code=429, detail=TOO_MANY)
    settings = request.app.state.settings
    try:
        return run_simulation(loaded, body, settings.study_root, settings.git_commit)
    except BusyError:
        request.app.state.simulation_limiter.refund(ip)  # a refused request costs no allowance
        raise


# ---------------------------------------------------------------- Setup


class TaskTypeCounts(BaseModel):
    task_type: str = Field(description="Task type.")
    scored_items: int = Field(description="Scored items in the materials file.")
    practice_items: int = Field(description="Practice items in the materials file.")
    attention_items: int = Field(description="Attention-check items in the materials file.")
    aids: int = Field(description="Aids in the aid library for this task type.")


class FlowStep(BaseModel):
    kind: str = Field(description="The kind of step, as recorded in responses.")
    detail: str = Field(description="One plain sentence on the step, from the config.")


class ValidationInfo(BaseModel):
    ok: bool = Field(description="True when `cli validate` would report no errors.")
    errors: list[str] = Field(description="Errors from the same checks as `cli validate`.")
    warnings: list[str] = Field(description="Warnings from the same checks.")


class CapsInfo(BaseModel):
    max_sessions: int = Field(description="Maximum sessions allocated, incomplete included.")
    starts_per_ip_per_hour: int = Field(description="Session starts allowed per address per hour.")
    allowlist: bool = Field(description="Whether only listed participant ids may start.")


class SetupResponse(BaseModel):
    study_id: str = Field(description="The study's id.")
    version: str = Field(description="The config's version.")
    title: str = Field(description="Researcher-facing title.")
    mode: Literal["demo", "live"] = Field(description="The study's mode.")
    config_hash: str = Field(description="SHA-256 of the normalised config.")
    design: Literal["within", "between"] = Field(description="Within or between design.")
    conditions: list[ConditionInfo] = Field(description="Conditions, labelled by aid source.")
    arms: list[ArmInfo] = Field(
        default_factory=list,
        description="The aid arms with their declared sources and labels (empty without arms).",
    )
    comparisons: list[ComparisonInfo] = Field(
        default_factory=list,
        description="The planned comparisons of an arm study, fixed before data collection.",
    )
    aid_label: str = Field(description="What participants see the aid called.")
    aid_display: str = Field(description="Where the aid is shown.")
    aid_selection: str = Field(description="How aids are chosen.")
    task_types: list[TaskTypeCounts] = Field(description="Item and aid counts per task type.")
    materials_fake: bool = Field(description="True if any item or aid is flagged as invented.")
    flow: list[FlowStep] = Field(description="The participant flow, in order.")
    exclusions: list[str] = Field(description="Exclusion rules, fixed before data collection.")
    checks: list[str] = Field(description="Data-quality checks switched on.")
    caps: CapsInfo = Field(description="Limits on sessions.")
    planned_n: int = Field(description="Planned number of sessions.")
    primary_analysis: str = Field(description="Name of the planned primary analysis.")
    secondary_analyses: list[str] = Field(description="Secondary analyses.")
    validation: ValidationInfo = Field(description="Result of the study checks, run now.")


def _flow_steps(config: StudyConfig) -> list[FlowStep]:
    flow, design, mat = config.flow, config.design, config.materials
    steps: list[FlowStep] = []
    if flow.consent:
        steps.append(FlowStep(kind="consent", detail="Consent, before anything is recorded."))
    steps.append(FlowStep(kind="instructions", detail="Instructions."))
    if config.practice_items:
        steps.append(
            FlowStep(
                kind="practice",
                detail=f"{config.practice_items} practice items with feedback, never scored.",
            )
        )
    check = flow.comprehension_check
    if check is not None:
        pass_rule = "must pass" if check.must_pass else "may fail"
        steps.append(
            FlowStep(
                kind="comprehension",
                detail=f"{len(check.questions)} questions, {check.max_attempts} attempts, "
                f"{pass_rule}.",
            )
        )
    shown = {
        "before_block": "an aid step before each aided block",
        "with_each_item": "the aid beside each aided item",
        "both": "an aid step before each aided block and the aid beside each item",
    }[mat.aid_display]
    steps.append(
        FlowStep(
            kind="item",
            detail=f"{len(design.task_types)} blocks of {design.items_per_block} scored items "
            f"(one per task type); {shown}.",
        )
    )
    if flow.worked_example:
        steps.append(FlowStep(kind="example", detail="A worked example before each aided block."))
    if config.checks.attention_item:
        steps.append(FlowStep(kind="item", detail="One attention-check item among the items."))
    if flow.recall_question_per_block:
        steps.append(FlowStep(kind="recall", detail="A recall question after each block."))
    if flow.feedback_after_block:
        steps.append(FlowStep(kind="feedback", detail="Feedback after each block."))
    for name in flow.final_questions:
        steps.append(FlowStep(kind="final", detail=f"Final question: {name}."))
    steps.append(FlowStep(kind="complete", detail="Completion screen."))
    return steps


def _task_counts(config: StudyConfig, root: str) -> tuple[list[TaskTypeCounts], bool]:
    try:
        items = load_items(Path(root) / config.materials.problems)
        aids = [a for _, path in aid_libraries(config) for a in load_aids(Path(root) / path)]
    except (MaterialsError, OSError):
        return [], False
    rows = []
    for task in config.design.task_types:
        mine = [i for i in items if i.task_type == task]
        rows.append(
            TaskTypeCounts(
                task_type=task,
                scored_items=sum(1 for i in mine if not i.is_practice and not i.is_attention),
                practice_items=sum(1 for i in mine if i.is_practice),
                attention_items=sum(1 for i in mine if i.is_attention),
                aids=sum(1 for a in aids if a.task_type == task),
            )
        )
    fake = any(i.is_fake for i in items) or any(a.is_fake for a in aids)
    return rows, fake


@router.get(
    "/setup",
    response_model=SetupResponse,
    summary="The study's config summary",
)
def get_setup(study_id: str, request: Request) -> SetupResponse:
    loaded = _loaded(request, study_id)
    # Validation and the task counts read the materials files, so the answer is worked out once
    # per config hash and set of file digests (both fixed when the study was loaded at startup)
    # and reused. It does not use the Data/Export read allowance and holds no lock.
    cache: dict = request.app.state.setup_cache
    key = _setup_key(loaded)
    if key not in cache:
        cache[key] = _setup(loaded, request)
    return cache[key]


def _setup_key(loaded: LoadedStudy) -> tuple:
    """What the Setup answer depends on: the config and the digests of the files it read."""
    m = loaded.materials
    digests = (
        (m.problems_sha256, tuple(sorted(m.library_hashes.items(), key=str)), m.examples_sha256)
        if m is not None
        else None
    )
    return (loaded.config.study_id, config_hash(loaded.config), digests)


def _setup(loaded: LoadedStudy, request: Request) -> SetupResponse:
    config, root = loaded.config, request.app.state.settings.study_root
    # The same checks as `cli validate`, run again now so a changed materials file shows up.
    report = validate_loaded_study(config, (), Path(root), config.study_id)
    tasks, fake = _task_counts(config, root)
    checks = config.checks
    on = [
        f"attention item ({'on' if checks.attention_item else 'off'})",
        f"minimum {checks.min_seconds_per_item:g} seconds per item",
        f"honeypot field ({'on' if checks.honeypot_field else 'off'})",
        "events logged: " + (", ".join(checks.log_events) or "none"),
    ]
    return SetupResponse(
        study_id=config.study_id,
        version=config.version,
        title=config.title,
        mode=config.mode,
        config_hash=config_hash(config),
        design=config.design.type,
        conditions=study_conditions(config, root),
        arms=study_arms(config),
        comparisons=study_comparisons(config),
        aid_label=config.materials.aid_label,
        aid_display=config.materials.aid_display,
        aid_selection=config.materials.aid_selection,
        task_types=tasks,
        materials_fake=fake,
        flow=_flow_steps(config),
        exclusions=[export_bundle.rule_text(r) for r in config.exclusions],
        checks=on,
        caps=CapsInfo(
            max_sessions=config.caps.max_sessions,
            starts_per_ip_per_hour=config.caps.starts_per_ip_per_hour,
            allowlist=loaded.allowed_ids is not None,
        ),
        planned_n=config.analysis.planned_n,
        primary_analysis=config.analysis.primary,
        secondary_analyses=list(config.analysis.secondary),
        validation=ValidationInfo(
            ok=report.ok, errors=list(report.errors), warnings=list(report.warnings)
        ),
    )


# ---------------------------------------------------------------- Data


class TypeCounts(BaseModel):
    participant_type: str = Field(description="Kind of participant. Types are never pooled.")
    in_progress: int = Field(description="Sessions still in progress.")
    complete: int = Field(description="Sessions that reached the end.")
    screened_out: int = Field(description="Sessions screened out.")
    total: int = Field(description="All sessions of this type.")
    excluded: int = Field(description="Sessions the exclusion rules leave out.")
    kept: int = Field(description="Sessions the exclusion rules keep.")


class ReasonRow(BaseModel):
    participant_type: str = Field(description="Kind of participant.")
    kind: Literal["exclusion", "flag"] = Field(description="An exclusion rule or a quality flag.")
    name: str = Field(description="Rule or flag name.")
    sessions: int = Field(description="Sessions of this type it applies to.")


class DataResponse(BaseModel):
    study_id: str = Field(description="The study's id.")
    version: str = Field(description="The config's version.")
    mode: Literal["demo", "live"] = Field(description="The study's mode.")
    config_hash: str = Field(description="SHA-256 of the normalised config.")
    data: Literal["demo", "study"] = Field(description="demo for a demo study, else study.")
    config_hashes: list[str] = Field(description="Config hashes the stored sessions carry.")
    sessions: list[TypeCounts] = Field(description="Sessions by status, per participant type.")
    reasons: list[ReasonRow] = Field(description="Exclusion rules and quality flags, per type.")
    accuracy: list[AccuracyRow] = Field(
        description="Accuracy by condition, per type. Empty for a study with aid arms (see "
        "arm_accuracy: all aid arms together would not be a condition)."
    )
    arms: list[ArmInfo] = Field(
        default_factory=list, description="The aid arms (empty without arms)."
    )
    comparisons: list[ComparisonInfo] = Field(
        default_factory=list, description="The planned comparisons of an arm study."
    )
    arm_accuracy: list[ArmAccuracyRow] = Field(
        default_factory=list,
        description="Accuracy per aid arm, per participant type, from recorded sessions the "
        "exclusion rules keep. Never pooled across types or arms.",
    )
    unreadable: int = Field(description="Sessions in an older stored format, not analysed.")


DATA_BOOTSTRAP = 500  # resamples for the accuracy intervals (fixed, seeded)

# Drafted text, listed on tracking issue #69.
READ_BUSY = "Another data page or export is being prepared on this server. Try again in a moment."
READ_TOO_MANY = "Too many data pages or exports from this address. Try again later."

# One data page or export at a time per process. Both read every session of the study, and a
# 512 MB instance cannot do several at once.
_read_lock = threading.Lock()


def _shared_only(request: Request) -> bool:
    """On a demo copy these routes are open to everyone, so they show only the shared demo
    dataset. A live copy needs the researcher token and shows every session."""
    return not any_live(request.app.state.studies)


def _limit_reads(request: Request) -> str | None:
    """Count this read against the address's allowance; the key counted, or None when exempt.

    On a live copy every request here has already passed the researcher-token check (the
    router's dependency), so it is the researcher's own and is not limited per address: the
    one-at-a-time lock below still applies. A demo copy is open to everyone and is limited."""
    if not _shared_only(request):
        return None
    ip = client_ip(request)
    if not request.app.state.read_limiter.allow(ip, request.app.state.settings.reads_per_hour):
        raise HTTPException(status_code=429, detail=READ_TOO_MANY)
    return ip


def _acquire_read_slot(request: Request, counted: str | None) -> None:
    if not _read_lock.acquire(blocking=False):
        if counted is not None:
            request.app.state.read_limiter.refund(counted)  # a refused request costs nothing
        raise BusyError(READ_BUSY)


@router.get("/data", response_model=DataResponse, summary="Sessions, flags and accuracy")
def get_data(study_id: str, request: Request) -> DataResponse:
    loaded = _loaded(request, study_id)
    counted = _limit_reads(request)
    _acquire_read_slot(request, counted)
    try:
        return _data(loaded, request)
    finally:
        _read_lock.release()


def _data(loaded: LoadedStudy, request: Request) -> DataResponse:
    config, root = loaded.config, request.app.state.settings.study_root
    status: Counter[tuple[str, str]] = Counter()
    excluded: Counter[str] = Counter()
    counts: Counter[tuple[str, str, str]] = Counter()
    hashes: set[str] = set()
    unreadable = 0
    # Only what the accuracy table needs, one small tuple per scored answer.
    scored: list[tuple[str, str, str, bool, bool, bool, str | None]] = []
    with Session(request.app.state.engine) as db:
        for judged in export_bundle.iter_judged(
            db, config.study_id, shared_only=_shared_only(request)
        ):
            kind = judged.row.participant_type
            status[(kind, judged.row.status)] += 1
            if judged.state is None or judged.verdict is None:
                unreadable += 1
                continue
            hashes.add(judged.state.config_hash)
            verdict = judged.verdict
            excluded[kind] += verdict.excluded
            for reason in verdict.reasons:
                counts[(kind, "exclusion", reason.split(":")[0])] += 1
            for flag in verdict.quality.flags:
                counts[(kind, "flag", flag.name)] += 1
            record = SessionRecord(judged.row.participant_id, kind, judged.state)
            scored.extend(
                (
                    r["participant_id"],
                    r["participant_type"],
                    r["task_type"],
                    r["aided"],
                    r["correct"],
                    r["excluded"],
                    r["arm"],
                )
                for r in record_rows(record, verdict)
            )
    types = sorted({kind for kind, _ in status})
    sessions = []
    for kind in types:
        total = sum(n for (k, _), n in status.items() if k == kind)
        sessions.append(
            TypeCounts(
                participant_type=kind,
                in_progress=status[(kind, "in_progress")],
                complete=status[(kind, "complete")],
                screened_out=status[(kind, "screened_out")],
                total=total,
                excluded=excluded[kind],
                kept=total - excluded[kind],
            )
        )
    reasons = [
        ReasonRow(participant_type=t, kind=k, name=n, sessions=c)  # type: ignore[arg-type]
        for (t, k, n), c in sorted(counts.items())
    ]
    accuracy: list[AccuracyRow] = []
    arm_accuracy: list[ArmAccuracyRow] = []
    if scored:
        frame = pd.DataFrame(
            scored,
            columns=[
                "participant_id",
                "participant_type",
                "task_type",
                "aided",
                "correct",
                "excluded",
                "arm",
            ],
        )
        if config.arms is not None:
            info = {a.name: a for a in study_arms(config)}
            arm_accuracy = _arm_accuracy_rows(
                accuracy_by_arm(frame, n_boot=DATA_BOOTSTRAP, seed=0), info
            )
        else:
            label = {c.aided: c.label for c in study_conditions(config, root)}
            table = accuracy_by_condition(frame, n_boot=DATA_BOOTSTRAP, seed=0)
            order = {t: i for i, t in enumerate(config.design.task_types)}
            table = table.assign(order=table["task_type"].map(order)).sort_values(
                ["participant_type", "order", "aided"]
            )
            accuracy = [_accuracy_row(r, label) for r in table.itertuples(index=False)]
    return DataResponse(
        study_id=config.study_id,
        version=config.version,
        mode=config.mode,
        config_hash=config_hash(config),
        data="demo" if config.mode == "demo" else "study",
        config_hashes=sorted(hashes),
        sessions=sessions,
        reasons=reasons,
        accuracy=accuracy,
        arms=study_arms(config),
        comparisons=study_comparisons(config),
        arm_accuracy=arm_accuracy,
        unreadable=unreadable,
    )


# ---------------------------------------------------------------- Export


def _stream(file: object, chunk: int = 64 * 1024) -> Iterator[bytes]:
    try:
        while data := file.read(chunk):  # type: ignore[attr-defined]
            yield data
    finally:
        file.close()  # type: ignore[attr-defined]


@router.get(
    "/export",
    summary="Download the export bundle (zip)",
    response_class=StreamingResponse,
    responses={
        200: {"content": {"application/zip": {}}, "description": "The export bundle."},
        429: {"description": "Too many exports from this address."},
        503: {"description": "Another data page or export is being prepared."},
    },
)
def get_export(study_id: str, request: Request) -> StreamingResponse:
    loaded = _loaded(request, study_id)
    counted = _limit_reads(request)
    settings = request.app.state.settings
    _acquire_read_slot(request, counted)
    try:
        with Session(request.app.state.engine) as db:
            file, size = export_bundle.build_bundle(
                db,
                config=loaded.config,
                study_id=study_id,
                git_commit=settings.git_commit,
                shared_only=_shared_only(request),
            )
    finally:
        _read_lock.release()  # the file is built; sending it needs no lock
    name = export_bundle.bundle_filename(loaded.config)
    return StreamingResponse(
        _stream(file),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{name}"',
            "Content-Length": str(size),
            "Cache-Control": "no-store",
        },
    )
