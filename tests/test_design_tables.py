"""Tests for the generated balance tables and the claims of the docs pages on designs and setup."""

import json
import re
import shutil
from pathlib import Path

import pytest

from engine.config import config_hash, load_config
from engine.design import build_cells
from engine.design_tables import BEGIN, CONFIGS, END, PAGE_PATH, render_tables, splice
from tests.test_validate import REPO, run_cli

DOCS = REPO / "docs-site" / "docs"


def test_committed_tables_are_current() -> None:
    committed = (REPO / PAGE_PATH).read_text(encoding="utf-8")
    assert committed == splice(committed, render_tables(REPO)), (
        f"the balance tables in {PAGE_PATH} are stale: run `uv run python -m cli design-tables`"
    )


def test_cli_check_passes_and_detects_a_stale_page(tmp_path: Path) -> None:
    assert run_cli("design-tables", "--check").returncode == 0
    page = tmp_path / "page.md"
    shutil.copy(REPO / PAGE_PATH, page)
    page.write_text(page.read_text().replace("| 9 | 9 |", "| 8 | 10 |", 1))
    stale = run_cli("design-tables", "--check", "--page", str(page))
    assert stale.returncode == 1 and "stale" in stale.stdout
    assert run_cli("design-tables", "--page", str(page)).returncode == 0
    assert run_cli("design-tables", "--check", "--page", str(page)).returncode == 0


def test_splice_needs_both_markers() -> None:
    with pytest.raises(ValueError):
        splice("no markers here", "x")
    with pytest.raises(ValueError):
        splice(f"{END}\n{BEGIN}", "x")


def test_tables_cover_all_three_demo_configs() -> None:
    text = render_tables(REPO)
    for path in CONFIGS:
        config, _ = load_config(REPO / path)
        assert f"### `{config.study_id}`" in text
        assert f"**{len(build_cells(config))} cells**" in text


def test_diagram_shows_the_first_cells_of_arms_demo() -> None:
    """The figure's data file is hand-written, so it is checked against the real cells."""
    data = json.loads(
        (REPO / "docs-site/src/components/counterbalance_cells.json").read_text(encoding="utf-8")
    )
    config, _ = load_config(REPO / "config/arms_demo.yaml")
    cells = build_cells(config)
    assert data["study"] == config.study_id
    for shown, cell in zip(data["cells"], cells, strict=False):
        assert shown["id"] == cell.id
        assert [tuple(b) for b in shown["blocks"]] == [
            (task, cell.arm_for(task)) for task in cell.task_order
        ]
    assert len(data["cells"]) == 3 and len(cells) == 9


def test_page_anchors_that_other_pages_link_to_exist() -> None:
    def slugs(name: str) -> set[str]:
        text = (DOCS / name).read_text(encoding="utf-8")
        found = set()
        for heading in re.findall(r"^#{2,3} (.+)$", text, flags=re.MULTILINE):
            heading = re.sub(r"\\?\{#.*\}$", "", heading).strip().replace("`", "")
            found.add(re.sub(r"[^a-z0-9 -]", "", heading.lower()).replace(" ", "-"))
        return found

    designs, setup = slugs("designs.md"), slugs("study-config.md")
    for name, available in (("designs.md", designs), ("study-config.md", setup)):
        for page in ("designs.md", "study-config.md"):
            text = (DOCS / page).read_text(encoding="utf-8")
            target = name.removesuffix(".md")
            for anchor in re.findall(rf"\({target}\.md#([a-z0-9-]+)\)", text):
                assert anchor in available, f"{page} links to {name}#{anchor}"
    reference = (DOCS / "config-reference.md").read_text(encoding="utf-8")
    ids = set(re.findall(r"\\\{#([a-z0-9-]+)\}", reference))
    ids |= {"live-mode-at-a-glance", "rules-across-fields"}
    for page in ("designs.md", "study-config.md"):
        text = (DOCS / page).read_text(encoding="utf-8")
        for anchor in re.findall(r"\(config-reference\.md#([a-z0-9-]+)\)", text):
            assert anchor in ids, f"{page} links to config-reference.md#{anchor}"


def _hash_of(text: str, tmp_path: Path) -> str:
    path = tmp_path / "study.yaml"
    path.write_text(text, encoding="utf-8")
    return config_hash(load_config(path)[0])


def test_what_changes_the_config_hash(tmp_path: Path) -> None:
    """The claims of the setup page: comments, spacing, key order and explicit defaults leave
    the hash alone; any other setting changes it."""
    original = (REPO / "config/strategy_demo.yaml").read_text(encoding="utf-8")
    base = _hash_of(original, tmp_path)
    assert base.startswith("9e181d279e85")

    same = [
        original.replace("# Demo study", "# Edited comment", 1),
        original.replace("  type: within\n", "  type:   within\n\n", 1),
        original.replace("  task_order: latin_square\n", "", 1),  # the default
    ]
    for text in same:
        assert text != original and _hash_of(text, tmp_path) == base

    # Keys are sorted before hashing: move one top-level line to the end of the file.
    start = original.index("practice_items: 3 ")
    end = original.index("\n", start) + 1
    moved = original[:start] + original[end:] + original[start:end]
    assert _hash_of(moved, tmp_path) == base

    changed = [
        original.replace("version: 0.1.0", "version: 0.1.1", 1),
        original.replace("explain_mode: true", "explain_mode: false", 1),
        original.replace("items_per_block: 2", "items_per_block: 3", 1),
        original.replace(
            "[truth_chain, swap_tracking, order_deduction]  # one block",
            "[swap_tracking, truth_chain, order_deduction]  # one block",
            1,
        ),
    ]
    for text in changed:
        assert text != original and _hash_of(text, tmp_path) != base
