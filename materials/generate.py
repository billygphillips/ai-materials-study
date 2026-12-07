"""Seeded puzzle generator with a brute-force uniqueness solver.

Run:  uv run python -m materials.generate --seed 1 --out materials/puzzles.yaml

Three invented puzzle types, each described by a small "spec" (the facts of the puzzle):

- truth_chain:     people who each say whether the previous person tells the truth.
- swap_tracking:   people who start with one object each and swap objects in pairs.
- order_deduction: objects in a row, with clues about where they are.

The solver lists every candidate "world" (every truth assignment, every arrangement of
objects, every ordering) and keeps those that agree with the clues. A puzzle is kept only
if exactly one answer option holds in the consistent worlds, so the stored answer is the
only correct one. Sizes are tiny (at most 6 people or 5 objects), so listing everything is
fast. Same seed, same file, byte for byte: all randomness comes from random.Random(...)
instances built from the seed, never from the global random module.
"""

from __future__ import annotations

import argparse
import itertools
import random
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from engine.materials import Item, Option

GENERATOR_VERSION = "1.0.0"
SCORED_PER_TYPE = 12
TASK_TYPES = ("truth_chain", "swap_tracking", "order_deduction")
_PREFIX = {"truth_chain": "tc", "swap_tracking": "sw", "order_deduction": "od"}

NAMES = (
    "Ana", "Ben", "Cai", "Dev", "Eli", "Fay", "Gus", "Hana", "Ivo", "Jun", "Kai", "Lena",
    "Milo", "Nora", "Omar", "Pia", "Quin", "Rosa", "Sol", "Tove", "Uma", "Vik", "Wren", "Yara",
)  # fmt: skip
OBJECTS = (
    "kettle", "lamp", "book", "scarf", "mug", "clock", "basket", "candle", "vase", "umbrella",
    "spoon", "notebook", "teapot", "jacket", "stapler", "bottle",
)  # fmt: skip


class PuzzleError(ValueError):
    """A puzzle does not have exactly one correct option."""


# ---------------------------------------------------------------- specs (the facts)


@dataclass(frozen=True)
class TruthChainSpec:
    names: tuple[str, ...]
    first_truthful: bool  # the first person is stated to always tell the truth, or always lie
    claims: tuple[bool, ...]  # claims[i-1]: person i says person i-1 tells the truth (True)


@dataclass(frozen=True)
class SwapSpec:
    names: tuple[str, ...]
    objects: tuple[str, ...]  # objects[i] is held by names[i] at the start
    swaps: tuple[tuple[int, int], ...]  # pairs of person indexes, in order
    target: int  # index of the person asked about


@dataclass(frozen=True)
class Clue:
    kind: str  # at | not_at | left_of | next_to
    item: str
    other: str | None = None  # second item, for left_of and next_to
    position: int | None = None  # 1-based, for at and not_at


@dataclass(frozen=True)
class OrderSpec:
    items: tuple[str, ...]
    clues: tuple[Clue, ...]
    position: int  # 1-based position asked about


Spec = TruthChainSpec | SwapSpec | OrderSpec


# ---------------------------------------------------------------- the solver


def _truth_chain_worlds(spec: TruthChainSpec) -> list[tuple[bool, ...]]:
    """Worlds are tuples: who tells the truth. Each person is truthful exactly when what
    they claim about the previous person matches the previous person's real status."""
    found = []
    for world in itertools.product((False, True), repeat=len(spec.names)):
        if world[0] != spec.first_truthful:
            continue
        if all(world[i] == (spec.claims[i - 1] == world[i - 1]) for i in range(1, len(world))):
            found.append(world)
    return found


def _swap_worlds(spec: SwapSpec) -> list[tuple[str, ...]]:
    """Worlds are tuples: what each person holds at the end. The swaps fully determine the
    outcome, so this simulates them; the arrangements are listed only to share the
    solver's shape with the other types (exactly one is kept)."""
    held = list(spec.objects)
    for a, b in spec.swaps:
        held[a], held[b] = held[b], held[a]
    return [w for w in itertools.permutations(spec.objects) if w == tuple(held)]


