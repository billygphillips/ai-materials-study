"""The material cache (#55): the same states with and without it, and no file read at a start."""

import hashlib
import tracemalloc
from pathlib import Path

import pytest

from engine.config import load_config
from engine.design import build_cells
from engine.state import StartError, make_state
from engine.study_materials import MaterialsCache, load_study_materials
from tests.session_builders import ROOT, T0

STUDIES = ["strategy_demo", "hints_demo", "arms_demo"]


def config_of(name: str):
    return load_config(ROOT / "config" / f"{name}.yaml")[0]


@pytest.mark.parametrize("name", STUDIES)
def test_states_are_identical_with_and_without_the_cache(name: str) -> None:
    config = config_of(name)
    materials = load_study_materials(config, ROOT)
    for cell in build_cells(config):
        for seed in (1, 2, 3):
            plain = make_state(config, cell, seed, root=ROOT, now=T0)
            cached = make_state(config, cell, seed, root=ROOT, now=T0, materials=materials)
            assert cached == plain
            # Frozen content and hashes, spelled out (equality already covers them).
            assert cached.model_dump_json() == plain.model_dump_json()
            assert cached.problems_sha256 == plain.problems_sha256


def test_the_hashes_are_those_of_the_files() -> None:
    config = config_of("strategy_demo")
    materials = load_study_materials(config, ROOT)
    problems = (ROOT / config.materials.problems).read_bytes()
    assert materials.problems_sha256 == hashlib.sha256(problems).hexdigest()
    examples = (ROOT / config.materials.worked_examples).read_bytes()
    assert materials.examples_sha256 == hashlib.sha256(examples).hexdigest()


def test_a_start_with_the_cache_reads_no_file(monkeypatch: pytest.MonkeyPatch) -> None:
    config = config_of("arms_demo")
    cell = build_cells(config)[0]
    materials = load_study_materials(config, ROOT)

    def refuse(*args, **kwargs):
        raise AssertionError("a session start read a file")

    monkeypatch.setattr(Path, "read_bytes", refuse)
    monkeypatch.setattr(Path, "read_text", refuse)
    monkeypatch.setattr(Path, "open", refuse)
    state = make_state(config, cell, 5, root=ROOT, now=T0, materials=materials)
    assert state.items


def test_the_launch_guard_still_applies_with_the_cache() -> None:
    # A live study with the demo's invented materials is refused, cache or not.
    config = config_of("strategy_demo")
    live = config.model_copy(update={"mode": "live"})
    materials = load_study_materials(live, ROOT)
    with pytest.raises(StartError):
        make_state(live, build_cells(live)[0], 1, root=ROOT, now=T0, materials=materials)


def test_a_file_that_cannot_be_read_still_gives_the_same_start_error(tmp_path: Path) -> None:
    config = config_of("strategy_demo")
    with pytest.raises(StartError, match="cannot read file"):
        make_state(config, build_cells(config)[0], 1, root=tmp_path, now=T0)


def test_files_are_cached_by_hash_so_a_shared_file_is_parsed_once() -> None:
    cache = MaterialsCache()
    a = load_study_materials(config_of("strategy_demo"), ROOT, cache)
    b = load_study_materials(config_of("strategy_demo"), ROOT, cache)
    assert a.items is b.items
    assert a.libraries[None][1] is b.libraries[None][1]


def test_the_memory_of_the_demo_materials_is_small() -> None:
    cache = MaterialsCache()
    tracemalloc.start()
    before = tracemalloc.take_snapshot()
    kept = [load_study_materials(config_of(n), ROOT, cache) for n in STUDIES]
    after = tracemalloc.take_snapshot()
    tracemalloc.stop()
    grown = sum(stat.size_diff for stat in after.compare_to(before, "filename"))
    assert kept
    # Measured at about 0.3 MB for the three demos (docs/deploy.md); the bound is generous.
    assert grown < 8 * 1024 * 1024, f"{grown / 1024:.0f} KiB"
