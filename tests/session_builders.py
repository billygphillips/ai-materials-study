"""Helpers that walk a session with chosen timings, events and answers.

Used by the recording and quality tests, so a crafted session reads as one call:
`play(config, cell, seconds=1.0, honeypot="x")`.
"""

from datetime import UTC, datetime, timedelta
from pathlib import Path

from engine.config import StudyConfig, load_config
from engine.design import Cell, build_cells
from engine.state import SessionState, advance, make_state

ROOT = Path(__file__).resolve().parent.parent
T0 = datetime(2026, 12, 6, 12, 0, tzinfo=UTC)
# Human-looking times: well above 3 s and varied (coefficient of variation about 0.5).
CLEAN_SECONDS = [12.0, 25.0, 8.0, 40.0, 15.0, 31.0, 19.0]


def load(name: str = "strategy_demo") -> tuple[StudyConfig, tuple[Cell, ...]]:
    config, _ = load_config(ROOT / "config" / f"{name}.yaml")
    return config, build_cells(config)


def _pick(value, index: int):
    """A single value for every item, or a list used by item position (repeating)."""
    return value[index % len(value)] if isinstance(value, (list, tuple)) else value


def comprehension_payload(state: SessionState) -> dict:
    check = state.config.flow.comprehension_check
    return {"answers": {q.id: q.answer for q in check.questions}}


def play(
    config: StudyConfig,
    cell: Cell,
    *,
    seed: int = 1,
    seconds: float | list[float] = CLEAN_SECONDS,
    correct: bool | list[bool] = True,
    attention_correct: bool = True,
    events: dict[int, list[str]] | None = None,
    honeypot: str | None = None,
    skew_items: frozenset[int] = frozenset(),
    stop_after_items: int | None = None,
    state: SessionState | None = None,
) -> SessionState:
    """Walk a session to the end (or stop before item number `stop_after_items`).

    Item steps are numbered from 0 in the order shown (the attention item included).
    `seconds` and `correct` are one value or a list by item number. `events` maps an item
    number to event kinds to send with that item. `skew_items` are item numbers whose submit
    time is before the step was shown (a clock that went backwards). Other steps take 5 s.
    """
    state = state or make_state(config, cell, seed, root=ROOT, now=T0)
    clock = state.step_shown_at
    item_no = 0
    while state.status == "in_progress":
        step = state.current_step
        if step.kind == "item" and stop_after_items == item_no:
            break
        payload: dict = {}
        if step.kind in ("practice", "item"):
            item = state.item(step.item_id)
            wrong = next(o.id for o in item.options if o.id != item.answer)
            ok = attention_correct if step.is_attention else _pick(correct, item_no)
            payload = {"option": item.answer if ok else wrong}
        if step.kind == "item":
            if honeypot is not None:
                payload["honeypot"] = honeypot
            if events and item_no in events:
                payload["events"] = [
                    {"kind": kind, "at": clock + timedelta(seconds=1)} for kind in events[item_no]
                ]
            dt = timedelta(seconds=-1 if item_no in skew_items else _pick(seconds, item_no))
            item_no += 1
        else:
            dt = timedelta(seconds=5)
            payload = {
                "consent": {"consent": True},
                "comprehension": comprehension_payload(state)
                if step.kind == "comprehension"
                else {},
                "recall": {"text": "some recall"},
                "final": {"text": "no"},
            }.get(step.kind, payload)
        clock += dt
        state = advance(state, payload, revision=state.revision, now=clock)
    return state
