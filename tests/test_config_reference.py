"""Tests for the generated config reference page (engine/config_reference.py)."""

import re
import shutil
from pathlib import Path

from engine.config import config_json_schema
from engine.config_reference import (
    CROSS_FIELD_RULES,
    LIVE_NOTES,
    PAGE_PATH,
    WARNING_RULES,
    _escape,
    field_paths,
    render_reference,
)
from tests.test_validate import REPO, run_cli


def test_committed_page_is_current() -> None:
    committed = (REPO / PAGE_PATH).read_text(encoding="utf-8")
    assert committed == render_reference(), (
        f"{PAGE_PATH} is stale: run `uv run python -m cli config-reference`"
    )


def test_cli_check_passes_and_detects_a_stale_page(tmp_path: Path) -> None:
    assert run_cli("config-reference", "--check").returncode == 0
    page = tmp_path / "page.md"
    shutil.copy(REPO / PAGE_PATH, page)
    page.write_text(page.read_text() + "\nedited by hand\n")
    stale = run_cli("config-reference", "--check", "--out", str(page))
    assert stale.returncode == 1 and "stale" in stale.stdout
    assert run_cli("config-reference", "--out", str(page)).returncode == 0
    assert run_cli("config-reference", "--check", "--out", str(page)).returncode == 0


def test_every_schema_field_is_documented() -> None:
    schema = config_json_schema()
    expected = set(schema["properties"])
    defs = schema["$defs"]
    owners = {
        "Design": "design",
        "Materials": "materials",
        "AidArm": "arms.aid_arms[]",
        "Contrast": "arms.contrasts[]",
        "Arms": "arms",
        "ComprehensionOption": "flow.comprehension_check.questions[].options[]",
        "ComprehensionQuestion": "flow.comprehension_check.questions[]",
        "ComprehensionCheck": "flow.comprehension_check",
        "ScratchPad": "flow.scratch_pad",
        "StepText": "flow.step_text",
        "Flow": "flow",
        "Checks": "checks",
        "Caps": "caps",
        "Completion": "participants.completion",
        "Participants": "participants",
        "FractionFastAbove": "exclusions[]",
        "BotFlagScoreAtLeast": "exclusions[]",
        "Analysis": "analysis",
    }
    assert set(defs) == set(owners)  # a new model must be placed on the page by this test
    for name, path in owners.items():
        expected |= {f"{path}.{field}" for field in defs[name]["properties"]}
    assert field_paths() == expected


def test_page_lists_each_field_with_its_description_and_default() -> None:
    page = render_reference()
    schema = config_json_schema()
    for field, spec in schema["properties"].items():
        assert f"`{field}`" in page
        assert spec["description"].split(".")[0].replace("|", "\\|")[:30] in page
    assert "**required**" in page
    assert "one of `demo`, `live`" in page
    assert "pattern `^[a-z][a-z0-9_]{0,29}$`" in page  # arm names
    assert "at least 20 character(s)<br />at most 3000 character(s)" in page  # step text
    assert "each item: one of `paste`, `copy`, `blur`, `visibility`" in page
    assert '`public_description` | text<br />`""`' in page
    assert "failed_attention_item" in page and "fraction_fast_above" in page


def test_sections_have_anchors_and_links_resolve() -> None:
    page = render_reference()
    anchors = set(re.findall(r"\\\{#([a-z0-9-]+)\}", page)) | set(
        re.findall(r'<a id="([a-z0-9-]+)">', page)
    )
    links = set(re.findall(r"\]\(#([a-z0-9-]+)\)", page))
    assert links and links <= anchors
    assert "\\{#flow-step-text}" in page


def test_page_front_matter_matches_the_sidebar() -> None:
    page = render_reference()
    assert page.startswith("---\nid: config-reference\n")
    assert "slug: /config-reference" in page and "draft_by_agent: true" in page
    sidebar = (REPO / "docs-site/sidebars.js").read_text(encoding="utf-8")
    assert "'config-reference'" in sidebar


def test_mdx_special_characters_are_escaped_outside_code() -> None:
    assert _escape("a {b} <c> | d") == "a \\{b\\} &lt;c&gt; \\| d"
    assert _escape("keep `{x}` and `a|b`") == "keep `{x}` and `a\\|b`"
    page = render_reference()
    stripped = re.sub(r"```.*?```", "", page, flags=re.S)
    stripped = re.sub(r"`[^`]*`", "", stripped)
    stripped = re.sub(r'<a id="[a-z0-9-]+"></a>', "", stripped)
    stripped = re.sub(r"\\\{#[a-z0-9-]+\}", "", stripped)
    stripped = re.sub(r"\{/\*.*?\*/\}", "", stripped)
    stripped = stripped.replace("<br />", "")  # the one tag the generator writes itself
    assert not re.search(r"(?<!\\)[{}<]", stripped)


def test_live_notes_name_real_fields() -> None:
    field_notes = {k for k in LIVE_NOTES if not k.startswith("env:")}
    assert field_notes <= field_paths()
    page = render_reference()
    for path in field_notes:
        assert f"`{path}`" in page
    assert page.count("**Live mode:**") == len(field_notes)
    for key in LIVE_NOTES:
        if key.startswith("env:"):
            assert f"`{key.split(':', 1)[1]}`" in page
    for rule in (*CROSS_FIELD_RULES.values(), *WARNING_RULES.values()):
        assert rule.split(".")[0][:25] in page.replace("\\", "")
