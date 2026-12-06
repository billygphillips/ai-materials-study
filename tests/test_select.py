"""Tests for engine/select.py."""

from pathlib import Path

import pytest

from engine.aids import Aid, load_aids
from engine.config import StudyConfig, load_config
from engine.design import build_cells
from engine.materials import load_items
from engine.select import SelectionError, select, select_aids, select_items

ROOT = Path(__file__).resolve().parent.parent


def load(name: str):
    config, _ = load_config(ROOT / "config" / f"{name}.yaml")
    items = load_items(ROOT / config.materials.problems)
    aids = load_aids(ROOT / config.materials.aid_library)
    return config, build_cells(config), items, aids


def with_design(config: StudyConfig, **updates: object) -> StudyConfig:
    return config.model_copy(update={"design": {**config.design.model_dump(), **updates}})


def with_checks(config: StudyConfig, **updates: object) -> StudyConfig:
    return config.model_copy(update={"checks": {**config.checks.model_dump(), **updates}})


def strategy_cells():
    return load("strategy_demo")


def hint_cell(condition: str):
    config, cells, items, aids = load("hints_demo")
    return config, next(c for c in cells if c.condition == condition), items, aids


def test_same_seed_same_selection_different_seed_differs() -> None:
    config, cells, items, aids = strategy_cells()
    first = select(config, cells[0], items, aids, 7)
    assert select(config, cells[0], items, aids, 7) == first
    assert select(config, cells[0], items, aids, 8) != first


def test_determinism_across_many_seeds_and_file_order() -> None:
    config, cells, items, aids = strategy_cells()
    for seed in range(50):
        a = select(config, cells[seed % 18], items, aids, seed)
        b = select(config, cells[seed % 18], tuple(reversed(items)), tuple(reversed(aids)), seed)
        assert a == b


def test_does_not_touch_global_random() -> None:
    import random

    config, cells, items, aids = strategy_cells()
    random.seed(123)
    expected = random.random()
    random.seed(123)
    select(config, cells[0], items, aids, 1)
    assert random.random() == expected


def test_all_18_cells_succeed_and_follow_the_cell() -> None:
    config, cells, items, aids = strategy_cells()
    assert len(cells) == 18
    for seed, cell in enumerate(cells):
        sel = select(config, cell, items, aids, seed)
        assert sel.cell_id == cell.id
        assert [b.task_type for b in sel.blocks] == list(cell.task_order)
        assert [b.aided for b in sel.blocks] == [t in cell.aided for t in cell.task_order]
        for b in sel.blocks:
            assert len(b.item_ids) == config.design.items_per_block


def test_no_repeats_and_practice_never_scored() -> None:
    config, cells, items, aids = strategy_cells()
    by_id = {i.item_id: i for i in items}
    for seed in range(100):
        sel = select(config, cells[seed % 18], items, aids, seed)
        scored = [i for b in sel.blocks for i in b.item_ids]
        assert len(scored) == len(set(scored))
        assert not set(scored) & set(sel.practice_item_ids)
        assert len(sel.practice_item_ids) == config.practice_items
        for pid in sel.practice_item_ids:
            assert by_id[pid].is_practice
        for b in sel.blocks:
            for iid in b.item_ids:
                item = by_id[iid]
                assert item.task_type == b.task_type
                assert not item.is_practice and not item.is_attention


def test_practice_items_zero_selects_none() -> None:
    config, cells, items, aids = strategy_cells()
    config = config.model_copy(update={"practice_items": 0})
    assert select(config, cells[0], items, aids, 1).practice_item_ids == ()


def test_practice_too_few_raises() -> None:
    config, cells, items, aids = strategy_cells()
    config = config.model_copy(update={"practice_items": 4})
    with pytest.raises(SelectionError, match="practice"):
        select_items(config, cells[0], items, 1)


