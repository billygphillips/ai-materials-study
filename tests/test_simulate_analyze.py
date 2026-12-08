"""Simulated participants, the planned analysis, and parameter recovery.

Recovery rate and tolerance (stated here so a change is a visible decision):
the 95% bootstrap CI (300 resamples, to stay fast) must contain the true effect (10 pp) in at
least 85% of 100 seeded runs per design (60 runs when 20% of participants are bad and the
exclusions are applied), and the mean estimate must be within 2 pp of the truth (3 pp with bad
participants). Observed: 93 to 95% of runs with clean participants, 91 to 95% with bad ones
after exclusions. A correct 95% interval covers about 93 to 95% of runs (a little under 95%
with few resamples and small samples); 85% leaves room for chance in 100 runs but
fails on a real bug such as a sign error or a CI that is far too narrow. The runs are seeded,
so the test is deterministic: it passes or fails the same way every time.
"""

import copy
import functools
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

import engine.examples
import engine.materials
import engine.yaml_io
from analysis.analyze import (
    FRAME_COLUMNS,
    SessionRecord,
    analyze,
    bootstrap_between,
    bootstrap_within,
    sessions_to_frame,
)
from analysis.simulate import PROFILES, SimParams, simulate
from cli.__main__ import main as cli_main
from engine.config import load_config

ROOT = Path(__file__).resolve().parent.parent
TRUE_EFFECT = 10.0
MIX = {"inattentive": 0.05, "too_fast": 0.05, "quitting": 0.05, "undeclared_bot": 0.05}


@pytest.fixture(scope="module", autouse=True)
def cached_yaml():
    """Parse each YAML text once. Every simulated session re-reads the same material files,
    and the pure-Python YAML parser is most of the run time. Only speed changes: a copy is
    returned each time, so no session can alter another's data."""
    original = engine.yaml_io.parse_yaml
    cached = functools.lru_cache(maxsize=None)(original)

    def fast(text):
        return copy.deepcopy(cached(text))

    mp = pytest.MonkeyPatch()
    mp.setattr(engine.materials, "parse_yaml", fast)
    mp.setattr(engine.examples, "parse_yaml", fast)
    yield
    mp.undo()


def config_of(name):
    return load_config(ROOT / "config" / f"{name}.yaml")[0]


def frame_of(name, n, seed=1, **kwargs):
    sim = simulate(config_of(name), SimParams(n=n, seed=seed, **kwargs), root=ROOT)
    return sim, sessions_to_frame(sim.records)


# ---------------------------------------------------------------- simulator


@pytest.mark.parametrize("name", ["strategy_demo", "hints_demo"])
def test_simulated_sessions_are_real_labelled_and_deterministic(name):
    sim, frame = frame_of(name, 24, seed=5, **MIX)
    assert list(frame.columns) == FRAME_COLUMNS
    assert set(frame["participant_type"]) == {"simulated"}
    assert set(frame["profile"]) <= set(PROFILES)
    # Real engine states: a config hash, frozen items and scored responses.
    assert {r.state.config_hash for r in sim.records} == {sim.config_hash}
    assert frame["correct"].isin([True, False]).all()
    assert frame["task_type"].notna().all()  # no attention or practice rows
    # Same parameters and seed, same data. Another seed, other data.
    _, again = frame_of(name, 24, seed=5, **MIX)
    pd.testing.assert_frame_equal(frame, again)
    _, other = frame_of(name, 24, seed=6, **MIX)
    assert not frame.equals(other)


def test_changing_n_keeps_the_first_participants():
    _, small = frame_of("hints_demo", 6, seed=3)
    _, large = frame_of("hints_demo", 12, seed=3)
    first = large[large["participant_id"].isin(small["participant_id"].unique())]
    pd.testing.assert_frame_equal(small.reset_index(drop=True), first.reset_index(drop=True))


def test_cells_are_cycled_so_the_design_is_balanced():
    sim, frame = frame_of("hints_demo", 20)
    per_condition = frame.groupby("participant_id")["aided"].first().value_counts()
    assert per_condition.to_dict() == {True: 10, False: 10}


def test_bad_profiles_are_caught_by_the_engines_exclusions():
    for name in ("strategy_demo", "hints_demo"):
        _, frame = frame_of(name, 200, seed=11, **MIX)
        who = frame.groupby("participant_id").agg(
            profile=("profile", "first"),
            excluded=("excluded", "first"),
            status=("status", "first"),
            reasons=("exclusion_reasons", "first"),
        )
        normal = who[who["profile"] == "normal"]
        assert not normal["excluded"].any()
        for profile in ("quitting", "undeclared_bot", "too_fast"):
            assert who[who["profile"] == profile]["excluded"].all(), (name, profile)
        quitters = who[who["profile"] == "quitting"]
        assert (quitters["status"] == "in_progress").all()
        assert quitters["reasons"].str.contains("incomplete_session").all()
        bots = who[who["profile"] == "undeclared_bot"]
        assert bots["reasons"].str.contains("bot_flag_score_at_least").all()
        inattentive = who[who["profile"] == "inattentive"]
        # Usually, not always: an inattentive person can pass the attention item by chance.
        assert inattentive["excluded"].mean() > 0.5


