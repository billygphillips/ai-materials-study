"""Rebuild tests/fixtures/llm_run_fake.json (a tiny run of a FAKE model; never real results).

uv run python -m tests.make_llm_fixture
"""

import tempfile
from pathlib import Path

from tests.test_llm_participant import FIXTURE, make_fixture

if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        make_fixture(FIXTURE, Path(folder))
    print(f"wrote {FIXTURE}")
