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
2. **Back up the database** and keep the dump where you can reach it. On your own server, see "Backups" above. On Render, make a `pg_dump` of `ams-db` using the connection string in its dashboard page (the database must allow your address), or use the backups your Render database plan includes; check in the dashboard what your plan offers.
3. **Bring the new release into your copy.** The method depends on how you got it.
   - A clone or fork of this repository: `git fetch origin --tags`, then `git merge vX.Y.Z` (the tag of the new release).
   - A repository made with "Use this template" (it shares no history with this one): add this repository once as a remote, then merge the tag.

     ```text
     git remote add upstream https://github.com/billygphillips/ai-materials-study.git
     git fetch upstream --tags
     git merge --allow-unrelated-histories vX.Y.Z
     ```

     The first merge needs `--allow-unrelated-histories` and will report many conflicts, because git cannot tell what you changed from what the template changed. After that first merge, later ones are ordinary: `git fetch upstream --tags`, `git merge vX.Y.Z`.
   - A downloaded release with no git history: unpack the new release next to your copy and copy your own files over it (your configs in `config/`, your materials, aids and `.env`), or compare the two folders with a diff tool and apply the changes you want.
4. **Resolve conflicts in your own files.** Keep your side for your study configs, materials, aids and consent text, and take the new version for the application code. Where a conflict is in a file both of you changed (for example the demo configs or `STUDY_CONFIGS`), read both and keep what each is for. Do not commit `.env`.
5. **Validate every study**: `uv run python -m cli validate config/<your_study>.yaml`. If the new release changed the config schema, the message says which field to fix. If a study already has sessions, a changed config has a new hash and counts as a new study version (see [Setting up a study from a config file](study-config.md)): do not change the design of a running study.
6. **Redeploy.**
   - Docker: update `GIT_COMMIT` in `.env` (`git rev-parse --short HEAD`) and run `docker compose -f docker-compose.prod.yml up -d --build`.
   - Render: push the merged result to the branch your services deploy from. With auto-deploy after checks it deploys by itself; otherwise use Manual Deploy on `ams-api` and `ams-web`. Look at `https://<api>/health`: its `git_commit` should be the new one.

Database changes (migrations) run when the API starts, so there is nothing to run by hand. Check the API log for a clean start and `/health/db`.

### Rolling back

Migrations are not undone by going back to an older version, so a rollback has two parts, in this order:

1. **Restore the backup** made before the update, taken from the same moment as the older version (see the reference page for the restore commands; stop `api` and `web` first). Data collected after the backup is lost on a restore: export it first if you need it.
2. **Return to the previous version.** Docker: check out the previous release (`git checkout vX.Y.Z`, or reset your branch to the commit before the merge if you merged), set `GIT_COMMIT` and run `up -d --build`. The images are built on your machine from the files, so there is no image to pull; the previous files are the previous image. Render: in the service's Deploys list use Rollback on the earlier deploy (this turns auto-deploy off until you switch it on again), and restore the database from your backup.

If the update only changed code and the database did not change, a rollback of the code alone is often enough, but the CHANGELOG is the place to check whether a release changed the database.

## Limits

- One machine and one API process. There is no failover: if the machine is off, the study is off.
- The limits on session starts and similar requests are kept in memory per process: restarting the API resets them.
- If another proxy sits in front of the bundled web server (for example your institute's), the address the app sees may be that proxy's. See "Client address behind a reverse proxy" in `docs/deploy.md` for Caddy, nginx, Traefik and Render. By default the app trusts nobody's forwarding headers.
- You are responsible for the machine's updates, firewall, disk space and backups, and for the data it holds.
