"""The config reference page, generated from the config models.

`render_reference()` returns the Markdown (MDX) text of `docs-site/docs/config-reference.md`.
Everything about a field (name, type, required or default, allowed values, limits and
description) is read from the Pydantic models and their JSON Schema, so the page cannot drift
from the code. `python -m cli config-reference` writes the page, and `--check` (run in CI)
fails when the committed page differs from the generated one.

Two things are written by hand here because the models cannot say them: the short introduction,
and the notes on what `mode: live` forces or refuses (`LIVE_NOTES`, `CROSS_FIELD_RULES`). The
tests check that every field named in those notes exists and that the behaviour they describe is
real. The page is MDX, so text outside code spans has `{`, `}` and `<` escaped.
"""

from __future__ import annotations

import json
import re
import types
import typing
from typing import Any

from pydantic import BaseModel
from pydantic.fields import FieldInfo
from pydantic_core import PydanticUndefined

from engine.config import StudyConfig, _not_blank, config_json_schema
from engine.quality import LENIENT, STRICT

PAGE_PATH = "docs-site/docs/config-reference.md"

# What `mode: live` does, by note id: a field path (the note is shown on that field's row) or
# `env:NAME` (an environment variable of the API, shown in "Live mode at a glance"). Read from
# the validators in engine/config.py, the launch guard in engine/validate.py, engine/assign.py,
# engine/quality.py and api/. tests/test_config_reference_rules.py has one test per id that
# triggers the rule, and fails if an id has no test.
LIVE_NOTES: dict[str, str] = {
    "mode": (
        "`live` turns the launch guard on: `cli validate` refuses the study, and the API refuses "
        "to start, while it uses the built-in consent or debrief text or materials marked "
        "`is_fake: true`. A participant cannot choose their own condition. Sessions are flagged "
        "with the strict quality profile (see `exclusions[].bot_flag_score_at_least`)."
    ),
    "explain_mode": "Forced to `false` in `live` mode (a warning is printed; it is not an error).",
    "materials.problems": "Refused in `live` mode if any item is marked `is_fake: true`.",
    "materials.aid_library": "Refused in `live` mode if any aid is marked `is_fake: true`.",
    "materials.worked_examples": (
        "Refused in `live` mode if any worked example is marked `is_fake: true`."
    ),
    "arms.aid_arms[].aid_library": "Refused in `live` mode if any aid is marked `is_fake: true`.",
    "flow.consent": (
        "When `true` in `live` mode, `flow.step_text.consent` is required (the built-in consent "
        "is refused). When `false` there is no consent step and no consent text is needed."
    ),
    "flow.scratch_pad.record": (
        "In `live` mode with your own consent text, a warning is printed if the consent text "
        "does not mention the scratch pad while it is recorded."
    ),
    "flow.step_text.consent": (
        "Required in `live` mode when `flow.consent` is `true`; must not contain the "
        "demonstration note that the built-in demo text carries."
    ),
    "flow.step_text.complete": (
        "Required in `live` mode (the built-in debrief is refused); must not contain the "
        "demonstration note."
    ),
    "checks.log_events": (
        "The paste and tab-switch flags are built from these events. In `live` mode the strict "
        f"profile flags paste at {STRICT.paste_events_at_least} or more events (demo: "
        f"{LENIENT.paste_events_at_least}) and tab switches at "
        f"{STRICT.tab_switch_events_at_least} or more (demo: {LENIENT.tab_switch_events_at_least})."
    ),
    "caps.max_sessions": (
        "In `live` mode every allocated session counts, so deleted or abandoned sessions still "
        "use up places. A demo copy counts only the sessions that still exist."
    ),
    "exclusions[].bot_flag_score_at_least": (
        "`live` sessions are flagged with the strict quality profile, so the same score excludes "
        "more sessions than in a demo or bot run. Strict versus demo: too-fast share above "
        f"{STRICT.fast_fraction_above:g} ({LENIENT.fast_fraction_above:g}), paste events "
        f"{STRICT.paste_events_at_least} ({LENIENT.paste_events_at_least}), tab switches "
        f"{STRICT.tab_switch_events_at_least} ({LENIENT.tab_switch_events_at_least}), uniform "
        f"timing below {STRICT.uniform_cv_below:.0%} from {STRICT.uniform_min_items} items "
        f"({LENIENT.uniform_cv_below:.0%} from {LENIENT.uniform_min_items}). Calibrate the "
        "threshold with that in mind."
    ),
    "env:COMPLETION_SECRET": (
        "The API will not start a live study without it; at least 16 characters (it is mixed "
        "into every completion code, so set it once before the study starts)."
    ),
    "env:RESEARCHER_TOKEN": (
        "At least 16 characters when set. Without it the app starts, logs an error, and the "
        "studies list and dashboard refuse everyone."
    ),
}

