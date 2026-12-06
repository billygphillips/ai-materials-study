"""Purity guard: engine/ must not import web, database or network libraries.

Keeping the engine pure means it can be tested and simulated without a server.
"""

import ast
from pathlib import Path

# Checks static imports only; dynamic imports (__import__, importlib) are not detected.
FORBIDDEN = {
    "fastapi",
    "starlette",
    "uvicorn",
    "sqlalchemy",
    "psycopg",
    "alembic",
    "sqlite3",
    "httpx",
    "requests",
    "socket",
}
ENGINE_DIR = Path(__file__).resolve().parent.parent / "engine"


def forbidden_imports(source: str) -> set[str]:
    """Return the forbidden top-level modules imported by the given source code."""
    found: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            found |= {alias.name.split(".")[0] for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            found.add(node.module.split(".")[0])
    return found & FORBIDDEN


def test_checker_detects_forbidden_imports() -> None:
    assert forbidden_imports("import fastapi") == {"fastapi"}
    assert forbidden_imports("from sqlalchemy.orm import Session") == {"sqlalchemy"}
    assert forbidden_imports("import os, socket") == {"socket"}


def test_checker_allows_clean_code() -> None:
    assert forbidden_imports("import json\nfrom pathlib import Path") == set()
    # A relative import of a sibling module named like a forbidden one is not the library.
    assert forbidden_imports("from . import requests") == set()


def test_engine_modules_are_pure() -> None:
    problems = {}
    for path in ENGINE_DIR.rglob("*.py"):
        bad = forbidden_imports(path.read_text(encoding="utf-8"))
        if bad:
            problems[str(path.relative_to(ENGINE_DIR.parent))] = sorted(bad)
    assert problems == {}
