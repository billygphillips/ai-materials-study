"""The worked example on the simulation docs page: page and figure data match the code."""

import json
import shutil
from pathlib import Path

import pytest

from analysis.simulation_page import BEGIN, DIAGRAM_PATH, END, PAGE_PATH, splice
from tests.test_validate import REPO, run_cli


def test_cli_check_passes_and_detects_a_stale_page(tmp_path: Path) -> None:
    # One run of the real simulate and analyze commands (about half a minute).
    assert run_cli("simulation-example", "--check").returncode == 0
    page = tmp_path / "page.md"
    shutil.copy(REPO / PAGE_PATH, page)
    page.write_text(page.read_text().replace("estimate is", "estimate was", 1))
    stale = run_cli("simulation-example", "--check", "--page", str(page))
    assert stale.returncode == 1 and "stale" in stale.stdout


def test_figure_data_has_the_put_in_effect_inside_each_interval() -> None:
    data = json.loads((REPO / DIAGRAM_PATH).read_text())
    assert data["effect_pp"] == 10.0
    for row in data["rows"]:
        assert row["low"] <= row["estimate"] <= row["high"]


def test_splice_needs_both_markers() -> None:
    with pytest.raises(ValueError):
        splice("no markers here", "x")
    with pytest.raises(ValueError):
        splice(f"{END}\n{BEGIN}", "x")
