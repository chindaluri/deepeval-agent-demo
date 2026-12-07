"""QA entry point.

    python -m evals list
    python -m evals run components rag
    python -m evals run --all
    python -m evals run --all --include-slow
    python -m evals baseline
"""

import argparse
import sys

from evals.metrics import GROUPS, SLOW_GROUPS
from evals.utils.dataset import load_cases
from evals.utils.scores import accept_baseline


def _list() -> int:
    for case in load_cases():
        for tag in case.tags:
            print(f"{case.id}::{tag:<22} {case.agent}")
    for name in SLOW_GROUPS:
        print(f"{name}::{name:<22} slow")
    return 0


def _known_groups() -> list[str]:
    names = list(GROUPS)
    for name in SLOW_GROUPS:
        if name not in names:
            names.append(name)
    return names


def _marker_expression(names: list[str], include_slow: bool, run_all: bool) -> str:
    if run_all:
        return "" if include_slow else "not slow"
    known = _known_groups()
    unknown = [name for name in names if name not in known]
    if unknown or not names:
        print("Known groups: " + ", ".join(known))
        if unknown:
            print("Unknown: " + ", ".join(unknown))
        raise SystemExit(2)
    return " or ".join(names)


def _run(names: list[str], include_slow: bool, run_all: bool) -> int:
    import pytest

    expression = _marker_expression(names, include_slow, run_all)
    args = ["evals/tests", "-o", "addopts="]
    if expression:
        args.extend(["-m", expression])
    return pytest.main(args)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m evals")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("list", help="Show case id and metric group")

    run = sub.add_parser("run", help="Run one or more metric groups")
    run.add_argument("groups", nargs="*", help="Group names from `list`")
    run.add_argument("--all", action="store_true", help="Run every group except the slow ones")
    run.add_argument(
        "--include-slow",
        action="store_true",
        help="With --all, also run synthesized and red-team",
    )

    sub.add_parser("baseline", help="Accept the newest timestamped report as the regression baseline")
    args = parser.parse_args(argv)

    if args.command == "list":
        return _list()
    if args.command == "baseline":
        try:
            path = accept_baseline()
        except FileNotFoundError as error:
            print(error)
            return 2
        print(f"Baseline written to {path}")
        return 0
    return _run(args.groups, args.include_slow, args.all)


if __name__ == "__main__":
    sys.exit(main())
