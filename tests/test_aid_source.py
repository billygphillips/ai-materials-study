"""The aid source (ai, human, generic, none) is frozen, recorded on every response and hidden."""

import json
import shutil
from datetime import timedelta
from pathlib import Path

import pytest
from alembic import command
from sqlalchemy import inspect, select, text
from sqlalchemy.orm import Session

from api import repository as repo
from api.db import make_engine
from api.models import ResponseRow
from engine.provenance import provenance
from engine.state import advance, make_state, public_state
from tests.session_builders import ROOT, T0, load, play
from tests.test_repository import NOW, alembic_config
from tests.test_state import payload_for


def library_with_source(tmp_path: Path, name: str, source: str) -> Path:
    """A copy of the repo materials whose aid library has every aid set to `source`."""
    config, _ = load(name)
    for rel in (
        config.materials.problems,
        config.materials.aid_library,
        config.materials.worked_examples,
    ):
        if rel:
            (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / rel, tmp_path / rel)
    path = tmp_path / config.materials.aid_library
    rows = [json.loads(x) for x in path.read_text().splitlines() if x.strip()]
    path.write_text("".join(json.dumps({**r, "source": source}) + "\n" for r in rows))
    return tmp_path


@pytest.mark.parametrize("source", ["ai", "human", "generic", "none"])
@pytest.mark.parametrize("name", ["strategy_demo", "hints_demo"])
def test_aided_responses_carry_the_aid_source_and_unaided_say_none(
    tmp_path: Path, name: str, source: str
) -> None:
    root = library_with_source(tmp_path, name, source)
    config, cells = load(name)
    state = make_state(config, cells[0], 1, root=root, now=T0)
    assert {a.source for a in state.aids} == {source}  # frozen into the session
    assert provenance(state).aid_sources == (source,)
    final = play(config, cells[0], state=state)
    scored = [r for r in final.responses if r.step_kind == "item" and not r.is_attention]
    aided = [r for r in scored if r.aided]
    unaided = [r for r in scored if not r.aided]
    assert aided
    assert {r.aid_source for r in aided} == {source}
    assert {r.aid_source for r in unaided} <= {"none"}
    if name == "strategy_demo":
        assert unaided  # every cell has unaided tasks as well
    # The attention item looks like its block's other items: same aid source if aided.
    for r in final.responses:
        if r.is_attention:
            assert r.aid_source == (source if r.aided else "none")
    # Practice and consent responses saw no aid.
    others = [r for r in final.responses if r.is_practice or r.block_index is None]
    assert {r.aid_source for r in others} == {"none"}


def test_demo_library_responses_are_ai() -> None:
    config, cells = load("strategy_demo")
    final = play(config, cells[0])
    assert {
        r.aid_source for r in final.responses if r.step_kind in ("aid", "item") and r.aided
    } == {"ai"}


def test_public_state_never_exposes_the_source() -> None:
    for name in ("strategy_demo", "hints_demo"):
        config, cells = load(name)
        state = make_state(config, cells[0], 1, root=ROOT, now=T0)
        clock = state.step_shown_at
        seen_aid = False
        while state.status == "in_progress":
            public = json.dumps(public_state(state).model_dump(mode="json"))
            assert "source" not in public  # participants see only the aid label
            seen_aid = seen_aid or '"aid_text": "' in public
            clock += timedelta(seconds=10)
            state = advance(state, payload_for(state), now=clock, revision=state.revision)
        assert seen_aid


def test_aid_source_is_stored_on_response_rows(tmp_path: Path, monkeypatch) -> None:
    url = f"sqlite:///{tmp_path / 'r.db'}"
    command.upgrade(alembic_config(url, monkeypatch), "head")
    engine = make_engine(url)
    config, cells = load("strategy_demo")
    final = play(config, cells[0])
    with Session(engine) as db, db.begin():
        study = repo.create_study(db, config, root=ROOT, now=NOW)
        row, _ = repo.create_session(
            db,
            study,
            final,
            participant_id="p1",
            experiment_id="e",
            participant_type="human",
            now=NOW,
        )
        session_id = row.id
    with Session(engine) as db:
        rows = db.scalars(select(ResponseRow).where(ResponseRow.session_id == session_id)).all()
        assert len(rows) == len(final.responses)
        by_step = {r.step_index: r.aid_source for r in rows}
        assert by_step == {r.step_index: r.aid_source for r in final.responses}
        assert {r.aid_source for r in rows if r.kind in ("aid", "item") and r.aided} == {"ai"}
        assert {r.aid_source for r in rows if r.kind == "item" and r.aided is False} == {"none"}
        assert db.scalar(text("select count(*) from responses where aid_source is null")) == 0


def test_migration_0004_adds_and_drops_the_column(tmp_path: Path, monkeypatch) -> None:
    url = f"sqlite:///{tmp_path / 'm.db'}"
    cfg = alembic_config(url, monkeypatch)
    command.upgrade(cfg, "0003")
    command.upgrade(cfg, "0004")
    cols = {c["name"] for c in inspect(make_engine(url)).get_columns("responses")}
    assert "aid_source" in cols
    command.downgrade(cfg, "0003")
    cols = {c["name"] for c in inspect(make_engine(url)).get_columns("responses")}
    assert "aid_source" not in cols


def test_before_block_items_take_the_source_of_their_blocks_aid(tmp_path: Path) -> None:
    """Under before_block the item steps carry no aid id; the block's aid is the one shown."""
    root = library_with_source(tmp_path, "strategy_demo", "ai")
    path = root / "aids" / "demo_strategies_v1.jsonl"
    rows = [json.loads(x) for x in path.read_text().splitlines() if x.strip()]
    kinds = ("ai", "human", "generic", "none")
    path.write_text(
        "".join(json.dumps({**r, "source": kinds[i % 4]}) + "\n" for i, r in enumerate(rows))
    )
    config, cells = load("strategy_demo")
    config = config.model_copy(
        update={"materials": config.materials.model_copy(update={"aid_display": "before_block"})}
    )
    seen: set[str] = set()
    for seed in range(1, 6):
        state = make_state(config, cells[0], seed, root=root, now=T0)
        aid_sources = {a.aid_id: a.source for a in state.aids}
        final = play(config, cells[0], state=state)
        for r in final.responses:
            block = final.selection.blocks[r.block_index] if r.block_index is not None else None
            if r.step_kind == "item" and r.aided:  # the attention item included
                assert r.aid_source == aid_sources[block.aid_ids[0]]
                seen.add(r.aid_source)
            elif r.step_kind == "aid":
                assert r.aid_source == aid_sources[block.aid_ids[0]]
            else:  # example, practice, unaided items and the rest
                assert r.aid_source == "none", (r.step_kind, r.is_attention)
    assert len(seen) > 1  # different sources really were exercised


def test_study_row_file_hashes_are_refreshed(tmp_path: Path, monkeypatch) -> None:
    url = f"sqlite:///{tmp_path / 's.db'}"
    command.upgrade(alembic_config(url, monkeypatch), "head")
    engine = make_engine(url)
    config, _ = load("strategy_demo")
    other = library_with_source(tmp_path / "copy", "strategy_demo", "human")
    with Session(engine) as db, db.begin():
        old = repo.create_study(db, config, root=ROOT, now=NOW).aid_library_sha256
    with Session(engine) as db, db.begin():
        study = repo.create_study(db, config, root=other, now=NOW)  # same config, new file
        assert study.aid_library_sha256 != old
        assert study.aid_library_sha256 == repo._sha256_file(other / config.materials.aid_library)
    with Session(engine) as db:
        assert db.scalar(text("select count(*) from studies")) == 1
