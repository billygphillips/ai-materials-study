---
id: limitations
title: Limitations
slug: /limitations
draft_by_agent: true
---

This page lists what the template does not do and where its results need caution. Read it before you decide whether the template fits your study, and again before you rely on its numbers.

## When to use this

Use this page when you are choosing a tool for a study, planning a pilot, or checking what a claim in a report may rest on. Each item states the limit, the reason, and what to do about it.

## What the template is for

- **Multiple choice tasks only.** Every item has at least two options and one correct answer. Free-text answers cannot be scored, and there are no numeric, drawing or timed-reaction tasks.
- **Not a survey tool.** Questionnaires, scales, branching logic, quotas and panel management are better done in Qualtrics, oTree or a similar tool. The template can sit inside one of them ([Embedding](embedding.md)) and takes over the part with correct answers and aids.
- **No real-time group studies.** Each session is one person alone. Participants cannot interact, wait for each other or play in rounds against others.
- **Text only.** Puzzles, options and aids are plain text. There are no images, figures, formatted text or mathematical notation.
- **No accessibility audit.** The screens have not been checked by a screen-reader test or against WCAG. Do not assume they meet an accessibility standard your participants need.
- **One session per participant ID** in each study. A second start with the same ID is refused.
- **Your own aids, chosen in advance.** The app does not write aids during a study. Participants see only text you chose beforehand, and see its label (such as "Strategy"), not its source.
- **English only.** Translations of the screens are not built. The text of a study comes from its config, so you can write your own, but the app's own strings are not translated.
- **Studies are edited as files.** The dashboard shows a config and does not change it. Adding a study to a server means editing the files it loads and deploying again.

## The public site

- **It is a demo.** The public app runs in `mode: demo`. Its materials are invented, its participants are simulated people and labelled scripted bots, and visitors' test sessions are not research data.
- **Visitor sessions are deleted** once they are more than 24 hours old. The shared demo dataset of simulated people and bots stays, and every visitor sees the same dataset.
- **Real studies run on your own copy**, set to `mode: live`, where a launch guard refuses invented materials and the built-in consent and debrief text. See [Self-hosting your own copy](self-hosting.md). Never run real participants on the demo site.
- **The demo materials are invented.** Puzzle accuracy, effect sizes and sample sizes shown there say nothing about real tasks or real aids.
- **Language models never run on the public site.** The demo does not call a model provider.

## Data quality

- **Bot detection is probabilistic.** The checks (a failed attention item, answers that are too fast, timing that is too uniform, a filled hidden field, paste events and tab switches) give a score. A flag is a hint: a determined bot can pass and a real person can be flagged.
- **The thresholds are not validated on real participants.** They are defaults. Pilot, look at the flagged sessions, and set the exclusion rules before data collection. The live-mode set is stricter than the demo's, and flags more people by mistake.
- **Simulation is only as good as its assumptions.** The power curve and the Results section use an effect size, a baseline accuracy and a spread between people that you choose. If they are wrong, so is the answer. The quick default runs of `cli power` are uncertain by several percentage points; use more simulated studies for a number you will plan with.

## Language models as participants

- **Text, not screens.** A model reads the text of each step and does not see layout, buttons or the scratch pad. A model's result describes that model with those settings and that prompt, not people.
- **Response times are not comparable.** They measure how long a provider took to answer. The timing checks are written for people and will flag models.
- **It runs from your machine**, with your key, and costs money; the runner has caps. Models change behind the same name, so record the date and the exact model.
- **No dashboard comparison yet.** The comparison of people with models is on the command line (`cli llm-compare`).

## Running it

- **One instance.** The app is designed to run as a single process on one machine. The rate limits (session starts, simulations, reads) are held in memory, per process, and reset when it restarts. They would not be shared between several instances.
- **No guarantee of uptime.** A single machine is a single point of failure. Make backups of the database and test restoring them.
- **One researcher token.** A live copy has no user accounts; anyone with the token sees the studies list and the data.
- **Browser storage in frames.** When a study is embedded in another site, some browsers block storage for the framed page. The study still runs, but a reload may lose the session, and the server then refuses a second session for the same participant ID. Test in the browsers your participants use ([Embedding](embedding.md)).
- **Your hosting provider may log addresses.** The app stores no IP addresses in its database and writes no per-request log, but the rate limiter holds each caller's address in memory for up to an hour. A provider or proxy in front of it may log addresses too. Check its retention.
- **Free text can hold personal data.** The scratch pad, the recall question and the final question (about help from outside the page, in the demo) accept whatever a participant types, and the export includes it. Treat the export as personal data.
- **Data stays until you delete it.** On a live copy the app never deletes study data, and there is no tool to delete one participant's data: it takes work in the database. Retention and deletion requests are your responsibility.

## Not covered by the template

Ethics approval, consent and debrief wording, the legal basis for the data you keep, recruitment and payment are yours to arrange. See [Self-hosting your own copy](self-hosting.md) and the [data governance page](https://github.com/billygphillips/ai-materials-study/blob/main/docs/data_governance.md).
