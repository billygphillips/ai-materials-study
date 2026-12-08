"""The dashboard's Power section (#115): the stored curve, its assumptions, the small run."""

from pathlib import Path

import pandas as pd
import pytest

from analysis.power_plan import parse_power_command, power_notes, read_curve, wilson
from api import routes_dashboard, routes_power
from engine.config import load_config
from tests.session_builders import ROOT
from tests.test_api_participant import Api, build_api, check_no_answer_keys
from tests.test_api_studies import HEADER, TOKEN, live_api


@pytest.fixture
def api(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Api:
    return build_api(tmp_path, monkeypatch, GIT_COMMIT="abc123")


@pytest.fixture
def arms_api(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Api:
    return build_api(tmp_path, monkeypatch, study_configs="config/arms_demo.yaml")


def get(api: Api, study: str) -> dict:
    response = api.client.get(f"/api/studies/{study}/power")
    assert response.status_code == 200, response.text
    check_no_answer_keys(response.json())
    return response.json()


# The stored curve ------------------------------------------------------------------------


def test_a_within_study_returns_its_stored_curve_with_the_planned_n_and_intervals(api: Api):
    body = get(api, "strategy_demo")
    config, _ = load_config(ROOT / "config/strategy_demo.yaml")
    assert body["source"] == "precomputed" and body["planned_n"] == config.analysis.planned_n
    assert body["curve_file"] == "analysis/power_results/strategy_demo_power.csv"
    (series,) = body["series"]
    stored = pd.read_csv(ROOT / "analysis/power_results/strategy_demo_power.csv")
    assert [p["n"] for p in series["points"]] == list(stored["n"])
    for point, row in zip(series["points"], stored.itertuples(), strict=True):
        assert point["power"] == pytest.approx(row.power)
        assert (point["detections"], point["reps"]) == (row.detections, row.reps)
        assert (point["ci_low"], point["ci_high"]) == pytest.approx(
            wilson(row.detections, row.reps)
        )
        assert point["ci_low"] < point["power"] < point["ci_high"]
    assert series["at_planned"]["n"] == 160 and series["n_for_target"] == 160
    assert series["smallest"] is False and series["kind"] == "single"


def test_assumptions_come_from_the_command_in_the_config(api: Api):
    body = get(api, "hints_demo")
    a = body["assumptions"]
    assert (a["effect_pp"], a["baseline"], a["person_sd_pp"]) == (10.0, "0.6", 8.0)
    assert (a["inattentive"], a["too_fast"], a["quitting"], a["undeclared_bot"]) == (
        0.05,
        0.03,
        0.05,
        0.02,
    )
    assert (a["reps"], a["runs_per_seed"], a["seeds"], a["n_boot"]) == (500, 500, [1], 1000)
    assert body["command"].startswith("uv run python -m cli power config/hints_demo.yaml")
    assert body["reproduce"][0].startswith("Reproduce:")
    assert "detection" not in body["rule"] and "95% bootstrap interval" in body["rule"]
    assert body["on_demand"]["max_n"] == routes_power.POWER_MAX_N


def test_an_arm_study_shows_every_comparison_and_marks_the_smallest_declared(arms_api: Api):
    body = get(arms_api, "arms_demo")
    by_name = {s["name"]: s for s in body["series"]}
    assert set(by_name) == {
        "ai_strategy vs generic_tip",
        "ai_strategy vs no_aid",
        "generic_tip vs no_aid",
    }
    assert [s["name"] for s in body["series"] if s["smallest"]] == ["ai_strategy vs generic_tip"]
    assert by_name["ai_strategy vs generic_tip"]["kind"] == "declared"
    assert by_name["generic_tip vs no_aid"]["kind"] == "arm_vs_no_aid"
    assert by_name["ai_strategy vs generic_tip"]["true_pp"] == 8.0
    smallest = by_name["ai_strategy vs generic_tip"]
    assert smallest["at_planned"]["n"] == 252 and smallest["n_for_target"] == 252
    assert by_name["generic_tip vs no_aid"]["n_for_target"] is None  # not sized for it
    assert body["series"][0]["smallest"]  # the one to size for comes first
    assert body["assumptions"]["arm_effects_pp"] == {"ai_strategy": 12.0, "generic_tip": 4.0}
    assert body["assumptions"]["effect_pp"] is None and body["assumptions"]["reps"] == 2400
    assert body["assumptions"]["seeds"] == [1, 2, 3, 4]
    assert body["assumptions"]["runs_per_seed"] == 600
    assert "Holm" in body["rule"]
    # The main curve file is the smallest declared contrast's.
    main = pd.read_csv(ROOT / "analysis/power_results/arms_demo_power.csv")
    assert [p["power"] for p in smallest["points"]] == pytest.approx(list(main["power"]))


def test_a_study_without_a_stored_curve_says_so_and_offers_the_check(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    api = live_api(tmp_path, monkeypatch, TOKEN)  # a copy of the repo without analysis/
    body = api.client.get("/api/studies/strategy_demo/power", headers=HEADER).json()
    assert body["source"] == "none" and body["series"] == [] and body["assumptions"] is None
    assert body["command"] is None and body["planned_n"] == 160
    assert body["on_demand"]["default_ns"] == [60, 100, 130, 160]


def test_unknown_study_is_404(api: Api):
    assert api.client.get("/api/studies/nope/power").status_code == 404
    assert api.client.post("/api/studies/nope/power", json={}).status_code == 404


def test_wilson_interval_is_sane_at_the_edges():
    low, high = wilson(0, 10)
    assert low == 0.0 and 0.2 < high < 0.4
    low, high = wilson(10, 10)
    assert high == 1.0 and 0.6 < low < 0.8
    low, high = wilson(400, 500)
    assert low < 0.8 < high and high - low < 0.08


def test_the_command_is_read_back_with_the_clis_defaults():
    a = parse_power_command(
        "uv run python -m cli power config/x.yaml --effect-pp 6 --baseline 0.7 --reps 100"
    )
    assert (a.effect_pp, a.baseline, a.reps, a.n_boot, a.seed, a.person_sd_pp) == (
        6.0,
        0.7,
        100,
        1000,
        1,
        8.0,
    )
    per_task = parse_power_command("python -m cli power c.yaml --baseline a=0.5 --baseline b=0.7")
    assert per_task.baseline == {"a": 0.5, "b": 0.7}
    assert parse_power_command("not a command") is None
    assert parse_power_command("cli power c.yaml --effect-pp oops") is None
    assert power_notes("study_id: x\n# nothing here\n").command is None


def test_a_missing_or_broken_curve_file_counts_as_none(tmp_path: Path):
    assert read_curve(tmp_path, "x") is None
    folder = tmp_path / "analysis/power_results"
    folder.mkdir(parents=True)
    (folder / "x_power.csv").write_text("a,b\n1,2\n")
    assert read_curve(tmp_path, "x") is None


# The small run ---------------------------------------------------------------------------

TINY = {"effect_pp": 10, "ns": [20, 30], "reps": 2, "seed": 3}


def post(api: Api, study: str, body: dict, **kwargs):
    return api.client.post(f"/api/studies/{study}/power", json=body, **kwargs)


def test_a_small_run_returns_a_curve_with_its_assumptions_and_is_repeatable(api: Api):
    first = post(api, "hints_demo", TINY)
    assert first.status_code == 200, first.text
    body = first.json()
    assert body["source"] == "on_demand" and body["command"] is None
    (series,) = body["series"]
    assert [p["n"] for p in series["points"]] == [20, 30]
    assert all(
        p["reps"] == 2 and p["ci_low"] <= p["power"] <= p["ci_high"] for p in series["points"]
    )
    a = body["assumptions"]
    assert (a["effect_pp"], a["reps"], a["seeds"], a["n_boot"]) == (10.0, 2, [3], 1000)
    assert (a["inattentive"], a["undeclared_bot"]) == (0.05, 0.02)
    assert post(api, "hints_demo", TINY).json() == body  # seeded


def test_a_small_run_for_an_arm_study_needs_each_arms_effect(arms_api: Api):
    api = arms_api
    missing = post(api, "arms_demo", TINY)
    assert missing.status_code == 422
    arms = {"effect_pp": 0, "arm_effects_pp": {"ai_strategy": 12, "generic_tip": 4}}
    ok = post(api, "arms_demo", {**TINY, **arms, "ns": [27, 36], "reps": 1})
    assert ok.status_code == 200, ok.text
    series = ok.json()["series"]
    assert len(series) == 3 and series[0]["smallest"] and series[0]["kind"] == "declared"
    partial = {"arm_effects_pp": {"ai_strategy": 12}, "ns": [27], "reps": 1}
    assert post(api, "arms_demo", partial).status_code == 422


@pytest.mark.parametrize(
    "body",
    [
        {"ns": [20, 30, 40, 50, 60]},  # too many points
        {"ns": [10]},  # below the smallest n
        {"ns": [routes_power.POWER_MAX_N + 1]},
        {"reps": routes_power.POWER_MAX_REPS + 1},
        {"reps": 0},
        {"effect_pp": 31},
        {"seed": -1},
        {"n_boot": 50},  # not a field: the resamples are fixed
        {"arm_effects_pp": {"a": 99}},
    ],
)
def test_the_bounds_are_checked_before_any_work(api: Api, body: dict):
    response = post(api, "hints_demo", body)
    assert response.status_code == 422


def test_a_second_run_while_one_is_running_gets_503(api: Api):
    assert routes_dashboard._run_lock.acquire(blocking=False)
    try:
        response = post(api, "hints_demo", TINY)
    finally:
        routes_dashboard._run_lock.release()
    assert response.status_code == 503 and response.headers["Retry-After"]
    assert response.json() == {"detail": routes_dashboard.BUSY}
    assert post(api, "hints_demo", TINY).status_code == 200  # the lock was released


def test_runs_are_limited_per_address_apart_from_simulations(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    api = build_api(tmp_path, monkeypatch, power_runs_per_hour=1)
    assert post(api, "hints_demo", TINY).status_code == 200
    second = post(api, "hints_demo", TINY)
    assert second.status_code == 429 and second.json() == {"detail": routes_dashboard.TOO_MANY}
    # A refused request is not counted, the stored curve is not limited, and a simulation
    # run has its own allowance.
    assert api.client.get("/api/studies/hints_demo/power").status_code == 200
    sim = api.client.post(
        "/api/studies/hints_demo/simulation", json={"n": 20, "seed": 1, "bootstrap": 100}
    )
    assert sim.status_code == 200


def test_live_copy_needs_the_researcher_token(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    api = live_api(tmp_path, monkeypatch, TOKEN)
    for method, kwargs in (("get", {}), ("post", {"json": TINY})):
        path = "/api/studies/strategy_demo/power"
        none = getattr(api.client, method)(path, **kwargs)
        wrong = getattr(api.client, method)(
            path, headers={"X-Researcher-Token": "x" * 20}, **kwargs
        )
        assert none.status_code == wrong.status_code == 401
        assert getattr(api.client, method)(path, headers=HEADER, **kwargs).status_code == 200
    assert api.client.get("/api/studies/nope/power").status_code == 401  # token first
    assert api.client.get("/api/studies/nope/power", headers=HEADER).status_code == 404


def test_a_stored_curve_with_a_comparison_the_config_no_longer_plans_is_a_clear_409(
    arms_api: Api, monkeypatch: pytest.MonkeyPatch
):
    curve, by_contrast = read_curve(ROOT, "arms_demo")
    stale = by_contrast.assign(contrast=by_contrast["contrast"] + " (old)")
    monkeypatch.setattr(routes_power, "read_curve", lambda root, study_id: (curve, stale))
    response = arms_api.client.get("/api/studies/arms_demo/power")
    assert response.status_code == 409
    assert "no longer plans" in response.json()["detail"] and "(old)" in response.json()["detail"]
