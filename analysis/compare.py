"""A separate, labelled comparison of people with language-model sessions.

The primary analysis and the dashboard report each participant type on its own and never pool
them. This module is the one place that sets people next to models, and it says so in every
output. Language-model sessions are grouped by provider, model and settings (the context
setting and the temperature included), because results describe that model and those
settings, not "AI" in general.

Who counts. For people (`human`, `human_demo`), the study's exclusion rules apply. For a
language model they do not: the rules include response-time checks (too fast, uniform timing)
that fit people and flag models, whose times are not comparable. A model's session counts when
it is complete. A comparison is descriptive: a difference in accuracy between a group of people
and a model is not a measure of the model's reasoning, and the people are whoever took part.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

PEOPLE_TYPES = ("human", "human_demo")
LLM_TYPE = "llm_agent"

BANNER = (
    "Comparison of people with language-model sessions. Groups are never pooled. Results "
    "describe the named model and settings, not people or models in general. Response times "
    "are not compared. People: sessions kept by the exclusion rules. Models: complete "
    "sessions (the timing rules are not applied)."
)

COMPARISON_COLUMNS = [
    "people_group",
    "model_group",
    "condition",
    "people_accuracy_pct",
    "model_accuracy_pct",
    "difference_pp",
    "ci_low_pp",
    "ci_high_pp",
    "n_people",
    "n_model",
    "note",
]


def llm_group_name(info: dict | None) -> str:
    """The label of a model's group: provider, model, endpoint host, prompt version, context
    and temperature (`default` when none was sent). Runs that differ in any of them are
    different groups."""
    info = info or {}
    temperature = info.get("temperature")
    return (
        f"llm_agent: {info.get('provider', '?')}/{info.get('model', '?')} "
        f"@ {info.get('endpoint_host') or '?'} "
        f"(prompt v{info.get('prompt_version', '?')}, context={info.get('context') or '?'}, "
        f"temperature={'default' if temperature is None else temperature})"
    )


def _condition(row: pd.Series) -> str:
    if row.get("arm") is not None and pd.notna(row.get("arm")):
        return str(row["arm"])
    return "aided" if row["aided"] else "unaided"


def _per_person(data: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    grouped = data.groupby("participant_id")["correct"].agg(["sum", "count"])
    return grouped["sum"].to_numpy(float), grouped["count"].to_numpy(float)


def _pooled(correct: np.ndarray, total: np.ndarray) -> float:
    return 100.0 * correct.sum() / total.sum() if total.sum() else float("nan")


def compare_people_and_models(
    frame: pd.DataFrame, *, n_boot: int = 1000, seed: int = 0
) -> pd.DataFrame:
    """One row per people group, model group and condition.

    `frame` needs `group` (participant type; model sessions carry `llm_group_name`), `used`
    (True for rows that count, see the module note), `participant_id`, `aided`, `arm` and
    `correct`. The difference is model minus people, with a percentile bootstrap interval that
    resamples participants within each group. Empty when either side has no rows."""
    rng = np.random.default_rng(seed)
    kept = frame[frame["used"]].copy()
    kept["condition"] = kept.apply(_condition, axis=1) if len(kept) else []
    groups = sorted(set(kept["group"]))
    people = [g for g in groups if g in PEOPLE_TYPES]
    models = [g for g in groups if g.startswith(LLM_TYPE)]
    rows: list[dict] = []
    for p in people:
        for m in models:
            for condition in sorted(set(kept["condition"])):
                a = kept[(kept["group"] == p) & (kept["condition"] == condition)]
                b = kept[(kept["group"] == m) & (kept["condition"] == condition)]
                if a.empty or b.empty:
                    continue
                (ac, an), (bc, bn) = _per_person(a), _per_person(b)
                draws = []
                for _ in range(n_boot):
                    i = rng.integers(0, len(an), len(an))
                    j = rng.integers(0, len(bn), len(bn))
                    draws.append(_pooled(bc[j], bn[j]) - _pooled(ac[i], an[i]))
                low, high = np.percentile(draws, [2.5, 97.5])
                few = min(len(an), len(bn)) < 10
                rows.append(
                    {
                        "people_group": p,
                        "model_group": m,
                        "condition": condition,
                        "people_accuracy_pct": _pooled(ac, an),
                        "model_accuracy_pct": _pooled(bc, bn),
                        "difference_pp": _pooled(bc, bn) - _pooled(ac, an),
                        "ci_low_pp": float(low),
                        "ci_high_pp": float(high),
                        "n_people": len(an),
                        "n_model": len(bn),
                        "note": "fewer than 10 sessions in a group: very uncertain" if few else "",
                    }
                )
    return pd.DataFrame(rows, columns=COMPARISON_COLUMNS)


def comparison_frame(db, study_id: str, *, shared_only: bool = False) -> pd.DataFrame:  # noqa: ANN001
    """The rows `compare_people_and_models` needs, read from a database the API wrote."""
    from analysis.analyze import SessionRecord, record_rows
    from api import export

    rows: list[dict] = []
    for judged in export.iter_judged(db, study_id, shared_only=shared_only):
        if judged.state is None or judged.verdict is None:
            continue
        kind = judged.row.participant_type
        if kind not in (*PEOPLE_TYPES, LLM_TYPE):
            continue
        group = llm_group_name(judged.row.agent_info) if kind == LLM_TYPE else kind
        used = judged.row.status == "complete" if kind == LLM_TYPE else not judged.verdict.excluded
        record = SessionRecord(judged.row.participant_id, kind, judged.state)
        for r in record_rows(record, judged.verdict):
            rows.append({**r, "group": group, "used": used})
    return (
        pd.DataFrame(rows, columns=["participant_id", "aided", "arm", "correct", "group", "used"])
        if not rows
        else pd.DataFrame(rows)[["participant_id", "aided", "arm", "correct", "group", "used"]]
    )


def model_session_counts(db, study_id: str) -> pd.DataFrame:  # noqa: ANN001
    """Per model group: sessions started, counted in the comparison (complete), screened out
    by the study's own checks, and stopped before the end (in progress: an unreadable answer,
    the token cap or an error; the reason is in the run report and record)."""
    from sqlalchemy import select

    from api.models import StudySession

    counts: dict[str, dict[str, int]] = {}
    for row in db.scalars(
        select(StudySession).where(
            StudySession.study_id == study_id, StudySession.participant_type == LLM_TYPE
        )
    ):
        group = counts.setdefault(
            llm_group_name(row.agent_info),
            {"started": 0, "counted": 0, "screened_out": 0, "stopped": 0},
        )
        group["started"] += 1
        key = {"complete": "counted", "screened_out": "screened_out"}.get(row.status, "stopped")
        group[key] += 1
    return pd.DataFrame(
        [{"model_group": g, **c} for g, c in sorted(counts.items())],
        columns=["model_group", "started", "counted", "screened_out", "stopped"],
    )
