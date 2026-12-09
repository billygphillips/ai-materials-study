---
id: simulation
title: Testing the analysis on simulated data
slug: /simulation
---

import CiDiagram from '@site/src/components/CiDiagram';

Before you collect data, you can run your planned analysis on simulated participants whose true effect you chose yourself. If the analysis hands back an estimate close to the effect you put in, with a confidence interval that contains it, you know the pipeline works on your design. This page walks through one seeded example, explains parameter recovery and the power curve, and says what a simulation cannot tell you.

The commands, output, numbers and the figure on this page are produced by the commands shown (see "Where the numbers come from" at the end).

## When to use this

Use it when you write a config and want to check that the planned analysis and exclusion rules behave, when you choose a sample size, or when you change the design and want to see what happens to the estimate. It does not replace a pilot with real people.

## How the simulation works

Simulated participants are not rows made up in a table. Each one starts a real session with the same engine the app uses and answers every step, so the scoring, response times, quality flags and exclusion rules are the real ones. The simulator only decides what a participant does: which option to pick, how long to take, and what the browser reports (the details are in `analysis/simulate.py`).

A normal participant answers correctly with a probability built from four things: the baseline accuracy (default 0.6), a person effect (a between-person spread of 8 percentage points by default), the true aid effect on aided items (default 10 percentage points), and a small penalty for harder items. You can also add shares of inattentive participants, too-fast participants, people who quit, and undeclared bots. Everything is seeded: the same options and seed give the same data. All simulated participants are labelled `simulated`, so they cannot be mistaken for real ones.

## Run one example

1. Check that the config is valid: `uv run python -m cli validate config/strategy_demo.yaml`.
2. Simulate with `cli simulate`, choosing the true effect with `--aid-effect-pp`. It writes a CSV with one row per scored response, and a `.params.json` file that records every option.
3. Run the planned analysis with `cli analyze`. It reports the estimate in percentage points with a 95% percentile bootstrap confidence interval (resampling participants), without and with the study's exclusion rules, and for simulated data it also prints the effect that was put in.

{/* BEGIN generated: worked example (cli simulation-example). Do not edit by hand. */}

### The commands and what they print \{#worked-example}

First the within-person demo, `config/strategy_demo.yaml`. The command simulates 120 people with a true aid effect of 10 percentage points (pp), 5% inattentive and 3% too fast, from seed 1:

```bash
uv run python -m cli simulate config/strategy_demo.yaml --n 120 --seed 1 --aid-effect-pp 10 --inattentive 0.05 --too-fast 0.03 --out simulated.csv
```

```text
OK  120 simulated sessions, 720 scored responses -> simulated.csv
    parameters -> simulated.params.json
```

Then the planned analysis on that file, with bootstrap seed 0:

```bash
uv run python -m cli analyze simulated.csv --seed 0
```

```text
design participant_type exclusions  estimate_pp  ci_low_pp  ci_high_pp   n  n_aided  n_unaided  n_excluded  true_effect_pp note
within        simulated    without         10.2        3.1        17.7 120      120        120           0            10.0     
within        simulated       with         10.9        3.8        18.5 112      112        112           8            10.0     
```

The effect put in was 10.0 pp. Without exclusions the estimate is 10.2 pp with a 95% CI of 3.1 to 17.7. With the study's exclusion rules, which removed 8 of 120 people, it is 10.9 pp with a CI of 3.8 to 18.5. Both intervals contain 10.0. Figure 1 draws them.

### The arms example \{#worked-example-arms}

For a study with aid arms, `config/arms_demo.yaml` has two aid arms and no aid. This run puts in 12 pp for `ai_strategy` and 4 pp for `generic_tip` (252 people):

```bash
uv run python -m cli simulate config/arms_demo.yaml --n 252 --seed 1 --arm-effect ai_strategy=12 --arm-effect generic_tip=4 --out arms.csv
uv run python -m cli analyze arms.csv --config config/arms_demo.yaml --seed 0
```

