"""The text of the participant steps other than the instructions (drafted by an agent, see #69).

Like the instructions, this text is the same for every condition of a study: it never mentions
an aid, never says which condition should do better and never says where an aid came from. In
a between design the unaided group is not told that an aid exists, so nothing here may name one.
Paragraphs are separated by a blank line. A study cannot replace these texts yet (only
`flow.instructions_text` is configurable).
"""

from __future__ import annotations

from engine.config import StudyConfig

_DEMO_NOTE = (
    "This is a demonstration with invented puzzles. Nothing you enter is used in research, "
    "and the data is deleted after 24 hours."
)

_FINAL_QUESTIONS = {
    "used_outside_help": (
        "Did you use anything outside this page while answering, such as a search engine, "
        "a chat assistant or another person? Please answer honestly. Your answer is only "
        "used to describe the data."
    ),
}


def _events_in_words(config: StudyConfig) -> list[str]:
    """Plain words for the logged browser events (blur and visibility are both 'leaving')."""
    events = config.checks.log_events
    words = []
    if "paste" in events:
        words.append("pasting text")
    if "copy" in events:
        words.append("copying text")
    if "blur" in events or "visibility" in events:
        words.append("leaving the tab")
    return words


def _recorded(config: StudyConfig) -> str:
    """What the study stores, built from the config so the consent matches what happens."""
    text = (
        "The study stores an ID from the link you followed (not your name), your answers, "
        "when you gave them and how long each took."
    )
    words = _events_in_words(config)
    if words:
        joined = ", ".join(words[:-1]) + " or " + words[-1] if len(words) > 1 else words[0]
        text += f" It also records some browser activity: {joined}."
    flow = config.flow
    if flow.scratch_pad.enabled and flow.scratch_pad.record:
        text += " What you type in the scratch pad is stored too."
    return text + " Do not type personal details anywhere in the study."


def consent_text(config: StudyConfig) -> str:
    demo = config.mode == "demo"
    parts = [
        (
            "This is a demonstration of a short research study. You will solve puzzles on "
            "this page."
            if demo
            else "You are invited to take part in a short research study. You will solve "
            "puzzles on this page."
        ),
        "Taking part is voluntary. You can stop at any time by closing the page. Answers "
        "given before you stop may still be stored.",
        _recorded(config),
    ]
    if demo:
        parts.append(_DEMO_NOTE)
    else:
        parts.append("Results are reported for groups of people, not for individuals.")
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
    parts = ["Thank you for taking part. Your answers are saved."]
    if config.mode == "demo":
        parts.append("This demonstration showed how a short study works. " + _DEMO_NOTE)
    else:
        parts.append(
            "The study looked at how people solve short puzzles under different conditions. "
            "Results are reported for groups of people, not for individuals."
        )
    return "\n\n".join(parts)


def screened_out_text() -> str:
    return (
        "Thank you for your time. You cannot continue with this study, so it ends here. "
        "Nothing more is needed from you."
    )
