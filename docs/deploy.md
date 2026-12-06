# Deploying to Render

The whole app (API, Postgres, frontend) is described in `render.yaml` at the repo root. Region: Frankfurt.
Expected cost: API about $7/month, Postgres about $6/month, static site free, so about $13/month. Paid services do not spin down.

## One-time setup (Billy)
1. Sign up at https://render.com and use a **Hobby** workspace (workspace fee $0; you pay only for compute).
2. Billing: add a card (Account Settings, Billing).
3. Connect GitHub: authorise the Render GitHub app for **only** `billygphillips/ai-materials-study`.
4. Merge the PR that adds `render.yaml` first, so `main` contains it.
5. Dashboard: **New, Blueprint**, pick the repo and branch `main`.
6. Review the plan before applying. It must list exactly: `ams-api` (web service, 0.5c-512mb, about $7), `ams-db` (Postgres, 0.1c-256mb, about $6) and `ams-web` (static site, free). Anything else or a different price: stop.
7. Render asks for two values (`sync: false` in the file). The real URLs do not exist yet, so type any placeholder such as `https://example.com`: `CORS_ORIGINS` (on `ams-api`) and `VITE_API_URL` (on `ams-web`).
8. **Apply**. Wait for the first deploys to finish (a few minutes; the API runs `alembic upgrade head` on start).

## Paste the real URLs (once, after the first deploy)
Open each service to read its `https://....onrender.com` URL. Use `https://`, no trailing slash.
1. `ams-api`, Environment: set `CORS_ORIGINS` to the **`ams-web`** URL. Saving redeploys the API.
2. `ams-web`, Environment: set `VITE_API_URL` to the **`ams-api`** URL. Then **Manual Deploy, Deploy latest commit** (the value is baked into the build, so a rebuild is needed).

Why not automatic: Render's `fromService ... property: host` returns the private-network hostname, not the public URL, so the file cannot link the two.

## Check it
```
curl https://<api>.onrender.com/health      # {"status":"ok",...,"git_commit":"<merged commit SHA>"}
curl https://<api>.onrender.com/health/db   # {"db":"ok"}
```
Then open `https://<web>.onrender.com` in a private window: it should show "API: ok". If it shows an error, check `VITE_API_URL` and `CORS_ORIGINS`.

## Deploying changes
- **Automatic:** `autoDeployTrigger: checksPass` means each push to `main` deploys only after all its GitHub checks pass (Render skips the deploy if a check fails or none is found).
- **Manual:** service page, Manual Deploy, Deploy latest commit. After editing environment variables on the static site, do this.
- **Blueprint changes** (`render.yaml`): Render syncs them when `main` updates. New `sync: false` variables are not prompted for after creation; add them by hand in Environment.

## Roll back
Service page, **Deploys**, Rollback on an earlier successful deploy, confirm. Caveats: the Dashboard turns auto-deploy **off** for that service (turn it back on under Settings, Auto-Deploy, After CI Checks Pass, once fixed), and database migrations are not undone.

## Check spend
Dashboard, Account Settings (or Workspace), **Billing**: shows the current month and the plan list. Compare against about $13. Delete services you do not need from their Settings page.

## Sources
https://render.com/docs/blueprint-spec, https://render.com/docs/deploys, https://render.com/docs/rollbacks, https://render.com/pricing
