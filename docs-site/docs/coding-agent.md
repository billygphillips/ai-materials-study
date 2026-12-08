---
id: coding-agent
title: Setting up a study with a coding agent
slug: /coding-agent
draft_by_agent: true
---

A coding agent is a program such as Claude Code or Codex that reads and edits the files in a project when you ask it to, and runs commands for you. This repository includes written instructions for such an agent, so that it can help you turn a demo config into a study of your own. The agent edits files in your copy of the repository; you read what it did and decide.

:::caution
The agent can be wrong. It can write a config that passes the check and still does not test what you meant, and its power analysis rests on assumptions that you must confirm. Read the diff of every file it changed and the full output of `cli validate` before you use the study. Nothing here replaces your own review of the design, the materials and the wording participants see.
:::

## Who this is for

Use this if you have a coding agent installed in a copy of this repository, you can describe the study you want in words, and you would rather read and correct files than write them. You do not need to program. You do need to answer the agent's questions about the design, because the agent is told to ask rather than guess.

This page does not cover installing a coding agent or the template ([Quick start](quick-start.md)), or what the config fields mean ([config reference](config-reference.md), [Setting up a study from a config file](study-config.md)).

## The setup prompt

Start the agent in the root of the repository and paste this. The repository's `AGENTS.md` already points the agent to the skill file, so this prompt only needs to say what you want:

```text
Follow the skill in .agents/skills/study-setup/SKILL.md. I want to set up a new
study in this repository. Start from the closest demo config in config/.
Ask me about the design before you write anything: within or between
participants, the aid arms, the comparisons I care about and the sample size.
Keep the study in demo mode. Show me the full output of the validation command
each time you run it, and give me a list of what you changed at the end.
```

Agents that do not read `AGENTS.md` by themselves need the first line; it is harmless for those that do.

## Example requests

- "Make a copy of the strategy demo for my own puzzles. I will paste in 24 puzzles with answers and ten strategies that I wrote myself."
- "I want to compare an AI-written strategy, a generic tip and no help, between participants, not within. Use the demo puzzles for now, flagged as fake."
- "Check my config `config/my_study.yaml` and explain every warning in plain words."
- "How many participants do I need to detect a 10 point difference in accuracy? Run the power analysis and tell me what you assumed."
- "Show me the link and the settings I need to run this on Prolific, and the code for putting it in an iframe on our lab page."

## What the agent will do

The skill file tells the agent to:

1. Ask about the design, the study id and the titles before it edits anything.
2. Copy the nearest demo config under a new name and leave the demo untouched.
3. Edit the config, and write or point to puzzles and aids. Every aid carries a `source`: text it writes itself is `source: ai`, a tip that fits any puzzle of a type is `generic`, and `human` is used only for text that you wrote or gave it.
4. Read the config schema with `cli schema` when it is unsure of a field.
5. Run `cli validate`, show you the output and repeat until it says `OK`.
6. Choose the sample size with a full-size `cli power` run that includes dropouts and exclusions (500 or more repetitions), report its uncertainty, say which effect size, baseline and other assumptions it used, round up to a whole number of cells, and write them next to `planned_n` in the config. It also checks recovery with `cli simulate` and `cli analyze`.
7. Explain how to run the study and how to embed it: the study link, the Prolific-style link and completion setting, and the iframe snippet from the [deploy guide](https://github.com/billygphillips/ai-materials-study/blob/main/docs/deploy.md).
8. Tell you at the end what it changed and what is still yours to do.

## What the agent will not do

- Set `mode: live`. If you ask for it, it should say what that changes and wait for your confirmation. A live study also refuses fake materials and the built-in consent and debrief text, so you supply real ones.
- Remove an `is_fake` or `is_demo` flag to make validation pass.
- Label an aid `human` when people did not write it, or invent any other `source`.
- Put secrets, participant ids or an allowlist of ids in a file that is committed to the repository. Real allowlists belong in a file outside it.
- Touch live data: it does not use a real database URL, read `.env`, or run `cli completion-codes` (which prints participant ids; you run it yourself). It does not commit participant data, exports, completion-code output or database files.
- Edit the config of a study that is already collecting data without asking. Any edit changes the config hash and starts a new study record that counts from zero; if you confirm, it bumps `version`.
- Deploy anything, change your hosting settings, or start the app against a real database. Changes to the deployment, such as allowing another site to frame your study, are steps for you.
- Make design choices for you without asking.

The instructions are rules the agent has been given, not locks. A different agent, a long conversation or a badly worded request can lead it to ignore them, so check the result: `grep -n "mode:" config/my_study.yaml` and `grep -c is_fake` on your material files take seconds. The launch guard in `cli validate` is a real check, and refuses `mode: live` with fake materials, but it does not know whether your puzzles are good.

## The skill file

The full file is on the page [The skill file for coding agents](study-setup-skill.md). It is generated from the same file the agent reads in the repository, so what you read is what the agent follows.

## Tested

The first version was tested once, by the agent that wrote the skill and already knew the repository, by following it as the agent: the demo config for aid arms became a new between-participants study with three arms on the invented puzzles, all flagged fake, which passed `cli validate`. One instruction was wrong at first (the demo has to be changed to `condition_assignment: balanced` for a between design) and was corrected. One test is not a guarantee for your study.
