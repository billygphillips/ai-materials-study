---
id: study-config
title: Setting up a study from a config file
slug: /study-config
draft_by_agent: true
---

A study is one YAML file. It says what the participants do, which puzzles and aids they get, how the conditions are balanced, which sessions count and which analysis is planned. The template reads the file when the app starts, checks it together with the files it points to, and refuses to start if anything is wrong. This page walks through the file, the material files beside it, the check you run on your own computer and the hash that identifies each version of a config.

:::note
This is a draft written by an agent. Every field is listed on the [config reference](config-reference.md); this page explains how the parts fit together and does not repeat the tables.
:::

## When to use this

Use this page when you copy one of the demo configs to start your own study, or when `cli validate` prints something you do not understand. For what the designs do, see [Designs and counterbalancing](designs.md). To let a coding agent do the editing, see [Setting up a study with a coding agent](coding-agent.md).

## What the config defines

| Section | What it decides | Reference |
| --- | --- | --- |
| top level | Study id, version, the researcher-facing title, the title participants see, `mode`, `explain_mode`, the number of practice puzzles | [top level](config-reference.md#top-level) |
| `design` | Within or between, the task types, items per block, task order | [design](config-reference.md#design) |
| `materials` | The three files (puzzles, aids, worked examples), how an aid is shown, labelled and picked | [materials](config-reference.md#materials) |
| `arms` | Optional: several aids compared in one study | [arms](config-reference.md#arms) |
| `flow` | Consent, the comprehension check, the worked example, the scratch pad, feedback, final questions, optional step text | [flow](config-reference.md#flow) |
| `checks` | Attention item, minimum seconds per item, honeypot field, recorded browser events | [checks](config-reference.md#checks) |
| `caps` | Maximum sessions and session starts per address per hour | [caps](config-reference.md#caps) |
| `participants` | How participants are identified, who may start, what they see at the end | [participants](config-reference.md#participants) |
| `exclusions` | Rules for dropping sessions from the analysis, fixed before data collection | [exclusions](config-reference.md#exclusions) |
| `analysis` | The planned primary and secondary analyses and the planned number of sessions | [analysis](config-reference.md#analysis) |

Unknown fields are errors, so a misspelt setting is caught and not silently ignored. Settings you leave out take the default shown in the reference. Comments in the file are free: they do not change anything, and the demo configs use them to explain each choice.

## The files a config points to

Three paths in `materials` point to files. All paths are relative to the repository root, so run commands from there, or pass `--root` to `cli validate`.

- **Puzzles** (`materials.problems`): a YAML file with one key, `items`, a list. Each item has an id, a task type, the prompt, the options (lettered A, B, C, ... in order, with different texts), the correct answer, a difficulty, a seed and generator version, and three flags: `is_fake`, `is_practice` and `is_attention`. The answer key stays on the server. Every task type of the design needs at least `items_per_block` scored items, `practice_items` practice items must exist for the design's task types, and `checks.attention_item: true` needs one attention item.
- **Aids** (`materials.aid_library`): a JSONL file, one JSON object per line. An aid has an id, the text, a task type, a `source` (`ai`, `human`, `generic` or `none`), an `is_fake` flag and optional `source_run`, `generation`, `score` and `item_id`. An aid without `item_id` is general and applies to every puzzle of its task type (a strategy). An aid with an `item_id` belongs to one puzzle (a hint). `materials.aid_selection` must match: `random_within_task` picks one general aid per aided block, and `per_item` needs an aid for every scored puzzle and, when there is an attention item, for that item too. The source is recorded with every answer and is never shown to participants.
- **Worked examples** (`materials.worked_examples`): a YAML file with one solved example per task type, used when `flow.worked_example` is `true`. An example must not be one of the study's puzzles.

The files are checked against each other, not only one by one: an aid whose task type differs from the puzzle it names is an error, and so is a task type with no aids.

Annotated and abridged from `config/strategy_demo.yaml` (some lines left out, comments rewritten), which uses all three files:

```yaml
design:
  type: within
  task_types: [truth_chain, swap_tracking, order_deduction]  # one block each
  items_per_block: 2
  task_order: latin_square

materials:
  problems: materials/puzzles.yaml                # puzzles, is_fake: true
  aid_library: aids/demo_strategies_v1.jsonl      # strategies, no item_id
  worked_examples: materials/worked_examples.yaml # one per task type
  aid_kind: strategy_text      # only a note for you; participants never see it
  aid_display: both            # an aid step before the block and text beside each puzzle
  aid_label: "Strategy"        # the word participants see
  aid_selection: random_within_task
```

### Aid arms and contrasts

With an `arms` block the study compares several aids. Each arm has its own aid library and a declared `source`, and `materials.aid_library` is left out. Every aid in an arm's library must carry the same source as the arm (otherwise the label and the recorded data could disagree), and aid ids must be unique across all libraries. `include_no_aid: true` adds an arm without an aid, named `no_aid`. Each aid arm is compared with `no_aid` by the planned analysis. Comparisons between two aid arms are written in `arms.contrasts` before any data exist, and the analysis computes those and nothing else, with Holm's correction over all of them. Participants see the shared `materials.aid_label` unless you set a `label` on an arm; a label that differs can tell participants where an aid came from, and `cli validate` warns about it. How the arms rotate over the task types is on [Designs and counterbalancing](designs.md#aid-arms).

Annotated and abridged from `config/arms_demo.yaml` (two aids and no aid, within design):

```yaml
arms:
  include_no_aid: true
  aid_arms:
    - name: ai_strategy
      aid_library: aids/demo_strategies_v1.jsonl
      source: ai
    - name: generic_tip
      aid_library: aids/arms_demo_tips_v1.jsonl
      source: generic
  contrasts:               # declared before any data; each aid arm against no_aid is automatic
    - {a: ai_strategy, b: generic_tip}
```

Fields are in the reference for [`arms`](config-reference.md#arms), [`arms.aid_arms[]`](config-reference.md#arms-aid-arms) and [`arms.contrasts[]`](config-reference.md#arms-contrasts), and the cross-field rules are under [Rules across fields](config-reference.md#rules-across-fields).

## Steps

1. Copy the demo config nearest to your design from `config/` (`strategy_demo.yaml` for a within design, `hints_demo.yaml` for a between design with per-puzzle hints, `arms_demo.yaml` for several aids) to a new name.
2. Change `study_id`, `title` and `participant_title`, then the design, the materials, the flow and the analysis. Point `materials` at your own files.
3. Check the file with [`cli validate`](#checking-a-config-with-cli-validate) until it prints `OK`.
4. Add the file to the `STUDY_CONFIGS` setting of your copy of the app (a comma-separated list of paths, relative to `STUDY_ROOT`) and start it. Every configured study is validated again at start-up, and the app does not start if one fails. See [Self-hosting your own copy](self-hosting.md).

## Checking a config with `cli validate`

```bash
uv run python -m cli validate config/my_study.yaml
```

The command reads the config, then the puzzle, aid and worked example files it names, and runs the same checks the app runs at start-up and when a session begins. It prints one line per problem and exits with status 1 if there is any error, and 0 otherwise. A line starting `WARNING` does not fail the check. A valid file prints `OK`, the study id and the first 12 characters of the config hash.

```text
$ uv run python -m cli validate config/strategy_demo.yaml
OK  strategy_demo  hash 9e181d279e85
```

Problems come in two groups. A problem in the config itself stops the check there, because the files cannot be found without a valid config. Once the config is valid, every other problem is reported in the same run: design problems, unreadable files, mismatches between the files and the config, and the launch guard.

**1. The config itself.** Each line names the field path and what is wrong. A misspelt field and a value out of range are both reported in one run. The files are not opened until the config is valid.

```text
$ uv run python -m cli validate config/my_study.yaml
ERROR  config/my_study.yaml: design.items_per_block: Input should be greater than or equal to 1
ERROR  config/my_study.yaml: design.task_ordr: Extra inputs are not permitted
```

**2. A file that cannot be read or parsed.** (This and the next group appear together with design problems in one run, as shown below.) The message names the file, and for a JSONL file the line and field. A wrong relative path gets a hint.

```text
$ uv run python -m cli validate config/my_study.yaml
ERROR  /path/to/repo/aids/demo_strategies_v2.jsonl: cannot read file: No such file or directory
ERROR    (paths in a config are relative to the repo root: run from there or pass --root)
```

```text
$ uv run python -m cli validate config/my_study.yaml
ERROR  /path/to/repo/aids/my_aids.jsonl: line 3: source: Field required
```

**3. The files against the config and each other.** For example, a task type that has no aids (here an aid file in which the `swap_tracking` aids were renamed):

```text
$ uv run python -m cli validate config/my_study.yaml
ERROR  aids/my_aids.jsonl: no aids for task_type 'swap_tracking'
```

With arms, an aid whose source is not the arm's declared source is reported once per aid:

```text
ERROR  aids/demo_strategies_v1.jsonl: aid 'strat-tc-01' has source 'ai' but arm 'ai_strategy' declares source 'human'
```

All of these are reported together once the config is valid. For a copy of `strategy_demo` with an unsupported `starting_condition`, a missing aid file and `items_per_block: 50`:

```text
$ uv run python -m cli validate config/my_study.yaml
ERROR  config/my_study.yaml: design: only starting_condition: balanced is supported (got aided); the starting condition follows from task order and aid pattern
ERROR  /path/to/repo/aids/demo_strategies_v2.jsonl: cannot read file: No such file or directory
ERROR    (paths in a config are relative to the repo root: run from there or pass --root)
ERROR  materials/puzzles.yaml: task_type 'truth_chain' has 12 scored items but items_per_block is 50
ERROR  materials/puzzles.yaml: task_type 'swap_tracking' has 12 scored items but items_per_block is 50
ERROR  materials/puzzles.yaml: task_type 'order_deduction' has 12 scored items but items_per_block is 50
```

Design problems are reported as `design: ...` (see [the list of unsupported combinations](designs.md#combinations-that-are-not-supported)), and in a live study the launch guard adds the lines shown below.

The exact wording of a message can change between versions. The command checks that the files agree with the config; it does not check that your puzzles are good or that the answer keys are right.

## The config hash

Each config has a hash: a SHA-256 of the settings after they have been read and filled with defaults, written to JSON with sorted keys. `cli validate` prints its first 12 characters. The hash is stored with every session, so a session always says which config produced it. The app keeps one study record for each study id and hash, with its own session counter: the same config again reuses the record, and a config with a different hash is a new record.

What does **not** change the hash (tested on `strategy_demo`, hash `9e181d279e85`):

- comments, blank lines and spacing in the file;
- the order of keys;
- writing out a setting that has its default value, or leaving one out.

What **does** change it:

- any other setting, including `version`, `explain_mode`, the consent wording, `items_per_block` and the order of the `task_types` list.

The hash covers the config file but not the files it points to. The API reads the puzzle, aid and worked example files once, when it starts, and keeps them in memory keyed by each file's hash, so editing a file while the API runs changes nothing until you restart it. Each session also stores the SHA-256 of the puzzle file, the aid library (one hash over all libraries, with the arm names, for a study with arms) and the worked example file it used, that is, of the copy the API read when it started. An allowlist kept in `participants.allowlist_file` is outside the hash as well: the path is in the config and its contents are not; the app stores a hash of the list.

:::caution
Editing a config after participants have started gives a new hash and so a new study record that starts counting sessions at zero. Sessions already collected keep the hash they began with, and the Data section of the dashboard says so when the stored sessions carry more than one hash. Decide the config before you open the study. If you must change something, change `version` too, so that the two versions are easy to tell apart.
:::

## Demo and live mode

`mode` is `demo` unless you set it to `live`. A demo study may use invented materials and the built-in consent and debrief text, lets a visitor to a between design pick their own condition, and may switch on explain mode. A live study is for real participants and refuses these:

- the built-in consent and debrief text: set `flow.step_text.consent` (when `flow.consent` is on) and `flow.step_text.complete`, neither containing the demonstration note;
- materials flagged `is_fake: true`: puzzles, aids (in every arm's library) and worked examples;
- a participant choosing their condition;
- explain mode, which is switched off and reported as a warning.

A live copy of the app also needs the environment variable `COMPLETION_SECRET` to start a live study and `RESEARCHER_TOKEN` before anyone can open the dashboard (both are explained in the reference). A live study also counts every allocated session towards `caps.max_sessions`, including abandoned ones, and flags quality problems with a stricter profile than a demo does, so the same `bot_flag_score_at_least` excludes more sessions. The full list, with the field each note belongs to, is [Live mode at a glance](config-reference.md#live-mode-at-a-glance) in the reference. This is what a live check prints for `strategy_demo` with `mode: live`:

```text
$ uv run python -m cli validate config/my_study.yaml
WARNING  config/my_study.yaml: explain_mode is true but mode is live; explain_mode was forced to false
ERROR  launch guard: mode is live but the consent text is still the built-in default; set flow.step_text.consent to the consent wording your ethics board approved
ERROR  launch guard: mode is live but the debrief text is still the built-in default; set flow.step_text.complete to your approved debrief wording
ERROR  launch guard: mode is live but materials/puzzles.yaml contains fake items (is_fake: true); replace them with real materials
ERROR  launch guard: mode is live but aids/demo_strategies_v1.jsonl contains fake aids (is_fake: true); replace them with real aids
ERROR  launch guard: mode is live but materials/worked_examples.yaml contains fake worked examples (is_fake: true); replace them with real ones
```

The guard checks that the materials are not flagged as invented. It cannot tell whether your consent wording was approved or your puzzles are suitable.