# Rules between fields that a single field's type cannot show (see the validators in
# engine/config.py), by id. tests/test_config_reference_rules.py has a failing config for each.
CROSS_FIELD_RULES: dict[str, str] = {
    "per_item_display": (
        "`materials.aid_selection: per_item` needs `materials.aid_display: with_each_item`."
    ),
    "between_conditions": (
        "A `between` design without `arms` needs `design.conditions` (at least 2 unique names) "
        "and `design.aided_condition` (one of them)."
    ),
    "within_no_conditions": (
        "A `within` design must set neither `design.conditions` nor `design.aided_condition`."
    ),
    "aid_library_required": (
        "Without `arms`, `materials.aid_library` is required. With `arms`, leave it out: each arm "
        "names its own library."
    ),
    "arms_between_conditions": (
        "A `between` design with `arms` takes its conditions from the arms: setting "
        "`design.conditions` or `design.aided_condition` is an error, so leave both out."
    ),
    "arms_within_task_types": (
        "A `within` design with `arms` needs at least as many task types as arms, counting "
        "`no_aid` when `arms.include_no_aid` is true."
    ),
    "arms_unique": "Arm names are unique, and each arm has its own aid library file.",
    "arms_reserved": "`no_aid` is reserved: no aid arm may use that name.",
    "arms_contrasts": (
        "A contrast names two different aid arms (never `no_aid`: each arm against `no_aid` is "
        "computed automatically), and each pair is declared once."
    ),
    "arms_minimum": (
        "A study with `arms` needs at least 2 arms counting `no_aid`: one aid arm needs "
        "`arms.include_no_aid: true`."
    ),
    "arms_contrast_needed": (
        "With `arms.include_no_aid: false` there is no `no_aid` comparison, so at least one "
        "contrast must be declared (which needs at least 2 aid arms)."
    ),
    "step_text_final_names": (
        "`flow.step_text.final` may only name questions listed in `flow.final_questions`."
    ),
    "redirect_needs_url": (
        "`participants.completion.mode: redirect` needs `participants.completion.redirect_url`."
    ),
    "redirect_url_checks": (
        "Whenever `redirect_url` is set (in either mode) it must be a full URL with a host and "
        "ASCII characters only (write an international host name in punycode), `https` (or "
        "`http` for `localhost`, `127.0.0.1` or `::1`), with a valid port, and with no spaces, "
        "no user name or password and no `#` fragment."
    ),
    "allowlist_exclusive": (
        "Set `participants.allowlist` or `participants.allowlist_file`, not both."
    ),
    "link_params_differ": (
        "`participants.id_param`, `participants.experiment_param` and the fixed `study_key` must "
        "be three different names."
    ),
    "comprehension_options": (
        "In a comprehension question the option ids are unique and `answer` is one of them."
    ),
    "comprehension_ids": "Comprehension question ids are unique within the check.",
}

