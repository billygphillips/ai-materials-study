"""The study dashboard routes (#94): design, simulation on demand, bounds, token, no leaks."""

import math
from pathlib import Path

import pytest

from analysis.analyze import accuracy_by_condition, analyze, sessions_to_frame
from analysis.power import cached_yaml
from analysis.simulate import SimParams, simulate
from api import routes_dashboard
from engine.config import load_config
from engine.design import balance_report, build_cells
from tests.session_builders import ROOT
from tests.test_api_participant import Api, build_api, check_no_answer_keys
from tests.test_api_studies import HEADER, TOKEN, live_api


@pytest.fixture
def api(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Api:
    return build_api(tmp_path, monkeypatch, GIT_COMMIT="abc123")


SMALL = {"n": 40, "seed": 7, "bootstrap": 200}


# Design ---------------------------------------------------------------------------------


def test_design_lists_the_cells_and_the_engines_balance_report(api: Api) -> None:
    response = api.client.get("/api/studies/strategy_demo/design")
    assert response.status_code == 200
    body = response.json()
    config, _ = load_config(ROOT / "config/strategy_demo.yaml")
    cells = build_cells(config)
    assert body["design"] == "within" and body["mode"] == "demo"
    assert [c["id"] for c in body["cells"]] == [c.id for c in cells]
    assert len(body["cells"]) == 18
    first = body["cells"][0]
    assert first["task_order"] == list(cells[0].task_order)
    assert first["aided"] == list(cells[0].aided)
    assert sorted(first["aided"] + first["unaided"]) == sorted(config.design.task_types)
    assert body["balance"] == balance_report(cells).model_dump(mode="json")
    assert [c["label"] for c in body["conditions"]] == ["AI-written strategy", "No aid"]
    assert body["rules"]["planned_n"] == config.analysis.planned_n
    check_no_answer_keys(body)


def test_design_of_a_between_study_names_the_condition_of_each_cell(api: Api) -> None:
    body = api.client.get("/api/studies/hints_demo/design").json()
    assert body["design"] == "between"
    assert {c["condition"] for c in body["cells"]} == {"hint", "no_hint"}
    assert body["balance"]["per_condition"] == {"hint": 1, "no_hint": 1}


def test_unknown_study_is_404(api: Api) -> None:
    assert api.client.get("/api/studies/nope/design").status_code == 404
    assert api.client.post("/api/studies/nope/simulation", json={}).status_code == 404


# Simulation -----------------------------------------------------------------------------


def test_simulation_matches_the_analysis_for_the_same_seed(api: Api) -> None:
    response = api.client.post("/api/studies/strategy_demo/simulation", json=SMALL)
    assert response.status_code == 200, response.text
    body = response.json()
    config, _ = load_config(ROOT / "config/strategy_demo.yaml")
    params = SimParams(n=40, seed=7, aid_effect_pp=10.0, undeclared_bot=0.04)
    with cached_yaml():
        frame = sessions_to_frame(simulate(config, params, root=ROOT).records)
    expected = analyze(frame, n_boot=200, seed=7)
    assert [(e["exclusions"], e["n"], e["n_excluded"]) for e in body["estimates"]] == [
        (r.exclusions, r.n, r.n_excluded) for r in expected.itertuples()
    ]
    for got, want in zip(body["estimates"], expected.itertuples(), strict=True):
        assert got["estimate_pp"] == pytest.approx(want.estimate_pp)
        assert got["ci_low_pp"] == pytest.approx(want.ci_low_pp)
        assert got["ci_high_pp"] == pytest.approx(want.ci_high_pp)
    acc = accuracy_by_condition(frame, n_boot=200, seed=7)
    assert len(body["accuracy"]) == len(acc) == 6  # 3 task types x aided or not
    by_key = {(a["task_type"], a["aided"]): a for a in body["accuracy"]}
    for row in acc.itertuples():
        assert by_key[(row.task_type, row.aided)]["accuracy_pp"] == pytest.approx(row.accuracy_pp)
    assert body["true_effect_pp"] == 10.0
    assert {a["condition"] for a in body["accuracy"]} == {"AI-written strategy", "No aid"}


def test_same_seed_same_numbers_and_another_seed_differs(api: Api) -> None:
    def run(**extra: object) -> dict:
        return api.client.post("/api/studies/hints_demo/simulation", json={**SMALL, **extra}).json()

    assert run() == run()
    assert run(seed=8)["estimates"] != run()["estimates"]


def test_the_interval_of_a_seeded_run_contains_the_true_effect(api: Api) -> None:
    for study in ("strategy_demo", "hints_demo"):
        body = api.client.post(
            f"/api/studies/{study}/simulation", json={"n": 200, "seed": 42, "bootstrap": 500}
        ).json()
        for row in body["estimates"]:
            assert row["ci_low_pp"] <= body["true_effect_pp"] <= row["ci_high_pp"], (study, row)
        assert {r["exclusions"] for r in body["estimates"]} == {"with", "without"}
        assert {r["participant_type"] for r in body["estimates"]} == {"simulated"}


def test_exclusions_remove_problem_participants(api: Api) -> None:
    body = api.client.post(
        "/api/studies/strategy_demo/simulation",
        json={**SMALL, "n": 60, "undeclared_bot": 0.3},
    ).json()
    without, with_ = body["estimates"]
    assert without["exclusions"] == "without" and without["n_excluded"] == 0
    assert with_["n_excluded"] > 0 and with_["n"] < without["n"]


def test_provenance_names_what_produced_the_numbers(api: Api) -> None:
    body = api.client.post("/api/studies/strategy_demo/simulation", json=SMALL).json()
    p = body["provenance"]
    config, _ = load_config(ROOT / "config/strategy_demo.yaml")
    assert p["data"] == "demo" and p["participant_type"] == "simulated"
    assert (p["n"], p["seed"], p["study_id"], p["version"]) == (40, 7, "strategy_demo", "0.1.0")
    assert p["aid_source"] == "ai" and p["git_commit"] == "abc123"
    assert len(p["config_hash"]) == 64 and p["engine_version"]
    assert body["params"]["bootstrap"] == 200
    assert not any(isinstance(v, float) and math.isnan(v) for v in p.values())
    assert config.version == p["version"]


def test_no_answer_keys_or_items_in_the_simulation_response(api: Api) -> None:
    for study in ("strategy_demo", "hints_demo"):
        response = api.client.post(f"/api/studies/{study}/simulation", json=SMALL)
        check_no_answer_keys(response.json())
        assert '"options"' not in response.text and '"prompt"' not in response.text
        assert "responses" not in response.json() and "sessions" not in response.json()


def test_a_small_run_stores_nothing(api: Api) -> None:
    from sqlalchemy import func, select

    from api.models import StudySession

    api.client.post("/api/studies/strategy_demo/simulation", json=SMALL)
    with api.db() as db:
        assert db.scalar(select(func.count()).select_from(StudySession)) == 0


# Bounds ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "bad",
    [
        {"n": routes_dashboard.MAX_N + 1},
        {"n": 1},
        {"bootstrap": routes_dashboard.MAX_BOOTSTRAP + 1},
        {"bootstrap": 10},
        {"seed": -1},
        {"seed": 2**31},
        {"aid_effect_pp": 31},
        {"undeclared_bot": 0.6},
        {"undeclared_bot": 0.5, "inattentive": 0.5, "too_fast": 0.1},
        {"baseline": 0.1},  # unknown field
        {"n": "many"},
    ],
)
def test_out_of_bounds_requests_are_refused_before_any_work(api: Api, bad: dict) -> None:
    response = api.client.post("/api/studies/strategy_demo/simulation", json=bad)
    assert response.status_code == 422
    assert set(response.json()) == {"detail"}


