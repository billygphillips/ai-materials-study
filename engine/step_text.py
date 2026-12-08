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


# The design decisions each step reflects, for explain mode (demo mode only). Built from the
# study's config where studies differ, in plain words. Two rules: a line never says which
# condition should do better or what an answer is, and the text depends on the config, the
# step kind and (between studies) whether a demo visitor chose the condition, which is fixed for
# the session, never on the item on screen, so the attention item cannot be told apart.
def _design_line(config: StudyConfig) -> str:
    design = config.design
    if design.type == "within":
        return (
            "Within-subjects design: every participant works with and without the aid, so the "
            "analysis compares each person with themselves."
        )
    return (
        "Between-subjects design: each participant is placed in one condition, so the analysis "
        "compares groups of people."
    )


def _counterbalancing_line(config: StudyConfig, demo_chosen: bool = False) -> str | None:
    design = config.design
    if design.type == "between":
        if demo_chosen:
            return (
                "Counterbalancing: in a real study the server balances how many participants go "
                "into each condition. In this demo session the condition was chosen, so this "
                "session is left out of any analysis."
            )
        return (
            "Counterbalancing: the server balances how many participants go into each "
            "condition, using a counter, not a choice made by the participant or the researcher."
        )
    parts = []
    if design.condition_assignment == "balanced_per_task":
        parts.append("which task types come with the aid is balanced across participants")
    if len(design.task_types) > 1:
        if design.task_order == "latin_square":
            parts.append("the order of the task types is rotated (a Latin square)")
        else:
            parts.append("the task types always come in the same order")
    if design.starting_condition == "balanced":
        parts.append("whether the first block has the aid is balanced")
    if not parts:
        return None
    return "Counterbalancing: " + "; ".join(parts) + "."


def _arms_line(config: StudyConfig) -> str | None:
    """What aid arms are and how they are assigned, without saying which arm a participant is
    in or what any arm's source is (explain mode must not reveal either)."""
    arms = config.arms
    if arms is None:
        return None
    n_aids = len(arms.aid_arms)
    unaided = " and one arm without an aid" if arms.include_no_aid else ""
    head = f"Aid arms: this study compares {n_aids} different aids{unaided}. "
    if config.design.type == "within":
        how = (
            "Each block uses one arm, and the server rotates which task type gets which arm "
            "across participants, so every arm meets every task type equally often."
        )
    else:
        how = (
            "The server puts each participant into one arm, using a counter, so the arms have "
            "equal numbers of participants."
        )
    return (
        head
        + how
        + " The arm and the source of each aid are recorded with every answer but are never "
        "shown to a participant, and this panel leaves them out as well."
    )


def _contrasts_line(config: StudyConfig) -> str | None:
    arms = config.arms
    if arms is None:
        return None
    n = len(arms.planned_contrasts())
    return (
        f"Comparisons fixed in advance: {n} comparisons are planned before any data are "
        "collected (each aid against no aid, where there is one, and the pairs of aids the "
        "config declares). Their p-values are adjusted together with Holm's method, so the "
        "number of comparisons cannot be chosen after seeing results."
    )


def _scoring_line(config: StudyConfig) -> str:
    return (
        "Scoring on the server: the correct answer to a scored puzzle never reaches the browser, "
        "so it cannot be read from the page."
    )


def _scratch_line(config: StudyConfig) -> str | None:
    pad = config.flow.scratch_pad
    if pad.enabled and pad.record:
        return (
            "Scratch pad: the working-out is stored with the answer, marked as working, and is "
            "never scored."
        )
    return None


def _aid_label_line(config: StudyConfig) -> str:
    if config.arms is not None:
        labels = {a.label or config.materials.aid_label for a in config.arms.aid_arms}
        if len(labels) > 1:
            return (
                "Aid and its origin: the arms show participants different labels, which can "
                "tell them where an aid came from (the validator warns about this). The source "
                "is recorded with each answer but is not shown to them."
            )
    label = config.materials.aid_label
    return (
        f"Aid and its origin: participants see only the label '{label}'. Where the aid came "
        "from is recorded with each answer but is not shown to them."
    )


