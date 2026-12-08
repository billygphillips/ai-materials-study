---
id: study-dashboard
title: Using the study dashboard
slug: /study-dashboard
draft_by_agent: true
---

The study dashboard is the researcher's view of one study. It has six sections in a sidebar: Setup, Design, Data, Results, Power and Export. This page goes through them in the order a study is usually prepared: check the setup, look at the design, plan the sample size, try the analysis on simulated data, watch the data come in, and export it.

:::note
This is a draft written by an agent. The descriptions are checked against the dashboard's code; the screenshots are taken by a script (`web/scripts/docs-shots.mjs`) from the demo study `strategy_demo` running on a local copy.
:::

:::caution
Everything in the screenshots is a demonstration. The puzzles and strategies are invented. The sessions in the Data section are simulated people and scripted bots from the shared demo dataset, plus any demo visitors; no real person took part. The Results numbers are simulated on request and say nothing about real people.
:::

## When to use this

Use the dashboard before you collect data (to check the config, the design and the planned analysis), while you collect it (to see counts and exclusions), and when you finish (to download everything). The config itself is edited as a file, not in the dashboard: see [Setting up a study from a config file](study-config.md).

Each section below has a link that opens the live demo with the guided tour at the matching step. The tour is an 11-step box inside the page; it opens by itself the first time Design or Results is shown in a browser tab, and "Restart guided tour" in the sidebar starts it again.

## 1. Setup

![The Setup section of the dashboard](@site/static/img/walkthroughs/dashboard/setup.jpg)

Setup shows the study as its config defines it: version, mode (demo or live), the aid and how it is shown, the materials, the limits on sessions, the exclusion rules, the quality checks, the planned analysis, the number of items and aids per task type, and the participant flow in order. It also shows the result of the same checks as the command line tool `cli validate`, worked out once for the config and the materials files the server loaded (not on every page load, and not counted against the read limit), and shows the config hash. Every session records the hash of the config it was started with, so the hash ties each row of data to an exact config.

You need it before launch, to see that the checks pass and that the flow is what you meant, and later, to confirm which version of the config the data belong to. For a study with aid arms it also lists each arm with its source, its label and the planned comparisons.

