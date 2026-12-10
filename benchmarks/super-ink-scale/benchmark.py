"""Deterministic pruning-rule wiring; no model has been evaluated."""

import argparse
import hashlib
import itertools
import json
from pathlib import Path
from statistics import median
import unittest

ARMS = ("C", "B", "A")


def decide(tasks, runs, *, threshold=2):
    if not isinstance(tasks, (list, tuple)) or not 1 <= len(tasks) <= 2 or any(
        not isinstance(task, str) or not task for task in tasks
    ) or len(set(tasks)) != len(tasks):
        raise ValueError("Expected one or two unique task IDs")
    expected = set(itertools.product(tasks, ARMS, (1, 2, 3)))
    book = {}
    for row in runs:
        key = row["task"], row["arm"], row["replicate"]
        if type(row["replicate"]) is not int or key not in expected or key in book:
            raise ValueError("Unexpected or duplicate replicate")
        if type(row["hard_pass"]) is not bool or row["audit"] not in (
            "clean", "contaminated", "unknown"
        ):
            raise ValueError("Invalid evidence status")
        if type(row["score"]) not in (int, float) or not 0 <= row["score"] <= 10:
            raise ValueError("Scores must be finite and between 0 and 10")
        book[key] = row
    if book.keys() != expected or any(row["audit"] != "clean" for row in book.values()):
        return {"outcome": "hold", "expected": len(expected), "observed": len(book)}
    medians = {
        arm: {
            task: median(book[task, arm, rep]["score"] for rep in (1, 2, 3))
            for task in tasks
        }
        for arm in ARMS
    }
    eligible = {
        arm: all(row["hard_pass"] for key, row in book.items() if key[1] == arm)
        for arm in ARMS
    }
    incumbent = None
    for arm in ARMS:
        if eligible[arm] and (
            incumbent is None or all(
                medians[arm][task] - medians[incumbent][task] >= threshold for task in tasks
            )
        ):
            incumbent = arm
    return {
        "outcome": "select" if incumbent else "hold",
        "selected": incumbent,
        "medians": medians,
        "eligible": eligible,
        "expected": len(expected),
        "observed": len(book),
    }


def check():
    suite = Path(__file__).resolve().parent
    package = suite.parents[1] / "skills" / "super-ink-scale"
    digest = hashlib.sha256()
    for path in sorted(package.rglob("*")):
        if path.is_file() and "__pycache__" not in path.parts:
            digest.update(path.relative_to(package).as_posix().encode("utf-8"))
            digest.update(b"\0" + path.read_bytes() + b"\0")
    manifest = json.loads((suite / "manifest.json").read_text(encoding="utf-8"))
    checks = []
    for name in manifest["checks"]:
        case = unittest.defaultTestLoader.discover(str(suite), pattern=f"{name}.py")
        result = unittest.TestResult()
        case.run(result)
        ok = result.wasSuccessful() and result.testsRun > 0 and not result.skipped
        checks.append(dict(name=name, status="passed" if ok else "failed",
                           detail=f"{result.testsRun} tests; {len(result.failures)} failures; {len(result.errors)} errors"))
    errors = [row["name"] for row in checks if row["status"] != "passed"]
    print(json.dumps(dict(schema_version=1, skill=manifest["skill"], note=manifest["note"],
                          checks=checks, errors=errors, valid=not errors,
                          package_digest=digest.hexdigest())))
    return 1 if errors else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    score = modes.add_parser("score", help="Score a locally adjudicated JSON ledger")
    score.add_argument("ledger", type=Path)
    modes.add_parser("check", help="Run deterministic wiring tests")
    args = parser.parse_args()
    if args.mode == "check":
        return check()
    try:
        ledger = json.loads(args.ledger.read_text(encoding="utf-8"))
        print(json.dumps(decide(ledger["tasks"], ledger["runs"]), sort_keys=True))
    except (OSError, ValueError, TypeError, KeyError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
