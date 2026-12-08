# AGENTS.md

Instructions for AI coding agents (and people) working in this repo.

## Read first, every session
1. `PROGRESS.md`: where things stand and what is next.
2. `private/design.md`: what to build. It is the source of truth. If a task conflicts with it, stop and ask.
3. Your role file in `docs/agents/` (see below).
4. `docs/agents/WORKFLOW.md`: Git and pull request rules.

## Roles
Work in one role at a time. Say which role you are in at the start of a session.

| Role | File | Does | Does not |
|---|---|---|---|
| Architect | `docs/agents/ARCHITECT.md` | Plans a phase, writes issues and acceptance criteria, updates the design doc, writes the private phase explainer | Write feature code |
| Engineer | `docs/agents/ENGINEER.md` | Implements one issue on a branch with tests, opens a pull request | Change the design or scope without asking |
| Reviewer | `docs/agents/REVIEWER.md` | Reviews a pull request against the design and checklists, runs tests, posts the verdict as a PR comment | Fix code in the same pass (it requests changes) |

The Reviewer should be a fresh session (or subagent) that did not write the code.

## Ground rules
- Only the stack in `private/design.md` section 4. Ask before adding a dependency, framework or service.
- `engine/` has no web or database imports.
- Answer keys never reach the browser.
- No secrets, no real participant data, no real study materials, no institutional branding. All demo content is invented and flagged `is_fake` / `is_demo`.
- **Private material:** anything in `private/` (git-ignored) or outside this repo that Billy points you to (for example his research paper or private notes) is background only. Never copy its text, data, items, strategies, numbers or wording into tracked files, commits, issues or pull requests. If you are unsure whether something came from private material, ask.
- Small commits; one issue per branch; tests with every change. Merge only after the Reviewer's APPROVE, green CI and Billy's go-ahead (`docs/agents/WORKFLOW.md`).
- Plain, readable code. Billy must be able to explain every module.
- At the end of every session, update `PROGRESS.md` (keep its section structure).

## Common commands
```
uv sync                         # install Python deps
docker compose up               # api, web, db locally
uv run pytest                   # tests
(cd web && npm run e2e)         # browser test of a full session in both demo studies (needs: npx playwright install chromium)
uv run ruff check . && uv run ruff format --check .
uv run python -m cli validate config/strategy_demo.yaml   # config + materials + aids + launch guard
uv run python -m cli schema > docs/config.schema.json      # regenerate after changing engine/config.py
uv run python -m cli simulate config/strategy_demo.yaml --n 200 --aid-effect-pp 10 --seed 1 --out sim.csv  # seeded simulated participants
uv run python -m cli analyze sim.csv                       # primary analysis, bootstrap CI, with and without exclusions
uv run python -m cli analyze sim.csv --secondary           # plus the clustered logistic model (odds ratios, per participant type)
uv run python -m cli power config/strategy_demo.yaml --effect-pp 10 --n-max 120 --step 20  # power curve and smallest n for 80% (quick: 40 runs; use --reps 500 for a planning number)
uv run python -m cli power config/arms_demo.yaml --arm-effect ai_strategy=12 --arm-effect generic_tip=4 --ns 100,200,300 --reps 40  # studies with aid arms: power for the smallest declared contrast (cli simulate takes --arm-effect, cli analyze --config)
uv run python -m cli bots config/strategy_demo.yaml --n 20 # scripted bots through the API on a private SQLite database; prints labels and flags
uv run python -m cli demo-dataset --database-url sqlite:///demo_dataset.db  # shared demo dataset (simulated people + bot runs) into a NEW SQLite file; never the live database
uv run python -m cli cleanup-demo --dry-run   # count (or, without --dry-run, delete) demo-visitor sessions older than 24 hours; never live data or the shared dataset
uv run python -m cli config-reference            # regenerate docs-site/docs/config-reference.md after changing engine/config.py (CI runs it with --check)
uv run python -m cli llm-run --study strategy_demo --dry-run --show-prompts  # language-model participants: prompts and counts, no call, no key (a real run needs a key, an API and Billy's OK to spend)
uv run python -m cli llm-import --record tests/fixtures/llm_run_fake.json --config config/strategy_demo.yaml --database-url sqlite:///recorded.db  # replay a recorded run (the fixture is a FAKE model)
uv run python -m cli llm-compare --study strategy_demo --database-url sqlite:///study.db  # people next to each model group, labelled, never pooled
uv run python -m cli design-tables         # regenerate the balance tables in docs-site/docs/designs.md after changing engine/design.py or a demo config (CI runs it with --check)
# Planned (not built yet):
uv run python -m cli export config/strategy_demo.yaml --out bundle.zip
```
(`validate`, `schema`, `simulate`, `analyze`, `power`, `bots`, `demo-dataset`, `cleanup-demo`, `config-reference`, `design-tables`, `llm-run`, `llm-import` and `llm-compare` exist; the commands under "Planned" are the target interface. Update this list if they change.)

## How to create a new study (for researchers and agents)
If you are setting up a study for a researcher, follow `.agents/skills/study-setup/SKILL.md` (rules, steps, which commands to run). It is also published on the docs site; the steps below are the short version.

1. Copy a config from `config/` and edit it (design, task types, flow, checks, exclusions, analysis).
2. Add problems to `materials/` and an aid library to `aids/` (or point to existing ones). Paths in the config (`materials.problems`, `materials.aid_library`, `materials.worked_examples`) are relative to the repo root, so run commands from the repo root (or pass `--root`).
3. Run `uv run python -m cli validate config/<your_study>.yaml`; fix any errors it reports. It checks the config, that the materials and aid files exist and load, that every task type has scored items (and aids), that every hint's `item_id` exists, that each task type has a worked example when `flow.worked_example` is true, that an attention item exists (or `checks.attention_item: false`), and the launch guard.
4. Run `cli bots` and check the flow and the flags (the balance report is planned).
5. Run `cli simulate` and `cli analyze` on your config to check that the planned analysis recovers a known effect and `cli power` to choose the sample size (the researcher workspace is planned).
6. Before any real use: replace fake materials, set `mode: live` (the launch guard refuses live mode while any material is flagged fake, or while the consent or debrief is still the built-in text: set `flow.step_text.consent` and `flow.step_text.complete` to your approved wording), and complete the checklist in `docs/data_governance.md`. Real studies run on the researcher's own deployment, never on the public demo site.

## Private specs and learning material
`private/design.md` (the build spec) and `private/LEARNING_PLAN.md` are git-ignored but are working instructions: read and follow them.
All learning material for Billy is private: `private/LEARNING_NOTES.md` (per-module notes) and `private/explainers/phase-<X>.md` (one explainer per phase, written by the Architect at the end of each phase). Never commit it. See `docs/agents/WORKFLOW.md` "Learning material". Public docs (README, docs/architecture.md) may describe the app's design in your own words, but never include private notes or anything about other studies.
