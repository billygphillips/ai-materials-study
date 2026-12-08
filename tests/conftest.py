"""Test setup that must run before any test module is imported."""

import os

# api.main builds the app at import time and DATABASE_URL is required, so give it a
# harmless in-memory SQLite URL. Tests that need a real database pass their own.
os.environ.setdefault("DATABASE_URL", "sqlite://")
# The API loads the shared demo dataset in the background when it starts (#123); tests that
# start the app turn it off, and the tests of that feature turn it on for themselves.
os.environ.setdefault("LOAD_DEMO_DATASET", "false")
