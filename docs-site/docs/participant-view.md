---
id: participant-view
title: What participants see
slug: /participant-view
---

This page follows one participant through a session of the demo study `strategy_demo`, screen by screen, and says what is stored at each point. The screens are real screenshots of the demo, taken by a script (`web/scripts/docs-shots.mjs`) from a local copy. Your own study will differ in its texts, task types and flow, which come from the [config file](study-config.md).

The stored fields are taken from `engine/state.py` and `api/models.py`; the field names are the ones in the exported files (see the [data dictionary](data-dictionary.md)).

:::caution
This is a demonstration. The puzzles and the strategies are invented, and nothing a visitor enters on the demo is used in research. Demo sessions are deleted after 24 hours.
:::

## Who is this for?

Researchers who want to know what their participants go through and what the template keeps of it, and anyone reviewing the study for ethics or data protection. For the other side, see [Using the study dashboard](study-dashboard.md).

## What every step stores

The server keeps the whole session. Every screen with a Continue or Submit button stores one row in `responses.csv` with the kind of step (`step_kind`), the time it took (`response_ms`, measured on the server from when it showed the screen to when it received the answer) and a timestamp. Rows for screens with more to record are described below. The session itself has one row in `sessions.csv`: participant id, experiment id and study key (from the study link), participant type, the counterbalancing cell, the seed, status (`in_progress`, `complete` or `screened_out`), start and end time, and the commit of the code that started it. The correct answer to a scored puzzle, and to the attention puzzle, is never sent to the browser; scoring is done on the server. Two kinds of screen do show an answer on purpose: the feedback after a practice puzzle shows the correct option, and a worked example shows its solution and answer (it teaches and is not scored).

## The session in order

### 1. The link and Begin

![The first screen: the participant id and the Begin button](@site/static/img/walkthroughs/participant/entry.jpg)

A study link carries the participant id (for example from a platform). On the demo a visitor can also type any id. Pressing Begin starts the session. **Stored:** a new session, with the participant id, the cell it was assigned and a seed. The session token is kept in the browser tab, not in the address.

### 2. Consent

![The consent screen](@site/static/img/walkthroughs/participant/consent.jpg)

What the study involves, that taking part is voluntary, and what is recorded. **Stored:** a response with `step_kind` consent and the value `true`. Someone who stops here has a session row and this one response, nothing more.

### 3. Instructions

![The instructions screen](@site/static/img/walkthroughs/participant/instructions.jpg)

Instructions written from the config: the kinds of puzzle, whether a strategy comes with some of them, and when it is shown. They do not say which condition is expected to do better or where a strategy came from. **Stored:** a response with `step_kind` instructions and `response_ms`.

### 4. Practice puzzles

![A practice puzzle](@site/static/img/walkthroughs/participant/practice.jpg)

Unscored practice, one puzzle of each task type (three in the demo). **Stored:** the option chosen, the time, the scratch pad text and the browser events (see below). No score is stored for practice, so it cannot enter the analysis.

![Feedback after a practice puzzle](@site/static/img/walkthroughs/participant/practice_feedback.jpg)

After each practice answer the participant is told what they chose and whether it was correct. This feedback screen is shown by the page and is not stored.

### 5. Comprehension check

![The comprehension check](@site/static/img/walkthroughs/participant/comprehension.jpg)

Questions about the instructions. In the demo there are two, and a participant has two attempts. A failed attempt does not say which questions were wrong. That is the default (`show_wrong_questions: false`): when there are as many attempts as answer options, telling people which question was wrong lets a guesser pass by elimination, and the check would screen no one. `cli validate` warns if you turn it on with that many attempts. After two failed attempts the session ends with a polite "thank you" screen and the status `screened_out`. **Stored:** each attempt: the option chosen for each question, the questions answered wrongly, and the value `passed` or `failed`.

### 6. Strategy and worked example

![The strategy shown before an aided block](@site/static/img/walkthroughs/participant/aid.jpg)

Before each block that has the aid, the participant reads it, labelled with the study's own word (here "Strategy"). Where it came from is never shown.

![A worked example](@site/static/img/walkthroughs/participant/example.jpg)

Then comes a worked example, a solved puzzle of the same task type with its steps and its answer, shown on purpose because it teaches and is not scored. **Stored:** one row for each of the two screens. Both rows have the step kind, the block, the task type, `aided` (true) and `response_ms`. The strategy screen's row also has `aid_source`, the source of the strategy shown. The worked example's row has `aid_source` `none`, because the example is not an aid. Neither row has an arm: the arm is stored only on the rows of the puzzles (`arm`, in a study with aid arms).

