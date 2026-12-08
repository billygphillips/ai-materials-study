"""Study configuration: models, mode rules, loading, hashing and JSON Schema.

A study is described by one YAML file. This module turns it into validated Pydantic
models. Every model forbids unknown fields, so a typo in the YAML is an error rather than
a silently ignored setting. The data dictionary and `docs/config.schema.json` are
generated from the field descriptions below.

Checks that need other files (materials exist, aids match items, the launch guard) are in
`engine/validate.py`.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Annotated, Any, Literal
from urllib.parse import urlsplit

import yaml
from pydantic import (
    AfterValidator,
    Field,
    TypeAdapter,
    ValidationError,
    ValidationInfo,
    field_validator,
    model_validator,
)

from engine.base import FrozenModel
from engine.yaml_io import load_yaml


class ConfigError(ValueError):
    """The config could not be read or is invalid. The message names the file and fields."""


def _not_blank(value: str) -> str:
    if not value.strip():
        raise ValueError("must not be empty or only whitespace")
    return value


# Participant-facing text that must contain something visible (the stored text is not changed).
NonBlankStr = Annotated[str, AfterValidator(_not_blank)]

# Config blocks are frozen (see FrozenModel) so that a validated config cannot change after
# its hash was taken.

# ---------------------------------------------------------------- design


class Design(FrozenModel):
    type: Literal["within", "between"] = Field(
        description="within: every participant sees both conditions; between: one condition each."
    )
    task_types: tuple[str, ...] = Field(
        min_length=1, description="Puzzle or task types used in the study, one block each."
    )
    blocks: Literal["one_per_task_type"] = Field(
        default="one_per_task_type", description="How blocks are formed from task types."
    )
    items_per_block: int = Field(default=2, ge=1, description="Scored items shown in each block.")
    condition_assignment: Literal["balanced_per_task", "balanced"] = Field(
        default="balanced_per_task",
        description="balanced_per_task: each task type gets the aid for half of participants "
        "(within designs); balanced: conditions are balanced across participants (between).",
    )
    task_order: Literal["latin_square", "fixed"] = Field(
        default="latin_square", description="How the order of blocks is varied across participants."
    )
    starting_condition: Literal["balanced", "aided", "unaided"] = Field(
        default="balanced", description="Whether the first block is aided, unaided or balanced."
    )
    conditions: tuple[str, ...] | None = Field(
        default=None,
        description="Condition names for between designs, for example [hint, no_hint].",
    )

    aided_condition: str | None = Field(
        default=None,
        description="Between designs: which of the conditions gets the aid, for example hint. "
        "Required for between designs; not allowed for within designs.",
    )

    @field_validator("task_types")
    @classmethod
    def _task_types_unique(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if len(set(value)) != len(value):
            raise ValueError("task_types must not contain duplicates")
        return value

    @model_validator(mode="after")
    def _conditions_match_design_type(self) -> Design:
        # Whether a between design must name its conditions is decided by StudyConfig: a
        # study with aid arms takes its conditions from the arms instead.
        if self.type == "between":
            if self.conditions is not None:
                if len(self.conditions) < 2:
                    raise ValueError("a between design needs conditions with at least 2 names")
                if len(set(self.conditions)) != len(self.conditions):
                    raise ValueError("conditions must be unique")
                if self.aided_condition is not None and self.aided_condition not in self.conditions:
                    raise ValueError(
                        f"aided_condition {self.aided_condition!r} is not one of the conditions "
                        f"{list(self.conditions)}"
                    )
        else:
            if self.conditions is not None:
                raise ValueError("a within design must not set conditions")
            if self.aided_condition is not None:
                raise ValueError("a within design must not set aided_condition")
        return self


class Materials(FrozenModel):
    problems: str = Field(
        description="Path to the puzzle items file, stored as written. Relative paths are "
        "relative to the repo root (the directory you run the command from)."
    )
    aid_library: str | None = Field(
        default=None,
        description="Path to the aid library (JSONL), relative to the repo root like problems. "
        "Required unless the study has aid arms (then each arm names its own library): every "
        "design compares an aided condition with an unaided one, so every study needs aids.",
    )
    worked_examples: str | None = Field(
        default=None,
        description="Path to the worked examples file (YAML), relative to the repo root like "
        "problems. Required when flow.worked_example is true: one example per task type.",
    )
    aid_kind: Literal["strategy_text", "hint_text", "text"] = Field(
        default="text",
        description="Researcher-facing description of the kind of aid (strategy_text and "
        "hint_text are the demos' kinds; text is any other written aid). Not shown to "
        "participants and does not change behaviour.",
    )
    aid_display: Literal["before_block", "with_each_item", "both"] = Field(
        description="Where the aid appears in an aided block. before_block: an aid step before "
        "the block; with_each_item: the aid text is attached to each item; both: both. "
        "Required, no default. per_item aids need with_each_item."
    )
    aid_label: NonBlankStr = Field(
        min_length=1,
        description="Participant-facing label shown with the aid, for example the word the "
        "study uses for its aid. Participant-facing text: wording is the researcher's. With "
        "aid arms this is the one label every arm shares unless an arm sets its own.",
    )
    aid_selection: Literal["random_within_task", "per_item"] = Field(
        default="random_within_task",
        description="How an aid is picked for an aided block. random_within_task: one random "
        "aid of the task type (for general aids such as strategies); per_item: the aid whose "
        "item_id is the item being shown (for item-specific aids such as hints).",
    )

    @model_validator(mode="after")
    def _per_item_aids_show_with_each_item(self) -> Materials:
        if self.aid_selection == "per_item" and self.aid_display != "with_each_item":
            raise ValueError(
                f"aid_selection per_item needs aid_display with_each_item, not "
                f"{self.aid_display} (a per-item aid belongs to one item, so there is no "
                "block-level aid to show before the block)"
            )
        return self


# ---------------------------------------------------------------- aid arms

NO_AID = "no_aid"  # reserved name of the arm without an aid
_ARM_NAME = r"^[a-z][a-z0-9_]{0,29}$"


class AidArm(FrozenModel):
    name: str = Field(
        pattern=_ARM_NAME,
        description="Name of the arm: lowercase letters, digits and _, starting with a letter "
        "(at most 30). Recorded with every response. `no_aid` is reserved for the arm "
        "without an aid.",
    )
    aid_library: str = Field(
        description="Path to this arm's aid library (JSONL), relative to the repo root. Aid ids "
        "must be unique across all arms' libraries."
    )
    source: Literal["ai", "human", "generic"] = Field(
        description="Who or what wrote this arm's aids. Every aid in the library must say the "
        "same, so a label cannot disagree with the data. Hidden from participants."
    )
    label: NonBlankStr | None = Field(
        default=None,
        description="Participant-facing label shown with this arm's aid. Null (the default): "
        "the shared materials.aid_label. Give arms different labels only on purpose: a "
        "label that differs can tell participants where an aid came from.",
    )

    @field_validator("name")
    @classmethod
    def _name_not_reserved(cls, value: str) -> str:
        if value == NO_AID:
            raise ValueError(f"{NO_AID!r} is reserved for the arm without an aid")
        return value


class Contrast(FrozenModel):
    a: str = Field(description="Name of the first aid arm. The estimate is a minus b.")
    b: str = Field(description="Name of the second aid arm.")


class Arms(FrozenModel):
    aid_arms: tuple[AidArm, ...] = Field(
        min_length=1, description="The aid arms, each with its own aid library and source."
    )
    include_no_aid: bool = Field(
        default=True,
        description="Whether the study also has an arm without an aid (named `no_aid`). When it "
        "does, each aid arm is compared with it by the planned analysis.",
    )
    contrasts: tuple[Contrast, ...] = Field(
        default_factory=tuple,
        description="Pairwise comparisons between aid arms, declared in advance, for example "
        "ai_strategy against generic_tip. The planned analysis computes these, each aid arm "
        "against no aid (when present), and nothing else. Holm's correction covers all of them.",
    )

    @model_validator(mode="after")
    def _arms_consistent(self) -> Arms:
        names = [arm.name for arm in self.aid_arms]
        if len(set(names)) != len(names):
            raise ValueError("arm names must be unique")
        libraries = [arm.aid_library for arm in self.aid_arms]
        if len(set(libraries)) != len(libraries):
            raise ValueError("two arms share one aid library file; each arm needs its own")
        if len(names) + self.include_no_aid < 2:
            raise ValueError("a study with arms needs at least 2 arms (add an arm or a no-aid arm)")
        seen: set[frozenset[str]] = set()
        for c in self.contrasts:
            for name in (c.a, c.b):
                if name == NO_AID:
                    raise ValueError(
                        f"contrast {c.a} vs {c.b}: each arm against {NO_AID} is computed "
                        "automatically; declare only comparisons between aid arms"
                    )
                if name not in names:
                    raise ValueError(
                        f"contrast {c.a} vs {c.b}: {name!r} is not an aid arm ({names})"
                    )
            if c.a == c.b:
                raise ValueError(f"contrast {c.a} vs {c.b}: an arm cannot be compared with itself")
            pair = frozenset((c.a, c.b))
            if pair in seen:
                raise ValueError(f"contrast {c.a} vs {c.b} is declared twice")
            seen.add(pair)
        if not self.include_no_aid and not self.contrasts:
            raise ValueError(
                "without a no-aid arm the planned analysis has nothing to compare: declare at "
                "least one contrast"
            )
        return self

    @property
    def arm_names(self) -> tuple[str, ...]:
        """All arm names in order: the aid arms, then no_aid when it is included."""
        return (*(a.name for a in self.aid_arms), *((NO_AID,) if self.include_no_aid else ()))

    def planned_contrasts(self) -> tuple[tuple[str, str, str], ...]:
        """Every planned comparison as (kind, a, b), estimate a minus b: each aid arm against
        no aid (kind arm_vs_no_aid, when present), then the declared contrasts (kind
        declared). Nothing else is ever computed."""
        planned: list[tuple[str, str, str]] = []
        if self.include_no_aid:
            planned += [("arm_vs_no_aid", a.name, NO_AID) for a in self.aid_arms]
        planned += [("declared", c.a, c.b) for c in self.contrasts]
        return tuple(planned)

    def arm(self, name: str) -> AidArm:
        for arm in self.aid_arms:
            if arm.name == name:
                return arm
        raise KeyError(name)


# ---------------------------------------------------------------- flow, checks, caps


class ComprehensionOption(FrozenModel):
    id: str = Field(min_length=1, description="Option id, for example A.")
    text: NonBlankStr = Field(min_length=1, description="Option text shown to the participant.")


class ComprehensionQuestion(FrozenModel):
    id: str = Field(min_length=1, description="Question id, unique within the check.")
    prompt: NonBlankStr = Field(min_length=1, description="Question text shown to the participant.")
    options: tuple[ComprehensionOption, ...] = Field(
        min_length=2, description="Answer options (ids unique within the question)."
    )
    answer: str = Field(
        description="Id of the correct option. An answer key: never sent to the browser."
    )

    @model_validator(mode="after")
    def _answer_is_an_option(self) -> ComprehensionQuestion:
        ids = [option.id for option in self.options]
        if len(set(ids)) != len(ids):
            raise ValueError(f"question {self.id!r}: option ids must be unique")
        if self.answer not in ids:
            raise ValueError(f"question {self.id!r}: answer {self.answer!r} is not one of {ids}")
        return self


class ComprehensionCheck(FrozenModel):
    must_pass: bool = Field(description="Participants must pass before the study continues.")
    max_attempts: int = Field(
        ge=1,
        description="Attempts allowed before the participant is stopped. Has no effect when "
        "must_pass is false: the participant continues after a failed attempt.",
    )
    show_wrong_questions: bool = Field(
        default=False,
        description="After a failed attempt, tell the participant which questions were wrong. "
        "Default false (hidden): with as many attempts as options, a guesser could pass by "
        "elimination, because each wrong id rules out an option. Set true only when "
        "max_attempts is below the smallest number of options of any question.",
    )
    questions: tuple[ComprehensionQuestion, ...] = Field(
        min_length=1,
        description="The questions. The server scores the answers; a pass needs all correct.",
    )

    @field_validator("questions")
    @classmethod
    def _question_ids_unique(
        cls, value: tuple[ComprehensionQuestion, ...]
    ) -> tuple[ComprehensionQuestion, ...]:
        ids = [q.id for q in value]
        if len(set(ids)) != len(ids):
            raise ValueError("question ids must be unique")
        return value


class ScratchPad(FrozenModel):
    enabled: bool = Field(default=True, description="Offer a scratch pad for each puzzle.")
    record: bool = Field(
        default=True,
        description="Store what participants type in the scratch pad. Ignored when enabled "
        "is false.",
    )


StepTextStr = Annotated[str, AfterValidator(_not_blank), Field(min_length=20, max_length=3000)]


class StepText(FrozenModel):
    """The researcher's own wording for the fixed steps. Each field replaces the built-in text
    of that step entirely and reaches the participant unchanged (no automatic additions)."""

    consent: StepTextStr | None = Field(
        default=None,
        description="Replaces the whole consent text, including the list of what is recorded: "
        "the researcher then lists what the study stores (the built-in text builds that list "
        "from this config). Required when mode is live and flow.consent is true. Separate "
        "paragraphs with a blank line. Null: use the built-in text.",
    )
    comprehension: StepTextStr | None = Field(
        default=None, description="Replaces the text above the comprehension questions."
    )
    recall: StepTextStr | None = Field(
        default=None, description="Replaces the recall question's prompt."
    )
    feedback: StepTextStr | None = Field(
        default=None, description="Replaces the message shown after a block."
    )
    final: dict[str, StepTextStr] = Field(
        default_factory=dict,
        description="Replaces the text of final questions, by question name. Every name must "
        "be listed in flow.final_questions.",
    )
    complete: StepTextStr | None = Field(
        default=None,
        description="Replaces the debrief shown at the end. Required when mode is live.",
    )
    screened_out: StepTextStr | None = Field(
        default=None, description="Replaces the text shown to someone who cannot continue."
    )


class Flow(FrozenModel):
    consent: bool = Field(default=True, description="Show a consent step.")
    comprehension_check: ComprehensionCheck | None = Field(
        default=None, description="Comprehension check settings; null to skip the check."
    )
    worked_example: bool = Field(
        default=False,
        description="Show a worked example (a solved puzzle of the block's task type) in aided "
        "blocks, after the aid and before the items. Needs materials.worked_examples.",
    )
    scratch_pad: ScratchPad = Field(
        default_factory=ScratchPad, description="Scratch pad settings while solving."
    )
    instructions_text: NonBlankStr | None = Field(
        default=None,
        min_length=20,
        max_length=3000,
        description="Replaces the instructions generated from this config (tasks, aid label, "
        "practice, comprehension check). Participant-facing: do not state the hypothesis, "
        "which condition should do better, or the aid's source. Separate paragraphs with a "
        "blank line. Null: use the generated text.",
    )
    step_text: StepText = Field(
        default_factory=StepText,
        description="The researcher's own text for the consent, debrief and other fixed steps. "
        "A live study must supply its consent (when flow.consent is true) and debrief.",
    )
    recall_question_per_block: bool = Field(
        default=False, description="Ask a recall question after each block."
    )
    feedback_after_block: bool = Field(default=False, description="Show feedback after each block.")
    final_questions: tuple[str, ...] = Field(
        default_factory=tuple, description="Names of questions asked at the end."
    )

    @model_validator(mode="after")
    def _final_text_names_exist(self) -> Flow:
        unknown = sorted(set(self.step_text.final) - set(self.final_questions))
        if unknown:
            raise ValueError(
                f"step_text.final names {unknown}, which are not in final_questions "
                f"{list(self.final_questions)}"
            )
        return self


class Checks(FrozenModel):
    attention_item: bool = Field(default=True, description="Include one attention-check item.")
    min_seconds_per_item: float = Field(
        default=3, ge=0, description="Answers faster than this count as too fast."
    )
    honeypot_field: bool = Field(
        default=True, description="Add a hidden field that only bots fill in."
    )
    log_events: tuple[Literal["paste", "copy", "blur", "visibility"], ...] = Field(
        default_factory=tuple, description="Browser events recorded for quality flags."
    )


class Caps(FrozenModel):
    max_sessions: int = Field(ge=1, description="Maximum sessions allocated, incomplete included.")
    starts_per_ip_per_hour: int = Field(ge=1, description="Session starts allowed per IP per hour.")


# ---------------------------------------------------------------- participants


LOCAL_HOSTS = ("localhost", "127.0.0.1", "::1")
_PREFIX_PATTERN = r"^[A-Za-z0-9_-]{1,20}$"
_PARAM_PATTERN = r"^[A-Za-z0-9_.-]{1,50}$"  # a URL query parameter name


_STUDY_CODE_PATTERN = r"^[A-Za-z0-9_-]{4,40}$"


def check_redirect_url(url: str) -> str:
    """Return the URL if it is safe to send participants to, else raise ValueError.

    Only https is allowed, or http for localhost (local testing). No credentials in the URL
    and no fragment (the code is added as a query parameter). The URL comes from the config
    only; the browser never takes a redirect target from the study link, so this check is
    what keeps the redirect from being an open redirect.
    """
    if url != url.strip() or not url.isprintable() or " " in url:
        raise ValueError("redirect_url must not contain spaces or control characters")
    if not url.isascii():
        raise ValueError(
            "redirect_url must be ASCII: write an international host name in punycode "
            "(xn--...) and percent-encode the rest"
        )
    parts = urlsplit(url)
    try:
        port = parts.port  # reading .port raises ValueError for a port outside 0 to 65535
    except ValueError:
        raise ValueError("redirect_url has an invalid port") from None
    if port == 0:  # no server listens on port 0, so a link to it can never work
        raise ValueError("redirect_url has an invalid port")
    host = parts.hostname
    if not host:
        raise ValueError("redirect_url must be a full URL with a host name")
    if not (parts.scheme == "https" or (parts.scheme == "http" and host in LOCAL_HOSTS)):
        raise ValueError("redirect_url must use https (http is allowed only for localhost)")
    if parts.username is not None or parts.password is not None or "@" in parts.netloc:
        raise ValueError("redirect_url must not contain a user name or password")
    if parts.fragment or url.endswith("#"):
        raise ValueError("redirect_url must not contain a # fragment")
    return url


class Completion(FrozenModel):
    mode: Literal["code", "redirect"] = Field(
        default="code",
        description="Show a completion code or redirect to another site. A platform that expects "
        "its own study-wide code can use `study_code`, or redirect mode with its code in "
        "`redirect_url` (for example Prolific's `cc=`).",
    )
    code_prefix: str | None = Field(
        default=None,
        pattern=_PREFIX_PATTERN,
        description="Prefix of the completion code (letters, digits, - and _; at most 20).",
    )
    study_code: str | None = Field(
        default=None,
        pattern=_STUDY_CODE_PATTERN,
        description="One code shown to every participant who completes (letters, digits, - and "
        "_; 4 to 40 characters), for platforms that give a single study-wide completion code. "
        "When set it replaces the per-session code (in redirect mode it is the `code` added to "
        "the address). Unset: each session gets its own code, which the researcher checks with "
        "`python -m cli completion-codes`.",
    )
    redirect_url: str | None = Field(
        default=None,
        description="Redirect target when mode is redirect: https, or http for localhost. "
        "The session's completion code is added as the query parameter `code`.",
    )

    @model_validator(mode="after")
    def _redirect_needs_url(self) -> Completion:
        if self.mode == "redirect" and not self.redirect_url:
            raise ValueError("redirect_url is required when mode is redirect")
        if self.redirect_url:
            check_redirect_url(self.redirect_url)
        return self


class Participants(FrozenModel):
    id_param: str = Field(
        default="participant_id",
        pattern=_PARAM_PATTERN,
        description="URL parameter with the participant ID.",
    )
    experiment_param: str = Field(
        default="experiment_id",
        pattern=_PARAM_PATTERN,
        description="URL parameter with the experiment ID.",
    )
    allowlist: tuple[str, ...] | None = Field(
        default=None,
        description="Recruited participant IDs allowed in (written in the config); only these "
        "may start a session. null means open. Never exported or sent to the browser.",
    )
    allowlist_file: str | None = Field(
        default=None,
        description="Path (relative to the repo root) of a text file with one allowed "
        "participant ID per line (blank lines and lines starting with # are ignored); an "
        "alternative to `allowlist` for a long list, kept out of the config hash. Set at most "
        "one of the two.",
    )
    completion: Completion = Field(
        default_factory=Completion, description="What participants see when they finish."
    )

    @model_validator(mode="after")
    def _params_differ(self) -> Participants:
        if self.allowlist is not None and self.allowlist_file is not None:
            raise ValueError("set allowlist or allowlist_file, not both")
        # `study_key` is the third, fixed link parameter.
        names = (self.id_param, self.experiment_param, "study_key")
        if len(set(names)) != len(names):
            raise ValueError(
                "id_param, experiment_param and study_key must be three different names"
            )
        return self


# ---------------------------------------------------------------- exclusions
# In YAML, `exclusions` is a list that mixes bare strings and one-key mappings:
#   - failed_attention_item            (a bare rule name)
#   - fraction_fast_above: 0.5         (a rule with a threshold)
# Bare names are a Literal; each mapping is a small model with exactly one required key,
# and extra="forbid" rejects mappings with any other or additional key.


class FractionFastAbove(FrozenModel):
    fraction_fast_above: float = Field(
        ge=0, le=1, description="Exclude if the fraction of too-fast answers is above this."
    )


class BotFlagScoreAtLeast(FrozenModel):
    bot_flag_score_at_least: int = Field(
        ge=0, description="Exclude if the bot flag score is at least this."
    )


ExclusionRule = (
    Literal["failed_attention_item", "incomplete_session"] | FractionFastAbove | BotFlagScoreAtLeast
)


class Analysis(FrozenModel):
    primary: str = Field(description="Name of the pre-planned primary analysis.")
    secondary: tuple[str, ...] = Field(default_factory=tuple, description="Secondary analyses.")
    planned_n: int = Field(ge=1, description="Planned sample size, justified by the power curve.")


# ---------------------------------------------------------------- the whole config


class StudyConfig(FrozenModel):
    study_id: str = Field(description="Short identifier of the study.")
    version: str = Field(description="Version of this config.")
    title: str = Field(
        description="Researcher-facing study title. Never shown to participants (it may state "
        "the hypothesis); they see participant_title."
    )
    public_description: str = Field(
        default="",
        description="Researcher-facing short description. Never shown to participants (it "
        "may state the hypothesis); they see participant_title.",
    )
    participant_title: NonBlankStr = Field(
        default="A short research study",
        min_length=3,
        max_length=80,
        description="Title participants see. Keep it neutral: do not state the hypothesis or "
        "name the aid's effect. Never the researcher's title.",
    )
    mode: Literal["demo", "live"] = Field(
        default="demo",
        description="demo: public demo, fake materials allowed; live: a real study.",
    )
    explain_mode: bool = Field(
        default=False, description="Show explanations of the design. Forced off in live mode."
    )
    practice_items: int = Field(
        default=1, ge=0, description="Practice puzzles before the comprehension check, not scored."
    )
    design: Design = Field(description="Study design.")
    materials: Materials = Field(description="Where puzzles and aids come from.")
    arms: Arms | None = Field(
        default=None,
        description="Optional: compare several aids (aid arms) in one study, randomised within "
        "it, with comparisons declared in advance. Null: one aid against no aid, as before.",
    )
    flow: Flow = Field(default_factory=Flow, description="Steps of the participant flow.")
    checks: Checks = Field(default_factory=Checks, description="Data quality checks.")
    caps: Caps = Field(description="Limits on sessions.")
    participants: Participants = Field(
        default_factory=Participants, description="Participant identification and completion."
    )
    exclusions: tuple[ExclusionRule, ...] = Field(
        default_factory=tuple, description="Exclusion rules, fixed before data are collected."
    )
    analysis: Analysis = Field(description="Planned analyses.")

    @model_validator(mode="after")
    def _arms_rules(self) -> StudyConfig:
        design, arms = self.design, self.arms
        if arms is None:
            if self.materials.aid_library is None:
                raise ValueError(
                    "materials.aid_library is required (or give the study aid arms, each with "
                    "its own library)"
                )
            if design.type == "between":
                if design.conditions is None or len(design.conditions) < 2:
                    raise ValueError("a between design needs conditions with at least 2 names")
                if design.aided_condition is None:
                    raise ValueError(
                        "a between design needs aided_condition (the condition with aids)"
                    )
            return self
        if self.materials.aid_library is not None:
            raise ValueError(
                "materials.aid_library must be left out when the study has arms: each arm names "
                "its own aid library"
            )
        if design.type == "between" and (design.conditions or design.aided_condition):
            raise ValueError(
                "a between design with arms takes its conditions from the arms: leave "
                "design.conditions and design.aided_condition out"
            )
        n_arms = len(arms.arm_names)
        if design.type == "within" and n_arms > len(design.task_types):
            raise ValueError(
                f"a within design with arms needs at least as many task types as arms, but there "
                f"are {n_arms} arms ({list(arms.arm_names)}) and {len(design.task_types)} task "
                "types. Each block uses one arm, and every participant must meet every arm to "
                "compare arms within a person, so a study with more arms than blocks would "
                "leave some arms unseen. Use fewer arms, add task types, or use a between design"
            )
        return self

    @field_validator("explain_mode")
    @classmethod
    def _live_mode_forces_explain_mode_off(cls, value: bool, info: ValidationInfo) -> bool:
        # Fields are validated in declaration order, so `mode` must be declared before
        # `explain_mode` for info.data["mode"] to exist here. Do not reorder them.
        # An invalid explain_mode (e.g. "maybe") fails before this runs, so it is still
        # reported as an error. The warning is produced by validate_config below.
        # model_copy is re-validated (next method). The only way around this is
        # model_construct, which skips validation by design; never use it for configs.
        return False if info.data.get("mode") == "live" else value

    def model_copy(self, *, update: dict[str, Any] | None = None, deep: bool = False):
        # Plain model_copy(update=...) skips validation, which would let a copy become
        # live with explain_mode on. Re-validate so every copy obeys the same rules.
        # `deep` is ignored: a re-validated copy is always a fresh object.
        return type(self).model_validate({**self.model_dump(), **(update or {})})


# ---------------------------------------------------------------- loading and validation


def validate_config(data: Any, source: str = "<config>") -> tuple[StudyConfig, list[str]]:
    """Validate a parsed config. Returns (config, warnings); raises ConfigError on errors.

    Warnings are plain strings returned beside the config: a tuple is the simplest thing
    that is easy to test.
    """
    if not isinstance(data, dict):
        raise ConfigError(f"{source}: the config must be a mapping of fields")
    try:
        config = StudyConfig.model_validate(data)
    except ValidationError as exc:
        lines = [
            f"{source}: {'.'.join(str(p) for p in err['loc']) or '(config)'}: {err['msg']}"
            for err in exc.errors()
        ]
        raise ConfigError("\n".join(lines)) from exc
    warnings: list[str] = []
    # The input is valid at this point, so coercion ("yes", 1, ...) cannot fail.
    if config.mode == "live" and TypeAdapter(bool).validate_python(data.get("explain_mode", False)):
        warnings.append(
            f"{source}: explain_mode is true but mode is live; explain_mode was forced to false"
        )
    texts = config.flow.step_text
    if texts.consent is not None and not config.flow.consent:
        warnings.append(
            f"{source}: flow.step_text.consent is set but flow.consent is false, so it is ignored"
        )
    pad = config.flow.scratch_pad
    if (
        config.mode == "live"
        and texts.consent is not None
        and pad.enabled
        and pad.record
        and "scratch" not in texts.consent.lower()
    ):
        warnings.append(
            f"{source}: the scratch pad is recorded but flow.step_text.consent does not "
            "mention it; the consent text you supply replaces the built-in list of what is "
            "recorded, so check that your text covers the scratch pad"
        )
    check = config.flow.comprehension_check
    if check is not None and check.show_wrong_questions:
        fewest = min(len(q.options) for q in check.questions)
        if check.max_attempts >= fewest:
            warnings.append(
                f"{source}: flow.comprehension_check.show_wrong_questions is true and "
                f"max_attempts ({check.max_attempts}) is at least the smallest number of "
                f"options ({fewest}): a guesser could pass by elimination"
            )
    if config.arms is not None:
        labels = {a.label or config.materials.aid_label for a in config.arms.aid_arms}
        if len(labels) > 1:
            warnings.append(
                f"{source}: the aid arms show participants different labels ({sorted(labels)}); "
                "a label that differs between arms can reveal where an aid came from. Leave "
                "arms.aid_arms[].label out so all arms share materials.aid_label"
            )
    return config, warnings


def load_config(path: str | Path) -> tuple[StudyConfig, list[str]]:
    """Read a study YAML file. Returns (config, warnings); raises ConfigError on errors."""
    path = Path(path)
    try:
        data = load_yaml(path)
    except OSError as exc:
        raise ConfigError(f"{path}: cannot read file: {exc.strerror}") from exc
    except yaml.YAMLError as exc:
        raise ConfigError(f"{path}: invalid YAML: {exc}") from exc
    return validate_config(data, source=str(path))


def config_hash(config: StudyConfig) -> str:
    """SHA-256 of the normalised config. Same settings give the same hash, whatever the YAML
    key order or whitespace. Frozen into each session to prove which config produced it."""
    data = config.model_dump(mode="json")
    # A study that sets no step text hashes as it did before the field existed, so adding the
    # optional field did not change the hash of any existing config.
    if not config.flow.step_text.model_dump(exclude_defaults=True):
        del data["flow"]["step_text"]
    # The same for the optional completion study code.
    if config.participants.completion.study_code is None:
        del data["participants"]["completion"]["study_code"]
    # The same for the optional aid arms: a study without arms hashes as before.
    if config.arms is None:
        del data["arms"]
    # And for the optional allowlist file path.
    if config.participants.allowlist_file is None:
        del data["participants"]["allowlist_file"]
    normalised = json.dumps(data, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(normalised.encode("utf-8")).hexdigest()


def config_json_schema() -> dict[str, Any]:
    """JSON Schema of the config, for editors, docs and the data dictionary."""
    return StudyConfig.model_json_schema()
