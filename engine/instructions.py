"""The instructions participants read, generated from the study config.

Studies differ (which tasks, whether there is an aid, when it is shown), so one fixed text
would describe most of them wrongly. `build_instructions` writes the text from the frozen
config; a study may replace it with `flow.instructions_text`.

The generated text never says which condition is expected to do better, never says where an
aid came from (its source), and never contains anything from the answer keys. It uses only
config fields that are meant for participants: task type names, `aid_label`, `aid_display`.
Paragraphs are separated by a blank line.
"""

from __future__ import annotations

from engine.config import StudyConfig


def _task_name(task_type: str) -> str:
    return task_type.replace("_", " ")


def _join(names: list[str]) -> str:
    if len(names) <= 1:
        return "".join(names)
    return ", ".join(names[:-1]) + " and " + names[-1]


def _count(n: int, noun: str) -> str:
    return f"{n} {noun}" if n == 1 else f"{n} {noun}s"


def build_instructions(config: StudyConfig, *, aided: bool = True) -> str:
    """The instructions text for a study: the override if there is one, else generated.

    `aided` matters only in a between design: participants in the unaided condition get no
    sentence about an aid (they are not told one exists or that others get one, so nobody
    learns they are in the control group). Within designs everyone sees both, so it is ignored.
    """
    override = config.flow.instructions_text
    if override is not None:
        return override

    design = config.design
    materials = config.materials
    label = materials.aid_label
    scored = len(design.task_types) * design.items_per_block
    total = scored + (1 if config.checks.attention_item else 0)  # attention counts in "N of M"
    kinds = _join([_task_name(t) for t in design.task_types])

    paragraphs = [
        f"In this study you will solve {_count(total, 'puzzle')}. Each puzzle has several "
        f"answer options and exactly one is correct. "
        f"{'Puzzle type' if len(design.task_types) == 1 else 'Puzzle types'}: {kinds}."
    ]

    # The aid: what it is called and when it appears. Unaided between participants hear nothing.
    show_aid = design.type == "within" or aided
    if show_aid:
        if materials.aid_display == "before_block":
            where = "on its own page before the puzzles it goes with"
        elif materials.aid_display == "with_each_item":
            where = "next to each puzzle it goes with"
        else:
            where = "on its own page before the puzzles it goes with, and again next to each puzzle"
        if design.type == "within":
            who = (
                f'Some groups of puzzles come with a "{label}" and some do not. '
                f"When there is one, it is shown {where}."
            )
        else:
            who = f'Your puzzles come with a "{label}". It is shown {where}.'
        paragraphs.append(f"{who} You may use it or not; work in the way that suits you.")
        if config.flow.worked_example:
            paragraphs.append(
                f'Where a "{label}" is shown, a solved example of that kind of puzzle '
                "comes with it."
            )

    # What comes first.
    first: list[str] = []
    if config.practice_items > 0:
        first.append(
            f"{_count(config.practice_items, 'practice puzzle')} (not counted, and you will "
            "see whether your answer was right)"
        )
    if config.flow.comprehension_check is not None:
        first.append("a short comprehension check about these instructions")
    if first:
        paragraphs.append("Before the puzzles you will do " + _join(first) + ".")
    check = config.flow.comprehension_check
    if check is not None and check.must_pass:
        paragraphs.append(
            "You need to answer every comprehension question correctly to continue. You have "
            f"{_count(check.max_attempts, 'attempt')}; if you do not pass, the study ends."
        )
    during: list[str] = []
    if config.flow.recall_question_per_block:
        during.append("a short question")
    if config.flow.feedback_after_block:
        during.append("a short message")
    if during:
        paragraphs.append("After each group of puzzles you will get " + _join(during) + ".")
    n_final = len(config.flow.final_questions)
    if n_final:
        paragraphs.append(f"At the end you will answer {_count(n_final, 'short question')}.")

    if config.flow.scratch_pad.enabled:
        note = "A scratch pad is offered for working things out. Do not type personal details."
        if config.flow.scratch_pad.record:
            note += " What you type there is stored with your answers."
        paragraphs.append(note)
    if config.checks.log_events:
        paragraphs.append(
            "The study records some browser activity, such as switching to another tab "
            "or pasting text, to check the quality of the data."
        )
    paragraphs.append("Answer each puzzle on your own, without outside help.")
    return "\n\n".join(paragraphs)
