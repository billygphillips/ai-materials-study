"""Seeded simulated participants that go through the real engine.

A simulated participant is not a row invented in a table. It starts a real session
(`make_state`), answers every step with `advance`, and so gets real scoring, response times,
quality flags and exclusions, exactly as a person on the participant route would. The only
thing the simulator decides is what the participant does: which option to choose, how long
to take, what the browser reports. That is why the analysis sees exactly what real sessions
produce, and why a change to the engine shows up here.

Behaviour profiles (shares are parameters; the rest are `normal`):

* normal: answers correctly with a probability built from the task's baseline accuracy, a
  person effect, the true aid effect (on aided items) and item difficulty.
* inattentive: answers at chance, usually fails the attention item, normal timing.
* too_fast: answers at chance in under two seconds per item.
* quitting: behaves normally, then stops partway (the session stays in progress).
* undeclared_bot: chance accuracy, near-constant 1 s timing, fills the hidden field and
  reports paste events. It goes through the human route and is caught only by the quality
  flags, never by its label.

Everything is seeded: participant i gets its own random stream from `SeedSequence([seed, i])`,
so the same parameters and seed always give the same data, and changing `n` keeps the first
participants the same. All are labelled `simulated`.

Aid arms: with `arm_effects_pp` (arm name to true effect, in percentage points) each arm
has its own true effect, `no_aid` has none, and an arm missing from the mapping gets
`aid_effect_pp`. A person's own aid-effect deviation (`aid_effect_sd_pp`) is added to every
aid arm alike.

The true effect is `aid_effect_pp` added to the success probability of an aided item. It is the
exact effect for a normal participant unless the probability hits the 2% / 98% limits, which
the default parameters stay far from.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, model_validator

from analysis.analyze import SessionRecord
from engine.config import NO_AID, StudyConfig, load_config
from engine.design import build_cells
from engine.materials import parse_items
from engine.state import advance, make_state

PARTICIPANT_TYPE = "simulated"
MAX_N = 5000  # simulation size cap (design section 12)
START = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
PROFILES = ("normal", "inattentive", "too_fast", "quitting", "undeclared_bot")


class SimParams(BaseModel):
    """What to simulate. Every field is stored with the output."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    n: int = Field(default=120, ge=1, le=MAX_N, description="Number of simulated participants.")
    seed: int = Field(default=1, description="Seed for everything random.")
    baseline: float | dict[str, float] = Field(
        default=0.6,
        description="Unaided accuracy (0 to 1): one number for all task types, or a mapping "
        "from task type to accuracy (task types left out use 0.6).",
    )
    aid_effect_pp: float = Field(
        default=10.0, description="True effect of the aid on accuracy, in percentage points."
    )
    person_sd_pp: float = Field(
        default=8.0, ge=0, description="Between-person standard deviation of accuracy (pp)."
    )
    arm_effects_pp: dict[str, float] | None = Field(
        default=None,
        description="Studies with aid arms: the true effect of each arm in percentage points, "
        "by arm name. An arm left out gets aid_effect_pp. Null: every arm gets aid_effect_pp.",
    )
    aid_effect_sd_pp: float = Field(
        default=0.0, ge=0, description="Between-person standard deviation of the aid effect (pp)."
    )
    difficulty_slope_pp: float = Field(
        default=3.0,
        ge=0,
        description="Accuracy lost (pp) per unit of item difficulty above the task type's "
        "average difficulty (gained when below).",
    )
    inattentive: float = Field(default=0.0, ge=0, le=1, description="Share of inattentive.")
    too_fast: float = Field(default=0.0, ge=0, le=1, description="Share of too-fast.")
    quitting: float = Field(default=0.0, ge=0, le=1, description="Share who quit partway.")
    undeclared_bot: float = Field(default=0.0, ge=0, le=1, description="Share of undeclared bots.")

    @model_validator(mode="after")
    def _shares_fit(self) -> SimParams:
        if self.inattentive + self.too_fast + self.quitting + self.undeclared_bot > 1:
            raise ValueError("the shares of inattentive, too-fast, quitting and bots exceed 1")
        values = self.baseline.values() if isinstance(self.baseline, dict) else [self.baseline]
        if any(not 0 <= v <= 1 for v in values):
            raise ValueError("baseline accuracy must be between 0 and 1")
        if self.arm_effects_pp is not None and NO_AID in self.arm_effects_pp:
            raise ValueError(f"{NO_AID} is the reference arm: its effect is 0 by definition")
        return self


class Simulation(BaseModel):
    """Result of `simulate`: the sessions and what produced them."""

    model_config = ConfigDict(arbitrary_types_allowed=True, frozen=True)

    params: SimParams
    study_id: str
    config_hash: str
    records: tuple[SessionRecord, ...]


def arm_effects(config: StudyConfig, params: SimParams) -> dict[str | None, float]:
    """True effect (pp) of the aid in each arm. A study without arms has one aid: the key is
    None (a step's `arm` is None there)."""
    if config.arms is None:
        return {None: params.aid_effect_pp}
    given = params.arm_effects_pp or {}
    unknown = sorted(set(given) - set(config.arms.arm_names))
    if unknown:
        raise ValueError(f"arm_effects_pp names {unknown}, which are not arms of the study")
    return {arm.name: given.get(arm.name, params.aid_effect_pp) for arm in config.arms.aid_arms}


def _baseline(params: SimParams, task_type: str) -> float:
    if isinstance(params.baseline, dict):
        return params.baseline.get(task_type, 0.6)
    return params.baseline


