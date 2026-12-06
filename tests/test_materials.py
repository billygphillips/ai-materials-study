"""Tests for the puzzle generator and the item model.

The independent checks below read only the prompt text and the option texts, and use their
own tiny brute force. They do not call the generator's solver.
"""

import itertools
import math
import re
import time
from collections import Counter
from pathlib import Path

import pytest

from engine.materials import Item, MaterialsError, load_items
from materials.generate import (
    SCORED_PER_TYPE,
    TASK_TYPES,
    Clue,
    OrderSpec,
    PuzzleError,
    SwapSpec,
    TruthChainSpec,
    generate_puzzles,
    render_yaml,
    solve,
)

ROOT = Path(__file__).resolve().parent.parent
PUZZLES_FILE = ROOT / "materials" / "puzzles.yaml"


# ---------------------------------------------------------------- independent checks


def _check_truth_chain(item: Item) -> list[str]:
    lines = item.prompt.split("\n")
    assert lines[0] == "Each person either always tells the truth or always lies."
    lines = lines[1:]
    first = re.fullmatch(r"(\w+) always (tells the truth|lies)\.", lines[0])
    assert first
    people = [first.group(1)]
    claims = {}
    for line in lines[1:-1]:
        m = re.fullmatch(r'(\w+) says: "(\w+) (tells the truth|lies)\."', line)
        assert m
        assert m.group(2) == people[-1]
        claims[m.group(1)] = m.group(3) == "tells the truth"
        people.append(m.group(1))
    asked = re.fullmatch(r"Does (\w+) tell the truth\?", lines[-1]).group(1)
    assert asked == people[-1]
    # Brute force: a truth-teller's statement is true, a liar's statement is false.
    ok_last = set()
    for world in itertools.product([True, False], repeat=len(people)):
        status = dict(zip(people, world, strict=True))
        if status[people[0]] != (first.group(2) == "tells the truth"):
            continue
        if all(
            (claims[p] == status[q]) == status[p] for q, p in zip(people, people[1:], strict=False)
        ):
            ok_last.add(status[asked])
    assert len(ok_last) == 1
    (last_truthful,) = ok_last
    return [o.id for o in item.options if o.text.startswith("Yes") == last_truthful]


def _check_swap(item: Item) -> list[str]:
    lines = item.prompt.split("\n")
    held = dict(
        re.fullmatch(r"(\w+) holds an? (\w+)\.", ln).groups() for ln in lines if " holds a" in ln
    )
    for ln in lines:
        m = re.fullmatch(r"\d+\. (\w+) and (\w+) swap\.", ln)
        if m:
            a, b = m.groups()
            held[a], held[b] = held[b], held[a]
    asked = re.fullmatch(r"What does (\w+) hold at the end\?", lines[-1]).group(1)
    return [o.id for o in item.options if o.text == held[asked]]


def _check_order(item: Item) -> list[str]:
    lines = item.prompt.split("\n")
    things = [o.text for o in item.options]
    listed = re.fullmatch(r"The objects are: (.*)\.", lines[1]).group(1)
    assert sorted(re.split(r", | and ", listed.replace("the ", ""))) == sorted(things)
    pos = int(re.fullmatch(r"Which object is in position (\d+)\?", lines[-1]).group(1))
    clues = []
    for ln in lines[2:-1]:
        for pattern, kind in [
            (r"- The (\w+) is in position (\d+)\.", "at"),
            (r"- The (\w+) is not in position (\d+)\.", "not_at"),
            (r"- The (\w+) is somewhere to the left of the (\w+)\.", "left"),
            (r"- The (\w+) is directly next to the (\w+)\.", "next"),
        ]:
            m = re.fullmatch(pattern, ln)
            if m:
                clues.append((kind, *m.groups()))
                break
        else:
            raise AssertionError(f"unparsed clue: {ln}")
    answers = set()
    count = 0
    for row in itertools.permutations(things):
        where = {t: i + 1 for i, t in enumerate(row)}
        good = True
        for kind, a, b in clues:
            if kind == "at":
                good = where[a] == int(b)
            elif kind == "not_at":
                good = where[a] != int(b)
            elif kind == "left":
                good = where[a] < where[b]
            else:
                good = abs(where[a] - where[b]) == 1
            if not good:
                break
        if good:
            count += 1
            answers.add(row[pos - 1])
    assert count == 1  # the clues leave exactly one ordering
    return [o.id for o in item.options if o.text in answers]


