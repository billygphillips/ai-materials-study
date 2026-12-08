"""Aid arms (#117): config, cells, assignment, records, the planned analysis, parameter
recovery, power, bots and the migration."""

import copy
import json
import shutil
from itertools import product
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from alembic import command
from sqlalchemy import inspect, select
from sqlalchemy.orm import Session

from agents.harness import make_app, run_batch, session_reports
from analysis.analyze import analyze, sessions_to_frame
from analysis.arms import (
    analyze_arms,
    bootstrap_p,
    holm_adjust,
    smallest_declared_contrast,
)
from analysis.power import arms_power_curve, cached_yaml
from analysis.simulate import SimParams, simulate
from api.db import make_engine
from api.models import ResponseRow
from engine.aids import aid_libraries, combined_aid_sha256
from engine.assign import assign
from engine.config import (
    NO_AID,
    ConfigError,
    config_hash,
    load_config,
    validate_config,
)
from engine.design import balance_report, build_cells
from engine.select import SelectionError
from engine.state import advance, make_state, public_state
from engine.validate import validate_study
from engine.yaml_io import load_yaml
from tests.session_builders import ROOT, T0, play
from tests.test_repository import alembic_config

ARMS = ROOT / "config/arms_demo.yaml"
EFFECTS = {"ai_strategy": 12.0, "generic_tip": 4.0}


def raw() -> dict:
    return copy.deepcopy(load_yaml(ARMS))


def config_from(data: dict):
    return validate_config(data)[0]


def arms_config():
    return load_config(ARMS)[0]


def between_config():
    data = raw()
    data["design"].update(type="between", condition_assignment="balanced", task_order="fixed")
    return config_from(data)


# ---------------------------------------------------------------- config and hash


def test_existing_configs_keep_their_hash_and_dump_no_arms():
    # Pinned: these were the hashes on main before aid arms existed.
    for name, short in (("strategy_demo", "9e181d279e85"), ("hints_demo", "f37dc6d30eea")):
        config, _ = load_config(ROOT / f"config/{name}.yaml")
        assert config.arms is None
        assert config_hash(config)[:12] == short


def test_the_arms_demo_validates_and_has_its_own_hash():
    report = validate_study(ARMS, ROOT)
    assert report.errors == () and report.warnings == ()
    assert report.config_hash is not None and report.config_hash[:12] != "9e181d279e85"


def test_planned_contrasts_are_each_arm_against_no_aid_then_the_declared_ones():
    arms = arms_config().arms
    assert arms.arm_names == ("ai_strategy", "generic_tip", NO_AID)
    assert arms.planned_contrasts() == (
        ("arm_vs_no_aid", "ai_strategy", NO_AID),
        ("arm_vs_no_aid", "generic_tip", NO_AID),
        ("declared", "ai_strategy", "generic_tip"),
    )


@pytest.mark.parametrize(
    "edit,message",
    [
        (
            lambda d: d["arms"]["contrasts"].append({"a": "ai_strategy", "b": "nope"}),
            "not an aid arm",
        ),
        (
            lambda d: d["arms"]["contrasts"].append({"a": "ai_strategy", "b": "no_aid"}),
            "automatically",
        ),
        (
            lambda d: d["arms"]["contrasts"].append({"a": "generic_tip", "b": "ai_strategy"}),
            "twice",
        ),
        (
            lambda d: d["arms"]["contrasts"].append({"a": "ai_strategy", "b": "ai_strategy"}),
            "itself",
        ),
        (lambda d: d["arms"]["aid_arms"][0].update(name="no_aid"), "reserved"),
        (lambda d: d["arms"]["aid_arms"][1].update(name="ai_strategy"), "unique"),
        (
            lambda d: d["materials"].update(aid_library="aids/demo_strategies_v1.jsonl"),
            "must be left out",
        ),
        (
            lambda d: d["arms"]["aid_arms"][1].update(aid_library="aids/demo_strategies_v1.jsonl"),
            "own",
        ),
        (lambda d: d["arms"].update(include_no_aid=False, contrasts=[]), "declare at least one"),
    ],
)
def test_bad_arms_configs_are_refused(edit, message):
    data = raw()
    edit(data)
    with pytest.raises(ConfigError, match=message):
        config_from(data)


