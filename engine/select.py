"""Seeded selection of items and aids for one session.

Given the study config, the session's counterbalancing cell and a seed, this module decides
which puzzles and which aids the participant gets. It does not run the session (that is the
state machine) and does not score anything.

What the result contains (`Selection`): ids only. The state machine loads the items and aids
it needs by id when it freezes the session. Ids keep the result small, easy to store and
compare, and free of answer keys.

Seeding: every function builds its own `random.Random` objects from the seed and a fixed
label ("items", "practice", "attention", "aids"). The global `random` module is never used.
Separate labelled streams mean that, for example, changing the aid library does not change
which puzzles are picked. The same config, cell and seed always give the same `Selection`.

Rules:
* Scored items for a block come from items of the block's task type that are neither practice
  nor attention items, picked without repeats, in a random order.
* Practice items come only from `is_practice` items of the design's task types, so they can
  never also be scored items.
* The attention item (if `checks.attention_item`) is one `is_attention` item. It is placed in
  a seeded block at a seeded position and is shown in addition to the block's scored items.
  It is never part of `item_ids`.
* The attention item looks like the other items of its block: it gets the block's aid (general
  aids) or its own aid (per_item: an aid whose `item_id` is the attention item's id), and no
  more options than the block's items have (see `_attention_option_ids`).
* General aids (`aid_selection: random_within_task`; the strategy demo): one aid per aided
  block, from aids without `item_id` whose `task_type` matches.
* Item-specific aids (`aid_selection: per_item`; the hints demo): in an aided block every
  selected item gets the aid whose `item_id` is that item's id, listed in the same order as
  the block's `item_ids`.
* Aid arms (`config.arms`): the cell names the arm of every block, and an aided block takes
  its aid from that arm's own library (`arm_aids`, arm name to aids). The random streams are
  the same ones, so a study without arms selects exactly as before.
"""

from __future__ import annotations

import random
from collections.abc import Mapping, Sequence

from pydantic import Field

from engine.aids import Aid
from engine.base import FrozenModel
from engine.config import StudyConfig
from engine.design import Cell
from engine.materials import Item


class SelectionError(ValueError):
    """The materials or cell cannot give the selection the config asks for."""


class BlockSelection(FrozenModel):
    task_type: str = Field(description="Task type of the block.")
    aided: bool = Field(description="True if the block is shown with an aid.")
    item_ids: tuple[str, ...] = Field(
        description="Scored items in display order (the attention item is not among them)."
    )
    aid_ids: tuple[str, ...] = Field(
        description="Empty if unaided. General aids: one id for the whole block. Item-specific "
        "aids: one id per item, in the same order as item_ids."
    )
    arm: str | None = Field(
        default=None,
        description="Aid arm of the block (`no_aid` for an unaided block) in a study with aid "
        "arms; null in a study without arms.",
    )


class AttentionPlacement(FrozenModel):
    item_id: str = Field(description="The attention item. Never a scored puzzle.")
    block_index: int = Field(ge=0, description="Index of the block (0-based, in cell order).")
    position: int = Field(
        ge=0,
        description="Where it appears among the block's displayed items (0-based): it is "
        "inserted before the scored item now at this position, or last if equal to the number "
        "of scored items.",
    )
    option_ids: tuple[str, ...] = Field(
        description="Ids of the attention item's options that are shown, in the item's own "
        "order. The block's items set the layout: when the item has more options than the "
        "block's items, distractors are dropped (seeded), the correct option is always kept; "
        "it never gets more options than it has."
    )
    aid_id: str | None = Field(
        default=None,
        description="Aid shown with the attention item: the block's aid (general aids) or the "
        "aid whose item_id is the attention item's id (per_item aids). Null in an unaided block. "
        "Only the block's aid_display decides whether it is shown (as the aid step, on the "
        "item, or both).",
    )


class Selection(FrozenModel):
    cell_id: str
    seed: int
    practice_item_ids: tuple[str, ...]
    blocks: tuple[BlockSelection, ...] = Field(description="One per block, in the cell's order.")
    attention: AttentionPlacement | None = Field(
        description="Null if checks.attention_item is false."
    )


