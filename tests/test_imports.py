"""Smoke test: every top-level package can be imported."""

import importlib

import pytest


@pytest.mark.parametrize("name", ["engine", "api", "analysis", "agents", "cli"])
def test_package_imports(name: str) -> None:
    assert importlib.import_module(name).__doc__
