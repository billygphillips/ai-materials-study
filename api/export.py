"""The export bundle: one zip with everything a researcher needs to analyse and archive a study.

`build_bundle` reads the stored sessions of one study and returns the zip as bytes. Files:

* `sessions.csv`, `responses.csv`, `events.csv`: one row per session, per recorded step and per
  recorded browser event. The three share `session_id`.
* `data_dictionary.md`: every column of those files with its type and meaning. The meanings are
  not written here: they are read from the field descriptions of the models the columns come
  from (the engine's `Response`, `QualityReport` and `RecordedEvent`, and the `info` of the
  `sessions` table's columns), so the dictionary cannot drift from the code. A test checks that
  every column has a description.
* `config_snapshot.json` and `config_hash.txt`: the config the study runs with now, and its
  hash. Sessions started under another version of the config are listed by hash in
  `provenance.json`, and their config is added as `config_<first 12 of hash>.json`.
* `analysis_plan.md`: the planned analyses and the exclusion rules, from the config.
* `provenance.json`: what produced the bundle, counts, and a SHA-256 for every other file.
* `README.txt`: what each file is and what to be careful about.

What is left out on purpose: the session token (only its hash is stored, and the hash is never
exported), completion codes (a researcher lists them with `cli completion-codes`), the study-wide
completion code and the participant allowlist of the config (replaced by a marker in the config
files; the config hash is the hash of the real config), answer keys of the puzzles, and the
researcher and agent tokens. `tests/test_export.py` checks that none of these appears in any file.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import zipfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

import engine
from api import repository as repo
from api.models import ResponseRow, Study, StudySession
from engine.config import StudyConfig, config_hash
from engine.quality import ExclusionResult, QualityReport, apply_exclusions
from engine.state import RecordedEvent, Response, SessionState

WITHHELD = "[withheld from the export]"

# ------------------------------------------------------------------ the columns


@dataclass(frozen=True)
class Column:
    """One CSV column: its name, its type in words, where its description comes from."""

    name: str
    kind: str
    # ("table", attribute) for a column of the sessions table, ("model", model, field) for a
    # field of a Pydantic model, ("text", words) for a column worked out in this file.
    source: tuple[Any, ...]


def _table(name: str, kind: str, attribute: str | None = None) -> Column:
    return Column(name, kind, ("table", attribute or name))


def _model(name: str, kind: str, model: type[BaseModel], field: str | None = None) -> Column:
    return Column(name, kind, ("model", model, field or name))


def _text(name: str, kind: str, words: str) -> Column:
    return Column(name, kind, ("text", words))


SESSION_COLUMNS: tuple[Column, ...] = (
    _table("session_id", "text", "id"),
    _table("participant_id", "text"),
    _table("experiment_id", "text"),
    _table("participant_type", "text"),
    _table("cell_id", "text"),
    _text(
        "condition",
        "text",
        "Condition name for a between-subjects study; empty for a within-subjects study.",
    ),
    _table("status", "text"),
    _model("config_hash", "text", SessionState),
    _table("seed", "integer"),
    _table("demo_chosen", "true/false"),
    _table("shared_dataset", "true/false"),
    _table("started_at", "timestamp (UTC)", "created_at"),
    _table("ended_at", "timestamp (UTC)"),
    _table("git_commit", "text"),
    _model("comprehension_attempts", "integer", SessionState),
    _model("scored_items", "integer", QualityReport),
    _text("correct_items", "integer", "Scored items answered correctly."),
    _text(
        "excluded",
        "true/false",
        "True if any exclusion rule of the config (or the demo-chosen rule) applies to the "
        "session. The rows are all kept in the files; excluding is the analyst's step.",
    ),
    _text(
        "exclusion_reasons",
        "text",
        "One short reason per matching exclusion rule, separated by ' | '; empty if none.",
    ),
    _model("bot_flag_score", "integer", QualityReport),
    _text(
        "quality_flags",
        "text",
        "Names of the quality flags that fired, separated by ' | '; empty if none. The reason "
        "and weight of each are in the exclusion reasons and the bot flag score.",
    ),
    _model("attention_failed", "true/false", QualityReport),
    _model("fraction_fast", "number", QualityReport),
)

# The CSV name, then the Response field it is taken from (the same name unless listed).
_RESPONSE_FIELDS: tuple[tuple[str, str, str], ...] = (
    ("step_index", "integer", "step_index"),
    ("kind", "text", "step_kind"),
    ("item_id", "text", "item_id"),
    ("block_index", "integer", "block_index"),
    ("task_type", "text", "task_type"),
    ("aided", "true/false", "aided"),
    ("aid_source", "text", "aid_source"),
    ("chosen_option", "text", "chosen_option"),
    ("correct", "true/false", "correct"),
    ("value", "text", "value"),
    ("comprehension", "JSON", "comprehension"),
    ("response_ms", "integer", "response_ms"),
    ("clock_skew", "true/false", "clock_skew"),
    ("is_practice", "true/false", "is_practice"),
    ("is_attention", "true/false", "is_attention"),
    ("scratch_text", "text", "scratch_text"),
    ("events_dropped", "integer", "events_dropped"),
    ("honeypot", "text", "honeypot"),
    ("recorded_at", "timestamp (UTC)", "timestamp"),
)
RESPONSE_COLUMNS: tuple[Column, ...] = (
    _text("session_id", "text", "Session id; joins to sessions.csv."),
    *(_model(name, kind, Response, field) for name, kind, field in _RESPONSE_FIELDS),
)
EVENT_COLUMNS: tuple[Column, ...] = (
    _text("session_id", "text", "Session id; joins to sessions.csv."),
    _text(
        "step_index",
        "integer",
        "Step the event was recorded with; joins to step_index in responses.csv.",
    ),
    _model("kind", "text", RecordedEvent),
    _model("at", "timestamp (UTC)", RecordedEvent),
)

FILES: tuple[tuple[str, tuple[Column, ...], str], ...] = (
    ("sessions.csv", SESSION_COLUMNS, "One row per session."),
    (
        "responses.csv",
        RESPONSE_COLUMNS,
        "One row per recorded step (consent, practice, comprehension, items, recall questions "
        "and so on).",
    ),
    (
        "events.csv",
        EVENT_COLUMNS,
        "One row per browser event (paste, copy, blur, visibility) the config asked to log.",
    ),
)


def describe(column: Column) -> str:
    """The description of a column, taken from the model it comes from."""
    kind, *rest = column.source
    if kind == "text":
        return str(rest[0])
    if kind == "model":
        model, field = rest
        description = model.model_fields[field].description
    else:
        description = StudySession.__table__.c[rest[0]].info.get("description")
    if not description:
        raise ValueError(f"no description for column {column.name!r}")
    return str(description)


def data_dictionary_markdown() -> str:
    """The data dictionary, as Markdown, generated from the models."""
    lines = [
        "# Data dictionary",
        "",
        "Generated from the field descriptions of the models that produce the data. Empty "
        "cells mean the value does not apply or was not recorded. Timestamps are UTC, ISO 8601. "
        "True/false values are written as `true` and `false`.",
        "",
    ]
    for filename, columns, summary in FILES:
        lines += [f"## {filename}", "", summary, "", "| Column | Type | Meaning |", "|---|---|---|"]
        for column in columns:
            meaning = describe(column).replace("|", "/").replace("\n", " ")
            lines.append(f"| `{column.name}` | {column.kind} | {meaning} |")
        lines.append("")
    return "\n".join(lines)


# ------------------------------------------------------------------ the CSV files


def _cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, datetime):
        return value.astimezone(UTC).isoformat()
    if isinstance(value, dict | list):
        return json.dumps(value, sort_keys=True, separators=(",", ":"))
    return str(value)


def _csv(columns: Sequence[Column], rows: Sequence[dict[str, Any]]) -> str:
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow([c.name for c in columns])
    for row in rows:
        writer.writerow([_cell(row.get(c.name)) for c in columns])
    return out.getvalue()


@dataclass(frozen=True)
class Judged:
    row: StudySession
    state: SessionState | None  # None when the stored state cannot be read (older format)
    verdict: ExclusionResult | None


def judge_sessions(rows: Sequence[StudySession]) -> list[Judged]:
    """Rebuild each session's state and apply its config's exclusion rules."""
    pairs: list[tuple[StudySession, SessionState]] = []
    for row in rows:
        try:
            pairs.append((row, repo.session_state(row)))
        except Exception:  # an older stored format: kept in the files, without a verdict
            continue
    by_hash: dict[str, list[tuple[StudySession, SessionState]]] = {}
    for pair in pairs:
        by_hash.setdefault(pair[1].config_hash, []).append(pair)
    found: dict[str, tuple[SessionState, ExclusionResult]] = {}
    for group in by_hash.values():
        results = apply_exclusions([state for _, state in group])
        for (row, state), verdict in zip(group, results, strict=True):
            found[row.id] = (state, verdict)
    return [Judged(r, *found[r.id]) if r.id in found else Judged(r, None, None) for r in rows]


def _session_row(judged: Judged) -> dict[str, Any]:
    row, state, verdict = judged.row, judged.state, judged.verdict
    out: dict[str, Any] = {
        "session_id": row.id,
        "participant_id": row.participant_id,
        "experiment_id": row.experiment_id,
        "participant_type": row.participant_type,
        "cell_id": row.cell_id,
        "status": row.status,
        "seed": row.seed,
        "demo_chosen": row.demo_chosen,
        "shared_dataset": row.shared_dataset,
        "started_at": row.created_at,
        "ended_at": row.ended_at,
        "git_commit": row.git_commit,
    }
    if state is not None and verdict is not None:
        scored = [r for r in state.responses if r.step_kind == "item" and r.correct is not None]
        quality = verdict.quality
        out |= {
            "condition": state.cell.condition,
            "config_hash": state.config_hash,
            "comprehension_attempts": state.comprehension_attempts,
            "scored_items": quality.scored_items,
            "correct_items": sum(1 for r in scored if r.correct),
            "excluded": verdict.excluded,
            "exclusion_reasons": " | ".join(verdict.reasons),
            "bot_flag_score": quality.bot_flag_score,
            "quality_flags": " | ".join(f.name for f in quality.flags),
            "attention_failed": quality.attention_failed,
            "fraction_fast": quality.fraction_fast,
        }
    return out


# ------------------------------------------------------------------ config and plan files


def redacted_config(config: StudyConfig) -> dict[str, Any]:
    """The config as JSON, without the study-wide completion code and the allowlist.

    The first is a secret that lets anyone claim a completion; the second lists participant
    ids. The config hash is the hash of the real config, and the README says so."""
    data = config.model_dump(mode="json")
    participants = data["participants"]
    if participants["completion"].get("study_code") is not None:
        participants["completion"]["study_code"] = WITHHELD
    if participants.get("allowlist") is not None:
        participants["allowlist"] = WITHHELD
    return data


def _rule_text(rule: Any) -> str:
    if isinstance(rule, str):
        return rule
    name, value = next(iter(rule.model_dump().items()))
    return f"{name} {value}"


def analysis_plan_markdown(config: StudyConfig) -> str:
    design = config.design
    lines = [
        f"# Analysis plan: {config.study_id} (version {config.version})",
        "",
        "Written from the config the study runs with; the rules were fixed before data "
        "collection and the exported data contain every session, so a different choice "
        "of rules is visible as such.",
        "",
        f"- Design: {design.type}-subjects, task types {', '.join(design.task_types)}.",
        f"- Planned sessions started: {config.analysis.planned_n}.",
        f"- Primary analysis: `{config.analysis.primary}`.",
        "- Secondary analyses: "
        + (", ".join(f"`{s}`" for s in config.analysis.secondary) or "none")
        + ".",
        "- Participant types are analysed separately (people, demo visitors, scripted bots, "
        "language-model agents). Never pool them; a comparison between types is its own, "
        "labelled analysis.",
        "",
        "## Exclusion rules",
        "",
    ]
    lines += [f"- `{_rule_text(r)}`" for r in config.exclusions] or ["- none"]
    lines += [
        "- `demo_chosen` (always): a session where a demo visitor chose the condition is "
        "excluded, because the condition was not randomised.",
        "",
        "`sessions.csv` has `excluded` and `exclusion_reasons` for every session.",
        "",
    ]
    return "\n".join(lines)


README = """\
Export bundle for study {study_id}, version {version}
Config hash (SHA-256): {hash}
Exported (UTC): {when}

