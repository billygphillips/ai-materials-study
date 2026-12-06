# PROGRESS

Updated at the end of every session. A fresh session reads this after `AGENTS.md`.

## Current phase
**Phase A is complete** (2026-12-06). All seven issues are closed. Next: plan phase B (engine) as the Architect.

### Live deployment (Render, Frankfurt)
- Web: https://ams-web-rqvg.onrender.com (shows "API: ok (commit <sha>)")
- API: https://ams-api-9zqg.onrender.com (`/health` returns the deployed commit; `/health/db` returns ok against managed Postgres 16)
- Services: `ams-api` (`0.5c-512mb`), `ams-db` (`0.1c-256mb`, 1 GB), `ams-web` (static, free); about $13.30/month. Auto-deploys from `main` after the `python` and `web` checks pass.
- `CORS_ORIGINS` on `ams-api` and `VITE_API_URL` on `ams-web` are set by hand in the Render dashboard (see `docs/deploy.md`).

## Last session
- Date / role / who: 2026-12-06 / Architect / Claude (Opus 5.5) with Billy, orchestrating Engineer (Sonnet 5.5) and Reviewer (Opus 5.5) subagents
- Done: PR #15 (repo side of #7) merged; Billy created the Render account and applied the Blueprint; live checks passed (API `/health` shows commit `0d8ac63`, `/health/db` ok, CORS allows only the web origin, web page shows "API: ok"). This pull request records the URLs and closes #7. Phase A explainer written to `private/explainers/phase-A.md`.
- Branches open: `docs/phase-a-complete`
- Pull requests open: this one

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
1. Billy reads `private/explainers/phase-A.md`.
2. Architect plans phase B (engine, puzzle generator, demo materials, strategy library) as issues, using `private/design.md` section 14 and the phase B items below. Needs Billy's go-ahead on whether the standing merge permission extends to phase B.
3. Billy adds the strategy examples to `~/Projects/private-notes/` before the strategy-library issue starts.

## Blockers and open questions for Billy
- Starlette's TestClient warns that it prefers `httpx2` over `httpx`; accepted for now; switching needs Billy's approval as a new dev dependency.
- Billy to add the strategy style brief, example questions and example strategies to `~/Projects/private-notes/` before phase B strategy work. They are private background only: the generator writes original puzzles, synthetic strategies copy form not content, and the Reviewer's local overlap check runs against everything in that folder.
- Billy to add reference screenshots and notes to `~/Projects/private-notes/ui-references/` before phase C mockups.

## Decisions since last update
(Also recorded in `docs/architecture.md` under "Decisions".)
- Billy authorised the Architect session to run Engineer and Reviewer subagents and to merge phase A PRs for #2 to #6 after the Reviewer's APPROVE and green CI (2026-12-06).
- Hosting: Render (API `0.5c-512mb`, Postgres 16 `0.1c-256mb` with 1 GB, free static site, Frankfurt), about $13.30/month. Deployed 2026-12-06.
- Frontend in plain JavaScript; fonts self-hosted; Playwright as a dev dependency.
- STYLE.md and mockups gate phase C screens.
- Approved implied dependencies: uvicorn, httpx (dev), psycopg[binary], pydantic-settings.
- Per-pull-request explain-back replaced by a private explainer per phase (`private/explainers/`); all learning material is private.
- Agents draft invented demo materials; Billy writes participant-facing and walkthrough text.

## Phase status
| Phase | Issues closed | Explainer written | Notes |
|---|---|---|---|
| A | 7 / 7 | yes | Complete 2026-12-06; live on Render |
