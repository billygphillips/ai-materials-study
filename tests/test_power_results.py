"""The stored power curves match the commands in their configs (#115). Cheap: nothing is rerun.

For every config with a `Reproduce:` command (the `cli power` line in its comments) this checks
the params file beside the curve, and the curve files, against what that command would use.
What the test cannot do is re-derive the numbers: a curve edited by hand with consistent
detections and runs would pass. The command rerun is the proof; this catches drift."""

import json
import math
from pathlib import Path

import pandas as pd
import pytest

from analysis.arms import smallest_declared_contrast
from analysis.power_plan import (
    POWER_DIR,
    build_params,
    power_notes,
    read_curve,
    read_params,
    seeds_in_notes,
)
from engine.config import NO_AID, load_config
from tests.session_builders import ROOT

CONFIGS = sorted(
    p for p in (ROOT / "config").glob("*.yaml") if power_notes(p.read_text()).command is not None
)


def test_the_three_demo_studies_have_a_reproduce_command():
    assert {p.stem for p in CONFIGS} >= {"strategy_demo", "hints_demo", "arms_demo"}


@pytest.mark.parametrize("path", CONFIGS, ids=lambda p: p.stem)
def test_params_and_curve_files_match_the_reproduce_command(path: Path):
    config, _ = load_config(path)
    notes = power_notes(path.read_text())
    a = notes.assumptions
    assert a is not None, "the Reproduce command must be readable by the cli power parser"
    seeds = seeds_in_notes(notes, a.seed)
    params = read_params(ROOT, config.study_id)
    assert params is not None, f"analysis/power_results/{config.study_id}_power.params.json"

    # The params file is what the command (and its comment) would use.
    csv_path = f"{POWER_DIR}/{config.study_id}_power.csv"
    expected = build_params(config, a, notes.command, seeds)
    expected["out"] = a.out or csv_path
    assert params == json.loads(json.dumps(expected))
    assert params["out"] == csv_path  # --out, when the command has one, names the stored curve
    assert a.out in (None, csv_path)
    assert params["runs_total"] == a.reps * len(seeds)
    if len(seeds) > 1:  # the comment states the arithmetic in one parseable form
        comment = " ".join(notes.lines)
        assert f"{a.reps} runs each, {params['runs_total']} in all" in comment

    # The curve file is what the params say.
    found = read_curve(ROOT, config.study_id)
    assert found is not None
    curve, by_contrast = found
    assert list(curve["n"]) == params["ns"]
    assert set(curve["reps"]) == {params["runs_total"]}
    assert (curve["detections"] / curve["reps"]).tolist() == pytest.approx(list(curve["power"]))
    expected_se = [
        math.sqrt(p * (1 - p) / r) for p, r in zip(curve["power"], curve["reps"], strict=True)
    ]
    assert list(curve["mc_se"]) == pytest.approx(expected_se)
    assert config.analysis.planned_n in params["ns"], "the planned n must be on the curve's grid"

    if config.arms is None:
        assert by_contrast is None and params["contrasts"] == []
        assert params["effect_pp"] == a.effect_pp
        return

    # Aid arms: the comparisons, their true differences and the smallest declared one.
    assert by_contrast is not None
    planned = [f"{x} vs {y}" for _, x, y in config.arms.planned_contrasts()]
    assert sorted(by_contrast["contrast"].unique()) == sorted(planned)
    assert [c["name"] for c in params["contrasts"]] == planned
    assert params["holm_family"] == planned
    truth = {**a.arm_effects_pp, NO_AID: 0.0}
    for _, x, y in config.arms.planned_contrasts():
        rows = by_contrast[by_contrast["contrast"] == f"{x} vs {y}"]
        assert set(rows["true_pp"]) == {truth[x] - truth[y]}
        assert list(rows["n"]) == params["ns"]
    first, second, _ = smallest_declared_contrast(config.arms, a.arm_effects_pp)
    smallest = f"{first} vs {second}"
    assert params["smallest_declared_contrast"] == smallest
    main = by_contrast[by_contrast["contrast"] == smallest].sort_values("n")
    assert list(main["power"]) == pytest.approx(list(curve["power"]))


def test_cli_power_writes_the_params_file_beside_its_curve(tmp_path: Path):
    from cli.__main__ import main

    out = tmp_path / "x_power.csv"
    argv = [
        "power",
        "config/hints_demo.yaml",
        "--effect-pp",
        "10",
        "--ns",
        "20,24",
        "--reps",
        "1",
        "--n-boot",
        "100",
        "--out",
        str(out),
    ]
    assert main(argv) == 0
    written = json.loads(out.with_suffix(".params.json").read_text())
    config, _ = load_config(ROOT / "config/hints_demo.yaml")
    assert written["ns"] == [20, 24] and written["seeds"] == [1] and written["runs_total"] == 1
    assert written["effect_pp"] == 10.0 and written["n_boot"] == 100
    assert written["command"].endswith(f"--out {out}")
    assert len(pd.read_csv(out)) == 2 and config.study_id == written["study_id"]


def test_power_command_exposes_the_slope_and_the_aid_effect_sd():
    from analysis.power_plan import parse_power_command
    from cli.__main__ import build_parser

    command = (
        "uv run python -m cli power config/x.yaml --difficulty-slope-pp 5 --aid-effect-sd-pp 4"
    )
    assumed = parse_power_command(command)
    assert (assumed.difficulty_slope_pp, assumed.aid_effect_sd_pp) == (5.0, 4.0)
    args = build_parser().parse_args(command.split()[5:])
    assert (args.difficulty_slope_pp, args.aid_effect_sd_pp) == (5.0, 4.0)
    # A command without them (every stored Reproduce line) means the simulator's defaults.
    plain = parse_power_command("uv run python -m cli power config/x.yaml --effect-pp 10")
    assert (plain.difficulty_slope_pp, plain.aid_effect_sd_pp) == (3.0, 0.0)
