"""Study configuration: models, mode rules, loading, hashing and JSON Schema.

A study is described by one YAML file. This module turns it into validated Pydantic
models. Every model forbids unknown fields, so a typo in the YAML is an error rather than
a silently ignored setting. The data dictionary and `docs/config.schema.json` are
generated from the field descriptions below.

Out of scope here: checking that material files exist and the launch guard (issue #21).
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    TypeAdapter,
    ValidationError,
    ValidationInfo,
    field_validator,
    model_validator,
)


class _UniqueKeyLoader(yaml.SafeLoader):
    """SafeLoader that rejects a repeated key (plain safe_load silently keeps the last)."""

    def construct_mapping(self, node: yaml.MappingNode, deep: bool = False) -> dict[Any, Any]:
        seen: set[Any] = set()
        for key_node, _ in node.value:
            key = self.construct_object(key_node, deep=True)
            try:
                is_duplicate = key in seen
            except TypeError:  # unhashable key, e.g. a list used as a key
                raise yaml.constructor.ConstructorError(
                    None, None, "mapping keys must be plain scalars", key_node.start_mark
                ) from None
            if is_duplicate:
                raise yaml.constructor.ConstructorError(
                    None, None, f"duplicate key '{key}'", key_node.start_mark
                )
            seen.add(key)
        return super().construct_mapping(node, deep)


class ConfigError(ValueError):
    """The config could not be read or is invalid. The message names the file and fields."""


class _Model(BaseModel):
    """Base for every config block: unknown fields are errors, and models are read-only
    (frozen), so a validated config cannot change after its hash was taken."""

    model_config = ConfigDict(extra="forbid", frozen=True)


# ---------------------------------------------------------------- design


class Design(_Model):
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

    @field_validator("task_types")
    @classmethod
    def _task_types_unique(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if len(set(value)) != len(value):
            raise ValueError("task_types must not contain duplicates")
        return value

    @model_validator(mode="after")
    def _conditions_match_design_type(self) -> Design:
        if self.type == "between":
            if self.conditions is None or len(self.conditions) < 2:
                raise ValueError("a between design needs conditions with at least 2 names")
            if len(set(self.conditions)) != len(self.conditions):
                raise ValueError("conditions must be unique")
        elif self.conditions is not None:
            raise ValueError("a within design must not set conditions")
        return self


class Materials(_Model):
    problems: str = Field(description="Path to the puzzle items file, stored as written.")
    aid_library: str | None = Field(
        default=None, description="Path to the aid library (JSONL); null if the study has no aids."
    )
    aid_kind: Literal["strategy_text", "hint_text"] = Field(
        default="strategy_text", description="Kind of aid shown to participants."
    )
    aid_selection: Literal["random_within_task"] = Field(
        default="random_within_task", description="How an aid is picked for an aided block."
    )


# ---------------------------------------------------------------- flow, checks, caps


class ComprehensionCheck(_Model):
    must_pass: bool = Field(description="Participants must pass before the study continues.")
    max_attempts: int = Field(
        ge=1, description="Attempts allowed before the participant is stopped."
    )


class Flow(_Model):
    consent: bool = Field(default=True, description="Show a consent step.")
    comprehension_check: ComprehensionCheck | None = Field(
        default=None, description="Comprehension check settings; null to skip the check."
    )
    worked_example: bool = Field(default=False, description="Show a worked example in aid blocks.")
    scratch_pad: bool = Field(default=False, description="Offer a scratch pad while solving.")
    recall_question_per_block: bool = Field(
        default=False, description="Ask a recall question after each block."
    )
    feedback_after_block: bool = Field(default=False, description="Show feedback after each block.")
    final_questions: tuple[str, ...] = Field(
        default_factory=tuple, description="Names of questions asked at the end."
    )


class Checks(_Model):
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


class Caps(_Model):
    max_sessions: int = Field(ge=1, description="Maximum sessions allocated, incomplete included.")
    starts_per_ip_per_hour: int = Field(ge=1, description="Session starts allowed per IP per hour.")


# ---------------------------------------------------------------- participants


class Completion(_Model):
    mode: Literal["code", "redirect"] = Field(
        default="code", description="Show a completion code or redirect to another site."
    )
    code_prefix: str | None = Field(default=None, description="Prefix of the completion code.")
    redirect_url: str | None = Field(
        default=None, description="Redirect target when mode is redirect."
    )

    @model_validator(mode="after")
    def _redirect_needs_url(self) -> Completion:
        if self.mode == "redirect" and not self.redirect_url:
            raise ValueError("redirect_url is required when mode is redirect")
        return self


class Participants(_Model):
    id_param: str = Field(
        default="participant_id", description="URL parameter with the participant ID."
    )
    experiment_param: str = Field(
        default="experiment_id", description="URL parameter with the experiment ID."
    )
    allowlist: tuple[str, ...] | None = Field(
        default=None, description="Recruited participant IDs allowed in; null means open."
    )
    completion: Completion = Field(
        default_factory=Completion, description="What participants see when they finish."
    )


# ---------------------------------------------------------------- exclusions
# In YAML, `exclusions` is a list that mixes bare strings and one-key mappings:
#   - failed_attention_item            (a bare rule name)
#   - fraction_fast_above: 0.5         (a rule with a threshold)
# Bare names are a Literal; each mapping is a small model with exactly one required key,
# and extra="forbid" rejects mappings with any other or additional key.


class FractionFastAbove(_Model):
    fraction_fast_above: float = Field(
        ge=0, le=1, description="Exclude if the fraction of too-fast answers is above this."
    )


class BotFlagScoreAtLeast(_Model):
    bot_flag_score_at_least: int = Field(
        ge=0, description="Exclude if the bot flag score is at least this."
    )


ExclusionRule = (
    Literal["failed_attention_item", "incomplete_session"] | FractionFastAbove | BotFlagScoreAtLeast
)


class Analysis(_Model):
    primary: str = Field(description="Name of the pre-planned primary analysis.")
    secondary: tuple[str, ...] = Field(default_factory=tuple, description="Secondary analyses.")
    planned_n: int = Field(ge=1, description="Planned sample size, justified by the power curve.")


# ---------------------------------------------------------------- the whole config


class StudyConfig(_Model):
    study_id: str = Field(description="Short identifier of the study.")
    version: str = Field(description="Version of this config.")
    title: str = Field(description="Study title.")
    public_description: str = Field(default="", description="Short description for participants.")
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
    return config, warnings


def load_config(path: str | Path) -> tuple[StudyConfig, list[str]]:
    """Read a study YAML file. Returns (config, warnings); raises ConfigError on errors."""
    path = Path(path)
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ConfigError(f"{path}: cannot read file: {exc.strerror}") from exc
    try:
        data = yaml.load(text, Loader=_UniqueKeyLoader)  # a SafeLoader subclass: plain data only
    except yaml.YAMLError as exc:
        raise ConfigError(f"{path}: invalid YAML: {exc}") from exc
    return validate_config(data, source=str(path))


def config_hash(config: StudyConfig) -> str:
    """SHA-256 of the normalised config. Same settings give the same hash, whatever the YAML
    key order or whitespace. Frozen into each session to prove which config produced it."""
    normalised = json.dumps(config.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(normalised.encode("utf-8")).hexdigest()


def config_json_schema() -> dict[str, Any]:
    """JSON Schema of the config, for editors, docs and the data dictionary."""
    return StudyConfig.model_json_schema()