def _clue_holds(clue: Clue, order: tuple[str, ...]) -> bool:
    place = order.index(clue.item) + 1
    if clue.kind == "at":
        return place == clue.position
    if clue.kind == "not_at":
        return place != clue.position
    assert clue.other is not None
    other_place = order.index(clue.other) + 1
    if clue.kind == "left_of":
        return place < other_place
    if clue.kind == "next_to":
        return abs(place - other_place) == 1
    raise ValueError(f"unknown clue kind {clue.kind}")


def _order_worlds(items: tuple[str, ...], clues: tuple[Clue, ...]) -> list[tuple[str, ...]]:
    return [w for w in itertools.permutations(items) if all(_clue_holds(c, w) for c in clues)]


def consistent_worlds(spec: Spec) -> list[tuple[Any, ...]]:
    """Every candidate world that agrees with all the facts and clues of the puzzle."""
    if isinstance(spec, TruthChainSpec):
        return _truth_chain_worlds(spec)
    if isinstance(spec, SwapSpec):
        return _swap_worlds(spec)
    return _order_worlds(spec.items, spec.clues)


def answer_in(spec: Spec, world: tuple[Any, ...]) -> Any:
    """What the question asks, read off one world."""
    if isinstance(spec, TruthChainSpec):
        return world[-1]
    if isinstance(spec, SwapSpec):
        return world[spec.target]
    return world[spec.position - 1]


def consistent_option_ids(spec: Spec, option_values: Mapping[str, Any]) -> list[str]:
    """Ids of the options that are true in at least one consistent world."""
    answers = [answer_in(spec, world) for world in consistent_worlds(spec)]
    return [oid for oid, value in option_values.items() if value in answers]


def solve(spec: Spec, option_values: Mapping[str, Any]) -> str:
    """The id of the one correct option; PuzzleError if there are none or several.

    This also catches a puzzle whose clues leave several worlds open and so several
    options possible."""
    ids = consistent_option_ids(spec, option_values)
    if len(ids) != 1:
        raise PuzzleError(f"expected exactly one consistent option, found {len(ids)}: {ids}")
    return ids[0]


# ---------------------------------------------------------------- wording


def _a(name: str) -> str:
    return f"an {name}" if name[0] in "aeiou" else f"a {name}"


def _the(name: str) -> str:
    return f"the {name}"


def _truth_prompt(spec: TruthChainSpec) -> str:
    first = "always tells the truth" if spec.first_truthful else "always lies"
    lines = [
        "Each person either always tells the truth or always lies.",
        f"{spec.names[0]} {first}.",
    ]
    for i in range(1, len(spec.names)):
        said = "tells the truth" if spec.claims[i - 1] else "lies"
        lines.append(f'{spec.names[i]} says: "{spec.names[i - 1]} {said}."')
    lines.append(f"Does {spec.names[-1]} tell the truth?")
    return "\n".join(lines)


def _swap_prompt(spec: SwapSpec) -> str:
    lines = [f"{n} holds {_a(o)}." for n, o in zip(spec.names, spec.objects, strict=True)]
    lines.append("Then they swap objects, one pair at a time, in this order:")
    for k, (a, b) in enumerate(spec.swaps, start=1):
        lines.append(f"{k}. {spec.names[a]} and {spec.names[b]} swap.")
    lines.append(f"What does {spec.names[spec.target]} hold at the end?")
    return "\n".join(lines)


_NUMBER_WORDS = {3: "Three", 4: "Four", 5: "Five", 6: "Six"}


def _clue_text(clue: Clue) -> str:
    if clue.kind == "at":
        return f"{_the(clue.item).capitalize()} is in position {clue.position}."
    if clue.kind == "not_at":
        return f"{_the(clue.item).capitalize()} is not in position {clue.position}."
    assert clue.other is not None
    if clue.kind == "left_of":
        return f"{_the(clue.item).capitalize()} is somewhere to the left of {_the(clue.other)}."
    return f"{_the(clue.item).capitalize()} is directly next to {_the(clue.other)}."


