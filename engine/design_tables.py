"""The balance tables on the docs page "Designs and counterbalancing", generated from the configs.

`render_tables()` builds each demo config's cells with `build_cells` and summarises them with
`balance_report` (engine/design.py), so the numbers on the page come from the same code the app
runs. `splice()` puts the result between two marker comments in the page; `python -m cli
design-tables` writes it and `--check` (run in CI) fails when the committed page differs.
Paths are relative to the repo root, like the paths inside a config.
"""

from __future__ import annotations

from pathlib import Path

from engine.config import StudyConfig, load_config
from engine.design import Cell, balance_report, build_cells

PAGE_PATH = "docs-site/docs/designs.md"
BEGIN = "{/* BEGIN generated: balance tables (cli design-tables). Do not edit by hand. */}"
END = "{/* END generated: balance tables */}"

# The configs the tables are made from, in the order they appear on the page.
CONFIGS: tuple[str, ...] = (
    "config/strategy_demo.yaml",
    "config/hints_demo.yaml",
    "config/arms_demo.yaml",
)


def _table(header: list[str], rows: list[list[str]]) -> str:
    lines = ["| " + " | ".join(header) + " |", "| " + " | ".join("---" for _ in header) + " |"]
    lines += ["| " + " | ".join(row) + " |" for row in rows]
    return "\n".join(lines)


def _code(names: tuple[str, ...] | list[str]) -> str:
    return ", ".join(f"`{name}`" for name in names) if names else "none"


def _cells_table(config: StudyConfig, cells: tuple[Cell, ...]) -> str:
    if config.arms is not None and config.design.type == "within":
        return _table(
            ["Cell", "Block order", "Arm in each block"],
            [
                [
                    f"`{c.id}`",
                    " → ".join(f"`{t}`" for t in c.task_order),
                    ", ".join(f"`{t}`: `{a}`" for t, a in (c.arm_by_task or ())),
                ]
                for c in cells
            ],
        )
    if config.design.type == "between":
        label = "Condition" if config.arms is None else "Arm"
        return _table(
            ["Cell", label, "Aided task types"],
            [[f"`{c.id}`", f"`{c.condition}`", _code(c.aided)] for c in cells],
        )
    return _table(
        ["Cell", "Block order", "Aided task types"],
        [[f"`{c.id}`", " → ".join(f"`{t}`" for t in c.task_order), _code(c.aided)] for c in cells],
    )


def _count_table(first: str, columns: list[str], counts: dict[str, dict[str, int]]) -> str:
    rows = [
        [key if key.isdigit() else f"`{key}`", *(str(by.get(c, 0)) for c in columns)]
        for key, by in counts.items()
    ]
    return _table([first, *(f"`{c}`" for c in columns)], rows)


def _section(path: str, root: Path) -> str:
    config, _ = load_config(root / path)
    cells = build_cells(config)
    report = balance_report(cells)
    design = config.design
    kind = f"{design.type} design, {len(design.task_types)} task type(s)"
    if design.type == "within":
        kind += f", `task_order: {design.task_order}`"
    if config.arms is not None:
        kind += f", {len(config.arms.arm_names)} arms ({_code(config.arms.arm_names)})"
    anchor = "tables-" + config.study_id.replace("_", "-")
    out = [
        f"### `{config.study_id}` \\{{#{anchor}}}",
        "",
        f"Config `{path}`: {kind}. It has **{report.n_cells} cells**.",
        "",
    ]
    if report.per_condition:
        out += [
            _table(
                ["Condition", "Cells"],
                [[f"`{k}`", str(v)] for k, v in report.per_condition.items()],
            ),
            "",
        ]
    if report.per_task:
        n = len(design.task_types)
        rows = [
            [
                f"`{task}`",
                str(tb.aided_cells),
                str(tb.unaided_cells),
                *(str(p) for p in tb.position_counts),
            ]
            for task, tb in report.per_task.items()
        ]
        header = ["Task type", "Cells aided", "Cells unaided"]
        header += [f"In block {i}" for i in range(1, n + 1)]
        out += [_table(header, rows), ""]
        share = report.first_block_aided_share
        assert share is not None
        first = round(share * report.n_cells)
        out += [f"The first block is aided in {first} of {report.n_cells} cells.", ""]
    if report.per_task_arm:
        assert config.arms is not None
        columns = list(config.arms.arm_names)
        out += [
            "Cells giving each task type each arm:",
            "",
            _count_table("Task type", columns, report.per_task_arm),
            "",
            "Cells putting each arm in each block position:",
            "",
            _count_table("Block", columns, report.per_position_arm),
            "",
        ]
    out += [
        "<details>",
        f"<summary>All {report.n_cells} cells of <code>{config.study_id}</code></summary>",
        "",
        _cells_table(config, cells),
        "",
        "</details>",
        "",
    ]
    return "\n".join(out)


def render_tables(root: str | Path = ".") -> str:
    """The generated block, without the marker comments."""
    root = Path(root)
    return "\n".join(_section(path, root) for path in CONFIGS).rstrip("\n") + "\n"


def splice(page: str, tables: str) -> str:
    """Replace what is between the markers in `page` with `tables`."""
    start, end = page.find(BEGIN), page.find(END)
    if start == -1 or end == -1 or end < start:
        raise ValueError(f"{PAGE_PATH} must contain the BEGIN and END marker comments")
    return page[: start + len(BEGIN)] + "\n\n" + tables + "\n" + page[end:]
