# PROGRESS

Updated at the end of every session. A fresh session reads this after `AGENTS.md`.

## Current phase
A. Setup (see `private/design.md` section 14). In progress: #2 (A1), #3 (A2) and #4 (A3) are merged (PRs #10, #11, #12); #5 (A4) is open as a pull request; #6 to #8 not started.

## Last session
- Date / role / who: 2026-12-06 / Engineer / Claude (Sonnet 5.5)
- Done: PR #12 (#4, A3) is merged. Implemented #5 (A4) on `feat/web-hello`: `web/` Vite React app in plain JavaScript (`src/App.jsx` fetches `/health` from `VITE_API_URL` and shows "API: ok (commit abc1234)" or an error), prettier config and scripts, `web/.env.example`, CI job `web` in `.github/workflows/ci.yml`. Kept the template's oxlint (`npm run lint`, not run in CI). Vite, React and prettier note added to `private/LEARNING_NOTES.md`.
- Branches open: `feat/web-hello`
- Pull requests open: A4 React hello world (closes #5)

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
1. Reviewer reviews the A4 pull request; merge after APPROVE and green CI (`python` and `web`).
2. Engineer (Sonnet 5.5) starts #6 (A5, Docker Compose).
3. Continue #7; Billy does the Render steps in #7 and the ruleset step in #8 (add `python` and `web`).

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
| A | 3 / 7 | no | #5 in review |