def explain_decisions(config: StudyConfig, kind: str, demo_chosen: bool = False) -> list[str]:
    """The design decisions a step of this kind reflects, in plain words, for explain mode.

    Generated from the config, so two studies can differ. Depends on the config, the step kind
    and (for a between study) whether a demo visitor chose the condition, which is fixed for the
    session; never on which item is on screen.
    """
    lines: list[str | None] = []
    if kind == "consent":
        lines = ["Consent comes first: no puzzle response is recorded until it is given."]
    elif kind == "instructions":
        lines = [
            _design_line(config),
            _counterbalancing_line(config, demo_chosen),
            (
                "The instructions text is written by the study."
                if config.flow.instructions_text is not None
                else "The built-in instructions are built from the study's config, so every "
                "participant in a condition reads the same words."
            ),
            _arms_line(config),
        ]
    elif kind == "practice":
        lines = [
            "Practice is not scored: it is there so people can learn the format, and a practice "
            "result never enters the analysis.",
            "Feedback on practice puzzles is worked out on the server too.",
            _scratch_line(config),
        ]
    elif kind == "comprehension":
        check = config.flow.comprehension_check
        if check is not None:
            lines = ["The check is marked on the server, not in the browser."]
            if check.must_pass:
                lines.append(
                    f"Attempt limit: a participant who has not passed after {check.max_attempts} "
                    f"{'attempt' if check.max_attempts == 1 else 'attempts'} is stopped, so "
                    "nobody reaches the scored puzzles without passing the check."
                )
            else:
                lines.append(
                    "The check is not a gate: a participant continues after a failed attempt."
                )
    elif kind == "aid":
        lines = [
            _aid_label_line(config),
            _counterbalancing_line(config, demo_chosen),
            _arms_line(config),
            f"Aid display: {_aid_display(config)}",
        ]
    elif kind == "example":
        lines = [
            "A worked example is shown before the aided puzzles so that using the aid is not "
            "left to guesswork.",
            _aid_label_line(config),
        ]
    elif kind == "item":
        lines = [
            _design_line(config),
            _scoring_line(config),
            _scratch_line(config),
        ]
        if config.checks.attention_item:
            lines.append(
                "Attention item: one of the puzzles checks that people are reading. It is "
                "numbered and shown like the others, and its position is not given in advance. "
                "It is not scored and is not part of the accuracy analysis."
                + (
                    " Failing it is one of the exclusion rules, fixed in advance."
                    if "failed_attention_item" in config.exclusions
                    else ""
                )
            )
        if config.materials.aid_display in ("with_each_item", "both"):
            lines.append(_aid_label_line(config))
            lines.append(f"Aid display: {_aid_display(config)}")
    elif kind == "recall":
        lines = [
            "The free-text answer is stored for the researcher to read and is not scored.",
        ]
    elif kind == "feedback":
        lines = [
            "The feedback text is written by the study."
            if config.flow.step_text.feedback is not None
            else "The built-in feedback message is a pause between blocks and says nothing "
            "about results."
        ]
    elif kind == "final":
        lines = ["The closing questions are stored with the session and are not scored."]
    elif kind == "complete":
        lines = ["The debrief says what the study was about once the participant is done."]
        lines.append(_contrasts_line(config))
        if config.exclusions:
            lines.append(
                "Exclusions are fixed in advance: the rules for leaving a session out are written "
                "in the config before any data are collected, not chosen after seeing results."
            )
    return [line for line in lines if line]


def _aid_display(config: StudyConfig) -> str:
    where = config.materials.aid_display
    if where == "before_block":
        return "the aid is shown on its own page before an aided block."
    if where == "with_each_item":
        return "the aid is shown with each puzzle in an aided block."
    return "the aid is shown before an aided block and again with each puzzle."


# Every kind of step, so the route can send the whole map and the panel can show the list for
# the screen it is on (the practice-feedback screen uses the practice list).
STEP_KINDS = tuple(_PURPOSES)


def explain_decisions_by_kind(
    config: StudyConfig, demo_chosen: bool = False
) -> dict[str, list[str]]:
    return {kind: explain_decisions(config, kind, demo_chosen) for kind in STEP_KINDS}
