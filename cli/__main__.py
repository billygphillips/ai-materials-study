"""Command-line interface: `validate`, `schema`, `simulate`, `analyze`, `power`, `bots`,
`demo-dataset`, `completion-codes`, `cleanup-demo`, `config-reference`, `design-tables`,
`simulation-example`, `llm-run`, `llm-import` and `llm-compare`.

Run `python -m cli <command> --help` for the options of each command."""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import shlex
import sys
import tempfile
from pathlib import Path

import pandas as pd

from analysis.analyze import analyze as run_analysis
from analysis.analyze import sessions_to_frame
from analysis.arms import analyze_arms
from analysis.power import arms_power_curve, default_grid, power_curve
from analysis.power_plan import PowerAssumptions, write_params
from analysis.secondary import has_arms, secondary_analysis
from analysis.simulate import SimParams, params_json, simulate_file
from analysis.simulation_page import DIAGRAM_PATH, diagram_json
from analysis.simulation_page import PAGE_PATH as SIMULATION_PAGE_PATH
from analysis.simulation_page import render as render_example
from analysis.simulation_page import splice as splice_example
from cli.llm import add_parsers as add_llm_parsers
from engine.config import ConfigError, config_json_schema, load_config
from engine.config_reference import PAGE_PATH, render_reference
from engine.design_tables import PAGE_PATH as DESIGNS_PAGE_PATH
from engine.design_tables import render_tables, splice
from engine.state import StateError
from engine.validate import validate_study


def _validate(args: argparse.Namespace) -> int:
    report = validate_study(args.config, root=args.root)
    for warning in report.warnings:
        print(f"WARNING  {warning}")
    if report.errors:
        for error in report.errors:
            print(f"ERROR  {error}")
        return 1
    assert report.config_hash is not None
    print(f"OK  {report.study_id}  hash {report.config_hash[:12]}")
    return 0


def _schema(_: argparse.Namespace) -> int:
    print(json.dumps(config_json_schema(), indent=2, sort_keys=True))
    return 0


def _config_reference(args: argparse.Namespace) -> int:
    page = Path(args.out)
    text = render_reference()
    if args.check:
        if not page.exists() or page.read_text(encoding="utf-8") != text:
            print(
                f"ERROR  {page} is stale: run `uv run python -m cli config-reference` "
                "and commit the result"
            )
            return 1
        print(f"OK  {page} is current")
        return 0
    page.write_text(text, encoding="utf-8")
    print(f"OK  config reference -> {page}")
    return 0


def _design_tables(args: argparse.Namespace) -> int:
    page = Path(args.page)
    current = page.read_text(encoding="utf-8")
    text = splice(current, render_tables())
    if args.check:
        if current != text:
            print(
                f"ERROR  the balance tables in {page} are stale: run "
                "`uv run python -m cli design-tables` and commit the result"
            )
            return 1
        print(f"OK  the balance tables in {page} are current")
        return 0
    page.write_text(text, encoding="utf-8")
    print(f"OK  balance tables -> {page}")
    return 0


def _run_quietly(argv: list[str]) -> tuple[int, str]:
    """Run one command in this process and return its exit code and printed text."""
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        code = main(argv)
    return code, buffer.getvalue()


def _simulation_example(args: argparse.Namespace) -> int:
    page, figure = Path(args.page), Path(args.diagram)
    block, diagram = render_example(".", _run_quietly)
    current = page.read_text(encoding="utf-8")
    text = splice_example(current, block)
    figure_text = diagram_json(diagram)
    if args.check:
        stale = current != text or not figure.exists() or figure.read_text() != figure_text
        if stale:
            print(
                f"ERROR  the worked example in {page} or {figure} is stale: run "
                "`uv run python -m cli simulation-example` and commit the result"
            )
            return 1
        print(f"OK  the worked example in {page} and {figure} is current")
        return 0
    page.write_text(text, encoding="utf-8")
    figure.write_text(figure_text, encoding="utf-8")
    print(f"OK  worked example -> {page}, {figure}")
    return 0


def _baseline(values: list[str] | None, default: float) -> float | dict[str, float]:
    """`--baseline 0.7` for every task type, or `--baseline truth_chain=0.7` (repeatable)."""
    if not values:
        return default
    if all("=" not in v for v in values):
        if len(values) > 1:
            raise ValueError("give one --baseline number, or task=number for each task type")
        return float(values[0])
    out: dict[str, float] = {}
    for v in values:
        task, _, number = v.partition("=")
        if not task or not number:
            raise ValueError(f"--baseline must be a number or task=number, got {v!r}")
        out[task] = float(number)
    return out


