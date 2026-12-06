"""Command-line interface: `python -m cli validate <config>` and `python -m cli schema`."""

from __future__ import annotations

import argparse
import json
import sys

from engine.config import config_json_schema
from engine.validate import validate_study


def _validate(args: argparse.Namespace) -> int:
    report = validate_study(args.config, root=args.root)
    for warning in report.warnings:
        print(f"WARNING  {warning}")
    if report.errors:
        for error in report.errors:
            print(f"ERROR  {error}")
        return 1
    assert report.config_hash is not None
    print(f"OK  {report.study_id}  hash {report.config_hash[:12]}")
    return 0


def _schema(_: argparse.Namespace) -> int:
    print(json.dumps(config_json_schema(), indent=2, sort_keys=True))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m cli", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    validate = sub.add_parser("validate", help="check a study config and its files")
    validate.add_argument("config", help="path to the study YAML file")
    validate.add_argument(
        "--root",
        default=None,
        help="directory that paths inside the config are relative to (default: current directory)",
    )
    validate.set_defaults(func=_validate)
    schema = sub.add_parser("schema", help="print the JSON Schema of the config")
    schema.set_defaults(func=_schema)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
