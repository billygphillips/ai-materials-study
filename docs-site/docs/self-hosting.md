---
id: self-hosting
title: Self-hosting your own copy
slug: /self-hosting
draft_by_agent: true
---

A real study should run on a copy of the app that you control, not on the public demo. This page shows how to run that copy on your own Linux server with Docker. Everything here lives in the [repository](https://github.com/billygphillips/ai-materials-study); the technical reference is [`docs/deploy.md`](https://github.com/billygphillips/ai-materials-study/blob/main/docs/deploy.md), section "Self-hosting with Docker".

## Self-hosting or Render?

| | Your own server (this page) | Render (`render.yaml`) |
|---|---|---|
| Cost | no hosting fee beyond the machine; someone has to maintain it | monthly fees for a web service and a database; check Render's pricing page |
| Where the data is | on your machine, under your institute's rules | in Render's data centre (Frankfurt in the shipped file) |
| Effort | you install Docker, own a domain, keep the machine updated and make backups | Render builds, restarts and monitors for you |
| Good for | studies whose data must stay in your institute, or that run for months | trying the template out, or short studies when nobody can run a server |

Both run the same app. Neither is a guarantee of uptime: this setup is one machine.

## What you need

- A Linux machine (a virtual server or an institute server) with [Docker and Docker Compose](https://docs.docker.com/engine/install/) installed, and `git`.
- A domain name pointing at the machine, with ports 80 and 443 open to the internet. The web server (Caddy) then gets and renews the TLS certificate (HTTPS) by itself. Without a domain you can still try it over plain HTTP on your own computer.
- DNS: create the record that points your domain at the machine before the first start, and wait for it to resolve. Certificates are requested at the first start and Let's Encrypt limits repeated failures.
- About 2 GB of memory and a few GB of disk for a small study.

## Step by step

1. Get the code: make your own copy as described in [Get your own copy](quick-start.md#get-your-own-copy) (a repository made from the template, or a downloaded release), then `cd` into it. To try it unchanged you can also run `git clone https://github.com/billygphillips/ai-materials-study && cd ai-materials-study`; this is the development version until the first release exists.
2. Make your settings file: `cp .env.production.example .env`.
3. Edit `.env`. Set your domain in `SITE_ADDRESS` (`study.example.org`) and `PUBLIC_URL` (`https://study.example.org`). Replace each `change-me` value with a long random secret, made for example with `openssl rand -hex 24`: the database password, `RESEARCHER_TOKEN` and `COMPLETION_SECRET`. Keep the file private. It is git-ignored and must never be committed.
4. Record the version: put `GIT_COMMIT=<output of git rev-parse --short HEAD>` in `.env`.
5. Start: `docker compose -f docker-compose.prod.yml up -d --build`. The first build takes a few minutes.
6. Open `https://<your domain>`. It should show a short neutral sentence (a live copy shows the studies list only after you enter the researcher token), and `https://<your domain>/health` should answer `ok`. If a command stops with `cannot start: ... is still the placeholder`, the setup is refusing to run with a default value: edit `.env` as the message says.
7. Look at the logs if something is wrong: `docker compose -f docker-compose.prod.yml logs api`.

The database and the web server's certificates live in Docker volumes, so `docker compose ... down` and `up` keep your data. `down -v` deletes the volumes and with them the data.

## Running a live study

Put your own study config in `config/`, add its path to `STUDY_CONFIGS` in `.env` and run the `up -d --build` command again (study files are copied into the image). Set `mode: live` in the config. The app refuses to start a live study while it uses invented materials or the built-in consent and debrief text, and while `COMPLETION_SECRET` is unset. The `RESEARCHER_TOKEN` is what you type to see the studies list and the data of a live copy.

Before real participants arrive, work through the [data governance checklist](https://github.com/billygphillips/ai-materials-study/blob/main/docs/data_governance.md), including who may see the data and when it is deleted.

## Embedding, and what is logged

By default only your own site may show the study in a frame. To let a survey platform embed it, put its origin in `FRAME_ANCESTORS` in `.env` (for example `https://survey.example.org`) and run the `up -d` command again.

The app and the bundled web server write no per-request log, and the web server's error log is filtered so it holds no visitor address, query string or header. Docker rotates the logs (10 MB times 3 per service). Your machine, firewall or an upstream proxy may log addresses on their own: check them. Details in [`docs/data_governance.md`](https://github.com/billygphillips/ai-materials-study/blob/main/docs/data_governance.md).

## Backups

Everything that matters is in the database. Make a copy from the server:

```
docker compose -f docker-compose.prod.yml exec -T db pg_dump -U study -d study -Fc > backup-$(date +%F).dump
```

Run this daily during a study (a cron job), and keep copies on another machine. A dump contains participant data: store and delete it under the same rules as the database. The reference page shows how to restore one. Test a restore once before you need it.

## Updating a copy to a newer release

A new release can change the app, the config schema, the database and the documents. Update on a copy with no study running, or between sessions, and expect a short stop. Do not update in the middle of data collection without a tested backup.

1. **Read the [CHANGELOG](https://github.com/billygphillips/ai-materials-study/blob/main/CHANGELOG.md)** for every version between yours and the new one. Look for changes to the config, the database, `.env` settings, the Docker files and the export.
2. **Back up the database** and keep the dump where you can reach it. On your own server, see "Backups" above. On Render, make a `pg_dump -Fc` of `ams-db` using the connection string on its dashboard page (the database must allow your address). Use a `pg_dump` at least as new as the server (Postgres 16 here): an older client refuses. Render's own backup features depend on the database plan; check in the dashboard what yours offers, because this repository has not tested them.
3. **Bring the new release into your copy.** The method depends on how you got it.
   - A clone or fork of this repository: a fork's `origin` is your fork, which does not receive this repository's new tags. Add this repository as `upstream` once (`git remote add upstream https://github.com/billygphillips/ai-materials-study.git`), then `git fetch upstream --tags` and `git merge vX.Y.Z`. In a plain clone of this repository, `origin` is already this repository, so `git fetch origin --tags` does the same.
   - A repository made with "Use this template" (it shares no history with this one): add the remote as above, then merge the tag.

     ```text
     git remote add upstream https://github.com/billygphillips/ai-materials-study.git
     git fetch upstream --tags
     git merge --allow-unrelated-histories vX.Y.Z
     ```

     The first merge needs `--allow-unrelated-histories` and reports many conflicts, because git cannot tell what you changed from what the template changed. After it, later merges are ordinary: `git fetch upstream --tags`, `git merge vX.Y.Z`. A shortcut for the first merge is `git merge --allow-unrelated-histories -X theirs vX.Y.Z`, which takes the template's version wherever both differ. The risk: it silently discards your own edits to template files (for example a demo config, `README.md` or the Docker files). Use it only if you changed nothing but your own new files, and check `git diff HEAD~1` afterwards. Otherwise resolve the conflicts one by one.
   - A downloaded release with no git history: unpack the new release next to your copy and copy your own files over it (your configs in `config/`, your materials, aids and `.env`), or compare the two folders with a diff tool and apply the changes you want.
4. **Resolve conflicts in your own files.** Keep your side for your study configs, materials, aids and consent text, and take the new version for the application code. Where a conflict is in a file both of you changed (for example the demo configs or `STUDY_CONFIGS`), read both and keep what each is for. Do not commit `.env`.
5. **Check the settings.** Compare `.env.production.example` (Docker) or `render.yaml` and `docs/deploy.md` (Render) with your settings: a release can add environment variables. On Render, new variables marked `sync: false` are not asked for after the service exists; add them by hand in the service's Environment page.
6. **Validate every study**: `uv run python -m cli validate config/<your_study>.yaml`. If the new release changed the config schema, the message says which field to fix. If a study already has sessions, a changed config has a new hash and counts as a new study version (see [Setting up a study from a config file](study-config.md)): do not change the design of a running study.
7. **Redeploy.**
   - Docker: update `GIT_COMMIT` in `.env` (`git rev-parse --short HEAD`) and run `docker compose -f docker-compose.prod.yml up -d --build`.
   - Render: push the merged result to the branch your services deploy from. With auto-deploy after checks it deploys by itself; otherwise use Manual Deploy on `ams-api` and `ams-web`. Look at `https://<api>/health`: its `git_commit` should be the new one.

Database changes (migrations) run when the API starts, so there is nothing to run by hand. Check the API log for a clean start and `/health/db`.

### Rolling back

Migrations are not undone by going back to an older version, and the older code does not know the tables a newer migration added. Going back therefore means restoring the database as it was before the update, then the code, in that order. Data collected after the backup is lost: export it first if you need it.

**Docker.** Stop the app, put the database back, then the code.

1. `docker compose -f docker-compose.prod.yml stop api web`
2. Drop and recreate the database, then restore the backup made before the update. Do not use `pg_restore --clean --if-exists` on the live database: it removes only the tables that are in the dump and leaves tables added by newer migrations, which breaks the next update.

   ```text
   docker compose -f docker-compose.prod.yml exec -T db dropdb -U study study
   docker compose -f docker-compose.prod.yml exec -T db createdb -U study study
   docker compose -f docker-compose.prod.yml exec -T db pg_restore -U study -d study --no-owner < backup-YYYY-MM-DD.dump
   ```

   (If `dropdb` says the database is in use, `docker compose ... stop api web` was not run, or something else is connected.)
3. Check out the previous release (`git checkout vX.Y.Z`, or reset your branch to the commit before the merge, which for a branch you have pushed means a new revert commit rather than a rewrite), set `GIT_COMMIT` and run `up -d --build`. Images are built on your machine from the files, so there is no image to pull.

Alternative with no backup: while the newer version is still in place, run `docker compose -f docker-compose.prod.yml exec api alembic downgrade <revision>`, where `<revision>` is the last migration of the older release (the files in `api/migrations/versions/`; the CHANGELOG names new migrations). The migrations have downgrade functions, and a downgrade may drop columns or tables with their data, so test it on a copy of the database first. Then go back to the older code as in step 3.

**Render.** Restore the database first, then roll back the deploy.

1. Restore `ams-db` to the state before the update. With your own `pg_dump -Fc` made before updating: connect with the connection string from the dashboard, empty the database (`DROP SCHEMA public CASCADE; CREATE SCHEMA public;` in `psql`) and run `pg_restore --no-owner -d <connection string> backup.dump`. Render's own recovery features depend on the plan and are described in Render's documentation; this repository has not tested them, so rely on your own dump unless you have tried theirs.
2. In `ams-api`, Deploys, use Rollback on the earlier successful deploy (this turns auto-deploy off; switch it on again once fixed), and do the same for `ams-web` if its build changed.

A code-only rollback after a release that added a migration will not start: the older API stops when the database holds a revision it does not know. Render then keeps the newer deploy running, so the site can look as if the rollback worked while it still runs the new version. Check `/health` for `git_commit` and the deploy's log.

If the CHANGELOG says a release changed no database, rolling back the code alone is enough.

## Limits

- One machine and one API process. There is no failover: if the machine is off, the study is off.
- The limits on session starts and similar requests are kept in memory per process: restarting the API resets them.
- If another proxy sits in front of the bundled web server (for example your institute's), the address the app sees may be that proxy's. See "Client address behind a reverse proxy" in `docs/deploy.md` for Caddy, nginx, Traefik and Render. By default the app trusts nobody's forwarding headers.
- You are responsible for the machine's updates, firewall, disk space and backups, and for the data it holds.