def _arm_effects(values: list[str] | None) -> dict[str, float] | None:
    """Parse repeated `--arm-effect name=pp` options into a mapping."""
    if not values:
        return None
    out: dict[str, float] = {}
    for v in values:
        name, _, number = v.partition("=")
        try:
            out[name] = float(number)
        except ValueError:
            raise ValueError(f"--arm-effect must be arm=number, got {v!r}") from None
    return out


def _simulate(args: argparse.Namespace) -> int:
    try:
        params = SimParams(
            n=args.n,
            seed=args.seed,
            baseline=_baseline(args.baseline, 0.6),
            aid_effect_pp=args.aid_effect_pp,
            arm_effects_pp=_arm_effects(args.arm_effect),
            person_sd_pp=args.person_sd_pp,
            aid_effect_sd_pp=args.aid_effect_sd_pp,
            difficulty_slope_pp=args.difficulty_slope_pp,
            inattentive=args.inattentive,
            too_fast=args.too_fast,
            quitting=args.quitting,
            undeclared_bot=args.undeclared_bot,
        )
        simulation = simulate_file(args.config, params, root=args.root or ".")
    except (ValueError, ConfigError, StateError) as exc:
        print(f"ERROR  {exc}")
        return 1
    frame = sessions_to_frame(simulation.records)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)  # a missing output folder is created
    frame.to_csv(out, index=False)
    params_path = out.with_suffix(".params.json")
    params_path.write_text(params_json(simulation) + "\n", encoding="utf-8")
    sessions = len(simulation.records)
    print(f"OK  {sessions} simulated sessions, {len(frame)} scored responses -> {out}")
    print(f"    parameters -> {params_path}")
    return 0


def _analyze(args: argparse.Namespace) -> int:
    try:
        frame = pd.read_csv(args.data)
        results = run_analysis(frame, n_boot=args.n_boot, seed=args.seed)
    except (OSError, ValueError, KeyError) as exc:
        print(f"ERROR  {exc}")
        return 1
    if results.empty:
        print("ERROR  the data has no scored responses")
        return 1
    print(results.to_string(index=False, float_format=lambda x: f"{x:.1f}"))
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        results.to_csv(args.out, index=False)
        print(f"results -> {args.out}")
    if args.config:
        config, _ = load_config(Path(args.config))
        if config.arms is not None:
            arm_results = analyze_arms(frame, config.arms, n_boot=args.n_boot, seed=args.seed)
            print(
                "\nPlanned arm comparisons (first arm minus second; the CI is unadjusted; "
                "significance uses p_holm, which is Holm-adjusted across all planned "
                "comparisons, per participant type)"
            )
            print(
                arm_results.drop(columns=["arm_a", "arm_b", "true_contrast_pp"]).to_string(
                    index=False, float_format=lambda x: f"{x:.3f}"
                )
            )
            if args.out:
                arm_path = Path(args.out).with_suffix(".arms.csv")
                arm_results.to_csv(arm_path, index=False)
                print(f"arm comparisons -> {arm_path}")
    if args.secondary:
        second = secondary_analysis(frame)
        if has_arms(frame):
            print(
                "\nNote: this study has aid arms. The model below treats all aid arms together "
                "as 'aided' (pooled); it is not arm-aware and is not the planned comparison "
                "(see the arm comparisons above, with --config)."
            )
        print(
            "\nSecondary: logistic regression, correct ~ aided + task type, SEs clustered "
            "by participant (odds ratio > 1 favours the aid)"
        )
        print(second.to_string(index=False, float_format=lambda x: f"{x:.3f}"))
    return 0


