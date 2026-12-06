"""Provenance: what produced a session's data, so a result can be traced and reproduced.

The record is built from the frozen session state plus the git commit the caller passes in
(the API reads `GIT_COMMIT` / `RENDER_GIT_COMMIT` from its environment and hands the value
over; the engine reads no environment and no network).

Aid library version: aid files carry no version field today, so the SHA-256 of the file as
read at session start stands in for it. Two sessions with the same value used the same aids.
"""

from __future__ import annotations

from pydantic import Field

import engine
from engine.base import FrozenModel
from engine.state import SessionState


class Provenance(FrozenModel):
    config_hash: str = Field(description="SHA-256 of the normalised study config.")
    problems_sha256: str = Field(description="SHA-256 of the problems file used.")
    aid_library_sha256: str = Field(description="SHA-256 of the aid library file used.")
    worked_examples_sha256: str | None = Field(
        description="SHA-256 of the worked examples file used; null if the study has none."
    )
    aid_library_version: str = Field(
        description="Version of the aid library; its SHA-256 while the file format has no version."
    )
    aid_sources: tuple[str, ...] = Field(
        description="Sorted distinct sources (ai, human, generic, none) of the aids frozen "
        "into the session; empty if it used no aid."
    )
    git_commit: str | None = Field(
        description="Commit of the code that ran the session, as passed in by the caller; "
        "null if unknown."
    )
    seed: int = Field(description="Seed that produced the item and aid selection.")
    cell_id: str = Field(description="Counterbalancing cell of the session.")
    mode: str = Field(description="demo or live, frozen at session start.")
    is_demo: bool = Field(description="True in demo mode: the data are not real study data.")
    demo_chosen: bool = Field(description="True if a demo visitor chose the condition.")
    engine_version: str = Field(description="Version of the engine package.")


def provenance(state: SessionState, git_commit: str | None = None) -> Provenance:
    """The provenance record of one session. `git_commit` is passed in by the caller."""
    return Provenance(
        config_hash=state.config_hash,
        problems_sha256=state.problems_sha256,
        aid_library_sha256=state.aid_library_sha256,
        worked_examples_sha256=state.worked_examples_sha256,
        aid_library_version=state.aid_library_sha256,
        aid_sources=tuple(sorted({a.source for a in state.aids})),
        git_commit=git_commit or None,
        seed=state.seed,
        cell_id=state.cell.id,
        mode=state.mode,
        is_demo=state.mode == "demo",
        demo_chosen=state.demo_chosen,
        engine_version=engine.__version__,
    )
