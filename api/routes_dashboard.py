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

Nothing returned contains an item, an answer key or a participant's answers: only design cells
and aggregate numbers.
"""

from __future__ import annotations

import math
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, model_validator

import engine
from analysis.analyze import accuracy_by_condition, analyze, sessions_to_frame
from analysis.power import cached_yaml
from analysis.simulate import SimParams, simulate
from api.routes_studies import (
    ConditionInfo,
    require_researcher,
    study_aid_source,
    study_conditions,
)
from api.studies import LoadedStudy
from engine.config import config_hash
from engine.design import BalanceReport, Cell, balance_report

MAX_N = 500  # simulated participants per run (the engine itself allows 5000)
MAX_BOOTSTRAP = 2000  # bootstrap resamples per interval
DEFAULT_BOOTSTRAP = 1000
MAX_SHARE = 0.5  # largest share of any one kind of problem participant

# Drafted text, listed on tracking issue #69.
BUSY = "A simulation is already running on this server. Try again in a moment."
TOO_MANY = "Too many simulations from this address. Try again later."
NOT_FOUND = "No study with that id."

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
    true_effect_pp: float = Field(description="The effect put into the simulated data.")
    estimates: list[EstimateRow] = Field(description="Without and with exclusions, per type.")
    accuracy: list[AccuracyRow] = Field(description="Accuracy by condition and task type.")
    provenance: RunProvenance = Field(description="What produced these numbers.")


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
    )


@contextmanager
def _one_run_at_a_time() -> Iterator[None]:
    if not _run_lock.acquire(blocking=False):
        raise HTTPException(status_code=503, detail=BUSY, headers={"Retry-After": "5"})
    try:
        yield
    finally:
        _run_lock.release()


def run_simulation(
    loaded: LoadedStudy, body: SimulationRequest, root: str, git_commit: str
) -> SimulationResponse:
    """Simulate, analyse and reshape. The caller has checked the bounds and the rate limit."""
    config = loaded.config
    params = SimParams(
        n=body.n,
        seed=body.seed,
        aid_effect_pp=body.aid_effect_pp,
        undeclared_bot=body.undeclared_bot,
        inattentive=body.inattentive,
        too_fast=body.too_fast,
        quitting=body.quitting,
    )
    with _one_run_at_a_time(), cached_yaml():
        simulation = simulate(config, params, root=root)
    frame = sessions_to_frame(simulation.records)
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
        provenance=RunProvenance(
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
        ),
    )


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
    ip = request.client.host if request.client else "unknown"
    if not request.app.state.simulation_limiter.allow(
        ip, request.app.state.settings.simulations_per_hour
    ):
        raise HTTPException(status_code=429, detail=TOO_MANY)
    settings = request.app.state.settings
    return run_simulation(loaded, body, settings.study_root, settings.git_commit)
