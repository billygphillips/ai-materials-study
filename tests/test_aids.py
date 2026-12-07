"""Tests for the aid model, the demo strategy library and the hints demo materials."""

import json
from collections import Counter
from pathlib import Path

import pytest

from engine.aids import Aid, load_aids
from engine.materials import MaterialsError, load_items

ROOT = Path(__file__).resolve().parent.parent
STRATEGIES = ROOT / "aids" / "demo_strategies_v1.jsonl"
HINTS = ROOT / "aids" / "demo_hints_v1.jsonl"
HINT_PUZZLES = ROOT / "materials" / "hints_puzzles.yaml"
TASK_TYPES = ("truth_chain", "swap_tracking", "order_deduction")


def _good(**changes: object) -> dict:
    base = {
        "aid_id": "x-1",
        "text": "Do the thing.",
        "task_type": "truth_chain",
        "source": "ai",
        "source_run": "demo_run_001",
        "generation": 1,
        "score": 0.5,
        "is_fake": True,
    }
    return {**base, **changes}


def _write(tmp_path: Path, lines: list[str]) -> Path:
    path = tmp_path / "aids.jsonl"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


# ---------------------------------------------------------------- strategy library


def test_strategies_validate_and_are_fake() -> None:
    aids = load_aids(STRATEGIES)
    assert aids
    assert all(a.is_fake for a in aids)
    assert all(a.item_id is None for a in aids)
    assert len({a.aid_id for a in aids}) == len(aids)


def test_each_task_type_has_at_least_two_strategies() -> None:
    counts = Counter(a.task_type for a in load_aids(STRATEGIES))
    for task_type in TASK_TYPES:
        assert counts[task_type] >= 2
    assert set(counts) == set(TASK_TYPES)


def test_every_jsonl_line_validates() -> None:
    for path in (STRATEGIES, HINTS):
        lines = [x for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]
        assert lines
        for line in lines:
            Aid.model_validate(json.loads(line))


def test_strategy_texts_are_60_to_150_words() -> None:
    for aid in load_aids(STRATEGIES):
        assert 60 <= len(aid.text.split()) <= 150, aid.aid_id


# ---------------------------------------------------------------- hints demo


def test_hint_puzzles_validate() -> None:
    items = load_items(HINT_PUZZLES)
    assert all(i.is_fake for i in items)
    scored = [i for i in items if not i.is_practice and not i.is_attention]
    assert len(scored) == 8
    assert all(i.task_type == "anagram" for i in scored)
    assert sum(i.is_practice for i in items) == 1
    assert sum(i.is_attention for i in items) == 1


def test_anagram_has_exactly_one_matching_option() -> None:
    for item in load_items(HINT_PUZZLES):
        if item.task_type != "anagram":
            continue
        scrambled = item.prompt.split(":")[-1].strip()
        matches = [
            o.id for o in item.options if sorted(o.text.lower()) == sorted(scrambled.lower())
        ]
        assert matches == [item.answer], item.item_id
        assert scrambled.lower() not in {o.text for o in item.options}  # really scrambled


def test_anagram_option_texts_are_distinct() -> None:
    for item in load_items(HINT_PUZZLES):
        texts = [o.text for o in item.options]
        assert len(set(texts)) == len(texts), item.item_id


def test_anagram_answer_letters_are_balanced() -> None:
    scored = [i for i in load_items(HINT_PUZZLES) if i.task_type == "anagram" and not i.is_practice]
    counts = Counter(i.answer for i in scored)
    assert max(counts.values()) - min(counts.get(c, 0) for c in "ABCD") <= 1


def test_every_scored_puzzle_has_a_hint() -> None:
    items = load_items(HINT_PUZZLES)
    scored_ids = {i.item_id for i in items if i.task_type == "anagram" and not i.is_practice}
    hints = load_aids(HINTS)
    attention_ids = {i.item_id for i in items if i.is_attention}
    own = [h for h in hints if h.item_id not in attention_ids]
    assert all(h.is_fake and h.text for h in hints)
    assert all(h.task_type == "anagram" for h in own)
    assert sorted(h.item_id for h in own) == sorted(scored_ids)  # one hint each, no strays
    # the attention item has its own hint too, so it looks like the other puzzles
    assert sorted(h.item_id for h in hints if h.item_id in attention_ids) == sorted(attention_ids)


