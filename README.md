# StudyRig

StudyRig is a template for running experiments where people, or language models, answer multiple-choice puzzles and are scored against the right option. Some conditions show an aid beside the puzzles, written in advance by the researcher. It can be a strategy, a hint, or a solved example. You describe a study in a config file; the template balances the conditions, runs the sessions, records the data, flags sessions that look odd, runs the planned analysis on simulated participants before you launch, and exports the result. The tasks are multiple choice only, and it is not a general survey tool. The demo studies use invented puzzles and are not real research.

Version 0.1.0 (not yet released), a work in progress. Changes are listed in [CHANGELOG.md](CHANGELOG.md).

Personal project of Billy Phillips, not an official tool of any institution. Built with AI coding assistants; the author directed and reviewed the work.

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

- Documentation: https://billygphillips.github.io/studyrig/ (source in `docs-site/`; build it with `npm ci && npm run build` there)
- Demo app: https://ams-web-rqvg.onrender.com (invented materials and simulated or test data only)

## Quickstart

What you need on your computer:

- [Git](https://git-scm.com/).
- [Docker](https://docs.docker.com/get-docker/) with Compose, to run the app (tested with Docker 29.10 and Compose 5.8).
- [uv](https://docs.astral.sh/uv/), to run the command line tools without Docker (tested with uv 0.10). uv fetches the Python it needs (3.12) by itself. Node is not needed.
- Ports 5173 and 8000 free.

Get the code. To start your own study, make your own copy (a repository from "Use this template", or a downloaded release) as described under [Get your own copy](https://billygphillips.github.io/studyrig/docs/quick-start#get-your-own-copy); the [latest release](https://github.com/billygphillips/studyrig/releases/latest) is the stable version. Until v0.1.0 is published, the `main` branch is the development version. To just try it unchanged, clone it:

```
git clone https://github.com/billygphillips/studyrig.git
cd studyrig
```

Run the app with its database, from the repo root:

```
docker compose up --build
```

The first start downloads images and installs the web packages, so it can take a few minutes. When the web container prints "ready", open:

- Web app: http://localhost:5173 (the list of the three demo studies; open a study for its dashboard, or use "Preview as participant" to try a session: the preview asks for a participant id, and any made-up one works, for example `test-1`. Explain mode is off by default; switch it on in the header of the participant page to see what each step is for)
- API health: http://localhost:8000/health (and `/health/db` for the database)

If you keep two clones with the same folder name, they share one Compose project name and so one database volume, and `docker compose down -v` in one deletes the other's database. Give each clone its own name with `COMPOSE_PROJECT_NAME=<name> docker compose up --build`, or `docker compose -p <name> ...`, and use the same name for `down`.

Stop it with `docker compose down`. To also delete the local database, use `docker compose down -v`.

Check and simulate a study without Docker, in a second terminal:

```
uv run python -m cli validate config/strategy_demo.yaml
uv run python -m cli simulate config/strategy_demo.yaml --n 100 --aid-effect-pp 10 --out data/local/simulated.csv
uv run python -m cli analyze data/local/simulated.csv --config config/strategy_demo.yaml
```

The first `uv run` takes about half a minute while it downloads Python and the packages. `validate` prints `OK`, the study id and the config's hash, or the field that is wrong and why. `simulate` and `analyze` run the planned analysis on simulated people, labelled as such, and `simulate` writes its files to `data/local/` (created if missing, ignored by Git); the other commands are listed by `uv run python -m cli --help`.

To make a study of your own, copy a file from `config/`, edit it and validate it; the documentation's quick start by role and the setup guide for coding agents (`.agents/skills/study-setup/SKILL.md`) describe the steps.

## Where real studies run

On your own copy of this template, not on the demo site. A study set to `mode: live` refuses to start while it uses invented materials or the built-in consent and debrief text. Before real participants arrive you need ethics approval, consent and a data protection check.

- [Self-hosting your own copy](https://billygphillips.github.io/studyrig/docs/self-hosting)
- [Data governance checklist](docs/data_governance.md)
- [Limitations](https://billygphillips.github.io/studyrig/docs/limitations)

## What is in this repository

- `config/`: study configs (YAML); the three demos are examples to copy.
- `materials/`: puzzles and worked examples (invented demo content).
- `aids/`: aid libraries (strategies, hints, tips; invented demo content).
- `api/`: the server (FastAPI) and its database migrations.
- `engine/`: the study logic: config schema, assignment, scoring, validation.
- `analysis/`: simulation, planned analysis and power.
- `agents/`: scripted bots and the language-model participant runner.
- `cli/`: the `python -m cli` commands (validate, simulate, power, bots, export and more).
- `web/`: the participant screens and the researcher dashboard (React).
- `docs-site/`: the documentation site (Docusaurus).
- `tests/`: Python tests.
- `docs/`: the deployment guide, the data governance checklist and the generated config schema.
- `.agents/`: the study setup skill for coding agents.
- `render.yaml`, `docker-compose.yml`, `docker-compose.prod.yml`: ways to run a copy (Render, local Docker, self-hosting).
- `AGENTS.md`, `CLAUDE.md`: instructions for a coding agent working in your copy.
- `.github/workflows/`: CI (tests, builds, the Docker image checks) and the docs deployment.
- `scripts/`: the smoke test the `compose-prod` CI job runs.
- `.env.example`, `.env.production.example`: the settings the app reads.
- `pyproject.toml`, `uv.lock`, `alembic.ini`: Python dependencies and database migrations. `api/Dockerfile`, `web/Dockerfile` and `web/Caddyfile` build the images.
- `CHANGELOG.md`, `CITATION.cff`, `LICENSE`.

Safe to delete (no Python test or app code reads them): `CHANGELOG.md` (unless you merge new releases; the docs site links to it), `CITATION.cff`, `AGENTS.md` and `CLAUDE.md` (if you do not use a coding agent; keep them if you do, because they point to the study setup skill). `docker-compose.prod.yml`, `scripts/` and the `compose-prod` job in `.github/workflows/ci.yml`, if you will not self-host with Docker. `docker-compose.yml` only if you never run the app on your own machine: the Quickstart and the docs quick start use it to run and pilot a study. Keep `api/Dockerfile` (both Compose files and Render build the API from it) and the `docker` CI job if you deploy on Render, which builds that image. Keep `web/`, `agents/` (bots and the language-model runner, imported by the API), `analysis/`, `api/`, `engine/`, `cli/`, `config/`, `materials/`, `aids/`, `tests/`, `.agents/`, `LICENSE`, `docs/config.schema.json`, `docs/deploy.md` and `docs/data_governance.md` (links and tests use them), `render.yaml` (a test reads it) and `docs-site/` (tests read it and the docs build in CI checks its links). If you delete files in a copy that updates from this repository, a later merge may ask you to resolve them again.

## Licence and citation

MIT; see `LICENSE`. To cite this template, use `CITATION.cff` (GitHub shows a "Cite this repository" button).
