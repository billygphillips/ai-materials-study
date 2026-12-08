"""The API for the end-to-end tests, with session seeds that repeat from run to run.

A new session picks where its attention item falls, its block order and its items from a seed
(`engine/select.py`). The real app draws that seed at random, so a test that depends on the
placement passes on some runs and fails on others. Here the n-th session started since the
server came up gets seed BASE + n, so two runs of the same specs build the same sessions and a
failure can be repeated. Set E2E_SEED_BASE to try other placements (CI uses its run number; the config prints the base).
Test infrastructure only: the app itself is not changed (`create_app` already takes a seed source).
"""

import itertools
import os

from api.main import create_app

_counter = itertools.count(int(os.environ.get("E2E_SEED_BASE", "1000")))

app = create_app(session_seed=lambda: next(_counter))