def test_a_within_design_with_more_arms_than_task_types_is_refused_and_explained():
    data = raw()
    data["design"]["task_types"] = ["truth_chain", "swap_tracking"]
    with pytest.raises(ConfigError) as error:
        config_from(data)
    text = str(error.value)
    assert "3 arms" in text and "2 task types" in text and "meet every arm" in text


def test_a_study_without_arms_still_needs_its_library_and_between_conditions():
    data = load_yaml(ROOT / "config/strategy_demo.yaml")
    del data["materials"]["aid_library"]
    with pytest.raises(ConfigError, match="aid_library is required"):
        config_from(data)
    data = load_yaml(ROOT / "config/hints_demo.yaml")
    data["design"].pop("conditions", None)
    with pytest.raises(ConfigError, match="conditions"):
        config_from(data)


def test_a_between_design_with_arms_takes_conditions_from_the_arms():
    data = raw()
    data["design"].update(type="between", condition_assignment="balanced", task_order="fixed")
    data["design"]["conditions"] = ["a", "b"]
    with pytest.raises(ConfigError, match="takes its conditions from the arms"):
        config_from(data)


def test_different_arm_labels_warn_that_they_could_reveal_the_source():
    data = raw()
    data["arms"]["aid_arms"][0]["label"] = "Strategy"
    _, warnings = validate_config(data)
    assert any("reveal where an aid came from" in w for w in warnings)
    data["arms"]["aid_arms"][0]["label"] = "Tip"  # same as the shared label: no warning
    assert validate_config(data)[1] == []


def test_validator_checks_every_arm_library(tmp_path: Path):
    config = arms_config()
    for _, rel in aid_libraries(config):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / rel, tmp_path / rel)
    (tmp_path / "materials").mkdir(exist_ok=True)
    shutil.copy(ROOT / config.materials.problems, tmp_path / config.materials.problems)
    tips = tmp_path / "aids/arms_demo_tips_v1.jsonl"
    rows = [json.loads(x) for x in tips.read_text().splitlines()]
    cfg_path = tmp_path / "study.yaml"
    shutil.copy(ARMS, cfg_path)
    assert validate_study(cfg_path, tmp_path).errors == ()
    # An aid whose source disagrees with its arm's declared source.
    rows[0]["source"] = "human"
    tips.write_text("".join(json.dumps(r) + "\n" for r in rows))
    errors = validate_study(cfg_path, tmp_path).errors
    assert any("declares source 'generic'" in e for e in errors)
    # An aid id used in two libraries.
    rows[0]["source"] = "generic"
    rows[0]["aid_id"] = "strat-tc-01"
    tips.write_text("".join(json.dumps(r) + "\n" for r in rows))
    assert any("unique across" in e for e in validate_study(cfg_path, tmp_path).errors)


def test_the_combined_library_hash_is_the_file_hash_without_arms():
    assert combined_aid_sha256({None: "abc"}) == "abc"
    a = combined_aid_sha256({"x": "1", "y": "2"})
    assert a != combined_aid_sha256({"x": "2", "y": "1"})


# ---------------------------------------------------------------- cells and assignment


