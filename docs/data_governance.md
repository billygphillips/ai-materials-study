# Data governance

What this app stores, where, for how long, and who can delete it. This checklist is a starting point; adapt it to your institution's rules.
The public demo and a real study are very different here, so they are described separately.

## What is stored

For each session (one participant in one study):

- A row in `sessions`: a random session id, a hash of the session token (never the token), the
  participant id, experiment id and (optional) study key from the link (the study key is not a secret, but it can hold personal data if a platform puts some there, like the ids), the participant type (`human`, `human_demo`,
  `bot`, `llm_agent` or `simulated`), the counterbalancing cell, the random seed, status and
  timestamps, the git commit of the code, and the whole frozen session state as JSON. The state
  includes the study's answer keys, so it never leaves the server.
- Rows in `responses`: one per answered step, with the chosen option, whether it was correct, the
  time taken, the aid shown and its source, the free-text recall and scratch pad text when the
  study records them, and the browser events the study asks for (paste, copy, leaving the page).
  The events are stored inside the response rows.
- A row in `studies` (the config snapshot) and in `assignment_counters` (how many sessions a config
  version has allocated).

Not stored by the app: names, email addresses or IP addresses. The start rate limit keeps client
IP addresses in memory only, briefly (an hour at most), never in the database. The API runs uvicorn
with its access log turned off (`--no-access-log`), so it writes no per-request lines; application
error logs are kept. The hosting provider (Render) may keep its own request logs, which include
client IP addresses and paths, under its own retention; the app cannot see or delete them. A real
study should check its provider's log retention and set it to match the study's retention.

On your own server (`docker-compose.prod.yml`, `docs/deploy.md` "Self-hosting with Docker"):
the API's access log is off; the bundled Caddy writes no access log and its error log is
filtered so no client address, query string, cookie or other header is written (a failed
proxy call logs the error text, status, duration, and the request's method and path); Caddy's admin endpoint, which would
log requests, is off. Docker keeps each service's log in a rotated file (10 MB times 3). What the
stack cannot control: the operating system, firewall, SSH, any proxy or load balancer you put in
front of it, and your institute's network, which may log addresses. Database backups hold the
study's data and are covered by its retention rules.
The address is found by `api/clientip.py` (see `docs/deploy.md`, "Client IP and the start rate limit"); an IPv6 address is reduced to its /64 network before it is used as a key, and it is never written anywhere.
The participant allowlist (`participants.allowlist` or `allowlist_file`) holds the ids you recruited, which may be platform ids that identify people to you. Never commit real ids to the repository (the inline form is in the committed config YAML); keep a real list in a file outside the repository, on Render a secret file (`docs/deploy.md`, "The participant allowlist"). The ids are read into the API's memory when it starts. The database does not hold them: the config copy in `studies.config` and the frozen config in each session row have the allowlist replaced by a marker, and the study row keeps only a SHA-256 of the normalised list (`allowlist_sha256`), which is also in the export's `provenance.json`; one hash of the whole list does not reveal any id. The ids are not exported or sent to the browser. A participant who is on the list and starts a session is stored under their own participant id like any other participant (that is the study's data, not the list). Client addresses are not logged either: the only log line about them is one warning per process when the expected address header is missing, which names the header and contains no address.
Participants are told not to type personal details.

All of it is in the database named by `DATABASE_URL` (managed Postgres on the Render deployment).
The shared demo dataset (invented simulated people and labelled scripted bots, no real data) is built by the same code as `cli demo-dataset` and, on a demo copy, loaded into this database by the API when it starts (once per study version; `LOAD_DEMO_DATASET=false` turns it off; see `docs/deploy.md`). It is never loaded for a `mode: live` study.

## Retention

### Demo copy (`mode: demo`)

All content is invented and nothing is real research data. A visitor's session (`human_demo`) is
deleted 24 hours after it started, with its responses and events, whether it was finished or not.
The demo consent and debrief texts say so ("Demo data is deleted after 24 hours."), and so does
the data-policy sentence of "About this copy".

What is never deleted by this job:

- sessions in a `live` study;
- the shared demo dataset (simulated people and scripted-bot sessions, marked `shared_dataset`),
  including the undeclared bots, which are stored as `human_demo` like a visitor (it is loaded
  by the API at startup and stays in the database, and does not count towards a demo's cap);
- other participant types (`human`, `bot`, `llm_agent`, `simulated`) outside that dataset.

The cleanup runs when the API starts and then every 15 minutes (`DEMO_CLEANUP_INTERVAL_MINUTES`),
so a session can live a little longer than 24 hours, never much. You can also run it by hand:

```
uv run python -m cli cleanup-demo --dry-run      # count what would go, delete nothing
uv run python -m cli cleanup-demo --yes          # delete it (uses DATABASE_URL; prints the database first)
```

Caps: in demo mode `caps.max_sessions` counts the sessions that still exist, so deleting frees up
room. The assignment counter is not reset: it keeps counting up and only decides which cell the
next session gets (cell number = counter modulo the number of cells). After a deletion the sessions
that remain are therefore not perfectly balanced across cells; for a demo that does not matter, and
the counter is not used for the cap in demo mode. In live mode the counter and the cap work as
before and nothing is deleted.

### Live study (`mode: live`)

The app never deletes live data by itself. Retention is whatever the study's own data governance
says; this page is only the template for it. A session is kept until the researcher deletes it.

## Who can delete

- Demo: the cleanup job (automatic) or anyone with access to the deployment who runs
  `cli cleanup-demo`. A visitor cannot delete anything through the web. On a demo copy the dashboard's Data page and Export download are open to everyone, so they show and export only the shared demo dataset (simulated people and labelled bots, marked `shared_dataset`), never another visitor's session.
- Live: the Data page and the Export download need the researcher token and cover every session of the study (the export holds participant ids and free text: treat it as personal data). Deletion: only the person running the deployment, directly in the database. There is no delete
  button, no participant-facing deletion route and no researcher dashboard deletion yet.
  Backups made by the hosting provider are outside the app's control.

## What a real study needs before launch

Not provided by this repository; the researcher is responsible:

1. Ethics approval and consent and debrief wording written by the researcher (the launch guard
   refuses live mode with the built-in text).
2. A named data controller, a legal basis, and a retention period written down, with a date when
   the data is deleted or anonymised.
3. A way for a participant to ask for their data to be deleted, and a person who answers (the
   participant id is the key: sessions are found by it).
4. A decision on what the study records (scratch pad text, browser events) matching the consent
   text, and no personal details collected.
5. The hosting provider's request log retention checked and set (IP addresses may be in it).
6. Hosting in a suitable region with a data processing agreement if the provider needs one, and
   a backup and restore policy with the same retention.
7. Real materials instead of the invented demo ones, and the demo deployment kept separate from
   the live one.
