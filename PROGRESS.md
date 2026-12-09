# PROGRESS

Updated at the end of every session. A fresh session reads this after `AGENTS.md`.

## Current phase
**C. Participant API and screens** (see `private/design.md` section 14). Phases A and B are complete (2026-12-06).

Merged in phase C:
- Engine and API: participant API (#48), aid source (#57), instructions from the config (#67), attention item (#76), drafted text (#68), demo and live mode (#25), studies' own step text (#83), studies list and About routes (#87), scripted bots and the demo dataset (#93), demo data deleted after 24 hours (#54), embeddable mode with completion codes (#90).
- Analysis: simulation and planned analysis (#91), power curve and secondary model (#92), demo sample sizes from the power analysis (#104).
- Web: app shell (#86), participant screens (#88, also closing #26), studies list page (#58), explain mode (#89) with design decisions (#107), study dashboard Design and Results with a guided tour (#94).

Next, in order (as in "Next steps" below): #70 (language models as participants, in progress), #72 (production Docker), the remaining docs pages (#66, #62, #63, #64, #71), follow-ups on #96, then #75 (release as a template).

**Docs track:** a Docusaurus docs site in `docs-site/` on GitHub Pages replaces the planned landing page, and the app opens on the list of studies (see `docs/architecture.md`, "A documentation site instead of a landing page"). The site is live with draft pages; the app track has priority.

### Live deployment (Render, Frankfurt)
- Web: https://ams-web-rqvg.onrender.com (shows "API: ok (commit <sha>)")
- API: https://ams-api-9zqg.onrender.com (`/health` returns the deployed commit; `/health/db` returns ok against managed Postgres 16)
- Services: `ams-api` (`0.5c-512mb`), `ams-db` (`0.1c-256mb`, 1 GB), `ams-web` (static, free); about $13.30/month. Auto-deploys from `main` after the `python` and `web` checks pass.
- `CORS_ORIGINS` on `ams-api` and `VITE_API_URL` on `ams-web` are set by hand in the Render dashboard (see `docs/deploy.md`).

## Last session
- Date / role / who: 2026-12-09 / Engineer / Claude (Sonnet 5.5), subagent (#144, branch `docs/rename-studyrig`)
- Done: followed the repo rename to `studyrig` in links, docs `baseUrl`, pyproject and uv.lock; removed agent-draft notes and `draft_by_agent`; announcement bar; AI-assistance sentence in README and Overview; Overview and docs home refreshed (language models are built). Also reworded `docs/data_governance.md` and the docs footer. Not done: Billy must check that Pages is enabled at the new address and that Render and the old docs links are updated.
- Next: as below.

### Earlier session (#75 preparation)
- Date / role / who: 2026-12-08 / Engineer / Claude (Sonnet 5.5), subagent of the Architect (#75, preparation only)
- Done (branch `docs/release-prep`): README "For maintainers" (files stay where they are), docs quick start "Get your own copy" (template button, release, `main` is the development version until v0.1.0), self-hosting "Updating a copy to a newer release" with rollback (Docker and Render), `docs/releasing.md`, CHANGELOG line. The v0.1.0 release notes draft is in the PR body.
- Not done (Billy, after review): tag v0.1.0 and `gh release create`, turn on "Template repository", remove the "until v0.1.0" sentences, close #75.
- Next: #75 stays open until the tag; remaining docs pages and #96 items.

### Earlier session (#96 web and docs items)
- Date / role / who: 2026-12-08 / Engineer / Claude (Sonnet 5.5), subagent of the Architect (#96, web and docs items)
- Done (branch `fix/web-docs-followups`): Playwright 1.65.2 (CI runner is Ubuntu 26.04; the iframe e2e test needs `--disable-features=LocalNetworkAccessChecks`); bare live root page; focus ring room on the app name; style-guide submit hint and failure line; stacked aid-arm comparison table on phones; Power intro tidied; e2e seed base per CI run (`GITHUB_RUN_NUMBER`) printed, attention record asserted absent before the first puzzle is answered; docs items (architecture, WORKFLOW Branches, agent skill, overview, participant view, quick start, limitations). Already done on main: the arms CI/Holm column note.
- Not done: a by-type table at 390px still scrolls sideways; the API-level practice-row test (tests/).
- Next: #96 stays open for the remaining items.

### Earlier session (#139 and #96 backend)
- Date / role / who: 2026-12-08 / Engineer / Claude (Sonnet 5.5), subagent of the Architect (#139, #96)
- Done (branch `fix/backend-followups`): #139 and the #96 backend items (see CHANGELOG and the PR): arms records per arm, `/api/studies` cached libraries, setting names in startup errors, stable 409 code (small web change), live agent start limit, run lock over analysis and 503 refunds, Setup answer cached, live researcher reads exempt, one withheld constant, power 409 for a stale curve, redirect port 0, completion-codes refusal, demo-dataset refusal, `cli power` flags and help, quieter TestClient import, Caddy method and path in the error line, Postgres service in CI, docs deploy retry, models docstring, recovery and model_fields test fixes.
- Not done: see the PR list of skipped items.
- Next: review of this PR; the remaining docs pages, then #75.


### Earlier session (#64)
- Date / role / who: 2026-12-08 / Engineer / Claude (Sonnet 5.5), subagent of the Architect (#64)
- Done (branch `docs/quickstart-limitations`): README rewritten for what is on main with a Quickstart tested from fresh clones (Docker app, uv CLI path); docs pages Quick start (by role) and Limitations. Self-hosting for #64 was delivered by #135 (merged). Review fixes: docs links under `/docs/`, quick start notes, small bugs (web docs links, `cli simulate` output folder, ignored output files).
- Not done: nothing known; the pages stay drafts until Billy revises them.
- Next: #64 closes on merge; the remaining docs pages, then #75.

### Earlier session (#62 and #63)
- Date / role / who: 2026-12-08 / Engineer / Claude (Sonnet 5.5), subagent of the Architect (#62, #63)
- Done (branch `docs/embedding-simulation`): docs pages `embedding.md` and `simulation.md`. `cli simulation-example [--check]` (`analysis/simulation_page.py`) runs the shown `simulate` and `analyze` commands and writes their output, the stored power rows and the figure data (`ci_example.json`) into the page; `--check` runs in the `python` CI job; `CiDiagram.js` draws the figure (light and dark checked, 1440px and 390px, no sideways scroll). Tests `tests/test_simulation_example.py`. Claims listed in the PR.
- Not done: no tested oTree or Qualtrics setup (platform syntax is linked, not written); the arms example is shown but not drawn; the live-mode list is from code reading, not a live run; pages keep `draft_by_agent`; no learning note (docs only).
- Review round 1: pooled arms rows left out (#139), the arms decision flip explained, interval sentences computed (generator fails if false), oTree links on otree.org, coverage wording, power interval, caption counts.
- Next: the remaining docs pages (#64, #71), then #72.

### Earlier session (#71 and #137)
- Date / role / who: 2026-12-08 / Engineer / Claude (Sonnet 5.5), subagent of the Architect (#71, #137)
- Done (branch `docs/walkthroughs`): (A) #137: `DataPage.jsx` renders the tour box whatever the read's state; `useStudyFetch` also returns the HTTP status of a failed read; a 429 has its own message (`dataRateLimited`); e2e with the Data route answering 429 and 500. (B) #71: the pages `study-dashboard.md` and `participant-view.md` (a screenshot per section and per screen, `?tour=N` links, stored fields per step, explain mode, phone shots, what is simulated); screenshots by `web/scripts/docs-shots.mjs` (JPEG into `docs-site/static/img/walkthroughs/`). Claims listed in the PR; learning note E6.
- Not done: the arms demo is not on the public demo, so it has only Design and Data screenshots and no tour link; tall pages are cut at 1500 px; the pages link to others that are still stubs.
- Next: the remaining docs pages (#62, #63, #64), then #72 and #75.

### Earlier session (#72)
- Date / role / who: 2026-12-08 / Engineer / Claude (Sonnet 5.5), subagent of the Architect (#72)
- Done (branch `feat/production-docker`): `docker-compose.prod.yml` (Caddy web, API, Postgres 16, one-shot `preflight`), `web/Dockerfile`, `web/Caddyfile`, `.env.production.example`, `api/production_check.py` with tests, `scripts/smoke_prod_compose.sh` and the `compose-prod` CI job, the "Self-hosting with Docker" section of `docs/deploy.md` (backups, updating, trusted-proxy settings for Caddy, nginx, Traefik, Render), the self-hosting docs page, a decision in `docs/architecture.md`. Tested end to end on local Docker (see the PR).
- Not done: TLS (Caddy certificates) not tested, it needs a real domain; the nginx and Traefik settings come from their documentation, not a test with those proxies; no off-machine backup automation.
- Next: the remaining docs pages (#66, ...), then #75.

### Earlier session (#70)
- Date / role / who: 2026-12-08 / Engineer / Claude (Sonnet 5.5), subagent of the Architect (#70)
- Done (branch `feat/llm-participants`): language models as participants, everything except the real recorded run. Runner `agents/llm_participant.py` and `cli llm-run` (`--provider anthropic|openai_compatible`, `--model`, `--base-url`, `--api-key-env`, `--context session|item`, caps, `--dry-run`, `--record`), provider clients over httpx in `agents/llm_providers/` (no SDK, lockfile unchanged), prompts built from the public state (`agents/llm_prompts.py`, with a test against the web step components), agent starts may be `llm_agent` with `agent_info` provenance (migration 0010; `sessions.csv` `agent_info`, `provenance.json` `language_model_settings`), record files and `cli llm-import`, `cli llm-compare` (`analysis/compare.py`), a FAKE-model fixture `tests/fixtures/llm_run_fake.json`, tests with fake transports only, docs page `docs-site/docs/llm-participants.md`, decision in `docs/architecture.md`, learning note D5.
- Review fixes (#133): hard token cap, retries with backoff and a clean finish after errors, key scrubbing before cutting and in replies, temperature only when given, comprehension retry shown as on screen with a two-way field test, `llm-compare` shows started/counted/screened-out/stopped per group (tests), an unreadable answer stops only that session, plain http refused off this machine, agent skill gains an optional `llm-run --dry-run` step.
- Not done: the real recorded run (needs Billy's OK, a key and a small spend; procedure in the docs page, "Recording a real run"); no dashboard page for the comparison (CLI only); no browser-operating agent mode. No real model call was ever made.
- Next: Billy's OK for the real run, then add it to the demo; #72, the other docs pages, follow-ups on #96.


### Earlier session (#130)
- Date / role / who: 2026-12-08 / Engineer / Claude (Sonnet 5.5), subagent of the Architect (#130)
- Done (branch `fix/tour-deep-links`): `?tour=N` opens at step N from any section, fresh browser and reload (root cause: the first-visit rule in `DashboardLayout.jsx` fired when the tour moved to Results; a `?tour` link now marks the tour as seen). the fix no longer depends on storage (`tour.step === null` guard) and every storage access is safe (`web/src/storage.js`; a blocked `window.sessionStorage` used to blank the app). Results lead corrected (simulated participants only; collected sessions are in Data). e2e loops over all 11 steps in fresh contexts from all six sections, also with throwing storage; learning note E5.
- Not done: nothing known.
- Next: #71 walkthrough links can use `?tour=N`.

### Earlier session (#66)
- Date / role / who: 2026-12-08 / Engineer / Claude (Sonnet 5.5), subagent of the Architect (#66)
- Done (branch `docs/agent-guide`): the agent guide. Skill file `.agents/skills/study-setup/SKILL.md`; `AGENTS.md` points to it; docs page `coding-agent.md`; the skill is published as the generated page `study-setup-skill` (`docs-site/scripts/sync-skill.mjs`, hooked as `prebuild` and `prestart`, output git-ignored) with a check in the `docs` CI job. Tested by following the skill on `arms_demo` to make a between study with three fake aid arms (in a temp folder, not committed): validate, power and simulate/analyze all ran; one wrong step in the skill found and fixed (between needs `condition_assignment: balanced`). Claims listed in the PR.
- Not done: the skill does not mention `cli llm-run` (PR #133 had not merged); the generated page shows the file as a code block, not rendered; one test only; the docs page and skill keep `draft_by_agent` for Billy to edit; no learning note (docs only).
- Next: the remaining docs pages (#62, #63, #64, #71), then #72.

### Earlier session (#61)
- Date / role / who: 2026-12-08 / Engineer / Claude (Sonnet 5.5), subagent of the Architect (#61)
- Done (branch `docs/setup-designs`): the researcher guide pages `study-config.md` and `designs.md` (claims listed in the PR), `cli design-tables [--check]` (`engine/design_tables.py`) generating the balance tables of the three demo configs into the designs page between marker comments, `--check` in the `python` CI job, `tests/test_design_tables.py` (page current, CLI check, figure data against `build_cells`, anchors, what changes the config hash), the counterbalancing SVG (`docs-site/src/components/CounterbalanceDiagram.js`, colours in `custom.css`), a phone minimum column width for tables. Checked at 1440px and 390px in a local build, no sideways page scroll; the diagram looked at in light and dark.
- Not done: the docs site has no dark palette (switch disabled), so the diagram's dark colours were checked only by setting `data-theme`; the study-config page has no screenshot of the dashboard Design section; the hash claims are tested on `strategy_demo` only. Pages keep `draft_by_agent: true`.
- Next: the remaining docs pages (#66, ...), then #72.

### Earlier session (#55)
- Date / role / who: 2026-12-08 / Engineer / Claude (Sonnet 5.5), subagent of the Architect (#55)
- Done (branch `feat/api-robustness`): the three follow-ups. (1) `engine/study_materials.py`: materials read and parsed once at startup (keyed by file hash) and passed to `make_state` / `validate_loaded_study`; identical states with and without it (tests); about 0.3 MiB, a start 0.3 ms instead of 29 ms. (2) `study_key` stored on the session (migration 0009, nullable), exported and in the data dictionary; not a secret (decision in `docs/architecture.md`). (3) `api/startup.py` waits for the database (up to `DB_WAIT_SECONDS`, 60), used by `create_app` and by `python -m api.prestart` (the container command, then alembic); the demo dataset loader retries; the `docker` CI job starts the API before its database. Tests `tests/test_study_materials.py`, `tests/test_startup.py`, `tests/test_embed.py`; docs `docs/deploy.md`; learning note C20.
- Not done: no multi-instance cache (out of scope); a materials file edited while the API runs is read at the next restart; nothing was sent to the live deployment.
- Next: #72, #70, the docs pages.

### Earlier session (#127)
- Date / role / who: 2026-12-08 / Engineer / Claude (Sonnet 5.5), subagent of the Architect (#118)
- Done (branch `feat/arms-dashboard`): aid arms in the dashboard, export and explain mode. Studies list, Setup, Design and Data show arms with sources, labels and the planned comparisons; Design shows arm per block and arm balance; Results simulates a true effect per aid arm and shows each comparison with the unadjusted CI, the Holm-adjusted p and the decision (`analysis.arms.accuracy_by_arm` is new; the pooled "aided" view is removed); Data shows accuracy per arm and type; `sessions.csv` has `arm` and `arm_by_task`, `analysis_plan.md` has the arms section; explain mode describes arms and no longer returns `aid_source` for arm studies (the leak). Tests: `tests/test_arms_dashboard.py`, engine and web unit, e2e (`dashboard.spec.js`, `session.spec.js`). Decision in `docs/architecture.md`; learning note E4.
- Not done: the planned comparisons are not computed on stored sessions in Data (only listed); `render.yaml` still does not list `arms_demo`; the docs-site has no dashboard walkthrough page; the secondary logistic model still pools arms (CLI only).
- Next: #55, #72, the docs pages, follow-ups on #96.

### Earlier session (#65)
- Date / role / who: 2026-12-08 / Engineer / Claude (Sonnet 5.5), subagent of the Architect (#65)
- Done (branch `docs/home-overview`): docs home page (`docs-site/src/pages/index.js`: description, note that language-model participants are planned, five cards with the demo card opening `strategy_demo`'s dashboard at `?tour=1`) and `docs-site/docs/overview.md` (the thirteen questions, each checked against the code; claims listed in the PR); CHANGELOG. Checked at 1440px and 390px in a local build, no sideways scroll. Docs only: no learning note.
- Not done: pages linked from the Overview that are still stubs say nothing more than their titles; `arms_demo` is not on the public demo (`render.yaml`), and the Overview says so; no prices are quoted, the Overview points to `docs/deploy.md`.
- Next: the remaining docs pages (#61, #66, ...).

### Earlier session (#60)
- Date / role / who: 2026-12-08 / Engineer / Claude (Sonnet 5.5), subagent of the Architect (#60)
- Done (branch `docs/config-reference`): the generated config reference (review round 1: arms rules corrected, live notes for the strict quality profile, session cap, API refusal and secrets, a behavioural test per note and rule, narrower tables). `engine/config_reference.py` renders `docs-site/docs/config-reference.md` (the existing stub and sidebar entry; links unchanged) from the Pydantic models and JSON Schema; `cli config-reference [--check]`; `--check` runs in the `python` CI job; tests in `tests/test_config_reference.py` (page current, every schema field documented, anchors, MDX escaping, live notes name real fields and match the launch guard); docs-site build passes and the page scrolls sideways at 390px; CHANGELOG; learning note F1. The live-mode notes and the "rules across fields" list are written by hand in the generator (the models cannot say them); a test checks the fields they name exist.
- Not done: the page keeps `draft_by_agent: true`; the intro is short prose by the agent for Billy to edit (add to #69 if wanted).
- Next: the remaining docs pages (#61, #65, #66, ...).

### Earlier session (#123)
- Date / role / who: 2026-12-07 / Engineer / Claude (Sonnet 5.5), subagent of the Architect (#123)
- Done (branch `feat/demo-dataset-on-start`): the shared demo dataset is loaded when the API starts (`api/demo_dataset.py`: background thread, same generator and seed as `cli demo-dataset` built into a temporary SQLite file and copied in; marker table `shared_dataset_loads`, migration 0008, claimed in the loading transaction so restarts and concurrent processes load it once; demo studies only; `LOAD_DEMO_DATASET` setting). A demo's cap no longer counts the dataset. Image copies `agents/`, `httpx` is a runtime dependency. Measured on Postgres 16 in Docker (512 MB, 0.5 CPU): about 25 s, about 170 MB peak (process), health answering throughout. a changed demo config replaces the old dataset; `docker` CI job waits for the load and checks the Data route (also design and data curls, early exit). Tests `tests/test_demo_dataset_load.py` (a Postgres concurrency test runs with `TEST_POSTGRES_URL`). Docs: `docs/deploy.md`, `docs/data_governance.md`, decision in `docs/architecture.md`, CHANGELOG, learning note C19.
- Not done: nothing was sent to the live deployment; check the Data page on Render after the deploy (Architect, with Billy's OK). Loads are not retried within a run (the next start retries).
- Next: #55, #72, the Power section.

### Earlier session (#115)
- Date / role / who: 2026-12-07 / Engineer / Claude (Sonnet 5.5), subagent of the Architect (#115)
- Done (branch `feat/dashboard-power`): the dashboard Power section. `GET /api/studies/{id}/power` (stored curve with Wilson intervals, planned n, assumptions read back from the config's `Reproduce:` command, per-comparison series and the smallest declared contrast for arm studies); `POST` for a small bounded check (4 values of n, 20 to 160, 12 runs per n, one at a time, `POWER_RUNS_PER_HOUR`); `analysis/power_plan.py`, `api/routes_power.py`, `PowerPage.jsx`, tour step 10 of 11; tests (`tests/test_api_power.py`, web unit, `dashboard.spec.js`); `docker` CI job calls the Power route. Measured at 0.5 CPU / 512 MB: largest check 11.4 s (within) and 12.8 s (arms), peak 151 MiB. Decision in `docs/architecture.md`; learning note E3.
- Not done: the on-demand check always uses the demos' fixed assumptions (no baseline, person SD or problem-share fields); the stored curve and the config's comment are trusted to match each other (nothing re-computes them); the docs-site has no Power page.
- Next: #55, #72, the docs pages, follow-ups on #96.
- Review round 1 (Reviewer, #125): params files beside the stored curves and a CI test that they match the configs' `Reproduce:` commands; the rough check no longer reads like a sample size; "or fewer" when the first n reaches the target; seeds 1 to 4 shown for `arms_demo`.

### Earlier session (#117)
- Date / role / who: 2026-12-07 / Engineer / Claude (Sonnet 5.5), subagent of the Architect (#117)
- Done (branch `feat/aid-arms`): aid arms in one PR (engine, records, analysis, recovery, power, demo); see `docs/architecture.md` "aid arms".
- Not done: the dashboard, export and explain mode did not describe arms (companion issue); the secondary logistic model pools arms; `render.yaml` does not list `arms_demo`.

### Earlier session (#53, #121)
- Date / role / who: 2026-12-07 / Engineer / Claude (Sonnet 5.5), subagent of the Architect (#53)
- Done (branch `feat/client-ip-allowlist`): `api/clientip.py` (one helper for every per-address limit; `CLIENT_IP_MODE` `direct` default, `forwarded_rightmost` + `TRUSTED_PROXIES`, `header` + `CLIENT_IP_HEADER`; Render uses `CF-Connecting-IP` from `render.yaml`; never the left-most `X-Forwarded-For`; fallback to the socket peer; IPv6 by /64; uvicorn `--no-proxy-headers`, `FORWARDED_ALLOW_IPS` removed); allowlist enforced on the participant start (403, neutral message), inline or `participants.allowlist_file` (`engine/allowlist.py`, read at startup, checked by `cli validate`), kept out of the export; tests (`tests/test_client_ip.py`); `docs/deploy.md` (Render's documentation with URLs, the manual live check), `docs/data_governance.md`, decision in `docs/architecture.md`, CHANGELOG, learning note C18. Review round 1: header mode falls back to the right-most `X-Forwarded-For` entry then the peer (one address-free warning); the allowlist is not stored (marker plus `allowlist_sha256` in `studies.config` and in session state, hash in `provenance.json`; no migration); absolute `allowlist_file` paths and the Render secret-file steps (the Docker user joins group 1000); the live check reordered (second network first, `forwarded_rightmost` as the remedy, narrowed cleanup SQL).
- Not done: the live check on Render (nothing was sent to the live API; the procedure is in `docs/deploy.md`, for the Architect to run with Billy's OK; result to be recorded there). The "validation refuses a live config with an allowlist" refusal named in the issue did not exist, so nothing was removed. Render's official reference pages say nothing on client-IP headers; the facts come from Render's own articles.
- Next: run the live check, then #55, #72 (docker-compose keeps the `direct` default), the Power section.

### Earlier session (#112)
- Date / role / who: 2026-12-07 / Engineer / Claude (Sonnet 5.5), subagent of the Architect (#112)
- Done (branch `fix/flaky-explain-e2e`): the explain-mode e2e flake. Cause: the test asserted that an answered attention item was named under the earlier-step label, but that label shows only when another puzzle follows the attention item, and its place is random (already removed on main by #111, which was the one CI failure of this test). Now the test reads the explain route's records (`step: "attention"`) so placement does not matter; it waits for the panel heading rather than "Loading…"; `expect` timeout 15 s (headroom on slow runners); the test API runs from `web/e2e/seeded_app.py` with repeatable session seeds (`E2E_SEED_BASE` to try others); the studies test picks its row by name, not position. No app change.
- Not done: nothing from the issue.
- Next: #58 follow-ups, #90.

### Earlier session (#114)
- Date / role / who: 2026-12-07 / Engineer / Claude (Sonnet 5.5), subagent of the Architect (#114)
- Done (branch `feat/dashboard-sections`): dashboard Setup, Data and Export (`api/routes_dashboard.py` routes `/setup`, `/data`, `/export`; `api/export.py` builds the zip with a data dictionary generated from model field descriptions; `info` descriptions on the `sessions` columns), pages `SetupPage`, `DataPage`, `ExportPage`, tour of 10 steps, `/studies/:id` redirects to `/setup`, tests (`tests/test_dashboard_sections.py`, unit, `web/e2e/dashboard.spec.js`), docs page `export.md`, decision in `docs/architecture.md`.
- Not done: Power (split off into its own follow-up issue; the section is still one sentence); the docs-site data dictionary page is still a stub (the dictionary is in the bundle); no `cli export` command.
- Next: Power section, then #53, #55, #72.

### Earlier session (#107)
- Date / role / who: 2026-12-07 / Engineer / Claude (Sonnet 5.5), subagent of the Architect (#107)
- Done (branch `feat/explain-decisions`): explain route returns `decisions` and `decisions_by_kind` from `engine/step_text.explain_decisions` (config-driven: design type and counterbalancing, server scoring, practice not scored, comprehension attempt limit, scratch pad only when recorded, attention item without naming it, aid label and display, exclusions fixed in advance); the panel shows them under "Design decisions behind it" (practice-feedback screen uses the practice list). Tests: engine, API, web unit, e2e. Learning note C17. Strings listed on #69.
- Not done: nothing from the issue.
- Next: #58 follow-ups, #90.

### Earlier session (#90)
- Date / role / who: 2026-12-07 / Engineer / Claude (Sonnet 5.5), subagent of the Architect (#90)
- Done (branch `feat/embeddable-mode`): ids from the link under the config's parameter names (`GET /api/studies/{id}/entry`); a `completion` object on the session responses once complete (`api/completion.py`: HMAC code, redirect URL with `code=`); redirect URLs validated in the config (`check_redirect_url`: https or localhost http, no credentials or fragment); `CompletionPanel` (code, copy button, redirect after 5 s, a link when framed); missing id: plain message on a live copy, box kept on a demo copy; `render.yaml` `frame-ancestors 'self'` for `ams-web`; `docs/deploy.md` "Embedding a study" (iframe snippet, CORS, Prolific-style link); `web/dev/embed-test.html` (not built); e2e `embed.spec.js` (second API and site on the main ports plus one for the redirect fixture `web/e2e/fixtures/redirect_demo.yaml`; the main ports plus one; `E2E_API_PORT` and `E2E_WEB_PORT` move them); `web/scripts/embed-shots.mjs`; tests in `tests/test_embed.py`; schema regenerated; decision in `docs/architecture.md`; CHANGELOG; learning note C16. The link's id parameter is now `participant_id` (was `participant`). Review round 1: `cli completion-codes`, `participants.completion.study_code`, `COMPLETION_SECRET` (required in live mode), stricter redirect validator (ASCII hosts, port range), the browser check refuses fragments, test for screened-out sessions.
- Not done: `study_key` is still not stored (#55); `docs-site/docs/prolific.md` is still a stub (docs track); no live-mode e2e of a real live study (the launch guard refuses fake materials, so the missing-id test stubs `/api/about`).
- Next: the researcher dashboard.

### Earlier session (#54)
- Date / role / who: 2026-12-07 / Engineer / Claude (Sonnet 5.5), subagent of the Architect (#54)
- Done (branch `feat/demo-data-cleanup`): `api/cleanup.py` deletes `human_demo` sessions older than 24 hours (with responses and events) in demo-mode studies, at startup and every 15 minutes (lifespan task); never live data or the shared dataset (migration `0006` `sessions.shared_dataset`, set by `cli demo-dataset`); `cli cleanup-demo [--dry-run]`; `assign` no longer compares the counter with the cap in demo mode, so the demo cap frees up (counter not reset, balance approximate after deletion); demo consent, debrief and the about data-policy mention deletion; `docs/data_governance.md`, `docs/deploy.md`, `.env.example`, CHANGELOG, decision in `docs/architecture.md`; `tests/test_demo_cleanup.py`. Learning note C15. Strings listed on #69.
- Not done: the docs-site page `data-governance.md` is still its stub (docs track); no live-data deletion route or dashboard.
- Next: #58 follow-ups, #89, #90.

### Earlier session (#94)
- Date / role / who: 2026-12-07 / Engineer / Claude (Sonnet 5.5), subagent of the Architect (#94)
- Done (branch `feat/study-dashboard`): study dashboard with Design and Results and a guided tour (`web/src/dashboard/`), API routes `api/routes_dashboard.py` (design, bounded simulation and planned analysis), `accuracy_by_condition` in `analysis/analyze.py`, `plotly.js-basic-dist-min` 4.3.1, tests (`tests/test_api_dashboard.py`, `web/src/dashboard/dashboard.test.js`, `web/e2e/dashboard.spec.js`), `web/scripts/dashboard-shots.mjs`, decision in `docs/architecture.md`. The e2e ports can be set with `E2E_API_PORT` and `E2E_WEB_PORT`. Learning note E1.
- Not done: Setup, Data, Power and Export (one sentence each); real sessions in the results; docs walkthrough page.
- Next: Data section, then Power and Export.

### Earlier session (#89)
- Date / role / who: 2026-12-07 / Engineer / Claude (Sonnet 5.5), subagent of the Architect (#89)
- Done (branch `feat/explain-mode`, PR #106, review changes included): `ExplainPanel` and `web/src/session/explain.js`. The switch shows only for a demo with `explain_mode`; the route is fetched only while it is on. The panel describes the screen shown (including the local practice-feedback screen), says per step kind that nothing is recorded until the step is submitted, shows an earlier puzzle or practice record only under "Last recorded answer (an earlier step)", names browser events only when `log_events` is non-empty, sits after the content in tab order (above it on phones) and closes its record box on each new step. Unit and e2e tests; screenshots of consent and puzzle steps at 1440px and 390px in the session scratchpad.
- Not done at the time: the mockup's "Design decisions behind it" list (done in #107).
- Next: the researcher dashboard.

### Earlier session (#93)
- Date / role / who: 2026-12-07 / Engineer / Claude (Sonnet 5.5), subagent of the Architect (#93)
- Done (branch `feat/scripted-bots`): agent routes (`api/routes_agent.py`) with `AGENT_TOKEN` (header `X-Agent-Token`, same handling as `RESEARCHER_TOKEN`), sessions stored as `bot`, start and advance shared with the participant routes; `agents/scripted_bots.py` (attentive, inattentive, too fast, quitter, undeclared) and `agents/harness.py` (private app on SQLite, virtual clock, batch, flag report, demo dataset); `cli bots` and `cli demo-dataset`; `tests/test_scripted_bots.py` (the CI check, part of the `python` job); migration `0005` (participant type `simulated`); the app takes an optional clock; decision in `docs/architecture.md`; docs in `docs/deploy.md`; `.env.example`; CHANGELOG. Learning note D3. Strings listed on #69.
- Not done: LLM agents (#70); loading the dataset file into the demo deployment (how the demo copy opens it is for the demo deployment issue); `render.yaml` does not declare `AGENT_TOKEN` (agent routes stay closed on Render until set).
- Next: #58, #89, #90.

### Earlier session (#58 and #92)
- Studies list (#58, branch `feat/studies-page`, Engineer, Claude Sonnet 5.5): the start page now shows the table from `GET /api/studies` plus docs links and "About this copy" from `GET /api/about`; live copies show one neutral sentence and a researcher token prompt (token in memory only, sent as `X-Researcher-Token`). Unit tests (`studiesView`, API client) and `web/e2e/studies.spec.js`. Learning note C12. Earlier session below.

### Earlier session (#92)
- Date / role / who: 2026-12-07 / Engineer / Claude (Sonnet 5.5), subagent of the Architect (#92)
- Done (branch `feat/power-secondary`): `analysis/power.py` (simulation-based power over a grid of n, detection = 95% bootstrap CI excludes 0 in the effect's direction, smallest n for 80%, seeded), `analysis/secondary.py` (clustered logistic regression, odds ratios per participant type, notes instead of crashes), `cli power` and `cli analyze --secondary`, `tests/test_power_secondary.py`, decision in `docs/architecture.md`, `statsmodels` and `scipy` added with `uv add`. Learning note D2 in `private/LEARNING_NOTES.md`. strategy_demo at +10 pp (300 runs, 300 resamples, defaults otherwise): about 140 participants for 80% power (76% at 120).
- Not done: response-time analysis; a mixed-effects model; power for bad-participant mixes beyond the `--inattentive` and similar options (they exist, not tested at length).
- Next: the researcher dashboard.

### Earlier session (#88, participant screens)
- Date / role / who: 2026-12-07 / Engineer / Claude (Sonnet 5.5), subagent of the Architect (#88, closes #26)
- Done (branch `feat/participant-screens`): all participant screens in `web/src/screens/` (one per step kind, chosen by `state.kind`), plain-text rendering (`web/src/plainText.js`, a test forbids setting HTML from strings), submit states with a frozen-payload retry and 409 reload, browser events and honeypot as configured (`web/src/session/`), practice feedback page, resume after reload, phone layout (strategy box closed on phones). `PublicState` gained `log_events` and `honeypot_field` on practice and item steps. `npm run e2e` (Playwright, uvicorn on SQLite, both demo configs, 10 tests, about 20 s) and a CI job `e2e` (not required). Screenshot script `web/scripts/participant-shots.mjs`. All new strings are in `web/src/strings.js` and listed on #69. Learning note C11.
- Not done: explain mode and embedding (own issues); the completion code or redirect is not shown (the API has no field for it yet); the studies table.
- Next: #58, #89, #90.

### Earlier session (#91)
- Date / role / who: 2026-12-07 / Engineer / Claude (Sonnet 5.5), subagent of the Architect (#91)
- Done (branch `feat/simulate-analyze`): `analysis/simulate.py` (seeded simulated participants through `make_state` and `advance`, five behaviour profiles, labelled `simulated`), `analysis/analyze.py` (table from sessions, primary within and between analyses with bootstrap CIs, with and without exclusions, split by participant type), `cli simulate` and `cli analyze`, `tests/test_simulate_analyze.py` (including parameter recovery: CI covers the true 10 pp in 91 to 95% of seeded runs, test needs 85%), decision in `docs/architecture.md`, pandas and numpy added. Learning note D1 in `private/LEARNING_NOTES.md`.
- Not done: the secondary clustered logistic model, response-time analysis and the power curve (design section 9; not in #91); saving simulated sessions to the database.
- Next: the researcher dashboard, power curve.

### Earlier session (#86, web shell)
- Date / role / who: 2026-12-07 / Engineer / Claude (Sonnet 5.5), subagent of the Architect (#86)
- Done (branch `feat/web-shell`): React app shell in `web/`: routing (`/`, `/studies/:id/*`, `/s/:studyId`, 404), API client (`web/src/api.js`, token in memory and sessionStorage, `{detail}` messages, safe submit retry, 13 tests via `npm test`), style tokens and shared CSS, self-hosted Roboto and Roboto Mono with OFL licences in `web/public/fonts/`, app bar and participant header, `npm run screenshots`. New dependencies: `react-router` 8.5.3, `@playwright/test` 1.49.1 (dev).
- Not done / follow-ups: the studies list and `GET /api/about` now exist (#87); the studies table is a later screen. The shell asks `GET /api/about` (`{mode, version}`) and shows the neutral live page if that fails, so a demo copy shows the neutral page. `npm test` now runs in CI.
- Next: #58 (studies list page), then the other screens.

### Earlier session (#87, studies API)
- Date / role / who: 2026-12-07 / Engineer / Claude (Sonnet 5.5), subagent of the Architect (#87)
- Done (branch `feat/studies-api`): `api/routes_studies.py` with `GET /api/studies` and `GET /api/about`; `RESEARCHER_TOKEN` and `SOURCE_URL` settings; tests in `tests/test_api_studies.py`; `.env.example`, `docs/deploy.md`, decision in `docs/architecture.md`; CHANGELOG; learning note C10.
- Review fix: blank or whitespace-only token = unset, minimum 16 characters, `render.yaml` declares the secret (`sync: false`: fill it in the Render dashboard before the first live study), 401 has `WWW-Authenticate`. Strings listed on #69.
- Next: #58 (the studies list page) can call these routes.

### Earlier session (C8, step text)
- Date / role / who: 2026-12-07 / Engineer / Claude (Sonnet 5.5), subagent of the Architect (#83)
- Done (branch `feat/study-step-text`): `flow.step_text` (consent, comprehension, recall, feedback, final by name, complete, screened_out) in `engine/config.py`; `engine/step_text.py` returns an override unchanged; the launch guard in `engine/validate.py` refuses live with the default consent (if `flow.consent`) or debrief and the demo note in a live override; warnings for a live consent override that omits a recorded scratch pad and for a consent override with no consent step; `TODO(#83)` removed from `api/studies.py` (the guard already runs at startup); config hash omits an unset `step_text`, so demo hashes are unchanged; schema regenerated; tests; decision in `docs/architecture.md`; CHANGELOG; learning note C8.
- Not done: nothing from the issue. Live studies using the demo configs must now add `flow.step_text` (tests do this in tmp copies).
- Next: #53.

### Earlier session (C7, API modes)
- Date / role / who: 2026-12-07 / Engineer / Claude (Sonnet 5.5), subagent of the Architect (#25)
- Done (branch `feat/api-modes`): `GET /api/session/explain` (demo and `explain_mode` only; 403 in live; no answer keys), startup ERROR log lines for refused studies, `explain_purpose` in `engine/step_text.py`, tests for every criterion in both modes (live session walk uses a tmp copy of the demo files with `is_fake` flipped), decision in `docs/architecture.md`. The mode fields (`mode`, `is_demo`, `explain_mode`) were already in `PublicState`. Learning note C7 in `private/LEARNING_NOTES.md`.
- Not done: the criterion that a live study refuses to start on the default consent or debrief text waits for #83 (TODO in `api/studies.py`, note posted on #83).
- Next: #83 (study-supplied step text, then add the live refusal), #53.

### Earlier session (drafted text)
- Date / role / who: 2026-12-07 / Engineer / Claude (Sonnet 5.5), subagent of the Architect (#68)
- Done (branch `feat/drafted-text`): all `TODO(Billy)` placeholders replaced with drafts. Both demo configs have a researcher `title`, `public_description` and two comprehension questions with four options and answers (checked against the generated instructions by tests). New `engine/step_text.py` drafts the text of the consent, comprehension, recall, feedback, final-question, complete (debrief) and screened-out steps (no config override yet; only `flow.instructions_text` exists). README, `web/index.html` and `web/src/App.jsx` say StudyRig. Test: hints_demo questions and every text the unaided group sees contain no aid wording. `engine/validate.py`: word boundary in the letter rule, "the option labelled C" caught, `_names_option_by_letter_or_position`. Config hashes changed (see CHANGELOG); schema unchanged. Strings listed on #69.
- Next: #25 (API and UI respect demo and live mode). Real studies need their own ethics-approved consent text; there is no config field for it yet.

### Earlier session (C4, instructions)
- Date / role / who: 2026-12-07 / Engineer / Claude (Sonnet 5.5), subagent of the Architect (#67)
- Done (branch `feat/instructions-from-config`, PR #80): `engine/instructions.py` builds the instructions from the config; `participant_title` sent as `title`; both demo configs have a participant title and a real `aid_label`; schema regenerated.

### Earlier session (docs plan)
- Date / role / who: 2026-12-06 / Architect / Claude (Opus 5.5)
- Done: docs-site plan (PR #56, merged); with Billy, the internal-tool look and page structure (round 1b mockups, two agent reviews applied); positioning as a template for testing people or language models; decisions and plan in PR #73 (branch `docs/positioning-and-pages`); issues #57 to #72.
- Open: nothing from this session (PR #52, #73 and #74 are merged).

### Earlier session (C3, aid source)
- Date / role / who: 2026-12-06 / Engineer / Claude (Sonnet 5.5), subagent of the Architect (#57)
- Done (branch `feat/aid-source`): `Aid.source` (ai, human, generic, none; required), `source_run`, `author_type` removed with a clear refusal of old libraries; both libraries migrated; `Response.aid_source` (none when no aid shown; under `before_block` items count as aided by the block's aid) stored in `responses.aid_source` (migration `0004`); provenance has `aid_sources`; `public_state` never shows the source. Config schema unchanged.

### Earlier session (C2)
- Date / role / who: 2026-12-06 / Engineer / Claude (Sonnet 5.5), subagent of the Architect (C2, #48)
- Done (branch `feat/participant-api`): `api/routes_participant.py` (start, resume, advance), `api/studies.py` (loads `STUDY_CONFIGS` at startup, refuses to start on invalid configs), `api/ratelimit.py` (in-memory sliding window, per process), `api/middleware.py` (body size limit, 413), migration `0003` (`sessions.git_commit`), settings `STUDY_CONFIGS`, `STUDY_ROOT`, `MAX_BODY_BYTES`, Dockerfile now copies `engine`, `config`, `materials`, `aids`; docker-compose and render.yaml set `STUDY_CONFIGS`; tests in `tests/test_api_participant.py`; learning note C2 in `private/LEARNING_NOTES.md`; decision in `docs/architecture.md`. Checked in Docker on Postgres (start, resume, advance, 401). PR #51 (C1, #47) is merged.
- Branches open: `feat/participant-api`
- Pull requests open: the C2 pull request (closes #48).
- Notes for #25 / #26 / later: handlers commit explicitly (the `get_db` dependency only rolls back on error and closes). `study_key` is accepted and validated but not stored (no column yet). The config's `participants.allowlist` is not enforced yet. The start rate limit uses the client address from uvicorn (`--proxy-headers`, `FORWARDED_ALLOW_IPS`: `*` on Render, default 127.0.0.1 elsewhere); after the first deploy run the spoofed `X-Forwarded-For` check in `docs/deploy.md` (if the limit is bypassed, open the follow-up issue). Starts re-read the material files inside the counter transaction (see the phase C note below). `GET /api/session` and the others are not rate limited. Explain-mode data and demo-only UI are #25.

### Earlier session
- Date / role / who: 2026-12-06 / Engineer / Claude (Sonnet 5.5), subagent of the Architect (C1, #47)
- Done (branch `feat/db-models`): `api/models.py` (tables `studies`, `assignment_counters`, `sessions`, `responses`; JSON columns are JSONB on Postgres; timestamps timezone-aware), migration `0002` (checked up and down on SQLite and on Postgres 16), `api/repository.py` (plain functions, the caller owns the transaction: `create_study`, `allocate_counter`, `create_session`, `load_session_by_token`, `session_state`, `save_advanced_session`), tests in `tests/test_repository.py`. Also: dead `or ""` removed in `tests/test_state.py`; `CHANGELOG.md` notes the attention response has no task type. C0 (#49, PR #50) was merged before this session.
- Branches open: `feat/db-models`
- Pull requests open: the C1 pull request (closes #47).
- Notes for the API (C2): the repository never commits; open `with Session(engine) as db, db.begin():` and do allocate, `make_state`, `create_session` in one transaction. Catch `DuplicateParticipantError` (409-style message) and `StaleRevisionSaveError` (roll back, then 409; reload and treat as the retry case if the state now matches). To advance: load by token, `session_state(row)`, `advance(...)`; if the returned state is the same object (a retry) do not save, otherwise `save_advanced_session(db, row.id, new_state, expected_revision=old.revision)`. The one-session-per-participant rule is a partial unique index on (study_id, participant_id) for `human` and `human_demo` only, so bots and agents may repeat ids. `allocate_counter` returns 0 for the first session (the value `assign` expects). Participant ids are matched exactly (no trimming or case folding): the API should normalise them. `make_engine` turns on SQLite foreign keys and sets `hide_parameters=True` (error messages never contain the frozen state or answer keys). `seed` and `response_ms` are 64-bit.
  - For #48: keep the start transaction short (the counter row lock serialises starts for a study until commit). Caps count all sessions with the same `study_id` across config versions (Architect decision), while the assignment counter stays per config version (per study row). #48 adds a `git_commit` column to `sessions` in migration `0003`.
- Earlier notes for the API: `make_state` takes `demo_chosen` and the API must pass `Assignment.demo_chosen` from `assign` (it is stored in the state and provenance). The Reviewer's note: `make_state` accepts `demo_chosen=True` in live mode; the API should refuse it (defence in depth). The API needs a request body size limit (the engine parses the whole `events` list before capping it). Pass `GIT_COMMIT` / `RENDER_GIT_COMMIT` to `provenance(state, git_commit)`; the client sends `events` (`[{kind, at}]` with timezone, ISO strings accepted) with practice and item submits and `honeypot` (a hidden field) with item submits. The honeypot and events are not in the retry-hash exemption: a retry must repeat them exactly. The `example` step is submitted with an empty payload `{}` like `aid`; the UI for it is phase C.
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
| #45 | B12: Worked-example clean-ups (method-neutral solutions, exact answer check; merged, PR #46) | #33 |

**Live-mode safeguards are tested in:** #18 (explain mode forced off), #21 (fake materials refused), #22 (condition choice refused), #24 (strict bot-flag profile).

**Phase B checkpoint (met 2026-12-06, PR #32):** `uv run python -m cli validate` passes for both demo configs; all tests pass. Then the Architect writes `private/explainers/phase-B.md` for a total beginner.

## Phase A (complete)
Issues #2 to #8, all closed. See `private/explainers/phase-A.md`.

## Planned for phase C
Issues (label `phase-C`): #49 (C0, housekeeping), #47 (C1, database models and repository), #48 (C2, participant API), #25 (API and UI respect demo and live mode), #26 (participant practice screen). More are created as phase C is planned.

Start of phase C, before any React screens:
1. UI style guide: ported from Billy's draft to git-ignored `private/STYLE.md` (done 2026-12-06); updated with Billy's choice after the mockups.
2. Static HTML mockups in git-ignored `private/mockups/`, in two rounds: four style variants (font and accent options) of the landing page and one guided-tour step (simulation and results); **Billy picks one**; then a researcher workspace view, a participant puzzle page with the strategy box, and explain mode in the chosen style. Based on Billy's private reference screenshots (never committed). All copy is `TODO(Billy): text`. *(Superseded 2026-12-06: round 1 was rejected; round 1b was approved, and agents now draft all text.)*
3. **Billy approves the mockups** before React work starts. Approved on 2026-12-06: round 1b (studies list, dashboard Results, docs home and Overview) and round 2 (participant puzzle page, unaided page, explain mode, submit states), all in `private/mockups/round1b/`.
4. Playwright (`@playwright/test`, dev dependency in `web/`): a screenshot script at 1440px and 390px; Engineers check screenshots against `private/STYLE.md` and the mockups after UI changes and attach them to the pull request.

Practice feedback appears in the public state of the step after the practice item (`practice_feedback` in the public state; the engine fills it from the submit that answered the practice item); the UI for #26 must show it there.

Puzzle page (participant): a per-puzzle scratch pad plus option buttons, keyboard accessible. Add a drafted note telling participants not to type personal information in the scratch pad, since it may be recorded (`flow.scratch_pad.record`); list it in #69.

## Docs track and start page (planned 2026-12-06)
Issues #57 to #72.

| Key | Phase | What | Writer |
|---|---|---|---|
| SRC (#57) | C | Aid `source` field (ai, human, generic, none); run id renamed `source_run` | Engineer |
| START (#58) | C | App start page: the list of studies | Engineer |
| DOC1 (#59) | C | Docusaurus scaffold, theme, navbar, full sidebar of stubs, `docs` CI job, GitHub Pages deploy, README links | Engineer |
| DOC2 (#60) | C | Config reference generated from the config models, checked in CI | Engineer |
| DOC3 (#61) | C | Setting up a study from a config file; Designs and counterbalancing | Agent draft |
| DOC4 (#62) | D | Embedding in oTree, Qualtrics or another page (after embeddable mode) | Agent draft |
| DOC5 (#63) | D | Testing the analysis on simulated data (after simulate and power) | Agent draft |
| DOC6 (#64) | F | Self-hosting your own copy; Quick start by role; Limitations | Agent draft |
| HOME (#65) | C | Docs home page and Overview (questions researchers ask) | Agent draft |
| AGENT (#66) | C | Agent guide: skill file and docs page | Engineer |
| INSTR (#67) | C | Participant instructions built from the config (PR #80, in review) | Engineer |
| DRAFT (#68) | C | Replace `TODO(Billy)` placeholders with drafted text (PR open) | Engineer |
| LLM (#70) | D | Language models as first-class participants | Engineer |
| WALK (#71) | E | Walkthroughs: using the study dashboard; what participants see | Agent draft |
| DOCKER (#72) | F | Production Docker setup for self-hosting | Engineer |

Tracking: #69 "Text for Billy to edit" (every agent-written app or config string). START (#58) is now the list of studies.

Main track, phase G: the README links to both the documentation and the demo app; the governance page and the generated dictionary of data fields go up on the site; the navbar shows `v0.1.0`.

Billy: after DOC1's pull request has run the `docs` check once, add `docs` to the required checks of the "protect main" ruleset. GitHub Pages is enabled (source: GitHub Actions).

## Next steps (in order)
Reordered on 2026-12-07 so that a study can be taken in the browser and analysed before the application deadline; nothing is dropped, and work continues after submission. All mockups the screens need are approved (see "Planned for phase C"), so #86, #88 and #89 can start.
1. #83 (studies' own consent and debrief text; PR #85).
2. Screens: #86 app shell, API client, styles and screenshot script; then #88 participant screens (a full session in the browser; closes #26); #87 API routes for the studies list; #58 studies list; #89 explain mode; #90 embeddable mode.
3. Analysis: #91 simulated participants and the planned analysis (parameter recovery); #92 power curve and secondary analysis; #93 scripted bots and the demo dataset.
4. Dashboard: #94 Design and Results with the guided tour (merged); then the remaining sections (#114).
5. Hardening for real studies: #53, #55, #72 (#54 merged); language models as participants: #70.
6. Docs alongside: #60, #61, #65, #66, then #62, #63, #64, #71 as their features land; release #75.
7. Billy edits drafted text listed in #69.

Work that touches different folders runs in parallel (for example web/ and analysis/ next to engine/ and api/), each Engineer in its own git worktree.

## Blockers and open questions for Billy
- Drafted text (#68) is listed on #69 for Billy to edit.
- Starlette's TestClient warns that it prefers `httpx2` over `httpx`; accepted for now; switching needs Billy's approval as a new dev dependency.
- Billy's private notes are in `~/Projects/private-notes/` (`STYLE.md`, `strategy_and_question_examples.md`, `ui-references/`). Background only: nothing is copied, quoted or closely paraphrased into the repo, issues or pull requests; the Reviewer's local overlap check runs against everything in that folder.

## Decisions since last update
(Also recorded in `docs/architecture.md` under "Decisions".)
- The project is a reusable template; language models can take part as participants in their own right (Billy, 2026-12-06).
- Docs home page and Overview as researchers' questions; app start page is the list of studies; "study dashboard" and "demo" in user-facing text; look: Material-style, Roboto, self-hosted (Billy, 2026-12-06).
- Agents draft all text; Billy edits later (Billy, 2026-12-06).
- Agent guide with a skill file; participant instructions built from the config (2026-12-06).
- Docs site instead of a landing page: Docusaurus in `docs-site/`, GitHub Pages, minimal app start page; docs run as a parallel, capped track (Billy, 2026-12-06).
- Agents draft factual docs pages flagged `draft_by_agent: true`; Billy writes Overview and The demo study; docs PRs get no learning note (Billy, 2026-12-06). Reversed 2026-12-09: docs pages carry no `draft_by_agent` flag and no agent-draft note; app and config strings an agent wrote still go on tracking issue #69.
- Aid `source` field (ai, human, generic, none) replaces `author_type`; `mixed` dropped (Billy, 2026-12-06).
- Mockups: the start page and docs were mocked up after all (round 1b, approved); round 2 covers the puzzle page and explain mode (Billy, 2026-12-06).
- Comprehension feedback (Billy, 2026-12-06, option 3: decided): with as many attempts as options, a guesser passes by elimination when wrong question ids are shown. Fix (issue #41): a `show_wrong_questions` config switch defaulting to hidden, and demo configs with 4 options and 2 attempts.
- strategy_demo practises one puzzle of each type, `practice_items: 3` (Billy, 2026-12-06).
- Billy authorised the Architect session to run Engineer and Reviewer subagents and to merge phase A PRs for #2 to #6 after the Reviewer's APPROVE and green CI (2026-12-06); extended to all of phase B the same day.
- Two audiences, two modes: researchers learn from the public site and docs; participants only see the study itself. The public site runs `mode: demo`; real studies run in `mode: live` on the researcher's own deployment (2026-12-06).
- Hosting: Render (API `0.5c-512mb`, Postgres 16 `0.1c-256mb` with 1 GB, free static site, Frankfurt), about $13.30/month. Deployed 2026-12-06.
- Frontend in plain JavaScript; fonts self-hosted; Playwright as a dev dependency.
- The style guide and mockups gate phase C screens; both are private build aids (`private/STYLE.md`, `private/mockups/`).
- Approved implied dependencies: uvicorn, httpx (dev), psycopg[binary], pydantic-settings.
- Per-pull-request explain-back replaced by a private explainer per phase (`private/explainers/`); all learning material is private.
- Agents draft invented demo materials (plausible fake questions and strategies); Billy writes participant-facing, landing-page and guided-tour text. *(Superseded: agents now draft all text; see "Agents draft all text".)*
- Demo task types: `truth_chain`, `swap_tracking`, `order_deduction`. Researcher walkthrough becomes a tabbed workspace with a guided tour. PyYAML approved. Explainers are written for a total beginner (2026-12-06).

## Phase status
| Phase | Issues closed | Explainer written | Notes |
|---|---|---|---|
| A | 7 / 7 | yes (being rewritten for a beginner) | Complete 2026-12-06; live on Render |
| B | 13 / 13 | no | Complete 2026-12-06 (checkpoint met, PR #32; last issue #45, PR #46) |
| C | 11 merged so far (#50, #51, #52, #78, #79, #80, #81, #82, #84 and docs #73, #74, #77) | no | In progress: #83 (PR #85), #86; then #88, #87, #58, #89, #90 |
