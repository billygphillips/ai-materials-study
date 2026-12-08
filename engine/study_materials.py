"""A study's materials, read and parsed once: problems, aid libraries and worked examples.

`make_state` used to read and parse these files at every session start. On the API that runs
while the study's counter row is locked, so every start waited for the disk and the parser.
`load_study_materials` does the reading once (at startup); `make_state(materials=...)` then
only picks from what is in memory. The parsed objects are frozen (read-only) models, so
sharing them between sessions is safe. The cache is keyed by the SHA-256 of each file's
bytes, so two studies that point at the same file share one parsed copy, and a changed file
is a different key. Without `materials`, `make_state` reads the files itself, as before, and
builds the identical state (tests/test_study_materials.py).
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from engine.aids import Aid, aid_libraries, parse_aids
from engine.config import StudyConfig
from engine.examples import WorkedExample, parse_worked_examples
from engine.materials import Item, MaterialsError, parse_items


@dataclass(frozen=True)
class StudyMaterials:
    """Parsed content and file hashes of one study."""

    problems_sha256: str
    items: tuple[Item, ...]
    # One entry per aid library, by arm name (None for a study without arms): (hash, aids).
    libraries: dict[str | None, tuple[str, tuple[Aid, ...]]]
    examples_sha256: str | None
    examples: tuple[WorkedExample, ...] | None

    @property
    def library_hashes(self) -> dict[str | None, str]:
        return {name: digest for name, (digest, _aids) in self.libraries.items()}


@dataclass
class MaterialsCache:
    """Parsed files by (kind, SHA-256 of the bytes). Used only at startup, on one thread."""

    parsed: dict[tuple[str, str], Any] = field(default_factory=dict)

    def get(self, kind: str, data: bytes, path: str, parse) -> tuple[str, Any]:  # noqa: ANN001
        digest = hashlib.sha256(data).hexdigest()
        key = (kind, digest)
        if key not in self.parsed:
            self.parsed[key] = parse(data.decode("utf-8"), path)
        return digest, self.parsed[key]


def _read(root: Path, relative: str) -> bytes:
    try:
        return (root / relative).read_bytes()
    except OSError as exc:
        raise MaterialsError(f"{root / relative}: cannot read file: {exc.strerror}") from exc


def load_study_materials(
    config: StudyConfig, root: str | Path, cache: MaterialsCache | None = None
) -> StudyMaterials:
    """Read and parse the files a study points to. Raises `MaterialsError` as the loaders do."""
    root_dir = Path(root)
    cache = cache or MaterialsCache()
    problems = config.materials.problems
    problems_sha, items = cache.get("items", _read(root_dir, problems), problems, parse_items)
    libraries: dict[str | None, tuple[str, tuple[Aid, ...]]] = {}
    for arm_name, path in aid_libraries(config):
        digest, aids = cache.get("aids", _read(root_dir, path), path, parse_aids)
        libraries[arm_name] = (digest, aids)
    examples_sha: str | None = None
    examples: tuple[WorkedExample, ...] | None = None
    if config.flow.worked_example and config.materials.worked_examples is not None:
        path = config.materials.worked_examples
        examples_sha, examples = cache.get(
            "examples", _read(root_dir, path), path, parse_worked_examples
        )
    return StudyMaterials(problems_sha, items, libraries, examples_sha, examples)
