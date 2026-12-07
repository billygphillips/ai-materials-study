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
import math
import shlex
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from analysis.power import CURVE_COLUMNS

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
        reps=args.reps,
        n_boot=args.n_boot,
        seed=args.seed,
        target=args.target,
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
