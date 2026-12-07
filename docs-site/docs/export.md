---
id: export
title: Exporting data and analysis
slug: /export
draft_by_agent: true
---

The Export section of the study dashboard downloads one zip file with everything needed to analyse and archive a study. On a live copy it needs the researcher token.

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

**Left out on purpose:** session tokens and their hashes, completion codes (list them on the server with `python -m cli completion-codes`), the study-wide completion code and the participant allowlist of the config (replaced by a marker in the snapshot), and the puzzles' answer keys.

**Handle the files as personal data.** Free text is exported as typed and may contain personal information; a cell that starts with `=`, `+`, `-` or `@` may be read as a formula by a spreadsheet.
