"""Tests for engine/provenance.py."""

import tomllib

from session_builders import ROOT, T0, load

import engine
from engine.provenance import provenance
from engine.state import make_state


def test_provenance_has_every_field_and_matches_the_session() -> None:
    config, cells = load()
    state = make_state(config, cells[3], 77, root=ROOT, now=T0)
    p = provenance(state, git_commit="abc1234")
    assert p.config_hash == state.config_hash and len(p.config_hash) == 64
    assert p.problems_sha256 == state.problems_sha256
    assert p.aid_library_sha256 == state.aid_library_sha256
    assert p.aid_library_version == state.aid_library_sha256  # files carry no version yet
    assert (p.git_commit, p.seed, p.cell_id) == ("abc1234", 77, cells[3].id)
    assert p.mode == "demo" and p.is_demo is True
    assert p.engine_version == engine.__version__
    assert all(value not in (None, "") for key, value in p.model_dump().items())


def test_git_commit_is_passed_in_and_may_be_unknown() -> None:
    config, cells = load("hints_demo")
    state = make_state(config, cells[0], 1, root=ROOT, now=T0)
    assert provenance(state).git_commit is None
    assert provenance(state, "").git_commit is None


def test_is_demo_follows_the_mode() -> None:
    config, cells = load()
    state = make_state(config, cells[0], 1, root=ROOT, now=T0)
    live = state.model_copy(update={"config": config.model_copy(update={"mode": "live"})})
    assert provenance(live).is_demo is False and provenance(live).mode == "live"


def test_engine_version_matches_pyproject() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    assert engine.__version__ == project["version"]


def test_demo_chosen_is_in_provenance() -> None:
    config, cells = load()
    state = make_state(config, cells[0], 1, root=ROOT, now=T0, demo_chosen=True)
    assert provenance(state).demo_chosen is True
    assert provenance(make_state(config, cells[0], 1, root=ROOT, now=T0)).demo_chosen is False