def _order_prompt(spec: OrderSpec) -> str:
    n = len(spec.items)
    lines = [
        f"{_NUMBER_WORDS[n]} objects are in a row, in positions 1 to {n} counting from the left. "
        "Use the clues to work out the order."
    ]
    names = [_the(i) for i in spec.items]
    lines.append(f"The objects are: {', '.join(names[:-1])} and {names[-1]}.")
    lines += [f"- {_clue_text(c)}" for c in spec.clues]
    lines.append(f"Which object is in position {spec.position}?")
    return "\n".join(lines)


def _option_text(spec: Spec, value: Any) -> str:
    if isinstance(spec, TruthChainSpec):
        who = spec.names[-1]
        return f"Yes, {who} tells the truth." if value else f"No, {who} lies."
    return str(value)


# ---------------------------------------------------------------- building puzzles


@dataclass(frozen=True)
class Puzzle:
    """A generated item together with the facts it came from (so tests can re-solve it)."""

    spec: Spec | None  # None for the attention item, which has nothing to solve
    option_values: tuple[Any, ...]  # option_values[i] belongs to option id A, B, ...
    item: Item


def _ids(n: int) -> list[str]:
    return [chr(ord("A") + i) for i in range(n)]


def _finish(
    spec: Spec,
    distractors: list[Any] | None,
    letter_counts: Counter[str],
    *,
    item_id: str,
    task_type: str,
    prompt: str,
    difficulty: int,
    seed: int,
    is_practice: bool,
    rng: random.Random,
) -> Puzzle:
    """Place the options, run the solver (the uniqueness guarantee), and build the item.

    The correct option goes at the letter used least so far for this task type (ties broken
    by the item's own random stream), so correct letters are balanced over the file. With
    distractors=None the options are fixed as Yes, No (truth_chain)."""
    worlds = consistent_worlds(spec)
    if len(worlds) != 1:
        raise PuzzleError("the facts do not determine a single world")
    correct = answer_in(spec, worlds[0])
    if distractors is None:
        values = [True, False]
    else:
        n = len(distractors) + 1
        fewest = min(letter_counts[letter] for letter in _ids(n))
        slot = rng.choice(
            [i for i, letter in enumerate(_ids(n)) if letter_counts[letter] == fewest]
        )
        shuffled = rng.sample(distractors, len(distractors))
        values = [*shuffled[:slot], correct, *shuffled[slot:]]
    by_id = dict(zip(_ids(len(values)), values, strict=True))
    answer = solve(spec, by_id)
    item = Item(
        item_id=item_id,
        task_type=task_type,
        prompt=prompt,
        options=tuple(Option(id=i, text=_option_text(spec, v)) for i, v in by_id.items()),
        answer=answer,
        difficulty=difficulty,
        seed=seed,
        generator_version=GENERATOR_VERSION,
        is_fake=True,
        is_practice=is_practice,
        is_attention=False,
    )
    return Puzzle(spec=spec, option_values=tuple(by_id.values()), item=item)


def _make_truth_chain(
    rng: random.Random, size: int, want_yes: bool, counts: Counter[str], **meta: Any
) -> Puzzle:
    """The answer is chosen first (for balance); the last claim is then set to produce it."""
    names = tuple(rng.sample(NAMES, size))
    first = rng.random() < 0.5
    claims = [rng.random() < 0.5 for _ in range(size - 2)]
    status = first
    for claim in claims:
        status = claim == status
    # The last person tells the truth exactly when their claim matches the previous status.
    claims.append(status if want_yes else not status)
    spec = TruthChainSpec(names, first, tuple(claims))
    return _finish(
        spec,
        None,
        counts,
        task_type="truth_chain",
        prompt=_truth_prompt(spec),
        difficulty=size,
        rng=rng,
        **meta,
    )


def _make_swap(
    rng: random.Random, people: int, swaps: int, counts: Counter[str], **meta: Any
) -> Puzzle:
    for _ in range(200):
        names = tuple(rng.sample(NAMES, people))
        objects = tuple(rng.sample(OBJECTS, people))
        pairs: list[tuple[int, int]] = []
        while len(pairs) < swaps:
            a, b = rng.sample(range(people), 2)
            pair = (min(a, b), max(a, b))
            if not pairs or pairs[-1] != pair:  # undoing the previous swap would be silly
                pairs.append(pair)
        target = rng.randrange(people)
        spec = SwapSpec(names, objects, tuple(pairs), target)
        (final,) = consistent_worlds(spec)
        if final[target] == objects[target]:
            continue  # the answer would be the object they started with: too easy
        others = [o for o in objects if o != final[target]]
        return _finish(
            spec,
            rng.sample(others, min(3, len(others))),
            counts,
            task_type="swap_tracking",
            prompt=_swap_prompt(spec),
            difficulty=swaps,
            rng=rng,
            **meta,
        )
    raise PuzzleError("could not build a swap puzzle")