class ItemPick(FrozenModel):
    """Result of `select_items`."""

    practice_item_ids: tuple[str, ...]
    block_item_ids: tuple[tuple[str, ...], ...] = Field(description="Per block, in cell order.")
    attention: AttentionPlacement | None


def _check_cell(config: StudyConfig, cell: Cell) -> None:
    if set(cell.task_order) != set(config.design.task_types) or len(cell.task_order) != len(
        config.design.task_types
    ):
        raise SelectionError(
            f"cell {cell.id} task order {list(cell.task_order)} does not match the design's "
            f"task types {list(config.design.task_types)}"
        )


def select_items(config: StudyConfig, cell: Cell, items: Sequence[Item], seed: int) -> ItemPick:
    """Pick practice, scored and attention items. Raises SelectionError if materials fall short."""
    _check_cell(config, cell)
    design = config.design
    by_id = sorted(items, key=lambda item: item.item_id)  # stable regardless of file order

    # Scored items, block by block.
    rng = random.Random(f"{seed}:items")
    blocks: list[tuple[str, ...]] = []
    for task_type in cell.task_order:
        pool = [
            i
            for i in by_id
            if i.task_type == task_type and not i.is_practice and not i.is_attention
        ]
        if len(pool) < design.items_per_block:
            raise SelectionError(
                f"task type '{task_type}' has {len(pool)} scored items but items_per_block "
                f"is {design.items_per_block}"
            )
        blocks.append(tuple(i.item_id for i in rng.sample(pool, design.items_per_block)))

    # Practice items: only is_practice items of the design's task types.
    practice: tuple[str, ...] = ()
    if config.practice_items > 0:
        pool = [i for i in by_id if i.is_practice and i.task_type in design.task_types]
        if len(pool) < config.practice_items:
            raise SelectionError(
                f"there are {len(pool)} practice items for task types "
                f"{list(design.task_types)} but practice_items is {config.practice_items}"
            )
        practice_rng = random.Random(f"{seed}:practice")
        practice = tuple(i.item_id for i in practice_rng.sample(pool, config.practice_items))

    # Attention item.
    attention: AttentionPlacement | None = None
    if config.checks.attention_item:
        pool = [i for i in by_id if i.is_attention]
        if not pool:
            raise SelectionError(
                "checks.attention_item is true but the materials contain no item with "
                "is_attention: true"
            )
        attention_rng = random.Random(f"{seed}:attention")
        chosen = attention_rng.choice(pool)
        block_index = attention_rng.randrange(len(blocks))
        position = attention_rng.randint(0, len(blocks[block_index]))
        attention = AttentionPlacement(
            item_id=chosen.item_id,
            block_index=block_index,
            position=position,
            option_ids=_attention_option_ids(chosen, blocks[block_index], by_id, seed),
        )

    return ItemPick(practice_item_ids=practice, block_item_ids=tuple(blocks), attention=attention)


def _attention_option_ids(
    attention: Item, block_item_ids: Sequence[str], items: Sequence[Item], seed: int
) -> tuple[str, ...]:
    """Options of the attention item to show, so that it has as many as the block's items.

    The target is the most common option count among the block's scored items (a tie goes to
    the first item's count). The item is never given options it does not have, and its correct
    option is always kept. Own RNG label, so no other choice changes.
    """
    by_id = {i.item_id: i for i in items}
    counts = [len(by_id[i].options) for i in block_item_ids]
    target = max(counts, key=lambda c: (counts.count(c), -counts.index(c)))
    options = [o.id for o in attention.options]
    if len(options) <= target:
        return tuple(options)
    distractors = [o for o in options if o != attention.answer]
    keep = set(random.Random(f"{seed}:attention_options").sample(distractors, target - 1))
    keep.add(attention.answer)
    return tuple(o for o in options if o in keep)


