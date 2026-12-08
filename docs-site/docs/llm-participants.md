---
id: llm-participants
title: Testing language models as participants
slug: /llm-participants
draft_by_agent: true
---

A study in this template can be taken by a language model as well as by people. The model goes through the same steps, sees the same puzzles, aids and instructions as text, and its answers are scored by the server in the same way. Its sessions are labelled `llm_agent`, with the provider, the model and the settings stored beside them.

**What a result means.** A result describes that model, with those settings, on that day, on this study. It is not a result about people, and not about "AI" in general: another model, another prompt or another temperature can give a different answer. That is why the results are never pooled with people's, and why the comparison page and command name the model and its settings in every row.

## What it does

- A command, `python -m cli llm-run`, starts sessions through the agent route of an API you run on your own machine. It needs the agent token (`AGENT_TOKEN`, the same one the scripted bots use).
- For every step it shows the model the text a participant would read: the step text, the puzzle and its options, the aid and its label when one is shown, the worked example, the comprehension questions. It asks for the answer in a fixed format (`ANSWER: <option id>`) and sends that choice back.
- Answer keys are never sent: the API holds them to score the answers, but never sends them to any participant, a model included.
- Nothing in the deployed website calls a model provider. The runner is a local command, and the API never loads provider code. The public demo shows no live model: a pre-recorded run is shown only once it has been recorded and added (see "Recording a real run", below).

## Providers

Two clients are built, both with plain HTTP calls (no provider software is installed):

| Provider | `--provider` | Key variable | Example |
|---|---|---|---|
| Anthropic (Claude) | `anthropic` | `ANTHROPIC_API_KEY` | `python -m cli llm-run --study strategy_demo --model claude-haiku-5-5` |
| OpenAI | `openai_compatible` | `OPENAI_API_KEY` | `python -m cli llm-run --study strategy_demo --provider openai_compatible --model <model name>` |
| OpenRouter (Gemini, Llama, Mistral and others) | `openai_compatible` | `OPENROUTER_API_KEY` with `--api-key-env OPENROUTER_API_KEY` | `... --provider openai_compatible --base-url https://openrouter.ai/api/v1 --api-key-env OPENROUTER_API_KEY --model <model name>` |
| A model on your own machine (Ollama) | `openai_compatible` | none | `... --provider openai_compatible --base-url http://localhost:11434/v1 --model <model name>` |
| LM Studio, vLLM and similar local servers | `openai_compatible` | none | `... --base-url http://localhost:1234/v1 --model <model name>` (vLLM usually `http://localhost:8000/v1`) |

The default model for `anthropic` is `claude-haiku-5-5`; change it with `--model` (for example `claude-sonnet-5-5` or `claude-opus-5-5`). For `openai_compatible` you always name the model. Model names change; check the provider's list.

**Local models.** A model on your own machine makes no paid calls, and the study materials and the answers stay on that machine. A server on this machine needs no key. Any other address needs one, and the runner refuses to start without it.

## Keys

- The key is read from the environment or from a `.env` file in the folder you run the command in. It is never taken as a command-line argument, so it does not appear in your shell history.
- It is sent only in the request header to the provider. It is not logged, not printed, not stored in the database, not written into the session's provenance, and not in the export. A test plants a made-up key and searches the logs, the database rows, the provenance, the record file and the export for it, for both providers. Error messages from a provider are scrubbed of the key before they are shown.
- Plain `http://` is refused unless the address is on this machine. A base URL that contains a user name, password, query string or fragment is refused, so a key pasted into one cannot end up in a record. Provenance stores only the host of the endpoint (for example `api.openai.com` or `localhost:11434`), never its path.
- Keep `.env` out of version control. This repository's `.gitignore` already does.

## Before you spend anything: a dry run

```
python -m cli llm-run --study strategy_demo --sessions 2 --dry-run --show-prompts
```

A dry run builds the prompts on a private throwaway copy of the API, makes no model call, reads no key, stores nothing, and prints the prompts (with `--show-prompts`), the number of planned calls and a rough count of prompt tokens.

## Caps