### 7. Puzzles, with and without the aid

![A puzzle with the strategy beside it and the scratch pad](@site/static/img/walkthroughs/participant/item-aided.jpg)

![A puzzle without a strategy](@site/static/img/walkthroughs/participant/item-plain.jpg)

A block is a group of puzzles of one task type. In an aided block the strategy stays beside each puzzle; in an unaided block there is nothing beside it. A scratch pad is offered for working-out; it is optional and the page asks the participant not to type personal details. **Stored for each puzzle:** the option chosen, whether it was correct (worked out on the server), `response_ms`, the task type, whether the block was aided, `aid_source`, the scratch pad text (only because this study sets `record: true`; up to 5,000 characters), the browser events the study logs (`paste`, `copy`, `blur`, `visibility`, each with a time, at most 200 a puzzle; the participant's browser stops collecting at 200 and the server enforces the same limit, so the stored count of dropped events is normally 0), and the content of a hidden field that people do not see and scripts may fill (the honeypot; only its first 100 characters). The events and the honeypot feed the exclusion rules and quality flags.

One of the puzzles in each session is an attention check. It looks and numbers like the others, with the same strategy beside it when its block is aided, and the page does not say which one it is. It is not scored and is not part of the accuracy figures; it is stored with `is_attention` true, and one of the exclusion rules is failing it.

On a phone the same screens stack in one column:

![A puzzle with the strategy on a 390 pixel wide screen](@site/static/img/walkthroughs/participant/item-aided-phone.jpg)

### 8. Recall question and feedback

![The recall question after a block](@site/static/img/walkthroughs/participant/recall.jpg)

After each block the participant is asked, in a sentence or two, how they worked out the answers, and then sees a short "group finished" screen.

![The group finished screen](@site/static/img/walkthroughs/participant/feedback.jpg)

**Stored:** the recall text (up to 1,000 characters) as the value of a `recall` row, and a `feedback` row with the time.

### 9. Final question

![The final question](@site/static/img/walkthroughs/participant/final.jpg)

A question the config names; the demo asks whether the participant used anything outside the page, such as a search engine, a chat assistant or another person, and says that the answer is only used to describe the data. **Stored:** the text of the answer (up to 1,000 characters) as the value of a `final` row.

### 10. Debrief and completion code

![The thank-you screen with the completion code](@site/static/img/walkthroughs/participant/complete.jpg)

The last screen is the debrief and, in the demo, a completion code to copy. A study can instead send the participant on to another address with the code added. A live study must write its own consent and debrief text; the built-in texts are refused when a study is launched live. **Stored:** the session becomes `complete` and gets an end time. The completion code is not stored: it is worked out from the session and a server secret when the screen is shown, so a reload shows the same code, and the researcher can list the codes with `cli completion-codes`.

![The thank-you screen on a 390 pixel wide screen](@site/static/img/walkthroughs/participant/complete-phone.jpg)

## Explain mode

![A puzzle with the explain mode panel open](@site/static/img/walkthroughs/participant/explain.jpg)

The demo has a switch in the page header, "Explain mode". When it is on, a panel above the screen says what the step is for, lists the design decisions behind it and shows an abridged copy of the stored record (under the heading "Stored response, abridged"): the step kind, task type, whether it was aided, the aid source and the time, with the stored field names. Once the attention puzzle has been answered, its record also carries `step: "attention"`, a label that appears only in explain mode and only after the answer, so it cannot give the item away beforehand. The full record, including the answer and the scratch pad text, is stored but not shown there. It never shows an answer, a score or the correct option, and in a study with aid arms it leaves out the aid's source so that it cannot tell the participant which arm they are in. Explain mode exists only in demo mode: the server refuses it for live studies, whatever the config says.

## What is simulated

The sessions in the Data section of the demo dashboard are not people who took part: they were not made by people using these screens. Simulated people are generated by the analysis code (`analysis/simulate.py`) and written straight into the database by `agents/harness.py`; they never go through the API or the screens. Scripted bots do use the API, with the same steps and the same server-side scoring, but no bot uses the screens. A visitor's own session is real in the sense that it is stored the same way, but demo data is deleted after 24 hours and is flagged as demo. See [Limitations](limitations.md).

## Try it

Open the participant preview of the demo study: [https://ams-web-rqvg.onrender.com/s/strategy_demo](https://ams-web-rqvg.onrender.com/s/strategy_demo). Enter any participant id, press Begin and go through the session; turn on Explain mode to see what is stored at each step.
