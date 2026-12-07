# Deploying to Render

The whole app (API, Postgres, frontend) is described in `render.yaml` at the repo root. Region: Frankfurt.
Expected cost: API about $7/month, Postgres about $6.30/month ($6 plan plus 1 GB storage), static site free, so about $13.30/month. Paid services do not spin down.

## One-time setup (Billy)
Precondition: the PR that adds `render.yaml` is merged, so `main` contains it.

1. Sign up at https://render.com and use a **Hobby** workspace (workspace fee $0; you pay only for compute).
2. Billing: add a card (Account Settings, Billing).
3. Connect GitHub: authorise the Render GitHub app for **only** `billygphillips/ai-materials-study`.
4. Dashboard: **New, Blueprint**, pick the repo and branch `main`.
5. Review the plan before applying. It must list exactly: `ams-api` (web service, 0.5c-512mb), `ams-db` (Postgres, 0.1c-256mb, **1 GB storage**) and `ams-web` (static site). Confirm the database shows 1 GB of storage (it cannot be reduced later). After applying, confirm the cost under Billing.
6. Render asks for two values (`sync: false` in the file). The real URLs do not exist yet, so type any placeholder such as `https://example.com`: `CORS_ORIGINS` (on `ams-api`) and `VITE_API_URL` (on `ams-web`).
7. **Apply**. Wait for the first deploys to finish (a few minutes; the API runs `alembic upgrade head` on start).

## Paste the real URLs (once, after the first deploy)
Open each service to read its `https://....onrender.com` URL. Use `https://`, no trailing slash.
1. `ams-api`, Environment: set `CORS_ORIGINS` to the **`ams-web`** URL. Click **Save and deploy** (not Save only).
2. `ams-web`, Environment: set `VITE_API_URL` to the **`ams-api`** URL. Click **Save, rebuild, and deploy** (the value is baked into the build, so a rebuild is needed). If you chose Save only, run Manual Deploy, Deploy latest commit. On the first setup (2026-12-06) the rebuild did not pick up the new value, and a Manual Deploy was needed. To confirm, open the site in a private window: it must say "API: ok", not an error.

Why not automatic: Render's `fromService ... property: host` returns the private-network hostname, not the public URL, so the file cannot link the two.

## Check it
```
curl https://<api>.onrender.com/health      # {"status":"ok",...,"git_commit":"<merged commit SHA>"}
curl https://<api>.onrender.com/health/db   # {"db":"ok"}
```
Then open `https://<web>.onrender.com` in a private window: it should show "API: ok". If it shows an error, check `VITE_API_URL` and `CORS_ORIGINS`.

## The researcher token (live studies)
While every study is `mode: demo`, `GET /api/studies` (the studies list) is public and no token is needed. As soon as any loaded study is `mode: live`, that route needs the token in an `X-Researcher-Token` header, and answers 401 without it. `render.yaml` declares `RESEARCHER_TOKEN` with `sync: false`, so Render asks for the value in the dashboard (`ams-api`, Environment); the value is never in the repository. It must be at least 16 characters: a shorter one stops the API starting, with a clear error that does not show the value. Make it long and random (`python -c "import secrets; print(secrets.token_urlsafe(32))"`). The API compares it in constant time and never logs it. If a study is live and no token is set (empty or spaces only counts as not set), the API logs an error at startup and refuses everyone on that route. Check it:
```
curl -i https://<api>.onrender.com/api/studies                                  # 401 on a live copy
curl -i -H "X-Researcher-Token: <token>" https://<api>.onrender.com/api/studies   # 200
curl https://<api>.onrender.com/api/about                                       # public
```
The study dashboard's routes (`/api/studies/{id}/design` and `/api/studies/{id}/simulation`) follow the same rule. The simulation route runs simulated participants in memory and is bounded because it costs CPU time on a small server: at most 500 participants and 2000 bootstrap resamples per run (larger requests get 422 before any work starts), one run at a time on the server (a second one gets 503 and a `Retry-After` header), and `SIMULATIONS_PER_HOUR` runs per address (default 60; 429 beyond that). A run of 500 participants takes about two seconds on a laptop.

Rotate it by changing the variable and redeploying. `SOURCE_URL` (optional) changes the link shown in "About this copy".