@pytest.mark.parametrize(
    "n_tasks,n_arms,order", list(product([2, 3, 4, 6], [2, 3, 4], ["latin_square", "fixed"]))
)
def test_within_cells_are_balanced_for_every_arms_and_tasks_combination(n_tasks, n_arms, order):
    if n_arms > n_tasks:
        pytest.skip("more arms than task types is refused")
    data = raw()
    tasks = ["truth_chain", "swap_tracking", "order_deduction", "t4", "t5", "t6"][:n_tasks]
    data["design"].update(task_types=tasks, task_order=order)
    aid_arms = [
        dict(data["arms"]["aid_arms"][0], name=f"arm{i}", aid_library=f"x{i}.jsonl")
        for i in range(n_arms - 1)
    ]
    data["arms"].update(aid_arms=aid_arms, contrasts=[])
    config = config_from(data)
    cells = build_cells(config)
    n_orders = n_tasks if order == "latin_square" else 1
    assert len(cells) == n_orders * n_arms and len({c.id for c in cells}) == len(cells)
    assert len({(c.task_order, c.arm_by_task) for c in cells}) == len(cells)  # all distinct
    report = balance_report(cells)
    names = config.arms.arm_names
    for task in tasks:  # every task type meets every arm equally often
        assert set(report.per_task_arm[task]) == set(names)
        assert len(set(report.per_task_arm[task].values())) == 1
    for position in report.per_position_arm.values():  # and so does every position
        assert set(position) == set(names) and len(set(position.values())) == 1
    for c in cells:  # every participant meets every arm; aided means "not no_aid"
        assert {arm for _, arm in c.arm_by_task} == set(names)
        assert set(c.aided) == {t for t, arm in c.arm_by_task if arm != NO_AID}


def test_within_cells_cycle_through_the_rotations_in_each_run_of_three():
    cells = build_cells(arms_config())
    assert len(cells) == 9
    for start in (0, 3, 6):  # runs of lcm(orders, arms) cells
        window = cells[start : start + 3]
        assert len({c.task_order for c in window}) == 3
        assert len({c.arm_for("truth_chain") for c in window}) == 3


def test_between_arms_balance_participants_across_all_arms_including_no_aid():
    config = between_config()
    cells = build_cells(config)
    assert [c.arm for c in cells] == ["ai_strategy", "generic_tip", NO_AID]
    assert [bool(c.aided) for c in cells] == [True, True, False]
    given = [assign(cells, i, config=config).cell.arm for i in range(30)]
    assert {a: given.count(a) for a in set(given)} == dict.fromkeys(set(given), 10)
    # a demo visitor may still choose a condition: its name is the arm
    assert assign(cells, 0, config=config, chosen_condition=NO_AID).cell.arm == NO_AID


def test_a_study_without_arms_has_cells_without_arm_fields():
    config, _ = load_config(ROOT / "config/strategy_demo.yaml")
    assert all(c.arm is None and c.arm_by_task is None for c in build_cells(config))


# ---------------------------------------------------------------- state and records


@pytest.fixture(scope="module")
def states():
    config = arms_config()
    return config, [play(config, cell, seed=5) for cell in build_cells(config)]


def test_every_response_records_its_arm_and_the_aid_source(states):
    config, finals = states
    expect = {"ai_strategy": "ai", "generic_tip": "generic", NO_AID: "none"}
    for final in finals:
        items = [r for r in final.responses if r.step_kind == "item"]
        assert {r.arm for r in items} == set(expect)  # one arm per block: all three seen
        for r in items:
            assert r.aid_source == expect[r.arm] and r.aided == (r.arm != NO_AID)
        # the attention item has the arm of its block
        attention = next(r for r in items if r.is_attention)
        block = final.selection.blocks[attention.block_index]
        assert attention.arm == block.arm
        # practice and other steps have no arm
        assert all(r.arm is None for r in final.responses if r.step_kind != "item")
        # an aid comes from its own arm's library
        for block in final.selection.blocks:
            for aid_id in block.aid_ids:
                assert final.aid(aid_id).source == expect[block.arm]
        assert set(final.aid_library_sha256_by_arm) == {"ai_strategy", "generic_tip"}


def test_participants_never_see_the_arm_or_its_source(states):
    config, finals = states
    state = make_state(config, build_cells(config)[0], 3, root=ROOT, now=T0)
    seen = []
    while state.status == "in_progress":
        seen.append(public_state(state).model_dump_json())
        step = state.current_step
        item = state.item(step.item_id) if step.item_id else None
        payload = {"option": item.options[0].id} if item else {}
        if step.kind == "consent":
            payload = {"consent": True}
        if step.kind == "comprehension":
            payload = {
                "answers": {q.id: q.answer for q in config.flow.comprehension_check.questions}
            }
        if step.kind in ("recall", "final"):
            payload = {"text": "x"}
        state = advance(
            state,
            payload,
            revision=state.revision,
            now=T0 + (state.revision + 1) * (T0 - T0 + pd.Timedelta(seconds=5)).to_pytimedelta(),
        )
    text = " ".join(seen)
    for hidden in ("ai_strategy", "generic_tip", "no_aid", '"source"', "arm"):
        assert hidden not in text.replace("participant", "").replace("warm", ""), hidden
    assert '"aid_label":"Tip"' in text  # one shared label


