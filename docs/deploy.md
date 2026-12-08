# Deploying to Render

The whole app (API, Postgres, frontend) is described in `render.yaml` at the repo root. Region: Frankfurt.
Self-hosting on your own server with Docker instead: see "Self-hosting with Docker" below and the docs page "Self-hosting your own copy" (`docs-site/docs/self-hosting.md`).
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

If `git_commit` is older than the last merge, the new version did not go live. Render keeps serving the previous version when a deploy fails (for example when the image cannot start), so the site looks fine but is out of date. Check Render's Events and the deploy log for `ams-api`. The `docker` CI job starts the image the same way, so a failure there usually shows the cause first.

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
Declared scripted bots (and, later, LLM agents) take part through their own door, `/api/agent/...`, not the participant route. Starting an agent session needs the agent token in an `X-Agent-Token` header, and the session is stored as `bot` (never as a person). Set `AGENT_TOKEN` in the environment of the API: at least 16 characters, long and random (`python -c "import secrets; print(secrets.token_urlsafe(32))"`), a different value from `RESEARCHER_TOKEN`, never committed. A shorter value stops the API starting (the error does not show the value); blank or spaces only counts as not set. The API compares it in constant time and never logs it. **With no token set, every agent route refuses everyone**, so a deployment that does not run bots simply leaves it unset (`render.yaml` does not declare it). Agent starts are limited per address (`AGENT_STARTS_PER_HOUR`; unset, 500 for a demo study and 60 for a live one) and count towards the study's `max_sessions` like any other session.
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
For each demo study it writes 60 simulated participants (`simulated`, from `analysis/simulate.py`) and 3 bots of each kind (`bot`; the undeclared ones are stored as `human_demo`, so only their flags tell them apart). It refuses a database that is not SQLite, one that already holds sessions, and any study that is `mode: live`; it never reads `DATABASE_URL` from the environment. **Do not point it at the live Render database.** The deployed demo does not use this file: the API builds the same dataset itself at startup and loads it into its database (next section); the command is for looking at the dataset, tests and other copies. The build is reproducible: with the same seed, config and code, two builds hold the same sessions (same participants, orders, answers, times and flags). Only the internal session ids and token hashes are random, because they are secrets. Rebuild it from scratch whenever the config or the engine changes. (60 simulated and 15 bots per study by default.) On a demo copy the dataset does not count towards a study's `max_sessions`; on a live study every session counts, and a live study never gets the dataset.

