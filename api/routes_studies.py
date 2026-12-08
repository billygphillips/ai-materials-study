"""Researcher-facing routes: the studies list and "About this copy".

`GET /api/studies` feeds the app's start page. It lists each loaded study with what a
researcher needs to recognise it (id, title, question, design, conditions, mode) and how many
sessions each participant type has. It never returns answer keys, participant ids, tokens or
any session content: counts only.

Access: in a copy where every study is `mode: demo` the list is public. As soon as any loaded
study is `mode: live` it needs the researcher token in the `X-Researcher-Token` header. The
token is read from the `RESEARCHER_TOKEN` setting, compared in constant time and never logged.
If a study is live and no token is set, nobody gets in (fail closed).

`GET /api/about` is always public and holds nothing secret: version, mode, a data policy
sentence, the source URL and the engine commit.
"""

from __future__ import annotations

import secrets
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import APIKeyHeader
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from api.models import PARTICIPANT_TYPES, StudySession
from api.studies import LoadedStudy
from engine.aids import aid_libraries, load_aids
from engine.config import NO_AID, StudyConfig
from engine.materials import MaterialsError
from engine.study_materials import StudyMaterials

router = APIRouter(prefix="/api", tags=["researcher"])
researcher_header = APIKeyHeader(
    name="X-Researcher-Token",
    auto_error=False,
    description="The researcher token (RESEARCHER_TOKEN). Needed when any study is live.",
)

# Drafted text, listed on tracking issue #69.
UNAUTHORIZED = "A researcher token is needed. Send it in the X-Researcher-Token header."
DATA_POLICY = {
    "demo": "This is a demo copy: all study materials are invented, no personal data is "
    "requested, and nothing recorded here is real research data. Sessions started by "
    "visitors are deleted after 24 hours.",
    "live": "This copy runs live studies: what is stored and for how long is set by each "
    "study's own data governance, and the researcher running this copy is responsible for it.",
}

_AID_NOUN = {"strategy_text": "strategy", "hint_text": "hint", "text": "aid"}
_SOURCE_WORDING = {
    "ai": "AI-written",
    "human": "Human-written",
    "generic": "Generic",
    "mixed": "Mixed-source",
}


class ConditionInfo(BaseModel):
    name: str = Field(description="The condition's name in the config, or aided/unaided.")
    aided: bool = Field(description="Whether this condition shows the aid.")
    aid_source: Literal["ai", "human", "generic", "mixed", "none"] = Field(
        description="Where the aid came from: ai, human, generic, mixed (more than one), or "
        "none for a condition without an aid."
    )
    label: str = Field(description="Readable label, for example 'AI-written strategy'.")


class ArmInfo(BaseModel):
    name: str = Field(
        description="The arm's name in the config (`no_aid` for the arm without an aid)."
    )
    short_label: str = Field(
        description="A short, distinct label for charts and tables: the arm's name with spaces "
        "for underscores. Arm names are unique, so these labels are too."
    )
    label: str = Field(description="Readable label for researchers, e.g. 'AI-written strategy'.")
    source: Literal["ai", "human", "generic", "none"] = Field(
        description="Declared source of the arm's aids; none for the arm without an aid. "
        "Researcher-facing only: participants never see it."
    )
    participant_label: str | None = Field(
        description="What participants see the aid called in this arm (the arm's own label, "
        "else the study's shared aid label); null for the arm without an aid."
    )
    aid_library: str | None = Field(description="The arm's aid library file; null for no aid.")


class ComparisonInfo(BaseModel):
    name: str = Field(description="'a vs b': the estimate is a minus b.")
    kind: Literal["arm_vs_no_aid", "declared"] = Field(
        description="arm_vs_no_aid: computed for every aid arm when the study has a no-aid arm. "
        "declared: a pairwise comparison between aid arms written in the config in advance."
    )
    a: str = Field(description="Name of the first arm.")
    b: str = Field(description="Name of the second arm.")