def test_an_arm_with_its_own_label_shows_it_and_others_the_shared_one():
    data = raw()
    data["arms"]["aid_arms"][0]["label"] = "Strategy"
    config = config_from(data)
    labels = set()
    for cell in build_cells(config):
        state = make_state(config, cell, 1, root=ROOT, now=T0)
        while state.status == "in_progress":
            step = state.current_step
            if step.kind == "item" and step.aid_id:
                labels.add((step.arm, public_state(state).item.aid_label))
            item = state.item(step.item_id) if step.item_id else None
            payload = {"option": item.options[0].id} if item else {}
            if step.kind == "consent":
                payload = {"consent": True}
            if step.kind == "comprehension":
                payload = {
                    "answers": {q.id: q.answer for q in config.flow.comprehension_check.questions}
                }
            if step.kind in ("recall", "final"):
                payload = {"text": "x"}
            state = advance(
                state,
                payload,
                revision=state.revision,
                now=state.step_shown_at + pd.Timedelta(seconds=5).to_pytimedelta(),
            )
    assert labels == {("ai_strategy", "Strategy"), ("generic_tip", "Tip")}


def test_resume_and_a_retried_submit_behave_as_before(states):
    config, _ = states
    state = make_state(config, build_cells(config)[0], 3, root=ROOT, now=T0)
    after = advance(
        state, {"consent": True}, revision=0, now=T0 + pd.Timedelta(seconds=5).to_pytimedelta()
    )
    again = advance(
        after, {"consent": True}, revision=0, now=T0 + pd.Timedelta(seconds=6).to_pytimedelta()
    )
    assert again == after
    assert (
        type(after).model_validate_json(after.model_dump_json()) == after
    )  # frozen state round-trips


def test_select_refuses_arms_without_their_libraries():
    from engine.select import select_aids

    config = arms_config()
    with pytest.raises(SelectionError, match="arm_aids"):
        select_aids(config, build_cells(config)[0], [], 1)


def test_the_arm_is_stored_with_each_response_and_old_rows_stay_null(tmp_path, monkeypatch, states):
    config, finals = states
    url = f"sqlite:///{tmp_path / 'm.db'}"
    command.upgrade(alembic_config(url, monkeypatch), "head")
    engine = make_engine(url)
    assert "arm" in {c["name"] for c in inspect(engine).get_columns("responses")}
    from api import repository as repo

    with Session(engine) as db, db.begin():
        study = repo.create_study(db, config, root=ROOT, now=T0)
        assert study.aid_library_sha256 == combined_aid_sha256(
            {
                "ai_strategy": finals[0].aid_library_sha256_by_arm["ai_strategy"],
                "generic_tip": finals[0].aid_library_sha256_by_arm["generic_tip"],
            }
        )
    api = make_app(
        f"sqlite:///{tmp_path / 'a.db'}", configs=("config/arms_demo.yaml",), agent_token="t" * 32
    )
    runs = run_batch(api, "arms_demo", {"attentive": 3}, seed=2)
    assert all(r.status == "complete" for r in runs)
    with Session(api.app.state.engine) as db:
        rows = db.scalars(select(ResponseRow).where(ResponseRow.kind == "item")).all()
        assert rows and {r.arm for r in rows} == {"ai_strategy", "generic_tip", NO_AID}
        assert all(
            r.arm is None for r in db.scalars(select(ResponseRow).where(ResponseRow.kind != "item"))
        )
        by_arm = {(r.arm, r.aid_source) for r in rows}
        assert by_arm == {("ai_strategy", "ai"), ("generic_tip", "generic"), (NO_AID, "none")}
    assert session_reports(api, "arms_demo")  # bots and flags work with arms


