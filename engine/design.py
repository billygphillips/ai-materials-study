"""Counterbalancing cells and the balance report.

A *cell* is one combination of the things we vary on purpose across participants. Each new
participant is given one cell (see `engine/assign.py`), and cycling through all the cells
evenly is what keeps the design balanced.

Within design (everyone sees aided and unaided tasks):
    cells = task orders x aid patterns
    * Task orders come from a cyclic Latin square: the first order is the config's
      `task_types`, and each next order moves the first task to the end. With
      [A, B, C] that gives ABC, BCA, CAB. Every task type appears in every position
      exactly once, so no task is always first (or last). `task_order: fixed` keeps only
      the first order.
    * An aid pattern is the set of task types that get the aid. Every pattern has at least
      one aided and at least one unaided task type, otherwise a participant would have no
      within-person comparison. With 3 task types there are 2^3 - 2 = 6 patterns.
    * Whether the first block is aided follows from order and pattern; it is not crossed
      in again.
    3 task types: 3 orders x 6 patterns = 18 cells.

Cell order (why the ids are not simply "all patterns for order 1, then order 2"): studies stop
early and participants drop out, so a partial cycle must stay balanced too. The cells are
therefore interleaved. The pattern sequence puts each pattern next to its complement (the
tasks it leaves out): [A], [B,C], [B], [A,C], [C], [A,B]. Each adjacent pair aids every task
once. Walk the sequence with the orders rotated one step per run: in run r, position k gets
order (k + r) mod n_orders. Every run of 6 consecutive cells (c01-c06, c07-c12, ...) has all
6 patterns once, each order twice, each task aided 3 times and the first block aided 3
times; over all 3 runs each (order, pattern) pair appears exactly once. For other task
counts the rule is the same: take the patterns smallest first, emit each one followed by its
complement, skipping any already emitted.

Between design: one cell per condition name (for example hint, no_hint). The cell of
`design.aided_condition` has every task type in `aided`; the others have none.

Cells must always come from `build_cells(config)` for the config in use.

Config combinations that are not supported raise `DesignError` instead of being ignored.
"""

from __future__ import annotations

from itertools import combinations

from pydantic import Field

from engine.base import FrozenModel
from engine.config import Design, StudyConfig


class DesignError(ValueError):
    """The design cannot be turned into cells (unsupported or impossible settings)."""


class Cell(FrozenModel):
    id: str = Field(description="Stable cell id such as c07; the order of cells never changes.")
    task_order: tuple[str, ...] = Field(description="Task types in the order the blocks appear.")
    aided: tuple[str, ...] = Field(
        description="Task types shown with the aid. Between designs: all task types for the "
        "aided condition, none for the others."
    )
    condition: str | None = Field(
        default=None, description="Condition name (between designs only); null for within."
    )

    @property
    def first_block_aided(self) -> bool:
        return self.task_order[0] in self.aided


class TaskBalance(FrozenModel):
    aided_cells: int = Field(description="Number of cells in which this task type is aided.")
    unaided_cells: int = Field(description="Number of cells in which it is unaided.")
    position_counts: tuple[int, ...] = Field(
        description="Entry i is how many cells put this task type in block position i+1."
    )


class BalanceReport(FrozenModel):
    n_cells: int = Field(description="Total number of cells.")
    per_task: dict[str, TaskBalance] = Field(
        description="Per task type: how often aided and in which positions (within designs)."
    )
    first_block_aided_share: float | None = Field(
        description="Share of cells whose first block is aided; null for between designs."
    )
    per_condition: dict[str, int] = Field(
        description="Number of cells per condition (between designs); empty for within."
    )


def latin_square_orders(task_types: tuple[str, ...]) -> list[tuple[str, ...]]:
    """Cyclic Latin square: row i is the task types rotated left by i."""
    n = len(task_types)
    return [task_types[i:] + task_types[:i] for i in range(n)]