```text
Planned arm comparisons (first arm minus second; the CI is unadjusted; significance uses p_holm, which is Holm-adjusted across all planned comparisons, per participant type)
participant_type exclusions          kind                   contrast  estimate_pp  ci_low_pp  ci_high_pp  p_boot  p_holm  significant  n_a  n_b   n  n_excluded note
       simulated    without arm_vs_no_aid      ai_strategy vs no_aid       15.212     10.847      19.577   0.001   0.003         True  252  252 252           0     
       simulated    without arm_vs_no_aid      generic_tip vs no_aid        5.026      0.132      10.317   0.045   0.045         True  252  252 252           0     
       simulated    without      declared ai_strategy vs generic_tip       10.185      5.026      15.344   0.002   0.004         True  252  252 252           0     
       simulated       with arm_vs_no_aid      ai_strategy vs no_aid       15.212     10.979      19.444   0.001   0.003         True  252  252 252           0     
       simulated       with arm_vs_no_aid      generic_tip vs no_aid        5.026     -0.265      10.317   0.058   0.058        False  252  252 252           0     
       simulated       with      declared ai_strategy vs generic_tip       10.185      5.159      15.079   0.001   0.003         True  252  252 252           0     
```

The first table that `analyze` prints for an arms study (all aid arms pooled) is left out here: it is not the planned analysis, and its true effect is empty because an arms study has one true effect per arm, not one pooled value. The planned comparisons are the table above, first arm minus second. Without exclusions they gave:

- `ai_strategy vs no_aid`: estimate 15.2 pp, unadjusted 95% CI 10.8 to 19.6, Holm-adjusted p 0.003 (significant at the 0.05 level).
- `generic_tip vs no_aid`: estimate 5.0 pp, unadjusted 95% CI 0.1 to 10.3, Holm-adjusted p 0.045 (significant at the 0.05 level).
- `ai_strategy vs generic_tip`: estimate 10.2 pp, unadjusted 95% CI 5.0 to 15.3, Holm-adjusted p 0.004 (significant at the 0.05 level).

No one was excluded in this run (`n_excluded` is 0), so the two blocks of rows use the same data. Yet `generic_tip vs no_aid` is significant in the first block (Holm-adjusted p 0.045) and not significant in the second (0.058). That is not an effect of the exclusions: each block draws its own bootstrap resamples, so a comparison that sits on the 0.05 line can land on either side. This one does. One simulated run is one draw, so read it as "close to the line", not as a finding either way.

### The stored power curve \{#worked-power}

The Power section of the dashboard for `strategy_demo` shows the curve stored in `analysis/power_results/strategy_demo_power.csv`. It was made with this command (the `Reproduce:` line in the config):

```bash
uv run python -m cli power config/strategy_demo.yaml --effect-pp 10 --baseline 0.6 --person-sd-pp 8 --reps 500 --n-boot 1000 --seed 1 --inattentive 0.05 --too-fast 0.03 --quitting 0.05 --undeclared-bot 0.02 --ns 60,70,80,90,100,110,120,130,140,150,160,170,180,190,200,210,220,230,240,250,260 --out analysis/power_results/strategy_demo_power.csv
```

These rows are read from that file:

| n | Power | MC standard error | Runs that detected the effect |
| --- | --- | --- | --- |
| 60 | 0.396 | 0.022 | 198 of 500 |
| 100 | 0.596 | 0.022 | 298 of 500 |
| 140 | 0.752 | 0.019 | 376 of 500 |
| 160 | 0.812 | 0.017 | 406 of 500 |
| 200 | 0.868 | 0.015 | 434 of 500 |
| 260 | 0.952 | 0.010 | 476 of 500 |

At the planned n of 160, 81.2% of 500 simulated studies found the effect. The simulation's own standard error there is 0.017, so a 95% interval for the power under these assumptions is about 77.8% to 84.6%.

{/* END generated: worked example */}

Why the demo caps equal the planned n: in the demo configs `caps.max_sessions` is set to `analysis.planned_n`, so the study stops at the sample size the power calculation justified, with no extra margin. `planned_n` counts sessions started, not sessions analysed. The simulation already includes about 15% problem participants (inattentive, too fast, quitting, undeclared bots), so the 80% power allows for the roughly 13% of sessions the exclusion rules remove. The effect size, the baseline accuracy, the variation between people and the share of problem participants are assumptions, not data; change them in the `Reproduce:` command and rerun it for your own study. Changing `planned_n` or the cap changes the config hash.

<CiDiagram />

The interval is a range of effects that fit the simulated data. About 95 times in 100 simulated studies it would contain the true effect; in any one study it either does or does not, so one run shows only that the analysis can recover an effect, not how often.

## Parameter recovery