def test_the_largest_allowed_run_is_accepted(api: Api) -> None:
    response = api.client.post(
        "/api/studies/hints_demo/simulation",
        json={"n": routes_dashboard.MAX_N, "bootstrap": routes_dashboard.MAX_BOOTSTRAP},
    )
    assert response.status_code == 200
    assert response.json()["provenance"]["n"] == routes_dashboard.MAX_N


def test_runs_are_limited_per_address(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    api = build_api(tmp_path, monkeypatch, simulations_per_hour=2)
    url = "/api/studies/strategy_demo/simulation"
    quick = {"n": 4, "bootstrap": 100}
    assert api.client.post(url, json=quick).status_code == 200
    assert api.client.post(url, json=quick).status_code == 200
    third = api.client.post(url, json=quick)
    assert third.status_code == 429 and third.json() == {"detail": routes_dashboard.TOO_MANY}
    # A refused request is not counted, and the design route is not limited.
    assert api.client.get("/api/studies/strategy_demo/design").status_code == 200


def test_a_second_run_while_one_is_running_gets_503(api: Api) -> None:
    assert routes_dashboard._run_lock.acquire(blocking=False)
    try:
        response = api.client.post("/api/studies/strategy_demo/simulation", json=SMALL)
    finally:
        routes_dashboard._run_lock.release()
    assert response.status_code == 503 and response.headers["Retry-After"]
    assert response.json() == {"detail": routes_dashboard.BUSY}
    assert api.client.post("/api/studies/strategy_demo/simulation", json=SMALL).status_code == 200


def test_a_busy_refusal_does_not_use_the_per_address_allowance(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    api = build_api(tmp_path, monkeypatch, simulations_per_hour=1)
    url = "/api/studies/strategy_demo/simulation"
    assert routes_dashboard._run_lock.acquire(blocking=False)
    try:
        for _ in range(3):  # more refusals than the allowance of one
            assert api.client.post(url, json=SMALL).status_code == 503
    finally:
        routes_dashboard._run_lock.release()
    assert api.client.post(url, json=SMALL).status_code == 200  # the one allowed run is intact
    assert api.client.post(url, json=SMALL).status_code == 429


def test_the_run_lock_is_held_while_the_results_are_analysed(
    api: Api, monkeypatch: pytest.MonkeyPatch
) -> None:
    held: list[bool] = []
    real = routes_dashboard.analyze

    def watching(*args, **kwargs):
        held.append(routes_dashboard._run_lock.locked())
        return real(*args, **kwargs)

    monkeypatch.setattr(routes_dashboard, "analyze", watching)
    assert api.client.post("/api/studies/strategy_demo/simulation", json=SMALL).status_code == 200
    assert held == [True]
    assert not routes_dashboard._run_lock.locked()


# Live mode -----------------------------------------------------------------------------


def test_live_copy_needs_the_researcher_token(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    api = live_api(tmp_path, monkeypatch, TOKEN)
    paths = [
        ("get", "/api/studies/strategy_demo/design"),
        ("post", "/api/studies/strategy_demo/simulation"),
    ]
    for method, path in paths:
        kwargs = {"json": SMALL} if method == "post" else {}
        none = getattr(api.client, method)(path, **kwargs)
        wrong = getattr(api.client, method)(
            path, headers={"X-Researcher-Token": "x" * 20}, **kwargs
        )
        assert none.status_code == wrong.status_code == 401
        assert none.headers["WWW-Authenticate"] == "X-Researcher-Token"
        good = getattr(api.client, method)(path, headers=HEADER, **kwargs)
        assert good.status_code == 200, good.text
        check_no_answer_keys(good.json())
    # The token is checked first: an unknown study id gives 401, not 404, without it.
    assert api.client.get("/api/studies/nope/design").status_code == 401
    assert api.client.get("/api/studies/nope/design", headers=HEADER).status_code == 404
    body = api.client.post("/api/studies/strategy_demo/simulation", json=SMALL, headers=HEADER)
    assert body.json()["provenance"]["data"] == "simulated"  # never labelled as study data
    assert (
        api.client.get("/api/studies/strategy_demo/design", headers=HEADER).json()["mode"] == "live"
    )


def test_live_copy_without_a_configured_token_refuses_everyone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    api = live_api(tmp_path, monkeypatch, None)
    for headers in ({}, HEADER):
        response = api.client.get("/api/studies/strategy_demo/design", headers=headers)
        assert response.status_code == 401