# ---------------------------------------------------------------- analysis


def test_holm_matches_hand_computed_values():
    assert holm_adjust([0.01, 0.04, 0.03]) == pytest.approx([0.03, 0.06, 0.06])
    assert holm_adjust([0.5]) == [0.5]
    assert holm_adjust([0.2, 0.9, 0.001]) == pytest.approx([0.4, 0.9, 0.003])
    adjusted = holm_adjust([0.30, np.nan, 0.02])  # an untestable comparison stays in the family
    assert (
        adjusted[0] == pytest.approx(0.6)
        and np.isnan(adjusted[1])
        and adjusted[2] == pytest.approx(0.06)
    )
    assert all(a >= p for a, p in zip(holm_adjust([0.2, 0.01, 0.4]), [0.2, 0.01, 0.4], strict=True))


def test_bootstrap_p_is_two_sided_and_never_zero():
    assert bootstrap_p(np.arange(1, 1001) / 100) == pytest.approx(2 / 1001)
    assert bootstrap_p(np.linspace(-1, 1, 1001)) == pytest.approx(1.0, abs=0.01)
    assert bootstrap_p(-np.arange(1, 101)) == bootstrap_p(np.arange(1, 101))


def sim_frame(config, n, seed, effects=EFFECTS, **kw):
    with cached_yaml():
        sim = simulate(config, SimParams(n=n, seed=seed, arm_effects_pp=effects, **kw), root=ROOT)
    return sim, sessions_to_frame(sim.records)


def test_only_declared_and_arm_against_no_aid_contrasts_are_computed():
    config = arms_config()
    _, frame = sim_frame(config, 40, 1)
    table = analyze_arms(frame, config.arms, n_boot=100, seed=1)
    assert set(table["contrast"]) == {
        "ai_strategy vs no_aid",
        "generic_tip vs no_aid",
        "ai_strategy vs generic_tip",
    }  # not generic_tip vs ai_strategy, not no_aid vs anything
    assert list(table["exclusions"].unique()) == ["without", "with"]
    assert set(table["participant_type"]) == {"simulated"}


def test_participant_types_are_never_pooled():
    config = arms_config()
    _, frame = sim_frame(config, 40, 1)
    other = frame.assign(
        participant_type="human_demo", participant_id="h" + frame["participant_id"]
    )
    table = analyze_arms(pd.concat([frame, other]), config.arms, n_boot=100, seed=1)
    assert set(table["participant_type"]) == {"simulated", "human_demo"}
    assert set(table.groupby("participant_type")["n"].max()) == {40}
    # Holm runs inside each type: its family is the 3 comparisons, not 6
    for _, part in table.groupby(["participant_type", "exclusions"]):
        assert len(part) == 3 and (part["p_holm"] >= part["p_boot"]).all()


def test_the_older_primary_table_says_arms_are_pooled_and_does_not_crash():
    config = arms_config()
    _, frame = sim_frame(config, 30, 2)
    note = analyze(frame, n_boot=50)["note"]
    assert note.str.startswith("all aid arms pooled").all()


def test_an_arms_analysis_of_data_without_arms_is_refused():
    config, _ = load_config(ROOT / "config/strategy_demo.yaml")
    with cached_yaml():
        sim = simulate(config, SimParams(n=10, seed=1), root=ROOT)
    with pytest.raises(ValueError, match="no aid arms"):
        analyze_arms(sessions_to_frame(sim.records), arms_config().arms)


