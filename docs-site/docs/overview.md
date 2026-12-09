---
id: overview
title: Overview
slug: /overview
---

StudyRig is a template for experiments where participants answer tasks that have a single correct answer, either alone or helped by an aid. An aid is text displayed beside the tasks: a strategy, a hint or a solved example. Every aid carries a source (AI-written, human-written or generic), and that source is stored with each answer, so a study can compare aids from different sources as well as aid against no aid.

A study is defined by one config file. The template then balances the conditions, runs the participant sessions, records the data, flags sessions that look odd, runs the planned analysis on simulated participants so you can test it before launch, summarises the sessions you collect and exports the data. The study dashboard has six sections (Setup, Design, Data, Results, Power and Export) and a guided tour of 11 steps. The sections below take the questions that come up first, one at a time. Language models can take part as well as people; the third question says how.

Built with AI coding assistants; the author directed and reviewed the work.

## Is this where I run my study?

No. These pages explain the template. The app is a separate website, and the public copy at [ams-web-rqvg.onrender.com](https://ams-web-rqvg.onrender.com) runs in `mode: demo`. Its studies use invented puzzles and invented aids, its participants are simulated people and labelled scripted bots, and a session started by a visitor is deleted once it is more than 24 hours old (a cleanup runs every 15 minutes). The shared demo dataset of simulated people and labelled bots is not deleted. The public copy has two studies, `strategy_demo` (a within design) and `hints_demo` (a between design). A third, `arms_demo`, which compares two aids and no aid, is in the repository but is not on the public copy.

To try the dashboard, open the [demo study's dashboard with its guided tour](https://ams-web-rqvg.onrender.com/studies/strategy_demo/design?tour=1).

To run a real study you need your own copy of the app, set to `mode: live`. A live study refuses to start while it uses the built-in demo consent or debrief text or materials flagged as invented. See [Self-hosting your own copy](self-hosting.md) and the [Quick start](quick-start.md).

## How much programming do I need?

There are three levels.

1. **A standard study needs no programming.** The work is editing a text file and running a check:
   1. Copy one of the demo configs in the repository's `config/` folder. Each has a comment on most settings.
   2. Change the title, the tasks, the aids and the settings. The [config reference](config-reference.md) lists every field.
   3. Check the file with `uv run python -m cli validate config/my_study.yaml`. It prints the field that is wrong and why, or "OK" with the config's hash.
   4. Add the file to your copy's `STUDY_CONFIGS` list and start the app.

   A coding agent can edit the file and run the check with you; the page [Setting up a study with a coding agent](coding-agent.md).
2. **Running your own copy needs some technical help, once.** On your own computer it needs Docker (`docker compose up --build`). On a server it needs a hosting account such as Render, or your institute's IT. Adding a study on a server means changing the config files the server loads and deploying again.
3. **Anything the config cannot express needs Python.** That covers a different answer format or a new analysis, which means changing the engine or the `analysis/` code.

## Can I test language models as well as people?

Yes, from your own machine. A local command (`python -m cli llm-run`) takes a study through the agent route with a model from Anthropic or from any provider that speaks the Chat Completions format (OpenAI, OpenRouter, or a local server such as Ollama). The model sees the same tasks and aids as text, the server scores its answers, and its sessions are labelled `llm_agent` with the model and settings, never pooled with people's. `llm-import` replays a recorded run into a private SQLite database file (use a new one; it refuses other databases and live studies), and `llm-compare` shows people next to each model group, labelled and never pooled. The public site never calls a model provider. A result describes that model and those settings, not people. See [Testing language models as participants](llm-participants.md) for providers, caps, costs, keys and limits.

You can also run people, and you can test the pipeline with simulated people and scripted bots. Those are not a substitute for real participants or for models.

## Will it run my design?

It runs two designs. In a **within** design every participant solves one block per task type, and which task types get the aid is balanced across participants (the order of blocks follows a Latin square). In a **between** design each participant gets one condition. With **aid arms** one study compares several aids against each other and against no aid, with the comparisons you care about declared in the config before data collection. Before launch, the Design section lists the counterbalancing cells and a balance report computed from the cells themselves (how often each task type is aided and where in the order). It does not describe how real sessions fill them.

```yaml
design:
  type: within
  task_types: [truth_chain, swap_tracking, order_deduction]  # one block each
  task_order: latin_square
```

Limits:

- **Tasks are multiple choice only.** An item has at least two options and one correct answer. Free-text answers cannot be scored.
- One session is allowed per participant ID in each study.
- It is not a survey tool and it does not run live group sessions.

## Where do the aids come from?

From files you supply: a file of aids with a source of `ai`, `human` or `generic`, one library per arm when you compare several. The app does not write aids during a study, so each participant sees only text that was chosen beforehand. Participants see only the aid's label, such as "Strategy", and not its source. The source and the arm are stored with each response and appear in the dashboard and the export. The aids in the demo are invented and flagged as such.

## How are answers scored?

Scoring happens on the server. A session's answer keys are held there and never sent to the browser. The items, the aids and the order of a session are fixed when it starts, so reloading the page does not change them. Practice items and the attention item are never part of the score.

## What is recorded, and how does it fit preregistration and ethics review?

Per session, the database holds the participant ID and experiment ID from the study link, the participant type, the counterbalancing cell, the random seed, status and timestamps, and the commit of the code that ran it. For each answered step it holds the chosen option, whether it was correct, the time taken, and the aid shown with its source and arm. It also holds the scratch-pad and recall text if the study records them, and the browser events the config lists under `checks.log_events` (paste, copy, tab switches). Nothing else about the browser is stored.

The app does not store names, email addresses or IP addresses. It keeps the caller's address in memory for a short time to limit how often one address can start a session, and never writes it to the database. Your hosting provider may keep its own logs with addresses; check its retention. The study data above is held in the database that your copy uses. On the public demo that is a managed Postgres database on Render in Frankfurt, and the data is invented. A live study's data is never deleted by the app: its retention is your responsibility. The full list is in [`docs/data_governance.md`](https://github.com/billygphillips/studyrig/blob/main/docs/data_governance.md) in the repository, and the [Data governance](data-governance.md) page here is a stub.

For preregistration, the config fixes the planned analysis and the exclusion rules. Each session keeps the hash of its config, and the hashes of the problem, aid and worked-example files, so a deposited config can be matched to the sessions that ran under it. The export includes the plan as `analysis_plan.md`. The template does not replace ethics approval: you supply the consent and debrief text, the legal basis, the retention period and a way for participants to ask for deletion.

You can also restrict a study to the participant IDs you recruited (`participants.allowlist` or `allowlist_file`). Other IDs are refused when they try to start.

## How many participants do I need?

Plan the sample size by simulating participants with an effect of the size you expect. In the Results section you choose an effect size and generate simulated participants, and the page shows whether the planned analysis recovers the effect, with a 95% confidence interval. The Power section shows a power curve for the planned analysis: the share of simulated studies that find the effect at each sample size, with a band for the simulation's own error. For your own study you make the curve with `uv run python -m cli power config/my_study.yaml`. Its quick defaults (40 simulated studies per size) are uncertain by about 8 percentage points at one standard error (a 95% band is about ±16 points), so use `--reps 500` or more for a number to plan with.

The simulation rests on assumptions you choose: how large the effect is, how accurate people are without the aid, and how much people differ. If they are wrong, the answer is wrong. The demo's numbers apply to invented puzzles only.

## How do I recruit participants?

A study has a link of the form `https://<your app>/s/<study_id>?participant_id=<ID>`. You can send it directly, put it behind a platform's study link (the names of the ID parameters are set in the config; see [Running a study on Prolific](prolific.md)), or embed it in another page ([Embedding](embedding.md)). At the end a participant sees a completion code, or is sent on to an address you set. A code is either one per session or one for the whole study. `uv run python -m cli completion-codes --study my_study --complete-only` lists the per-session codes so you can compare them with what participants submitted. Participants never see the dashboard.

A study stops at its session cap (`caps.max_sessions`) and limits how many sessions one address can start per hour.

## How do I know the data is good?

Each session is checked for six things: a failed attention item, answers that are too fast, timing that is too uniform, a hidden field that was filled in, paste events and tab switches. The last two exist only if the config logs those events. Each flag adds its own weight to a bot flag score. Nothing is blocked while the participant takes part. The exclusion rules in your config, set before data collection, decide who is left out of the analysis. The Data section summarises the sessions you collect (on a demo copy it shows only the shared demo dataset): how many are kept and excluded, the reasons, and the accuracy of the kept sessions. The Results section shows the planned analysis, with and without the exclusions, on simulated participants, as a check before launch.

Bot detection is probabilistic. A flag is a hint, not proof: a determined bot can pass, and a real person can be flagged. The thresholds are defaults that have not been measured on real participants, so check them in a pilot. A live study uses a stricter set than the demo, which flags more sessions and also more people by mistake.

## What do I get out?

The Export section downloads one zip file: the sessions, responses and events as CSV files, a data dictionary, the config with its hash, the analysis plan, a provenance file with a hash of each file, and a README. People, simulated people, scripted bots and language-model runs are different groups, so filter on `participant_type` before analysing. The export holds participant IDs and free text, so treat it as personal data. See [Exporting data and analysis](export.md).

## What will participants see?

The steps your config switches on, in this order: consent, instructions, practice puzzles with feedback, a comprehension check, and then one block per task type. In an aided block the aid is shown before the block, beside each puzzle or both, as the config sets, and a worked example can follow it. The puzzles come with a scratch pad, which the config can switch off. A recall question and feedback can come after each block, and final questions come at the end, and the session ends with a debrief and the completion code. In the demo, an **Explain mode** switch opens a panel that says what each step is for and what it records. It is always off in a live study. On the demo's list of studies, **Preview as participant** starts a session. See [What participants see](participant-view.md).

## What does it cost, and who runs it?

The code is free to copy and comes under the MIT licence. Running it on your own computer costs nothing beyond the computer. On Render the setup in `render.yaml` is a paid web service for the API, a paid Postgres database and a free static site; Render sets and changes its prices, so check its pricing page. [`docs/deploy.md`](https://github.com/billygphillips/studyrig/blob/main/docs/deploy.md) lists the plans and the setup steps. An institute server has no hosting fee and needs someone to maintain it. Participant payments, for example on a recruitment platform, are separate. The party that hosts a copy operates it and holds its data.
