"""Aid arms in the dashboard, the export and explain mode (#118)."""

import csv
import io
import zipfile
from pathlib import Path

import pytest

from api import repository as repo
from engine.state import make_state
from tests.session_builders import ROOT, T0, load, play
from tests.test_api_participant import Api, auth, build_api

ARMS_ONLY = "config/arms_demo.yaml,config/strategy_demo.yaml,config/hints_demo.yaml"
SMALL = {"n": 60, "seed": 3, "bootstrap": 200}


@pytest.fixture
def api(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Api:
    return build_api(tmp_path, monkeypatch, GIT_COMMIT="abc123", study_configs=ARMS_ONLY)


def finished_arm_session(api: Api, participant: str = "p1", cell: int = 0) -> str:
    """One whole arms_demo session with human-looking timings, stored in the shared demo
    dataset (a demo copy shows only that)."""
    config, cells = load("arms_demo")
    with api.db() as db, db.begin():
        study = repo.create_study(db, config, root=ROOT, now=T0)
        state = make_state(config, cells[cell], 1, root=ROOT, now=T0)
        state = play(config, cells[cell], seed=cell + 1, state=state)
        row, _token = repo.create_session(
            db,
            study,
            state,
            participant_id=participant,
            experiment_id="e",
            participant_type="human",
            now=T0,
        )
        row.shared_dataset = True
        return row.id


# The studies list, Setup and Design --------------------------------------------------------


def test_the_list_and_setup_show_arms_with_sources_labels_and_comparisons(api: Api) -> None:
    listed = {s["study_id"]: s for s in api.client.get("/api/studies").json()["studies"]}
    arms = listed["arms_demo"]["arms"]
    assert [(a["name"], a["source"], a["label"]) for a in arms] == [
        ("ai_strategy", "ai", "AI-written aid"),
        ("generic_tip", "generic", "Generic aid"),
        ("no_aid", "none", "No aid"),
    ]
    assert [a["short_label"] for a in arms] == ["ai strategy", "generic tip", "no aid"]
    assert arms[0]["participant_label"] == "Tip" and arms[2]["participant_label"] is None
    assert listed["strategy_demo"]["arms"] == []
    setup = api.client.get("/api/studies/arms_demo/setup").json()
    assert setup["arms"] == arms
    assert [(c["name"], c["kind"]) for c in setup["comparisons"]] == [
        ("ai_strategy vs no_aid", "arm_vs_no_aid"),
        ("generic_tip vs no_aid", "arm_vs_no_aid"),
        ("ai_strategy vs generic_tip", "declared"),
    ]
    assert api.client.get("/api/studies/strategy_demo/setup").json()["arms"] == []


def test_design_gives_each_cells_arm_per_block_and_the_arm_balance(api: Api) -> None:
    body = api.client.get("/api/studies/arms_demo/design").json()
    assert len(body["comparisons"]) == 3 and len(body["arms"]) == 3
    for cell in body["cells"]:
        assert list(cell["arm_by_task"]) == cell["task_order"]  # in block order
        assert sorted(cell["arm_by_task"].values()) == ["ai_strategy", "generic_tip", "no_aid"]
        assert cell["arm"] is None
    positions = body["balance"]["per_position_arm"]
    assert {tuple(v.values()) for v in positions.values()} == {(3, 3, 3)}
    plain = api.client.get("/api/studies/strategy_demo/design").json()
    assert plain["arms"] == [] and plain["cells"][0]["arm_by_task"] is None


def test_design_of_a_between_study_with_arms_names_each_cells_arm(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    text = (ROOT / "config/arms_demo.yaml").read_text()
    text = text.replace("study_id: arms_demo", "study_id: arms_between")
    text = text.replace("  type: within\n", "  type: between\n").replace(
        "  condition_assignment: balanced_per_task\n  task_order: latin_square\n"
        "  starting_condition: balanced\n",
        "  condition_assignment: balanced\n  task_order: fixed\n",
    )
    path = tmp_path / "arms_between.yaml"
    path.write_text(text)
    api = build_api(tmp_path, monkeypatch, study_configs=str(path))
    body = api.client.get("/api/studies/arms_between/design").json()
    assert [c["arm"] for c in body["cells"]] == ["ai_strategy", "generic_tip", "no_aid"]
    assert body["cells"][0]["arm_by_task"] is None
    assert body["balance"]["per_condition"] == {"ai_strategy": 1, "generic_tip": 1, "no_aid": 1}


# Results (simulated) -----------------------------------------------------------------------


def test_the_simulation_gives_each_arm_against_no_aid_and_the_declared_contrast(api: Api) -> None:
    body = api.client.post(
        "/api/studies/arms_demo/simulation",
        json={**SMALL, "arm_effects_pp": {"ai_strategy": 20, "generic_tip": 0}},
    )
    assert body.status_code == 200
    data = body.json()
    assert "arms_pooled" not in data
    assert data["estimates"] == [] and data["accuracy"] == []
    assert data["true_effect_pp"] is None  # one truth per arm, not the default pooled 10
    arms = data["arms"]
    assert [(a["arm"]["name"], a["true_effect_pp"]) for a in arms["arms"]] == [
        ("ai_strategy", 20.0), ("generic_tip", 0.0), ("no_aid", 0.0)
    ]  # fmt: skip
    assert arms["family_size"] == 3 and arms["alpha"] == 0.05
    mine = [c for c in arms["comparisons"] if c["exclusions"] == "with"]
    assert [c["name"] for c in mine] == [
        "ai_strategy vs no_aid", "generic_tip vs no_aid", "ai_strategy vs generic_tip"
    ]  # fmt: skip
    assert [c["true_difference_pp"] for c in mine] == [20.0, 0.0, 20.0]
    # Only the planned comparisons, for the simulated type only, without and with exclusions.
    assert len(arms["comparisons"]) == 6
    assert {c["participant_type"] for c in arms["comparisons"]} == {"simulated"}
    for c in mine:
        assert c["ci_low_pp"] is not None and c["p_holm"] is not None
        assert c["significant"] == (c["p_holm"] < 0.05)
    # A real difference of 20 points among 60 people shows up, the zero one does not.
    assert mine[0]["significant"] is True and mine[1]["significant"] is False
    assert [a["arm"] for a in arms["accuracy"]] == ["ai_strategy", "generic_tip", "no_aid"]
    assert {a["short_label"] for a in arms["accuracy"]} == {"ai strategy", "generic tip", "no aid"}


def test_the_simulation_of_the_same_seed_repeats_and_arms_effects_matter(api: Api) -> None:
    def run(effects: dict) -> dict:
        r = api.client.post(
            "/api/studies/arms_demo/simulation", json={**SMALL, "arm_effects_pp": effects}
        )
        return r.json()["arms"]

    assert run({"ai_strategy": 10}) == run({"ai_strategy": 10})
    assert run({"ai_strategy": 10}) != run({"ai_strategy": 25})


def test_arm_effects_are_checked_before_any_work(api: Api) -> None:
    def post(body: dict, study: str = "arms_demo"):
        return api.client.post(f"/api/studies/{study}/simulation", json={**SMALL, **body})

    unknown = post({"arm_effects_pp": {"nope": 5}})
    assert unknown.status_code == 422 and "nope" in unknown.json()["detail"]
    assert post({"arm_effects_pp": {"no_aid": 5}}).status_code == 422  # no_aid is 0 by definition
    assert post({"arm_effects_pp": {"ai_strategy": 99}}).status_code == 422
    not_here = post({"arm_effects_pp": {"ai_strategy": 5}}, "strategy_demo")
    assert not_here.status_code == 422 and "has none" in not_here.json()["detail"]


def test_a_study_without_arms_still_gets_the_single_effect(api: Api) -> None:
    data = api.client.post("/api/studies/strategy_demo/simulation", json=SMALL).json()
    assert data["arms"] is None and data["estimates"] and data["accuracy"]


# Data --------------------------------------------------------------------------------------


def test_data_shows_accuracy_per_arm_for_each_participant_type_never_pooled(api: Api) -> None:
    finished_arm_session(api)
    finished_arm_session(api, "p2", cell=4)
    data = api.client.get("/api/studies/arms_demo/data").json()
    assert data["accuracy"] == []  # nothing pooled as "aided"
    assert [a["name"] for a in data["arms"]] == ["ai_strategy", "generic_tip", "no_aid"]
    assert len(data["comparisons"]) == 3
    rows = data["arm_accuracy"]
    assert {r["participant_type"] for r in rows} == {"human"}
    assert {r["arm"] for r in rows} == {"ai_strategy", "generic_tip", "no_aid"}
    assert all(r["arm"] in {"ai_strategy", "generic_tip", "no_aid"} for r in rows)
    plain = api.client.get("/api/studies/strategy_demo/data").json()
    assert plain["arms"] == [] and plain["arm_accuracy"] == []


# Export ------------------------------------------------------------------------------------


def test_the_export_has_the_arm_fields_and_the_planned_comparisons(api: Api) -> None:
    finished_arm_session(api)
    response = api.client.get("/api/studies/arms_demo/export")
    assert response.status_code == 200
    with zipfile.ZipFile(io.BytesIO(response.content)) as z:
        files = {n: z.read(n).decode() for n in z.namelist()}
    sessions = list(csv.DictReader(io.StringIO(files["sessions.csv"])))
    assert len(sessions) == 1
    pairs = sessions[0]["arm_by_task"].split(" | ")
    assert sorted(p.split("=")[1] for p in pairs) == ["ai_strategy", "generic_tip", "no_aid"]
    assert sessions[0]["arm"] == ""  # within design: the arm is per block
    responses = list(csv.DictReader(io.StringIO(files["responses.csv"])))
    items = [r for r in responses if r["kind"] == "item"]
    assert items and all(r["arm"] for r in items)
    dictionary = files["data_dictionary.md"]
    assert "`arm_by_task`" in dictionary and "`arm`" in dictionary
    plan = files["analysis_plan.md"]
    assert "## Aid arms and planned comparisons" in plan
    for line in (
        "`ai_strategy` vs `no_aid`",
        "`generic_tip` vs `no_aid`",
        "`ai_strategy` vs `generic_tip` (declared in the config)",
        "Holm",
        "not adjusted",
    ):
        assert line in plan
    assert "analysis_plan" in files["README.txt"]


def test_a_study_without_arms_has_empty_arm_columns_and_no_arm_section(api: Api) -> None:
    from tests.test_dashboard_sections import fill

    fill(api)
    with zipfile.ZipFile(
        io.BytesIO(api.client.get("/api/studies/strategy_demo/export").content)
    ) as z:
        files = {n: z.read(n).decode() for n in z.namelist()}
    sessions = list(csv.DictReader(io.StringIO(files["sessions.csv"])))
    assert sessions and all(s["arm"] == "" and s["arm_by_task"] == "" for s in sessions)
    assert "Aid arms and planned comparisons" not in files["analysis_plan.md"]


# Explain mode ------------------------------------------------------------------------------


def test_explain_mode_hides_the_arm_and_source_but_describes_arms(api: Api) -> None:
    started = api.start("arms_demo").json()
    token, state, revision = started["token"], started["state"], started["revision"]
    config = api.app.state.studies["arms_demo"].config
    from tests.test_api_participant import payload_for

    decisions: list[str] = []
    answered = 0
    for _ in range(80):
        explain = api.client.get("/api/session/explain", headers=auth(token)).json()
        assert explain["arms_hidden"] is True
        for record in explain["recorded"]:
            assert record["aid_source"] is None  # the source would reveal the arm
            assert "arm" not in record
        answered = len(explain["recorded"])
        decisions += [x for lines in explain["decisions_by_kind"].values() for x in lines]
        if state["kind"] == "complete":
            break
        advanced = api.client.post(
            "/api/session/advance",
            headers=auth(token),
            json={"revision": revision, "payload": payload_for(state, config)},
        ).json()
        state, revision = advanced["state"], advanced["revision"]
    assert answered > 5
    text = " ".join(decisions)
    assert "Aid arms: this study compares 2 different aids and one arm without an aid" in text
    assert "Holm" in text
    # Truthful, but never a source or an arm name that a participant could be in.
    for forbidden in ("ai_strategy", "generic_tip", "AI-written", "generic"):
        assert forbidden not in text


def test_explain_of_a_study_without_arms_keeps_the_source(api: Api) -> None:
    started = api.start("strategy_demo").json()
    explain = api.client.get("/api/session/explain", headers=auth(started["token"])).json()
    assert explain["arms_hidden"] is False


def test_accuracy_by_arm_keeps_types_and_arms_apart_and_drops_excluded_people() -> None:
    import pandas as pd

    from analysis.arms import accuracy_by_arm

    def rows(pid, ptype, arm, correct, excluded=False):
        return [
            {"participant_id": pid, "participant_type": ptype, "arm": arm, "correct": c,
             "excluded": excluded}
            for c in correct
        ]  # fmt: skip

    frame = pd.DataFrame(
        rows("a", "human", "ai_strategy", [True, True])
        + rows("b", "human", "ai_strategy", [True, False])
        + rows("c", "human", "no_aid", [False, False])
        + rows("d", "human", "no_aid", [True, True], excluded=True)  # left out
        + rows("e", "bot", "no_aid", [True, False])
        + rows("f", "bot", "no_aid", [True, True])
    )
    table = accuracy_by_arm(frame, n_boot=50, seed=1).set_index(["participant_type", "arm"])
    assert table.loc[("human", "ai_strategy"), "accuracy_pp"] == 75.0
    assert table.loc[("human", "no_aid"), "accuracy_pp"] == 0.0  # the excluded person is out
    assert table.loc[("human", "no_aid"), "n"] == 1
    assert table.loc[("bot", "no_aid"), "accuracy_pp"] == 75.0  # never pooled with people
    assert len(table) == 3
    assert accuracy_by_arm(frame.iloc[0:0]).empty


def test_arm_by_task_is_in_the_sessions_block_order(api: Api) -> None:
    config, cells = load("arms_demo")
    cell = cells[3]  # c04: block order differs from the config's task order
    assert cell.task_order != config.design.task_types
    finished_arm_session(api, "p4", cell=3)
    with zipfile.ZipFile(io.BytesIO(api.client.get("/api/studies/arms_demo/export").content)) as z:
        sessions = list(csv.DictReader(io.StringIO(z.read("sessions.csv").decode())))
        readme = z.read("README.txt").decode()
    listed = [p.split("=")[0] for p in sessions[0]["arm_by_task"].split(" | ")]
    assert listed == list(cell.task_order)
    assert "aid arms" in readme


def test_readme_mentions_arms_only_for_arm_studies(api: Api) -> None:
    from tests.test_dashboard_sections import fill

    fill(api)
    with zipfile.ZipFile(
        io.BytesIO(api.client.get("/api/studies/strategy_demo/export").content)
    ) as z:
        assert "aid arms" not in z.read("README.txt").decode()


def test_the_aid_label_line_follows_the_config_labels() -> None:
    from engine.config import StudyConfig
    from engine.step_text import _aid_label_line

    config, _ = load("arms_demo")
    assert "participants see only the label 'Tip'" in _aid_label_line(config)
    data = config.model_dump(mode="json")
    data["arms"]["aid_arms"][0]["label"] = "Strategy"
    different = StudyConfig.model_validate(data)
    line = _aid_label_line(different)
    assert "different labels" in line and "'Tip'" not in line


def test_a_refused_arm_request_does_not_use_the_hourly_allowance(api: Api) -> None:
    api.app.state.settings = api.settings.model_copy(update={"simulations_per_hour": 1})
    bad = {**SMALL, "arm_effects_pp": {"nope": 5}}
    for _ in range(3):
        assert api.client.post("/api/studies/arms_demo/simulation", json=bad).status_code == 422
    assert api.client.post("/api/studies/arms_demo/simulation", json=SMALL).status_code == 200
