"""Tests for engine/examples.py, the worked examples file and its validation."""

import shutil
from pathlib import Path

import pytest
from session_builders import ROOT, T0, load

from engine.examples import MaterialsError, load_worked_examples, parse_worked_examples
from engine.materials import load_items
from engine.provenance import provenance
from engine.state import StartError, make_state
from engine.validate import validate_study
from materials.generate import EXAMPLE_SEED, generate_example_puzzles

EXAMPLES = ROOT / "materials" / "worked_examples.yaml"
TASK_TYPES = ("truth_chain", "swap_tracking", "order_deduction")


def test_one_worked_example_per_task_type() -> None:
    examples = load_worked_examples(EXAMPLES)
    assert sorted(e.task_type for e in examples) == sorted(TASK_TYPES)
    assert all(e.is_fake for e in examples)
    assert len({e.example_id for e in examples}) == 3


def test_examples_are_not_among_scored_practice_or_attention_items() -> None:
    items = [
        *load_items(ROOT / "materials/puzzles.yaml"),
        *load_items(ROOT / "materials/hints_puzzles.yaml"),
    ]
    ids = {i.item_id for i in items}
    prompts = {i.prompt for i in items}
    for example in load_worked_examples(EXAMPLES):
        assert example.example_id not in ids
        assert example.puzzle.prompt not in prompts


def test_solution_states_the_puzzles_answer_and_is_short() -> None:
    for example in load_worked_examples(EXAMPLES):
        last = example.solution.strip().splitlines()[-1]
        stated = last.removeprefix("Answer: ").split()[0]
        assert stated == example.puzzle.answer, example.example_id
        option = next(o for o in example.puzzle.options if o.id == stated)
        assert option.text in last  # the option text is named too
        assert 60 <= len(example.solution.split()) <= 150, example.example_id


def test_example_puzzles_are_the_generator_output() -> None:
    """The file's puzzles are reproducible: seed 9001 gives the same prompts and answers."""
    generated = {p.item.item_id: p.item for p in generate_example_puzzles(EXAMPLE_SEED)}
    for example in load_worked_examples(EXAMPLES):
        item = generated[example.example_id]
        assert (example.task_type, example.puzzle.prompt) == (item.task_type, item.prompt)
        assert example.puzzle.options == item.options and example.puzzle.answer == item.answer


def test_a_solution_with_the_wrong_answer_is_rejected() -> None:
    text = EXAMPLES.read_text(encoding="utf-8").replace(
        "Answer: B (No, Gus lies.)", "Answer: A (x)"
    )
    with pytest.raises(MaterialsError, match="Answer: B"):
        parse_worked_examples(text, "x.yaml")


def test_bad_file_shapes_are_clear_errors(tmp_path: Path) -> None:
    with pytest.raises(MaterialsError, match="single key 'examples'"):
        parse_worked_examples("items: []\n", "x.yaml")
    with pytest.raises(MaterialsError, match="cannot read file"):
        load_worked_examples(tmp_path / "nope.yaml")
    text = EXAMPLES.read_text(encoding="utf-8")
    with pytest.raises(MaterialsError, match="invalid YAML"):
        parse_worked_examples("examples: [", "x.yaml")
    with pytest.raises(MaterialsError, match="duplicate example_id"):
        body = text.split("examples:\n", 1)[1]
        one = body.split("- example_id: sw-ex")[0]
        parse_worked_examples("examples:\n" + one + one, "x.yaml")


# ---------------------------------------------------------------- validation


def copy_root(tmp_path: Path, examples_text: str | None = None, config_edit=None) -> Path:
    for rel in (
        "materials/puzzles.yaml",
        "aids/demo_strategies_v1.jsonl",
        "materials/worked_examples.yaml",
    ):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / rel, tmp_path / rel)
    if examples_text is not None:
        (tmp_path / "materials/worked_examples.yaml").write_text(examples_text, encoding="utf-8")
    config = (ROOT / "config/strategy_demo.yaml").read_text(encoding="utf-8")
    if config_edit:
        assert config_edit[0] in config
        config = config.replace(*config_edit)
    path = tmp_path / "study.yaml"
    path.write_text(config, encoding="utf-8")
    return path


def without_example(text: str, example_id: str) -> str:
    head, *blocks = text.split("- example_id: ")
    kept = [b for b in blocks if not b.startswith(example_id)]
    return head + "".join("- example_id: " + b for b in kept)


def test_validation_fails_when_an_aided_task_type_has_no_example(tmp_path: Path) -> None:
    text = without_example(EXAMPLES.read_text(encoding="utf-8"), "od-ex")
    path = copy_root(tmp_path, text)
    errors = validate_study(path, root=tmp_path).errors
    assert any("no worked example for task_type 'order_deduction'" in e for e in errors)


def test_validation_fails_with_two_examples_for_one_task_type(tmp_path: Path) -> None:
    text = EXAMPLES.read_text(encoding="utf-8")
    body = text.split("examples:\n", 1)[1]
    first = body.split("- example_id: sw-ex")[0]
    twin = first.replace("example_id: tc-ex", "example_id: tc-ex2")
    path = copy_root(tmp_path, text + twin)
    errors = validate_study(path, root=tmp_path).errors
    assert any("'truth_chain' has 2 worked examples" in e for e in errors)