| Cap | Option | Default | Limit |
|---|---|---|---|
| Sessions in a run | `--sessions` | 1 | 100 |
| Tokens the model may write per call | `--max-tokens-per-call` | 400 | - |
| Tokens (sent plus written) in the whole run | `--max-total-tokens` | 200,000 | - |

The total cap is hard. Before every call the runner estimates the prompt pessimistically (two characters a token, scaled up by the worst ratio the provider has reported so far), and allows the model only as many output tokens as fit in what is left, never more than the per-call cap. After the call it adds the provider's own counts. If what is left cannot fit a minimal call, the run stops and says so. Providers can still count a first, unusual prompt above the estimate, so treat the cap as tight rather than to the token; leave some margin in your own budget.

Errors. Rate limits (429), overload (529), server errors (5xx), timeouts and dropped connections are retried up to three times with a doubling pause (2, 4, 8 seconds, or the provider's `retry-after`). If the call still fails, the run ends cleanly: the report is printed and the `--record` file is written with every session so far, the cut-off one marked with the reason. Other errors (a refused setting, a wrong key) are not retried. A call that timed out may still have been processed and billed by the provider, and its tokens are not in the runner's count, so the real bill can be a little above the cap.

## Costs

The runner does not know prices and does not state one. Work it out from your provider's price page, which changes. What it can tell you is the number of tokens. For the demo study `strategy_demo`, one session is about 15 model calls. A dry run gives these rough counts (about four characters a token):

| `--context` | Prompt tokens for one session (sum over the calls) | Most the model may write |
|---|---|---|
| `session` (default) | about 29,000 | 15 calls x 400 = 6,000 |
| `item` | about 3,000 | 6,000 |

The dry-run figures are a floor, not a forecast. They leave out the model's own replies, which `session` context carries into every later call, and any retry of an unreadable answer. A worst case from the caps: with `C` calls per session (15 here, more with retries), `P` the dry-run prompt tokens per session, and per-call cap `M`, a `session` run can use up to `P + M x C x (C + 1) / 2` tokens per session (each reply may be repeated in all later calls), and an `item` run up to `P + M x C`. For the demo study with `M` = 400 that is about 29,000 + 48,000 = 77,000 tokens per session in `session` context in the very worst case, far above the dry-run figure. Real replies are usually much shorter than the cap. Set `--max-total-tokens` from your own worst case, check the provider's price page, and do one real session first.

Some models think before they answer by default, and thinking tokens count against the output cap and are billed as output. A reply can then be cut off before the `ANSWER:` line. Such a reply is recorded as its own outcome (`cut_off_before_answer`, with the provider's stop reason), not guessed. Raise `--max-tokens-per-call` if you see it. A local model has no per-token price.

## Settings that change what is measured

- `--context session` (default): one conversation per session, so the model sees the instructions, the strategy page, the worked example and its own earlier answers, as a person remembers them. `--context item`: every step is sent alone, with only what that step shows. The choice is stored with each session and shown in every report.
- `--temperature`: sent only when you give it; otherwise the provider's default is used and the record says so. Some models refuse sampling settings such as temperature (the provider returns an error); check the provider's current model documentation before setting it.
- `--max-tokens-per-call`: a model that needs to reason at length may be cut off before it answers; its answer is then unreadable (see below).

## How answers are read

The model is asked to end its reply with `ANSWER: <option id>`. The last such line is matched to an option id or option text exactly (ignoring case, brackets and quotes). If there is no such line, or it names no option, or names more than one, the answer is unreadable. It is not guessed: the model is asked once more, and if it fails again that session stops where it is and the run goes on with the next session. The stopped session stays `in_progress`, so the incomplete-session exclusion applies, and the run report lists it with the reason. A reply cut off at the token cap before an answer is recorded as such. Only the token cap or a provider error that survives its retries ends the whole run.

## Differences from people

- **Text, not screens.** A model reads the text of each step. It does not see the layout, the scratch pad, the buttons or the timing of a page. Nothing it is given is hidden from people, and nothing people see is hidden from it, but how it is presented differs.
- **Memory.** Set by `--context`, see above. People remember the study; whether a model does is your choice.
- **Consent.** A model cannot consent. The runner sends the consent step automatically, so that the session can proceed. Do not read these sessions as informed consent.
- **Response times are not comparable.** They measure how long a provider took to answer, not thinking. The timing checks (too fast, uniform timing) are for people and will flag models. The results by participant type do not mix them, and the comparison below does not apply the timing rules to models.
- **Reasoning is stored.** The model's whole reply (the reasoning before its answer) is sent as the response's scratch text, cut at the scratch-pad limit of 5,000 characters. The server stores it only if the study records the scratch pad (`flow.scratch_pad.record`). Read it as text the model wrote, not as a record of how it computed the answer.
- **No browser mode.** An agent that operates the real web page, as a person does, is not built. It is a known limitation: here the model is given text and answers in a format.
- **Provider behaviour changes.** Models are updated and retired behind the same name. Record the date and the exact model name; both are stored (model name in provenance, date in the session's start time).

## Reading the results

- The Data section, the primary analysis and the export report `llm_agent` on its own line, never pooled with `human`, `human_demo`, `bot` or `simulated`. In `sessions.csv` the column `agent_info` holds the provider, model, endpoint host, temperature, token cap per call, prompt version, context, and whether the run was recorded earlier; `provenance.json` lists each distinct setting in `language_model_settings`.
- A separate, labelled comparison of people with language models is a command:

```
python -m cli llm-compare --study strategy_demo --database-url sqlite:///study.db
```

It prints, for each model group (provider, model, endpoint host, prompt version, context, temperature) and each condition, the accuracy of people, the accuracy of the model, the difference and a 95% bootstrap interval, with the sizes of both groups. It first lists, for each model group, the sessions started, counted (complete), screened out and stopped; pass the run's record file with `--record` to see each stopped session's reason. People who are excluded by the study's rules are left out; for models, complete sessions count, so stopped sessions are dropped (and shown): read the model's accuracy with that in mind, because it describes only the sessions that finished. Groups are split by provider, model, endpoint host, prompt version, context and temperature; the Data section still shows all models as one `llm_agent` row. With fewer than 10 sessions in a group it says the result is very uncertain. It does not show a comparison of response times. The dashboard has no comparison page yet.

## Recording a real run (for the demo and for archiving)

A run can be written to a record file and imported later without any model call. The public demo contains no real model's results until someone records and adds a run. Steps for the person who pays for it:

1. Start a fresh local API with the demo study and `AGENT_TOKEN` set, on an empty database (the order of sessions fixes each session's condition; the importer reproduces it only from an empty database).
2. Put the key in `.env`. Run a dry run, then a small real run with a label that names what it is:

```
python -m cli llm-run --study strategy_demo --model claude-haiku-5-5 --sessions 6 \
  --max-total-tokens 250000 --label "claude-haiku-5-5, recorded 2026-12" --record llm_run.json
```

3. Look at `llm_run.json`: it holds the model's replies and answers, no key. Import it into a new SQLite file:

```
python -m cli llm-import --record llm_run.json --config config/strategy_demo.yaml --database-url sqlite:///recorded.db
```

The import replays the answers through the real API, so the scores are the server's, and labels the sessions `llm_agent` with `recorded: true` and your label. A record that does not fit the study (a different version, items or aids) is refused with a message.

A tiny record of a **fake** model, `tests/fixtures/llm_run_fake.json`, exists only to test the importer. It is marked `FAKE MODEL` and is not a real model's result; it is not part of the demo dataset.

## Limits

- One run is a small sample of one model's behaviour; models answer differently from call to call when the temperature is above zero.
- A study written for people may not suit a model (for instance, the scratch pad, the attention item, or a recall question).
- The price, the model names and the providers' rules change. The runner does not check any of them.
- The agent token and the studies must be on your own machine or deployment. The public demo never accepts agent sessions, because `AGENT_TOKEN` is not set there. The runner also refuses an API address that is not on this machine unless you pass `--allow-remote`.
