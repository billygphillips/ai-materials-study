# AI materials study

TODO(Billy): text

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