def aid_patterns(task_types: tuple[str, ...]) -> list[tuple[str, ...]]:
    """Every non-empty, non-full subset of the task types, smallest first, in config order."""
    n = len(task_types)
    return [subset for size in range(1, n) for subset in combinations(task_types, size)]


def pattern_sequence(task_types: tuple[str, ...]) -> list[tuple[str, ...]]:
    """Aid patterns with each one followed by its complement (see the module docstring)."""
    sequence: list[tuple[str, ...]] = []
    for pattern in aid_patterns(task_types):
        if pattern in sequence:
            continue
        sequence.append(pattern)
        complement = tuple(t for t in task_types if t not in pattern)
        if complement not in sequence:
            sequence.append(complement)
    return sequence


def _check_supported(design: Design) -> None:
    if design.type == "within":
        if design.condition_assignment != "balanced_per_task":
            raise DesignError(
                "a within design needs condition_assignment: balanced_per_task "
                f"(got {design.condition_assignment})"
            )
        if design.starting_condition != "balanced":
            raise DesignError(
                "only starting_condition: balanced is supported "
                f"(got {design.starting_condition}); the starting condition follows from "
                "task order and aid pattern"
            )
        if len(design.task_types) < 2:
            raise DesignError(
                "a within design needs at least 2 task types to have aided and unaided"
            )
    else:
        if design.condition_assignment != "balanced":
            raise DesignError(
                "a between design needs condition_assignment: balanced "
                f"(got {design.condition_assignment})"
            )
        if design.starting_condition != "balanced":
            raise DesignError(
                "starting_condition has no meaning in a between design "
                f"(got {design.starting_condition}); use balanced"
            )
        if design.task_order == "latin_square" and len(design.task_types) > 1:
            raise DesignError(
                "task_order: latin_square is not supported in a between design with several "
                "task types; use fixed"
            )


def build_cells(config: StudyConfig) -> tuple[Cell, ...]:
    """Build the counterbalancing cells. Same config, same cells, same ids, every time."""
    design = config.design
    _check_supported(design)
    task_types = design.task_types
    cells: list[Cell] = []
    if design.type == "between":
        assert design.conditions is not None  # guaranteed by the Design model
        for i, condition in enumerate(design.conditions):
            aided = task_types if condition == design.aided_condition else ()
            cells.append(
                Cell(id=f"c{i + 1:02d}", task_order=task_types, aided=aided, condition=condition)
            )
        return tuple(cells)

    orders = (
        latin_square_orders(task_types) if design.task_order == "latin_square" else [task_types]
    )
    sequence = pattern_sequence(task_types)
    for run in range(len(orders)):
        for k, pattern in enumerate(sequence):
            order = orders[(k + run) % len(orders)]
            cells.append(Cell(id=f"c{len(cells) + 1:02d}", task_order=order, aided=pattern))
    return tuple(cells)


def balance_report(cells: tuple[Cell, ...] | list[Cell]) -> BalanceReport:
    """Plain-data summary of how balanced the cells are (a dashboard can show it later)."""
    per_task: dict[str, TaskBalance] = {}
    per_condition: dict[str, int] = {}
    within = [c for c in cells if c.condition is None]
    if within:
        for task in within[0].task_order:
            aided = sum(task in c.aided for c in within)
            positions = tuple(
                sum(c.task_order[i] == task for c in within)
                for i in range(len(within[0].task_order))
            )
            per_task[task] = TaskBalance(
                aided_cells=aided, unaided_cells=len(within) - aided, position_counts=positions
            )
    for c in cells:
        if c.condition is not None:
            per_condition[c.condition] = per_condition.get(c.condition, 0) + 1
    share = sum(c.first_block_aided for c in within) / len(within) if within else None
    return BalanceReport(
        n_cells=len(cells),
        per_task=per_task,
        first_block_aided_share=share,
        per_condition=per_condition,
    )
