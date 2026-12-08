---
name: study-setup
description: Set up a new study (a YAML config, its puzzles and its aid libraries) in this repository for a researcher, starting from a demo config, and check it with the command line tools. Use when the researcher asks to create, change or check a study config, choose a sample size or get the code to embed a study.
---

# Setting up a study

You are helping a researcher turn one of this repository's demo configs into a new study. The researcher may not program. Everything you produce is a file they can read, so keep files small and explain each change in plain words.

## What a study config is

A study is one YAML file in `config/`. It says what participants do, which puzzles and aids they get, how the conditions are balanced, which sessions are dropped from the analysis and which analysis is planned. Two more kinds of file sit beside it:

- **Puzzles** (YAML, in `materials/`): items with a prompt, options, one correct answer, a task type and the flags `is_fake`, `is_practice` and `is_attention`.
- **Aids** (JSONL, in `aids/`): one line per aid, with `aid_id`, `text`, `task_type` (or `item_id` for per-item hints), `source` and `is_fake`. `source` says who wrote the aid: `ai`, `human`, `generic` (not specific to a task) or `none`.

The app reads the config when it starts and refuses to start if anything is wrong. Paths inside a config are relative to the repository root, so run every command from there.

## Rules

These hold for the whole session. If the researcher asks you to break one, say what it would change and ask them to confirm in their own words.

1. **Never set `mode: live`** unless the researcher asks for it. A live study refuses fake materials and the built-in consent and debrief text, so switching is a decision for them (see `docs/data_governance.md`).
2. **Never remove an `is_fake` or `is_demo` flag**, and never delete the demo note, to make validation pass. If a live study needs real materials, tell the researcher to write or supply them.
3. **Never invent an aid `source`.** `human` means the aid was written by people, so use it only for text the researcher gave you. Text you write yourself is `source: ai`. A tip that fits any puzzle of a type is `generic`. Set `source_run`, `generation` and `score` to `null` unless you really have them.
4. **Ask before choosing a design.** Do not guess these, and ask them in plain words: within or between participants; whether there are several aid arms and what each is; which comparisons matter (contrasts between aid arms, declared before data); how many task types and items per block; and the planned sample size. Offer a default and say what it implies, then wait.
5. **Show the output of `cli validate` every time you run it,** the whole text, and say what it means. Do not summarise a failure as a success.
6. **Never put secrets, participant ids or allowlists in tracked files.** That covers `COMPLETION_SECRET`, database URLs, API keys, platform ids such as Prolific ids and the inline `participants.allowlist`. Keep real allowlists in a file outside the repository (`participants.allowlist_file`) and tell the researcher where it must go.
7. **Choose n with a full-size power analysis, never from a quick run.** Do not set `planned_n` or `caps.max_sessions` from a run with few repetitions. State every assumption (effect size, baseline, person SD, the shares of problem participants) and say they are the researcher's to confirm, not findings. Report the Monte Carlo uncertainty. Round n up to a multiple of the number of cells.
8. **Do not copy materials from elsewhere** that the researcher has not given you. Invented puzzles and aids you write are flagged `is_fake: true` and are for testing the setup, not for a real study.
9. **Never touch live data or secrets.** Do not start the app against a real database, deploy anything or send data anywhere. Never use a real `DATABASE_URL`, never read `.env` or any secrets file, and never run `cli completion-codes` (it prints participant ids; the researcher runs it themselves). Run `cli cleanup-demo` or `cli demo-dataset` only against a new SQLite file you created. You only edit files and run the commands below.
10. **Never commit participant data, exports, `completion-codes` output or database files** (`*.db`, `*.sqlite`), and delete simulated CSVs and `*.params.json` files you made.
11. **Do not edit the config of a study that is already collecting data** without asking. Any change alters the config hash and starts a new study record counting from zero. If the researcher confirms, bump `version`.

## Steps