FILES
sessions.csv          One row per session: who took it (participant_type), the status, the
                      quality verdict and the exclusion reasons. Includes every session.
responses.csv         One row per recorded step; scored items have a correct value.
events.csv            One row per browser event (paste, copy, blur, visibility).
data_dictionary.md    Every column of the three files, with type and meaning.
config_snapshot.json  The config the study runs with, as JSON. Two values are replaced by
                      "{withheld}": the study-wide completion code and the
                      participant allowlist, if the config has them.
config_hash.txt       The SHA-256 of the real, complete config. The hash cannot be checked
                      against the snapshot when a value was withheld.
analysis_plan.md      The planned analyses and the exclusion rules.
provenance.json       What produced the bundle, session counts and a SHA-256 per file.
README.txt            This file.

READ BEFORE ANALYSING
- Participant types are never pooled. Filter on participant_type in sessions.csv; a result
  for people says nothing about bots or language models, and demo visitors are not a sample
  of a study population.
- Rows are not removed for exclusions. Use the excluded column and the analysis plan.
- Free text (value, scratch_text, honeypot) is exactly what participants typed. It can contain
  personal information and can start with = + - or @, which a spreadsheet may read as a
  formula. Open the CSV files with a tool that treats every cell as text before sharing them.
- participant_id is the id from the study link (for a live study usually a platform id).
  Treat the files as personal data under your data governance plan.

