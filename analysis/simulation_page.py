# ruff: noqa: E501  (the page text is written as long prose lines)
"""The worked example on the docs page "Testing the analysis on simulated data".

`render(root, run_cli)` runs the two commands the page shows (`simulate` and `analyze`, for the
within demo and for the arms demo) in a temporary folder and returns the page block (commands,
their real output, and a sentence about each result) plus the numbers behind the confidence
interval diagram. The power table is read from the stored curve in `analysis/power_results/`.
`python -m cli simulation-example` writes both into the repo and `--check` (run in CI) fails
when what is committed differs, so the page and the figure cannot drift from the code.

`run_cli(argv)` runs one CLI command and returns (exit code, printed text); it is passed in
so this module does not import the CLI.
"""

from __future__ import annotations

import json
import tempfile
from collections.abc import Callable
from pathlib import Path

import pandas as pd

from engine.config import load_config

PAGE_PATH = "docs-site/docs/simulation.md"
DIAGRAM_PATH = "docs-site/src/components/ci_example.json"
BEGIN = "{/* BEGIN generated: worked example (cli simulation-example). Do not edit by hand. */}"
END = "{/* END generated: worked example */}"

WITHIN = "config/strategy_demo.yaml"
ARMS = "config/arms_demo.yaml"
# The numbers the page puts in: shown in the commands and passed to the simulator.
WITHIN_ARGS = ("--n", "120", "--seed", "1", "--aid-effect-pp", "10",
               "--inattentive", "0.05", "--too-fast", "0.03")  # fmt: skip
ARMS_ARGS = ("--n", "252", "--seed", "1", "--arm-effect", "ai_strategy=12",
             "--arm-effect", "generic_tip=4")  # fmt: skip
POWER_CSV = "analysis/power_results/strategy_demo_power.csv"
POWER_PARAMS = "analysis/power_results/strategy_demo_power.params.json"
POWER_SHOWN = (60, 100, 140, 160, 200, 260)

RunCli = Callable[[list[str]], tuple[int, str]]


def _fence(text: str) -> str:
    return "```text\n" + text.rstrip("\n") + "\n```"


def _drop_path_lines(text: str, *prefixes: str) -> str:
    return "\n".join(line for line in text.splitlines() if not line.startswith(prefixes))


def _run(run_cli: RunCli, argv: list[str]) -> str:
    code, text = run_cli(argv)
    if code != 0:
        raise RuntimeError(f"`cli {' '.join(argv[:1])}` failed:\n{text}")
    return text


def _pp(x: float) -> str:
    return f"{x:.1f}"


def check_contains(true: float, rows: list[dict]) -> None:
    """Raise unless every interval holds the effect put in (the page says it does).

    One seeded run can miss by chance; then the page text and the figure caption must change,
    so the generator fails instead of printing a false sentence."""
    for row in rows:
        if not row["low"] <= true <= row["high"]:
            raise ValueError(
                f"the interval for {row['label']} ({row['low']} to {row['high']}) does not "
                f"contain the effect put in ({true}); the page says it does, so rewrite that "
                "sentence or change the seed"
            )