def test_params_are_validated():
    with pytest.raises(ValueError, match="exceed 1"):
        SimParams(inattentive=0.6, too_fast=0.6)
    with pytest.raises(ValueError, match="between 0 and 1"):
        SimParams(baseline=1.4)
    with pytest.raises(ValueError):
        SimParams(n=0)
    with pytest.raises(ValueError):
        SimParams(n=10**6)


def test_baseline_per_task_type_is_used():
    low = {"truth_chain": 0.3, "swap_tracking": 0.3, "order_deduction": 0.3}
    _, frame = frame_of("strategy_demo", 60, seed=2, baseline=low, aid_effect_pp=0.0)
    assert frame["correct"].mean() < 0.45


# ---------------------------------------------------------------- bootstrap and analysis


def test_bootstrap_within_small_worked_example():
    diffs = np.array([0.0, 10.0, 20.0])
    est, low, high = bootstrap_within(diffs, np.random.default_rng(0), 2000)
    assert est == pytest.approx(10.0)
    # Resampled means of three values from {0, 10, 20} can only lie between 0 and 20.
    assert 0 <= low <= est <= high <= 20


def test_bootstrap_between_estimate_and_order():
    aided = (np.array([8.0, 6.0, 7.0, 9.0]), np.full(4, 10.0))
    unaided = (np.array([5.0, 4.0, 6.0, 5.0]), np.full(4, 10.0))
    est, low, high = bootstrap_between(aided, unaided, np.random.default_rng(0), 1000)
    assert est == pytest.approx(0.25)
    assert low < est < high
    one = (np.array([5.0]), np.array([10.0]))
    est, low, high = bootstrap_between(one, one, np.random.default_rng(0), 10)
    assert np.isnan(low) and np.isnan(high)


@pytest.mark.parametrize("name,design", [("strategy_demo", "within"), ("hints_demo", "between")])
def test_analysis_reports_estimate_ci_and_n_with_and_without_exclusions(name, design):
    _, frame = frame_of(name, 80, seed=4, **MIX)
    result = analyze(frame, n_boot=200, seed=1)
    assert list(result["exclusions"]) == ["without", "with"]
    assert set(result["design"]) == {design}
    without, with_ = result.iloc[0], result.iloc[1]
    assert without["n_excluded"] == 0 and with_["n_excluded"] > 0
    assert with_["n"] < without["n"]
    for row in (without, with_):
        assert row["ci_low_pp"] <= row["estimate_pp"] <= row["ci_high_pp"]
        assert row["true_effect_pp"] == TRUE_EFFECT
    # Same data and seed give the same result.
    pd.testing.assert_frame_equal(result, analyze(frame, n_boot=200, seed=1))


def test_results_are_split_by_participant_type_never_pooled():
    _, frame = frame_of("hints_demo", 40, seed=8)
    bots = frame.copy()
    bots["participant_type"] = "bot"
    bots["participant_id"] = "b-" + bots["participant_id"]
    bots["correct"] = False  # a type whose answers differ must not leak into the other
    result = analyze(pd.concat([frame, bots]), n_boot=100)
    assert set(result["participant_type"]) == {"bot", "simulated"}
    assert len(result) == 4
    by_type = result[result["exclusions"] == "without"].set_index("participant_type")
    assert by_type.loc["bot", "estimate_pp"] == 0.0
    assert by_type.loc["simulated", "n"] == 40
    alone = analyze(frame, n_boot=100)
    assert by_type.loc["simulated", "estimate_pp"] == alone.iloc[0]["estimate_pp"]


def test_mixed_designs_and_empty_data_are_handled():
    _, within = frame_of("strategy_demo", 6)
    _, between = frame_of("hints_demo", 6)
    with pytest.raises(ValueError, match="mixes designs"):
        analyze(pd.concat([within, between]))
    assert analyze(within.iloc[0:0]).empty


def test_note_warns_about_small_groups_and_missing_ci():
    _, frame = frame_of("hints_demo", 8)
    result = analyze(frame, n_boot=50)
    assert result["note"].str.contains("fewer than 10").all()
    _, tiny = frame_of("hints_demo", 2)
    assert analyze(tiny, n_boot=50)["note"].str.contains("too few").all()
    _, enough = frame_of("hints_demo", 40)
    assert (analyze(enough, n_boot=50)["note"] == "").all()


def test_real_style_records_need_no_simulator_fields():
    sim, _ = frame_of("hints_demo", 4)
    record = sim.records[0]
    plain = SessionRecord(record.participant_id, "human_demo", record.state)
    frame = sessions_to_frame([plain])
    assert set(frame["participant_type"]) == {"human_demo"}
    assert frame["true_effect_pp"].isna().all()


# ---------------------------------------------------------------- parameter recovery


