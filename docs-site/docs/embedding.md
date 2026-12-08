---
id: embedding
title: Embedding in oTree, Qualtrics or another page
slug: /embedding
draft_by_agent: true
---

A study can open on its own page or sit inside another page: a survey tool, a lab website, a recruitment platform. Either way the participant arrives through a link that carries their ids, and when they finish they get a completion code, or the page sends them on to another address with the code attached. This page explains the link, the iframe, the two ways to finish, how to check a code, and what changes when a study is `live`.

:::note
This is a draft written by an agent. The facts are checked against the code (`api/completion.py`, `api/routes_participant.py`, `engine/config.py`) and against the deployment notes in `docs/deploy.md` in the repository. How a platform passes values into a link is the platform's business: each platform section links its own documentation.
:::

## When to use this

Use it when participants come from another system that knows who they are (a survey tool, a panel, a course page) and you want the study's data tied to their id there. If you recruit on Prolific, read this page and then [Running a study on Prolific](prolific.md). Real studies run on your own copy of the app ([self-hosting](self-hosting.md)), not on the public demo.

## The study link

A participant opens `https://<your-app>/s/<study_id>` with their ids in the query string.

| What | Default name | Where the name is set |
| --- | --- | --- |
| Participant id (required) | `participant_id` | `participants.id_param` in the config |
| Experiment id (optional; the study id is used when it is missing) | `experiment_id` | `participants.experiment_param` |
| Study key (optional; stored with the session and exported as `study_key`) | `study_key` | fixed, not configurable |

The first two names can be changed so the link can use what the platform already calls its fields. The three names must be different. Ids are trimmed and must be 1 to 200 printable characters. The study key is part of the link the participant sees; it is not a secret.

```yaml
participants:
  id_param: PROLIFIC_PID       # the link carries ?PROLIFIC_PID=...
  experiment_param: STUDY_ID
```

There is one session per participant id per study. Opening the link again resumes the session in the same browser tab; a second browser with the same id is refused. A `live` copy whose link has no participant id shows a plain message and no form.

## Showing the study in an iframe

Put the study link in the `src` of an iframe on the embedding page:

```html
<iframe src="https://<your-app>/s/my_study?participant_id=ABC123&experiment_id=E1"
        title="Study" width="100%" height="800" style="border:0"></iframe>
```

Give the frame enough height (about 800 pixels, more on phones): the study scrolls inside it. The page does nothing to break out of a frame. At the end, inside a frame, it does not move the window by itself; it shows a "Continue to ..." link that opens the redirect address in the top window.

Two settings decide whether the frame loads and works:

1. **Who may frame the site.** The web service sends `Content-Security-Policy: frame-ancestors 'self'` in the Render setup of this repository, so by default no other site can frame it. Add the embedding site's origin to that value, for example `frame-ancestors 'self' https://survey.example.org`. Separate origins with spaces, leave out the trailing slash, and do not use `*`. Do not add `X-Frame-Options`, which cannot list several origins. The API returns only JSON and sets no frame-blocking header. The steps for Render are in `docs/deploy.md`. With the production Docker setup (`docker-compose.prod.yml`), the Caddy web server sends `frame-ancestors 'self' $FRAME_ANCESTORS`: set `FRAME_ANCESTORS` in `.env` (for example `FRAME_ANCESTORS=https://survey.example.org`, several origins separated by spaces) and run `docker compose -f docker-compose.prod.yml up -d` again. The same rules apply (no trailing slash, no `*`).
2. **CORS.** The framed page is the study site itself, so its requests to the API come from the study site's own address, which `CORS_ORIGINS` already lists. The embedding site's address does not go in `CORS_ORIGINS`, because it never calls the API. If you serve the study from a different address, list that one.