1. **Ask the design questions** in rule 4. Also ask for a study id (lowercase letters, digits and underscores), a researcher-facing `title` and a neutral `participant_title`. The title participants see must not state the hypothesis.
2. **Copy the nearest demo config** from `config/` to a new name and keep the old one untouched: `strategy_demo.yaml` (within, one aid against none), `hints_demo.yaml` (between, per-puzzle hints), `arms_demo.yaml` (within, several aid arms). A between design with arms has no demo: copy `arms_demo.yaml`, set `design.type: between`, `design.condition_assignment: balanced` and `design.task_order: fixed` (the validator refuses `balanced_per_task` and a rotating task order in a between design). The conditions then come from the arms, so leave `design.conditions` and `design.aided_condition` out.
3. **Edit the config:** `study_id`, `title`, `participant_title`, `public_description`, the `design` block, the `materials` paths, `arms`, the comprehension questions, `analysis.planned_n` and `caps`. Keep `mode: demo`, and keep `design.starting_condition: balanced` (the only supported value). The field list is in `docs-site/docs/config-reference.md`, which `uv run python -m cli config-reference` generates from the code. Explanations of the parts are in `docs-site/docs/study-config.md` and `docs-site/docs/designs.md`. For the cell counts and balance of the demo configs, `uv run python -m cli design-tables` regenerates the tables in `designs.md` (you do not need to run it for a new study).
4. **Write or point to materials.** Use the existing puzzles in `materials/puzzles.yaml` or `materials/hints_puzzles.yaml` when the researcher is testing the setup. New puzzles need one correct answer, `is_fake: true` unless the researcher supplied them, an attention item, flagged `is_attention: true` and not `is_practice` (or `checks.attention_item: false`) and practice items for each task type. `uv run python -m materials.generate --seed N --out PATH` writes invented puzzles of the three demo task types. Write aids with the right `source` (rule 3). Give each arm its own library, and make every aid in a library carry the arm's `source`.
5. **Read the schema when unsure** of a field's type or limit: `uv run python -m cli schema` prints the JSON Schema of the config.
6. **Validate and show the output:** `uv run python -m cli validate config/<study>.yaml`. Fix every `ERROR` and show the new output. Read each `WARNING` to the researcher and say whether it needs a decision. Repeat until the output starts with `OK`. A file that validates is consistent, not good: the command does not judge puzzles or answer keys.
7. **Check the flow with scripted bots** (optional, local only): `uv run python -m cli bots config/<study>.yaml --n 20`. It runs on a throwaway database and prints each bot's status and quality flags.
8. **Preview what a language model would be shown** (optional, local only): `uv run python -m cli llm-run --study <study_id> --dry-run --show-prompts`. A dry run calls no model, reads no key and stores nothing; it prints the prompts and token counts. **Never run `llm-run` without `--dry-run`, and never read, ask for or print API keys or `.env`:** a real run spends the researcher's money and is the researcher's decision; they run it themselves (see the language-models docs page).
9. **Choose the sample size.** `cli power` simulates the study through the real engine. It counts sessions started only if you give it the problem-participant shares; by default it simulates no dropouts or exclusions, so its n would then be analysed sessions. Plan with the demo configs' settings and many repetitions; the `Reproduce:` comment in `config/strategy_demo.yaml` is the model.
   - One aid against none: `uv run python -m cli power config/<study>.yaml --effect-pp 10 --baseline 0.6 --person-sd-pp 8 --reps 500 --n-boot 1000 --seed 1 --inattentive 0.05 --too-fast 0.03 --quitting 0.05 --undeclared-bot 0.02 --ns 60,80,100,120,140,160,180,200`. The planning run takes about 15 to 20 minutes, so start it and tell the researcher to expect a wait.
   - Aid arms: the same options with one `--arm-effect NAME=PP` per aid arm instead of `--effect-pp` (for example `--arm-effect ai_strategy=12 --arm-effect generic_tip=4`); power is for the smallest declared contrast, with Holm's correction. Use `--reps 500` or more.
   - Ask the researcher for the effect size, baseline and shares; the numbers above are the demos' assumptions. Report the power at each n with its Monte Carlo standard error (the `mc_se` column), and pick the smallest n that reaches the target (default 80%), rounded up to a multiple of the number of cells.
   - Put `planned_n` and `caps.max_sessions` at that n, and write the assumptions and the exact command in a comment above it, as the demo configs do. The number counts sessions started.
   - A quick run (the default 40 runs, or `--reps 20`) is only for checking that the command works; never take a sample size from it.
   - To check that the planned analysis recovers a known effect: `uv run python -m cli simulate config/<study>.yaml --n 200 --aid-effect-pp 10 --seed 1 --out sim.csv` (for arms add `--arm-effect NAME=PP`), then `uv run python -m cli analyze sim.csv` (add `--config config/<study>.yaml` for arms; `--secondary` for the logistic model). Delete `sim.csv` and `sim.params.json` afterwards; they are simulated data.
10. **Validate again** after any edit and show the output.
11. **Explain how to run and embed it,** without doing it. See the next section.
12. **Report** what you changed, the final validation output, the power assumptions, every decision you asked the researcher about, and what is still theirs to do (real materials, consent and debrief text, the checklist in `docs/data_governance.md`, the move to `mode: live`).

## Running and embedding

Tell the researcher these facts; the full text is `docs/deploy.md`, section "Embedding a study".

- To run the study, its config path goes into the `STUDY_CONFIGS` setting of their copy of the app (comma-separated, relative to `STUDY_ROOT`). Real studies run on the researcher's own deployment, never on the public demo site. The app validates every configured study again at start and does not start if one fails.
- Participants open `https://<web>/s/<study_id>` with their id in the query string. The names default to `participant_id` and `experiment_id` and can be changed in `participants.id_param` and `participants.experiment_param`.
- **Prolific-style link.** In the platform's study settings the study URL is `https://<web>/s/<study_id>?PROLIFIC_PID={{%PROLIFIC_PID%}}&STUDY_ID={{%STUDY_ID%}}`, with `id_param: PROLIFIC_PID` and `experiment_param: STUDY_ID` in the config. Check the platform's own documentation for its current link and completion syntax, then set `participants.completion` to `mode: redirect` and give the `redirect_url` that the platform shows for the researcher's own study. Ask for it; never invent a completion code or URL. In `mode: code` the participant is shown a code to enter on the platform. Participants never see this setup, and the code per session needs the server's `COMPLETION_SECRET`, which belongs in the deployment's settings, not in a file you write.
- **Iframe.** `<iframe src="https://<web>/s/<study_id>?participant_id=ABC123" title="Study" width="100%" height="800" style="border:0"></iframe>`. By default the web server refuses to be framed by other sites: the embedding site's origin must be added to the `frame-ancestors` setting (see `docs/deploy.md`). Say that this is a change to their deployment that they make.
- To check the codes participants submit, the researcher (not you) can run `cli completion-codes --study <study_id> --complete-only` against their deployment. It reads the live database and secret and prints participant ids, so you must not run it.

## Keep the researcher in control

End every session by telling the researcher to read the diff of the files you changed (`git diff`, or the files themselves) and the last validation output before using the study. Offer to explain any line.
