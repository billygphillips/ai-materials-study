# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
[Semantic Versioning](https://semver.org/) once it has a release.

## [Unreleased]

### Changed
- Fix: tour deep links (`?tour=N`) now open at step N from any section, in a fresh browser and after a reload (#130). A link used to count as unseen, so after the tour moved to Results the first-visit rule restarted it at that section's first step (steps 5 to 7 opened at 4). The Results lead now says it shows the planned analysis on simulated participants and that collected sessions are summarised in Data. New e2e tests loop over every step in a fresh context.
- Fix: the API image now includes `analysis/`. Since the study dashboard (#109) the API imports it, so the image failed at start and Render kept serving the older version. A new `docker` CI job builds the image, starts it against Postgres 16 with the demo studies and calls the health, studies, dashboard, export and simulation routes.
- The browser tests no longer depend on where the random attention item falls or on a busy machine (#112): the explain-mode test finds the attention record from what the explain route says, waits for the panel's own heading instead of a loading text, expects get 15 s instead of 5 s, and the test API gives sessions repeatable seeds (`web/e2e/seeded_app.py`; the app itself is unchanged).
- `PROGRESS.md` current phase brought up to date; `docs/agents/ENGINEER.md` gains Git rules (no rebase or force-push of pushed branches, merge `main` to resolve conflicts, own worktree, confirm the push before removing a worktree); `docs/agents/WORKFLOW.md` syncs with `git fetch origin` instead of switching to `main`.
- The demo studies' sample sizes come from the power analysis: `strategy_demo` plans 160 sessions (was 120; cap 160, was 300), `hints_demo` plans 140 (was 200; cap 140, was 200), for +10 pp at 80% power. `planned_n` counts sessions started and already allows for 15% simulated problem participants (about 87% analysed); the cap equals `planned_n`. Curves in `analysis/power_results/`. New config hashes: strategy_demo `9e181d279e85`, hints_demo `f37dc6d30eea` (new study rows for existing databases).

### Added
- The docs home page and the Overview (#65): the home page's description and cards (the demo card opens the demo study's dashboard with its guided tour), and the Overview's thirteen questions answered from the code with their limits (multiple choice only, language models as participants planned and not built, probabilistic bot detection, what is recorded and where, what hosting costs). Pages stay flagged `draft_by_agent: true`.
- Aid arms in the dashboard, the export and explain mode (#118). Studies list, Setup and Design show each arm with its declared source, label and library and the planned comparisons; Design shows the arm of every block in each cell and the arm balance tables (task type by arm, block position by arm). Results (simulated) has one true-effect slider per aid arm (`POST /api/studies/{id}/simulation` takes `arm_effects_pp`) and shows each arm against no aid and the declared contrasts with the unadjusted 95% CI, the Holm-adjusted p-value and the decision, accuracy per arm and a chart with short distinct labels that fits a phone; the "All aid arms (pooled)" view and `arms_pooled` are gone. Data shows accuracy per arm for each participant type, never pooled. `sessions.csv` gains `arm` and `arm_by_task`, and `analysis_plan.md` lists the arms, the planned comparisons and Holm's correction. Explain mode describes arms (how many aids, how they are assigned, comparisons fixed in advance and corrected) without naming a source, and the explain route no longer returns `aid_source` in a study with arms (it told a participant their arm once they had answered; `arms_hidden: true` now). The guided tour text covers arms.
- The config reference page (#60): `docs-site/docs/config-reference.md` is now generated from the config models by `python -m cli config-reference` (`engine/config_reference.py`): every field with its type, required or default, allowed values and limits and description, grouped by section with anchors, plus what `mode: live` forces or refuses, the rules across fields, and a short intro with `cli validate` and the demo configs. `python -m cli config-reference --check` runs in the `python` CI job and fails if the committed page is stale. Three-column tables (details and description) that fit a desktop screen and scroll sideways on a phone (CSS scoped to this page). Every live-mode note, cross-field rule and non-live warning on the page has a behavioural test (`tests/test_config_reference_rules.py`) and a test fails if one lacks it.
- The shared demo dataset is loaded when the API starts (#123): for each `mode: demo` study with no dataset yet, a background thread builds it with the same generator and seed as `cli demo-dataset` (150 sessions for the two demos) and copies it into the database, so the public demo's Data and Export sections are no longer empty. Never for live studies; guarded in the database by a marker row (`shared_dataset_loads`, migration 0008), so restarts and several processes load it once; `LOAD_DEMO_DATASET=false` turns it off. A changed demo config replaces the old version's dataset. A demo's session cap no longer counts the dataset. The image now contains `agents/` and `httpx` is a runtime dependency (the builder uses the test client). The `docker` CI job waits for the load and checks the Data route, and also calls the design and data routes and stops waiting when the container exits.
- The study dashboard's Power section (#115): the power curve for the planned analysis, read from the stored results in `analysis/power_results/` (no simulation runs to show it), with the planned n marked, a shaded 95% Monte Carlo interval on every point (Wilson), the sentences "power at the planned n" and "smallest n reaching 80%", the assumptions (true effect, accuracy without the aid, differences between people, problem-participant shares, simulated studies per n, bootstrap resamples, seed, what counts as finding the effect) read from a params file beside each curve (`<study_id>_power.params.json`, written by `cli power` from now on; `tests/test_power_results.py` checks it and the curve files against the `Reproduce:` command in the study's config), and that command itself. For a study with aid arms every planned comparison has its own curve and row, and the smallest declared contrast is marked. A study without a stored curve says so. A small on-demand check (`POST /api/studies/{id}/power`: at most 4 values of n from 20 to 160, at most 12 simulated studies per n, 1000 bootstrap resamples, `POWER_RUNS_PER_HOUR` per address, one run at a time, seeded) runs a rough curve on the server; on the 0.5 CPU / 512 MB budget the largest run took about 12 s and the container peaked at 151 MiB (up to 228 MiB across two back-to-back checks). The check is a rough look only: its result never states a smallest n. New route `GET /api/studies/{id}/power`; the guided tour grows from 10 to 11 steps; the `docker` CI job also calls the Power route.
- The real client address and the participant allowlist (#53): the per-address limits now find the caller through one helper, set by `CLIENT_IP_MODE` (`direct`, the default; `forwarded_rightmost` with `TRUSTED_PROXIES`; or `header` with `CLIENT_IP_HEADER`, which `render.yaml` sets to `CF-Connecting-IP`). The left-most `X-Forwarded-For` entry is never trusted, bad or missing values fall back to the socket peer, IPv6 is keyed by /64, and uvicorn no longer rewrites the address (`--no-proxy-headers`; `FORWARDED_ALLOW_IPS` is removed). `participants.allowlist` is now enforced (403 with a neutral message for ids not listed), and `participants.allowlist_file` takes a long list from a text file; both stay out of the export. In header mode a missing header falls back to the right-most `X-Forwarded-For` entry, then the socket peer, with one address-free warning per process. The allowlist is kept out of the database (a marker and `allowlist_sha256` in the stored config; the same hash in the export's `provenance.json`), `allowlist_file` may be an absolute path (Render secret file; the Docker image's user joins group 1000 so it can read it). `docs/deploy.md` cites Render's documentation and has a manual live check, still to run.

- Aid arms (#117): one study can compare several aids against each other and against no aid. Optional `arms` config block (arm name, own aid library, declared source, optional label, `include_no_aid`, contrasts declared in advance); configs without it keep their behaviour and hash. Between designs balance participants across all arms; within designs rotate arms across task types with counterbalanced orders and refuse more arms than task types. Each response records its `arm` (migration `0007`) beside `aid_source`. `analysis/arms.py` computes each arm against no aid plus the declared contrasts with participant-bootstrap CIs and Holm's correction, split by participant type. `cli simulate --arm-effect`, `cli analyze --config`, `cli power --arm-effect` (power for the smallest declared contrast). New demo `config/arms_demo.yaml` (AI-written strategy, generic tip, no aid; 252 sessions planned). The dashboard Results page labels arm studies' aided side "All aid arms (pooled)" with a note; `responses.csv` gains `arm`, listed in the local setup and browser tests but not in `render.yaml`.
- The study dashboard's Setup, Data and Export sections (#114; Power follows in its own issue): Setup shows the config summary (design, conditions with aid label and source, item and aid counts per task type, participant flow, exclusion rules, mode, caps, planned analysis), the config hash and version, and the result of the same checks as `cli validate`, run again on each load. Data counts sessions by status for each participant type on its own (never pooled), exclusions and quality flags with their rule names, and accuracy by condition from the recorded sessions, with no participant identifiers. Export downloads a zip (sessions, responses and events as CSV, a data dictionary generated from the model field descriptions, the config and its hash, the analysis plan, provenance with a hash per file, a README); the session token hashes, completion codes, the study-wide completion code, the allowlist, the comprehension-check answers and the puzzles' answer keys are left out, and on a demo copy only the shared demo dataset is shown or exported (never another visitor's session). Data and Export share one lock and a per-address limit (`READS_PER_HOUR`) and stream their work, so they fit the small API instance. New routes `GET /api/studies/{id}/setup`, `/data` and `/export` (researcher token on live copies); the guided tour grows from 7 to 10 steps; `/studies/:id` now redirects to `/studies/:id/setup`.
- Embeddable mode (#90): the participant page reads the participant id, experiment id and optional study key from the link, using the parameter names in the config's `participants` section (new `GET /api/studies/{id}/entry`); a live copy with no participant id shows a plain message, a demo copy keeps the box. At the end the API returns a `completion` object: a completion code (an HMAC over the session id keyed with a per-session secret, so it is stable and not guessable) and, in redirect mode, the configured address with `code=` added. The page shows the code and, in redirect mode, goes on after five seconds (or offers a link when framed). Redirect addresses in configs must be `https` (or `http` on localhost) with no credentials or fragment. `render.yaml` limits who may frame the site (`frame-ancestors 'self'`); `docs/deploy.md` documents the iframe snippet, CORS and a Prolific-style link. `web/dev/embed-test.html` is a development-only embedding page. `COMPLETION_SECRET` is mixed into the completion-code key (required when a study is live; the app refuses to start without it). `python -m cli completion-codes --study <id>` lists each session's code for checking submissions; `participants.completion.study_code` gives every completing participant one study-wide code. The participant link's id parameter changed from `?participant=` to `participant_id` (the default name).
- Demo data is deleted after 24 hours: demo-visitor sessions with their responses and events are removed on API startup and every 15 minutes (never live data, never the shared demo dataset), `cli cleanup-demo [--dry-run]`, demo session caps count only sessions that still exist, the demo consent and debrief say so, and `docs/data_governance.md` (migration `0006`).
- The study dashboard (`/studies/:id/...`): a sidebar (Setup, Design, Data, Results, Power, Export), breadcrumbs, a Design page (the counterbalancing cells and the engine's balance report) and a Results page (simulation settings labelled "planning and demo only", Generate and Reset, the recovered effect as a table and chart with the true effect as a dashed line, results by participant type, accuracy by condition labelled by aid source, captions and a provenance line). A guided tour of seven steps covers Design and Results (in-page box, an action step that waits for Generate, arrow keys and Escape, a restart link). On a live copy the dashboard needs the researcher token. New routes `GET /api/studies/{id}/design` and `POST /api/studies/{id}/simulation` (bounded: at most 500 simulated participants and 2000 bootstrap resamples, `SIMULATIONS_PER_HOUR` per address, one run at a time). `plotly.js-basic-dist-min` added for the charts.
- Explain mode lists the design decisions behind each step, under its own heading "Design decisions behind it". `GET /api/session/explain` now also returns `decisions` (for the current step) and `decisions_by_kind`, generated from the study's config (within or between design and counterbalancing, scoring on the server, why practice is not scored, the comprehension check and its attempt limit, the scratch pad only when it is recorded, the attention item without saying which puzzle it is, aid display and label, exclusions fixed in advance; a between-study session where the demo visitor chose the condition gets a different counterbalancing line). Plain words, nothing about answers or which condition should do better. Demo mode only, like the rest of explain mode.
- Explain mode on the participant screens (demo studies only): a switch in the header, shown only when the session state says explain mode is on and never in live mode, opens a right-hand panel (above the content on phones) with what the screen shown is for and, collapsed, what is recorded at this step (a step's record exists once it is submitted, so an open step says so; an earlier puzzle's record appears only under its own label; field names only, never correctness or answers). It reads `GET /api/session/explain` only while the switch is on.
- Scripted bots through the real API (`agents/scripted_bots.py`): attentive, inattentive, too fast and quitter bots on a new agent route with its own token (`AGENT_TOKEN`, header `X-Agent-Token`; the sessions are labelled `bot`, are scored and flagged by the same server code as people, and never receive answer keys), plus an undeclared bot on the participant route that the quality flags catch. `python -m cli bots` runs a batch on a private database and prints labels and flags; CI checks them. `python -m cli demo-dataset` builds the shared demo dataset (simulated people and bot runs) into a new SQLite file. Migration `0005` lets `simulated` sessions be stored.
- `cli power`: a simulation-based power curve for the configured design and the smallest sample size with 80% power; `cli analyze --secondary` adds a secondary model: a logit of each response being correct on the aid, with task type as a covariate and errors clustered by participant. `statsmodels` (and `scipy`) added.
- Start page: the app now opens on a table of the studies loaded on this copy, showing for each its question, design, conditions, status and how many sessions exist, with links to its dashboard and to a participant preview. Docs links and installation details sit beside it. A live copy shows only a neutral sentence until a researcher enters the token, which stays in memory and travels in the `X-Researcher-Token` header.
- The participant screens: a whole session in the browser, one screen per step kind (consent, instructions, practice with feedback, comprehension check, aid, worked example, puzzles with the strategy box and scratch pad, recall, group feedback, final question, debrief, screened out), driven only by the state the API returns. Study text is shown as plain text. Submits show their state, retry safely and handle a stale revision; paste, copy, blur and visibility events and the honeypot are sent only as the study configures. The public state now says which events a study logs (`log_events`) and whether items carry the honeypot (`honeypot_field`). `npm run e2e` runs a browser test of a full session in both demo studies against a local API.
- The web app shell: routing for the studies list, study dashboard and participant session, an API client that keeps the session token out of URLs, shared styles from the style guide, self-hosted Roboto fonts, an app bar and a participant header, and a screenshot script.
- Phase A (foundations): a Python and React project with continuous integration, a health
  check, a database connection and a live demo site.
- Phase B (the study engine): a validated study config (demo and live modes, with a JSON
  Schema), invented demo puzzles, aids and worked examples, balanced assignment to
  conditions, a session state machine with server-side scoring, comprehension check,
  practice items and an attention item, quality flags and exclusions, provenance for every
  session, and the `validate` and `schema` command-line tools.
- Phase C (participant API), in progress: database tables and a repository for studies,
  sessions and responses (migration `0002`).
- The studies list and "About this copy" routes (`GET /api/studies`, `GET /api/about`), and the
  `RESEARCHER_TOKEN` setting: the list is public in demo and needs the token once any study is
  live.
- The participant API: start a session (token returned once), resume it, and advance it step
  by step, with caps, a per-IP start rate limit, a request size limit and a `git_commit`
  recorded for every session (migration `0003`). The API loads the studies named in
  `STUDY_CONFIGS` at startup and refuses to start if one is invalid.
- The API respects demo and live mode: every participant response carries `mode`, `is_demo`
  and `explain_mode`; a new `GET /api/session/explain` (what the step is for, what has been
  recorded, no answer keys or scores) works in demo mode only and is 403 in live mode; the
  app logs why a live study with invented materials is refused at startup.
- A study can supply its own text for the fixed steps with `flow.step_text` (`consent`,
  `comprehension`, `recall`, `feedback`, `final` by question name, `complete` for the debrief
  and `screened_out`), 20 to 3000 characters each. An override replaces the built-in text
  entirely and is shown unchanged, so with a consent override the researcher lists what the
  study records. `mode: live` is now refused by the launch guard (`cli validate` and API
  startup) while the consent (when `flow.consent` is true) or the debrief is still the built-in
  default, or contains the demonstration note; a live consent override that does not mention a
  recorded scratch pad gets a warning. `docs/config.schema.json` regenerated; the demo configs'
  hashes did not change.

- Simulated participants and the planned analysis: `python -m cli simulate` writes seeded
  `simulated` sessions that go through the real engine (scoring, quality flags, exclusions), and
  `python -m cli analyze` gives the primary effect (within: mean per-person difference; between:
  difference in proportions) with a 95% bootstrap CI, with and without exclusions, split by
  participant type. A test checks that the CI recovers a known effect in at least 85% of seeded
  runs. New dependencies: pandas and numpy.

### Changed

- Drafted text replaces every `TODO(Billy)` placeholder: the researcher `title` and
  `public_description` and the comprehension questions (four options each, with answers) in both
  demo configs, the text of the consent, comprehension, recall, feedback, final-question,
  debrief and screened-out steps (new `engine/step_text.py`; the consent lists what is recorded, built from the config), the README description and the web
  app's title and heading (StudyRig). In the hints demo (a between design) the comprehension
  questions and every text the unaided group sees never mention an aid. Config hashes changed
  (strategy_demo `0ad9c1ed7899` to `468976afc9c5`, hints_demo `b37c834bc4aa` to `91b8a16488eb`);
  `docs/config.schema.json` is unchanged. `cli validate` now also refuses an attention prompt
  that says "the option labelled C" and no longer refuses words that merely end in "option",
  such as "adoption A".
- Participant instructions are generated from the study config (tasks and their number,
  the aid's label and when it appears, practice and comprehension check), and
  `flow.instructions_text` can replace them. New `participant_title` (neutral default) is the
  only title participants see; `title` and `public_description` are researcher-facing. Both
  demo configs gained a `participant_title` and a real `aid_label`, so their config hashes
  changed (strategy_demo `0ad9c1ed7899`, hints_demo `b37c834bc4aa`). `docs/config.schema.json`
  regenerated.
- Aid library entries have a required `source` (`ai`, `human`, `generic` or `none`) and the
  old run identifier field `source` is now `source_run` (optional). `author_type` is removed
  (`mixed` is gone). A library in the old format is refused with a message saying what to
  change. Every response stores `aid_source` (`none` when no aid was shown; new column in
  migration `0004`), and provenance lists the sources of the aids used. Participants never see
  the source (there is no config switch: it is always hidden). Data from before this change is
  kept, not deleted: response rows written before migration `0004` have `aid_source` NULL
  ("recorded before aid sources existed"); a session frozen by the old version is converted
  when it is loaded (`author_type` ai or human becomes `source`, the old run id becomes
  `source_run`), and one whose aids have `mixed` or no author type is refused with a 409 asking
  the participant to start a new session; the study row's file hashes are refreshed the next
  time the API starts. Both demo libraries are migrated (`ai`), so their aid library SHA-256 values
  changed (the config hashes did not, because the config file is unchanged).
- The attention item now looks like the other puzzles of its block. In an aided block it
  carries the block's aid text and label exactly as the scored items do (following
  `aid_display`) and its response stores that aid's `aid_source`; in an unaided block it
  carries none. It is shown with as many options as the block's items have (extra wrong
  options are dropped at random, the right one is always kept, options are relabelled A, B,
  ...), and it is still counted in "Puzzle N of M", never scored, and flagged as before. The
  demo attention prompt names the option by its text ("choose the option that says Blue"), and
  `cli validate` refuses an attention prompt that names an option by letter or position
  ("option C", "Option (C)", "the third option"). Under
  `aid_selection: per_item` the attention item needs its own aid: the hints demo library
  gained `hint-attn-01`. Both demos' problems files changed (`materials/puzzles.yaml` and
  `materials/hints_puzzles.yaml`) and only the hints aid library changed
  (`aids/demo_hints_v1.jsonl`), so those SHA-256 values changed; the strategy aid library and
  both config hashes did not.
- The aid library folder is `aids/` (it was `strategies/`), and `materials.aid_library` is
  required in every study config.
- The attention item's response no longer carries a task type (it is `null`: the item belongs
  to no task type).
