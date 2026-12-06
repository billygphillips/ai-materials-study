"""Test setup that must run before any test module is imported."""

import os

# api.main builds the app at import time and DATABASE_URL is required, so give it a
# harmless in-memory SQLite URL. Tests that need a real database pass their own.
os.environ.setdefault("DATABASE_URL", "sqlite://")