CHECKS = {
    "truth_chain": _check_truth_chain,
    "swap_tracking": _check_swap,
    "order_deduction": _check_order,
}


# ---------------------------------------------------------------- generator tests


def test_same_seed_is_byte_identical_and_different_seed_differs() -> None:
    assert render_yaml(1) == render_yaml(1)
    assert render_yaml(1) != render_yaml(2)
    prompts = lambda seed: [p.item.prompt for p in generate_puzzles(seed)]  # noqa: E731
    assert prompts(1) != prompts(2)


def test_every_puzzle_has_exactly_one_correct_option_by_independent_check() -> None:
    for seed in (1, 2, 3):
        for puzzle in generate_puzzles(seed):
            item = puzzle.item
            if item.is_attention:
                continue
            assert CHECKS[item.task_type](item) == [item.answer], item.item_id


def test_stored_answer_equals_solver_unique_solution() -> None:
    for puzzle in generate_puzzles(1):
        if puzzle.spec is None:
            continue
        ids = [o.id for o in puzzle.item.options]
        assert solve(puzzle.spec, dict(zip(ids, puzzle.option_values, strict=True))) == (
            puzzle.item.answer
        )


def test_committed_file_matches_generator_and_loads() -> None:
    assert PUZZLES_FILE.read_text(encoding="utf-8") == render_yaml(1)
    assert len(load_items(PUZZLES_FILE)) == len(generate_puzzles(1))


def test_committed_file_contents() -> None:
    items = load_items(PUZZLES_FILE)
    assert all(i.is_fake for i in items)
    for task_type in TASK_TYPES:
        mine = [i for i in items if i.task_type == task_type]
        assert sum(1 for i in mine if not i.is_practice) >= max(10, SCORED_PER_TYPE)
        assert sum(1 for i in mine if i.is_practice) >= 1
    assert sum(1 for i in items if i.is_attention) == 1
    attention = next(i for i in items if i.is_attention)
    assert attention.answer == "C" and "choose option C" in attention.prompt


def test_sizes_stay_small() -> None:
    for puzzle in generate_puzzles(1):
        spec = puzzle.spec
        if isinstance(spec, TruthChainSpec):
            assert 4 <= len(spec.names) <= 6
        elif isinstance(spec, SwapSpec):
            assert 3 <= len(spec.names) <= 5 and 3 <= len(spec.swaps) <= 6
        elif isinstance(spec, OrderSpec):
            assert 4 <= len(spec.items) <= 5


def test_ids_and_prompts_unique() -> None:
    items = [p.item for p in generate_puzzles(1)]
    assert len({i.item_id for i in items}) == len(items)
    assert len({i.prompt for i in items}) == len(items)


def _assert_balanced(items: list[Item]) -> None:
    for task_type in TASK_TYPES:
        scored = [i for i in items if i.task_type == task_type and not i.is_practice]
        letters = Counter(i.answer for i in scored)
        for letter in "ABCDE":
            expected = sum(
                1 / len(i.options) for i in scored if letter in [o.id for o in i.options]
            )
            assert letters[letter] <= math.ceil(expected) + 1, (task_type, letter, letters)
        if task_type == "truth_chain":
            yes = sum(
                1
                for i in scored
                if next(o for o in i.options if o.id == i.answer).text.startswith("Yes")
            )
            assert abs(yes - (len(scored) - yes)) <= 1
            assert all(i.options[0].text.startswith("Yes") for i in scored)  # A is always Yes