def test_hints_do_not_give_the_answer() -> None:
    answers = {
        i.item_id: next(o.text for o in i.options if o.id == i.answer)
        for i in load_items(HINT_PUZZLES)
    }
    for hint in load_aids(HINTS):
        assert answers[hint.item_id] not in hint.text.lower()


# ---------------------------------------------------------------- loader errors


def test_loader_names_file_line_and_field(tmp_path: Path) -> None:
    path = _write(tmp_path, [json.dumps(_good()), json.dumps(_good(aid_id="x-2", score="high"))])
    with pytest.raises(MaterialsError, match=r"aids\.jsonl: line 2: score"):
        load_aids(path)


def test_loader_rejects_unknown_field(tmp_path: Path) -> None:
    path = _write(tmp_path, [json.dumps(_good(extra=1))])
    with pytest.raises(MaterialsError, match="line 1: extra"):
        load_aids(path)


def test_loader_rejects_bad_json_and_duplicates(tmp_path: Path) -> None:
    path = _write(tmp_path, ["{not json", json.dumps(_good()), json.dumps(_good())])
    with pytest.raises(MaterialsError) as err:
        load_aids(path)
    assert "line 1: invalid JSON" in str(err.value)
    assert "line 3: duplicate aid_id 'x-1'" in str(err.value)


def test_loader_missing_file(tmp_path: Path) -> None:
    with pytest.raises(MaterialsError, match="cannot read file"):
        load_aids(tmp_path / "nope.jsonl")


def test_every_anagram_has_a_near_miss_option() -> None:
    """A wrong option of the same length that shares all but one letter with the scramble."""
    for item in load_items(HINT_PUZZLES):
        if item.task_type != "anagram":
            continue
        scrambled = Counter(item.prompt.split(":")[-1].strip().lower())
        near = [
            o.id
            for o in item.options
            if o.id != item.answer
            and len(o.text) == sum(scrambled.values())
            and sum((Counter(o.text.lower()) & scrambled).values()) == sum(scrambled.values()) - 1
        ]
        assert near, item.item_id


def test_aids_without_generation_or_score_load(tmp_path: Path) -> None:
    line = _good()
    del line["generation"], line["score"], line["source_run"]
    (aid,) = load_aids(_write(tmp_path, [json.dumps(line)]))
    assert aid.generation is None and aid.score is None and aid.source_run is None


@pytest.mark.parametrize("source", ["ai", "human", "generic", "none"])
def test_each_source_value_loads(tmp_path: Path, source: str) -> None:
    (aid,) = load_aids(_write(tmp_path, [json.dumps(_good(source=source))]))
    assert aid.source == source


def test_unknown_source_is_refused(tmp_path: Path) -> None:
    with pytest.raises(MaterialsError, match="source"):
        load_aids(_write(tmp_path, [json.dumps(_good(source="mixed"))]))


def test_source_is_required(tmp_path: Path) -> None:
    line = _good()
    del line["source"]
    with pytest.raises(MaterialsError, match="source"):
        load_aids(_write(tmp_path, [json.dumps(line)]))


def test_old_library_with_author_type_is_refused_with_a_clear_message(tmp_path: Path) -> None:
    with pytest.raises(MaterialsError, match=r"line 1.*author_type.*removed.*set `source`"):
        load_aids(_write(tmp_path, [json.dumps(_good(author_type="ai"))]))


def test_old_run_id_source_is_refused_with_a_clear_message(tmp_path: Path) -> None:
    old = _good(source="demo_run_001")
    del old["source_run"]
    with pytest.raises(MaterialsError, match=r"line 1.*Rename.*`source_run`"):
        load_aids(_write(tmp_path, [json.dumps(old)]))


def test_demo_aids_are_marked_as_ai_written_and_keep_their_run() -> None:
    for path in (STRATEGIES, HINTS):
        aids = load_aids(path)
        assert {a.source for a in aids} == {"ai"}
        assert all(a.source_run for a in aids)