## The agent token (scripted bots)
Declared scripted bots (and, later, LLM agents) take part through their own door, `/api/agent/...`, not the participant route. Starting an agent session needs the agent token in an `X-Agent-Token` header, and the session is stored as `bot` (never as a person). Set `AGENT_TOKEN` in the environment of the API: at least 16 characters, long and random (`python -c "import secrets; print(secrets.token_urlsafe(32))"`), a different value from `RESEARCHER_TOKEN`, never committed. A shorter value stops the API starting (the error does not show the value); blank or spaces only counts as not set. The API compares it in constant time and never logs it. **With no token set, every agent route refuses everyone**, so a deployment that does not run bots simply leaves it unset (`render.yaml` does not declare it). Agent starts are limited per address (`AGENT_STARTS_PER_HOUR`, default 500) and count towards the study's `max_sessions` like any other session.
```
curl -i -X POST https://<api>.onrender.com/api/agent/studies/<study_id>/sessions \
  -H "Content-Type: application/json" -d '{"participant_id":"x","experiment_id":"y"}'     # 401
```

## Scripted bots and the demo dataset
`uv run python -m cli bots config/strategy_demo.yaml --n 20` starts the real API on a throwaway SQLite database, runs scripted bots (attentive, inattentive, too fast, quitter through the agent route, and one undeclared bot through the participant route that pretends to be a person) and prints each bot's label, status and the quality flags the server raised. It needs no token and touches no real database. The same batch runs in CI as part of the `python` job (`tests/test_scripted_bots.py`, a few seconds).

The shared demo dataset (simulated people plus bot runs, shown to every visitor of the demo copy) is built into a **new SQLite file**:
```
uv run python -m cli demo-dataset --database-url sqlite:///demo_dataset.db
```
For each demo study it writes 60 simulated participants (`simulated`, from `analysis/simulate.py`) and 3 bots of each kind (`bot`; the undeclared ones are stored as `human_demo`, so only their flags tell them apart). It refuses a database that is not SQLite, one that already holds sessions, and any study that is `mode: live`; it never reads `DATABASE_URL` from the environment. **Do not point it at the live Render database.** Ship the resulting file with the demo copy (how the demo copy opens it is decided with the demo deployment; this repository only builds the file). The build is reproducible: with the same seed, config and code, two builds hold the same sessions (same participants, orders, answers, times and flags). Only the internal session ids and token hashes are random, because they are secrets. Rebuild it from scratch whenever the config or the engine changes. The built sessions count towards each study's `max_sessions` (60 simulated and 15 bots per study by default, of 300).

## Embedding a study (links, iframe, completion code or redirect)
A study can run on its own page or inside another site's page (a survey tool, a lab website, a recruitment platform). Real studies run on your own copy, not the public demo.

**The study link.** Participants open `https://<web>/s/<study_id>` with their ids in the query string. The names come from the config's `participants` section (defaults shown); the third name is fixed.