def _true_clues(order: tuple[str, ...]) -> list[Clue]:
    """Every clue that is true of the hidden order, as the pool to draw from."""
    n = len(order)
    pool: list[Clue] = []
    for i, item in enumerate(order):
        pool.append(Clue("at", item, position=i + 1))
        pool += [Clue("not_at", item, position=p + 1) for p in range(n) if p != i]
        for j in range(i + 1, n):
            pool.append(Clue("left_of", item, order[j]))
            if j == i + 1:
                pool.append(Clue("next_to", item, order[j]))
    return pool


def _make_order(rng: random.Random, size: int, counts: Counter[str], **meta: Any) -> Puzzle:
    items = tuple(rng.sample(OBJECTS, size))
    hidden = tuple(rng.sample(items, size))
    pool = _true_clues(hidden)
    # Favour relative clues; absolute "at" clues give the answer away too directly.
    weights = [1 if c.kind == "at" else 3 for c in pool]
    clues: list[Clue] = []
    while len(_order_worlds(items, tuple(clues))) != 1:
        clue = rng.choices(pool, weights)[0]
        if clue not in clues:
            clues.append(clue)
    for clue in list(clues):  # drop clues that turned out to be unnecessary
        rest = tuple(c for c in clues if c != clue)
        if len(_order_worlds(items, rest)) == 1:
            clues = list(rest)
    given = {c.position for c in clues if c.kind == "at"}
    open_positions = [p for p in range(1, size + 1) if p not in given] or list(range(1, size + 1))
    spec = OrderSpec(items, tuple(clues), rng.choice(open_positions))
    (answer_world,) = _order_worlds(items, spec.clues)
    items_answer = answer_world[spec.position - 1]
    return _finish(
        spec,
        [x for x in items if x != items_answer],
        counts,
        task_type="order_deduction",
        prompt=_order_prompt(spec),
        difficulty=len(clues),
        rng=rng,
        **meta,
    )


def _attention_item(seed: int) -> Puzzle:
    item = Item(
        item_id="attn-01",
        task_type="attention_check",
        prompt="To show you are reading carefully, choose the option that says Blue.",
        options=tuple(
            Option(id=i, text=t)
            for i, t in zip("ABCD", ("Red", "Green", "Blue", "Gray"), strict=True)
        ),
        answer="C",
        difficulty=1,  # placeholder: the attention item has no real difficulty
        seed=seed,
        generator_version=GENERATOR_VERSION,
        is_fake=True,
        is_practice=False,
        is_attention=True,
    )
    return Puzzle(spec=None, option_values=(), item=item)  # no puzzle behind it