## The shared demo dataset (loaded at startup)
The demo's Data and Export sections show only the shared demo dataset: simulated people and labelled scripted bots, marked `shared_dataset` (see `docs/data_governance.md`). On a demo copy the API loads it itself, after it has started: for each `mode: demo` study that has none for its current config version, a background thread builds it with the same generator and seed as `cli demo-dataset` (60 simulated people and 3 bots of each kind per study, 150 sessions for the two demos) and inserts it in one transaction. A live study is never touched.
- **Time and memory (measured, Postgres 16 in Docker, limits 512 MB and 0.5 CPU like the Render instance):** about 25 seconds from the first start; process memory about 170 MB at its peak (about 190 MB with a simulation running at the same time; the container's cgroup figure of about 275 MB includes reclaimable file cache); `/health` answered throughout (the load is a thread, not a service or worker, so `render.yaml` is unchanged). Until it finishes the Data page is empty; after a restart it is there at once.
- **Once only:** the table `shared_dataset_loads` (one row per study version, migration 0008) is claimed inside the loading transaction, so a restart, a second instance starting at the same time, or a redeploy never loads it twice. A successful load logs one warning-level line "loaded the shared demo dataset (sessions per study)" (the API's loggers show only warnings, so it is visible in Render's log). If the load fails (the log says "loading the shared demo dataset failed"), nothing is kept and the next start tries again.
- **Turn it off:** set `LOAD_DEMO_DATASET=false` on `ams-api`. Nothing is removed if it was loaded before. To reload, delete the dataset's sessions and responses (`shared_dataset` true) and the `shared_dataset_loads` rows by hand in the database console, then restart.
- **A new config version** (a changed demo config) is a new study row. At the next start the old version's dataset (its sessions, responses and marker rows) is deleted in the same transaction that loads the new one, so there is one dataset per study. The old demo visitors' sessions are untouched. If a visitor happened to type an id the dataset uses, the dataset's copy gets the suffix `-dataset`.
- A demo's session cap counts only sessions that are not part of the dataset.

## Embedding a study (links, iframe, completion code or redirect)
A study can run on its own page or inside another site's page (a survey tool, a lab website, a recruitment platform). Real studies run on your own copy, not the public demo.

**The study link.** Participants open `https://<web>/s/<study_id>` with their ids in the query string. The names come from the config's `participants` section (defaults shown); the third name is fixed.

| What | Default name | Config field |
|---|---|---|
| Participant id (required) | `participant_id` | `participants.id_param` |
| Experiment id (optional; the study id stands in) | `experiment_id` | `participants.experiment_param` |
| Study key (optional; stored with the session and exported as `study_key`) | `study_key` | fixed |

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

Browsers that block third-party storage can lose the session token kept for resuming after a reload when the page is framed on another site; the study still runs, but a reload may ask for a new session, which the server refuses for the same participant id. If the browser refuses access to storage altogether, the app still loads and the study still runs, but nothing is kept across a reload (the same caveat). Test this in the browsers your participants use.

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
The per-address limits (session starts, agent starts, simulation runs, data and export reads) key on the caller's address. The address is only a key in an in-memory limiter: it is never stored, never logged, and the access log is off. One helper (`api/clientip.py`) finds it, set by `CLIENT_IP_MODE`:

| Mode | The address is | Use it when |
|---|---|---|
| `direct` (default) | the socket peer; every forwarding header is ignored | nothing sits in front of the API: one machine, `docker compose`, a self-hosted server without a proxy |
| `forwarded_rightmost` | the entry `TRUSTED_PROXIES` places from the right in `X-Forwarded-For` (default 1) | your own reverse proxy (nginx, Caddy, a cloud load balancer) in front, which appends the address it saw; set `TRUSTED_PROXIES` to the number of proxies you run |
| `header` | the single address in the header named by `CLIENT_IP_HEADER`; if that is missing, repeated or malformed, the right-most `X-Forwarded-For` entry (`TRUSTED_PROXIES`-th from the right), and the socket peer only if that fails too | the edge sets that header itself and overwrites a client's copy (Render: `CF-Connecting-IP`) |

The left-most `X-Forwarded-For` entry is never used: a client can write any list it likes, and a proxy only appends to it. In `forwarded_rightmost` mode a missing or malformed header, too few entries, or an entry that is not an address makes the helper use the socket peer. In `header` mode the fallback order is the named header, then the right-most `X-Forwarded-For` entry (the one the last proxy appended; a client cannot forge it, at worst it is a proxy's own address), then the socket peer. The socket peer is last because behind a proxy it puts everyone in one bucket, which would lock a public demo out. The first time the named header is missing the API logs one warning per process (`client address header CF-Connecting-IP is missing or not a single address; ...`); it names the header and contains no address or header value, so the logs show the problem without recording anyone's address. IPv6 clients are keyed by their /64 network (one person normally controls a whole /64), IPv4-mapped IPv6 addresses count as IPv4, and ports are ignored. The Docker image starts uvicorn with `--no-proxy-headers`, so uvicorn does not rewrite the address itself (with `FORWARDED_ALLOW_IPS=*` it would take the left-most entry). `FORWARDED_ALLOW_IPS` is no longer used.

**What Render documents.** Render's own articles say that public requests reach a web service through Cloudflare and then Render's load balancer, so the socket peer is a proxy, not the visitor (https://render.com/articles/host-pocketbase-on-render, section "Making PocketBase see the real client IP"). The same page says Cloudflare appends to `X-Forwarded-For` rather than replacing it, so a caller who sends their own copy controls the left-most entry and can claim any address; that Cloudflare writes `CF-Connecting-IP` on public requests and rejects (HTTP 403, Cloudflare error 1000) a request that already carries one; and that `CF-Connecting-IP` is only added on public requests, since private-network requests bypass Cloudflare and a caller there can send any value. Render's FastAPI guide warns that `--forwarded-allow-ips="*"` lets bad actors spoof their address (https://render.com/articles/fastapi-production-best-practices, section "How do you configure proxy trust, security, and routing?"). Render's reference pages (https://render.com/docs/web-services, https://render.com/docs/private-network) do not describe client-IP headers, and the number of hops between Cloudflare and the app is not documented, so counting entries in `X-Forwarded-For` would rest on a guess. These pages were read on 2026-12-07 and were not checked against the live service.

**The Render default.** `render.yaml` sets `CLIENT_IP_MODE=header` and `CLIENT_IP_HEADER=CF-Connecting-IP` (with `TRUSTED_PROXIES` left at 1 for the fallback). The API is a public web service and nothing else calls it over the private network (the database only accepts the API, the static site is a browser), so no private caller can send the header. If you add a service that calls the API over the private network, that service can set the header to anything: give it its own limits or do not use header mode.

**Manual check on the live service (still to do; needs Billy's go-ahead).** The code was written from Render's documentation only; nothing was sent to the live API. Run this once, from one machine plus a phone, against `hints_demo` (`mode: demo`, 10 starts per address per hour). Note the start time (UTC) first.
1. **Second network first.** On a phone on mobile data (not your Wi-Fi), open the demo and start `hints_demo` once, or send one start with curl using the participant id `iptest-phone`. It must succeed (201). If the machine's twelve requests below come first and fill a shared bucket, the phone would be refused, so do this before step 2. Then read the `ams-api` logs (Render dashboard, Logs) and search for `header` / `missing`: the one-time warning `client address header CF-Connecting-IP is missing ...` must NOT be there. If it is there, the header is not arriving and visitors are being told apart by the right-most `X-Forwarded-For` entry instead (still separated, still not forgeable, but not what the design expects): do not change the mode; note it and open a follow-up issue.
2. From your machine send twelve starts with forged `X-Forwarded-For` and `CF-Connecting-IP` and new participant ids:
```
for i in $(seq 1 12); do curl -s -o /dev/null -w "%{http_code} " -X POST https://<api>.onrender.com/api/studies/hints_demo/sessions \
  -H 'content-type: application/json' -H "X-Forwarded-For: 10.0.0.$i, 10.0.1.$i" -H "CF-Connecting-IP: 10.0.2.$i" \
  -d "{\"participant_id\":\"iptest$i\",\"experiment_id\":\"e\"}"; done; echo
```
3. Expected: `403` for all twelve (Cloudflare rejects a request that already carries `CF-Connecting-IP`; nothing was trusted), or, if you leave out the `CF-Connecting-IP` line, ten `201` then `429`. Step 2 on its own does not prove that visitors are separated (ten 201 then 429 also happens when everyone shares one bucket); step 1 is what shows it. If all twelve succeed, the forged values are being trusted: act immediately (below).
4. **If something is wrong,** keep visitors separated: in the Render dashboard (`ams-api`, Environment) set `CLIENT_IP_MODE=forwarded_rightmost` and `TRUSTED_PROXIES=1` and redeploy, which takes the right-most `X-Forwarded-For` entry and ignores the header. Use `direct` only as a last resort: it puts every visitor behind Render's proxy in one shared bucket, so the public demo would allow 10 starts an hour in total and be locked out for everyone else.
5. **Clean up** the test sessions. They are deleted by the demo cleanup 24 hours after they started, which is the simplest way (until then they count towards the demo cap, 140 for `hints_demo`). To remove them at once, in the database console (Render dashboard, `ams-db`, Connect), with `<start>` and `<end>` the test window in UTC:
```
DELETE FROM responses WHERE session_id IN (SELECT id FROM sessions WHERE study_id = 'hints_demo' AND participant_type = 'human_demo' AND participant_id LIKE 'iptest%' AND created_at BETWEEN '<start>' AND '<end>');
DELETE FROM sessions WHERE study_id = 'hints_demo' AND participant_type = 'human_demo' AND participant_id LIKE 'iptest%' AND created_at BETWEEN '<start>' AND '<end>';
```
Run the `SELECT count(*)` version of the `WHERE` first and check that the number is the one you sent (up to 13); a demo visitor who happened to type an id starting with `iptest` in the same window would match too, so look at the rows before deleting.
6. **Record the result** in this section of `docs/deploy.md` (date, what you saw for steps 1 to 3, any change made) and in the "Last session" entry of `PROGRESS.md`. For any outcome other than the expected one (a warning in the logs, a shared bucket, a trusted forged value), open a follow-up issue before changing anything else.

## The participant allowlist
`participants.allowlist` (ids written in the config) or `participants.allowlist_file` (a text file, one id per line, blank lines and `#` comments ignored; path relative to the repo root like the materials paths) limits who may start. Set at most one. When set, `POST /api/studies/{id}/sessions` answers `403 {"detail":"this study is not open to this participant id"}` for every id not on the list, the same words for every refusal: no hint of the list, its length or near misses. Ids are trimmed first (as the start already does) and compared exactly, case included. The check comes after the per-address rate limit, so guessing ids is limited too, and uses a set lookup so a long list takes as long as a short one. It uses the id from the study link (`participants.id_param`), the same one the session is stored under. Agent routes are not affected (they have their own token). The list is loaded when the API starts: change the list, restart or redeploy.

Which form: the inline list is part of the config and so of its hash, which is a record of what the study was; a long recruitment list makes the config unreadable and a new list means a new hash and a new study version. The file keeps the config short and the list out of the hash; the cost is that a change to the file does not change the config hash. Instead the API stores a SHA-256 of the normalised list (the ids sorted and joined by newlines, the same for both forms) in the study's stored config (`allowlist_sha256`, refreshed each time the API starts) and `provenance.json` of the export carries it as `allowlist_sha256` (`null` for an open study), so an analysis can say which list was in force when the API last started. A hash of the whole list does not reveal a single id. Sessions from before a list change are not marked individually: record the date of the change.

**Never commit real participant ids** to the repository, in the file or in the inline `allowlist` (the inline form is in the config YAML, which is committed). Platform ids such as Prolific ids identify people to you. The inline form is for made-up test ids; for a real study use the file, kept out of the repository. The database never holds the ids either: the copy of the config saved in `studies.config` and the frozen config in each session row have the allowlist replaced by a marker, and the hash is stored instead.

**On Render (secret file).** In the Render dashboard open `ams-api`, Environment, Secret Files, add a file named for example `allowlist.txt` with one id per line, and save. It costs nothing extra; the combined size of a service's secret files is at most 1 MB; at runtime it is at `/etc/secrets/allowlist.txt` (https://render.com/docs/configure-environment-variables and, for Docker services such as this one, https://render.com/docs/docker-secrets). Then set `participants.allowlist_file: /etc/secrets/allowlist.txt` in the study's config. An absolute path is used as written (a relative one is relative to the repo root, like the materials paths), and this is tested. The Docker image puts its user in group 1000, which Render needs for reading secret files. Changing the secret file needs a save with a redeploy (or a restart) because the list is read when the API starts. If the file is missing or unreadable the API refuses to start, and the error names the path and never an id.

Running `cli validate` on your own machine with that config reports the file as unreadable, because `/etc/secrets/...` exists only on Render (the message says so). To validate locally, make a copy of the config that points at a local text file of made-up ids (outside the repository or git-ignored); the live copy is checked when the API starts.

An empty list, an unreadable file or an id that is not 1 to 200 printable characters stops the app starting, and `cli validate` reports it (without repeating any id). Neither form is ever in the export bundle (both are replaced by a marker) or sent to the browser.

## Starting before the database is ready
On a fresh deploy or after a restart the API container can start a few seconds before the database accepts connections. The container command is `python -m api.prestart && uvicorn ...`: `api.prestart` waits for the database, applies the migrations (`alembic upgrade head`), and only then does uvicorn start; `create_app` waits again before it loads the studies (instant when the database is already up).
- **The wait:** tries `SELECT 1`, pausing 1, 2, 4, 8 and then 10 seconds between tries, for at most `DB_WAIT_SECONDS` (default 60, at most 300; 0 tries once). Each try is one warning line in the log, for example `the database is not reachable yet (OperationalError), try 3: trying again in 4 s`. The lines name only the kind of error: the error text can hold the connection string, so it is never logged.
- **If it never comes:** one error line (`cannot start: the database did not answer within 60 seconds (check DATABASE_URL and that the database is running ...)`), exit code 1, no traceback. Render then keeps the previous version serving (see "Check it"), and the line is in the deploy log. A wrong URL format or a missing driver is not waited for: it fails at once.
- **Health checks:** uvicorn is not listening during the wait, so the platform's health check fails until the database answers; 60 seconds is inside what Render allows a starting service: it waits for the service to open its port and answer the health check path (`healthCheckPath: /health` in `render.yaml`) before it switches traffic and keeps the previous deploy serving meanwhile (https://render.com/docs/health-checks, https://render.com/docs/deploys). If your platform is stricter, lower `DB_WAIT_SECONDS`.
- **Bounded:** each try uses a Postgres connect timeout (at most 10 s, never past the deadline), so an address that never answers cannot make the wait much longer than `DB_WAIT_SECONDS` (libpq rounds a timeout up to at least 2 s, so a few seconds over is possible).
- **The demo dataset loader** (above) tolerates a database that goes away while it runs: it waits (same bound), then tries the whole load again, up to 3 tries; the load is all or nothing, so a retry starts clean.
- **Memory and speed of the material cache:** each study's problems, aid libraries (every arm) and worked examples are read and parsed once at startup, keyed by the SHA-256 of each file, so a session start reads no file while it holds the counter lock. Measured for the three demos together: about 0.3 MiB held, and `make_state` takes about 0.3 ms instead of about 29 ms. Nothing changes in the hosting plan. The files are read at startup only: editing a materials file needs a restart (as editing a config always did).
- Locally (`docker compose up`) the same wait applies, so starting the API before `db` is healthy no longer needs a restart.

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

## Self-hosting with Docker
For a researcher's own server (an institute machine or a rented Linux server). Nothing here needs Render and nothing in `render.yaml` changes. `docker-compose.yml` stays the local development file (throwaway credentials); `docker-compose.prod.yml` is the production one.

**What runs** (one machine, one copy of each):

| Service | What it is | Reachable from outside |
|---|---|---|
| `web` | Caddy 2.11: serves the built app (`web/Dockerfile`, with history fallback to `index.html`) and proxies `/api/*` and `/health*` to the API, so the browser talks to one address and needs no CORS | ports 80 and 443 (`HTTP_PORT`, `HTTPS_PORT`) |
| `api` | the API image (`api/Dockerfile`): `python -m api.prestart` (wait, migrate), then uvicorn without reload | no |
| `db` | Postgres 16, named volume `db-data`, password from `.env` | no |
| `preflight` | runs once at the start and exits; stops the stack if `.env` has placeholders | no |

**Why Caddy rather than nginx.** Caddy gets and renews a TLS certificate by itself when `SITE_ADDRESS` is a domain name; with nginx the researcher would also have to set up certbot and its renewal, which is the step most likely to be skipped or to break. The config is about 60 lines, most of it comments. Caddy sets `X-Forwarded-For` to the address it saw and drops a visitor's own copy, which is exactly what the API's `forwarded_rightmost` mode needs. It writes no access log, and its logging is configured so that even its error log holds no address, query string or headers (see "What is logged" below). The cost: a researcher whose institute already runs nginx or Traefik will prefer to put the stack behind it (see the proxy table below).

**Before the first start: DNS.** Create the DNS record (A, and AAAA if you have IPv6) that points your domain at the machine, and wait until it resolves, before you start the stack. Caddy asks Let's Encrypt for a certificate at the first start; with no record, or a wrong one, the request fails, and Let's Encrypt limits repeated failures (a few per hour per domain), so retrying in a loop can lock you out for a while. Ports 80 and 443 must be open to the internet for the same reason.

**Set up.** `cp .env.production.example .env`, edit every line marked EDIT, `echo "GIT_COMMIT=$(git rev-parse --short HEAD)"` into `.env` (replace the `GIT_COMMIT=unknown` line), then `docker compose -f docker-compose.prod.yml up -d --build`. The first build takes a few minutes. Open `https://<your domain>`: it should say "API: ok (commit ...)".

**Refuses to start with placeholders.** Two layers. Compose itself (`${VAR:?}`) stops when `POSTGRES_PASSWORD`, `RESEARCHER_TOKEN`, `COMPLETION_SECRET`, `SITE_ADDRESS` or `PUBLIC_URL` is missing or empty. Then the `preflight` service runs `python -m api.production_check`: it refuses a value that still contains `change-me` (what `.env.production.example` uses), a secret under 16 characters, or a database password with characters other than letters, digits, `-` and `_` (it goes into a connection URL). The database waits for `preflight` because Postgres fixes its password when the volume is first created; a placeholder must be caught before that moment. The messages name the variable, never the value. If you start the stack and the database volume already exists, changing `POSTGRES_PASSWORD` in `.env` does not change the database: either change it inside Postgres (`ALTER USER study PASSWORD ...`) or, on a copy with no data worth keeping, `docker compose -f docker-compose.prod.yml down -v` and start again.

**Who may frame the site (iframe).** The web server sends `Content-Security-Policy: frame-ancestors 'self' $FRAME_ANCESTORS`, so by default only the site itself may show the study in a frame, which blocks clickjacking (another site putting an invisible copy of the study over its own buttons). To allow an embedding platform (see "Embedding a study" above), put its origin in `.env`, for example `FRAME_ANCESTORS=https://survey.example.org` (several: separated by spaces; no trailing slash; no `*`), and run `docker compose -f docker-compose.prod.yml up -d` again. The same rule as `render.yaml`'s header on Render. Do not add `X-Frame-Options`; it cannot name several origins.

**What is logged.** The API runs with its access log off. Caddy has no access log, and `web/Caddyfile` sets its one global log so that the request keeps only its method and path (the query string is cut off, everything else deleted): Caddy's default error log would otherwise record the visitor's address, the full URI with its query string (which holds participant ids in a study link) and all headers (cookies included) when a proxy call fails, for example a 502 while the API restarts. What remains is the error text, status, duration, and the method and path. `docker logs` for `web` therefore holds no visitor address, query string or header; `scripts/smoke_prod_compose.sh` stops the API, sends a request with a query string, forged `X-Forwarded-For` and cookie, searches the log for them, and checks that the method and path are there. The Caddy admin endpoint (which logs requests) is switched off. Docker keeps each service's log in a rotated file (`json-file`, 10 MB times 3 per service). Your machine's own logs (firewall, SSH, an upstream proxy or load balancer, your institute's network) are outside this and may hold addresses; check them. `docs/data_governance.md` has the summary.

**Live studies.** `RESEARCHER_TOKEN` (see "The researcher token") and `COMPLETION_SECRET` are required here; set `mode: live` in your study config, put the config file in `config/` of your clone, add its path to `STUDY_CONFIGS` in `.env` and rebuild (`up -d --build`): the study files are copied into the API image. The launch guard still refuses live mode with fake materials or the built-in consent and debrief text. Before real participants: the checklist in `docs/data_governance.md`. For a participant allowlist file, keep the file outside the repository and mount it read-only with a second Compose file, for example `docker-compose.override.yml`: `services: { api: { volumes: ["/etc/ams/allowlist.txt:/etc/ams/allowlist.txt:ro"] } }`, with `participants.allowlist_file: /etc/ams/allowlist.txt` in the config (the file must be readable by the container's user, uid 1000).

**Backups.** Everything that matters is in the database. From the machine running the stack:
```
docker compose -f docker-compose.prod.yml exec -T db pg_dump -U study -d study -Fc > backup-$(date +%F).dump
```
Restore into an empty database (here a new one, to check a backup; to replace the live one, stop `api` and `web` first and use `--clean --if-exists` on `study`):
```
docker compose -f docker-compose.prod.yml exec -T db createdb -U study restore_check
docker compose -f docker-compose.prod.yml exec -T db pg_restore -U study -d restore_check --no-owner < backup-2026-12-08.dump
```
Keep copies on another machine; the dump holds participant data, so protect and delete it under the same rules as the database (`docs/data_governance.md`). Run it from cron daily during a study. The Caddy volume `caddy-data` holds the certificates only; losing it just means Caddy asks for new ones.

**Updating.** `git pull`, set `GIT_COMMIT` in `.env` again, `docker compose -f docker-compose.prod.yml up -d --build`. Migrations run when the API starts. Take a backup first. Roll back by checking out the earlier commit and rebuilding; migrations are not undone.

**Limits.** One machine, one API process: the per-address rate limits are in memory per process, so a second API instance would double them and a restart resets them (the same as on Render). No high availability and no automatic off-machine backups. `docker compose down` keeps the volumes; `down -v` deletes them (and the data).

### Client address behind a reverse proxy
The API only believes what the proxy right in front of it says. The default of the API itself is `CLIENT_IP_MODE=direct`: trust nobody. In `docker-compose.prod.yml` the bundled Caddy is the only thing that can reach the API (no published port), so the file sets `forwarded_rightmost` with `TRUSTED_PROXIES=1`; override both in `.env` if you change the arrangement. Never publish the API's port 8000 while those settings are on, and never trust a header the visitor can send.

| What is in front of the API | Settings | What the proxy must do |
|---|---|---|
| Nothing (API reached directly, no proxy) | `direct` (the default) | nothing; every header is ignored |
| Caddy (the bundled one, or your own) | `forwarded_rightmost`, `TRUSTED_PROXIES=1` | nothing: with no `trusted_proxies` configured, Caddy replaces `X-Forwarded-For` with the address it saw |
| nginx | `forwarded_rightmost`, `TRUSTED_PROXIES=1` | `proxy_set_header X-Forwarded-For $remote_addr;` (replaces) or `$proxy_add_x_forwarded_for` (appends; the visitor's own entries stay to the left and are never read) |
| Traefik | `forwarded_rightmost`, `TRUSTED_PROXIES=1` | nothing by default: Traefik ignores a visitor's `X-Forwarded-For` unless the entry point lists `forwardedHeaders.trustedIPs` |
| Two proxies in a row (for example Cloudflare, then Caddy, nginx or Traefik) | `forwarded_rightmost`, `TRUSTED_PROXIES=2` | the inner proxy must trust the outer one's addresses (Caddy `trusted_proxies`, nginx `real_ip`/`set_real_ip_from`, Traefik `trustedIPs`) so that it appends instead of replacing; if it replaces, keep 1 and every visitor shares the outer proxy's address |
| Render (`render.yaml`) | `header`, `CLIENT_IP_HEADER=CF-Connecting-IP` | Render's edge writes it (see "Client IP and the start rate limit") |

Check any of these the same way, on a demo study, from one machine: send twelve session starts to `hints_demo` with a different forged `X-Forwarded-For` and a different participant id each. Ten must give 201 and then 429 (a shared limit of ten starts per address per hour). If all twelve succeed, forged values are trusted: set `CLIENT_IP_MODE=direct` until you have fixed the proxy. If a single visitor can lock out everyone (every visitor shows the proxy's address), you trust too few proxies. `scripts/smoke_prod_compose.sh` makes this check for the bundled stack. The proxy behaviours above are from the documentation of each project (Caddy `reverse_proxy` headers, nginx `proxy_set_header`, Traefik forwarded headers); check your version's documentation when you rely on them, and use the test.

**Tested.** `scripts/smoke_prod_compose.sh` (also the `compose-prod` CI job) runs: refusal with the example file, build, start, the app and history fallback through Caddy, a session started through the web server, forged `X-Forwarded-For` giving 201 then 429, restart of all services, `down` then `up`, and `pg_dump` then `pg_restore` of the session. Plain HTTP only: Caddy's certificate issue needs a real domain and was not tested.

## Sources
https://render.com/docs/blueprint-spec, https://render.com/docs/deploys, https://render.com/docs/rollbacks, https://render.com/pricing, https://render.com/articles/host-pocketbase-on-render, https://render.com/articles/fastapi-production-best-practices, https://render.com/docs/configure-environment-variables, https://render.com/docs/docker-secrets
Self-hosting: https://caddyserver.com/docs/caddyfile/directives/reverse_proxy, https://nginx.org/en/docs/http/ngx_http_proxy_module.html, https://doc.traefik.io/traefik/routing/entrypoints/
