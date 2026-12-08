"""The worked example on the simulation docs page: page and figure data match the code."""

import json

import pytest

from analysis.simulation_page import BEGIN, DIAGRAM_PATH, END, PAGE_PATH, check_contains, splice
from tests.test_validate import REPO, run_cli


def test_cli_check_passes() -> None:
    # One run of the real simulate and analyze commands (about half a minute).
    assert run_cli("simulation-example", "--check").returncode == 0


def test_a_changed_page_is_not_equal_to_its_regeneration() -> None:
    # The check compares the page with splice(page, generated block); no second run needed.
    page = (REPO / PAGE_PATH).read_text()
    block = page[page.index(BEGIN) + len(BEGIN) : page.index(END)].strip() + "\n"
    assert splice(page, block) == page
    edited = page.replace("estimate is", "estimate was", 1)
    assert edited != page and splice(edited, block) != edited


def test_figure_data_has_the_put_in_effect_inside_each_interval() -> None:
    data = json.loads((REPO / DIAGRAM_PATH).read_text())
    assert data["effect_pp"] == 10.0
    assert data["n_with"] <= data["n"]
    check_contains(data["effect_pp"], data["rows"])
    for row in data["rows"]:
        assert row["low"] <= row["estimate"] <= row["high"]


def test_the_generator_refuses_an_interval_that_misses_the_effect() -> None:
    rows = [{"label": "No exclusions", "estimate": 4.0, "low": 1.0, "high": 7.0}]
    with pytest.raises(ValueError, match="does not contain"):
        check_contains(10.0, rows)
    check_contains(4.0, rows)


def test_splice_needs_both_markers() -> None:
    with pytest.raises(ValueError):
        splice("no markers here", "x")
    with pytest.raises(ValueError):
        splice(f"{END}\n{BEGIN}", "x")