def test_aided_blocks_get_one_strategy_of_right_task_type() -> None:
    config, cells, items, aids = strategy_cells()
    by_aid = {a.aid_id: a for a in aids}
    for seed in range(60):
        cell = cells[seed % 18]
        sel = select(config, cell, items, aids, seed)
        for b in sel.blocks:
            if b.aided:
                assert len(b.aid_ids) == 1
                aid = by_aid[b.aid_ids[0]]
                assert aid.task_type == b.task_type and aid.item_id is None
            else:
                assert b.aid_ids == ()


def test_attention_item_once_never_scored() -> None:
    config, cells, items, aids = strategy_cells()
    by_id = {i.item_id: i for i in items}
    seen_blocks = set()
    for seed in range(100):
        sel = select(config, cells[0], items, aids, seed)
        att = sel.attention
        assert att is not None
        assert by_id[att.item_id].is_attention
        scored = [i for b in sel.blocks for i in b.item_ids]
        assert att.item_id not in scored and att.item_id not in sel.practice_item_ids
        block = sel.blocks[att.block_index]
        assert 0 <= att.position <= len(block.item_ids)
        seen_blocks.add(att.block_index)
    assert seen_blocks == {0, 1, 2}


def test_attention_absent_when_disabled() -> None:
    config, cells, items, aids = strategy_cells()
    config = with_checks(config, attention_item=False)
    assert select(config, cells[0], items, aids, 1).attention is None


def test_attention_enabled_but_missing_raises() -> None:
    config, cells, items, aids = strategy_cells()
    no_att = tuple(i for i in items if not i.is_attention)
    with pytest.raises(SelectionError, match="is_attention"):
        select_items(config, cells[0], no_att, 1)


def test_too_few_items_names_task_type() -> None:
    config, cells, items, aids = strategy_cells()
    config = with_design(config, items_per_block=50)
    with pytest.raises(SelectionError, match="'truth_chain'"):
        select_items(config, cells[0], items, 1)


def test_missing_strategy_names_task_type() -> None:
    config, cells, items, aids = strategy_cells()
    fewer = tuple(a for a in aids if a.task_type != "swap_tracking")
    cell = next(c for c in cells if "swap_tracking" in c.aided)
    with pytest.raises(SelectionError, match="swap_tracking"):
        select(config, cell, items, fewer, 1)


def test_hint_condition_every_item_gets_its_own_hint() -> None:
    config, cell, items, aids = hint_cell("hint")
    by_aid = {a.aid_id: a for a in aids}
    for seed in range(30):
        sel = select(config, cell, items, aids, seed)
        assert len(sel.blocks) == 1
        block = sel.blocks[0]
        assert block.task_type == "anagram" and block.aided
        assert len(block.item_ids) == len(block.aid_ids) == config.design.items_per_block
        for item_id, aid_id in zip(block.item_ids, block.aid_ids, strict=True):
            assert by_aid[aid_id].item_id == item_id


def test_hints_demo_uses_all_eight_anagrams() -> None:
    config, cell, items, aids = hint_cell("hint")
    sel = select(config, cell, items, aids, 3)
    assert len(set(sel.blocks[0].item_ids)) == 8


def test_no_hint_condition_gets_none() -> None:
    config, cell, items, aids = hint_cell("no_hint")
    sel = select(config, cell, items, aids, 3)
    assert not sel.blocks[0].aided
    assert sel.blocks[0].aid_ids == ()


def test_missing_hint_raises() -> None:
    config, cell, items, aids = hint_cell("hint")
    fewer: tuple[Aid, ...] = tuple(a for a in aids if a.item_id != "an-01")
    with pytest.raises(SelectionError, match="an-01"):
        select(config, cell, items, fewer, 1)


def test_per_item_needs_item_ids() -> None:
    config, cell, items, aids = hint_cell("hint")
    with pytest.raises(SelectionError, match="block_item_ids"):
        select_aids(config, cell, aids, 1)


def test_selection_is_frozen_and_has_no_answer_keys() -> None:
    config, cells, items, aids = strategy_cells()
    sel = select(config, cells[0], items, aids, 1)
    with pytest.raises(Exception):  # noqa: B017 - pydantic frozen error
        sel.seed = 2  # type: ignore[misc]
    assert "answer" not in sel.model_dump_json()
