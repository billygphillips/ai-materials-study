# StudyRig

StudyRig is a template for running experiments where people, or language models, answer multiple-choice puzzles and are scored against the right option. Some conditions add an aid next to the puzzles: a strategy, a hint or a worked example. You describe a study in a config file; the template balances the conditions, runs the sessions, records the data, flags sessions that look odd, runs the planned analysis on simulated participants before you launch, and exports the result. The tasks are multiple choice only, and it is not a general survey tool. The demo studies use invented puzzles and are not real research.

Personal project, not an official tool of any institution.

## What is built

- Participant screens from consent to debrief, with an explain mode on demo copies that says what each step is for and what it records.
- A study dashboard with six sections (Setup, Design, Data, Results, Power, Export) and a guided tour.
- Config validation (`cli validate`) against a written schema, with a launch guard that stops a live study from using invented materials or the built-in consent text.
- Balanced assignment to conditions for within and between designs, and studies with several aid arms.
- Analysis, simulation and power curves for the planned analysis, including aid arms.
- Scripted bots and a shared demo dataset, for pilots and tests.
- Language models as participants, run from your own machine with `cli llm-run` (text only; the public demo never calls a model provider).
- Embedding in another page or platform, with completion codes or a redirect.
- An export bundle: sessions, responses and events as CSV, a data dictionary, the config with its hash, the analysis plan and a provenance file.

## Documentation and demo

- Documentation: https://billygphillips.github.io/ai-materials-study/ (source in `docs-site/`; build it with `npm ci && npm run build` there)
- Demo app: https://ams-web-rqvg.onrender.com (invented materials and simulated or test data only)

## Quickstart

What you need on your computer:

- [Git](https://git-scm.com/).
- [Docker](https://docs.docker.com/get-docker/) with Compose, to run the app (tested with Docker 29.10 and Compose 5.8).
- [uv](https://docs.astral.sh/uv/), to run the command line tools without Docker (tested with uv 0.10). uv fetches the Python it needs (3.12) by itself. Node is not needed.
- Ports 5173 and 8000 free.

Get the code:

```
git clone https://github.com/billygphillips/ai-materials-study.git
cd ai-materials-study
```

Run the app with its database, from the repo root:

```
docker compose up --build
```

The first start downloads images and installs the web packages, so it can take a few minutes. When the web container prints "ready", open:

- Web app: http://localhost:5173 (the list of the three demo studies; use "Preview as participant" to try a session, or open a study for its dashboard)
- API health: http://localhost:8000/health (and `/health/db` for the database)

Stop it with `docker compose down`. To also delete the local database, use `docker compose down -v`.

Check and simulate a study without Docker, in a second terminal:

```
uv run python -m cli validate config/strategy_demo.yaml
uv run python -m cli simulate config/strategy_demo.yaml --n 100 --aid-effect-pp 10 --out simulated.csv
uv run python -m cli analyze simulated.csv --config config/strategy_demo.yaml
```

The first `uv run` takes about half a minute while it downloads Python and the packages. `validate` prints `OK`, the study id and the config's hash, or the field that is wrong and why. `simulate` and `analyze` run the planned analysis on simulated people, labelled as such, and `simulate` leaves `simulated.csv` and `simulated.params.json` in the repo folder (untracked; delete them when you are done); the other commands are listed by `uv run python -m cli --help`.

To make a study of your own, copy a file from `config/`, edit it and validate it; the documentation's quick start by role and the setup guide for coding agents (`.agents/skills/study-setup/SKILL.md`) describe the steps.

## Where real studies run

On your own copy of this template, not on the demo site. A study set to `mode: live` refuses to start while it uses invented materials or the built-in consent and debrief text. Before real participants arrive you need ethics approval, consent and a data protection check.

- [Self-hosting your own copy](https://billygphillips.github.io/ai-materials-study/self-hosting)
- [Data governance checklist](docs/data_governance.md)
- [Limitations](https://billygphillips.github.io/ai-materials-study/limitations)

## Licence and citation

MIT; see `LICENSE`. To cite this template, use `CITATION.cff` (GitHub shows a "Cite this repository" button).
