"""What a study's power analysis assumed, read back from the study's own config file.

The planned sample size in a config is justified by a comment block that ends in the exact
`python -m cli power ...` command that produced the curve (see `config/hints_demo.yaml`).
This module reads that command back, so the dashboard shows the assumptions the curve was
computed with from one place and nothing is typed twice. It also reads the precomputed curve
files in `analysis/power_results/` and gives the Monte Carlo interval for a power estimate.

Pure helpers: no web, no database. Nothing here runs a simulation.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import shlex
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from analysis.arms import smallest_declared_contrast
from analysis.power import CURVE_COLUMNS, default_grid
from engine.config import NO_AID, StudyConfig

POWER_DIR = "analysis/power_results"


@dataclass(frozen=True)
class PowerAssumptions:
    """The settings of a power run, as the `cli power` command gave them (defaults filled in)."""

    effect_pp: float
    arm_effects_pp: dict[str, float] | None
    baseline: float | dict[str, float]
    person_sd_pp: float
    inattentive: float
    too_fast: float
    quitting: float
    undeclared_bot: float
    reps: int
    n_boot: int
    seed: int
    target: float
    # Rarely changed; the stored params files leave them out while they have these defaults.
    difficulty_slope_pp: float = 3.0
    aid_effect_sd_pp: float = 0.0
    ns: tuple[int, ...] = ()  # the n grid the command computes
    out: str | None = None  # the --out path, when given


@dataclass(frozen=True)
class PowerNotes:
    """What the config file says about its power analysis."""

    lines: tuple[str, ...]  # the "Reproduce" comment, without the leading "# "
    command: str | None  # the `uv run python -m cli power ...` line, when there is one
    assumptions: PowerAssumptions | None


def _parser() -> argparse.ArgumentParser:
    # The same options and defaults as `cli power` (cli/__main__.py), only those that matter.
    p = argparse.ArgumentParser(add_help=False, exit_on_error=False)
    p.add_argument("config")
    p.add_argument("--effect-pp", type=float, default=10.0)
    p.add_argument("--reps", type=int, default=40)
    p.add_argument("--n-boot", type=int, default=1000)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--target", type=float, default=0.8)
    p.add_argument("--baseline", action="append")
    p.add_argument("--arm-effect", action="append")
    p.add_argument("--person-sd-pp", type=float, default=8.0)
    p.add_argument("--inattentive", type=float, default=0.0)
    p.add_argument("--too-fast", type=float, default=0.0)
    p.add_argument("--quitting", type=float, default=0.0)
    p.add_argument("--undeclared-bot", type=float, default=0.0)
    p.add_argument("--difficulty-slope-pp", type=float, default=3.0)
    p.add_argument("--aid-effect-sd-pp", type=float, default=0.0)
    p.add_argument("--ns")
    p.add_argument("--n-max", type=int, default=120)
    p.add_argument("--step", type=int, default=20)
    p.add_argument("--out")
    return p


def parse_power_command(command: str) -> PowerAssumptions | None:
    """The assumptions in one `... -m cli power <config> --option value ...` command, or None
    when it cannot be read (the page then shows the command text only)."""
    try:
        words = shlex.split(command)
        start = words.index("power")
        args, _unused = _parser().parse_known_args(words[start + 1 :])
        baseline: float | dict[str, float] = 0.6
        if args.baseline:
            if all("=" not in b for b in args.baseline):
                baseline = float(args.baseline[0])
            else:
                baseline = {k: float(v) for k, _, v in (b.partition("=") for b in args.baseline)}
        arms = None
        if args.arm_effect:
            arms = {k: float(v) for k, _, v in (a.partition("=") for a in args.arm_effect)}
        grid = (
            [int(v) for v in args.ns.split(",")] if args.ns else default_grid(args.n_max, args.step)
        )
    except (ValueError, argparse.ArgumentError, SystemExit):
        return None
    return PowerAssumptions(
        effect_pp=args.effect_pp,
        arm_effects_pp=arms,
        baseline=baseline,
        person_sd_pp=args.person_sd_pp,
        inattentive=args.inattentive,
        too_fast=args.too_fast,
        quitting=args.quitting,
        undeclared_bot=args.undeclared_bot,
        difficulty_slope_pp=args.difficulty_slope_pp,
        aid_effect_sd_pp=args.aid_effect_sd_pp,
        reps=args.reps,
        n_boot=args.n_boot,
        seed=args.seed,
        target=args.target,
        ns=tuple(sorted(grid)),
        out=args.out,
    )


def power_notes(config_text: str) -> PowerNotes:
    """Find the power analysis's "Reproduce" comment in a config file's text."""
    comments = [
        line.strip().removeprefix("#").strip()
        for line in config_text.splitlines()
        if line.strip().startswith("#")
    ]
    start = next((i for i, text in enumerate(comments) if text.startswith("Reproduce:")), None)
    if start is None:
        return PowerNotes(lines=(), command=None, assumptions=None)
    block = [comments[start]]
    command = None
    for text in comments[start:]:
        if "-m cli power" in text:
            command = text[text.index("uv run") :] if "uv run" in text else text
            block = comments[start : comments.index(text, start) + 1]
            break
    return PowerNotes(
        lines=tuple(block),
        command=command,
        assumptions=parse_power_command(command) if command else None,
    )


def wilson(detections: int, reps: int, z: float = 1.96) -> tuple[float, float]:
    """95% interval for a share of `detections` in `reps` runs (Wilson's score interval).

    The plain "estimate plus or minus 2 standard errors" is too narrow near 0% and 100% and
    with few runs; this one is not."""
    if reps < 1:
        return (0.0, 1.0)
    p = detections / reps
    denom = 1 + z * z / reps
    centre = (p + z * z / (2 * reps)) / denom
    half = z * math.sqrt(p * (1 - p) / reps + z * z / (4 * reps * reps)) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


def read_curve(root: str | Path, study_id: str) -> tuple[pd.DataFrame, pd.DataFrame | None] | None:
    """The precomputed curve for a study (and, for aid arms, every planned comparison), or None.

    `<root>/analysis/power_results/<study_id>_power.csv`, plus `<study_id>_power.by_contrast.csv`
    when the study has arms. A file that cannot be read counts as missing."""
    folder = Path(root) / POWER_DIR
    main = folder / f"{study_id}_power.csv"
    try:
        curve = pd.read_csv(main)
        if list(curve.columns) != CURVE_COLUMNS or curve.empty:
            return None
        by = folder / f"{study_id}_power.by_contrast.csv"
        contrasts = pd.read_csv(by) if by.exists() else None
    except (OSError, ValueError, pd.errors.ParserError):
        return None
    return curve.sort_values("n").reset_index(drop=True), contrasts


# ---------------------------------------------------------------- the params file beside a curve

SEEDS_IN_COMMENT = re.compile(r"for seeds? ((?:\d+(?:, | and |,)?)+)")


def seeds_in_notes(notes: PowerNotes, command_seed: int) -> list[int]:
    """The seeds a curve was run with: the ones the Reproduce comment names ("run this command
    for seed 1, 2, 3 and 4 ... and add up the detections"), else the command's own seed."""
    found = SEEDS_IN_COMMENT.search(" ".join(notes.lines))
    return [int(x) for x in re.findall(r"\d+", found.group(1))] if found else [command_seed]


def params_path(folder: str | Path, study_id: str) -> Path:
    return Path(folder) / f"{study_id}_power.params.json"


def build_params(config: StudyConfig, a: PowerAssumptions, command: str, seeds: list[int]) -> dict:
    """Everything the curve file does not say about how it was made, as plain JSON.

    Written by `cli power` beside its `--out` file, and checked against the config's own
    `Reproduce:` command and the curve file by tests/test_power_results.py."""
    contrasts: list[dict] = []
    smallest = None
    if config.arms is not None and a.arm_effects_pp is not None:
        truth = {**a.arm_effects_pp, NO_AID: 0.0}
        contrasts = [
            {"name": f"{x} vs {y}", "kind": kind, "true_pp": truth[x] - truth[y]}
            for kind, x, y in config.arms.planned_contrasts()
        ]
        if config.arms.contrasts:
            first, second, _ = smallest_declared_contrast(config.arms, a.arm_effects_pp)
            smallest = f"{first} vs {second}"
    # Written only when changed from the defaults, so the params files of the stored curves
    # (made with the defaults) stay exactly as they are.
    extra: dict = {}
    if a.difficulty_slope_pp != PowerAssumptions.difficulty_slope_pp:
        extra["difficulty_slope_pp"] = a.difficulty_slope_pp
    if a.aid_effect_sd_pp != PowerAssumptions.aid_effect_sd_pp:
        extra["aid_effect_sd_pp"] = a.aid_effect_sd_pp
    return {
        "study_id": config.study_id,
        "command": command,
        "effect_pp": None if a.arm_effects_pp else a.effect_pp,
        "arm_effects_pp": a.arm_effects_pp,
        "baseline": a.baseline,
        "person_sd_pp": a.person_sd_pp,
        "inattentive": a.inattentive,
        "too_fast": a.too_fast,
        "quitting": a.quitting,
        "undeclared_bot": a.undeclared_bot,
        **extra,
        "ns": list(a.ns),
        "runs_per_seed": a.reps,
        "seeds": seeds,
        "runs_total": a.reps * len(seeds),
        "n_boot": a.n_boot,
        "target": a.target,
        "out": a.out,
        "contrasts": contrasts,
        "smallest_declared_contrast": smallest,
        # Holm's correction covers every planned comparison (analysis/arms.py).
        "holm_family": [c["name"] for c in contrasts],
    }


def write_params(
    path: str | Path, config: StudyConfig, a: PowerAssumptions, command: str, seeds: list[int]
) -> Path:
    path = Path(path)
    path.write_text(
        json.dumps(build_params(config, a, command, seeds), indent=2) + "\n", encoding="utf-8"
    )
    return path


def read_params(root: str | Path, study_id: str) -> dict | None:
    """The params file beside a study's stored curve, or None when missing or unreadable."""
    try:
        data = json.loads(params_path(Path(root) / POWER_DIR, study_id).read_text("utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None
