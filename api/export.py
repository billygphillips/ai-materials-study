"""The export bundle: one zip with everything a researcher needs to analyse and archive a study.

`build_bundle` reads the stored sessions of one study and writes the zip to a temporary file
(in memory up to a few megabytes, then on disk), one file at a time and row by row: sessions
and responses are read in chunks, so memory does not grow with the number of sessions. Files:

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

Scope: a live copy exports every session of the study (its route needs the researcher token).
A demo copy's routes are open to everyone, so there only the shared demo dataset (simulated
people and labelled bots, `shared_dataset`) is exported, never another visitor's session.

What is left out on purpose: the session token (only its hash is stored, and the hash is never
exported), completion codes (a researcher lists them with `cli completion-codes`), the study-wide
completion code, the participant allowlist and the comprehension-check answer keys of the config
(replaced by a marker in the config files; the config hash is the hash of the real config),
the puzzles and their answer keys, and the researcher and agent tokens. Free-text cells that a
spreadsheet could read as a formula get a leading apostrophe. `tests/test_dashboard_sections.py`
checks that none of the secrets appears in any file.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import tempfile
import zipfile
from collections.abc import Iterator, Sequence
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

WITHHELD = repo.WITHHELD  # one marker for stored and exported configs (api/repository.py)
SEP = " | "  # between the reasons of exclusion_reasons and the names of quality_flags
CHUNK = 200  # sessions read from the database at a time
SPOOL_BYTES = 8 * 1024 * 1024  # the zip stays in memory up to this size, then goes to disk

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
    _table("study_key", "text"),
    _table("participant_type", "text"),
    _table("cell_id", "text"),
    _text(
        "condition",
        "text",
        "Condition name for a between-subjects study (with aid arms, the arm's name); empty "
        "for a within-subjects study.",
    ),
    _text(
        "arm",
        "text",
        "Aid arm the participant was assigned to in a between-subjects study with aid arms "
        "(`no_aid` for the arm without an aid); empty otherwise.",
    ),
    _text(
        "arm_by_task",
        "text",
        "Within-subjects study with aid arms: the arm of each task type's block, as "
        "`task_type=arm` pairs in block order separated by '" + SEP + "' (`no_aid` for an "
        "unaided block); empty otherwise. The arm of each answer is also in `arm` in "
        "responses.csv.",
    ),
    _table("status", "text"),
    _model("config_hash", "text", SessionState),
    _table("seed", "integer"),
    _table("demo_chosen", "true/false"),
    _table("shared_dataset", "true/false"),
    _table("started_at", "timestamp (UTC)", "created_at"),
    _table("ended_at", "timestamp (UTC)"),
    _table("git_commit", "text"),
    _table("agent_info", "JSON text"),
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
        "One short reason per matching exclusion rule, separated by '" + SEP + "'; empty if none.",
    ),
    _model("bot_flag_score", "integer", QualityReport),
    _text(
        "quality_flags",
        "text",
        "Names of the quality flags that fired, separated by '" + SEP + "'; empty if none. "
        "Their weights add up to the bot flag score.",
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
    ("arm", "text", "arm"),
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
            meaning = describe(column).replace("|", "\\|").replace("\n", " ")
            lines.append(f"| `{column.name}` | {column.kind} | {meaning} |")
        lines.append("")
    return "\n".join(lines)


# ------------------------------------------------------------------ the CSV files


_FORMULA_STARTS = ("=", "+", "-", "@", "\t", "\r")


def _cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, datetime):
        return value.astimezone(UTC).isoformat()
    if isinstance(value, dict | list):
        return json.dumps(value, sort_keys=True, separators=(",", ":"))
    text = str(value)
    # A spreadsheet reads a cell that starts like this as a formula. Text typed by a
    # participant (or an id from a link) could use that, so it gets a leading apostrophe.
    return "'" + text if isinstance(value, str) and text.startswith(_FORMULA_STARTS) else text


class _Sink(io.RawIOBase):
    """Passes bytes on to a zip member and hashes them, so the file is never held whole."""

    def __init__(self, target: Any) -> None:
        self.target = target
        self.digest = hashlib.sha256()

    def writable(self) -> bool:
        return True

    def write(self, data: Any) -> int:
        chunk = bytes(data)
        self.digest.update(chunk)
        self.target.write(chunk)
        return len(chunk)


class _Bundle:
    """A zip being written to a temporary file, with the SHA-256 of every member."""

    def __init__(self, stamp: tuple[int, int, int, int, int, int]) -> None:
        self.file = tempfile.SpooledTemporaryFile(max_size=SPOOL_BYTES)  # noqa: SIM115
        self.zip = zipfile.ZipFile(self.file, "w", zipfile.ZIP_DEFLATED)
        self.stamp = stamp
        self.sha256: dict[str, str] = {}

    def text(self, name: str, text: str) -> None:
        sink = self._open(name)
        sink.write(text.encode("utf-8"))
        self._close(name, sink)

    def csv(self, name: str, columns: Sequence[Column], rows: Iterator[dict[str, Any]]) -> None:
        sink = self._open(name)
        out = io.TextIOWrapper(io.BufferedWriter(sink), encoding="utf-8", newline="")
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow([c.name for c in columns])
        for row in rows:
            writer.writerow([_cell(row.get(c.name)) for c in columns])
        out.flush()
        self._close(name, sink)

    def _open(self, name: str) -> _Sink:
        info = zipfile.ZipInfo(name, date_time=self.stamp)
        info.compress_type = zipfile.ZIP_DEFLATED
        self._member = self.zip.open(info, "w", force_zip64=True)
        return _Sink(self._member)

    def _close(self, name: str, sink: _Sink) -> None:
        self._member.close()
        self.sha256[name] = sink.digest.hexdigest()

    def finish(self) -> tuple[tempfile.SpooledTemporaryFile, int]:
        self.zip.close()
        size = self.file.tell()
        self.file.seek(0)
        return self.file, size


@dataclass(frozen=True)
class Judged:
    row: StudySession
    state: SessionState | None  # None when the stored state cannot be read (older format)
    verdict: ExclusionResult | None


def sessions_in_scope(study_id: str, *, shared_only: bool) -> Any:
    """The query for the sessions an export or the data page may show.

    Everything on a live copy (the routes need the researcher token there). On a demo copy
    the routes are open, so only the shared demo dataset: another visitor's session, with
    the id and free text they typed, is never shown or exported."""
    query = select(StudySession).where(StudySession.study_id == study_id)
    if shared_only:
        query = query.where(StudySession.shared_dataset.is_(True))
    return query.order_by(StudySession.created_at, StudySession.id)


def iter_judged(db: Session, study_id: str, *, shared_only: bool) -> Iterator[Judged]:
    """Each session with its rebuilt state and exclusion verdict, read in chunks.

    A caller must not keep the items: only the one being handled is alive."""
    query = sessions_in_scope(study_id, shared_only=shared_only)
    for row in db.scalars(query.execution_options(yield_per=CHUNK)):
        try:
            state = repo.session_state(row)
        except Exception:  # an older stored format: kept in the files, without a verdict
            yield Judged(row, None, None)
            continue
        # The rules are per session; the engine only insists that one call has one config.
        yield Judged(row, state, apply_exclusions([state])[0])


def _session_row(judged: Judged) -> dict[str, Any]:
    row, state, verdict = judged.row, judged.state, judged.verdict
    out: dict[str, Any] = {
        "session_id": row.id,
        "participant_id": row.participant_id,
        "experiment_id": row.experiment_id,
        "study_key": row.study_key,
        "participant_type": row.participant_type,
        "cell_id": row.cell_id,
        "status": row.status,
        "seed": row.seed,
        "demo_chosen": row.demo_chosen,
        "shared_dataset": row.shared_dataset,
        "started_at": row.created_at,
        "ended_at": row.ended_at,
        "git_commit": row.git_commit,
        "agent_info": json.dumps(row.agent_info, sort_keys=True) if row.agent_info else None,
    }
    if state is not None and verdict is not None:
        scored = [r for r in state.responses if r.step_kind == "item" and r.correct is not None]
        quality = verdict.quality
        out |= {
            "condition": state.cell.condition,
            "arm": state.cell.arm,
            "arm_by_task": SEP.join(
                f"{task}={arms[task]}"
                for arms in [dict(state.cell.arm_by_task)]
                for task in state.cell.task_order
            )
            if state.cell.arm_by_task is not None
            else None,
            "config_hash": state.config_hash,
            "comprehension_attempts": state.comprehension_attempts,
            "scored_items": quality.scored_items,
            "correct_items": sum(1 for r in scored if r.correct),
            "excluded": verdict.excluded,
            "exclusion_reasons": SEP.join(verdict.reasons),
            "bot_flag_score": quality.bot_flag_score,
            "quality_flags": SEP.join(f.name for f in quality.flags),
            "attention_failed": quality.attention_failed,
            "fraction_fast": quality.fraction_fast,
        }
    return out


# ------------------------------------------------------------------ config and plan files


def redacted_config(config: StudyConfig) -> dict[str, Any]:
    """The config as JSON, without what must not leave the server through a download.

    Withheld: the study-wide completion code (lets anyone claim a completion), the allowlist
    (participant ids) and the comprehension-check answers (the engine marks them "never sent
    to the browser"; the config models have no other such field). The config hash is the hash
    of the real config, and the README says so."""
    data = config.model_dump(mode="json")
    participants = data["participants"]
    if participants["completion"].get("study_code") is not None:
        participants["completion"]["study_code"] = WITHHELD
    if participants.get("allowlist") is not None:
        participants["allowlist"] = WITHHELD
    if participants.get("allowlist_file") is not None:
        participants["allowlist_file"] = WITHHELD
    check = data["flow"].get("comprehension_check")
    if check:
        for question in check["questions"]:
            question["answer"] = WITHHELD
    return data


def rule_text(rule: Any) -> str:
    """An exclusion rule as one line: a bare name, or the name and its threshold."""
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
    lines += [f"- `{rule_text(r)}`" for r in config.exclusions] or ["- none"]
    lines += [
        "- `demo_chosen` (always): a session where a demo visitor chose the condition is "
        "excluded, because the condition was not randomised.",
        "",
        "`sessions.csv` has `excluded` and `exclusion_reasons` for every session.",
        "",
    ]
    lines += _arms_plan_lines(config)
    return "\n".join(lines)


def _arms_plan_lines(config: StudyConfig) -> list[str]:
    """The aid arms, the planned comparisons and the correction (empty without arms)."""
    arms = config.arms
    if arms is None:
        return []
    lines = [
        "## Aid arms and planned comparisons",
        "",
        "This study compares several aids. Each response records its arm in `responses.csv` "
        "(`arm`, with `aid_source`); `sessions.csv` has the arm (`arm`, between design) or the "
        "arm of each task type's block (`arm_by_task`, within design).",
        "",
        "| Arm | Declared source | Participants see it called |",
        "|---|---|---|",
    ]
    for arm in arms.aid_arms:
        lines.append(f"| `{arm.name}` | {arm.source} | {arm.label or config.materials.aid_label} |")
    if arms.include_no_aid:
        lines.append("| `no_aid` | none | (no aid) |")
    planned = arms.planned_contrasts()
    lines += [
        "",
        "Comparisons, fixed before any data were collected (each is arm a minus arm b, in "
        "percentage points of accuracy):",
        "",
    ]
    for kind, a, b in planned:
        origin = "declared in the config" if kind == "declared" else "each aid arm against no aid"
        lines.append(f"- `{a}` vs `{b}` ({origin})")
    lines += [
        "",
        "Nothing else is compared. Correction: Holm's step-down method over all "
        f"{len(planned)} planned comparisons together, separately for each participant type and "
        "exclusion setting. A comparison counts as significant when its Holm-adjusted p-value "
        "is below 0.05. The 95% bootstrap confidence interval is not adjusted for the number "
        "of comparisons, so it can exclude 0 while the comparison is not significant after "
        "Holm; decide by the adjusted p-value. The tool that computes them is "
        "`analysis/arms.py` (`python -m cli analyze <data.csv> --config <config>`).",
        "",
    ]
    return lines


README = """\
Export bundle for study {study_id}, version {version}
Config hash (SHA-256): {hash}
Exported (UTC): {when}
Scope: {scope}

FILES
sessions.csv          One row per session: who took it (participant_type), the status, the
                      quality verdict and the exclusion reasons.
responses.csv         One row per recorded step; scored items have a correct value.
events.csv            One row per browser event (paste, copy, blur, visibility).
data_dictionary.md    Every column of the three files, with type and meaning.
config_snapshot.json  The config the study runs with, as JSON. Three kinds of value are
                      replaced by "{withheld}": the study-wide completion code, the
                      participant allowlist and the answers of the comprehension check, if
                      the config has them.
config_hash.txt       The SHA-256 of the real, complete config. The hash cannot be checked
                      against the snapshot when a value was withheld.
analysis_plan.md      The planned analyses and the exclusion rules.
provenance.json       What produced the bundle, session counts and a SHA-256 per file.
README.txt            This file.

READ BEFORE ANALYSING
- Participant types are never pooled. Filter on participant_type in sessions.csv; a result
  for people says nothing about bots or language models, and demo visitors are not a sample
  of a study population.
{arms_note}- Rows are not removed for exclusions. Use the excluded column and the analysis plan.
- All files are UTF-8. Free text (value, scratch_text, honeypot) is what participants typed
  and can contain personal information. A text cell (including participant_id,
  experiment_id and study_key) that starts with = + - @ or a tab or carriage return has a leading
  apostrophe added by the export, so a spreadsheet does not read it as a formula; remove the
  apostrophe if you need the original text.
- participant_id is the id from the study link (for a live study usually a platform id).
  Treat the files as personal data under your data governance plan.

NOT INCLUDED, ON PURPOSE
- Session tokens and their hashes.
- Completion codes. List them on the server with: python -m cli completion-codes
- The puzzles and their answer keys.
- Secrets and tokens of the server.
"""

# Added to the README of a study with aid arms only.
ARMS_README = """\
- In a study with aid arms, the arm of each answer is in responses.csv and the planned
  comparisons and their correction are in analysis_plan.md. Compare arms only through
  those comparisons, within one participant type.
"""

SCOPE_ALL = "every session of the study (a live copy; the export needs the researcher token)"
SCOPE_SHARED = (
    "the shared demo dataset only (simulated people and labelled bots); sessions of other "
    "visitors are never exported from a demo copy"
)


# ------------------------------------------------------------------ the bundle


def _safe_name(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]", "_", text)[:60] or "study"


def bundle_filename(config: StudyConfig) -> str:
    return f"{_safe_name(config.study_id)}_{config_hash(config)[:8]}_export.zip"


def _chunks(db: Session, query: Any) -> Iterator[Any]:
    return iter(db.execute(query.execution_options(yield_per=1000)))


def build_bundle(
    db: Session,
    *,
    config: StudyConfig,
    study_id: str,
    git_commit: str,
    shared_only: bool,
    now: datetime | None = None,
) -> tuple[tempfile.SpooledTemporaryFile, int]:
    """The export zip for one study as a temporary file (positioned at the start) and its size.

    The caller streams it and closes it."""
    now = now or datetime.now(UTC)
    digest = config_hash(config)
    bundle = _Bundle((now.year, now.month, now.day, now.hour, now.minute, now.second))
    counts: dict[str, dict[str, int]] = {}
    hashes: set[str] = set()
    unverdicted = 0
    llm_settings: set[str] = set()

    def session_rows() -> Iterator[dict[str, Any]]:
        nonlocal unverdicted
        for judged in iter_judged(db, study_id, shared_only=shared_only):
            by_status = counts.setdefault(judged.row.participant_type, {})
            by_status[judged.row.status] = by_status.get(judged.row.status, 0) + 1
            if judged.state is None:
                unverdicted += 1
            else:
                hashes.add(judged.state.config_hash)
            if judged.row.agent_info:
                llm_settings.add(json.dumps(judged.row.agent_info, sort_keys=True))
            yield _session_row(judged)

    ids = select(StudySession.id).where(StudySession.study_id == study_id)
    if shared_only:
        ids = ids.where(StudySession.shared_dataset.is_(True))

    def response_rows() -> Iterator[dict[str, Any]]:
        query = (
            select(ResponseRow)
            .where(ResponseRow.session_id.in_(ids))
            .order_by(ResponseRow.session_id, ResponseRow.step_index)
        )
        for (r,) in _chunks(db, query):
            yield {
                "session_id": r.session_id,
                **{name: getattr(r, name, None) for name, *_ in _RESPONSE_FIELDS},
                "recorded_at": r.recorded_at,
            }

    def event_rows() -> Iterator[dict[str, Any]]:
        query = (
            select(ResponseRow.session_id, ResponseRow.step_index, ResponseRow.events)
            .where(ResponseRow.session_id.in_(ids))
            .order_by(ResponseRow.session_id, ResponseRow.step_index)
        )
        for session_id, step_index, events in _chunks(db, query):
            for event in events or []:
                yield {
                    "session_id": session_id,
                    "step_index": step_index,
                    "kind": event.get("kind"),
                    "at": event.get("at"),
                }

    bundle.csv("sessions.csv", SESSION_COLUMNS, session_rows())
    bundle.csv("responses.csv", RESPONSE_COLUMNS, response_rows())
    bundle.csv("events.csv", EVENT_COLUMNS, event_rows())
    bundle.text("data_dictionary.md", data_dictionary_markdown())
    bundle.text(
        "config_snapshot.json",
        json.dumps(redacted_config(config), indent=2, sort_keys=True) + "\n",
    )
    bundle.text("config_hash.txt", digest + "\n")
    bundle.text("analysis_plan.md", analysis_plan_markdown(config))
    # The config of any other version that sessions were started under.
    for other in sorted(hashes - {digest}):
        stored = db.scalar(
            select(Study).where(Study.study_id == study_id, Study.config_hash == other)
        )
        if stored is not None:
            # The stored copy has the allowlist replaced by a marker plus the hash of the list.
            data = json.loads(json.dumps(stored.config))
            old_hash = data["participants"].pop("allowlist_sha256", None)
            snapshot = redacted_config(StudyConfig.model_validate(data))
            if old_hash is not None:
                snapshot["participants"]["allowlist_sha256"] = old_hash
            bundle.text(
                f"config_{other[:12]}.json",
                json.dumps(snapshot, indent=2, sort_keys=True) + "\n",
            )
    bundle.text(
        "README.txt",
        README.format(
            study_id=config.study_id,
            version=config.version,
            hash=digest,
            when=now.isoformat(),
            withheld=WITHHELD,
            scope=SCOPE_SHARED if shared_only else SCOPE_ALL,
            arms_note=ARMS_README if config.arms is not None else "",
        ),
    )
    current = db.scalar(
        select(Study).where(Study.study_id == study_id, Study.config_hash == digest)
    )
    provenance = {
        "study_id": config.study_id,
        "version": config.version,
        "mode": config.mode,
        "scope": "shared_dataset_only" if shared_only else "all_sessions",
        "config_hash": digest,
        # SHA-256 of the participant allowlist in force when the API last started this config
        # (null for an open study); the ids themselves are never exported.
        "allowlist_sha256": (current.config or {}).get("participants", {}).get("allowlist_sha256")
        if current is not None
        else None,
        "config_hashes_in_sessions": sorted(hashes),
        "exported_at": now.isoformat(),
        "git_commit": git_commit,
        "engine_version": engine.__version__,
        "sessions_by_participant_type_and_status": counts,
        # Each distinct provider/model/settings record of a language-model session; results
        # describe these models and settings, not people. Never holds a key.
        "language_model_settings": [json.loads(x) for x in sorted(llm_settings)],
        "sessions_without_a_quality_verdict": unverdicted,
        "file_sha256": dict(sorted(bundle.sha256.items())),
    }
    bundle.text("provenance.json", json.dumps(provenance, indent=2, sort_keys=True) + "\n")
    return bundle.finish()
