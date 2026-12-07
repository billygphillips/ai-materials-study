# Architecture

An overview of the app's architecture will be added as it is built (phase G). This file starts with the decisions log.

## Decisions

### 2026-12-06: Name: StudyRig
- **Decision:** the template is called StudyRig: in the docs site, the README, the citation file and the API's title now, and in the app's visible text when that text is drafted (#68). The repository keeps its name `ai-materials-study` for now, so existing links, the docs address and the hosting setup stay unchanged.
- **Why:** a rig is a set-up a lab builds once and runs many studies on, which is what the template is; the name is plain and claims nothing. No existing project, PyPI or npm package with that name was found on 6 December 2026.
- **Alternatives:** EasyBench (taken by several projects, and "easy" is a claim), TrialBed ("trial" also suggests clinical trials or a free trial), AidBench (the placeholder).

### 2026-12-06: MIT licence and a citation file
- **Decision:** the repository is released under the MIT licence, with a `CITATION.cff` file so that GitHub offers a citation. Third-party parts keep their own licences (for example the Roboto and Roboto Mono fonts, under the SIL Open Font Licence 1.1; their licence file ships with them when they are added).
- **Why:** researchers should be able to copy, adapt and run the template for their own studies, including inside institutes, with as few conditions as possible; MIT is the most common licence for research software and is short enough to read.
- **Alternatives:** Apache 2.0 (adds an explicit patent grant and more conditions; nothing here needs it); GPL (anyone who shares an adapted version would have to release it under the GPL too; running it as a web app does not count as sharing, which is what the AGPL would add).

### 2026-12-06: A template for testing people or language models
- **Decision:** the project is presented as a reusable experiment template. A study measures how well people, or language models, answer items that have one correct answer, in conditions with and without an aid (an AI-written strategy, for instance). The template covers the parts researchers would otherwise build themselves (design and counterbalancing, the screens participants use, storage, analysis), so that little programming is needed, and coding agents can assist with setup. Language models are full participants: a researcher can send any study to a model from their own installation, with the key for the model provider kept in their local `.env` (one provider in v0.1.0). Each session records which kind of participant took it; results are always split by that type and never combined, and comparing people with models is its own clearly named analysis. The public demo never contacts a model provider; it shows one small model run that was recorded in advance and is marked as such. Scripted bots remain for pilots and CI.
- **Why:** a study of models uses the same items, scoring and analysis as a study of people, so the existing pipeline already supports it; stating this opens the template to more researchers without new machinery.
- **Revises:** the earlier positioning in which agents were only a secondary path for piloting.
- **Alternatives:** describing model studies in the docs without supporting them (rejected by Billy).

### 2026-12-06: Docs home page, studies list and the study dashboard
- **Decision:** the docs site opens on a home page with a short description and five links: the Overview, a guide to the researcher's screens, a guide to the participant's side, the agent guide, and the demo study; links for running a study of your own follow. The Overview is written as the questions a researcher asks before adopting the tool (does this site run my study, how much code is involved, can models take part, what gets stored, and so on), and every answer states its limits. In the app, the first page is the table of studies on that installation, with links to each study's dashboard and to a participant preview; the preview is meant for researchers. Under `mode: live`, anyone arriving without a study link sees a single neutral sentence, and the table and dashboards require the researcher token. Screens and docs call the researcher workspace the "study dashboard" and call the public copy the "demo", the same word as `mode: demo`. Visually the app follows the Material admin-console style: blue top bar, white panels, Roboto and Roboto Mono served from the app itself.
- **Why:** tools used inside an institute open on the user's own work, and their manuals answer a scientist's practical questions. Two independent review agents checked the mockups for overlap, overclaiming and consistency before this was settled.
- **Revises:** "A documentation site instead of a landing page" (start page, theme, minimum page list) and "Researcher workspace with a guided tour" (the name users see; tabs and tour are unchanged).
- **Alternatives:** one explanatory start page (rejected: three rounds of mockups still read as a product page).

### 2026-12-06: Agents draft all text
- **Decision:** from now on agents write every piece of text, from participant screens and the tour to all docs pages, and Billy revises it afterwards. A docs page keeps the front-matter flag `draft_by_agent: true` until he has revised it; any string in the app or a config that an agent wrote goes on a single tracking issue (#69). Existing `TODO(Billy)` markers are replaced with drafts (#68).
- **Why:** the markers held up screens and docs, and revising a draft takes less time than writing from a hint.
- **Revises:** "Who writes the docs" and "Who writes which text".

### 2026-12-06: An agent guide for setting up studies
- **Decision:** the repository includes instructions for coding agents in `.agents/skills/study-setup/SKILL.md`, which the docs site also publishes, and a docs page with a prompt to start from and sample requests. Following them, an agent starts from the demo config, fills in items and aids (with each aid's `source`), validates its work with the CLI, uses the simulation to suggest a sample size once that exists, and gives the researcher the snippet for embedding. It must not switch a study to `mode: live` on its own, must not drop the markers on invented materials, should ask when a design choice is unclear, and shows the validator's output each time. Because configs are files in the researcher's own installation, no access token is involved.
- **Why:** researchers who do not program can still set up a study, with files they can read and check.
- **Alternatives:** a remote API with tokens for creating studies (more to build and secure, and unnecessary while configs are files).

### 2026-12-06: Participant instructions built from the config
- **Decision:** the instructions participants read are generated from the study's config (the tasks they will meet, the aid's label and when it is shown, the practice and comprehension steps), and a config may replace the generated text with its own.
- **Why:** studies differ, so one fixed text would describe most of them wrongly.
- **Built (#67):** `engine/instructions.py` writes the text from the config (task types and count, `aid_label`, `aid_display`, practice, comprehension check, scratch pad, event logging); `flow.instructions_text` (20 to 3000 characters) replaces it. It never says which condition should do better or where an aid came from. Participants see `participant_title` (3 to 80 characters, neutral default "A short research study"), sent as `title` in every public state; the researcher's `title` and `public_description` are never sent, because they may state the hypothesis. In a between design the unaided group's instructions have no sentence about an aid (they are not told one exists or that others get one, so nobody learns they are in the control group); the aided group's say "Your puzzles come with a ...". Within designs say some groups of puzzles have the aid. The text also covers the recall question, feedback after each block and final questions when switched on, and the comprehension check's attempt limit (from the config).

### 2026-12-06: A documentation site instead of a landing page
- **Decision:** the project's front door is a documentation site built with Docusaurus in `docs-site/`, deployed to GitHub Pages (https://billygphillips.github.io/ai-materials-study/) by a GitHub Actions workflow on every merge to `main`. A `docs` CI job builds it on every pull request and fails on broken links. The planned marketing-style landing page is dropped; its content moves into the docs Overview page. The app gets a minimal start page instead: the app name, one plain sentence, the demo-data note, a "Researcher demo" link (the workspace with the guided tour), a "Participant demo" link that opens a new demo session of `strategy_demo` (explain mode can be switched on there), and a way back to the documentation. The docs navbar has an "Open demo" link to the app, a GitHub link and a version badge. The docs use Docusaurus's default theme with the project's colours and self-hosted fonts, and read like documentation for an internal research toolkit: plain topic headings, full sentences, limits stated.
- **Scope:** by the feature freeze the site must have Overview, Quick start, The demo study, Setting up a study from a config file, Designs and counterbalancing, Testing the analysis on simulated data, Embedding, Self-hosting, Config reference (generated from the config models) and Limitations. Every other page in the sidebar is a one-line stub. Two pages are not part of the docs track because the main track already owed them: data governance, and the dictionary of data fields generated from the code. They appear on the site when that work is done.
- **Priority:** the docs are a parallel track. They run only when they do not delay the app (API, participant flow, analysis, researcher workspace). At a checkpoint on the evening of 2026-12-07, if the app is late, no further docs work is done. When cutting, docs pages beyond the minimum go first, then docs polish.
- **Why:** a product-style landing page (slogan, call-to-action buttons, feature cards) reads as commercial. Research tools used inside an institute are presented through their documentation, which also serves researchers who need to set up a real study.
- **Alternatives:** keeping the landing page with documentation-style wording (rejected: the layout itself reads as a product page); hosting the docs as a second Render static site (no repository settings to change, but GitHub Pages keeps the docs next to the code at no cost); MkDocs (Python-based, but Docusaurus has versioned docs, admonitions and React components for the diagrams).

- **Revised (2026-12-06):** see "Docs home page, studies list and the study dashboard": the app starts on the list of studies, the theme follows the Material style, and the minimum page list grew (home page, walkthroughs, agent guide, language models).
### 2026-12-06: Who writes the docs
- **Decision:** Billy writes the Overview and The demo study pages (`TODO(Billy)` placeholders until then), the start page sentence, participant-facing text and the guided tour. Agents may draft the factual docs pages (Quick start, researcher and integration guides, reference) from the code; an agent-drafted page is marked with the front-matter flag `draft_by_agent: true`, which Billy removes once the page is in his own words. Docs pull requests need the Reviewer's APPROVE and a quick read by Billy; they get no learning note. Every engine, API and analysis issue (at least) still gets a beginner-level learning note.
- **Why:** reference and setup pages must match the code exactly, which an agent can check; the pages that explain what the project is for carry Billy's voice.
- **Revises:** "Who writes which text" (landing-page text is replaced by the Overview and demo study pages).

- **Revised (2026-12-06):** see "Agents draft all text".

### 2026-12-06: Participant API (#48)
- **Decision:** three routes under `/api`: `POST /studies/{study_id}/sessions` (start; the token is returned once), `GET /session` and `POST /session/advance` (both with `Authorization: Bearer <token>`). The app loads `STUDY_CONFIGS` at startup, validates each (launch guard included) and refuses to start if one is invalid or two share a `study_id`; valid ones are registered as study rows. A start takes the counter, checks the cap (all sessions with the same `study_id`, across config versions, counted after the counter row is locked so two starts cannot both take the last place), assigns, builds the state and stores the session in one short transaction. Errors: 401 token, 403 condition choice in live mode, 404 unknown study, 409 (duplicate participant, study full, stale revision, closed session, start refused by the launch guard), 413 body over `MAX_BODY_BYTES` (default 64 KB, counted as bytes arrive so chunked bodies are caught too), 422 bad id or payload, 429 start rate limit (in-memory sliding window per IP and study, per process). Error bodies are `{"detail": ...}` only. Participant ids are trimmed and must be 1 to 200 printable characters. Sessions get `participant_type` `human_demo` in demo mode and `human` in live mode. Migration `0003` adds `sessions.git_commit` (from `GIT_COMMIT` or `RENDER_GIT_COMMIT`; null when unknown).
- **Why:** the routes stay thin (load, engine call, save) so every rule is in the tested engine; failing at startup is safer than failing for a participant; counting the cap after the lock is exact without extra locking.
- **Alternatives:** committing in a dependency after the response (rejected: a failed commit would come after the participant was told it worked); a database-backed rate limiter (rejected for now: one instance); trusting `X-Forwarded-For` blindly (rejected: spoofable). Instead uvicorn runs with `--proxy-headers` and `FORWARDED_ALLOW_IPS` (default only 127.0.0.1; `*` on Render, where the proxy is the only way in). If Render appends to a client-sent header the left-most entry could still be spoofed: `docs/deploy.md` has a post-deploy check.

### 2026-12-06: Aid source recorded on every aid
- **Decision:** each aid library entry has `source`: `ai`, `human`, `generic` (not specific to a task, for example "check each step") or `none` (an explicit empty aid). It replaces `author_type`; the value `mixed` is dropped. The earlier run identifier field, also called `source`, is renamed `source_run` and stays optional. When a participant answers without an aid, the response stores `aid_source` as `none`. The frozen session, its provenance record, the export and the results all keep this value, so a study can compare aids by origin.
- **Why:** the app tests whether an aid helps, whatever its origin, and comparing AI-written with human-written aids is one of its main uses; that comparison needs the origin as a required, recorded field.
- **Revises:** "Aids are generic (#38)" (`author_type`).
- **Revised (2026-12-07):** a study's stored file hashes (problems, aid library, worked examples) are refreshed from the current files whenever the study is loaded (`create_study`), so a changed aid or materials file is visible in provenance.

### 2026-12-06: Housekeeping after phase B (#49)
- **Decision:** `materials.aid_library` is required (every design compares an aided condition with an unaided one, so a study without aids is meaningless); a missing or null value is a config error, and the "no aid_library" validation branch is gone. The top-level folder `strategies/` is now `aids/` (aids are generic); both config hashes changed because the path is part of the config. The attention item's response has `task_type: null` (it belongs to no task type), so analysis does not need to filter it out by `is_attention` to get clean task-type groups. `generate_example_puzzles` takes the study puzzle seed as a parameter (`study_seed`, default 1).
- **Why:** the simplest consistent options: the model now says what the validator already enforced, and a null is easier to get right than a field description that asks every analysis to remember a filter.
- **Alternatives:** keep `aid_library` optional and document the error (rejected: two places to keep in step); keep the attention task type and document `is_attention` (rejected: an easy mistake to make in analysis).

### 2026-12-06: Worked examples (#33)
- **Decision:** a worked example is a small generated puzzle (own ids `tc-ex`, `sw-ex`, `od-ex` and own seed 9001, never a scored, practice or attention item) with a short hand-written solution. They live in `materials/worked_examples.yaml` (one per task type, validated by the frozen `WorkedExample` model; the solution's last line must say `Answer: <option>` and name the puzzle's correct option). `materials.worked_examples` points to the file; it is required when `flow.worked_example` is true. `cli validate` then checks that every task type of the design has exactly one example (each task type is aided in some cell), that no example id is an item id, that no example puzzle is a study puzzle, and the launch guard refuses fake examples in live mode. The state machine adds an `example` step only in aided blocks, after the aid step (if any) and before the block's items. Its public state shows the puzzle, the solution and the correct option on purpose: an example is teaching, not a test. It is never scored and never counted by quality flags (they read item steps only). The examples of the aided blocks are frozen into the session state, and the file's SHA-256 is in the state and the provenance.
- **Why:** showing the answer is safe because the example puzzle is distinct from every scored item by id and by content (both checked), so it reveals no key. Keeping the example in its own model, file and public type means a scored item can never be sent with its answer by mistake.
- **Alternatives:** examples inside the problems file as items with a flag (rejected: every code path that handles items would then need to remember not to score or reveal them); the same example for all task types (rejected: the solution must match the puzzle type).

### 2026-12-06: Quality flags, exclusions and provenance (#24)
- **Decision:** `advance` records browser events (`paste`, `copy`, `blur`, `visibility`; only the kinds in `checks.log_events`, at most 200 per submit, times converted to UTC) on practice and item steps, and the hidden honeypot value on item steps only (cut to 100 characters; ignored if `checks.honeypot_field` is off). Neither is ever in `public_state`. `engine/quality.py` turns a session into flags (attention failed, too fast, uniform timing, honeypot filled, paste, tab switch) and a `bot_flag_score`, the sum of flag weights. All thresholds and weights live in one `QualityProfile`: `LENIENT` for `mode: demo`, `STRICT` for `mode: live`, chosen from the session's frozen mode. Timing flags ignore responses with `clock_skew` and the response right after one. `apply_exclusions` applies exactly the rules in `exclusions` of each session's own frozen config and returns `excluded` and reasons per session; a passed config must have the same hash as the sessions (else `ExclusionError`), and sessions with different config hashes in one call are refused, so rules cannot be swapped after the data are seen. Sessions with `demo_chosen` (visitor-picked condition, from `assign`) are always excluded, reason `demo_chosen`, as fixed by the design. `fraction_fast` is null (the rule cannot fire) with fewer timed items than the profile's `min_timed_items`. `engine/provenance.py` records hashes, seed, cell, mode, `is_demo`, engine version and a git commit passed in by the caller. The aid library "version" is its SHA-256, because aid files have no version field.
- **Why:** flags are probabilistic hints, so they are recorded and combined, never used to block; exclusion rules fixed in the config before data collection keep the analysis honest. Only the events on item steps are judged, because practice is not data.
- **Alternatives:** letting the caller pass replacement rules (rejected: exclusions are fixed before data collection), a global profile (rejected: a session must be judged by the mode it ran under), blocking flagged participants (rejected: false alarms would lose real people).

### 2026-12-06: Aids are generic (#38)
- **Decision:** an aid is any written text shown to help with a puzzle, AI-generated or human-written (a strategy, a hint, a worked explanation, and so on). The engine does not know about "strategies": `materials.aid_display` (`before_block`, `with_each_item` or `both`; required, no default) says where the aid appears, and `materials.aid_label` (required, participant-facing) is the word shown with it. Public states carry one `aid_text` plus `aid_label`, on the aid step and on items. `per_item` aids belong to one item, so validation allows them only with `with_each_item`. Aid records have optional `generation` and `score` and a new optional `author_type` (`ai`, `human`, `mixed`); `aid_kind` stays a researcher-facing description and gains a generic `text`. The demo's "strategy" and "hint" are two kinds of aid (`strategy_demo`: `both`; `hints_demo`: `with_each_item`).
- **Why:** the tool should run studies on any text aid, and where an aid appears and what it is called are study choices, not code. Requiring `aid_display` (rather than guessing from `aid_selection`) keeps a config explicit about what participants see.
- **Effect:** config hashes of both demos changed (new fields); behaviour is otherwise the same.
- **Alternatives:** keeping `strategy_text` / `hint_text` fields (rejected: the client would need to know each kind of aid).

### 2026-12-06: Seeded item and aid selection
- **Decision:** `engine/select.py` returns a frozen `Selection` of ids only (per block: task type, aided flag, scored item ids, aid ids; practice item ids; the attention item with block index and position). Each choice uses its own `random.Random` seeded from the session seed and a fixed label, never the global random state, so the same config, cell and seed always give the same selection. Practice items come only from `is_practice` items; the attention item is shown in addition to a block's scored items and is never among them. Strategies: one per aided block. Hints (`aid_selection: per_item`): one per selected item, by `item_id`, aided condition only. `hints_demo` uses `items_per_block: 8` so every invented anagram is used.
- **Why:** ids keep the result small and free of answer keys; the state machine looks items up when it freezes the session. Separate streams mean changing the aid library does not change which puzzles are picked.
- **Alternatives:** returning full items (bigger, risks leaking answer keys into stored state); one shared random stream (any change to one choice shifts all others).

### 2026-12-06: Counterbalancing and assignment
- **Decision:** within-design cells are Latin-square task orders (cyclic rotations) x aid patterns that have at least one aided and at least one unaided task type: 18 cells for 3 task types. The starting condition follows from order and pattern and is not crossed in again. Cells are interleaved (each aid pattern next to its complement, orders rotated per run) so that, for the 3-task demo, every run of 6 consecutive cells is balanced (in general, every run of `len(pattern_sequence)` cells): each pattern once, each order twice, each task aided 3 of 6, first block aided 3 of 6. A between design must name `design.aided_condition`; its cell gets all task types as `aided`, the other conditions none. A demo visitor may choose a condition only in `mode: demo` and only in a between design; the session is marked `demo_chosen`; `mode: live` refuses any choice. `assign(cells, counter, ...)` returns `cells[counter % len(cells)]`, where `counter` is the number of sessions already allocated, incomplete ones included; it refuses once `counter` reaches `caps.max_sessions`.
- **Why:** a within comparison needs aided and unaided tasks in every participant; interleaving keeps partial cycles balanced (studies stop early and participants drop out); an explicit `aided_condition` avoids guessing from condition names; free condition choice would break random assignment in a real study.
- **Unsupported combinations (raise `DesignError`, also reported by `cli validate`):** within with `condition_assignment: balanced`; within with `starting_condition: aided` or `unaided`; within with fewer than 2 task types; between with `condition_assignment: balanced_per_task`; between with `starting_condition` other than `balanced`; between with `task_order: latin_square` and several task types.
- **Alternatives:** all 3! = 6 orders (36 cells); crossing the starting condition in (more cells, same information); pattern-major cell order (partial cycles skewed).

### 2026-12-06: Config paths are relative to the repo root
- **Decision:** paths inside a study config (`materials.problems`, `materials.aid_library`, `materials.worked_examples`) are relative to the repo root, which is the current directory by default. `cli validate --root DIR` overrides it.
- **Why:** one stable base for the CLI, CI and Docker; a config can be moved between folders without editing its paths; several configs share the same material files.
- **Alternatives:** relative to the config file's directory (paths such as `../materials/puzzles.yaml`, and moving a config breaks them); absolute paths only (not portable).

### 2026-12-06: Host on Render
- **Decision:** Render for API (Docker web service, plan `0.5c-512mb`, $7/month), managed Postgres (plan `0.1c-256mb`, $6/month plus 1 GB storage at $0.30, version 16 to match Compose) and the React frontend (static site), all in the Frankfurt region, configured with a `render.yaml` Blueprint. The plan IDs replace Render's older "Starter" and "Basic" names.
- **Why:** a fixed, predictable cost (about $13.30/month); paid services do not sleep; the frontend is a native, free static site with a CDN rather than a container; managed Postgres includes point-in-time recovery; one readable config file in the repo.
- **Alternatives:** Railway (Hobby, $5/month plus usage). Also always-on and pleasant to use, but billing is usage-based and a static frontend has to be served from a container (for example Caddy). Render's free tier was rejected because free web services sleep after 15 minutes and free Postgres expires after 30 days.

### 2026-12-06: Frontend in plain JavaScript
- **Decision:** `web/` uses React with Vite in plain JavaScript (JSX), not TypeScript.
- **Why:** less toolchain; the API surface the frontend uses is small.
- **Alternatives:** TypeScript (stronger checks on API shapes, more setup).

### 2026-12-06: Self-hosted fonts
- **Decision:** fonts chosen in the style guide are self-hosted (OFL-licensed woff2 files in the repo), not loaded from Google Fonts.
- **Why:** no third-party requests from participants' browsers (cleaner for data protection) and no new dependency.
- **Alternatives:** Google Fonts CDN; a system font stack.

### 2026-12-06: Playwright as a dev dependency
- **Decision:** `@playwright/test` is a dev dependency in `web/` (from phase C), used locally to screenshot pages at desktop and phone widths so UI changes are checked against the style guide and the mockups.
- **Why:** catches visual regressions and style drift before Billy reviews.
- **Alternatives:** manual checking only. A Playwright smoke test in CI remains a stretch goal.

### 2026-12-06: Style guide and mockups before React screens
- **Decision:** phase C starts with a style guide and static HTML mockups (landing page, a walkthrough step, simulation and results, a participant puzzle page with the strategy box, explain mode). Billy approves them before React screens are built.
- **Why:** settles the look (a calm research tool, not a marketing page) once, so screens are built to a fixed target.
- **Revised (2026-12-06):** mockups come in two rounds. First, four style variants (font and accent options) of the landing page and one guided-tour step (simulation and results); Billy picks one. Then the remaining screens in the chosen style: a researcher workspace view, a participant puzzle page with the strategy box, and explain mode.
- **Revised (2026-12-06):** the landing page is dropped (see "A documentation site instead of a landing page"), so the round-1 landing screens now only serve as font and accent samples. The start page and the docs site get no mockups; they are checked with screenshots in their pull requests. Round 2 covers three screens only: one workspace tab, the puzzle screen participants see (including the aid), and explain mode.

- **Revised (2026-12-06):** the start page and the docs did get mockups after all (a second round in an internal-tool style, approved); round 2 now covers the participant puzzle page and explain mode.
### 2026-12-06: Puzzle generator with a uniqueness guarantee
- **Decision:** `materials/generate.py` generates the invented puzzles from a seed and uses a brute-force solver to keep only puzzles with exactly one correct answer.
- **Why:** server-side scoring needs one unambiguous answer key per item; seeding makes the materials reproducible.

### 2026-12-06: Implied dependencies for phase A approved
- **Decision:** `uvicorn` (ASGI server), `httpx` (dev, for FastAPI's TestClient), `psycopg[binary]` (Postgres driver) and `pydantic-settings` (settings from environment variables) may be added without asking again.
- **Why:** each is required to run or test the approved stack (FastAPI, SQLAlchemy, Postgres).

### 2026-12-06: Learning material is private
- **Decision:** no explain-back per pull request. At the end of each phase the Architect writes a detailed explainer in git-ignored `private/explainers/` for a total layman, covering architecture decisions, code, experiment design and technology choices; per-module notes live in git-ignored `private/LEARNING_NOTES.md` (one per engine, API and analysis issue).
- **Why:** Billy wants learning material kept private; one explainer per phase is easier to read than scattered questions.
- **Alternatives:** explain-back questions per pull request committed to `docs/` (the previous plan).

### 2026-12-06: Who writes which text
- **Decision:** Billy writes participant-facing, landing-page and guided-tour text (consent, instructions, practice feedback, landing page, guided tour, explain mode, debrief); agents use `TODO(Billy): text` placeholders. Agents draft the invented demo materials (puzzles, strategies, hints), which are synthetic and flagged `is_fake`.
- **Why:** the copy carries the app's voice and must be Billy's; the demo materials are synthetic and only demonstrate the pipeline.

- **Revised (2026-12-06):** see "Agents draft all text".
### 2026-12-06: Two audiences, demo and live modes
- **Decision:** a study config has `mode: demo | live`, `explain_mode` (forced off in live mode) and `practice_items` (unscored practice before the comprehension check). Demo mode allows the demo banner, explain mode, visitor-chosen conditions and fake materials, and its data is sandboxed (planned: deleted after 24 hours). Live mode has no banner, no explain mode and balanced assignment only; it applies strict bot checks; the launch guard refuses fake materials; and data is kept as described in the data governance doc. The public site is a demo; real studies run on the researcher's own deployment. Participants never see the docs, the studies list or the tour: everything they need is taught inside the study.
- **Why:** separates showing the tool from running a real study, so demo conveniences can never leak into real data collection.
- **Alternatives:** a single `demo: true/false` flag (the previous plan), which mixed several behaviours into one switch.

### 2026-12-06: Model allocation and Git responsibilities for agents
- **Decision:** see `docs/agents/WORKFLOW.md` sections "Models" and "Git responsibilities".
- **Why:** match model strength to the risk of the work; make every merge go through review, green CI and Billy's go-ahead.

### 2026-12-06: Subagent orchestration (phases A and B)
- **Decision:** Billy authorised the Architect session to run Engineer and Reviewer subagents (Engineer on Sonnet 5.5, a fresh Reviewer on Opus 5.5 per pull request) and to merge pull requests for #2 to #6 after the Reviewer's APPROVE and green CI. Billy still acts at #7 (Render) and #8 (ruleset).
- **Why:** speed, while keeping the review and CI gates.
- **Extended (2026-12-06):** Billy extended the same merge permission to all of phase B.

### 2026-12-06: Style guide and mockups are private build aids
- **Decision:** the UI style guide lives in git-ignored `private/STYLE.md` (ported from Billy's draft) and the mockups in git-ignored `private/mockups/`. They are not public docs.
- **Why:** they exist to help Billy and the agents build the interface consistently; the public repo shows the result.
- **Alternatives:** a public `docs/STYLE.md` (the previous plan).

### 2026-12-06: Demo task types
- **Decision:** the within-subjects demo uses three invented puzzle types: `truth_chain` (who tells the truth along a chain of statements), `swap_tracking` (who holds which object after a sequence of swaps) and `order_deduction` (the order of items from clues). Questions and strategies are plausible fake material generated by agents; puzzles come from a seeded generator whose brute-force solver guarantees exactly one correct answer.
- **Why:** all three can be solved with pen and paper, suit short step-by-step strategies, and can be checked by brute force, so scoring is unambiguous.
- **Alternatives:** other short reasoning-puzzle formats; rejected where answers are harder to verify by brute force.

### 2026-12-06: Researcher workspace with a guided tour
- **Decision:** the six walkthrough steps become a tabbed researcher workspace (Setup, Design, Data, Results, Power, Export) with a replayable guided tour of 6 to 8 steps on top; action steps wait for the visitor to act.
- **Why:** the workspace is what a researcher would actually use; the tour teaches it in place instead of in separate pages.
- **Alternatives:** six standalone walkthrough pages (the previous plan).

- **Revised (2026-12-06):** shown to users as the "study dashboard"; see "Docs home page, studies list and the study dashboard".
### 2026-12-06: PyYAML for configs and materials
- **Decision:** PyYAML (`safe_load` only) is added to read study configs and materials.
- **Why:** configs and materials are YAML files and the stack had no YAML parser; PyYAML is the standard one and has no further dependencies.

### 2026-12-06: Session state machine (`engine/state.py`, `engine/scoring.py`)
- **Decision:** a session is a frozen Pydantic model; `advance` returns a new state. The full ordered step list is built once in `make_state` (consent, instructions, practice, comprehension, then per block: aid (when `aid_display` is `before_block` or `both`), example (aided blocks only, after the aid step and before the items; see "Worked examples"), items with the attention item inserted, recall, feedback; then final questions, complete). `make_state` runs the study validation (so the launch guard applies at session start), resolves and freezes the selected items and aids (answer keys included) with SHA-256 hashes of the problems file and aid library. Each submit carries the revision the client saw: a stale revision is rejected, a retry of the just-applied identical payload returns the same state. `public_state` is built from separate public models with no answer field; the only reveal is the practice feedback for the practice item just answered. Hints are shown with the item (no aid step); the attention item looks like any other item in the public state (no item id, no task type). A failed comprehension check allows retries up to `max_attempts`; with `must_pass` the session then ends as `screened_out`, otherwise the participant continues. Scoring refuses practice and attention items.
- **Why:** one list makes the flow easy to read, test and resume; frozen content means scoring cannot be changed by later edits to files; revisions make double clicks and retries harmless.
- **Decision (#37):** the comprehension check has `questions` in the config (id, prompt, options, answer; at least one, unique ids, answer is an option). The step's payload is `{"answers": {question_id: option_id}}`; the server scores it and a pass needs every question right. A client-sent `passed` is rejected. Each attempt is recorded on the response (chosen options, wrong question ids, attempt number), not as a scored item. `public_state` shows questions and options without answers; after a failed attempt it lists only the wrong question ids. A malformed submit raises an error and costs no attempt.
- **Strategy box:** item steps in aided strategy blocks also carry the block's strategy text (as `aid_text`, for the box beside the puzzle; see "Aids are generic"); unaided blocks never do (the attention item of an aided block does, see "Attention item blends in"). If the clock goes backwards, a response's `response_ms` is null with `clock_skew: true` rather than 0.

### 2026-12-06: strategy_demo practises one puzzle of each type
- **Decision:** `practice_items: 3` in `config/strategy_demo.yaml` (Billy). The materials hold exactly one practice item per task type, so every participant practises all three types.

### 2026-12-06: Comprehension feedback hides wrong questions by default
- **Decision (Billy):** `flow.comprehension_check.show_wrong_questions` (default false). When false, a failed attempt's public state says only that not all answers were correct (`comprehension_failed`); the wrong question ids are still recorded on the response but not sent to the participant. When true, they are listed. The demo configs use 4 options per question, `max_attempts: 2` and the switch set to false. Config validation warns when the switch is true and `max_attempts` is at least the smallest number of options of any question.
- **Why:** with as many attempts as options, showing which questions were wrong lets a guesser pass by elimination, so the check would not screen anyone.
- **Also:** `aid_label`, comprehension `prompt` and option `text` reject whitespace-only values; under `random_within_task`, `cli validate` no longer counts aids that have an `item_id` as aids for a task type (they are never selected). The demo config hashes changed.

### Attention item blends in
- **Decision:** the attention item looks like the other puzzles of its block. In an aided block `select` gives it an aid (`AttentionPlacement.aid_id`): the block's aid for general aids, or its own aid for `per_item` aids (the library needs an aid whose `item_id` is the attention item's id; `cli validate` checks). Whether the aid shows on the item, in an aid step or both follows `aid_display`, exactly as for scored items. Its response stores that aid's `aid_source`; in an unaided block it has none and stores `none`. It is still counted in "Puzzle N of M", never scored, has no task type, and quality flags are unchanged.
- **Options:** the number of options follows the block's items (the most common count; a tie goes to the first item). The item is never given more options than it has: if it has more, wrong options are dropped (seeded, own RNG label), the right one is kept, and the rest are relabelled A, B, ... and the answer moved, because items must have options A, B, C... in order. Since the letters can change, the prompt must name the option by its text ("choose the option that says Blue"), not its letter; `cli validate` refuses a letter or number (any case, optionally in brackets or quotes) and position words such as "the third option" or "the last option". If the item has fewer options than the block's items it keeps all of them (a 4-option item in a 5-option block): extra options cannot be invented without changing what the check asks.
- **Alternatives:** keep 4 options always (rejected: a 2-option block would have one odd 4-option puzzle); reuse a neighbouring item's hint for the attention item (rejected: wrong puzzle, wrong source).
- **The attention item's hint:** under `per_item` aids its hint (`hint-attn-01`) is written in the style of the real hints (about letters and words) and does not tell people to read carefully or point to the answer. A "read carefully" nudge would coach the very behaviour the check measures and make the check less sensitive in aided blocks than in unaided ones.

### 2026-12-07: Drafted participant text (#68)
- **Decision:** the text of the consent, comprehension, recall, feedback, final-question, complete and screened-out steps comes from `engine/step_text.py`, written like the instructions: the same for every condition, never naming an aid, a hypothesis or an aid's source. In a between design the comprehension questions are shared by both conditions, so they must not mention the aid; a test checks every text the unaided group of `hints_demo` can see. Within designs (`strategy_demo`) a question may say that some puzzles come with a strategy. The old placeholder constant is gone; the launch guard never checked for it.
- **Why:** the unaided group must not learn that an aid exists, and every step needs real text before the screens are built.
- **Alternatives:** config fields for each text (rejected for now: more schema before anyone needs it; the config hash would change for every study); text in the web app (rejected: the engine owns what participants are told).
