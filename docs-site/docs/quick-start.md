---
id: quick-start
title: Quick start
slug: /quick-start
draft_by_agent: true
---

This page says where to start, depending on who you are: a researcher who wants to run a study, a participant who was sent a link, or an AI agent (a coding agent or a language model) working on a copy of the repository. Each part is short and points to the page that has the detail.

## When to use this

Use it as the first page to read. The [Overview](overview.md) answers the questions a researcher asks before adopting the template; this page says what to do next.

## Get your own copy

You can start from this repository in two ways. Either way you end up with your own files, which you can edit freely. Pick the one that suits you.

1. **Use this template on GitHub.** On the [repository page](https://github.com/billygphillips/ai-materials-study), the green "Use this template" button creates a new repository in your account with the current files and none of this repository's history. It appears once the maintainer has switched on the "Template repository" setting; until then, use route 2 or fork the repository. A copy made this way is easy to keep private and to push your own work to. To bring in later changes, see "Updating a copy" on the [self-hosting page](self-hosting.md#updating-a-copy-to-a-newer-release).
2. **Download a release.** Each release is a tagged, tested state of the template with notes on what changed. Download the source from the [latest release](https://github.com/billygphillips/ai-materials-study/releases/latest) (the "Source code" zip or tar.gz), unpack it, and run `git init` in the folder if you want your own history.

Until the first release (v0.1.0) is published, the releases page is empty: the `main` branch is the development version. It is checked by CI before each merge but changes often and has no release notes, so for a real study wait for a release and note which one you started from.

## Researcher

The path from curiosity to a real study has six steps. The first four cost nothing and need no server.

1. **Try the demo.** Open the [demo app](https://ams-web-rqvg.onrender.com). Use "Preview as participant" on a study to see what participants see; any made-up participant id works, and Explain mode (a switch in the header, off by default) says what each step is for. Then open the study's dashboard and its guided tour. The demo has invented puzzles, and its data is simulated or comes from test visitors (see [Limitations](limitations.md)).
2. **Get your own copy** (see "Get your own copy" above) and run it on your computer. You need Git, Docker, and uv for the command line tools. The README's Quickstart lists the exact commands and the versions it was tested with.

   ```text
   git clone https://github.com/billygphillips/ai-materials-study.git
   cd ai-materials-study
   docker compose up --build
   ```

   The app is then at `http://localhost:5173`.
3. **Edit a config.** Copy a file from `config/`, for example `config/strategy_demo.yaml`, and change the title, the tasks and the aids. Every field is listed in the [config reference](config-reference.md), and [Setting up a study from a config file](study-config.md) walks through an example. A [coding agent](coding-agent.md) can make the edits with you.
4. **Validate and simulate.** These commands need no Docker:

   ```text
   uv run python -m cli validate config/my_study.yaml
   uv run python -m cli simulate config/my_study.yaml --n 100 --aid-effect-pp 10 --out data/local/simulated.csv
   uv run python -m cli analyze data/local/simulated.csv --config config/my_study.yaml
   ```

   `validate` prints "OK" with the config's hash, or the field that is wrong and why. `simulate` and `analyze` run the planned analysis on simulated people, so you can see whether your design can find the effect you expect. See [Simulating participants](simulation.md) and [Study dashboard](study-dashboard.md).
5. **Run it locally and pilot.** Add your config's path to `STUDY_CONFIGS` in `docker-compose.yml`, then run `docker compose up --build` again: the configs, puzzles and aids are copied into the API image when it is built, so a restart without `--build` does not see your files. Try the participant side yourself, then pilot with a few colleagues. Check the exported data and the flags before you plan a sample.
6. **Self-host for a real study.** Real participants must never use the demo site or your laptop. Deploy your own copy, set `mode: live`, replace the invented materials and the built-in consent and debrief text, and work through the checklist. See [Self-hosting your own copy](self-hosting.md).

:::caution
A real study needs ethics approval, a consent text, a legal basis for the data you keep, a retention period and a way for participants to ask for deletion. The template does not supply these. See [`docs/data_governance.md`](https://github.com/billygphillips/ai-materials-study/blob/main/docs/data_governance.md).
:::

## Participant

A participant receives a link from the researcher, usually through a recruitment platform or inside a survey page. They never see the documentation or the dashboard. Following the link, they see in order the steps the study switches on: consent, instructions, practice puzzles, a comprehension check, blocks of puzzles (with an aid in some of them), the free-text questions the study asks (a recall question after a block, and a final question at the end) and a short debrief. At the end they get a completion code to hand back to the researcher, or they are sent on to another page.

A participant takes the study once, on their own, in a browser, and may stop at any time by closing the page. What each step records is described in [What participants see](participant-view.md).

## AI agent or coding agent

If you are an AI agent working in a copy of this repository, read `AGENTS.md` and the skill file for setting up a study, which is also published as [The skill file for coding agents](study-setup-skill.md). The page [Setting up a study with a coding agent](coding-agent.md) explains what an agent will and will not do.

- Work on local copies only. Run the commands in the README's Quickstart on the machine you are working on.
- Never start sessions, run simulations or runs on the public demo site, and never point a script at it.
- Keep every study in `mode: demo` until the researcher has decided otherwise. Do not make a study live or replace its consent text on your own.
- Language models take part in a study only through the local runner (`uv run python -m cli llm-run`), started by the researcher with their own key and caps. The public site never calls a model provider. See [Testing language models as participants](llm-participants.md).
- Show the researcher the output of `cli validate` and a list of the files you changed. The researcher decides.
