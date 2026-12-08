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

1. Get the code: `git clone https://github.com/billygphillips/ai-materials-study && cd ai-materials-study`.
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

## Updating

Take a backup, then `git pull`, update `GIT_COMMIT` in `.env`, and run the `up -d --build` command again. Database changes are applied when the API starts. They are not undone by going back to an older version.

## Limits

- One machine and one API process. There is no failover: if the machine is off, the study is off.
- The limits on session starts and similar requests are kept in memory per process: restarting the API resets them.
- If another proxy sits in front of the bundled web server (for example your institute's), the address the app sees may be that proxy's. See "Client address behind a reverse proxy" in `docs/deploy.md` for Caddy, nginx, Traefik and Render. By default the app trusts nobody's forwarding headers.
- You are responsible for the machine's updates, firewall, disk space and backups, and for the data it holds.