def _write_power_params(args: argparse.Namespace, config, grid, params) -> None:
    """The params file beside a curve written with --out: what the curve file does not say."""
    assumptions = PowerAssumptions(
        effect_pp=args.effect_pp,
        arm_effects_pp=_arm_effects(args.arm_effect),
        baseline=params.baseline,
        person_sd_pp=params.person_sd_pp,
        inattentive=params.inattentive,
        too_fast=params.too_fast,
        quitting=params.quitting,
        undeclared_bot=params.undeclared_bot,
        difficulty_slope_pp=params.difficulty_slope_pp,
        aid_effect_sd_pp=params.aid_effect_sd_pp,
        reps=args.reps,
        n_boot=args.n_boot,
        seed=args.seed,
        target=args.target,
        ns=tuple(sorted(set(grid))),
        out=args.out,
    )
    command = shlex.join(["uv", "run", "python", "-m", "cli", *args.argv])
    path = write_params(
        Path(args.out).with_suffix(".params.json"), config, assumptions, command, [args.seed]
    )
    print(f"assumptions -> {path}")


def _arms_power(args: argparse.Namespace, config, grid, params) -> int:
    effects = _arm_effects(args.arm_effect)
    if effects is None:
        raise ValueError(
            "this study has aid arms: give each arm's true effect with --arm-effect name=pp"
        )
    result = arms_power_curve(
        config,
        root=args.root or ".",
        arm_effects_pp=effects,
        grid=grid,
        reps=args.reps,
        n_boot=args.n_boot,
        seed=args.seed,
        target=args.target,
        params=params,
    )
    print(
        f"Power for {config.study_id} ({config.design.type} design with aid arms), true effects "
        f"{effects} pp (no_aid 0), {args.reps} runs per n, {args.n_boot} bootstrap resamples, "
        "Holm correction over all planned comparisons"
    )
    print(
        f"Smallest declared contrast: {result.contrast} ({result.contrast_pp:+g} pp). Power for it:"
    )
    print(result.curve.to_string(index=False, float_format=lambda x: f"{x:.3f}"))
    print("Power for every planned comparison:")
    print(
        result.by_contrast.pivot(index="n", columns="contrast", values="power").to_string(
            float_format=lambda x: f"{x:.3f}"
        )
    )
    if result.n_for_power is None:
        print(f"No n on the grid reaches {args.target:.0%} power; try a larger grid.")
    else:
        print(f"Smallest n with at least {args.target:.0%} power: {result.n_for_power}")
    if args.out:
        result.curve.to_csv(args.out, index=False)
        print(f"curve -> {args.out}")
        by = Path(args.out).with_suffix(".by_contrast.csv")
        result.by_contrast.to_csv(by, index=False)
        print(f"every comparison -> {by}")
        _write_power_params(args, config, grid, params)
    return 0


def _power(args: argparse.Namespace) -> int:
    try:
        config, _ = load_config(Path(args.config))
        grid = (
            [int(v) for v in args.ns.split(",")] if args.ns else default_grid(args.n_max, args.step)
        )
        params = SimParams(
            baseline=_baseline(args.baseline, 0.6),
            person_sd_pp=args.person_sd_pp,
            inattentive=args.inattentive,
            too_fast=args.too_fast,
            quitting=args.quitting,
            undeclared_bot=args.undeclared_bot,
            aid_effect_sd_pp=args.aid_effect_sd_pp,
            difficulty_slope_pp=args.difficulty_slope_pp,
        )
        if config.arms is not None:
            return _arms_power(args, config, grid, params)
        result = power_curve(
            config,
            root=args.root or ".",
            effect_pp=args.effect_pp,
            grid=grid,
            reps=args.reps,
            n_boot=args.n_boot,
            seed=args.seed,
            target=args.target,
            params=params,
        )
    except (ValueError, ConfigError, StateError, OSError) as exc:
        print(f"ERROR  {exc}")
        return 1
    print(
        f"Power for {config.study_id} ({config.design.type} design), true effect "
        f"{args.effect_pp:+g} pp, {args.reps} runs per n, {args.n_boot} bootstrap resamples"
    )
    print(result.curve.to_string(index=False, float_format=lambda x: f"{x:.3f}"))
    if result.n_for_power is None:
        print(f"No n on the grid reaches {args.target:.0%} power; try a larger --n-max.")
    else:
        print(f"Smallest n with at least {args.target:.0%} power: {result.n_for_power}")
    if args.out:
        result.curve.to_csv(args.out, index=False)
        print(f"curve -> {args.out}")
        _write_power_params(args, config, grid, params)
    return 0


