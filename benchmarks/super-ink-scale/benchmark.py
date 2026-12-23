"""Deterministic pruning-rule wiring; no model has been evaluated."""

import argparse
import hashlib
import itertools
import json
import re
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


def _unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key")
        result[key] = value
    return result


def _digest(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def decide_frozen(plan_bytes, expected_sha256, ledger):
    """Bind declared evidence to the default rule without inferring audit integrity."""
    actual_sha256 = hashlib.sha256(plan_bytes).hexdigest()
    if not _digest(expected_sha256) or actual_sha256 != expected_sha256:
        raise ValueError("Frozen plan digest mismatch")
    plan = json.loads(plan_bytes.decode("utf-8"), object_pairs_hook=_unique_keys)
    if not isinstance(plan, dict) or set(plan) != {
        "tasks", "threshold", "rubric_sha256", "protocol_sha256", "hard_checks",
    }:
        raise ValueError("Invalid frozen plan fields")
    tasks = plan["tasks"]
    decide(tasks, [])
    if type(plan["threshold"]) is not int or plan["threshold"] != 2:
        raise ValueError("Frozen scorer supports only the registered default threshold of 2")
    if not all(_digest(plan[key]) for key in ("rubric_sha256", "protocol_sha256")):
        raise ValueError("Invalid rubric or protocol digest")
    criteria = plan["hard_checks"]
    if not isinstance(criteria, dict) or set(criteria) != set(tasks):
        raise ValueError("Expected explicit hard checks for each task")
    for ids in criteria.values():
        if not isinstance(ids, list) or not ids or any(
            not isinstance(id, str) or not id.strip() for id in ids
        ) or len(set(ids)) != len(ids):
            raise ValueError("Invalid hard check IDs")
    if not isinstance(ledger, dict) or set(ledger) != {
        "tasks", "runs", "plan_sha256", "rubric_sha256",
    } or ledger["tasks"] != tasks or ledger["plan_sha256"] != actual_sha256 or (
        ledger["rubric_sha256"] != plan["rubric_sha256"]
    ):
        raise ValueError("Ledger does not bind the frozen tasks and rubric")
    runs = ledger["runs"]
    if not isinstance(runs, list):
        raise ValueError("Invalid frozen run ledger")
    receipts = set()
    for row in runs:
        if not isinstance(row, dict) or set(row) != {
            "task", "arm", "replicate", "score", "hard_pass", "audit",
            "hard_checks", "audit_receipt_sha256",
        } or not isinstance(row["task"], str) or row["task"] not in criteria:
            raise ValueError("Invalid frozen run fields")
        declared = row["hard_checks"]
        if not isinstance(declared, dict) or set(declared) != set(criteria[row["task"]]) or any(
            type(value) is not bool for value in declared.values()
        ) or type(row["hard_pass"]) is not bool or row["hard_pass"] != all(declared.values()):
            raise ValueError("Hard-check declaration missing or inconsistent")
        receipt = row["audit_receipt_sha256"]
        if not _digest(receipt):
            raise ValueError("Invalid declared audit receipt digest")
        if receipt in receipts:
            raise ValueError("Duplicate declared audit receipt digest")
        receipts.add(receipt)
    return {
        **decide(tasks, runs),
        "plan_sha256": actual_sha256,
        "chronology_verified": False,
        "audit_verified": False,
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
    frozen = modes.add_parser("score-frozen", help="Bind a declared ledger to a frozen default-rule plan")
    frozen.add_argument("plan", type=Path)
    frozen.add_argument("expected_sha256")
    frozen.add_argument("ledger", type=Path)
    modes.add_parser("check", help="Run deterministic wiring tests")
    args = parser.parse_args()
    if args.mode == "check":
        return check()
    try:
        if args.mode == "score-frozen":
            ledger = json.loads(args.ledger.read_text(encoding="utf-8"), object_pairs_hook=_unique_keys)
            result = decide_frozen(args.plan.read_bytes(), args.expected_sha256, ledger)
        else:
            ledger = json.loads(args.ledger.read_text(encoding="utf-8"))
            result = decide(ledger["tasks"], ledger["runs"])
        print(json.dumps(result, sort_keys=True))
    except (OSError, ValueError, TypeError, KeyError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