class StudySummary(BaseModel):
    study_id: str = Field(description="The study's id from its config.")
    title: str = Field(description="Researcher-facing title (may state the hypothesis).")
    research_question: str = Field(
        description="Researcher-facing description of what the study compares (the config's "
        "public_description). Never shown to participants."
    )
    design: Literal["within", "between"] = Field(description="Within or between design.")
    conditions: list[ConditionInfo] = Field(description="Conditions, labelled by aid source.")
    arms: list[ArmInfo] = Field(
        default_factory=list,
        description="The aid arms with their sources and labels; empty for a study without arms.",
    )
    mode: Literal["demo", "live"] = Field(description="The study's mode.")
    sessions: dict[str, int] = Field(
        description="Session counts by participant type (human, human_demo, bot, llm_agent), "
        "including incomplete sessions. Counts only; no ids."
    )


class StudiesResponse(BaseModel):
    studies: list[StudySummary]


class AboutResponse(BaseModel):
    version: str = Field(description="The app version.")
    mode: Literal["demo", "live"] = Field(
        description="live if any loaded study is live, otherwise demo."
    )
    data_policy: str = Field(description="One sentence on what data this copy holds.")
    source_url: str = Field(description="Where this copy's source code is.")
    engine_commit: str = Field(description="The git commit being served (unknown if not set).")


def any_live(studies: dict[str, LoadedStudy]) -> bool:
    return any(s.config.mode == "live" for s in studies.values())


def require_researcher(
    request: Request, supplied: Annotated[str | None, Depends(researcher_header)] = None
) -> None:
    """Public while every study is demo; otherwise the researcher token is required."""
    if not any_live(request.app.state.studies):
        return
    expected = request.app.state.settings.researcher_token
    # Always compare something so a missing token costs the same as a wrong one; with no
    # token configured the empty string never matches because we also check `expected`.
    ok = secrets.compare_digest(
        (supplied or "").encode("utf-8"),
        (expected.get_secret_value() if expected else "").encode("utf-8"),
    )
    if expected is None or not expected.get_secret_value() or not supplied or not ok:
        raise HTTPException(
            status_code=401, detail=UNAUTHORIZED, headers={"WWW-Authenticate": "X-Researcher-Token"}
        )


def study_aid_source(
    config: StudyConfig, root: str, materials: StudyMaterials | None = None
) -> Literal["ai", "human", "generic", "mixed", "none"]:
    """The source of the study's aids, from its aid library ('mixed' when more than one).

    With `materials` (read once at startup) no file is read; without, the files are read."""
    if materials is not None:
        aids = [a for _digest, library in materials.libraries.values() for a in library]
    else:
        try:
            aids = [a for _, path in aid_libraries(config) for a in load_aids(f"{root}/{path}")]
        except (MaterialsError, OSError):
            return "none"
    sources = {a.source for a in aids if a.source != "none"}
    if not sources:
        return "none"
    if len(sources) > 1:
        return "mixed"
    return next(iter(sources))  # type: ignore[return-value]


def study_conditions(
    config: StudyConfig, root: str, materials: StudyMaterials | None = None
) -> list[ConditionInfo]:
    if config.arms is not None:
        # With aid arms every arm is a condition, named as in the config. The arm's declared
        # source labels it for the researcher; participants never see it.
        noun = _AID_NOUN[config.materials.aid_kind]
        conditions = [
            ConditionInfo(
                name=arm.name,
                aided=True,
                aid_source=arm.source,
                label=f"{_SOURCE_WORDING[arm.source]} {noun}",
            )
            for arm in config.arms.aid_arms
        ]
        if config.arms.include_no_aid:
            conditions.append(
                ConditionInfo(name=NO_AID, aided=False, aid_source="none", label="No aid")
            )
        return conditions
    source = study_aid_source(config, root, materials)
    noun = _AID_NOUN[config.materials.aid_kind]
    aided_label = f"{_SOURCE_WORDING[source]} {noun}" if source != "none" else f"Aid ({noun})"
    aided = ConditionInfo(name="aided", aided=True, aid_source=source, label=aided_label)
    unaided = ConditionInfo(name="unaided", aided=False, aid_source="none", label="No aid")
    if config.design.type == "within":
        return [aided, unaided]
    # Between: keep the config's condition names, in the config's order.
    return [
        aided.model_copy(update={"name": name})
        if name == config.design.aided_condition
        else unaided.model_copy(update={"name": name})
        for name in config.design.conditions or ()
    ]


