# AGENTS.md

Instructions for a coding agent working in a researcher's copy of StudyRig, a template for running experiments where people, or language models, answer multiple-choice puzzles, with or without a written aid. A study is a YAML file in `config/`, with puzzles in `materials/` and aids in `aids/`. Run every command from the repository root.

## Setting up a study

Follow `.agents/skills/study-setup/SKILL.md`. It is the full instruction; do not work from a summary. Its key rules:

- Ask the researcher the design questions (within or between, aid arms, comparisons, items, sample size) before choosing anything.
- Never set `mode: live` unless the researcher asks. Never remove an `is_fake` or `is_demo` flag to make validation pass; if a live study needs real materials, the researcher supplies them. Never invent an aid `source`.
- Run `cli llm-run` only with `--dry-run`, and never read or print API keys or `.env`. Never run `cli completion-codes` (it prints participant ids; the researcher runs it).
- Show the whole output of `cli validate` every time, and say what it means.
- Choose the sample size from a full-size `cli power` run with stated assumptions, never from a quick run.
- Never read `.env`, use a real database, deploy, or commit secrets, participant data, exports or database files.

## Checks

```
uv sync
uv run python -m cli validate config/<your_study>.yaml   # config, materials, aids and the launch guard
uv run pytest -q
uv run ruff check . && uv run ruff format --check .
```

After changing `engine/config.py`, regenerate `docs/config.schema.json` (`uv run python -m cli schema > docs/config.schema.json`) and the config reference (`uv run python -m cli config-reference`). The other commands (`simulate`, `analyze`, `power`, `bots`, `llm-run`) are listed in the skill and on the docs site.

## Live studies

A study with `mode: live` needs your own approved materials and your own consent and debrief text (`flow.step_text.consent` and `flow.step_text.complete`). It refuses to start with invented materials or the built-in text. Real studies run on your own deployment, not on a public demo; see `docs/deploy.md` and `docs/data_governance.md` first.

## Ground rules

- `engine/` has no web or database imports. Answer keys never reach the browser.
- No secrets and no real participant data in tracked files.
