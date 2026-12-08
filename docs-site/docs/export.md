---
id: export
title: Exporting data and analysis
slug: /export
draft_by_agent: true
---

The Export section of the study dashboard downloads one zip file with everything needed to analyse and archive a study. On a live copy it needs the researcher token and covers every session of the study. On a demo copy it is open to everyone, so it contains only the shared demo dataset (simulated people and labelled bots), never other visitors' sessions.

| File | What it holds |
|---|---|
| `sessions.csv` | One row per session: participant type, status, quality verdict, exclusion reasons. |
| `responses.csv` | One row per recorded step; scored items have a `correct` value. |
| `events.csv` | Browser events (paste, copy, blur, visibility) that the config asked to log. |
| `data_dictionary.md` | Every column of the three files, with type and meaning, generated from the code's field descriptions. |
| `config_snapshot.json`, `config_hash.txt` | The config and its SHA-256 hash. |
| `analysis_plan.md` | The planned analyses and the exclusion rules. |
| `provenance.json` | What produced the bundle, session counts and a hash for each file. |
| `README.txt` | What each file is and what to check before analysing. |

**Participant types are never pooled.** Filter on `participant_type` before analysing: people, demo visitors, scripted bots and language-model agents are different groups.

**Studies with aid arms.** `responses.csv` has `arm` (the block's arm, `no_aid` when unaided) beside `aid_source`. `sessions.csv` has `arm` (between-subjects designs: the participant's arm) or `arm_by_task` (within-subjects designs: `task_type=arm` pairs in block order). `analysis_plan.md` lists the arms with their declared sources, the planned comparisons (each aid arm against no aid, plus the contrasts declared in the config) and the correction: Holm's method over all planned comparisons together, per participant type. The 95% confidence interval is not adjusted for the number of comparisons; a comparison is significant when its Holm-adjusted p-value is below 0.05.

**Left out on purpose:** session tokens and their hashes, completion codes (list them on the server with `python -m cli completion-codes`), the study-wide completion code, the participant allowlist (inline or the path of its file) and the comprehension-check answers of the config (replaced by a marker in the snapshot), and the puzzles' answer keys.

**Handle the files as personal data.** Free text is exported as typed and may contain personal information; a text cell that starts with `=`, `+`, `-`, `@`, a tab or a carriage return gets a leading apostrophe in the export so a spreadsheet does not read it as a formula. All files are UTF-8.
