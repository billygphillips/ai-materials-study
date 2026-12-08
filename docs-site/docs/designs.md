---
id: designs
title: Designs and counterbalancing
slug: /designs
draft_by_agent: true
---

import CounterbalanceDiagram from '@site/src/components/CounterbalanceDiagram';

A design says who sees what, and in which order. The template turns the design in your [config file](study-config.md) into a fixed list of **cells**, one per combination of the things you want to vary on purpose, and gives each new participant the next cell in the list. Cycling through the cells evenly is what balances the study. This page explains how the cells are built, how to read the balance report, and which settings the template refuses.

:::note
This is a draft written by an agent. The cells and tables come from the same code the app runs; the explanations are checked against that code.
:::

## When to use this

Read this page when you choose between a within and a between design, when you add task types or aid arms and want to know how many cells result, or when the Design section of the dashboard shows a number you want to understand. Setting up the file itself is on [Setting up a study from a config file](study-config.md).

## Within and between designs

`design.type` is `within` or `between`. Every field is listed in the [config reference](config-reference.md#design).

| | Within | Between |
| --- | --- | --- |
| What a participant does | Solves one block for every task type; some blocks come with the aid and some without. | Gets one condition and solves every block under it. |
| What you compare | Each person's accuracy with the aid against their own accuracy without it. | The accuracy of the groups. |
| What the cells vary | The order of the blocks and which task types are aided. | The condition (with aid arms, the arm). |
| Needs | At least 2 task types, so that a person can have both an aided and an unaided block. | `design.conditions` and `design.aided_condition`, or aid arms. |

A within design uses each participant as their own control, which usually lets it detect an effect with fewer participants. It also shows each person both conditions, so a person who has seen an aid may carry something over to an unaided block. Counterbalancing spreads that carry-over across task types and positions; it does not remove it. A between design avoids carry-over and needs more participants, because the comparison is between different people.

The template does not support other designs, such as unequal group sizes, stratified assignment or mixed designs that add a between factor to a within design. The last section lists what is refused.

## How the cells are built

`build_cells` in `engine/design.py` builds the cells from the config alone. The same config always gives the same cells with the same ids (`c01`, `c02`, ...), so the list can be inspected before launch.

### Within design

A cell is a **task order** together with an **aid pattern**.

- **Task orders** come from a cyclic Latin square. The first order is the `task_types` list as written, and each next order moves the first task type to the end. With task types A, B and C the orders are ABC, BCA and CAB. Every task type then appears in every position exactly once, so no task type is always first or last. With `task_order: fixed` there is only the first order.
- **Aid patterns** are the sets of task types that get the aid. A pattern never aids every task type and never aids none, because a participant without both kinds of block would give no within-person comparison. With 3 task types there are 6 patterns.
- **Cells** are every order combined with every pattern: 3 orders and 6 patterns make 18 cells. The question of whether the first block is aided follows from the order and the pattern; it is not crossed in as a separate factor.

The ids do not run through all patterns of the first order and then the second order. Studies stop early and participants drop out, so a partial cycle should be balanced as well. The cells are therefore interleaved: each pattern is followed by its complement (the task types it leaves out), and the order changes with every step. With 3 task types, every block of 6 consecutive cells (`c01` to `c06`, `c07` to `c12`, and so on) contains each pattern once, each order twice and each task type aided 3 times. After 18 participants every order and pattern pair has been used once.

### Between design

There is one cell per condition. The cell of `design.aided_condition` has the aid for every task type; the other cells have no aid. The cells alternate, so `hints_demo` gives `c01` (hint) to the first participant and `c02` (no hint) to the second. `task_order: latin_square` is only accepted with one task type (see the last section).

### Aid arms

With an `arms` block one study compares several aids and, if `include_no_aid` is true, no aid. An arm is one aid library with a declared source (see [Aid arms](study-config.md#aid-arms-and-contrasts)).

- **Between design.** There is one cell per arm (the aid arms in config order, then `no_aid`). A participant gets one arm for every block.
- **Within design.** Each block uses one arm. With K arms (counting `no_aid`) and T task types, task type j gets arm number (j + shift) mod K, and the shift takes each of the K values. The cells cross the T task orders with the K shifts, so there are T times K cells. Across the cells every task type meets every arm equally often, every task type is in every position equally often and every arm is in every position equally often. The cells are listed so that each run of L = lcm(T, K) cells that starts at `c01`, `c01 + L`, `c01 + 2L` and so on goes through all orders and all shifts. A run that starts elsewhere does not: in `arms_demo` (L = 3) the cells `c02` to `c04` have no cell with the order of `task_types` as written. With `task_order: fixed` there is one order and K cells.
- **A within design needs K to be at most T.** Each block has one arm, and a participant has to meet every arm for the within-person comparison. Three arms with two task types are refused when the config is read; the last section shows the message.

<CounterbalanceDiagram />

### How a participant gets a cell

A new session takes the cell at position `counter mod number of cells`, where the counter is the number of sessions allocated so far for that config (`assign` in `engine/assign.py`). The counter includes sessions that were abandoned or never finished, so the cells fill in the order that people start, not in the order that they finish. A live study stops allocating at `caps.max_sessions`; see the [live notes](config-reference.md#live-mode-at-a-glance). If you plan a number of participants that is not a multiple of the number of cells, some cells are used one time more than others. In a demo between design a visitor may choose their condition; that session still uses a counter value but does not take the cell the counter pointed to, so a demo with chosen conditions is not balanced by the rotation. Completed sessions can be more unbalanced than started sessions when some cells lose more people.

Which items a participant sees and which aid text they get are chosen at random for each session, within the cell. They are not part of the cells.

## The balance report

`balance_report` counts the cells themselves. It does not count participants: it says whether the **plan** is balanced, and it cannot say whether the data collected so far are. For a within design it reports, per task type, how many cells aid it and how many do not, in which block positions it appears, and the share of cells whose first block is aided. For a between design it reports the cells per condition. With aid arms in a within design it adds two more tables: how many cells give each task type each arm, and how many put each arm in each block position.

The Design section of the study dashboard shows the cells and this report (under "Balance report", with a line saying that the engine counted it from the cells), and `GET /api/studies/{id}/design` returns the same data.

Two readings are worth checking before launch:

- **Equal counts are the goal.** In the tables below every count within a table is equal, except the share of cells with an aided first block, which is a half in `strategy_demo` and two thirds in `arms_demo`. In `arms_demo` two of the three arms are aided, so an aided block comes first more often than an unaided one. If that matters for your question, add task types or change the arms.
- **Balance holds for complete cycles.** The counts are equal only after all cells have been used the same number of times. A stopped study is balanced to the extent that its sessions fill the last cycle. The interleaving keeps partial cycles reasonably balanced; it does not make them exact.

### Tables from the three demo configs

The tables are generated by `uv run python -m cli design-tables` from `config/strategy_demo.yaml`, `config/hints_demo.yaml` and `config/arms_demo.yaml`. A test and a CI check (`design-tables --check`) fail when the committed text differs from what the code produces, so these numbers cannot go out of date.

{/* BEGIN generated: balance tables (cli design-tables). Do not edit by hand. */}

### `strategy_demo` \{#tables-strategy-demo}

Config `config/strategy_demo.yaml`: within design, 3 task type(s), `task_order: latin_square`. It has **18 cells**.

| Task type | Cells aided | Cells unaided | In block 1 | In block 2 | In block 3 |
| --- | --- | --- | --- | --- | --- |
| `truth_chain` | 9 | 9 | 6 | 6 | 6 |
| `swap_tracking` | 9 | 9 | 6 | 6 | 6 |
| `order_deduction` | 9 | 9 | 6 | 6 | 6 |

The first block is aided in 9 of 18 cells.

<details>
<summary>All 18 cells of <code>strategy_demo</code></summary>

| Cell | Block order | Aided task types |
| --- | --- | --- |
| `c01` | `truth_chain` → `swap_tracking` → `order_deduction` | `truth_chain` |
| `c02` | `swap_tracking` → `order_deduction` → `truth_chain` | `swap_tracking`, `order_deduction` |
| `c03` | `order_deduction` → `truth_chain` → `swap_tracking` | `swap_tracking` |
| `c04` | `truth_chain` → `swap_tracking` → `order_deduction` | `truth_chain`, `order_deduction` |
| `c05` | `swap_tracking` → `order_deduction` → `truth_chain` | `order_deduction` |
| `c06` | `order_deduction` → `truth_chain` → `swap_tracking` | `truth_chain`, `swap_tracking` |
| `c07` | `swap_tracking` → `order_deduction` → `truth_chain` | `truth_chain` |
| `c08` | `order_deduction` → `truth_chain` → `swap_tracking` | `swap_tracking`, `order_deduction` |
| `c09` | `truth_chain` → `swap_tracking` → `order_deduction` | `swap_tracking` |
| `c10` | `swap_tracking` → `order_deduction` → `truth_chain` | `truth_chain`, `order_deduction` |
| `c11` | `order_deduction` → `truth_chain` → `swap_tracking` | `order_deduction` |
| `c12` | `truth_chain` → `swap_tracking` → `order_deduction` | `truth_chain`, `swap_tracking` |
| `c13` | `order_deduction` → `truth_chain` → `swap_tracking` | `truth_chain` |
| `c14` | `truth_chain` → `swap_tracking` → `order_deduction` | `swap_tracking`, `order_deduction` |
| `c15` | `swap_tracking` → `order_deduction` → `truth_chain` | `swap_tracking` |
| `c16` | `order_deduction` → `truth_chain` → `swap_tracking` | `truth_chain`, `order_deduction` |
| `c17` | `truth_chain` → `swap_tracking` → `order_deduction` | `order_deduction` |
| `c18` | `swap_tracking` → `order_deduction` → `truth_chain` | `truth_chain`, `swap_tracking` |

</details>

### `hints_demo` \{#tables-hints-demo}

Config `config/hints_demo.yaml`: between design, 1 task type(s). It has **2 cells**.

| Condition | Cells |
| --- | --- |
| `hint` | 1 |
| `no_hint` | 1 |

<details>
<summary>All 2 cells of <code>hints_demo</code></summary>

| Cell | Condition | Aided task types |
| --- | --- | --- |
| `c01` | `hint` | `anagram` |
| `c02` | `no_hint` | none |

</details>

### `arms_demo` \{#tables-arms-demo}

Config `config/arms_demo.yaml`: within design, 3 task type(s), `task_order: latin_square`, 3 arms (`ai_strategy`, `generic_tip`, `no_aid`). It has **9 cells**.

| Task type | Cells aided | Cells unaided | In block 1 | In block 2 | In block 3 |
| --- | --- | --- | --- | --- | --- |
| `truth_chain` | 6 | 3 | 3 | 3 | 3 |
| `swap_tracking` | 6 | 3 | 3 | 3 | 3 |
| `order_deduction` | 6 | 3 | 3 | 3 | 3 |

The first block is aided in 6 of 9 cells.

Cells giving each task type each arm:

| Task type | `ai_strategy` | `generic_tip` | `no_aid` |
| --- | --- | --- | --- |
| `truth_chain` | 3 | 3 | 3 |
| `swap_tracking` | 3 | 3 | 3 |
| `order_deduction` | 3 | 3 | 3 |

Cells putting each arm in each block position:

| Block | `ai_strategy` | `generic_tip` | `no_aid` |
| --- | --- | --- | --- |
| 1 | 3 | 3 | 3 |
| 2 | 3 | 3 | 3 |
| 3 | 3 | 3 | 3 |

<details>
<summary>All 9 cells of <code>arms_demo</code></summary>

| Cell | Block order | Arm in each block |
| --- | --- | --- |
| `c01` | `truth_chain` → `swap_tracking` → `order_deduction` | `truth_chain`: `ai_strategy`, `swap_tracking`: `generic_tip`, `order_deduction`: `no_aid` |
| `c02` | `swap_tracking` → `order_deduction` → `truth_chain` | `truth_chain`: `generic_tip`, `swap_tracking`: `no_aid`, `order_deduction`: `ai_strategy` |
| `c03` | `order_deduction` → `truth_chain` → `swap_tracking` | `truth_chain`: `no_aid`, `swap_tracking`: `ai_strategy`, `order_deduction`: `generic_tip` |
| `c04` | `swap_tracking` → `order_deduction` → `truth_chain` | `truth_chain`: `ai_strategy`, `swap_tracking`: `generic_tip`, `order_deduction`: `no_aid` |
| `c05` | `order_deduction` → `truth_chain` → `swap_tracking` | `truth_chain`: `generic_tip`, `swap_tracking`: `no_aid`, `order_deduction`: `ai_strategy` |
| `c06` | `truth_chain` → `swap_tracking` → `order_deduction` | `truth_chain`: `no_aid`, `swap_tracking`: `ai_strategy`, `order_deduction`: `generic_tip` |
| `c07` | `order_deduction` → `truth_chain` → `swap_tracking` | `truth_chain`: `ai_strategy`, `swap_tracking`: `generic_tip`, `order_deduction`: `no_aid` |
| `c08` | `truth_chain` → `swap_tracking` → `order_deduction` | `truth_chain`: `generic_tip`, `swap_tracking`: `no_aid`, `order_deduction`: `ai_strategy` |
| `c09` | `swap_tracking` → `order_deduction` → `truth_chain` | `truth_chain`: `no_aid`, `swap_tracking`: `ai_strategy`, `order_deduction`: `generic_tip` |

</details>

{/* END generated: balance tables */}

## Combinations that are not supported

The template refuses these instead of ignoring them. Each is reported by [`cli validate`](study-config.md#checking-a-config-with-cli-validate), and the app does not start while a configured study has one.

| Setting | Refused when | Why |
| --- | --- | --- |
| `design.type: within` | `condition_assignment` is not `balanced_per_task` | Within designs balance the aid per task type. |
| `design.type: within` | `starting_condition` is `aided` or `unaided` | Only `balanced` is built: the starting condition follows from the task order and the aid pattern. |
| `design.type: within` | fewer than 2 task types | There would be no aided and unaided block in the same person. |
| `design.type: within` | `design.conditions` or `design.aided_condition` is set | A within design has no conditions to name. |
| `design.type: between` | `condition_assignment` is not `balanced` | Between designs balance across participants. |
| `design.type: between` | `starting_condition` is not `balanced` | It has no meaning without several conditions in one person. |
| `design.type: between` | `task_order: latin_square` with more than one task type | The cells of a between design do not rotate the task order. Use `fixed`. |
| `design.type: between` without arms | `conditions` missing, fewer than 2 conditions, or `aided_condition` not one of them | There is no aided condition to compare. |
| `arms` with a between design | `design.conditions` or `design.aided_condition` is set | The conditions come from the arms. |
| `arms` with a within design | more arms (counting `no_aid`) than task types | Every participant must meet every arm. |
| `arms` | fewer than 2 arms counting `no_aid`, or no `no_aid` and no declared contrast | There is nothing to compare. |

The rule that a within design cannot have more arms than task types, as it is printed, for a copy of `arms_demo` with two task types:

```text
$ uv run python -m cli validate config/my_study.yaml
ERROR  config/my_study.yaml: (config): Value error, a within design with arms needs at least as many task types as arms, but there are 3 arms (['ai_strategy', 'generic_tip', 'no_aid']) and 2 task types. Each block uses one arm, and every participant must meet every arm to compare arms within a person, so a study with more arms than blocks would leave some arms unseen. Use fewer arms, add task types, or use a between design
```

And a setting that the config accepts but the design does not build (`starting_condition: aided`):

```text
$ uv run python -m cli validate config/my_study.yaml
ERROR  config/my_study.yaml: design: only starting_condition: balanced is supported (got aided); the starting condition follows from task order and aid pattern
```

Some limits are not errors but are worth knowing:

- Every cell has the same weight. There is no unequal allocation, for example twice as many participants in a control group.
- Cells do not depend on participant characteristics. There is no stratified or adaptive assignment.
- With T task types a within design without arms and with `task_order: latin_square` has `T × (2^T − 2)` cells. The number grows quickly: 4 task types give 56 cells and 5 give 150. Plan the sample size with that in mind, and note that a number of participants well below the number of cells uses only part of the list.
- The balance report describes the plan. The Data section of the dashboard counts the sessions collected, by participant type, and does not recompute the balance of the cells they were given.
