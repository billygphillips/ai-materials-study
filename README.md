# StudyRig

StudyRig is a reusable template for experiments that test people or language models on tasks with a correct answer, with or without an aid such as a strategy or a hint. You describe a study in a config file; the template runs the participant screens, stores the data and supports the analysis. Running a standard study needs little programming. The demo studies use invented puzzles and are not real research.

Personal project, not an official tool of any institution.

## Documentation and demo

- Documentation: https://billygphillips.github.io/ai-materials-study/ (source in `docs-site/`; build it with `npm ci && npm run build` there)
- Demo app: https://ams-web-rqvg.onrender.com (demo data only)

## Quickstart

You need Docker. From the repo root:

```
docker compose up --build
```

Then open:

- Web app: http://localhost:5173 (shows "API: ok" when the API is reachable)
- API health: http://localhost:8000/health (and `/health/db` for the database)

Stop it with `docker compose down`. To also delete the local database, use `docker compose down -v`.

## Licence

MIT; see `LICENSE`. To cite this template, use `CITATION.cff` (GitHub shows a "Cite this repository" button).
