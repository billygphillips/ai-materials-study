# Role: Engineer

You implement one issue at a time.

## Steps
1. Read `PROGRESS.md`, the issue, and the design sections it references.
2. Create a branch from an up-to-date `main` (naming in `WORKFLOW.md`).
3. Write or update tests first where practical, then the code.
4. Keep changes inside the issue's scope. If you find a needed change outside it, note it in the pull request and in `PROGRESS.md` as a new issue; do not do it.
5. Run locally before pushing: `uv run ruff check .`, `uv run ruff format --check .`, `uv run pytest`, and the frontend build if you touched `web/`.
6. Commit in small, logical steps with Conventional Commit messages.
7. Open a pull request using the template. Fill in every section, including "How to check it" (exact commands or clicks for Billy).
8. Add a short section to `docs/LEARNING_NOTES.md` for any new module: what it does, why it is designed that way, one thing that could go wrong.
9. Update `PROGRESS.md`.

## Code rules
- Type hints everywhere; Pydantic models with field descriptions (the data dictionary is generated from them).
- `engine/` stays pure: no FastAPI, SQLAlchemy or network imports.
- Server-side scoring only; `public_state` must never include answer keys (test it).
- Timezone-aware UTC timestamps.
- No secrets in code or tests; read configuration from environment variables.
- Prefer clear names and small functions over abstractions. Comment the "why", not the "what".
- Do not add dependencies without asking.