def _draw_profile(params: SimParams, rng: np.random.Generator) -> str:
    shares = [params.inattentive, params.too_fast, params.quitting, params.undeclared_bot]
    u = rng.random()
    edge = 0.0
    for name, share in zip(PROFILES[1:], shares, strict=True):
        edge += share
        if u < edge:
            return name
    return "normal"


def _mean_difficulty(config: StudyConfig, root: Path) -> dict[str, float]:
    text = (root / config.materials.problems).read_text(encoding="utf-8")
    by_type: dict[str, list[int]] = {}
    for item in parse_items(text, config.materials.problems):
        if not (item.is_practice or item.is_attention):
            by_type.setdefault(item.task_type, []).append(item.difficulty)
    return {t: sum(v) / len(v) for t, v in by_type.items()}


def _simulate_one(
    config: StudyConfig,
    cells: tuple,
    index: int,
    params: SimParams,
    root: Path,
    mean_difficulty: dict[str, float],
) -> SessionRecord:
    rng = np.random.default_rng(np.random.SeedSequence([params.seed, index]))
    profile = _draw_profile(params, rng)
    cell = cells[index % len(cells)]  # same cycling as engine.assign, without its session cap
    state = make_state(
        config, cell, int(rng.integers(0, 2**31)), root=root, now=START, demo_chosen=False
    )
    person = rng.normal(0, params.person_sd_pp) / 100
    person_effect = rng.normal(0, params.aid_effect_sd_pp)
    effects = arm_effects(config, params)
    n_items = sum(step.kind == "item" for step in state.steps)
    stop_at = int(rng.integers(1, n_items)) if profile == "quitting" and n_items > 1 else None
    blocks = state.selection.blocks

    clock = state.step_shown_at
    item_no = 0
    while state.status == "in_progress":
        step = state.current_step
        if step.kind == "item" and stop_at == item_no:
            break
        payload: dict = {}
        if step.kind in ("practice", "item"):
            item = state.item(step.item_id)
            careless = profile in ("inattentive", "too_fast", "undeclared_bot")
            if step.is_attention:
                p = 0.25 if careless else 1.0  # attentive people read the instruction
            elif careless:
                p = 1 / len(item.options)  # answers at chance
            else:
                task = blocks[step.block_index].task_type if step.block_index is not None else ""
                p = _baseline(params, task) + person
                if not step.is_practice:
                    if step.aided:
                        p += (effects[step.arm] + person_effect) / 100
                    # Item difficulty applies to every scored item, aided or not.
                    p -= (
                        params.difficulty_slope_pp
                        / 100
                        * (item.difficulty - mean_difficulty.get(task, item.difficulty))
                    )
                p = min(max(p, 0.02), 0.98)
            right = rng.random() < p
            wrong = [o.id for o in item.options if o.id != item.answer]
            payload = {"option": item.answer if right else wrong[int(rng.integers(len(wrong)))]}
        if step.kind == "item":
            if profile == "undeclared_bot":
                payload["honeypot"] = "http://example.invalid"
                payload["events"] = [{"kind": "paste", "at": clock + timedelta(seconds=0.5)}]
                seconds = float(rng.uniform(0.95, 1.05))
            elif profile == "too_fast":
                seconds = float(rng.uniform(0.4, 2.0))
            else:
                seconds = float(np.exp(rng.normal(np.log(14), 0.5)))  # median 14 s, right-skewed
                seconds = max(seconds, 3.5)
            item_no += 1
        else:
            seconds = 5.0
            payload = {
                "consent": {"consent": True},
                "comprehension": {
                    "answers": {q.id: q.answer for q in config.flow.comprehension_check.questions}
                }
                if step.kind == "comprehension"
                else {},
                "recall": {"text": "some recall"},
                "final": {"text": "no"},
            }.get(step.kind, payload)
        clock += timedelta(seconds=seconds)
        state = advance(state, payload, revision=state.revision, now=clock)
    return SessionRecord(
        participant_id=f"sim{params.seed}-{index:04d}",
        participant_type=PARTICIPANT_TYPE,
        state=state,
        profile=profile,
        # Arm studies have no single true effect: the records carry one per arm instead. A
        # pooled number would depend on the design's arm mix, so it is left empty (issue #139).
        true_effect_pp=None if config.arms is not None else params.aid_effect_pp,
        true_arm_effects_pp=effects if config.arms is not None else None,
    )


def simulate(config: StudyConfig, params: SimParams, *, root: str | Path) -> Simulation:
    """Run `params.n` simulated sessions of the study through the real engine."""
    root = Path(root)
    cells = build_cells(config)
    mean_difficulty = _mean_difficulty(config, root)
    records = tuple(
        _simulate_one(config, cells, i, params, root, mean_difficulty) for i in range(params.n)
    )
    return Simulation(
        params=params,
        study_id=config.study_id,
        config_hash=records[0].state.config_hash,
        records=records,
    )


def simulate_file(config_path: str | Path, params: SimParams, *, root: str | Path) -> Simulation:
    """Load a study config and simulate it (the config must validate: `make_state` checks)."""
    config, _ = load_config(Path(config_path))
    return simulate(config, params, root=root)


def params_json(simulation: Simulation) -> str:
    """The parameters and what they were run against, as JSON to store with the data."""
    return json.dumps(
        {
            "participant_type": PARTICIPANT_TYPE,
            "study_id": simulation.study_id,
            "config_hash": simulation.config_hash,
            "params": simulation.params.model_dump(),
        },
        indent=2,
        sort_keys=True,
    )
