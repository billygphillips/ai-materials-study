# PROGRESS

Updated at the end of every session. A fresh session reads this after `AGENTS.md`.

## Current phase
**B. Engine** (see `private/design.md` section 14). Issues: #18 to #24, #28, #33, #37, #38, #41 and #45. Merged: #18 (PR #29), #19 (PR #30), #20 (PR #31), #21 (PR #32), #22 (PR #34), #28 (PR #35), #23 (PR #36), #37 (PR #39), #38 (PR #40), #41 (PR #42), #24 (PR #43), #33 (PR #44). #45 (B12, worked-example clean-ups) in review. Phase A is complete (2026-12-06).

### Live deployment (Render, Frankfurt)
- Web: https://ams-web-rqvg.onrender.com (shows "API: ok (commit <sha>)")
- API: https://ams-api-9zqg.onrender.com (`/health` returns the deployed commit; `/health/db` returns ok against managed Postgres 16)
- Services: `ams-api` (`0.5c-512mb`), `ams-db` (`0.1c-256mb`, 1 GB), `ams-web` (static, free); about $13.30/month. Auto-deploys from `main` after the `python` and `web` checks pass.
- `CORS_ORIGINS` on `ams-api` and `VITE_API_URL` on `ams-web` are set by hand in the Render dashboard (see `docs/deploy.md`).

## Last session
- Date / role / who: 2026-12-06 / Engineer / Claude (Sonnet 5.5), subagent of the Architect (B12, #45, after B8, #33)
- Done earlier this day (B8, #33, branch `feat/worked-examples`): `materials/worked_examples.yaml` has one invented worked example per task type (puzzle from `generate_example_puzzles()`, seed 9001, ids `tc-ex`, `sw-ex`, `od-ex`; hand-written solution ending in `Answer: <option>`), validated by the frozen `WorkedExample` model in `engine/examples.py`. Config: `materials.worked_examples` (optional path; required when `flow.worked_example` is true). `cli validate` checks one example per design task type, no id or puzzle shared with the items, and the launch guard covers fake examples. State machine: the `example` step comes after the aid step and before the items, aided blocks only; its public state (`worked_example`: prompt, options, solution, `correct_option`) shows the answer on purpose; never scored, never in quality flags. The aided blocks' examples are frozen in the state (`worked_examples`, `worked_examples_sha256`) and the hash is in provenance. `strategy_demo.yaml` sets `worked_example: true`; hints_demo is unchanged apart from the new field default. The pinned-session test now lists the example step. PR #43 (#24, B7) is merged.
- B12 (#45, branch `chore/example-cleanups`): removed the "Strategy:" line from each worked solution (method-neutral); the `Answer:` line check is an exact match (`Answer: AB` is not `A`); example puzzles are no longer flagged `is_practice`; `cli validate` warns when `materials.worked_examples` is set but `flow.worked_example` is false. PR #44 (#33, B8) merged.
- Branches open: `chore/example-cleanups`
- Pull requests open: PR #46 (B12, closes #45), awaiting re-review after requested PROGRESS fixes.
- Notes for the API (phase C): `make_state` takes `demo_chosen` and the API must pass `Assignment.demo_chosen` from `assign` (it is stored in the state and provenance). The Reviewer's note: `make_state` accepts `demo_chosen=True` in live mode; the API should refuse it (defence in depth). The API needs a request body size limit (the engine parses the whole `events` list before capping it). Pass `GIT_COMMIT` / `RENDER_GIT_COMMIT` to `provenance(state, git_commit)`; the client sends `events` (`[{kind, at}]` with timezone, ISO strings accepted) with practice and item submits and `honeypot` (a hidden field) with item submits. The honeypot and events are not in the retry-hash exemption: a retry must repeat them exactly. The `example` step is submitted with an empty payload `{}` like `aid`; the UI for it is phase C.
- Note for phase C: `make_state` re-validates and re-reads the material files on every session start; cache the loaded materials if that is slow. Quality thresholds are unvalidated guesses: revisit after a pilot.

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
| #24 | B7: Quality flags (lenient demo / strict live profiles), exclusions, provenance (merged, PR #43) | B6 |
| #33 | B8: Worked examples (`worked_example: true` in `strategy_demo.yaml`; merged, PR #44) | #19, #20, #23 |
| #37 | B9: Server-side comprehension check, questions in config (merged, PR #39) | B6 |
| #38 | B10: Generic aids: configurable `aid_display`, one `aid_text` + `aid_label`, optional `generation` / `score`, `author_type` (merged, PR #40) | B9 |
| #41 | B11: Comprehension feedback: `show_wrong_questions` switch (default hidden); demo configs with 4 options and 2 attempts (merged, PR #42) | B9, B10 |
| #45 | B12: Worked-example clean-ups (method-neutral solutions, exact answer check; in review) | #33 |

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
1. Reviewer reviews the #45 pull request; Architect merges after APPROVE and green CI.
2. Phase B checkpoint met (PR #44 merged; both configs validate; tests pass). The Architect writes `private/explainers/phase-B.md` and plans phase C.
3. Billy replaces the `TODO(Billy)` comprehension wording and `aid_label` in both demo configs.
4. Billy reads the rewritten `private/explainers/phase-A.md`.

## Blockers and open questions for Billy
- The comprehension questions in both demo configs are `TODO(Billy): text` placeholders (the answers are placeholders too): Billy writes the wording and sets the real answers.
- The `aid_label` in both demo configs is a `TODO(Billy): text` placeholder (in the demos it means "Strategy" / "Hint").
- Starlette's TestClient warns that it prefers `httpx2` over `httpx`; accepted for now; switching needs Billy's approval as a new dev dependency.
- Billy's private notes are in `~/Projects/private-notes/` (`STYLE.md`, `strategy_and_question_examples.md`, `ui-references/`). Background only: nothing is copied, quoted or closely paraphrased into the repo, issues or pull requests; the Reviewer's local overlap check runs against everything in that folder.

## Decisions since last update
(Also recorded in `docs/architecture.md` under "Decisions".)
- Comprehension feedback (Billy, 2026-12-06, option 3: decided): with as many attempts as options, a guesser passes by elimination when wrong question ids are shown. Fix (issue #41): a `show_wrong_questions` config switch defaulting to hidden, and demo configs with 4 options and 2 attempts.
- strategy_demo practises one puzzle of each type, `practice_items: 3` (Billy, 2026-12-06).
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
| B | 12 / 13 | no | #18 to #24, #28, #33, #37, #38 and #41 merged (checkpoint met); #45 (clean-ups) in review |