Parameter recovery means: put in an effect you know, run the planned analysis, and check that it gets the effect back. The repository's own tests do this over many seeded runs (100 runs per demo design for clean participants, 60 when 5% of participants of each bad kind are mixed in and the exclusions are applied) and require that the 95% interval contains the true effect in at least 85% of runs and that the mean estimate is within 2 percentage points of the truth (3 with bad participants). The tests observed 93 to 95% with clean participants and 91 to 95% with bad ones after exclusions (`tests/test_simulate_analyze.py`). A percentile bootstrap interval with few resamples and small samples covers a little under 95%, so a rate somewhat below 95% is expected; a rate far below it would point to a bug in the analysis or to an assumption that breaks.

Do the same for your own design: simulate with a few effects, including 0, and check the interval contains the effect and the estimate is close. The dashboard's Results section does this for you in the browser: you choose an effect size, it generates simulated participants and shows whether the planned analysis recovers it, with the 95% interval. See the [study dashboard](study-dashboard.md).

## The power curve

Power is the share of simulated studies in which the planned analysis finds the effect. `cli power` simulates the whole design many times at each sample size, runs the analysis on each, and counts the runs whose 95% interval excludes 0 in the direction of the true effect (for an effect of 0 it counts either side, which gives the false-positive rate). It reports the smallest n that reaches the target (80% by default).

The defaults are quick: 40 runs per n, which leaves power uncertain by about 8 percentage points at one standard error (a 95% band is about twice that, up to roughly 16 points). For a number to plan with, use 500 runs or more per n (`--reps 500`), which takes minutes. Fewer than the default 1000 bootstrap resamples (`--n-boot`) make the false-positive rate too high. Every power result has a Monte Carlo (MC) standard error, the uncertainty that comes from simulating a finite number of studies: for power p from R runs it is the square root of p(1-p)/R, and an approximate 95% interval is the power plus or minus 1.96 times that. The Power section of the dashboard draws the stored curve with an interval for it and the planned n from the config; it can also run a small, bounded check. Both use the demos' settings; see [the study dashboard](study-dashboard.md).

The curve is only as good as its assumptions. It answers "how many people would I need if the effect is this size, the baseline is this, and people vary this much", and the answer moves with each of them. The demo configs record the exact command that made their stored curve in a `Reproduce:` comment, and the table above reads from that stored curve.

## Aid arms

When a study has aid arms, you give each arm its own true effect with `--arm-effect arm=pp` (an arm left out gets `--aid-effect-pp`; `no_aid` has none). `cli analyze --config` then runs the planned comparisons from the config: each aid arm against `no_aid`, and any declared arm-against-arm comparison. The effect is the first arm minus the second. The confidence interval printed beside each is unadjusted for the number of comparisons, so the decision uses `p_holm`, the p-value after a Holm adjustment across all planned comparisons. Because every estimate carries sampling error, an estimate can land some distance from the effect put in (compare the estimates above with the 12 and 4 points put in), and a comparison near the significance line can change side when the exclusions change or the seed does; that is why the power for a study with arms is worked out for the smallest declared contrast. The analysis step is in `analysis/arms.py`.

## Limits

- **Simulation assumptions are not real data.** The simulator knows the true effect because you gave it. Real people differ from the model in ways you cannot list: effects that vary by person or task, answers that depend on the aid's wording, fatigue, and things nobody thought of. A simulated study that recovers an effect shows the analysis is wired correctly. It does not show the effect exists.
- **Power depends on the inputs.** A different baseline, a different person spread or a smaller true effect changes the curve, usually upward in the sample size you need. Check the plan against a smaller effect than your hope.
- **Bot detection is probabilistic.** Simulated bots use the same quality flags and exclusion rules as real ones, but they are heuristics, not proof. A bot that behaves like a careful person can pass, and a careful person who looks like a bot can be flagged. A simulation with bots in it shows how your rules behave on the bots you wrote, not on the ones that will turn up. See [Checking data quality](data-quality.md) and the [limitations](limitations.md).
- **One seed is one draw.** The example above shows a single run; another seed gives a different estimate and interval.

## Where the numbers come from

The commands, their output, the sentences about them and the figure are generated by `uv run python -m cli simulation-example`, which runs `cli simulate` and `cli analyze` in the app's own code and reads the stored power curve. A check in continuous integration (`cli simulation-example --check`) fails when the page or the figure no longer matches, so nothing on this page is typed in by hand.
