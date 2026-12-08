"""What a language model is shown, and how its answer is read.

The prompt for a step is built only from the public state the API sends to the participant
screens (the same response a person's browser gets): the step text, the item and its options,
the aid text and label, the worked example, comprehension questions, practice feedback and
progress. `FIELDS_USED` lists those fields, and a test checks that each one is a field of the
public state and is also read by the web step components, so the model sees the same materials
as people. The answer key never appears: the API does not send one (a worked example's
solution is public on purpose, as on the screen).

Reading the answer. A model is asked to end its reply with `ANSWER: <option id>`. The reader
takes the last such line and matches it to an option id or option text exactly (ignoring case,
brackets and quotes). If it cannot, it returns `None`: an answer is never guessed.

Pure functions, no network, no key.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Literal

PROMPT_VERSION = "1"

SYSTEM_PROMPT = (
    "You are taking part in a research study as a participant. The text of each step is "
    "given to you as it would appear on a participant's screen. Read it and respond as it "
    "asks. Your responses are recorded and scored. Follow the answer format named after "
    "each question."
)

# Public-state fields the prompts are built from (dotted names are fields of an object).
FIELDS_USED = frozenset(
    {
        "kind",
        "text",
        "item.prompt",
        "item.options",
        "item.aid_text",
        "item.aid_label",
        "aid_text",
        "aid_label",
        "worked_example.prompt",
        "worked_example.options",
        "worked_example.solution",
        "worked_example.correct_option",
        "comprehension_questions",
        "comprehension_failed",
        "comprehension_attempts_left",
        "comprehension_wrong_question_ids",
        "practice_feedback",
        "progress",
    }
)

# Public-state fields the participant screens do not turn into step content, each with the
# reason the prompt leaves it out. A test checks that every field the screens read is either in
# FIELDS_USED or here, so nothing a person sees can be missing from the prompt unnoticed.
LEFT_OUT = {
    "revision": "protocol detail: the runner sends it back; nothing a person reads",
    "status": "the runner reads it to know when the study has ended",
    "mode": "page chrome (demo or live banner)",
    "is_demo": "page chrome (demo banner)",
    "explain_mode": "a demo-only side panel for visitors, not part of a step",
    "title": "page header; the model is told the study text itself",
    "scratch_pad": "a text box; the model's reply is stored as the scratch text instead",
    "log_events": "browser events (paste, blur): a model has no browser",
    "honeypot_field": "a hidden field for detecting scripts; not shown to anyone",
    "id": "internal ids appear as the option or question ids already shown in brackets",
    "correct_option": "shown only in a worked example, where it is used",
}

Expect = Literal["none", "option", "answers", "text"]


@dataclass(frozen=True)
class StepPrompt:
    kind: str
    body: str  # what the step shows
    expects: Expect  # what the runner must send back
    instruction: str = ""  # the answer format (ours, not the study's)
    options: tuple[tuple[str, str], ...] = ()  # (id, text) of a single question
    questions: tuple[tuple[str, tuple[tuple[str, str], ...]], ...] = ()  # comprehension

    @property
    def message(self) -> str:
        return self.body + (f"\n\n{self.instruction}" if self.instruction else "")

    def first_answer_reply(self, known: dict[str, str] | None = None) -> str:
        """A well-formed reply that picks the first option everywhere, or the option in `known`
        (comprehension answers from the researcher's own config, for dry runs, so a dry run
        gets as far as a real one would). Never sent to a model."""
        if self.expects == "option":
            return f"ANSWER: {self.options[0][0]}"
        if self.expects == "answers":
            known = known or {}
            return "\n".join(
                f"ANSWER {qid}: {known.get(qid, opts[0][0])}" for qid, opts in self.questions
            )
        return "No comment."


def _options_text(options: list[dict]) -> str:
    return "\n".join(f"[{o['id']}] {o['text']}" for o in options)


def _aid(label: str | None, text: str | None) -> str:
    return f"{label or 'Aid'}:\n{text}" if text else ""


def _joined(*parts: str) -> str:
    return "\n\n".join(p for p in parts if p)


def build_step(state: dict[str, Any]) -> StepPrompt:
    """The prompt for the public state of one step."""
    kind = state["kind"]
    if kind in ("practice", "item"):
        item = state["item"]
        progress = state.get("progress")
        head = f"{progress['label'].capitalize()} {progress['current']} of {progress['total']}"
        feedback = state.get("practice_feedback")
        shown = (
            f"Feedback on your previous answer: you chose [{feedback['chosen_option']}]; the "
            f"correct option was [{feedback['correct_option']}]."
            if feedback
            else ""
        )
        body = _joined(
            shown,
            head,
            _aid(item.get("aid_label"), item.get("aid_text")),
            item["prompt"],
            _options_text(item["options"]),
        )
        return StepPrompt(
            kind,
            body,
            "option",
            "Think it through briefly, then end your reply with a last line of the form "
            "`ANSWER: <option id>`, using the id in square brackets.",
            options=tuple((o["id"], o["text"]) for o in item["options"]),
        )
    if kind == "comprehension":
        questions = state["comprehension_questions"]
        notes = []
        if state.get("comprehension_failed"):
            notes.append(
                "Not every answer was correct. Read the questions again and try once more."
            )
        left = state.get("comprehension_attempts_left")
        if left is not None:
            notes.append(
                "You have 1 attempt left." if left == 1 else f"You have {left} attempts left."
            )
        wrong = state.get("comprehension_wrong_question_ids") or ()
        if wrong:
            notes.append("Marked as wrong last time: " + ", ".join(wrong) + ".")
        retry = "\n".join(notes)
        blocks = [
            f"Question {q['id']}: {q['prompt']}\n{_options_text(q['options'])}" for q in questions
        ]
        return StepPrompt(
            kind,
            _joined(state.get("text") or "", retry, *blocks),
            "answers",
            "Reply with one line per question of the form `ANSWER <question id>: <option id>`.",
            questions=tuple(
                (q["id"], tuple((o["id"], o["text"]) for o in q["options"])) for q in questions
            ),
        )
    if kind in ("recall", "final"):
        return StepPrompt(
            kind,
            state.get("text") or "",
            "text",
            "Reply in a few sentences.",
        )
    if kind == "aid":
        return StepPrompt(kind, _aid(state.get("aid_label"), state.get("aid_text")), "none")
    if kind == "example":
        ex = state["worked_example"]
        body = _joined(
            "Worked example",
            ex["prompt"],
            _options_text(ex["options"]),
            f"Solution: {ex['solution']}",
            f"Correct option: [{ex['correct_option']}]",
        )
        return StepPrompt(kind, _joined(state.get("text") or "", body), "none")
    return StepPrompt(kind, state.get("text") or "", "none")  # consent, instructions, ...


# Reading answers -----------------------------------------------------------------------

_ANSWER = re.compile(r"^\W*ANSWER\s*[:=]\s*(.+)$", re.IGNORECASE | re.MULTILINE)
_QUESTION_ANSWER = re.compile(r"^\W*ANSWER\s+(\S+?)\s*[:=]\s*(.+)$", re.IGNORECASE | re.MULTILINE)
_STRIP = " \t\r\n[]()*\"'`<>.,;"


def _match(candidate: str, options: tuple[tuple[str, str], ...]) -> str | None:
    """The option id the candidate names exactly, or None."""
    wanted = candidate.strip(_STRIP).lower()
    if not wanted:
        return None
    for oid, text in options:
        if wanted in (oid.lower(), text.strip(_STRIP).lower()):
            return oid
    # "B) the second one": an id followed by a closing mark, not by more words.
    starts = [
        oid for oid, _ in options if re.match(rf"{re.escape(oid.lower())}(?=[)\].:\-]|$)", wanted)
    ]
    return starts[0] if len(starts) == 1 else None


def parse_option(reply: str, options: tuple[tuple[str, str], ...]) -> str | None:
    """The option id in the last `ANSWER:` line of `reply`; None if there is none or it does
    not name exactly one option."""
    found = _ANSWER.findall(reply)
    return _match(found[-1], options) if found else None


def parse_answers(
    reply: str, questions: tuple[tuple[str, tuple[tuple[str, str], ...]], ...]
) -> dict[str, str] | None:
    """One option id per question, or None unless every question has a clear answer."""
    given: dict[str, str] = {}
    for qid, text in _QUESTION_ANSWER.findall(reply):
        given[qid.strip(_STRIP)] = text
    out: dict[str, str] = {}
    for qid, options in questions:
        choice = _match(given.get(qid, ""), options)
        if choice is None:
            return None
        out[qid] = choice
    return out