def test_validation_fails_when_an_example_id_is_an_item_id(tmp_path: Path) -> None:
    text = EXAMPLES.read_text(encoding="utf-8").replace("tc-ex", "tc-01")
    path = copy_root(tmp_path, text)
    errors = validate_study(path, root=tmp_path).errors
    assert any("example_id 'tc-01' is also an item_id" in e for e in errors)


def test_validation_fails_when_an_example_puzzle_is_a_study_puzzle(tmp_path: Path) -> None:
    items = load_items(ROOT / "materials/puzzles.yaml")
    study = next(i for i in items if i.item_id == "tc-01")
    text = EXAMPLES.read_text(encoding="utf-8")
    old = next(e for e in load_worked_examples(EXAMPLES) if e.example_id == "tc-ex")
    indented = lambda p: "\n".join("      " + line for line in p.splitlines())  # noqa: E731
    assert indented(old.puzzle.prompt) in text
    path = copy_root(tmp_path, text.replace(indented(old.puzzle.prompt), indented(study.prompt)))
    errors = validate_study(path, root=tmp_path).errors
    assert any("same puzzle as an item" in e for e in errors)


def test_validation_fails_without_the_config_path_or_file(tmp_path: Path) -> None:
    path = copy_root(
        tmp_path,
        config_edit=(
            "  worked_examples: materials/worked_examples.yaml",
            "  worked_examples: null",
        ),
    )
    assert any(
        "materials.worked_examples is not set" in e
        for e in validate_study(path, root=tmp_path).errors
    )
    path = copy_root(tmp_path, config_edit=("worked_examples.yaml", "gone.yaml"))
    assert any("gone.yaml" in e for e in validate_study(path, root=tmp_path).errors)


def test_a_study_without_the_switch_needs_no_examples(tmp_path: Path) -> None:
    path = copy_root(tmp_path, "examples: []\n", ("worked_example: true", "worked_example: false"))
    assert validate_study(path, root=tmp_path).errors == ()


def test_make_state_refuses_a_study_with_missing_examples(tmp_path: Path) -> None:
    text = without_example(EXAMPLES.read_text(encoding="utf-8"), "tc-ex")
    path = copy_root(tmp_path, text)
    from engine.config import load_config
    from engine.design import build_cells

    config, _ = load_config(path)
    with pytest.raises(StartError, match="no worked example"):
        make_state(config, build_cells(config)[0], 1, root=tmp_path, now=T0)


def test_provenance_includes_the_examples_hash() -> None:
    config, cells = load()
    state = make_state(config, cells[0], 1, root=ROOT, now=T0)
    p = provenance(state)
    assert p.worked_examples_sha256 == state.worked_examples_sha256 and p.worked_examples_sha256
    hints, hint_cells = load("hints_demo")
    assert (
        provenance(make_state(hints, hint_cells[0], 1, root=ROOT, now=T0)).worked_examples_sha256
        is None
    )


# ---------------------------------------------------------------- clean-ups (B12)


@pytest.mark.parametrize("bad", ["Answer: BA (x)", "Answer: Banana", "Answer: B1"])
def test_answer_line_must_match_the_option_id_exactly(bad: str) -> None:
    text = EXAMPLES.read_text(encoding="utf-8").replace("Answer: B (No, Gus lies.)", bad)
    with pytest.raises(MaterialsError, match="Answer: B"):
        parse_worked_examples(text, "x.yaml")


def test_answer_line_accepts_the_id_alone_or_followed_by_text() -> None:
    text = EXAMPLES.read_text(encoding="utf-8")
    for good in ("Answer: B", "Answer: B.", "Answer: B (No, Gus lies.)"):
        parse_worked_examples(text.replace("Answer: B (No, Gus lies.)", good), "x.yaml")


def test_solutions_name_no_strategy() -> None:
    for example in load_worked_examples(EXAMPLES):
        assert "strategy" not in example.solution.lower(), example.example_id


def test_example_puzzles_are_not_flagged_as_practice_or_attention() -> None:
    for puzzle in generate_example_puzzles():
        assert not puzzle.item.is_practice and not puzzle.item.is_attention


def test_warning_when_examples_file_is_set_but_the_flag_is_off(tmp_path: Path) -> None:
    path = copy_root(tmp_path, config_edit=("worked_example: true", "worked_example: false"))
    report = validate_study(path, root=tmp_path)
    assert report.ok
    assert any(
        "worked_examples is set but flow.worked_example is false" in w for w in report.warnings
    )


def test_no_warning_when_the_flag_is_on() -> None:
    assert validate_study(ROOT / "config/strategy_demo.yaml", root=ROOT).warnings == ()


def test_example_puzzles_avoid_the_given_study_seed() -> None:
    """The study seed is a parameter: the examples never equal that seed's study puzzles."""
    from materials.generate import generate_puzzles

    for study_seed in (1, 2):
        taken = {p.item.prompt for p in generate_puzzles(study_seed)}
        assert not taken & {p.item.prompt for p in generate_example_puzzles(study_seed=study_seed)}