def render(root: str | Path, run_cli: RunCli) -> tuple[str, dict]:
    root = Path(root).resolve()
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        # --- within example
        sim = _run(run_cli, ["simulate", str(root / WITHIN), "--root", str(root),
                             *WITHIN_ARGS, "--out", str(tmp_dir / "simulated.csv")])  # fmt: skip
        sim = sim.replace(str(tmp_dir) + "/", "")
        ana = _run(run_cli, ["analyze", str(tmp_dir / "simulated.csv"), "--seed", "0",
                             "--out", str(tmp_dir / "results.csv")])  # fmt: skip
        ana = _drop_path_lines(ana, "results ->")
        res = pd.read_csv(tmp_dir / "results.csv").set_index("exclusions")
        # --- arms example
        _run(run_cli, ["simulate", str(root / ARMS), "--root", str(root), *ARMS_ARGS,
                       "--out", str(tmp_dir / "arms.csv")])  # fmt: skip
        arms_ana = _run(run_cli, ["analyze", str(tmp_dir / "arms.csv"), "--config",
                                  str(root / ARMS), "--seed", "0",
                                  "--out", str(tmp_dir / "arms_results.csv")])  # fmt: skip
        arms_ana = _drop_path_lines(arms_ana, "results ->", "arm comparisons ->")
        # The pooled rows above the comparisons are not the planned analysis (their true effect
        # is empty for arms, #139): leave them out and show the comparisons only.
        arms_ana = arms_ana[arms_ana.index("Planned arm comparisons") :]
        arm_rows = pd.read_csv(tmp_dir / "arms_results.arms.csv")

    true = float(res.loc["without", "true_effect_pp"])
    w, x = res.loc["without"], res.loc["with"]
    arm_without = arm_rows[arm_rows["exclusions"] == "without"]
    arm_with = arm_rows[arm_rows["exclusions"] == "with"].set_index("contrast")
    figure_rows = [
        {"label": "No exclusions", "estimate": round(float(w["estimate_pp"]), 1),
         "low": round(float(w["ci_low_pp"]), 1), "high": round(float(w["ci_high_pp"]), 1)},
        {"label": "With exclusions", "estimate": round(float(x["estimate_pp"]), 1),
         "low": round(float(x["ci_low_pp"]), 1), "high": round(float(x["ci_high_pp"]), 1)},
    ]  # fmt: skip
    check_contains(true, figure_rows)
    flips = [
        r for _, r in arm_without.iterrows()
        if bool(r["significant"]) != bool(arm_with.loc[r["contrast"], "significant"])
    ]  # fmt: skip
    if int(arm_rows["n_excluded"].max()) == 0 and flips:
        f = flips[0]
        g = arm_with.loc[f["contrast"]]
        flip_text = (
            f"No one was excluded in this run (`n_excluded` is 0), so the two blocks of rows use "
            f"the same data. Yet `{f['contrast']}` is {'significant' if f['significant'] else 'not significant'} "
            f"in the first block (Holm-adjusted p {f['p_holm']:.3f}) and "
            f"{'significant' if g['significant'] else 'not significant'} in the second ({g['p_holm']:.3f}). "
            "That is not an effect of the exclusions: each block draws its own bootstrap "
            "resamples, so a comparison that sits on the 0.05 line can land on either side. This "
            'one does. One simulated run is one draw, so read it as "close to the line", not as '
            "a finding either way."
        )
    else:
        flip_text = (
            "Every comparison has the same decision in both blocks in this run. A comparison "
            "close to the 0.05 line can still change side between blocks even when no one is "
            "excluded, because each block draws its own bootstrap resamples."
        )

    power = pd.read_csv(root / POWER_CSV).set_index("n")
    power_params = json.loads((root / POWER_PARAMS).read_text(encoding="utf-8"))
    planned = load_config(root / WITHIN)[0].analysis.planned_n
    shown = [n for n in POWER_SHOWN if n in power.index]
    rows = "\n".join(
        f"| {n} | {power.loc[n, 'power']:.3f} | {power.loc[n, 'mc_se']:.3f} "
        f"| {int(power.loc[n, 'detections'])} of {int(power.loc[n, 'reps'])} |"
        for n in shown
    )
    p = power.loc[planned]

    sim_args = " ".join(WITHIN_ARGS)
    arms_args = " ".join(ARMS_ARGS)
    arm_lines = []
    for _, r in arm_without.iterrows():
        arm_lines.append(
            f"- `{r['contrast']}`: estimate {_pp(r['estimate_pp'])} pp, unadjusted 95% CI "
            f"{_pp(r['ci_low_pp'])} to {_pp(r['ci_high_pp'])}, Holm-adjusted p "
            f"{r['p_holm']:.3f} ({'significant' if r['significant'] else 'not significant'} "
            "at the 0.05 level)."
        )

    block = f"""### The commands and what they print \\{{#worked-example}}

First the within-person demo, `{WITHIN}`. The command simulates 120 people with a true aid effect of 10 percentage points (pp), 5% inattentive and 3% too fast, from seed 1:

```bash
uv run python -m cli simulate {WITHIN} {sim_args} --out simulated.csv
```

{_fence(sim)}

Then the planned analysis on that file, with bootstrap seed 0:

```bash
uv run python -m cli analyze simulated.csv --seed 0
```

{_fence(ana)}

The effect put in was {_pp(true)} pp. Without exclusions the estimate is {_pp(w["estimate_pp"])} pp with a 95% CI of {_pp(w["ci_low_pp"])} to {_pp(w["ci_high_pp"])}. With the study's exclusion rules, which removed {int(x["n_excluded"])} of {int(x["n"] + x["n_excluded"])} people, it is {_pp(x["estimate_pp"])} pp with a CI of {_pp(x["ci_low_pp"])} to {_pp(x["ci_high_pp"])}. Both intervals contain {_pp(true)}. Figure 1 draws them.

### The arms example \\{{#worked-example-arms}}

For a study with aid arms, `{ARMS}` has two aid arms and no aid. This run puts in 12 pp for `ai_strategy` and 4 pp for `generic_tip` ({ARMS_ARGS[1]} people):

```bash
uv run python -m cli simulate {ARMS} {arms_args} --out arms.csv
uv run python -m cli analyze arms.csv --config {ARMS} --seed 0
```

{_fence(arms_ana)}

The first table that `analyze` prints for an arms study (all aid arms pooled) is left out here: it is not the planned analysis, and its true effect is empty because an arms study has one true effect per arm, not one pooled value. The planned comparisons are the table above, first arm minus second. Without exclusions they gave:

{chr(10).join(arm_lines)}

{flip_text}

### The stored power curve \\{{#worked-power}}

The Power section of the dashboard for `strategy_demo` shows the curve stored in `{POWER_CSV}`. It was made with this command (the `Reproduce:` line in the config):

```bash
{power_params["command"]}
```

These rows are read from that file:

| n | Power | MC standard error | Runs that detected the effect |
| --- | --- | --- | --- |
{rows}

At the planned n of {planned}, {p["power"]:.1%} of {int(p["reps"])} simulated studies found the effect. The simulation's own standard error there is {p["mc_se"]:.3f}, so a 95% interval for the power under these assumptions is about {max(0, p["power"] - 1.96 * p["mc_se"]):.1%} to {min(1, p["power"] + 1.96 * p["mc_se"]):.1%}."""

    diagram = {
        "effect_pp": true,
        "n": int(w["n"]),
        "n_with": int(x["n"]),
        "rows": figure_rows,
    }
    return block + "\n", diagram


def splice(page: str, block: str) -> str:
    """Replace what is between the markers in `page` with `block`."""
    start, end = page.find(BEGIN), page.find(END)
    if start == -1 or end == -1 or end < start:
        raise ValueError(f"{PAGE_PATH} must contain the BEGIN and END marker comments")
    return page[: start + len(BEGIN)] + "\n\n" + block + "\n" + page[end:]


def diagram_json(diagram: dict) -> str:
    return json.dumps(diagram, indent=2) + "\n"
