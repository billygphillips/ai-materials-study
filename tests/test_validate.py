"""Tests for engine/validate.py and the command-line interface (cli/__main__.py)."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from engine.config import ConfigError, config_json_schema, load_config
from engine.validate import validate_study

REPO = Path(__file__).resolve().parent.parent
DEMOS = ["config/strategy_demo.yaml", "config/hints_demo.yaml"]


def run_cli(*args: str, cwd: Path = REPO) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "cli", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        env={"PYTHONPATH": str(REPO), "PATH": ""},
    )


def variant(tmp_path: Path, demo: str, old: str, new: str) -> Path:
    text = (REPO / demo).read_text(encoding="utf-8")
    assert old in text
    path = tmp_path / "study.yaml"
    path.write_text(text.replace(old, new), encoding="utf-8")
    return path


@pytest.mark.parametrize("demo", DEMOS)
def test_demo_configs_validate(demo: str) -> None:
    report = validate_study(REPO / demo, root=REPO)
    assert report.errors == ()
    assert report.config_hash is not None and len(report.config_hash) == 64
    result = run_cli("validate", demo)
    assert result.returncode == 0, result.stdout
    assert result.stdout.startswith(f"OK  {report.study_id}  hash {report.config_hash[:12]}")


def test_live_copy_is_refused_naming_fake_files(tmp_path: Path) -> None:
    path = variant(tmp_path, DEMOS[0], "mode: demo ", "mode: live ")
    result = run_cli("validate", str(path))
    assert result.returncode == 1
    assert "materials/puzzles.yaml" in result.stdout
    assert "aids/demo_strategies_v1.jsonl" in result.stdout
    assert "launch guard" in result.stdout


def test_missing_materials_file_is_named(tmp_path: Path) -> None:
    path = variant(tmp_path, DEMOS[0], "materials/puzzles.yaml", "materials/nope.yaml")
    report = validate_study(path, root=REPO)
    assert any("materials/nope.yaml" in e for e in report.errors)
    assert run_cli("validate", str(path)).returncode == 1


def test_missing_aid_library_is_named(tmp_path: Path) -> None:
    path = variant(tmp_path, DEMOS[0], "demo_strategies_v1.jsonl", "gone.jsonl")
    assert any("gone.jsonl" in e for e in validate_study(path, root=REPO).errors)


def test_hint_with_missing_item_id_is_named(tmp_path: Path) -> None:
    lines = (REPO / "aids/demo_hints_v1.jsonl").read_text().splitlines()
    first = json.loads(lines[0])
    first["item_id"] = "an-99"
    (tmp_path / "hints.jsonl").write_text("\n".join([json.dumps(first), *lines[1:]]) + "\n")
    shutil.copy(REPO / "materials/hints_puzzles.yaml", tmp_path / "p.yaml")
    path = variant(tmp_path, DEMOS[1], "aids/demo_hints_v1.jsonl", "hints.jsonl")
    text = path.read_text().replace("materials/hints_puzzles.yaml", "p.yaml")
    path.write_text(text)
    report = validate_study(path, root=tmp_path)
    assert any(first["aid_id"] in e and "an-99" in e for e in report.errors)
    # the first item is now also missing its hint
    assert any("per_item" in e and "an-01" in e for e in report.errors)


def test_task_type_without_items_or_aids_is_reported(tmp_path: Path) -> None:
    path = variant(tmp_path, DEMOS[1], "task_types: [anagram]", "task_types: [anagram, other]")
    errors = validate_study(path, root=REPO).errors
    assert any("no scored items for task_type 'other'" in e for e in errors)
    assert any("no aids for task_type 'other'" in e for e in errors)


def test_attention_item_required_unless_switched_off(tmp_path: Path) -> None:
    text = (REPO / "materials/hints_puzzles.yaml").read_text()
    (tmp_path / "p.yaml").write_text(text.replace("is_attention: true", "is_attention: false"))
    (tmp_path / "aids").mkdir()
    shutil.copy(REPO / "aids/demo_hints_v1.jsonl", tmp_path / "aids")
    path = variant(tmp_path, DEMOS[1], "materials/hints_puzzles.yaml", "p.yaml")
    assert any("attention" in e for e in validate_study(path, root=tmp_path).errors)
    off = path.read_text().replace("attention_item: true", "attention_item: false")
    path.write_text(off)
    assert validate_study(path, root=tmp_path).errors == ()


def test_bad_config_reports_error_and_exit_code(tmp_path: Path) -> None:
    path = variant(tmp_path, DEMOS[0], "study_id: strategy_demo", "study_id: x\nbogus: 1")
    result = run_cli("validate", str(path))
    assert result.returncode == 1 and "bogus" in result.stdout


def test_paths_are_relative_to_root_not_to_the_config_file(tmp_path: Path) -> None:
    (tmp_path / "elsewhere").mkdir()
    path = tmp_path / "elsewhere" / "study.yaml"
    path.write_text((REPO / DEMOS[0]).read_text())
    assert validate_study(path, root=REPO).errors == ()
    assert validate_study(path, root=tmp_path).errors != ()


def test_committed_schema_is_current() -> None:
    committed = (REPO / "docs/config.schema.json").read_text(encoding="utf-8")
    assert committed == json.dumps(config_json_schema(), indent=2, sort_keys=True) + "\n", (
        "docs/config.schema.json is stale: run "
        "`uv run python -m cli schema > docs/config.schema.json`"
    )
    assert run_cli("schema").stdout == committed


def make_root(tmp_path: Path, demo: str = DEMOS[0], edits: dict[str, tuple] | None = None):
    """Copy a demo config and its two material files into tmp_path (the root), applying
    {relative path: (old, new)} text replacements. Returns the config path."""
    edits = edits or {}
    for rel in [demo, *_materials_of(demo)]:
        text = (REPO / rel).read_text(encoding="utf-8")
        if rel in edits:
            pairs = edits[rel]
            for old, new in pairs if isinstance(pairs[0], tuple) else (pairs,):
                assert old in text, (rel, old)
                text = text.replace(old, new)
        target = tmp_path / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    return tmp_path / demo


def _materials_of(demo: str) -> list[str]:
    if demo == DEMOS[0]:
        return [
            "materials/puzzles.yaml",
            "aids/demo_strategies_v1.jsonl",
            "materials/worked_examples.yaml",
        ]
    return ["materials/hints_puzzles.yaml", "aids/demo_hints_v1.jsonl"]


LIVE = ("mode: demo ", "mode: live ")
# A live config that also supplies its own consent and debrief (the launch guard wants both).
OWN_TEXT = (
    "flow:\n  consent: true\n",
    "flow:\n  consent: true\n  step_text:\n"
    "    consent: This is the ethics-approved consent wording, supplied by the study.\n"
    "    complete: This is the approved debrief wording, supplied by the study.\n",
)
LIVE_OWN_TEXT = (LIVE, OWN_TEXT)
ITEMS, AIDS = "materials/puzzles.yaml", "aids/demo_strategies_v1.jsonl"
EXAMPLES = "materials/worked_examples.yaml"


def test_items_per_block_shortfall(tmp_path: Path) -> None:
    config = DEMOS[0]
    path = make_root(tmp_path, edits={config: ("items_per_block: 2", "items_per_block: 50")})
    errors = validate_study(path, root=tmp_path).errors
    assert any("has" in e and "scored items but items_per_block is 50" in e for e in errors)


def test_practice_items_shortfall(tmp_path: Path) -> None:
    path = make_root(tmp_path, edits={DEMOS[0]: ("practice_items: 3", "practice_items: 9")})
    errors = validate_study(path, root=tmp_path).errors
    assert any("practice_items is 9" in e for e in errors)


def test_launch_guard_with_only_aids_fake(tmp_path: Path) -> None:
    path = make_root(
        tmp_path,
        edits={
            DEMOS[0]: LIVE_OWN_TEXT,
            ITEMS: ("is_fake: true", "is_fake: false"),
            EXAMPLES: ("is_fake: true", "is_fake: false"),
        },
    )
    # make_root replaces every occurrence, so all items are real; only the aids stay fake
    errors = validate_study(path, root=tmp_path).errors
    assert len(errors) == 1 and AIDS in errors[0] and "launch guard" in errors[0]


def test_launch_guard_with_only_items_fake(tmp_path: Path) -> None:
    path = make_root(
        tmp_path, edits={DEMOS[0]: LIVE_OWN_TEXT, EXAMPLES: ("is_fake: true", "is_fake: false")}
    )
    aids = tmp_path / AIDS
    aids.write_text(aids.read_text().replace('"is_fake": true', '"is_fake": false'))
    errors = validate_study(path, root=tmp_path).errors
    assert len(errors) == 1 and ITEMS in errors[0] and "launch guard" in errors[0]


def test_live_config_with_all_real_materials_passes(tmp_path: Path) -> None:
    path = make_root(tmp_path, edits={DEMOS[0]: LIVE_OWN_TEXT})
    items, aids = tmp_path / ITEMS, tmp_path / AIDS
    examples = tmp_path / EXAMPLES
    for file in (items, examples):
        file.write_text(file.read_text().replace("is_fake: true", "is_fake: false"))
    aids.write_text(aids.read_text().replace('"is_fake": true', '"is_fake": false'))
    assert validate_study(path, root=tmp_path).errors == ()


def test_missing_or_null_aid_library_is_a_config_error(tmp_path: Path) -> None:
    """aid_library is required: every design compares aided with unaided."""
    for replacement in ("aid_library: null", ""):
        path = make_root(
            tmp_path,
            edits={DEMOS[0]: ("aid_library: aids/demo_strategies_v1.jsonl", replacement)},
        )
        with pytest.raises(ConfigError, match="aid_library"):
            load_config(path)


def test_aid_with_item_of_another_task_type_is_named(tmp_path: Path) -> None:
    path = make_root(tmp_path, DEMOS[1])
    aids = tmp_path / "aids/demo_hints_v1.jsonl"
    aids.write_text(aids.read_text().replace('"task_type": "anagram"', '"task_type": "other"', 1))
    errors = validate_study(path, root=tmp_path).errors
    assert any("hint-an-01" in e and "task_type 'other'" in e for e in errors)


def test_per_item_aid_without_item_id_is_named(tmp_path: Path) -> None:
    path = make_root(tmp_path, DEMOS[1])
    aids = tmp_path / "aids/demo_hints_v1.jsonl"
    first, *rest = aids.read_text().splitlines()
    record = json.loads(first)
    del record["item_id"]
    aids.write_text("\n".join([json.dumps(record), *rest]) + "\n")
    errors = validate_study(path, root=tmp_path).errors
    assert any("hint-an-01" in e and "no item_id" in e for e in errors)


def test_launch_guard_with_only_examples_fake(tmp_path: Path) -> None:
    path = make_root(
        tmp_path, edits={DEMOS[0]: LIVE_OWN_TEXT, ITEMS: ("is_fake: true", "is_fake: false")}
    )
    aids = tmp_path / AIDS
    aids.write_text(aids.read_text().replace('"is_fake": true', '"is_fake": false'))
    errors = validate_study(path, root=tmp_path).errors
    assert len(errors) == 1 and EXAMPLES in errors[0] and "launch guard" in errors[0]


def test_missing_file_error_suggests_root(tmp_path: Path) -> None:
    path = variant(tmp_path, DEMOS[0], "materials/puzzles.yaml", "materials/nope.yaml")
    errors = validate_study(path, root=tmp_path).errors
    assert any("--root" in e for e in errors)


def test_unsupported_design_is_a_validation_error(tmp_path: Path) -> None:
    path = make_root(
        tmp_path,
        edits={DEMOS[0]: ("starting_condition: balanced", "starting_condition: aided")},
    )
    errors = validate_study(path, root=tmp_path).errors
    assert len(errors) == 1 and "starting_condition" in errors[0]


def test_demo_configs_have_no_elimination_warning() -> None:
    for demo in DEMOS:
        assert validate_study(REPO / demo, root=REPO).warnings == ()


def test_aids_with_item_id_do_not_count_under_random_within_task(tmp_path: Path) -> None:
    # hints_demo aids all carry an item_id; with random_within_task none is ever selected
    path = make_root(
        tmp_path,
        DEMOS[1],
        edits={DEMOS[1]: ("aid_selection: per_item", "aid_selection: random_within_task")},
    )
    errors = validate_study(path, root=tmp_path).errors
    assert any("no aids for task_type" in e and "item_id" in e for e in errors)


def attention_variant(tmp_path: Path, demo: str, prompt: str) -> Path:
    """A copy of a demo whose attention prompt is `prompt`."""
    path = make_root(tmp_path, demo)
    problems = next(tmp_path.glob("materials/*puzzles.yaml"))
    text = problems.read_text()
    old = "To show you are reading carefully, choose the option that says Blue."
    assert old in text
    problems.write_text(text.replace(old, prompt))
    return path


@pytest.mark.parametrize(
    "prompt",
    [
        "Choose option C.",
        "Choose Option C.",
        "choose option (C) please",
        "choose option 'C'",
        'pick the option "C"',
        "The right answer B is needed",
        "Select choice [D].",
        "Choose the third option.",
        "Choose the last option.",
        "Choose option number 3.",
        "Choose the option labelled C.",
        "Choose the option labeled C.",
        "Choose the answer marked B.",
    ],
)
@pytest.mark.parametrize("demo", DEMOS)
def test_attention_prompt_naming_an_option_by_letter_or_position_is_refused(
    tmp_path: Path, demo: str, prompt: str
) -> None:
    path = attention_variant(tmp_path, demo, prompt)
    errors = validate_study(path, root=tmp_path).errors
    assert any(
        "attention item 'attn-01' names an option by its letter or position" in e for e in errors
    )


@pytest.mark.parametrize("demo", DEMOS)
def test_attention_prompt_naming_the_option_by_text_passes(tmp_path: Path, demo: str) -> None:
    path = attention_variant(tmp_path, demo, "Choose the option that says Blue, please.")
    assert validate_study(path, root=tmp_path).errors == ()
    ordinary = "Read this. A person may choose an option and an answer."
    for text in ("Read about adoption A, then", "Read the adoption B note, then"):
        again = attention_variant(
            tmp_path / text[:8], demo, text + " choose the one that says Blue."
        )
        assert validate_study(again, root=tmp_path / text[:8]).errors == ()
    path = attention_variant(tmp_path / "again", demo, ordinary + " Choose the one that says Blue.")
    assert validate_study(path, root=tmp_path / "again").errors == ()


def test_per_item_needs_an_aid_for_the_attention_item(tmp_path: Path) -> None:
    path = make_root(tmp_path, DEMOS[1])
    aids = tmp_path / "aids/demo_hints_v1.jsonl"
    lines = [x for x in aids.read_text().splitlines() if '"attn-01"' not in x]
    aids.write_text("\n".join(lines) + "\n")
    errors = validate_study(path, root=tmp_path).errors
    assert any("the attention item 'attn-01' needs an aid with that item_id" in e for e in errors)
    off = path.read_text().replace("attention_item: true", "attention_item: false")
    path.write_text(off)
    assert validate_study(path, root=tmp_path).errors == ()