def recovery(config, runs, n, effects, seed0=2000):
    """Per planned contrast: share of runs whose CI holds its true value, plus the mean
    estimate and how often Holm calls it significant."""
    truth = {**effects, NO_AID: 0.0}
    hits, estimates, sig = {}, {}, {}
    for i in range(runs):
        _, frame = sim_frame(config, n, seed0 + i, effects)
        table = analyze_arms(frame, config.arms, n_boot=300, seed=i, true_effects_pp=effects)
        for row in table[table["exclusions"] == "with"].itertuples():
            true = truth[row.arm_a] - truth[row.arm_b]
            assert row.true_contrast_pp == pytest.approx(true)
            hits[row.contrast] = hits.get(row.contrast, 0) + (
                row.ci_low_pp <= true <= row.ci_high_pp
            )
            estimates.setdefault(row.contrast, []).append(row.estimate_pp)
            sig[row.contrast] = sig.get(row.contrast, 0) + bool(row.significant)
    return (
        {k: v / runs for k, v in hits.items()},
        {k: float(np.mean(v)) for k, v in estimates.items()},
        {k: v / runs for k, v in sig.items()},
    )


def test_parameter_recovery_of_arm_effects_and_a_declared_contrast_within():
    config = arms_config()
    rate, mean, _ = recovery(config, runs=40, n=120, effects=EFFECTS)
    truth = {
        "ai_strategy vs no_aid": 12,
        "generic_tip vs no_aid": 4,
        "ai_strategy vs generic_tip": 8,
    }
    assert set(rate) == set(truth)
    for contrast, true in truth.items():
        assert rate[contrast] >= 0.85, (contrast, rate)  # a 95% CI holds the truth
        assert abs(mean[contrast] - true) < 2.0, (contrast, mean)


def test_parameter_recovery_between_design():
    config = between_config()
    rate, mean, _ = recovery(config, runs=30, n=300, effects=EFFECTS)
    for contrast, true in {
        "ai_strategy vs no_aid": 12,
        "generic_tip vs no_aid": 4,
        "ai_strategy vs generic_tip": 8,
    }.items():
        assert rate[contrast] >= 0.85, (contrast, rate)
        assert abs(mean[contrast] - true) < 3.5, (contrast, mean)


def test_with_no_true_difference_the_familywise_false_positive_rate_stays_near_5_percent():
    """With every true effect 0, the share of runs in which ANY of the three comparisons is
    significant after Holm is the family-wise error rate. Uncorrected, three comparisons would
    give about 14% (and 5% each); Holm keeps it near 5%. 100 seeded runs have a Monte Carlo
    standard error of about 2 pp, so 10% is a bound a wrong correction would break."""
    config = arms_config()
    effects = {"ai_strategy": 0.0, "generic_tip": 0.0}
    any_significant = uncorrected = 0
    runs = 100
    for i in range(runs):
        _, frame = sim_frame(config, 80, 3000 + i, effects)
        table = analyze_arms(frame, config.arms, n_boot=300, seed=i)
        table = table[table["exclusions"] == "with"]
        assert (table["p_holm"] >= table["p_boot"]).all()
        any_significant += bool(table["significant"].any())
        uncorrected += bool((table["p_boot"] < 0.05).any())
    assert any_significant / runs <= 0.10, any_significant
    assert any_significant <= uncorrected  # the correction only ever removes findings


def test_a_simulation_can_give_arms_different_true_effects_and_refuses_unknown_arms():
    config = arms_config()
    _, frame = sim_frame(config, 120, 4, effects={"ai_strategy": 25.0, "generic_tip": 0.0})
    acc = frame.groupby("arm")["correct"].mean()
    assert (
        acc["ai_strategy"] - acc["no_aid"] > 0.1 and abs(acc["generic_tip"] - acc["no_aid"]) < 0.1
    )
    with pytest.raises(ValueError, match="not arms"):
        simulate(config, SimParams(n=2, arm_effects_pp={"nope": 5}), root=ROOT)
    with pytest.raises(ValueError, match="reference arm"):
        SimParams(arm_effects_pp={NO_AID: 5})


def test_arm_records_carry_the_effect_per_arm_and_no_pooled_default():
    # Issue #139: unequal arm effects (12 and 4) used to print the default 10 as the pooled truth.
    config = arms_config()
    sim, frame = sim_frame(config, 20, 4, effects={"ai_strategy": 12.0, "generic_tip": 4.0})
    for record in sim.records:
        assert record.true_arm_effects_pp == {"ai_strategy": 12.0, "generic_tip": 4.0}
        assert record.true_effect_pp is None
    assert frame["true_effect_pp"].isna().all()
    assert analyze(frame, n_boot=20)["true_effect_pp"].isna().all()


