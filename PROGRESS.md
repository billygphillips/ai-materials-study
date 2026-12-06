# PROGRESS

Updated at the end of every session. A fresh session reads this after `AGENTS.md`.

## Current phase
A. Setup (see `private/design.md` section 14). #2 (A1), #3 (A2), #4 (A3), #5 (A4) and #6 (A5) are merged (PRs #10 to #14); #8 (A7) is done (the "protect main" ruleset requires `python` and `web`). #7 (A6, Render deploy) is in review as a pull request; it closes only after the live checks pass.

## Last session
- Date / role / who: 2026-12-06 / Engineer / Claude (Sonnet 5.5)
- Done: PR #14 (#6, A5) is merged. Prepared #7 (A6) on `chore/render-deploy`: `render.yaml` (API web service on Docker, Postgres, static site with SPA rewrite, auto-deploy after checks pass), `docs/deploy.md` (steps for Billy), `api/settings.py` accepts `GIT_COMMIT` or `RENDER_GIT_COMMIT` (tests), test that `postgresql://` URLs use psycopg 3. Plan IDs in `render.yaml` use Render's current names (`0.5c-512mb`, `0.1c-256mb`). Learning note added to `private/LEARNING_NOTES.md`.
- Branches open: `chore/render-deploy`
- Pull requests open: A6 Render deploy (part of #7, does not close it)

## Phase A plan
Every issue is labelled `phase-A`. Work them in order; dependencies are in the table.

| # | Issue | Depends on | Who |
|---|---|---|---|
| #2 | A1: Python project skeleton (uv, ruff, pytest, engine purity test) | none | Engineer |
| #3 | A2: CI for Python, job `python` | A1 | Engineer |
| #4 | A3: FastAPI hello world, `/health`, `/health/db`, Alembic baseline | A1, A2 | Engineer |
| #5 | A4: React (Vite, JavaScript) hello world, CI job `web` | A2, A3 | Engineer |
| #6 | A5: Docker Compose (api, web, Postgres) | A3, A4 | Engineer |
| #7 | A6: Hello-world deploy to Render via `render.yaml` | A5 | Engineer + Billy (account, Blueprint, payment) |
| #8 | A7: Add `python` and `web` to the "protect main" ruleset as required status checks | A2, A4 | **Billy** |

**Phase A checkpoint:** CI green on `main`; deployed hello world reachable online (API `/health`, `/health/db`, frontend showing "API: ok"); required status checks configured. Then the Architect writes `private/explainers/phase-A.md`.

## Planned for phase B (issues created when phase B is planned)
- **Puzzle generator:** `materials/generate.py`, seeded, with a brute-force solver that keeps only puzzles with exactly one solution, for the invented task types of the within-subjects demo. Tests: same seed gives identical output; every puzzle has exactly one solution (checked independently); fixtures with 0 and 2+ solutions are rejected; stored answer equals the solver's solution; runs in a few seconds in CI.
- **Hints demo materials:** a small invented set of word puzzles and hints for the between-subjects demo, written by an agent.
- **Invented strategy library:** `strategies/demo_strategies_v1.jsonl`, drafted by an agent from Billy's private style brief (local background only; nothing from it is copied, quoted or summarised in the repo, issues or pull requests). The Reviewer checks locally, without committing anything, that no 6-word sequence is shared between the brief and the library.

## Planned for the start of phase C (before any React screens)
1. `docs/STYLE.md`: one page; one font pairing (self-hosted), one accent colour plus greys, spacing scale, card, button and table styles, chart colours and a matching Plotly template, accessibility basics (contrast, readable sizes, keyboard use). Calm research tool or data-journalism look: no gradients, glassy cards, big shadows, emoji, centred marketing heroes or filler text.
2. Static HTML mockups in `docs/mockups/`: landing page, one researcher walkthrough step, simulation and results, participant puzzle page with the strategy box, explain mode. Based on Billy's private reference screenshots and notes (never committed). All copy is `TODO(Billy): text`.
3. **Billy reviews and approves the mockups** before React work starts; record the approval here.
4. Playwright (`@playwright/test`, dev dependency in `web/`): a screenshot script at desktop and phone widths; Engineers check screenshots against STYLE.md and the mockups after UI changes.

## Next steps (in order)
1. Reviewer reviews the A6 pull request; merge after APPROVE and green CI (`python` and `web`).
2. Billy follows `docs/deploy.md` (account, card, GitHub, apply Blueprint, paste the two URLs) and runs the live checks.
3. A follow-up pull request records the live URLs here and closes #7; then the Architect writes `private/explainers/phase-A.md`.

## Blockers and open questions for Billy
- Starlette's TestClient warns that it prefers `httpx2` over `httpx`; accepted for now; switching needs Billy's approval as a new dev dependency.
- Billy to add the strategy style brief, example questions and example strategies to `~/Projects/private-notes/` before phase B strategy work. They are private background only: the generator writes original puzzles, synthetic strategies copy form not content, and the Reviewer's local overlap check runs against everything in that folder.
- Billy sets up Render payment at issue #7 (A6), after #2 to #6 are merged.
- Billy to add reference screenshots and notes to `~/Projects/private-notes/ui-references/` before phase C mockups.
- The ruleset has `require_extra_approval_for_unattributed_changes` enabled. If the first `gh pr merge` is blocked, check this setting.

## Decisions since last update
(Also recorded in `docs/architecture.md` under "Decisions".)
- Billy authorised the Architect session to run Engineer and Reviewer subagents and to merge phase A PRs for #2 to #6 after the Reviewer's APPROVE and green CI (2026-12-06).
- Hosting: Render (Starter API, Basic Postgres, free static site, Frankfurt), about $13/month.
- Frontend in plain JavaScript; fonts self-hosted; Playwright as a dev dependency.
- STYLE.md and mockups gate phase C screens.
- Approved implied dependencies: uvicorn, httpx (dev), psycopg[binary], pydantic-settings.
- Per-pull-request explain-back replaced by a private explainer per phase (`private/explainers/`); all learning material is private.
- Agents draft invented demo materials; Billy writes participant-facing and walkthrough text.

## Phase status
| Phase | Issues closed | Explainer written | Notes |
|---|---|---|---|
| A | 6 / 7 | no | #7 in review (deploy by Billy after merge) |