def _bots(args: argparse.Namespace) -> int:
    # Imported here: it pulls in the web app, which `validate` and `schema` do not need.
    from agents.harness import BOT_KINDS, make_app, run_batch, session_reports
    from engine.config import load_config

    if args.n < 1:
        print("ERROR  --n must be at least 1")
        return 1
    root = Path(args.root or ".")
    try:
        config, _ = load_config(root / args.config)
        counts = {
            kind: args.n // len(BOT_KINDS) + (i < args.n % len(BOT_KINDS))
            for i, kind in enumerate(BOT_KINDS)
        }
        with tempfile.TemporaryDirectory() as folder:
            api = make_app(
                f"sqlite:///{folder}/bots.db",
                configs=[args.config],
                study_root=root,
                unlimited_starts=True,
            )
            runs = run_batch(api, config.study_id, counts, seed=args.seed)
            reports = session_reports(api, config.study_id)
    except (ValueError, ConfigError, StateError, RuntimeError) as exc:
        print(f"ERROR  {exc}")
        return 1
    by_id = {r.participant_id: r for r in reports}
    print(
        f"{config.study_id}: {len(runs)} scripted bots through the API (a private SQLite database)"
    )
    print(f"{'bot':<12}{'label':<12}{'status':<13}{'excluded':<10}flags")
    for run in runs:
        report = by_id[run.participant_id]
        flags = ", ".join(report.flags) or "none"
        print(
            f"{run.kind:<12}{report.participant_type:<12}{report.status:<13}"
            f"{'yes' if report.excluded else 'no':<10}{flags}"
        )
    return 0


def _demo_dataset(args: argparse.Namespace) -> int:
    from agents.harness import DemoDatasetError, build_demo_dataset

    try:
        summary = build_demo_dataset(
            args.database_url,
            configs=args.config or ("config/strategy_demo.yaml", "config/hints_demo.yaml"),
            study_root=args.root or ".",
            seed=args.seed,
            n_simulated=args.n_simulated,
            bots_per_kind=args.bots_per_kind,
        )
    except (DemoDatasetError, ValueError, ConfigError, StateError) as exc:
        print(f"ERROR  {exc}")
        return 1
    for study_id, counts in summary.items():
        print(f"OK  {study_id}: " + ", ".join(f"{n} {t}" for t, n in sorted(counts.items())))
    return 0


def _completion_codes(args: argparse.Namespace) -> int:
    """List each session's completion code, to check a code a participant submitted."""
    import csv

    from sqlalchemy import select
    from sqlalchemy.orm import Session

    from api import repository as repo
    from api.completion import session_code
    from api.db import make_engine
    from api.models import StudySession
    from api.settings import Settings

    try:
        settings = Settings(database_url=args.database_url) if args.database_url else Settings()
    except ValueError as exc:  # no DATABASE_URL, or a bad COMPLETION_SECRET
        print(f"ERROR  {exc}")
        return 1
    secret = settings.completion_secret.get_secret_value() if settings.completion_secret else ""
    engine = make_engine(settings.database_url)
    query = (
        select(StudySession)
        .where(StudySession.study_id == args.study)
        .order_by(StudySession.created_at)
        .execution_options(yield_per=200)  # stream: never all sessions in memory at once
    )
    with Session(engine) as db:
        if not secret:
            # Before any output: is this a live study? (one pass, nothing kept). A session that
            # cannot be converted is skipped and counted; it cannot tell us the mode.
            skipped = 0
            live = False
            for row in db.scalars(query):
                try:
                    live = live or repo.session_state(row).config.mode == "live"
                except (repo.LegacySessionError, ValueError):
                    skipped += 1
            if skipped:
                print(
                    f"WARNING  {skipped} session(s) in an older stored format were skipped "
                    "when checking whether this study is live",
                    file=sys.stderr,
                )
            if live:
                # A live copy cannot start without the secret, so a missing one here is a
                # mistake: codes worked out without it would be wrong. Refuse.
                print(
                    "ERROR  this study is live and COMPLETION_SECRET is not set here: set the "
                    "same secret the API uses, or the codes would be wrong"
                )
                return 1
            print(
                "WARNING  COMPLETION_SECRET is not set here: codes are only right for a copy "
                "that also had no secret",
                file=sys.stderr,
            )
        writer = csv.writer(sys.stdout, lineterminator="\n")
        writer.writerow(["participant_id", "experiment_id", "participant_type", "status", "code"])
        count = 0
        for row in db.scalars(query):
            if args.complete_only and row.status != "complete":
                continue
            code = ""
            if row.status == "complete":
                # Only a complete session needs its stored state (for the code's settings); if
                # it cannot be read the code cannot be worked out, so stop rather than skip.
                try:
                    config = repo.session_state(row).config.participants.completion
                except (repo.LegacySessionError, ValueError):
                    print(
                        f"ERROR  the completed session {row.participant_id!r} is in an older "
                        "stored format: its code cannot be worked out",
                        file=sys.stderr,
                    )
                    return 1
                code = session_code(row, config, secret)
            writer.writerow(
                [row.participant_id, row.experiment_id, row.participant_type, row.status, code]
            )
            count += 1
    if count == 0:
        print(f"WARNING  no sessions found for study {args.study!r}", file=sys.stderr)
    return 0