**Chrome and local addresses.** Chrome's Local Network Access feature ([Chrome's description](https://developer.chrome.com/blog/local-network-access)) concerns a page on the public internet that reaches a server on the same machine or a private network. A platform page framing a StudyRig site at a public address is not affected. If the study is on `localhost` or a private or intranet address (a pilot from a laptop, an institute-internal server) and the embedding page is on the public internet, Chrome blocks the frame or, at best, asks each participant for permission. Nothing on the researcher's side removes that: the iframe's `allow="local-network-access"` attribute only passes the permission request to the frame, and each participant still has to grant it ([the Local Network Access specification](https://wicg.github.io/local-network-access/)). A study that will be framed by a platform therefore needs a public address. The end-to-end tests switch this check off (`--disable-features=LocalNetworkAccessChecks` in `web/playwright.config.js`) because they frame the app on `127.0.0.1` from a made-up public origin; that flag is for the tests only.

:::caution
Browsers that block third-party storage can lose the session token that lets a page resume after a reload, when the study is framed on another site. The study still runs, but a reload may try to start a new session, and the server refuses a second start for the same participant id. Test in the browsers your participants use, and tell participants not to reload. Opening the study in its own tab, instead of framing it, should avoid the problem, because the page is then not embedded on another site.
:::

## Finishing: a completion code or a redirect

When a session is complete, the response carries a `completion` object, and every later resume carries it too. A participant who was screened out gets none. The config's `participants.completion.mode` chooses what the participant sees:

- `code` shows the code and asks the participant to enter it where they were told to.
- `redirect` shows the code, then goes on to `redirect_url` with `code=<their code>` added to its query. The address comes only from the config, never from the link, so a link cannot send people elsewhere. The config is refused unless the address is `https` (or `http` for `localhost`), and it may not carry a user name, password or `#` fragment.

```yaml
participants:
  completion:
    mode: redirect
    code_prefix: MYSTUDY
    redirect_url: "https://example.org/finished"
```

There are two kinds of code:

- **A code per session** (the default), like `MYSTUDY-ABCDE-FGHIJ`. It is worked out rather than stored: an HMAC of the session id keyed with the server's `COMPLETION_SECRET` and a secret held only in that session's database row. It is the same every time the participant reloads, and it cannot be guessed from another session's code or computed by the participant. Use it when you check each submission yourself.
- **One code for the whole study**, for a platform that gives you a single completion code to hand out. Set `participants.completion.study_code` (letters, digits, `-` and `_`, 4 to 40 characters). Every participant who completes gets exactly that code, and it replaces the per-session one.

### Checking a submitted code

With per-session codes, you list the codes and compare them with what participants submitted. You, the researcher, run this on the machine that can reach the study's database, with the same `DATABASE_URL` and `COMPLETION_SECRET` as the API:

```bash
uv run python -m cli completion-codes --study my_study --complete-only > codes.csv
```

The output is CSV with `participant_id`, `experiment_id`, `participant_type`, `status` and `code`. Without `--complete-only` it lists every session, and the code is empty unless the session is complete. With a different secret the codes will not match. The file holds participant ids, so treat it as study data.

## Platform examples

In each case the link has the same shape. What differs is how the platform fills in the participant's id.

### oTree

Build the study link so that `participant_id` (or the name you set in `id_param`) holds the participant's id in oTree, and decide whether participants come back to oTree through a redirect or by typing the completion code. How oTree puts a value into a link and how it reads a value coming back is described in oTree's own documentation; see [oTree rooms and participant labels](https://www.otree.org/docs/en/latest/rooms.html) and the rest of [the oTree documentation](https://www.otree.org/docs/en/latest/). If you are unsure of the syntax, follow the platform's documentation, not this page.

### Qualtrics

Pass the participant's id to the study in the link, and bring the code back either by asking participants to type it or by using `redirect` mode with a link into your Qualtrics survey, whose query string Qualtrics can read into embedded data. The syntax for putting values into a link and reading them back (including that field names are case-sensitive) is Qualtrics's, so see its pages: [Passing Information via Query Strings](https://www.qualtrics.com/support/survey-platform/survey-module/survey-flow/standard-elements/passing-information-through-query-strings/), [Embedded Data](https://www.qualtrics.com/support/survey-platform/survey-module/survey-flow/standard-elements/embedded-data/) and [Piped Text](https://www.qualtrics.com/support/survey-platform/survey-module/editing-questions/piped-text/piped-text-overview/).

### A plain web page

On your own page, write the link or the iframe yourself and put a unique id in it for each person (for example from your own login or a mailing list). This page does not check the id's origin, so if only invited people should take part, use the allowlist below.

## Only invited participants: the allowlist

`participants.allowlist` (ids written in the config) or `participants.allowlist_file` (a text file with one id per line; blank lines and lines starting with `#` are ignored) limits who can start a session. Set at most one. An id that is not on the list gets the same refusal (403) with the same words, so the answer does not hint at the list or near misses. Ids are compared exactly, case included. The list is read when the API starts, so change the list and restart. Real ids can identify people to you: keep them in a file outside the repository, never in the committed config. `docs/deploy.md` ("The participant allowlist") has the steps for Render.

## What changes in `mode: live`

Demo and live differ in these ways, each checked in the code:

- **A completion secret is required.** The API refuses to start with a live study when `COMPLETION_SECRET` is not set (at least 16 characters). A demo copy starts without it, with a warning, and its codes are then unprotected. Set the secret once before the study starts: changing it later changes every code, including those already given out.
- **Your own consent and debrief text.** A live study must supply its consent text (when consent is on) and its debrief; validation refuses the built-in defaults. It also refuses fake demo materials.
- **The link must carry a participant id.** On a demo copy the page has a box to type an id, so visitors from the list of studies can try it; a live copy has no box.
- **Participants are stored as `human`, not `human_demo`,** and demo-only clean-up of sessions after 24 hours never touches them. Explain mode is forced off, and choosing a condition from the page is refused.
- **The dashboard asks for the researcher token** (`RESEARCHER_TOKEN`).

## Platform rules

:::caution
Recruitment platforms have their own rules about what you may do to participants, for example about attention checks, rejecting submissions and payment. This template flags and can exclude low-quality sessions, but whether you may reject a participant for it is the platform's decision, not the template's. Read the platform's current policy before you launch: for Prolific, its [attention and comprehension check policy](https://researcher-help.prolific.com/en/articles/445153-prolific-s-attention-and-comprehension-check-policy). Other platforms publish their own; this page does not restate any of them.
:::

## Limits

- The page does not check where a link came from; anyone with a valid id in the link can start (use the allowlist to limit it).
- Resuming after a reload relies on browser storage and can fail inside a cross-site frame.
- The per-session code proves the participant finished a session in this app; it does not prove who they are.
- The template has been tested with a plain test page (`web/dev/embed-test.html` in the repository), not against live oTree or Qualtrics installations.
