"""The text of the participant steps other than the instructions (drafted by an agent, see #69).

Like the instructions, this text is the same for every condition of a study: it never mentions
an aid, never says which condition should do better and never says where an aid came from. In
a between design the unaided group is not told that an aid exists, so nothing here may name one.
Paragraphs are separated by a blank line. A study replaces a text with `flow.step_text.<step>`
(and the instructions with `flow.instructions_text`). An override replaces the built-in text
entirely and is returned unchanged: nothing is added, not even the demo-only note. A live
study must override the consent and debrief (the launch guard in engine/validate.py).
"""

from __future__ import annotations

from engine.config import StudyConfig

DEMO_NOTE = "Nothing you enter is used in research."
# Demo copies delete visitors' sessions after this long (api/cleanup.py); the sentence says so.
DEMO_DELETION = "Demo data is deleted after 24 hours."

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
        words.append("leaving this page")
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
    if config.flow.step_text.consent is not None:
        return config.flow.step_text.consent
    demo = config.mode == "demo"
    parts = [
        (
            "This is a demonstration of a short research study, with invented puzzles. You "
            "will solve puzzles on this page."
            if demo
            else "You are invited to take part in a short research study. You will solve "
            "puzzles on this page."
        ),
        "Taking part is voluntary. You can stop at any time by closing the page. Answers "
        "given before you stop may still be stored.",
        _recorded(config),
    ]
    if demo:
        parts.append(f"{DEMO_NOTE} {DEMO_DELETION}")
    else:
        parts.append("Results are reported for groups of people, not for individuals.")
    parts.append("Press continue to agree and take part.")
    return "\n\n".join(parts)


def comprehension_text(config: StudyConfig) -> str:
    if config.flow.step_text.comprehension is not None:
        return config.flow.step_text.comprehension
    text = "Answer these questions about the instructions you have just read."
    check = config.flow.comprehension_check
    if check is not None and check.must_pass:
        text += " Every answer must be correct to continue."
    return text


def recall_text(config: StudyConfig) -> str:
    if config.flow.step_text.recall is not None:
        return config.flow.step_text.recall
    return (
        "In a sentence or two, describe how you worked out the answers to the last group "
        "of puzzles."
    )


def feedback_text(config: StudyConfig) -> str:
    if config.flow.step_text.feedback is not None:
        return config.flow.step_text.feedback
    return "You have finished this group of puzzles. Your answers are saved."


def final_text(config: StudyConfig, name: str | None) -> str:
    if name in config.flow.step_text.final:
        return config.flow.step_text.final[name]
    if name in _FINAL_QUESTIONS:
        return _FINAL_QUESTIONS[name]
    label = (name or "question").replace("_", " ")
    return f"Please answer this question: {label}."


def complete_text(config: StudyConfig) -> str:
    if config.flow.step_text.complete is not None:
        return config.flow.step_text.complete
    parts = ["Thank you for taking part. Your answers are saved."]
    if config.mode == "demo":
        parts.append(
            "This demonstration showed how a short study works. " + DEMO_NOTE + " " + DEMO_DELETION
        )
    else:
        parts.append(
            "The study looked at how people solve short puzzles under different conditions. "
            "Results are reported for groups of people, not for individuals."
        )
    return "\n\n".join(parts)


def screened_out_text(config: StudyConfig) -> str:
    if config.flow.step_text.screened_out is not None:
        return config.flow.step_text.screened_out
    return (
        "Thank you for your time. You cannot continue with this study, so it ends here. "
        "Nothing more is needed from you."
    )


# What each step is for, shown by explain mode (demo mode only). Plain words, the same for
# every condition: it says what the step does, never which condition should do better.
_PURPOSES = {
    "consent": "Consent comes first, so people agree before anything is recorded.",
    "instructions": "Everyone in a condition reads the same instructions, so differences in "
    "results do not come from differences in what people were told.",
    "practice": "Practice puzzles are not scored. They let people learn the format first.",
    "comprehension": "A short check that the instructions were understood, before scored work.",
    "aid": "The aid is shown only to the conditions that get one.",
    "example": "A worked example shows how the aid is used on a solved puzzle.",
    "item": "Each scored puzzle records the answer and how long it took. The server scores "
    "it; the page never receives the answer key.",
    "recall": "A free-text question about how the puzzles were solved.",
    "feedback": "A short pause between groups of puzzles.",
    "final": "Closing questions, for example whether outside help was used.",
    "complete": "The debrief: what the study was about and what happens to the data.",
}


def explain_purpose(kind: str) -> str:
    """What a step is for, for explain mode. Unknown kinds get a neutral sentence."""
    return _PURPOSES.get(kind, "This step is part of the study flow.")