def _cleanup_demo(args: argparse.Namespace) -> int:
    import os
    from datetime import UTC, datetime

    from api.cleanup import DEMO_RETENTION, cleanup_demo_data
    from api.db import make_engine

    url = args.database_url or os.environ.get("DATABASE_URL")
    if not url:
        print("ERROR  give --database-url or set DATABASE_URL")
        return 1
    from sqlalchemy.engine import make_url

    print(f"Database: {make_url(url).render_as_string(hide_password=True)}")
    if not args.dry_run and not args.yes:
        print("ERROR  this deletes data: add --yes to confirm, or --dry-run to only count")
        return 1
    engine = make_engine(url)
    try:
        result = cleanup_demo_data(engine, now=datetime.now(UTC), dry_run=args.dry_run)
    finally:
        engine.dispose()
    verb = "would delete" if result.dry_run else "deleted"
    hours = int(DEMO_RETENTION.total_seconds() // 3600)
    print(
        f"OK  {verb} {result.sessions} demo sessions older than {hours} hours "
        f"({result.responses} responses, {result.events} events)"
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m cli", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    validate = sub.add_parser("validate", help="check a study config and its files")
    validate.add_argument("config", help="path to the study YAML file")
    validate.add_argument(
        "--root",
        default=None,
        help="directory that paths inside the config are relative to (default: current directory)",
    )
    validate.set_defaults(func=_validate)
    schema = sub.add_parser("schema", help="print the JSON Schema of the config")
    schema.set_defaults(func=_schema)

    sim = sub.add_parser(
        "simulate",
        help="simulate participants through the real engine and write a response table",
        description="Simulated participants start real sessions and answer them step by step, "
        "so scoring, quality flags and exclusions are the engine's own. All are labelled "
        "'simulated'. Writes a CSV (one row per scored response) and PATH.params.json.",
    )
    sim.add_argument("config", help="path to the study YAML file")
    sim.add_argument("--out", default="simulated.csv", help="CSV to write (default simulated.csv)")
    sim.add_argument("--root", default=None, help="directory the config's paths are relative to")
    sim.add_argument("--n", type=int, default=120, help="number of participants (default 120)")
    sim.add_argument("--seed", type=int, default=1, help="seed for everything (default 1)")
    sim.add_argument(
        "--baseline",
        action="append",
        help="unaided accuracy 0 to 1: one number, or task=number (repeatable); default 0.6",
    )
    sim.add_argument(
        "--aid-effect-pp", type=float, default=10.0, help="true aid effect, percentage points"
    )
    sim.add_argument(
        "--person-sd-pp", type=float, default=8.0, help="between-person SD of accuracy (pp)"
    )
    sim.add_argument(
        "--aid-effect-sd-pp", type=float, default=0.0, help="between-person SD of the aid effect"
    )
    sim.add_argument(
        "--difficulty-slope-pp",
        type=float,
        default=3.0,
        help="accuracy lost per unit of item difficulty above the task average (pp)",
    )
    sim.add_argument(
        "--arm-effect",
        action="append",
        metavar="ARM=PP",
        help="studies with aid arms: the true effect of one aid arm in pp (repeat per arm; "
        "an arm left out gets --aid-effect-pp)",
    )
    sim.add_argument("--inattentive", type=float, default=0.0, help="share inattentive (0 to 1)")
    sim.add_argument("--too-fast", type=float, default=0.0, help="share too fast (0 to 1)")
    sim.add_argument("--quitting", type=float, default=0.0, help="share who quit (0 to 1)")
    sim.add_argument(
        "--undeclared-bot", type=float, default=0.0, help="share of undeclared bots (0 to 1)"
    )
    sim.set_defaults(func=_simulate)

    ana = sub.add_parser(
        "analyze",
        help="run the planned analysis on a response table",
        description="Primary analysis for the study's design (within: mean per-person "
        "difference; between: difference in proportions), with a 95% percentile bootstrap CI "
        "resampling participants, without and with the study's exclusions, separately for each "
        "participant type. Effects are percentage points. Simulated data also report the "
        "effect they were generated with.",
    )
    ana.add_argument("data", help="CSV written by `simulate` (or a real export in that format)")
    ana.add_argument("--n-boot", type=int, default=2000, help="bootstrap resamples (default 2000)")
    ana.add_argument(
        "--config",
        default=None,
        help="the study YAML file: when it has aid arms, also run the planned arm comparisons",
    )
    ana.add_argument("--seed", type=int, default=0, help="seed for the bootstrap (default 0)")
    ana.add_argument("--out", default=None, help="also write the results to this CSV")
    ana.add_argument(
        "--secondary",
        action="store_true",
        help="also print the secondary analysis: a logit of each response being correct on the "
        "aid, with task type as a covariate and participant-clustered errors (odds ratios)",
    )
    ana.set_defaults(func=_analyze)

    pw = sub.add_parser(
        "power",
        help="simulation-based power curve and the smallest n for 80%% power",
        description="Simulates the configured design through the real engine many times for "
        "each n, runs the planned primary analysis, and reports the share of runs whose 95% "
        "bootstrap CI excludes 0 in the direction of the true effect (for an effect of 0, on "
        "either side: the false-positive rate). Seeded and repeatable. The defaults are quick "
        "(40 runs: one standard error of a power estimate is up to about 8 pp, so a 95% band "
        "is about +-16 pp); for a number to plan with "
        "try --reps 500, which takes minutes. Fewer bootstrap resamples than the default "
        "1000 (the default for the power curve) inflate the false-positive rate.",
    )
    pw.add_argument("config", help="path to the study YAML file")
    pw.add_argument("--root", default=None, help="directory the config's paths are relative to")
    pw.add_argument("--effect-pp", type=float, default=10.0, help="true effect, pp (default 10)")
    pw.add_argument("--n-max", type=int, default=120, help="largest n (default 120)")
    pw.add_argument("--step", type=int, default=20, help="n grid step (default 20)")
    pw.add_argument("--ns", default=None, help="explicit comma-separated n values (overrides)")
    pw.add_argument("--reps", type=int, default=40, help="simulated studies per n (default 40)")
    pw.add_argument("--n-boot", type=int, default=1000, help="bootstrap resamples (default 1000)")
    pw.add_argument("--seed", type=int, default=1, help="seed (default 1)")
    pw.add_argument("--target", type=float, default=0.8, help="target power (default 0.8)")
    pw.add_argument(
        "--baseline", action="append", help="unaided accuracy 0 to 1, or task=number (repeatable)"
    )
    pw.add_argument(
        "--arm-effect",
        action="append",
        metavar="ARM=PP",
        help="studies with aid arms: the true effect of one aid arm in pp (repeat per arm)",
    )
    pw.add_argument("--person-sd-pp", type=float, default=8.0, help="person SD of accuracy (pp)")
    pw.add_argument("--inattentive", type=float, default=0.0, help="share inattentive")
    pw.add_argument("--too-fast", type=float, default=0.0, help="share too fast")
    pw.add_argument("--quitting", type=float, default=0.0, help="share who quit")
    pw.add_argument("--undeclared-bot", type=float, default=0.0, help="share of undeclared bots")
    pw.add_argument(
        "--aid-effect-sd-pp", type=float, default=0.0, help="between-person SD of the aid effect"
    )
    pw.add_argument(
        "--difficulty-slope-pp",
        type=float,
        default=3.0,
        help="accuracy lost per unit of item difficulty above the task average (pp)",
    )
    pw.add_argument("--out", default=None, help="also write the curve to this CSV")
    pw.set_defaults(func=_power)

    bots = sub.add_parser(
        "bots",
        help="run scripted bots through the API on a private SQLite database",
        description="Starts the real API on a throwaway SQLite database and runs scripted bots "
        "(attentive, inattentive, too fast, quitter: declared, through the agent route; "
        "undeclared: through the participant route) round-robin, then prints each bot's label, "
        "status and the quality flags the server raised. Nothing is sent anywhere; no real "
        "database is touched.",
    )
    bots.add_argument("config", help="path to the study YAML file")
    bots.add_argument("--n", type=int, default=20, help="number of bots in total (default 20)")
    bots.add_argument("--seed", type=int, default=1, help="seed (default 1)")
    bots.add_argument("--root", default=None, help="directory the config's paths are relative to")
    bots.set_defaults(func=_bots)

    demo = sub.add_parser(
        "demo-dataset",
        help="build the shared demo dataset into a new SQLite file (simulated people, bot runs)",
        description="Writes simulated participants and scripted-bot runs for each demo study "
        "into an empty SQLite database, for the demo copy. Refuses any other kind of database, "
        "a database that already holds sessions, and live studies. See docs/deploy.md.",
    )
    demo.add_argument("--database-url", required=True, help="sqlite:///path/to/new.db")
    demo.add_argument(
        "--config", action="append", help="study YAML (repeatable; default: both demos)"
    )
    demo.add_argument("--root", default=None, help="directory the config's paths are relative to")
    demo.add_argument("--seed", type=int, default=1, help="seed (default 1)")
    demo.add_argument("--n-simulated", type=int, default=60, help="simulated people per study")
    demo.add_argument("--bots-per-kind", type=int, default=3, help="bots of each kind per study")
    demo.set_defaults(func=_demo_dataset)

    codes = sub.add_parser(
        "completion-codes",
        help="list each session's completion code (to check a submitted code)",
        description="Prints CSV: participant id, experiment id, participant type, status and "
        "completion code for every session of a study (the code only for complete sessions). "
        "Reads the database in DATABASE_URL (or --database-url) and COMPLETION_SECRET from the "
        "environment or .env, the same as the API: with a different secret the codes differ. "
        "Read-only. See docs/deploy.md.",
    )
    codes.add_argument("--study", required=True, help="the study id")
    codes.add_argument("--database-url", default=None, help="default: DATABASE_URL")
    codes.add_argument(
        "--complete-only", action="store_true", help="leave out sessions that did not complete"
    )
    codes.set_defaults(func=_completion_codes)

    cleanup = sub.add_parser(
        "cleanup-demo",
        help="delete demo-visitor sessions older than 24 hours (never live data)",
        description="Deletes sessions labelled human_demo, in demo-mode studies, older than 24 "
        "hours, with their responses and events. Never touches live studies or the shared demo "
        "dataset. The API does this itself at startup and every few minutes; this command is "
        "for running it by hand. See docs/data_governance.md.",
    )
    cleanup.add_argument(
        "--database-url", default=None, help="default: the DATABASE_URL environment variable"
    )
    cleanup.add_argument("--dry-run", action="store_true", help="only count what would be deleted")
    cleanup.add_argument("--yes", action="store_true", help="confirm the deletion")
    cleanup.set_defaults(func=_cleanup_demo)
    ref = sub.add_parser(
        "config-reference",
        help="write the config reference page for the docs site (or --check it is current)",
    )
    ref.add_argument("--out", default=PAGE_PATH, help=f"page to write (default: {PAGE_PATH})")
    ref.add_argument(
        "--check", action="store_true", help="write nothing; fail if the page is out of date"
    )
    ref.set_defaults(func=_config_reference)
    tables = sub.add_parser(
        "design-tables",
        help="write the balance tables of the demo configs into the designs page (or --check)",
    )
    tables.add_argument(
        "--page",
        default=DESIGNS_PAGE_PATH,
        help=f"page holding the marker comments (default: {DESIGNS_PAGE_PATH})",
    )
    tables.add_argument(
        "--check", action="store_true", help="write nothing; fail if the tables are out of date"
    )
    tables.set_defaults(func=_design_tables)
    example = sub.add_parser(
        "simulation-example",
        help="write the worked example into the simulation docs page and figure (or --check)",
    )
    example.add_argument("--page", default=SIMULATION_PAGE_PATH, help="page with the markers")
    example.add_argument("--diagram", default=DIAGRAM_PATH, help="JSON for the figure")
    example.add_argument(
        "--check", action="store_true", help="write nothing; fail if the example is out of date"
    )
    example.set_defaults(func=_simulation_example)
    add_llm_parsers(sub)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    args.argv = list(sys.argv[1:] if argv is None else argv)  # for the params file's command
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
