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
- Date / role / who: 2026-12-06 / Architect / Claude (Opus 5.5) with Billy
- Done: PR #16 merged (phase A complete, #7 closed). Private design doc updated to v0.5 with section 11a "Two audiences, two modes" (`mode: demo | live`, `explain_mode`, `practice_items`). Billy's private notes are now in `~/Projects/private-notes/` (style guide draft, strategy and question examples, UI reference screenshots); reviewed by the Architect.
- Branches open: `docs/two-modes`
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
2. Static HTML mockups in `docs/mockups/`, in two rounds: first four style variants (font and accent options) of the landing page and one guided-tour step (simulation and results); **Billy picks one**; then the remaining screens in the chosen style: a researcher workspace view, a participant puzzle page with the strategy box, and explain mode. Based on Billy's private reference screenshots and style draft (never committed). All copy is `TODO(Billy): text`.
3. **Billy approves the mockups** before React work starts; record the approval here.
4. Playwright (`@playwright/test`, dev dependency in `web/`): a screenshot script at 1440px and 390px widths; Engineers check screenshots against STYLE.md and the mockups after UI changes and attach them to the pull request.

## Next steps (in order)
1. Billy reads `private/explainers/phase-A.md`.
2. Billy answers the open questions below (task families for the demo; how `docs/STYLE.md` relates to his private style draft).
3. Architect plans phase B (engine, puzzle generator, demo materials, strategy library) as issues, using `private/design.md` sections 6, 7, 11a and 14 and the phase B items above. The engine's config includes `mode`, `explain_mode` and `practice_items`, and the launch guard refuses `mode: live` with fake materials.

## Blockers and open questions for Billy
- Starlette's TestClient warns that it prefers `httpx2` over `httpx`; accepted for now; switching needs Billy's approval as a new dev dependency.
- Billy's private notes are in `~/Projects/private-notes/`: `STYLE.md` (style guide draft), `strategy_and_question_examples.md`, `ui-references/` (`main/` and `clickthrough/` screenshots). They are private background only: nothing from them is copied, quoted or closely paraphrased into the repo, issues or pull requests; the generator writes original puzzles; synthetic strategies copy form, not content; the Reviewer's local overlap check runs against everything in that folder.
- **Open:** which task families the demo uses (the private examples cover six; the design's within-subjects demo uses three).
- **Open:** whether `docs/STYLE.md` may be built from Billy's private style draft (it reads as intended for the repo), or must be written independently.

## Decisions since last update
(Also recorded in `docs/architecture.md` under "Decisions".)
- Billy authorised the Architect session to run Engineer and Reviewer subagents and to merge phase A PRs for #2 to #6 after the Reviewer's APPROVE and green CI (2026-12-06); extended to all of phase B the same day.
- Two audiences, two modes: researchers learn from the public site and docs; participants only see the study itself. The public site runs `mode: demo`; real studies run in `mode: live` on the researcher's own deployment (2026-12-06).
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