# ---------------------------------------------------------------- power


def test_the_smallest_declared_contrast_is_chosen_and_zero_is_refused():
    arms = arms_config().arms
    assert smallest_declared_contrast(arms, EFFECTS) == ("ai_strategy", "generic_tip", 8.0)
    with pytest.raises(ValueError, match="true difference of 0"):
        smallest_declared_contrast(arms, {"ai_strategy": 5.0, "generic_tip": 5.0})


def test_arms_power_reports_the_smallest_declared_contrast_and_grows_with_n():
    config = arms_config()
    result = arms_power_curve(
        config,
        root=ROOT,
        arm_effects_pp={"ai_strategy": 30.0, "generic_tip": 4.0},
        grid=[10, 120],
        reps=8,
        n_boot=200,
        seed=3,
    )
    assert result.contrast == "ai_strategy vs generic_tip" and result.contrast_pp == 26.0
    low, high = result.curve["power"]
    assert high >= 0.9 and high >= low
    assert set(result.by_contrast["contrast"]) == {
        "ai_strategy vs no_aid",
        "generic_tip vs no_aid",
        "ai_strategy vs generic_tip",
    }
    again = arms_power_curve(
        config,
        root=ROOT,
        arm_effects_pp={"ai_strategy": 30.0, "generic_tip": 4.0},
        grid=[10, 120],
        reps=8,
        n_boot=200,
        seed=3,
    )
    assert again.curve.equals(result.curve)  # seeded
    with pytest.raises(ValueError, match="missing"):
        arms_power_curve(config, root=ROOT, arm_effects_pp={"ai_strategy": 5.0}, grid=[10])
    with pytest.raises(ValueError, match="no aid arms"):
        arms_power_curve(
            load_config(ROOT / "config/strategy_demo.yaml")[0], root=ROOT, arm_effects_pp={}
        )


# ---------------------------------------------------------------- command line


def test_cli_power_and_analyze_with_arms(tmp_path, capsys):
    from cli.__main__ import main

    out = tmp_path / "sim.csv"
    assert (
        main(
            [
                "simulate",
                str(ARMS),
                "--n",
                "40",
                "--seed",
                "2",
                "--root",
                str(ROOT),
                "--arm-effect",
                "ai_strategy=15",
                "--arm-effect",
                "generic_tip=5",
                "--out",
                str(out),
            ]
        )
        == 0
    )
    capsys.readouterr()
    assert (
        main(
            [
                "analyze",
                str(out),
                "--config",
                str(ARMS),
                "--n-boot",
                "100",
                "--out",
                str(tmp_path / "r.csv"),
            ]
        )
        == 0
    )
    printed = capsys.readouterr().out
    assert "ai_strategy vs generic_tip" in printed and "p_holm" in printed
    assert (tmp_path / "r.arms.csv").exists()
    assert (
        main(
            [
                "power",
                str(ARMS),
                "--root",
                str(ROOT),
                "--ns",
                "20,40",
                "--reps",
                "2",
                "--n-boot",
                "100",
                "--arm-effect",
                "ai_strategy=15",
                "--arm-effect",
                "generic_tip=5",
            ]
        )
        == 0
    )
    assert "Smallest declared contrast: ai_strategy vs generic_tip" in capsys.readouterr().out
    assert (
        main(["power", str(ARMS), "--root", str(ROOT), "--ns", "20", "--reps", "1"]) == 1
    )  # needs --arm-effect


# ---------------------------------------------------------------- the API routes keep working