def short_arm_label(name: str) -> str:
    """The arm's name as words: distinct because arm names are unique."""
    return name.replace("_", " ")


def study_arms(config: StudyConfig) -> list[ArmInfo]:
    """The study's arms, aid arms in config order then no_aid; empty without arms."""
    if config.arms is None:
        return []
    noun = _AID_NOUN[config.materials.aid_kind]
    arms = [
        ArmInfo(
            name=arm.name,
            short_label=short_arm_label(arm.name),
            label=f"{_SOURCE_WORDING[arm.source]} {noun}",
            source=arm.source,
            participant_label=arm.label or config.materials.aid_label,
            aid_library=arm.aid_library,
        )
        for arm in config.arms.aid_arms
    ]
    if config.arms.include_no_aid:
        arms.append(
            ArmInfo(
                name=NO_AID,
                short_label=short_arm_label(NO_AID),
                label="No aid",
                source="none",
                participant_label=None,
                aid_library=None,
            )
        )
    return arms


def study_comparisons(config: StudyConfig) -> list[ComparisonInfo]:
    """Every planned comparison of an arm study: each aid arm against no aid, then the
    contrasts declared in the config. Empty without arms."""
    if config.arms is None:
        return []
    return [
        ComparisonInfo(
            name=f"{a} vs {b}",
            kind=kind,  # type: ignore[arg-type]
            a=a,
            b=b,
        )
        for kind, a, b in config.arms.planned_contrasts()
    ]


def _session_counts(db: Session) -> dict[str, dict[str, int]]:
    rows = db.execute(
        select(StudySession.study_id, StudySession.participant_type, func.count()).group_by(
            StudySession.study_id, StudySession.participant_type
        )
    )
    counts: dict[str, dict[str, int]] = {}
    for study_id, participant_type, n in rows:
        counts.setdefault(study_id, {})[participant_type] = n
    return counts


@router.get(
    "/studies",
    response_model=StudiesResponse,
    dependencies=[Depends(require_researcher)],
    responses={401: {"description": "Live copy: the researcher token is missing or wrong."}},
    summary="The studies on this copy",
)
def list_studies(request: Request) -> StudiesResponse:
    studies: dict[str, LoadedStudy] = request.app.state.studies
    root: str = request.app.state.settings.study_root
    with Session(request.app.state.engine) as db:
        counts = _session_counts(db)
    return StudiesResponse(
        studies=[
            StudySummary(
                study_id=study_id,
                title=loaded.config.title,
                research_question=loaded.config.public_description,
                design=loaded.config.design.type,
                conditions=study_conditions(loaded.config, root, loaded.materials),
                arms=study_arms(loaded.config),
                mode=loaded.config.mode,
                sessions={t: counts.get(study_id, {}).get(t, 0) for t in PARTICIPANT_TYPES},
            )
            for study_id, loaded in studies.items()
        ]
    )


@router.get("/about", response_model=AboutResponse, summary="About this copy")
def about(request: Request) -> AboutResponse:
    settings = request.app.state.settings
    mode = "live" if any_live(request.app.state.studies) else "demo"
    return AboutResponse(
        version=settings.app_version,
        mode=mode,
        data_policy=DATA_POLICY[mode],
        source_url=settings.source_url,
        engine_commit=settings.git_commit,
    )
