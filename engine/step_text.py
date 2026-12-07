"""The text of the participant steps other than the instructions (drafted by an agent, see #69).

Like the instructions, this text is the same for every condition of a study: it never mentions
an aid, never says which condition should do better and never says where an aid came from. In
a between design the unaided group is not told that an aid exists, so nothing here may name one.
Paragraphs are separated by a blank line. A study cannot replace these texts yet (only
`flow.instructions_text` is configurable).
"""

from __future__ import annotations

from engine.config import StudyConfig

_DEMO_NOTE = "This is a demonstration with invented puzzles. Nothing you enter is used in research."

_FINAL_QUESTIONS = {
    "used_outside_help": (
        "Did you use anything outside this page while answering, such as a search engine, "
        "a chat assistant or another person? Please answer honestly. Your answer is only "
        "used to describe the data."
    ),
}


def consent_text(config: StudyConfig) -> str:
    parts = [
        "You are invited to take part in a short research study. You will solve puzzles "
        "on this page.",
        "Taking part is voluntary. You can stop at any time by closing the page. Answers "
        "given before you stop may still be stored.",
        "The study stores your answers and the time each one takes, without your name. Do "
        "not type personal details anywhere in the study. Results are reported for groups "
        "of people, not for individuals.",
    ]
    if config.mode == "demo":
        parts.append(_DEMO_NOTE)
    parts.append("Press continue to agree and take part.")
    return "\n\n".join(parts)


def comprehension_text(config: StudyConfig) -> str:
    text = "Answer these questions about the instructions you have just read."
    check = config.flow.comprehension_check
    if check is not None and check.must_pass:
        text += " Every answer must be correct to continue."
    return text


def recall_text() -> str:
    return (
        "In a sentence or two, describe how you worked out the answers to the last group "
        "of puzzles."
    )


def feedback_text() -> str:
    return "You have finished this group of puzzles. Your answers are saved."


def final_text(name: str | None) -> str:
    if name in _FINAL_QUESTIONS:
        return _FINAL_QUESTIONS[name]
    label = (name or "question").replace("_", " ")
    return f"Please answer this question: {label}."


def complete_text(config: StudyConfig) -> str:
    parts = [
        "Thank you for taking part. Your answers are saved.",
        "The study looked at how people solve short puzzles under different conditions. "
        "Results are reported for groups of people, not for individuals.",
    ]
    if config.mode == "demo":
        parts.append(_DEMO_NOTE)
    return "\n\n".join(parts)


def screened_out_text() -> str:
    return (
        "Thank you for your time. You cannot continue with this study, so it ends here. "
        "Nothing more is needed from you."
    )