def test_the_studies_and_dashboard_routes_work_for_a_study_with_arms(tmp_path, monkeypatch):
    from alembic.config import Config
    from fastapi.testclient import TestClient

    from api.main import create_app
    from api.settings import Settings

    url = f"sqlite:///{tmp_path / 'api.db'}"
    monkeypatch.setenv("DATABASE_URL", url)
    command.upgrade(Config(str(ROOT / "alembic.ini")), "head")
    settings = Settings(
        _env_file=None,
        database_url=url,
        study_configs="config/arms_demo.yaml",
        study_root=str(ROOT),
    )
    client = TestClient(create_app(settings))
    listed = client.get("/api/studies").json()["studies"][0]
    assert [(c["name"], c["aid_source"]) for c in listed["conditions"]] == [
        ("ai_strategy", "ai"), ("generic_tip", "generic"), ("no_aid", "none")
    ]  # fmt: skip
    design = client.get("/api/studies/arms_demo/design").json()
    assert len(design["cells"]) == 9
    assert design["balance"]["per_task_arm"]["truth_chain"] == {
        "ai_strategy": 3, "generic_tip": 3, "no_aid": 3
    }  # fmt: skip
    sim = client.post(
        "/api/studies/arms_demo/simulation", json={"n": 30, "seed": 1, "bootstrap": 100}
    )
    body = sim.json()
    assert sim.status_code == 200 and body["provenance"]["aid_source"] == "mixed"
    # Per-arm results (tests/test_arms_dashboard.py); nothing is pooled as "aided".
    assert "arms_pooled" not in body and body["accuracy"] == []
    assert len(body["arms"]["comparisons"]) == 6
    setup = client.get("/api/studies/arms_demo/setup")
    assert setup.status_code == 200 and sum(t["aids"] for t in setup.json()["task_types"]) == 15


# ------------------------------------------------------- no-arms studies simulate as before


@pytest.mark.parametrize(
    "name,digest,rows,correct,estimates",
    [
        ("strategy_demo", "8720b1f326a0b555", 171, 84, [1.7241, 7.1429]),
        ("hints_demo", "fbd1f97dd1e020d0", 230, 101, [-5.877, 1.7857]),
    ],
)
def test_simulated_data_of_studies_without_arms_is_identical_to_before_arms(
    name, digest, rows, correct, estimates
):
    """Pinned against values computed on origin/main before aid arms: any change to the
    simulator's random draws or probabilities for a study without arms fails here."""
    import hashlib

    config, _ = load_config(ROOT / f"config/{name}.yaml")
    with cached_yaml():
        sim = simulate(
            config,
            SimParams(
                n=30,
                seed=3,
                aid_effect_pp=10,
                inattentive=0.1,
                too_fast=0.1,
                quitting=0.1,
                undeclared_bot=0.1,
            ),
            root=ROOT,
        )
    frame = sessions_to_frame(sim.records)
    cols = [
        "participant_id",
        "cell_id",
        "task_type",
        "item_id",
        "aided",
        "correct",
        "response_ms",
        "excluded",
    ]
    assert hashlib.sha256(frame[cols].to_csv(index=False).encode()).hexdigest()[:16] == digest
    assert (len(frame), int(frame["correct"].sum())) == (rows, correct)
    assert [
        round(float(x), 4) for x in analyze(frame, n_boot=200, seed=1)["estimate_pp"]
    ] == estimates


def test_the_secondary_model_says_when_it_pools_arms(tmp_path, capsys):
    from analysis.secondary import POOLED_NOTE, secondary_analysis
    from cli.__main__ import main

    config = arms_config()
    _, frame = sim_frame(config, 30, 5)
    assert secondary_analysis(frame)["note"].str.startswith(POOLED_NOTE).all()
    out = tmp_path / "sim.csv"
    assert (
        main(
            [
                "simulate",
                str(ARMS),
                "--n",
                "30",
                "--seed",
                "2",
                "--root",
                str(ROOT),
                "--out",
                str(out),
            ]
        )
        == 0
    )
    capsys.readouterr()
    assert main(["analyze", str(out), "--secondary", "--n-boot", "100"]) == 0
    assert "treats all aid arms together" in capsys.readouterr().out
    plain, _ = load_config(ROOT / "config/strategy_demo.yaml")
    with cached_yaml():
        frame = sessions_to_frame(simulate(plain, SimParams(n=30, seed=1), root=ROOT).records)
    assert not secondary_analysis(frame)["note"].str.contains("pooled").any()
