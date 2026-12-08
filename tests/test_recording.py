"""Tests for recording browser events and the honeypot in `advance`."""

from datetime import UTC, datetime, timedelta, timezone

import pytest
from session_builders import ROOT, T0, load, play

from engine.config import StudyConfig
from engine.state import (
    MAX_EVENTS_PER_STEP,
    MAX_HONEYPOT_CHARS,
    PayloadError,
    advance,
    make_state,
    public_state,
)


def with_checks(config: StudyConfig, **updates: object) -> StudyConfig:
    return config.model_copy(update={"checks": {**config.checks.model_dump(), **updates}})


def at_first_item(config: StudyConfig, cell):
    return play(config, cell, stop_after_items=0)


def submit(state, **extra):
    item = state.item(state.current_step.item_id)
    payload = {"option": item.answer, **extra}
    return advance(state, payload, revision=state.revision, now=T0 + timedelta(minutes=5))


def event(kind: str, seconds: int = 0) -> dict:
    return {"kind": kind, "at": T0 + timedelta(seconds=seconds)}


def test_events_and_honeypot_are_recorded_with_the_response() -> None:
    config, cells = load()
    state = at_first_item(config, cells[0])
    done = submit(state, events=[event("paste"), event("blur", 2)], honeypot="")
    response = done.responses[-1]
    assert [e.kind for e in response.events] == ["paste", "blur"]
    assert response.honeypot == ""
    assert response.events[0].at.utcoffset() == timedelta(0)


def test_iso_strings_are_accepted_and_naive_times_refused() -> None:
    config, cells = load()
    state = at_first_item(config, cells[0])
    ok = submit(state, events=[{"kind": "copy", "at": "2026-12-06T12:00:01+02:00"}])
    assert ok.responses[-1].events[0].at == datetime(2026, 12, 6, 10, 0, 1, tzinfo=UTC)
    with pytest.raises(PayloadError):
        submit(state, events=[{"kind": "copy", "at": datetime(2026, 12, 6, 12)}])
    with pytest.raises(PayloadError):
        submit(state, events=[{"kind": "copy", "at": "2026-12-06T12:00:01"}])
    with pytest.raises(PayloadError):
        submit(state, events=[{"kind": "keypress", "at": T0}])
    plus_two = timezone(timedelta(hours=2))
    aware = submit(state, events=[{"kind": "copy", "at": T0.astimezone(plus_two)}])
    assert aware.responses[-1].events[0].at.utcoffset() == timedelta(0)


def test_only_kinds_in_log_events_are_kept() -> None:
    config, cells = load()
    config = with_checks(config, log_events=("paste",))
    state = at_first_item(config, cells[0])
    done = submit(state, events=[event("paste"), event("blur"), event("copy")])
    assert [e.kind for e in done.responses[-1].events] == ["paste"]
    config = with_checks(config, log_events=())
    state = at_first_item(config, cells[0])
    assert submit(state, events=[event("paste")]).responses[-1].events == ()


def test_event_count_is_capped_and_the_overflow_counted() -> None:
    config, cells = load()
    state = at_first_item(config, cells[0])
    done = submit(state, events=[event("blur", i) for i in range(MAX_EVENTS_PER_STEP + 25)])
    response = done.responses[-1]
    assert len(response.events) == MAX_EVENTS_PER_STEP
    assert response.events_dropped == 25


def test_honeypot_is_cut_and_ignored_when_the_check_is_off() -> None:
    config, cells = load()
    state = at_first_item(config, cells[0])
    long = submit(state, honeypot="x" * 5000).responses[-1].honeypot
    assert long == "x" * MAX_HONEYPOT_CHARS
    off = with_checks(config, honeypot_field=False)
    state = at_first_item(off, cells[0])
    assert submit(state, honeypot="bot").responses[-1].honeypot is None


def test_honeypot_is_only_accepted_on_item_steps() -> None:
    config, cells = load()
    state = make_state(config, cells[0], 1, root=ROOT, now=T0)
    while state.current_step.kind != "practice":
        payload = {"consent": True} if state.current_step.kind == "consent" else {}
        state = advance(state, payload, revision=state.revision, now=T0)
    item = state.item(state.current_step.item_id)
    with pytest.raises(PayloadError):
        advance(state, {"option": item.answer, "honeypot": "x"}, revision=state.revision, now=T0)


def test_events_and_honeypot_never_appear_in_public_state() -> None:
    config, cells = load()
    state = at_first_item(config, cells[0])
    done = submit(state, events=[event("paste")], honeypot="sneaky-bot-text")
    for s in (state, done):
        public = public_state(s)
        assert "sneaky-bot-text" not in public.model_dump_json()
        # What was recorded has no field. The state does carry the study's settings, so the
        # client knows what to send: which event kinds are logged and whether there is a
        # honeypot (a yes or no), never a recorded value.
        fields = type(public).model_fields  # from the class (Pydantic deprecates the instance)
        assert "events" not in fields and "honeypot" not in fields
        assert public.honeypot_field in (None, True, False)


def test_retry_with_datetime_events_is_recognised() -> None:
    config, cells = load()
    state = at_first_item(config, cells[0])
    item = state.item(state.current_step.item_id)
    payload = {"option": item.answer, "events": [event("paste")], "honeypot": ""}
    now = T0 + timedelta(minutes=5)
    done = advance(state, payload, revision=state.revision, now=now)
    again = advance(done, payload, revision=state.revision, now=now)
    assert again is done