# Warnings that do not depend on the mode (printed by `cli validate`; the study still loads).
WARNING_RULES: dict[str, str] = {
    "consent_ignored": (
        "Warning: `flow.step_text.consent` is set but `flow.consent` is false, so it is ignored."
    ),
    "elimination": (
        "Warning: `flow.comprehension_check.show_wrong_questions` is true and `max_attempts` is "
        "at least the smallest number of options of any question: a guesser could pass by "
        "elimination."
    ),
    "arm_labels": (
        "Warning: aid arms show participants different labels (`arms.aid_arms[].label`); a "
        "label that differs can reveal where an aid came from."
    ),
}

INTRO = """\
A study is described by one YAML file. This page lists every field it accepts. It is generated
from the models in `engine/config.py`, so it cannot drift from the code: a test and a CI check
fail if this page is not what `python -m cli config-reference` writes.

Unknown fields are errors, so a typo is caught instead of ignored. Check a file and the
materials it points to with:

```bash
uv run python -m cli validate config/strategy_demo.yaml
```

The demo configs show a complete file each: `config/strategy_demo.yaml` (a within design with
strategy aids), `config/hints_demo.yaml` (a between design with per-item hints) and
`config/arms_demo.yaml` (several aids compared in one study). They are in the
[repository](https://github.com/billygphillips/ai-materials-study/tree/main/config).
A machine-readable version of this page is `docs/config.schema.json` (`python -m cli schema`).

How to read the tables: a field marked **required** has no default and must be written. For the
others the default is what the study uses when the field is left out. Fields marked **Live mode**
behave differently, or are refused, when `mode: live`; the checks that need other files (the
materials exist, the aids match the items, the launch guard) run in `cli validate`.
"""


# ------------------------------------------------------------------ text helpers


def _escape(text: str) -> str:
    """Make text safe for MDX: escape `{`, `}`, `<`, `>`, `|` outside backtick code spans."""
    parts = re.split(r"(`[^`]*`)", text)
    out: list[str] = []
    for i, part in enumerate(parts):
        if i % 2 == 1:  # a code span: braces are literal there, only the table bar needs care
            out.append(part.replace("|", "\\|"))
        else:
            for old, new in (
                ("\\", "\\\\"),
                ("{", "\\{"),
                ("}", "\\}"),
                ("<", "&lt;"),
                (">", "&gt;"),
                ("|", "\\|"),
            ):
                part = part.replace(old, new)
            out.append(part)
    return "".join(out)


def _code(value: Any) -> str:
    text = json.dumps(value) if value == "" or not isinstance(value, str) else value
    return f"`{text}`"


