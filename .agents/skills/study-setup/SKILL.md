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
7. **Choose n with a power analysis, not by feel.** Say what effect size and baseline you assumed and that these are assumptions of the researcher's to confirm, not findings.
8. **Do not copy materials from elsewhere** that the researcher has not given you. Invented puzzles and aids you write are flagged `is_fake: true` and are for testing the setup, not for a real study.
9. Do not start the app against a real database, deploy anything or send data anywhere. You only edit files and run the commands below.

## Steps

1. **Ask the design questions** in rule 4. Also ask for a study id (lowercase letters, digits and underscores), a researcher-facing `title` and a neutral `participant_title`. The title participants see must not state the hypothesis.
2. **Copy the nearest demo config** from `config/` to a new name and keep the old one untouched: `strategy_demo.yaml` (within, one aid against none), `hints_demo.yaml` (between, per-puzzle hints), `arms_demo.yaml` (within, several aid arms). A between design with arms has no demo: copy `arms_demo.yaml`, set `design.type: between`, `design.condition_assignment: balanced` and `design.task_order: fixed` (the validator refuses `balanced_per_task` and a rotating task order in a between design). The conditions then come from the arms, so leave `design.conditions` and `design.aided_condition` out.
3. **Edit the config:** `study_id`, `title`, `participant_title`, `public_description`, the `design` block, the `materials` paths, `arms`, the comprehension questions, `analysis.planned_n` and `caps`. Keep `mode: demo`. The field list is in `docs-site/docs/config-reference.md`, which `uv run python -m cli config-reference` generates from the code. Explanations of the parts are in `docs-site/docs/study-config.md` and `docs-site/docs/designs.md`. For the cell counts and balance of the demo configs, `uv run python -m cli design-tables` regenerates the tables in `designs.md` (you do not need to run it for a new study).
4. **Write or point to materials.** Use the existing puzzles in `materials/puzzles.yaml` or `materials/hints_puzzles.yaml` when the researcher is testing the setup. New puzzles need one correct answer, `is_fake: true` unless the researcher supplied them, exactly one attention item (or `checks.attention_item: false`) and practice items for each task type. `uv run python -m materials.generate --seed N --out PATH` writes invented puzzles of the three demo task types. Write aids with the right `source` (rule 3). Give each arm its own library, and make every aid in a library carry the arm's `source`.
5. **Read the schema when unsure** of a field's type or limit: `uv run python -m cli schema` prints the JSON Schema of the config.
6. **Validate and show the output:** `uv run python -m cli validate config/<study>.yaml`. Fix every `ERROR` and show the new output. Read each `WARNING` to the researcher and say whether it needs a decision. Repeat until the output starts with `OK`. A file that validates is consistent, not good: the command does not judge puzzles or answer keys.
7. **Check the flow with scripted bots** (optional, local only): `uv run python -m cli bots config/<study>.yaml --n 20`. It runs on a throwaway database and prints each bot's status and quality flags.
8. **Choose the sample size.**
   - Within or between, one aid against none: `uv run python -m cli power config/<study>.yaml --effect-pp 10 --n-max 200 --step 20`. The default of 40 runs per n is quick but uncertain by several points; for a number to plan with add `--reps 500` (minutes).
   - Aid arms: `uv run python -m cli power config/<study>.yaml --arm-effect ai_strategy=12 --arm-effect generic_tip=4 --ns 100,200,300 --reps 40` (one `--arm-effect NAME=PP` per aid arm; power is for the smallest declared contrast). Other options: `--baseline`, `--person-sd-pp`, `--target`, `--seed`; see `--help`.
   - Put the chosen `planned_n` in `analysis.planned_n` and in `caps.max_sessions`, and write the assumptions and the command you ran in a comment above it, as the demo configs do. The number counts sessions started.
   - To check that the planned analysis recovers a known effect: `uv run python -m cli simulate config/<study>.yaml --n 200 --aid-effect-pp 10 --seed 1 --out sim.csv` (for arms, add `--arm-effect NAME=PP`), then `uv run python -m cli analyze sim.csv` (add `--config config/<study>.yaml` for arms; `--secondary` for the logistic model). Delete the CSV afterwards unless the researcher wants it; it is simulated data.
9. **Validate again** after any edit and show the output.
10. **Explain how to run and embed it,** without doing it. See the next section.
11. **Report** what you changed, the final validation output, the power assumptions, every decision you asked the researcher about, and what is still theirs to do (real materials, consent and debrief text, the checklist in `docs/data_governance.md`, the move to `mode: live`).

## Running and embedding

Tell the researcher these facts; the full text is `docs/deploy.md`, section "Embedding a study".

- To run the study, its config path goes into the `STUDY_CONFIGS` setting of their copy of the app (comma-separated, relative to `STUDY_ROOT`). Real studies run on the researcher's own deployment, never on the public demo site. The app validates every configured study again at start and does not start if one fails.
- Participants open `https://<web>/s/<study_id>` with their id in the query string. The names default to `participant_id` and `experiment_id` and can be changed in `participants.id_param` and `participants.experiment_param`.
- **Prolific-style link.** In the platform's study settings the study URL is `https://<web>/s/<study_id>?PROLIFIC_PID={{%PROLIFIC_PID%}}&STUDY_ID={{%STUDY_ID%}}`, with `id_param: PROLIFIC_PID` and `experiment_param: STUDY_ID` in the config. For completion, set `participants.completion` to `mode: redirect` and give the `redirect_url` that the platform shows for the researcher's own study. Ask for it; never invent a completion code or URL. In `mode: code` the participant is shown a code to enter on the platform. Participants never see this setup, and the code per session needs the server's `COMPLETION_SECRET`, which belongs in the deployment's settings, not in a file you write.
- **Iframe.** `<iframe src="https://<web>/s/<study_id>?participant_id=ABC123" title="Study" width="100%" height="800" style="border:0"></iframe>`. By default the web server refuses to be framed by other sites: the embedding site's origin must be added to the `frame-ancestors` setting (see `docs/deploy.md`). Say that this is a change to their deployment that they make.
- To check codes that participants submit: `uv run python -m cli completion-codes --study <study_id> --complete-only`. It reads the deployment's database and secret, and its output lists participant ids, so treat it as study data and do not commit it.

## Keep the researcher in control

End every session by telling the researcher to read the diff of the files you changed (`git diff`, or the files themselves) and the last validation output before using the study. Offer to explain any line.