def select_aids(
    config: StudyConfig,
    cell: Cell,
    aids: Sequence[Aid],
    seed: int,
    *,
    block_item_ids: Sequence[Sequence[str]] | None = None,
    arm_aids: Mapping[str, Sequence[Aid]] | None = None,
) -> tuple[tuple[str, ...], ...]:
    """Aid ids per block, in cell order (an empty tuple for an unaided block).

    `random_within_task`: one general aid per aided block.
    `per_item`: one item-specific aid per selected item; needs `block_item_ids` (from
    `select_items`).
    With aid arms, `arm_aids` maps each aid arm to its library and an aided block draws from
    the library of its cell's arm (`aids` is then ignored).
    """
    _check_cell(config, cell)
    if config.arms is not None and arm_aids is None:
        raise SelectionError("the study has aid arms: pass arm_aids (arm name to its aids)")
    by_id = sorted(aids, key=lambda aid: aid.aid_id)
    rng = random.Random(f"{seed}:aids")
    per_item = config.materials.aid_selection == "per_item"
    if per_item and block_item_ids is None:
        raise SelectionError("aid_selection is per_item: pass block_item_ids from select_items")
    result: list[tuple[str, ...]] = []
    for index, task_type in enumerate(cell.task_order):
        if task_type not in cell.aided:
            result.append(())
            continue
        if arm_aids is not None:
            by_id = _arm_pool(arm_aids, cell, task_type)
        if per_item:
            assert block_item_ids is not None
            chosen: list[str] = []
            for item_id in block_item_ids[index]:
                candidates = [a for a in by_id if a.item_id == item_id and a.task_type == task_type]
                if not candidates:
                    raise SelectionError(
                        f"no aid for item '{item_id}' (task type '{task_type}') in the aid library"
                    )
                chosen.append(rng.choice(candidates).aid_id)
            result.append(tuple(chosen))
        else:
            general = [a for a in by_id if a.item_id is None and a.task_type == task_type]
            if not general:
                raise SelectionError(
                    f"task type '{task_type}' has no general aid in the aid library"
                )
            result.append((rng.choice(general).aid_id,))
    return tuple(result)


def _arm_pool(arm_aids: Mapping[str, Sequence[Aid]], cell: Cell, task_type: str) -> list[Aid]:
    """The aids of the arm that the cell gives to this task type, sorted by id."""
    arm = cell.arm_for(task_type)
    if arm is None or arm not in arm_aids:
        raise SelectionError(f"cell {cell.id} has no aid arm for task type '{task_type}'")
    return sorted(arm_aids[arm], key=lambda aid: aid.aid_id)


def _attention_aid_id(
    config: StudyConfig,
    block: BlockSelection,
    attention: AttentionPlacement,
    aids: Sequence[Aid],
    seed: int,
) -> str | None:
    """The aid that goes with the attention item, so it looks like the block's other items.

    With aid arms `aids` must be the library of the block's arm."""
    if not block.aided:
        return None
    if config.materials.aid_selection != "per_item":
        return block.aid_ids[0]
    candidates = sorted(a.aid_id for a in aids if a.item_id == attention.item_id)
    if not candidates:
        raise SelectionError(
            f"no aid for the attention item '{attention.item_id}' in the aid library "
            "(aid_selection is per_item, so it needs an aid with that item_id)"
        )
    return random.Random(f"{seed}:attention_aid").choice(candidates)


def select(
    config: StudyConfig,
    cell: Cell,
    items: Sequence[Item],
    aids: Sequence[Aid],
    seed: int,
    *,
    arm_aids: Mapping[str, Sequence[Aid]] | None = None,
) -> Selection:
    """The whole selection for one session, ready for the state machine to freeze.

    A study with aid arms passes `arm_aids` (arm name to that arm's aids)."""
    pick = select_items(config, cell, items, seed)
    aid_ids = select_aids(
        config, cell, aids, seed, block_item_ids=pick.block_item_ids, arm_aids=arm_aids
    )
    blocks = tuple(
        BlockSelection(
            task_type=task_type,
            aided=task_type in cell.aided,
            item_ids=pick.block_item_ids[i],
            aid_ids=aid_ids[i],
            arm=cell.arm_for(task_type),
        )
        for i, task_type in enumerate(cell.task_order)
    )
    attention = pick.attention
    if attention is not None:
        block = blocks[attention.block_index]
        pool = arm_aids[block.arm] if arm_aids is not None and block.aided else aids
        attention = attention.model_copy(
            update={"aid_id": _attention_aid_id(config, block, attention, pool, seed)}
        )
    return Selection(
        cell_id=cell.id,
        seed=seed,
        practice_item_ids=pick.practice_item_ids,
        blocks=blocks,
        attention=attention,
    )
