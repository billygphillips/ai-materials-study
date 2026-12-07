"""Power curve and the secondary (clustered logistic) analysis.

Tolerances, stated so a change is a visible decision. Runs are seeded, so each test passes or
fails the same way every time.

* Power curve (strategy_demo, within): with 30 runs per n the curve may dip by at most 0.25
  between successive n (Monte Carlo noise: SE is up to 0.09 per point); the last point must
  be above the first. For a large effect (40 pp) the smallest n for 80% power must exist and
  be at most 40.
* False positives at an effect of 0: n=40, 200 runs, 1000 resamples, seed 5; the number of runs
  whose CI excludes 0 on either side must be between 2 and 19 (rate 0.01 to 0.095; nominal 0.05,
  observed 10). Chance of a false failure for a correct analysis: 0.3% at a true rate of 5%,
  1.8% at 6%, 3.7% at 6.5%. A rate of 15% (for example, resampling responses rather than
  participants) passes with probability about 1.5%; a rate near 0 (a within design analysed as
  two groups) almost never passes. The run is seeded, so these are the chances that a later,
  harmless change trips it.
* Logistic model: simulated 10 pp effect, 120 participants of hints_demo: the aided
  coefficient is positive; clustered SEs differ from naive ones.
"""

import copy
import functools
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

import engine.examples
import engine.materials
import engine.yaml_io
from analysis.analyze import sessions_to_frame
from analysis.power import default_grid, power_curve
from analysis.secondary import SECONDARY_COLUMNS, fit_logistic, secondary_analysis
from analysis.simulate import SimParams, simulate
from cli.__main__ import main as cli_main
from engine.config import load_config

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module", autouse=True)
def cached_yaml():
    """Speed only: parse each material file once (see tests/test_simulate_analyze.py)."""
    cached = functools.lru_cache(maxsize=None)(engine.yaml_io.parse_yaml)
    mp = pytest.MonkeyPatch()
    mp.setattr(engine.materials, "parse_yaml", lambda t: copy.deepcopy(cached(t)))
    mp.setattr(engine.examples, "parse_yaml", lambda t: copy.deepcopy(cached(t)))
    yield
    mp.undo()


def config_of(name):
    return load_config(ROOT / "config" / f"{name}.yaml")[0]


def curve(effect, grid, reps, seed=3, name="strategy_demo"):
    return power_curve(
        config_of(name), root=ROOT, effect_pp=effect, grid=grid, reps=reps, n_boot=100, seed=seed
    )


def test_power_curve_is_deterministic_and_roughly_monotonic():
    grid = [10, 30, 60]
    a, b = curve(10, grid, 30), curve(10, grid, 30)
    assert a.curve.equals(b.curve)
    power = a.curve["power"].to_numpy()
    assert (np.diff(power) >= -0.25).all()
    assert power[-1] > power[0]
    assert list(a.curve.columns) == ["n", "power", "mc_se", "reps", "detections"]


def test_large_effect_needs_a_small_n():
    result = curve(40, [10, 20, 40], 30)
    assert result.n_for_power is not None and result.n_for_power <= 40
    assert result.curve["power"].iloc[-1] >= 0.8


def test_no_n_reaches_target_gives_none():
    assert curve(0, [10], 10).n_for_power is None


def test_false_positive_rate_at_zero_effect_is_near_alpha():
    result = power_curve(
        config_of("strategy_demo"),
        root=ROOT,
        effect_pp=0,
        grid=[40],
        reps=200,
        n_boot=1000,
        seed=5,
    )
    assert 2 <= result.curve["detections"].iloc[0] <= 19


def test_power_options_are_validated():
    config = config_of("strategy_demo")
    for kwargs in ({"grid": [2]}, {"grid": [10], "reps": 0}, {"grid": [10], "target": 1.5}):
        with pytest.raises(ValueError):
            power_curve(config, root=ROOT, effect_pp=10, **kwargs)
    assert default_grid(60, 20) == [20, 40, 60]


def test_between_design_is_analysed_by_its_own_rule():
    result = curve(40, [20, 40], 10, name="hints_demo")
    assert result.curve["power"].iloc[-1] >= 0.5


def frame_of(name, n, seed=1, **kwargs):
    config = config_of(name)
    sim = simulate(config, SimParams(n=n, seed=seed, **kwargs), root=ROOT)
    return sessions_to_frame(sim.records)


