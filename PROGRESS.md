# PROGRESS

Updated at the end of every session. A fresh session reads this after `AGENTS.md`.

## Current phase
**B. Engine** (see `private/design.md` section 14). Planned as issues #18 to #24 and #28; #18 merged (PR #29); #19 merged (PR #30); #20 merged (PR #31); #21 merged (PR #32); #22 in review (B5). Phase A is complete (2026-12-06).

### Live deployment (Render, Frankfurt)
- Web: https://ams-web-rqvg.onrender.com (shows "API: ok (commit <sha>)")
- API: https://ams-api-9zqg.onrender.com (`/health` returns the deployed commit; `/health/db` returns ok against managed Postgres 16)
- Services: `ams-api` (`0.5c-512mb`), `ams-db` (`0.1c-256mb`, 1 GB), `ams-web` (static, free); about $13.30/month. Auto-deploys from `main` after the `python` and `web` checks pass.
- `CORS_ORIGINS` on `ams-api` and `VITE_API_URL` on `ams-web` are set by hand in the Render dashboard (see `docs/deploy.md`).

## Last session
- Date / role / who: 2026-12-06 / Engineer / Claude (Sonnet 5.5), subagent of the Architect
- Done: PR #32 (#21, B4) merged: **the phase B checkpoint is met** (`cli validate` passes for both demo configs, all tests pass). Implemented #22 (B5) on `feat/design-assign`: `engine/design.py` (`Cell`, `build_cells`, `balance_report`: Latin-square orders x aid patterns, 18 cells for `strategy_demo`; between designs give one cell per condition), `engine/assign.py` (`assign(cells, counter, *, config, chosen_condition=None)` returns an `Assignment(cell, demo_chosen)`; caps check; condition choice demo-only and between-only), `tests/test_design.py`. Unsupported design settings raise `DesignError`. Small review follow-ups done (comment in `test_launch_guard_with_only_aids_fake`, worked examples issue #33). Learning note added to private notes.
- Branches open: `feat/design-assign`
- Pull requests open: B5 (#22), awaiting Reviewer
- Note for #28 and #23: a between `Cell` has `aided` = all task types for the condition named by `design.aided_condition` (`hint` in `hints_demo`) and `()` for the others. A within `Cell` has `task_order` and `aided` (task types shown with the aid). `assign` takes the count of sessions already allocated as `counter` (0 for the first).

## Phase B plan
Every issue is labelled `phase-B`. Engineer on Sonnet 5.5; a fresh Reviewer on Opus 5.5 per pull request; the Architect merges after APPROVE and green CI (standing permission).

| # | Issue | Depends on |
|---|---|---|
| #18 | B1: Study config model, mode rules (`mode`, `explain_mode`, `practice_items`), hash and JSON Schema | phase A |
| #19 | B2: Seeded puzzle generator with uniqueness solver (`truth_chain`, `swap_tracking`, `order_deduction`); owns the item model (`engine/materials.py`) | B1 |
| #20 | B3: Invented strategy library and hints demo materials | B2 |
| #21 | B4: Demo configs, `cli validate` / `cli schema`, launch guard (**checkpoint**) | B1, B2, B3 |
| #22 | B5: Counterbalancing cells (18 for `strategy_demo`, each with aided and unaided tasks), balance report, assignment (condition choice refused in live) | B1, B4 |
| #28 | B5b: Seeded item and aid selection, attention item placement | B2, B3, B5 |
| #23 | B6: Session state machine with `practice` phase, and scoring (answer keys never public) | B2, B4, B5, B5b |
| #24 | B7: Quality flags (lenient demo / strict live profiles), exclusions, provenance | B6 |
| #33 | B8: Worked examples (then set `flow.worked_example: true` in `strategy_demo.yaml`) | #19, #20, #23 |

**Live-mode safeguards are tested in:** #18 (explain mode forced off), #21 (fake materials refused), #22 (condition choice refused), #24 (strict bot-flag profile).

**Phase B checkpoint (met 2026-12-06, PR #32):** `uv run python -m cli validate` passes for both demo configs; all tests pass. Then the Architect writes `private/explainers/phase-B.md` for a total beginner.

## Phase A (complete)
Issues #2 to #8, all closed. See `private/explainers/phase-A.md`.

## Planned for phase C
Issues created so far (label `phase-C`): #25 (API and UI respect demo and live mode), #26 (participant practice screen). The rest are created when phase C is planned.

Start of phase C, before any React screens:
1. UI style guide: ported from Billy's draft to git-ignored `private/STYLE.md` (done 2026-12-06); updated with Billy's choice after the mockups.
2. Static HTML mockups in git-ignored `private/mockups/`, in two rounds: four style variants (font and accent options) of the landing page and one guided-tour step (simulation and results); **Billy picks one**; then a researcher workspace view, a participant puzzle page with the strategy box, and explain mode in the chosen style. Based on Billy's private reference screenshots (never committed). All copy is `TODO(Billy): text`.
3. **Billy approves the mockups** before React work starts; record the approval here.
4. Playwright (`@playwright/test`, dev dependency in `web/`): a screenshot script at 1440px and 390px; Engineers check screenshots against `private/STYLE.md` and the mockups after UI changes and attach them to the pull request.

Puzzle page (participant): a per-puzzle scratch pad plus option buttons, keyboard accessible. Add a `TODO(Billy): text` note telling participants not to type personal information in the scratch pad (it may be recorded: `flow.scratch_pad.record`).

## Planned for phase G (docs and release)
- README section **"Self-hosting for a real study"**: deploy your own copy, set `mode: live`, replace fake materials, complete the governance checklist (from the two-modes decision).

## Next steps (in order)
1. Reviewer reviews the #22 pull request; Architect merges after APPROVE and green CI.
2. The Architect writes `private/explainers/phase-B.md` (checkpoint met; not complete until #22, #28, #23, #24, #33 close).
3. Engineer continues with #28, #23, #24, then #33 (Architect orchestrates, merges on APPROVE + green CI).
4. Billy reads the rewritten `private/explainers/phase-A.md`.

## Blockers and open questions for Billy
- The launch guard lives in `validate_study` but nothing calls it at session start yet. #23 (a check in `make_state`) or #25 (the API) must refuse a live study unless `validate_study` passes.
- Starlette's TestClient warns that it prefers `httpx2` over `httpx`; accepted for now; switching needs Billy's approval as a new dev dependency.
- Billy's private notes are in `~/Projects/private-notes/` (`STYLE.md`, `strategy_and_question_examples.md`, `ui-references/`). Background only: nothing is copied, quoted or closely paraphrased into the repo, issues or pull requests; the Reviewer's local overlap check runs against everything in that folder.

## Decisions since last update
(Also recorded in `docs/architecture.md` under "Decisions".)
- Billy authorised the Architect session to run Engineer and Reviewer subagents and to merge phase A PRs for #2 to #6 after the Reviewer's APPROVE and green CI (2026-12-06); extended to all of phase B the same day.
- Two audiences, two modes: researchers learn from the public site and docs; participants only see the study itself. The public site runs `mode: demo`; real studies run in `mode: live` on the researcher's own deployment (2026-12-06).
- Hosting: Render (API `0.5c-512mb`, Postgres 16 `0.1c-256mb` with 1 GB, free static site, Frankfurt), about $13.30/month. Deployed 2026-12-06.
- Frontend in plain JavaScript; fonts self-hosted; Playwright as a dev dependency.
- The style guide and mockups gate phase C screens; both are private build aids (`private/STYLE.md`, `private/mockups/`).
- Approved implied dependencies: uvicorn, httpx (dev), psycopg[binary], pydantic-settings.
- Per-pull-request explain-back replaced by a private explainer per phase (`private/explainers/`); all learning material is private.
- Agents draft invented demo materials (plausible fake questions and strategies); Billy writes participant-facing, landing-page and guided-tour text.
- Demo task types: `truth_chain`, `swap_tracking`, `order_deduction`. Researcher walkthrough becomes a tabbed workspace with a guided tour. PyYAML approved. Explainers are written for a total beginner (2026-12-06).

## Phase status
| Phase | Issues closed | Explainer written | Notes |
|---|---|---|---|
| A | 7 / 7 | yes (being rewritten for a beginner) | Complete 2026-12-06; live on Render |
| B | 4 / 9 | no | #18 to #21 merged (checkpoint met); #22 in review; #23, #24, #28, #33 planned |