NOT INCLUDED, ON PURPOSE
- Session tokens and their hashes.
- Completion codes. List them on the server with: python -m cli completion-codes
- The answer keys of the puzzles.
- Secrets and tokens of the server.
"""


# ------------------------------------------------------------------ the bundle


def _safe_name(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]", "_", text)[:60] or "study"


def bundle_filename(config: StudyConfig) -> str:
    return f"{_safe_name(config.study_id)}_{config_hash(config)[:8]}_export.zip"


def build_bundle(
    db: Session,
    *,
    config: StudyConfig,
    study_id: str,
    git_commit: str,
    now: datetime | None = None,
    on_files: Callable[[dict[str, str]], None] | None = None,
) -> bytes:
    """The export zip for one study, as bytes."""
    now = now or datetime.now(UTC)
    rows = list(
        db.scalars(
            select(StudySession)
            .where(StudySession.study_id == study_id)
            .order_by(StudySession.created_at, StudySession.id)
        )
    )
    judged = judge_sessions(rows)
    responses = list(
        db.scalars(
            select(ResponseRow)
            .join(StudySession, StudySession.id == ResponseRow.session_id)
            .where(StudySession.study_id == study_id)
            .order_by(ResponseRow.session_id, ResponseRow.step_index)
        )
    )
    response_rows: list[dict[str, Any]] = []
    event_rows: list[dict[str, Any]] = []
    for r in responses:
        response_rows.append(
            {
                "session_id": r.session_id,
                **{
                    name: getattr(r, "kind" if name == "kind" else name, None)
                    for name, *_ in _RESPONSE_FIELDS
                },
                "recorded_at": r.recorded_at,
            }
        )
        for event in r.events or []:
            event_rows.append(
                {
                    "session_id": r.session_id,
                    "step_index": r.step_index,
                    "kind": event.get("kind"),
                    "at": event.get("at"),
                }
            )
    digest = config_hash(config)
    files: dict[str, str] = {
        "sessions.csv": _csv(SESSION_COLUMNS, [_session_row(j) for j in judged]),
        "responses.csv": _csv(RESPONSE_COLUMNS, response_rows),
        "events.csv": _csv(EVENT_COLUMNS, event_rows),
        "data_dictionary.md": data_dictionary_markdown(),
        "config_snapshot.json": json.dumps(redacted_config(config), indent=2, sort_keys=True)
        + "\n",
        "config_hash.txt": digest + "\n",
        "analysis_plan.md": analysis_plan_markdown(config),
    }
    # The config of any other version that sessions were started under.
    hashes = sorted({j.state.config_hash for j in judged if j.state is not None})
    for other in hashes:
        if other == digest:
            continue
        stored = db.scalar(
            select(Study).where(Study.study_id == study_id, Study.config_hash == other)
        )
        if stored is not None:
            old = StudyConfig.model_validate(stored.config)
            files[f"config_{other[:12]}.json"] = (
                json.dumps(redacted_config(old), indent=2, sort_keys=True) + "\n"
            )
    files["README.txt"] = README.format(
        study_id=config.study_id,
        version=config.version,
        hash=digest,
        when=now.isoformat(),
        withheld=WITHHELD,
    )
    counts: dict[str, dict[str, int]] = {}
    for j in judged:
        by_status = counts.setdefault(j.row.participant_type, {})
        by_status[j.row.status] = by_status.get(j.row.status, 0) + 1
    provenance = {
        "study_id": config.study_id,
        "version": config.version,
        "mode": config.mode,
        "config_hash": digest,
        "config_hashes_in_sessions": hashes,
        "exported_at": now.isoformat(),
        "git_commit": git_commit,
        "engine_version": engine.__version__,
        "sessions_by_participant_type_and_status": counts,
        "sessions_without_a_quality_verdict": sum(1 for j in judged if j.state is None),
        "file_sha256": {
            name: hashlib.sha256(text.encode("utf-8")).hexdigest()
            for name, text in sorted(files.items())
        },
    }
    files["provenance.json"] = json.dumps(provenance, indent=2, sort_keys=True) + "\n"
    if on_files is not None:
        on_files(files)
    out = io.BytesIO()
    stamp = (now.year, now.month, now.day, now.hour, now.minute, now.second)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as bundle:
        for name, text in sorted(files.items()):
            info = zipfile.ZipInfo(name, date_time=stamp)
            info.compress_type = zipfile.ZIP_DEFLATED
            bundle.writestr(info, text.encode("utf-8"))
    return out.getvalue()
