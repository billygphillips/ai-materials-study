"""Deterministic assignment of sessions to counterbalancing cells.

No database code here: the caller keeps the counter (the number of sessions allocated so far,
incomplete ones included) and passes it in.

Demo condition override (the rule, kept deliberately simple):
* Only `mode: demo` allows `chosen_condition`; `mode: live` always raises.
* Only between designs: the visitor picks one of `design.conditions` and gets the first cell
  with that condition. In a within design everyone gets both conditions, so there is nothing
  to choose and the request is refused with a clear error.
* The result is marked `demo_chosen: true` (excluded from analysis by `apply_exclusions`).
  The caller still counts such a session as allocated (it passes the same counter).

`cells` must come from `build_cells(config)` for the same `config`; they are not re-checked.
"""

from __future__ import annotations

from collections.abc import Sequence

from pydantic import Field

from engine.base import FrozenModel
from engine.config import StudyConfig
from engine.design import Cell


class AssignmentError(ValueError):
    """Assignment is refused (study full, or a condition choice is not allowed)."""


class Assignment(FrozenModel):
    cell: Cell = Field(description="The counterbalancing cell given to the session.")
    demo_chosen: bool = Field(
        default=False, description="True if a demo visitor chose the condition."
    )


def assign(
    cells: Sequence[Cell],
    counter: int,
    *,
    config: StudyConfig,
    chosen_condition: str | None = None,
) -> Assignment:
    """Give the session with this counter (0 for the first session) its cell."""
    if not cells:
        raise AssignmentError("there are no cells to assign")
    if counter < 0:
        raise AssignmentError("counter must not be negative")
    # In demo mode the cap is decided by counting the sessions that still exist (the demo
    # deletes old ones, see api/cleanup), and the counter only picks the cell: it keeps
    # growing after deletions, so it is not compared with the cap. Live: counter and cap agree.
    if config.mode == "live" and counter >= config.caps.max_sessions:
        raise AssignmentError(
            f"the study is full: {counter} sessions allocated, max_sessions is "
            f"{config.caps.max_sessions}"
        )
    if chosen_condition is None:
        return Assignment(cell=cells[counter % len(cells)])

    if config.mode != "demo":
        raise AssignmentError("choosing a condition is only allowed in mode: demo")
    if config.design.type != "between":
        raise AssignmentError(
            "choosing a condition is only supported in between designs; in a within design "
            "every participant gets both conditions"
        )
    for cell in cells:
        if cell.condition == chosen_condition:
            return Assignment(cell=cell, demo_chosen=True)
    known = ", ".join(c.condition or "" for c in cells)
    raise AssignmentError(f"unknown condition {chosen_condition!r}; choose one of: {known}")