[Open Setup in the demo with the tour (step 8)](https://ams-web-rqvg.onrender.com/studies/strategy_demo/setup?tour=8)

## 2. Design

![The Design section of the dashboard](@site/static/img/walkthroughs/dashboard/design.jpg)

Design shows how participants are assigned. Each participant gets one counterbalancing cell, which fixes the order of the task types and which condition each is shown in, and cells are given out in turn. The section lists every cell and then a balance report counted by the engine: how often each task type is aided and in which block position. Equal counts mean that no task type is tied to the aid or to an early position. The page [Designs and counterbalancing](designs.md) explains how the cells are built.

You need it before launch: unequal counts would bias the comparison, so read the balance report before collecting data.

[Open Design in the demo with the tour (step 1)](https://ams-web-rqvg.onrender.com/studies/strategy_demo/design?tour=1)

## 3. Data

![The Data section of the dashboard](@site/static/img/walkthroughs/dashboard/data.jpg)

Data counts the sessions collected so far, by kind of participant and by status (in progress, complete, screened out), with how many are excluded and how many kept. The kinds of participant (people, demo visitors, scripted bots, language-model agents, simulated people) are always counted on their own and never pooled. A second table says why sessions were excluded or flagged, by exclusion rule or quality flag (one session can match several). A third shows accuracy by condition and task type for the kept sessions, with 95% intervals. No participant identifiers appear on the page.

You need it while a study is running, to see how many usable sessions you have and which rules remove the most. Excluded sessions stay in the export.

:::tip
On the demo, this page and the export are limited to 30 reads an hour from one address (the default setting `reads_per_hour`). The limit is shared by the two, over a rolling hour; the Setup page is not part of it. On a live copy, a request with a valid researcher token is not limited per address (only one data page or export is prepared at a time). Past it the Data page says: "This dashboard has had too many data requests from your connection in the last hour. Try again later."
:::

[Open Data in the demo with the tour (step 9)](https://ams-web-rqvg.onrender.com/studies/strategy_demo/data?tour=9)

![The Data section with the guided tour open on the Data step](@site/static/img/walkthroughs/dashboard/tour-data.jpg)

## 4. Results

![The Results section after pressing Generate](@site/static/img/walkthroughs/dashboard/results.jpg)

Results shows the planned analysis run on **simulated** participants. You choose the size of the effect to put into the simulated people and press Generate. The page then shows what the analysis estimated, with a 95% confidence interval, with and without the study's exclusion rules, next to the effect that was put in (a dashed line). It then shows the result per kind of participant and the accuracy by condition and task type. If the analysis is sound, the interval usually covers the effect you put in. Nothing is stored.

You need it before launch, to check that the analysis recovers an effect of the size you expect. Collected sessions are summarised in Data, not here.

[Open Results in the demo with the tour (step 4)](https://ams-web-rqvg.onrender.com/studies/strategy_demo/results?tour=4)

On this step the tour waits for you to press Generate before Next is allowed.

## 5. Power

![The Power section of the dashboard](@site/static/img/walkthroughs/dashboard/power.jpg)

Power is the chance that a study of a given size finds an effect that is really there. The section shows the stored power curve for the study (power against the number of sessions, with the simulation's own error as a band), the planned number of sessions as a dashed line, and the assumptions that went into the simulation, with the command that reproduces the curve. A small form can run a rough check on the server: a few values of n, a few simulated studies per n, one run at a time and a few runs an hour from one address. It is a rough check and not a basis for a sample size.

You need it when you choose how many sessions to plan, and when you change the design or the effect you expect. The assumptions are assumptions, not findings.

[Open Power in the demo with the tour (step 10)](https://ams-web-rqvg.onrender.com/studies/strategy_demo/power?tour=10)

## 6. Export

![The Export section of the dashboard](@site/static/img/walkthroughs/dashboard/export.jpg)

Export downloads one zip file: `sessions.csv`, `responses.csv` and `events.csv`, a data dictionary, the config with its hash, the analysis plan, a provenance file and a README. It leaves out session tokens, completion codes, the study-wide completion code and allowlist from the config, and the answer keys. The file contains the participants' own answers and ids, so handle it as personal data. See [Exporting data](export.md) and the [data dictionary](data-dictionary.md).

You need it when data collection is over, or any time you want to analyse the sessions outside the template.

[Open Export in the demo with the tour (step 11)](https://ams-web-rqvg.onrender.com/studies/strategy_demo/export?tour=11)

## Studies with aid arms

A study can compare several aids at once (aid arms, in the config). The sections change in these ways: Setup lists each arm with its source, label and the planned comparisons; Design adds the arm of each block, an arm rotation table and arm balance; Results simulates one true effect for each aid arm and shows each comparison with its 95% interval, the Holm-adjusted p and the decision; Data shows accuracy per arm and type; Export adds `arm` or `arm_by_task` to `sessions.csv` and the arms and planned comparisons to `analysis_plan.md`.

![The Design section of the arms demo study](@site/static/img/walkthroughs/dashboard/arms_demo-design.jpg)

The arms demo, `arms_demo`, is not part of the public demo; run it locally to see these screens.

## On a phone

The dashboard works on a narrow screen: the sidebar becomes a row of links above the content, and wide tables and charts scroll inside their own box instead of moving the whole page.

![The Design section on a 390 pixel wide screen](@site/static/img/walkthroughs/dashboard/design-phone.jpg)

## What is simulated

Everything on the public demo is a demonstration: invented puzzles and strategies, simulated people and scripted bots in the Data section, and simulated participants in Results and Power. The simulated people are generated by the analysis code and written straight into the database, without the API or the screens; the scripted bots go through the API, but not through the screens. None of it is real data. See [Limitations](limitations.md).

To see the session the dashboard is counting, read [What participants see](participant-view.md).