def test_correct_letters_are_balanced() -> None:
    for seed in range(1, 9):
        _assert_balanced([p.item for p in generate_puzzles(seed)])
    _assert_balanced(list(load_items(PUZZLES_FILE)))


def test_every_option_text_appears_in_order_prompts() -> None:
    for seed in (1, 2, 3):
        for item in (p.item for p in generate_puzzles(seed)):
            if item.task_type == "order_deduction":
                assert all(o.text in item.prompt for o in item.options), item.item_id


def test_no_wrong_article_before_a_vowel() -> None:
    for seed in (1, 2, 3):
        for item in (p.item for p in generate_puzzles(seed)):
            assert not re.search(r"\ba [aeiou]", item.prompt), item.item_id


def test_generation_is_fast() -> None:
    start = time.perf_counter()
    render_yaml(1)
    assert time.perf_counter() - start < 5


# ---------------------------------------------------------------- solver rejects bad puzzles


SWAP = SwapSpec(("Ana", "Ben", "Cai"), ("kettle", "lamp", "book"), ((0, 1), (1, 2)), target=2)
# Ana/Ben swap: Ben has kettle. Ben/Cai swap: Cai has kettle.


def test_solver_accepts_one_consistent_option() -> None:
    assert solve(SWAP, {"A": "lamp", "B": "kettle", "C": "book"}) == "B"


def test_solver_rejects_zero_consistent_options() -> None:
    with pytest.raises(PuzzleError, match="found 0"):
        solve(SWAP, {"A": "lamp", "B": "book", "C": "scarf"})


def test_solver_rejects_two_consistent_options() -> None:
    with pytest.raises(PuzzleError, match="found 2"):
        solve(SWAP, {"A": "kettle", "B": "kettle", "C": "book"})


def test_solver_rejects_underdetermined_order_puzzle() -> None:
    # Only one clue: several orderings remain, so several options could be right.
    spec = OrderSpec(("kettle", "lamp", "book"), (Clue("left_of", "kettle", "lamp"),), 1)
    with pytest.raises(PuzzleError):
        solve(spec, {"A": "kettle", "B": "lamp", "C": "book"})


def test_solver_rejects_truth_chain_with_two_matching_options() -> None:
    spec = TruthChainSpec(("Ana", "Ben"), True, (True,))  # Ben says Ana tells truth: Ben true
    with pytest.raises(PuzzleError):
        solve(spec, {"A": True, "B": True})
    assert solve(spec, {"A": False, "B": True}) == "B"


# ---------------------------------------------------------------- item model and loader


def _item(**changes: object) -> dict:
    base = {
        "item_id": "x-1",
        "task_type": "truth_chain",
        "prompt": "p",
        "options": [{"id": "A", "text": "one"}, {"id": "B", "text": "two"}],
        "answer": "A",
        "difficulty": 1,
        "seed": 1,
        "generator_version": "1.0.0",
        "is_fake": True,
        "is_practice": False,
        "is_attention": False,
    }
    return base | changes


def test_item_model_rejects_bad_items() -> None:
    Item.model_validate(_item())
    for bad in (
        _item(answer="C"),
        _item(options=[{"id": "A", "text": "one"}, {"id": "C", "text": "two"}]),
        _item(options=[{"id": "A", "text": "one"}, {"id": "B", "text": "one"}]),
        _item(extra_field=1),
        _item(difficulty=0),
        _item(is_practice=True, is_attention=True),
    ):
        with pytest.raises(ValueError):
            Item.model_validate(bad)


def test_load_items_errors_name_file_and_field(tmp_path: Path) -> None:
    path = tmp_path / "bad.yaml"
    path.write_text("items:\n- item_id: a\n", encoding="utf-8")
    with pytest.raises(MaterialsError, match=r"bad\.yaml: items\.0\.prompt"):
        load_items(path)
    path.write_text("items: []\nitems: []\n", encoding="utf-8")
    with pytest.raises(MaterialsError, match="duplicate key"):
        load_items(path)
    with pytest.raises(MaterialsError, match="cannot read file"):
        load_items(tmp_path / "missing.yaml")
