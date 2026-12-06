# AI materials study

TODO(Billy): text

Personal project, not an official tool of any institution.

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
