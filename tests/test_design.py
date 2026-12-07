"""Tests for engine/design.py and engine/assign.py."""

from collections import Counter
from pathlib import Path

import pytest
from pydantic import ValidationError

from engine.assign import AssignmentError, assign
from engine.config import StudyConfig, load_config
from engine.design import (
    DesignError,
    balance_report,
    build_cells,
    latin_square_orders,
    pattern_sequence,
)

ROOT = Path(__file__).resolve().parent.parent


def demo(name: str, **design_updates: object) -> StudyConfig:
    config, _ = load_config(ROOT / "config" / f"{name}.yaml")
    if design_updates:
        config = config.model_copy(
            update={"design": {**config.design.model_dump(), **design_updates}}
        )
    return config


def test_latin_square_for_three_tasks() -> None:
    assert latin_square_orders(("a", "b", "c")) == [
        ("a", "b", "c"),
        ("b", "c", "a"),
        ("c", "a", "b"),
    ]


def test_strategy_demo_has_18_cells_with_aided_and_unaided() -> None:
    config = demo("strategy_demo")
    cells = build_cells(config)
    assert len(cells) == 18
    assert [c.id for c in cells][:2] == ["c01", "c02"]
    assert len({(c.task_order, c.aided) for c in cells}) == 18
    for cell in cells:
        assert 1 <= len(cell.aided) < len(config.design.task_types)


def test_every_run_of_six_cells_is_balanced() -> None:
    config = demo("strategy_demo")
    cells = build_cells(config)
    tasks = config.design.task_types
    for start in (0, 6, 12):
        run = cells[start : start + 6]
        assert len({c.aided for c in run}) == 6
        assert sorted(Counter(c.task_order for c in run).values()) == [2, 2, 2]
        for task in tasks:
            assert sum(task in c.aided for c in run) == 3
        assert sum(c.first_block_aided for c in run) == 3


def test_pattern_sequence_pairs_each_pattern_with_its_complement() -> None:
    assert pattern_sequence(("a", "b", "c")) == [
        ("a",),
        ("b", "c"),
        ("b",),
        ("a", "c"),
        ("c",),
        ("a", "b"),
    ]
    assert pattern_sequence(("a", "b")) == [("a",), ("b",)]


def test_strategy_demo_is_balanced() -> None:
    config = demo("strategy_demo")
    report = balance_report(build_cells(config))
    assert report.n_cells == 18
    assert set(report.per_task) == set(config.design.task_types)
    for balance in report.per_task.values():
        assert balance.aided_cells == balance.unaided_cells == 9
        assert balance.position_counts == (6, 6, 6)
    assert report.first_block_aided_share == 0.5
    assert report.per_condition == {}


def test_hints_demo_conditions_alternate_evenly() -> None:
    config = demo("hints_demo")
    cells = build_cells(config)
    assert [c.condition for c in cells] == ["hint", "no_hint"]
    assert balance_report(cells).per_condition == {"hint": 1, "no_hint": 1}
    assert balance_report(cells).first_block_aided_share is None
    conditions = [assign(cells, n, config=config).cell.condition for n in range(10)]
    assert conditions == ["hint", "no_hint"] * 5


def test_cells_and_assignment_are_deterministic() -> None:
    config = demo("strategy_demo")
    assert build_cells(config) == build_cells(config)
    cells = build_cells(config)
    assert assign(cells, 7, config=config) == assign(cells, 7, config=config)
    assert assign(cells, 7, config=config).cell is cells[7]
    assert assign(cells, 25, config=config).cell is cells[7]  # 25 % 18


def test_fixed_task_order_keeps_one_order() -> None:
    cells = build_cells(demo("strategy_demo", task_order="fixed"))
    assert len(cells) == 6
    assert len({c.task_order for c in cells}) == 1


@pytest.mark.parametrize(
    "updates",
    [
        {"starting_condition": "aided"},
        {"starting_condition": "unaided"},
        {"condition_assignment": "balanced"},
        {"task_types": ("truth_chain",)},
    ],
)
def test_unsupported_within_settings_raise(updates: dict[str, object]) -> None:
    with pytest.raises(DesignError):
        build_cells(demo("strategy_demo", **updates))


@pytest.mark.parametrize(
    "updates",
    [
        {"starting_condition": "unaided"},
        {"condition_assignment": "balanced_per_task"},
        {"task_order": "latin_square", "task_types": ("anagram", "other")},
    ],
)
def test_unsupported_between_settings_raise(updates: dict[str, object]) -> None:
    with pytest.raises(DesignError):
        build_cells(demo("hints_demo", **updates))


def test_between_cells_say_which_condition_is_aided() -> None:
    hint, no_hint = build_cells(demo("hints_demo"))
    assert (hint.condition, hint.aided) == ("hint", ("anagram",))
    assert (no_hint.condition, no_hint.aided) == ("no_hint", ())


@pytest.mark.parametrize(
    "updates",
    [{"aided_condition": None}, {"aided_condition": "nope"}],
)
def test_between_design_needs_a_valid_aided_condition(updates: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        demo("hints_demo", **updates)


def test_within_design_rejects_aided_condition() -> None:
    with pytest.raises(ValidationError):
        demo("strategy_demo", aided_condition="hint")


def test_caps_are_enforced_in_live_mode() -> None:
    # Demo mode decides the cap by counting the sessions that still exist (see test_demo_cleanup).
    config = demo("strategy_demo").model_copy(update={"mode": "live"})
    cells = build_cells(config)
    last = config.caps.max_sessions - 1
    assert assign(cells, last, config=config).cell in cells
    with pytest.raises(AssignmentError, match="full"):
        assign(cells, config.caps.max_sessions, config=config)


def test_live_mode_refuses_condition_choice() -> None:
    config = demo("hints_demo").model_copy(update={"mode": "live"})
    cells = build_cells(config)
    with pytest.raises(AssignmentError, match="only allowed in mode: demo"):
        assign(cells, 0, config=config, chosen_condition="hint")
    assert assign(cells, 0, config=config).demo_chosen is False  # normal assignment still works


def test_demo_mode_accepts_condition_choice() -> None:
    config = demo("hints_demo")
    cells = build_cells(config)
    result = assign(cells, 0, config=config, chosen_condition="no_hint")
    assert result.demo_chosen is True
    assert result.cell.condition == "no_hint"
    assert assign(cells, 0, config=config).demo_chosen is False
    with pytest.raises(AssignmentError, match="unknown condition"):
        assign(cells, 0, config=config, chosen_condition="nope")


def test_condition_choice_refused_for_within_designs() -> None:
    config = demo("strategy_demo")
    with pytest.raises(AssignmentError, match="between"):
        assign(build_cells(config), 0, config=config, chosen_condition="aided")