| What | Default name | Config field |
|---|---|---|
| Participant id (required) | `participant_id` | `participants.id_param` |
| Experiment id (optional; the study id stands in) | `experiment_id` | `participants.experiment_param` |
| Study key (optional, accepted, not stored yet, issue #55) | `study_key` | fixed |

Ids are trimmed and must be 1 to 200 printable characters. A live copy whose link has no participant id shows a plain message and no form; a demo copy keeps the box to type an id, so visitors from the studies list can still try it. One session per participant id per study: opening the link again resumes the session in the same browser tab, and a second browser is refused.

**A Prolific-style link.** In the platform's study settings, set the study URL with its placeholders, here with the names `PROLIFIC_PID` and `STUDY_ID` (set `id_param: PROLIFIC_PID` and `experiment_param: STUDY_ID` in the config; with the default names write `participant_id` and `experiment_id` instead):
```
https://<web>/s/my_study?PROLIFIC_PID={{%PROLIFIC_PID%}}&STUDY_ID={{%STUDY_ID%}}
```
and in the config:
```yaml
participants:
  id_param: PROLIFIC_PID
  experiment_param: STUDY_ID
  completion:
    mode: redirect
    code_prefix: MYSTUDY          # letters, digits, - and _ (at most 20)
    redirect_url: "https://app.prolific.com/submissions/complete?cc=YOURCODE"
```
Use the completion link and code that Prolific shows for your own study. At the end the participant sees their code, and after five seconds the page goes on to the redirect address with `code=<their code>` added to its query. Check the platform's own documentation for its current placeholder and completion-link syntax.

**Completion: code or redirect.** The API returns a `completion` object with the response that completes the session (and with every resume afterwards): `code`, `mode`, and in redirect mode `redirect_url`. A screened-out session gets none. Two kinds of code:
- **A code per session** (the default), like `PREFIX-ABCDE-FGHIJ`. It is worked out, not stored: HMAC-SHA256 of the session id, keyed with the server's `COMPLETION_SECRET` and the session's secret token hash. It is the same each time the participant reloads, cannot be guessed from another session's code, cannot be worked out from a copy of the database without the secret, and the participant cannot compute it themselves. Use it when you check each submission yourself (below).
- **One code for the whole study**, for platforms that give you a single completion code to hand out: set `participants.completion.study_code` (letters, digits, `-` and `_`, 4 to 40 characters). Every participant who completes gets exactly that code; it replaces the per-session one (in redirect mode it is the `code` added to the address).

`mode: code` shows the code and asks the participant to enter it where they were told to; `mode: redirect` shows the code and then sends them on. A platform that expects its own study-wide code can also use redirect mode with that code already in `redirect_url` (Prolific's `cc=`, as in the example above); the added `code=` parameter is then extra and harmless.

**Checking a submitted code.** With per-session codes, list them and compare with what participants submitted (read-only; it reads the database in `DATABASE_URL` and `COMPLETION_SECRET`, the same values as the API):
```
uv run python -m cli completion-codes --study my_study --complete-only > codes.csv
```
The output is CSV with `participant_id, experiment_id, participant_type, status, code`; without `--complete-only` it lists every session, and the code is empty unless the session is complete. Run it against the live database with the live `COMPLETION_SECRET` (for example `DATABASE_URL=... COMPLETION_SECRET=... uv run python -m cli completion-codes ...` from a shell that can reach the database); with another secret the codes will not match. The output holds participant ids: treat it as study data.

**The completion secret.** `COMPLETION_SECRET` (at least 16 characters, long and random, never committed; `render.yaml` declares it with `sync: false`, so fill it in on `ams-api`) is part of every code's key. **A `mode: live` study refuses to start without it.** A demo copy starts without it and logs a warning; its codes are then unprotected. Set it once before the study starts: changing it later changes every code, including those already given to participants.

**Redirect safety.** The redirect address comes only from the config, never from the study link, so a link cannot send people anywhere. The config is refused at startup (and by `cli validate`) unless the address is `https`, or `http` for `localhost`, `127.0.0.1` or `::1`; it may not carry a user name, password or `#` fragment, must be plain ASCII (write an international host name in punycode, `xn--...`) and needs a valid port. The page repeats the check before it navigates and otherwise shows only the code.

**Iframe.** Embed it with the study link as the source:
```html
<iframe src="https://<web>/s/my_study?participant_id=ABC123&experiment_id=E1"
        title="Study" width="100%" height="800" style="border:0"></iframe>
```
The page does nothing to break out of a frame. Inside a frame it does not move the window by itself at the end; it shows a link ("Continue to ...") that opens the redirect address in the top window. Give the frame enough height (about 800 px, more on phones), because the study scrolls inside it. Two things decide whether it loads:
1. **Who may frame the site.** `render.yaml` sets `Content-Security-Policy: frame-ancestors 'self'` on `ams-web`, so by default nobody else can: add the embedding site's origin, for example `frame-ancestors 'self' https://survey.example.org` (space-separated, no trailing slash, no `*`), and let the blueprint sync. Do not add `X-Frame-Options`; it cannot list several origins. The API sets no frame-blocking header (it only returns JSON).
2. **CORS.** The framed page is the study site, so its requests to the API come from the study site's origin, which is what `CORS_ORIGINS` already lists. The embedding site's origin does not go there (it never calls the API). If you serve the study from another address, put that address in `CORS_ORIGINS`.

Browsers that block third-party storage can lose the session token kept for resuming after a reload when the page is framed on another site; the study still runs, but a reload may ask for a new session, which the server refuses for the same participant id. Test this in the browsers your participants use.

**Test page.** `web/dev/embed-test.html` frames a study link from a plain page: with `npm run dev` in `web/`, open `http://localhost:5173/dev/embed-test.html?src=/s/strategy_demo%3Fparticipant_id%3Dtest1`. It is not part of the build, so it is not on the deployed site.

## Deleting demo data after 24 hours
On a demo copy, a visitor's session (`human_demo`) is deleted 24 hours after it started, with its responses and browser events. Only studies with `mode: demo` are touched, and never the shared demo dataset (its sessions are marked `shared_dataset` by `cli demo-dataset`) or any live data. Migration `0006` adds that column; existing rows get false.

The API runs the cleanup once when it starts and then every `DEMO_CLEANUP_INTERVAL_MINUTES` (default 15) in a background task, so a session can outlive 24 hours by up to that interval. A background task is used instead of a check before each session start because it adds no work to a visitor's request and is safe with several requests or API processes: deleting rows that are already gone changes nothing. Failures are logged (`demo cleanup failed`) and the task carries on. A sleeping or restarted service catches up at its next start.

By hand (uses `DATABASE_URL`, or `--database-url`):
```
uv run python -m cli cleanup-demo --dry-run   # prints what would be deleted
uv run python -m cli cleanup-demo --yes     # without --yes (or --dry-run) it refuses
```
It prints the target database (password hidden) first and reports the rows it really deleted.

**IP addresses and logs:** the app stores no IP addresses (the start rate limit keeps them in memory only, briefly). The image starts uvicorn with `--no-access-log`, so no per-request lines are written by the app; error logs stay. Render may keep its own request logs with client IPs: a real study should check and set its provider's log retention.

**Older dataset files:** a demo dataset file built before migration `0006` has unmarked rows (`shared_dataset` false), so the cleanup would delete its undeclared bots. Rebuild it with `cli demo-dataset` before the cleanup runs against it.
In demo mode the session cap counts only sessions that still exist, so deletion frees room. The assignment counter is not reset (it only picks the cell), so after deletions the remaining sessions are not perfectly balanced across conditions. Live caps are unchanged. See `docs/data_governance.md`.

## Client IP and the start rate limit
The API limits session starts per client IP. Behind Render's proxy the socket peer is the proxy, so the image runs uvicorn with `--proxy-headers` and `FORWARDED_ALLOW_IPS` (set to `*` in `render.yaml`, which is safe only because the API is reachable solely through Render's proxy). Then uvicorn takes the client address from `X-Forwarded-For`.

Caveat: if Render appends to an `X-Forwarded-For` the client sent, instead of replacing it, the left-most entry can be spoofed and the limit bypassed. After the first deploy, check it (use a study with a low `starts_per_ip_per_hour`, and expect 429 after the limit):
```
for i in $(seq 1 30); do curl -s -o /dev/null -w "%{http_code} " -X POST https://<api>.onrender.com/api/studies/hints_demo/sessions \
  -H 'content-type: application/json' -H "X-Forwarded-For: 10.0.0.$i" -d "{\"participant_id\":\"spoof$i\",\"experiment_id\":\"e\"}"; done
```
If every start succeeds (no 429 after 10) the spoofed header is trusted: the limit can be bypassed; open the follow-up issue on hardening the client IP. Delete the test sessions afterwards (or they count towards the cap).

## Deploying changes
- **Automatic:** `autoDeployTrigger: checksPass` means each push to `main` deploys only after all its GitHub checks pass (Render skips the deploy if a check fails or none is found).
- **Manual:** service page, Manual Deploy, Deploy latest commit. After editing environment variables on the static site, do this.
- **Blueprint changes** (`render.yaml`): Render syncs them when `main` updates. New `sync: false` variables are not prompted for after creation; add them by hand in Environment.

### Data from before the aid source field (migration 0004)
Nothing is deleted. Response rows written before the migration keep `aid_source` NULL, which means "recorded before aid sources existed" (analysis should treat it as unknown, not as no aid). A session started before the change keeps working: its stored aids are converted when it is loaded (`author_type` ai or human becomes `source`). A session whose aids have `mixed` or no author type gets a 409 ("created by an older version; please start a new session"). The `studies` row for each demo has its file hashes refreshed when the API starts. Sessions from before the change are demo data, so starting new ones is enough.

## Roll back
Service page, **Deploys**, Rollback on an earlier successful deploy, confirm. Caveats: the Dashboard turns auto-deploy **off** for that service (turn it back on under Settings, Auto-Deploy, After CI Checks Pass, once fixed), and database migrations are not undone. A rollback also restores that deploy's environment variables, for that deploy only.

## Check spend
Dashboard, Account Settings (or Workspace), **Billing**: shows the current month and the plan list. Compare against about $13.30. Delete services you do not need from their Settings page.

## Sources
https://render.com/docs/blueprint-spec, https://render.com/docs/deploys, https://render.com/docs/rollbacks, https://render.com/pricing