def _anchor(path: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", path.lower()).strip("-")


# ------------------------------------------------------------------ model walking


def _models_in(annotation: Any) -> list[type[BaseModel]]:
    """Every model class named inside a type annotation, in order."""
    found: list[type[BaseModel]] = []
    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        return [annotation]
    for arg in typing.get_args(annotation):
        for model in _models_in(arg):
            if model not in found:
                found.append(model)
    return found


def _is_list(annotation: Any) -> bool:
    origin = typing.get_origin(annotation)
    if origin in (tuple, list):
        return True
    if origin in (typing.Union, types.UnionType):
        return any(_is_list(a) for a in typing.get_args(annotation))
    return False


class _Section:
    def __init__(self, path: str, models: list[type[BaseModel]]) -> None:
        self.path = path  # "" for the top level, "flow.step_text", "arms.aid_arms[]"
        self.models = models


def _sections() -> list[_Section]:
    """The top level, then every nested block, depth first in field order."""
    sections: list[_Section] = []

    def visit(path: str, models: list[type[BaseModel]]) -> None:
        sections.append(_Section(path, models))
        for model in models:
            for name, field in model.model_fields.items():
                nested = _models_in(field.annotation)
                if not nested:
                    continue
                child = f"{path}.{name}" if path else name
                if _is_list(field.annotation):
                    child += "[]"
                if any(s.path == child for s in sections):
                    continue
                visit(child, nested)

    visit("", [StudyConfig])
    return sections


# ------------------------------------------------------------------ one field


def _alternatives(spec: dict[str, Any]) -> list[dict[str, Any]]:
    """The non-null alternatives of a (possibly nullable or union) schema node."""
    if "anyOf" in spec:
        return [a for a in spec["anyOf"] if a.get("type") != "null"]
    return [spec]


def _nullable(spec: dict[str, Any]) -> bool:
    return any(a.get("type") == "null" for a in spec.get("anyOf", []))


def _ref_name(spec: dict[str, Any]) -> str | None:
    ref = spec.get("$ref")
    return ref.rsplit("/", 1)[1] if ref else None


def _type_label(spec: dict[str, Any], links: dict[str, str]) -> str:
    labels: list[str] = []
    for alt in _alternatives(spec):
        ref = _ref_name(alt)
        if ref:
            target = links.get(ref)
            labels.append(f"[block](#{target})" if target else "block")
        elif alt.get("type") == "array":
            labels.append("list of " + _type_label(alt.get("items", {}), links))
        elif alt.get("type") == "object":
            value = alt.get("additionalProperties")
            labels.append("mapping of name to " + _type_label(value, links) if value else "mapping")
        elif "enum" in alt:
            labels.append("text (one of a set)")
        elif alt.get("type") == "integer":
            labels.append("integer")
        elif alt.get("type") == "number":
            labels.append("number")
        elif alt.get("type") == "boolean":
            labels.append("true or false")
        elif alt.get("type") == "string":
            labels.append("text")
        else:
            labels.append(str(alt.get("type", "any")))
    label = " or ".join(dict.fromkeys(labels))
    return label + (" or null" if _nullable(spec) else "")


def _constraints(spec: dict[str, Any], field: FieldInfo, prefix: str = "") -> list[str]:
    out: list[str] = []
    for alt in _alternatives(spec):
        if "enum" in alt:
            out.append(prefix + "one of " + ", ".join(_code(v) for v in alt["enum"]))
        if "const" in alt:
            out.append(prefix + "only " + _code(alt["const"]))
        if "minimum" in alt:
            out.append(prefix + f"at least {alt['minimum']}")
        if "maximum" in alt:
            out.append(prefix + f"at most {alt['maximum']}")
        if alt.get("type") == "array":
            if "minItems" in alt:
                out.append(prefix + f"at least {alt['minItems']} item(s)")
            if "maxItems" in alt:
                out.append(prefix + f"at most {alt['maxItems']} item(s)")
            out += _constraints(alt.get("items", {}), field, prefix="each item: ")
        elif alt.get("type") == "string":
            if "minLength" in alt:
                out.append(prefix + f"at least {alt['minLength']} character(s)")
            if "maxLength" in alt:
                out.append(prefix + f"at most {alt['maxLength']} character(s)")
            if "pattern" in alt:
                out.append(prefix + "pattern " + _code(alt["pattern"]))
        if isinstance(alt.get("additionalProperties"), dict):
            out += _constraints(alt["additionalProperties"], field, prefix="each value: ")
    if not prefix and _has_not_blank(field):
        out.append("not blank")
    return out


def _has_not_blank(field: FieldInfo) -> bool:
    def walk(annotation: Any) -> bool:
        for meta in getattr(annotation, "__metadata__", ()):
            if getattr(meta, "func", None) is _not_blank:
                return True
        return any(walk(arg) for arg in typing.get_args(annotation))

    return any(getattr(m, "func", None) is _not_blank for m in field.metadata) or walk(
        field.annotation
    )


def _default_label(field: FieldInfo) -> str:
    if field.is_required():
        return "**required**"
    if field.default is not PydanticUndefined:
        return _code(field.default if not isinstance(field.default, tuple) else [])
    value = field.default_factory() if field.default_factory else None  # type: ignore[call-arg]
    if isinstance(value, BaseModel):
        return "all defaults of the block"
    if isinstance(value, tuple):
        return _code([])
    return _code(value)


# ------------------------------------------------------------------ the page


def _row(path: str, field: FieldInfo, spec: dict[str, Any], links: dict[str, str]) -> str:
    description = _escape(spec.get("description", field.description or ""))
    live = LIVE_NOTES.get(path)
    if live:
        description += " **Live mode:** " + _escape(live)
    # One "details" cell (type, required or default, limits on separate lines) keeps the table
    # narrow enough that the description is readable on a desktop screen.
    details = [_escape(_type_label(spec, links)), _default_label(field)]
    details += [_escape(c) for c in _constraints(spec, field)]
    cells = [
        f'<a id="field-{_anchor(path)}"></a>`{path.rsplit(".", 1)[-1]}`',
        "<br />".join(details),
        description,
    ]
    return "| " + " | ".join(cells) + " |"


def _exclusion_names(schema: dict[str, Any]) -> list[str]:
    spec = schema["properties"]["exclusions"]["items"]
    for alt in spec.get("anyOf", []):
        if "enum" in alt:
            return list(alt["enum"])
    return []


def field_paths() -> set[str]:
    """Every field path the page documents (used by the tests)."""
    paths: set[str] = set()
    for section in _sections():
        for model in section.models:
            for name in model.model_fields:
                paths.add(f"{section.path}.{name}" if section.path else name)
    return paths


def render_reference() -> str:
    schema = config_json_schema()
    defs = schema["$defs"]
    sections = _sections()
    links = {model.__name__: _anchor(s.path or "top-level") for s in sections for model in s.models}
    links.pop("StudyConfig", None)
    lines = [
        "---",
        "id: config-reference",
        "title: Config reference",
        "slug: /config-reference",
        "draft_by_agent: true",
        "---",
        "",
        "{/* Generated by `python -m cli config-reference`. Do not edit by hand: change the "
        "models in engine/config.py and regenerate. */}",
        "",
        INTRO,
        "## Sections",
        "",
    ]
    for s in sections:
        title = s.path or "top level"
        lines.append(f"- [{_code(title) if s.path else title}](#{_anchor(s.path or 'top-level')})")
    lines += ["", "## Live mode at a glance", ""]
    lines += [
        "`mode: demo` (the default) allows invented materials and the built-in consent and "
        "debrief. `mode: live` is for a real study; these fields change (also marked in the "
        "tables below):",
        "",
    ]
    lines += [
        f"- `{path}`: {_escape(note)}" for path, note in LIVE_NOTES.items() if ":" not in path
    ]
    lines += [
        "",
        "Outside the config file, a live copy of the app reads these environment variables "
        "(see `docs/deploy.md` in the repository):",
        "",
    ]
    lines += [
        f"- `{path.split(':', 1)[1]}`: {_escape(note)}"
        for path, note in LIVE_NOTES.items()
        if path.startswith("env:")
    ]
    lines += ["", "## Rules across fields", ""]
    lines += [f"- {_escape(rule)}" for rule in CROSS_FIELD_RULES.values()]
    lines += [f"- {_escape(rule)}" for rule in WARNING_RULES.values()]
    lines.append("")
    for s in sections:
        title = s.path or "top level"
        heading = _code(title) if s.path else title
        # MDX: the heading id's opening brace must be escaped (`\\{#id}`), or it parses as code.
        lines += [f"## {heading} \\{{#{_anchor(s.path or 'top-level')}}}", ""]
        for model in s.models:
            doc = (model.__doc__ or "").strip()
            if doc and model is not StudyConfig and not doc.startswith("Unknown"):
                lines += [_escape(" ".join(doc.split())), ""]
        lines += [
            "| Field | Type, default and limits | Description |",
            "| --- | --- | --- |",
        ]
        for model in s.models:
            spec_all = schema if model is StudyConfig else defs[model.__name__]
            for name, field in model.model_fields.items():
                path = f"{s.path}.{name}" if s.path else name
                lines.append(_row(path, field, spec_all["properties"][name], links))
        if s.path == "exclusions[]":
            names = ", ".join(_code(n) for n in _exclusion_names(schema))
            lines += [
                "",
                f"An exclusion rule is either a bare name ({names}) or a one-key mapping "
                "from the table above, for example `fraction_fast_above: 0.5`.",
            ]
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"