def coverage(name, runs, n, true_effect=TRUE_EFFECT, **kwargs):
    """Per exclusion setting: share of runs whose CI holds the true effect, the mean estimate
    and the mean CI width divided by 3.92 times the spread (SD) of the estimates across runs.
    For a well-calibrated 95% interval that last ratio is about 1; a CI that is far too wide
    still covers the truth, so only this ratio catches it."""
    config = config_of(name)
    keys = ("without", "with")
    hits = dict.fromkeys(keys, 0)
    estimates = {k: [] for k in keys}
    widths = {k: [] for k in keys}
    for i in range(runs):
        params = SimParams(n=n, seed=1000 + i, aid_effect_pp=true_effect, **kwargs)
        frame = sessions_to_frame(simulate(config, params, root=ROOT).records)
        for _, row in analyze(frame, n_boot=300, seed=i).iterrows():
            k = row["exclusions"]
            hits[k] += row["ci_low_pp"] <= true_effect <= row["ci_high_pp"]
            estimates[k].append(row["estimate_pp"])
            widths[k].append(row["ci_high_pp"] - row["ci_low_pp"])
    rate = {k: hits[k] / runs for k in keys}
    mean = {k: float(np.mean(estimates[k])) for k in keys}
    width_ratio = {
        k: float(np.mean(widths[k]) / (3.92 * np.std(estimates[k], ddof=1))) for k in keys
    }
    return rate, mean, width_ratio


@pytest.mark.parametrize("name,n", [("hints_demo", 80), ("strategy_demo", 40)])
def test_parameter_recovery_clean_participants(name, n):
    rate, mean, ratio = coverage(name, runs=100, n=n)
    assert rate["without"] >= 0.85 and rate["with"] >= 0.85, rate
    assert abs(mean["without"] - TRUE_EFFECT) < 2.0, mean
    assert 0.8 < ratio["without"] < 1.25, ratio  # not far too wide or too narrow


def test_parameter_recovery_of_a_zero_effect():
    rate, mean, ratio = coverage(
        "hints_demo", runs=100, n=80, true_effect=0.0
    )  # 100 runs: small false-failure risk
    assert rate["without"] >= 0.85, rate
    assert abs(mean["without"]) < 2.0, mean
    assert 0.8 < ratio["without"] < 1.25, ratio


@pytest.mark.parametrize("name,n", [("hints_demo", 100), ("strategy_demo", 60)])
def test_parameter_recovery_with_bad_participants_after_exclusions(name, n):
    rate, mean, _ = coverage(name, runs=60, n=n, **MIX)
    # Exclusions remove most bad participants, so the planned analysis still recovers the
    # effect; without them the estimate is pulled toward zero or noisy, so only the
    # exclusion-applied result is held to the recovery rate here.
    assert rate["with"] >= 0.85, rate
    assert abs(mean["with"] - TRUE_EFFECT) < 3.0, mean


# ---------------------------------------------------------------- command line


def test_cli_simulate_then_analyze(tmp_path, capsys):
    out = tmp_path / "sim.csv"
    code = cli_main(
        ["simulate", str(ROOT / "config/hints_demo.yaml"), "--n", "30", "--seed", "2",
         "--root", str(ROOT), "--undeclared-bot", "0.1", "--out", str(out)]
    )  # fmt: skip
    assert code == 0
    params = json.loads((tmp_path / "sim.params.json").read_text())
    assert params["participant_type"] == "simulated" and params["params"]["n"] == 30
    frame = pd.read_csv(out)
    assert set(frame["participant_type"]) == {"simulated"}
    results = tmp_path / "results.csv"
    capsys.readouterr()
    code = cli_main(["analyze", str(out), "--n-boot", "100", "--out", str(results)])
    assert code == 0
    printed = capsys.readouterr().out
    assert "estimate_pp" in printed and "simulated" in printed
    assert list(pd.read_csv(results)["exclusions"]) == ["without", "with"]


def test_cli_reports_errors_without_a_traceback(tmp_path, capsys):
    config = str(ROOT / "config/hints_demo.yaml")
    assert cli_main(["simulate", config, "--root", str(ROOT), "--inattentive", "2"]) == 1
    assert cli_main(["simulate", config, "--baseline", "a=0.5=2", "--root", str(ROOT)]) == 1
    assert cli_main(["analyze", str(tmp_path / "missing.csv")]) == 1
    assert "ERROR" in capsys.readouterr().out


def test_simulate_creates_a_missing_output_folder(tmp_path):
    config = str(ROOT / "config" / "strategy_demo.yaml")
    out = tmp_path / "does" / "not" / "exist" / "sim.csv"
    assert cli_main(["simulate", config, "--root", str(ROOT), "--n", "5", "--out", str(out)]) == 0
    assert out.exists() and out.with_suffix(".params.json").exists()
    results = tmp_path / "more" / "results.csv"
    assert cli_main(["analyze", str(out), "--n-boot", "50", "--out", str(results)]) == 0
    assert results.exists()