def test_logistic_recovers_sign_and_uses_clustered_errors():
    frame = frame_of("hints_demo", 120, seed=4, aid_effect_pp=20.0)
    numbers, note = fit_logistic(frame)
    assert numbers is not None
    assert numbers["log_odds"] > 0 and numbers["odds_ratio"] > 1
    assert numbers["ci_low_or"] < numbers["odds_ratio"] < numbers["ci_high_or"]
    # clustered SE differs from the naive one that treats every response as independent
    import statsmodels.formula.api as smf

    work = frame.assign(correct=frame["correct"].astype(int), aided=frame["aided"].astype(int))
    naive = smf.logit("correct ~ aided + C(task_type)", data=work).fit(disp=0)
    assert numbers["se_clustered"] != pytest.approx(float(naive.bse["aided"]), rel=1e-3)
    negative = fit_logistic(frame_of("hints_demo", 120, seed=4, aid_effect_pp=-20.0))[0]
    assert negative is not None and negative["log_odds"] < 0


def test_secondary_is_split_by_type_and_exclusion_setting():
    frame = frame_of("strategy_demo", 60, seed=2)
    other = frame.assign(participant_type="other", participant_id="x" + frame["participant_id"])
    out = secondary_analysis(pd.concat([frame, other]))
    assert list(out.columns) == SECONDARY_COLUMNS
    assert set(out["participant_type"]) == {"simulated", "other"}
    assert list(out["exclusions"]) == ["without", "with"] * 2
    assert (out["n_participants"] == 60).all()


def test_tiny_samples_and_degenerate_data_give_a_note_not_a_crash():
    frame = frame_of("strategy_demo", 5)
    out = secondary_analysis(frame)
    assert out["odds_ratio"].isna().all() and out["note"].str.contains("not fitted").all()
    assert secondary_analysis(frame.iloc[0:0]).empty
    big = frame_of("strategy_demo", 30, seed=3)
    assert "same outcome" in fit_logistic(big.assign(correct=True))[1]
    assert "one condition" in fit_logistic(big.assign(aided=True))[1]
    # perfect separation: aided always right, unaided always wrong
    sep = big.assign(correct=big["aided"])
    numbers, note = fit_logistic(sep)
    assert numbers is None and note
    numbers, note = fit_logistic(frame_of("strategy_demo", 12, seed=3))
    assert numbers is not None
    assert "may be too small" in note


def test_only_fit_warnings_become_notes(monkeypatch):
    import statsmodels.formula.api as smf
    from statsmodels.tools.sm_exceptions import ConvergenceWarning

    frame = frame_of("strategy_demo", 30, seed=3)
    real = smf.logit

    def noisy(category):
        def logit(*args, **kwargs):
            warnings.warn("library notice", category, stacklevel=2)
            return real(*args, **kwargs)

        return logit

    monkeypatch.setattr(smf, "logit", noisy(DeprecationWarning))
    with pytest.warns(DeprecationWarning, match="library notice"):
        numbers, _ = fit_logistic(frame)
    assert numbers is not None  # a deprecation notice neither crashes nor blocks the fit
    monkeypatch.setattr(smf, "logit", noisy(ConvergenceWarning))
    numbers, note = fit_logistic(frame)
    assert numbers is None and "ConvergenceWarning" in note


def test_cli_power_and_analyze_secondary(tmp_path, capsys):
    sim_csv = tmp_path / "s.csv"
    cfg = str(ROOT / "config" / "strategy_demo.yaml")
    assert cli_main(["simulate", cfg, "--n", "40", "--out", str(sim_csv), "--root", str(ROOT)]) == 0
    assert cli_main(["analyze", str(sim_csv), "--n-boot", "50", "--secondary"]) == 0
    assert "odds_ratio" in capsys.readouterr().out
    out = tmp_path / "p.csv"
    args = ["power", cfg, "--root", str(ROOT), "--ns", "10,20", "--reps", "4", "--n-boot", "50"]
    assert cli_main([*args, "--out", str(out)]) == 0
    text = capsys.readouterr().out
    assert "power" in text and out.exists()
    assert cli_main(["power", cfg, "--root", str(ROOT), "--ns", "2"]) == 1
    assert "ERROR" in capsys.readouterr().out