def generate_puzzles(seed: int) -> list[Puzzle]:
    """All puzzles for one seed: per task type, one easy practice puzzle then scored
    puzzles of growing sizes; then one attention-check item. Each puzzle has its own
    random stream, Random(f"{seed}/{item_id}"), so it can be rebuilt alone."""
    puzzles: list[Puzzle] = []
    seen_prompts: set[str] = set()
    # truth_chain answers are decided up front: half Yes, half No, in a seeded order.
    yes_list = [i % 2 == 0 for i in range(SCORED_PER_TYPE)]
    random.Random(f"{seed}/truth_chain").shuffle(yes_list)
    for task_type in TASK_TYPES:
        prefix = _PREFIX[task_type]
        counts: Counter[str] = Counter()  # correct letters used so far, scored items only
        slots = [(f"{prefix}-p1", True, 0)]
        slots += [(f"{prefix}-{k + 1:02d}", False, k) for k in range(SCORED_PER_TYPE)]
        for item_id, is_practice, k in slots:
            for attempt in range(50):  # a repeated prompt is rare; just draw again
                rng = random.Random(f"{seed}/{item_id}/{attempt}")
                meta = {"item_id": item_id, "seed": seed, "is_practice": is_practice}
                if task_type == "truth_chain":
                    puzzle = _make_truth_chain(
                        rng,
                        4 if is_practice else 4 + k % 3,
                        is_practice or yes_list[k],
                        counts,
                        **meta,
                    )
                elif task_type == "swap_tracking":
                    people, swaps = (3, 3) if is_practice else (3 + k % 3, 3 + (k * 2 + k // 3) % 4)
                    puzzle = _make_swap(rng, people, swaps, counts, **meta)
                else:
                    puzzle = _make_order(rng, 4 if is_practice else 4 + k % 2, counts, **meta)
                if puzzle.item.prompt not in seen_prompts:
                    seen_prompts.add(puzzle.item.prompt)
                    if not is_practice:
                        counts[puzzle.item.answer] += 1
                    puzzles.append(puzzle)
                    break
            else:
                raise PuzzleError(f"could not build a distinct puzzle for {item_id}")
    puzzles.append(_attention_item(seed))
    return puzzles


EXAMPLE_SEED = 9001  # a seed of its own: worked-example puzzles are never scored items


def generate_example_puzzles(seed: int = EXAMPLE_SEED, study_seed: int = 1) -> list[Puzzle]:
    """One small puzzle per task type for the worked examples (ids tc-ex, sw-ex, od-ex).

    The ids and the seed differ from `generate_puzzles`, and a puzzle whose prompt is one of
    the study puzzles (made from `study_seed`, default 1 like the demo file) is drawn again,
    so an example is never a scored or practice item. They are flagged neither practice nor
    attention (they are not items at all). The worked solutions are written by hand
    (materials/worked_examples.yaml).
    """
    taken = {p.item.prompt for p in generate_puzzles(study_seed)}
    puzzles: list[Puzzle] = []
    for task_type in TASK_TYPES:
        item_id = f"{_PREFIX[task_type]}-ex"
        for attempt in range(50):
            rng = random.Random(f"{seed}/{item_id}/{attempt}")
            meta = {"item_id": item_id, "seed": seed, "is_practice": False}
            counts: Counter[str] = Counter()
            if task_type == "truth_chain":
                puzzle = _make_truth_chain(rng, 4, rng.random() < 0.5, counts, **meta)
            elif task_type == "swap_tracking":
                puzzle = _make_swap(rng, 3, 3, counts, **meta)
            else:
                puzzle = _make_order(rng, 4, counts, **meta)
            if puzzle.item.prompt not in taken:
                puzzles.append(puzzle)
                break
        else:
            raise PuzzleError(f"could not build a distinct example puzzle for {item_id}")
    return puzzles


# ---------------------------------------------------------------- writing the file


class _Dumper(yaml.SafeDumper):
    """Writes multi-line text as readable blocks."""


def _str_representer(dumper: yaml.SafeDumper, value: str) -> yaml.ScalarNode:
    style = "|" if "\n" in value else None
    return dumper.represent_scalar("tag:yaml.org,2002:str", value, style=style)


_Dumper.add_representer(str, _str_representer)

_HEADER = (
    "# Invented demo puzzles, generated by `python -m materials.generate --seed {seed}`.\n"
    "# Do not edit by hand: regenerate instead. Every item is fake (is_fake: true).\n"
)


def render_yaml(seed: int) -> str:
    """The whole file as text. Field order is fixed by the item model, so output is stable."""
    items = [p.item.model_dump(mode="json") for p in generate_puzzles(seed)]
    body = yaml.dump(
        {"items": items},
        Dumper=_Dumper,
        sort_keys=False,
        allow_unicode=True,
        default_flow_style=False,
        width=1000,
    )
    return _HEADER.format(seed=seed) + body


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Generate invented puzzles with unique answers.")
    parser.add_argument("--seed", type=int, default=1, help="random seed (default 1)")
    parser.add_argument("--out", type=Path, required=True, help="output YAML path")
    args = parser.parse_args(argv)
    args.out.write_text(render_yaml(args.seed), encoding="utf-8", newline="\n")
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
