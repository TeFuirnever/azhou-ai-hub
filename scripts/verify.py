#!/usr/bin/env python3
"""Run the same deterministic gates locally and in GitHub Actions.

Every gate runs to completion; the last line of output is always the single
aggregate verdict, so a piped or tailed capture can never end on a passing
note while the run actually failed. ``--print-summary`` additionally emits a
machine-readable JSON summary before that verdict line.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]

SUMMARY_SCHEMA = "azhou-hub.verify-summary.v1"
SUCCESS_LINE = "verification passed"
LAUNCH_FAILURE_EXIT = 127
UNITTEST_SKIPPED_PATTERN = re.compile(r"\bskipped=(\d+)\b")


def _parse_skipped_count(text: str) -> int:
    matches = UNITTEST_SKIPPED_PATTERN.findall(text)
    return int(matches[-1]) if matches else 0


def commands(python: str) -> list[tuple[str, list[str]]]:
    return [
        ("repository policy", [python, "scripts/check_repository.py"]),
        ("source comment ratchet", [python, "scripts/check_comments.py"]),
        (
            "retired-surface reverse scan",
            [python, "scripts/check_retired_surfaces.py"],
        ),
        ("unit tests", [python, "-m", "scripts.run_unittest", "discover", "-s", "tests"]),
        ("package manifests and POSIX lifecycle suites", [python, "scripts/verify_packages.py"]),
        ("super-repo-pedant benchmark", [python, "benchmarks/super-repo-pedant/benchmark.py", "check"]),
        (
            "excalidraw benchmark wiring",
            [python, "benchmarks/super-excalidraw-diagram/ordinary-model-floor/benchmark.py", "check"],
        ),
        (
            "super-session-insights benchmark wiring",
            [python, "benchmarks/super-session-insights/benchmark.py", "check"],
        ),
        (
            "super-arch-doc benchmark",
            [python, "benchmarks/super-arch-doc/run_case.py"],
        ),
        ("working-tree whitespace", ["git", "diff", "--check"]),
        ("staged whitespace", ["git", "diff", "--cached", "--check"]),
    ]


def run_gates(python: str, *, environment: dict[str, str]) -> list[dict[str, object]]:
    results: list[dict[str, object]] = []
    for label, command in commands(python):
        print(f"==> {label}", flush=True)
        skipped = 0
        try:
            if label == "unit tests":
                result = subprocess.run(
                    command,
                    cwd=ROOT,
                    env=environment,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    check=False,
                )
                if result.stdout:
                    sys.stdout.write(result.stdout)
                    sys.stdout.flush()
                if result.stderr:
                    sys.stderr.write(result.stderr)
                    sys.stderr.flush()
                skipped = _parse_skipped_count(f"{result.stdout or ''}\n{result.stderr or ''}")
            else:
                result = subprocess.run(command, cwd=ROOT, env=environment, check=False)
            exit_code = result.returncode
        except OSError:
            exit_code = LAUNCH_FAILURE_EXIT
        results.append(
            {
                "label": label,
                "command": " ".join(command),
                "exit_code": exit_code,
                "skipped": skipped,
            }
        )
        if exit_code:
            print(f"FAILED: {label} (exit {exit_code})", file=sys.stderr, flush=True)
    return results


def summary_payload(results: list[dict[str, object]]) -> dict[str, object]:
    failed = [result for result in results if result["exit_code"]]
    skipped_tests = sum(int(result.get("skipped", 0)) for result in results)
    return {
        "schema": SUMMARY_SCHEMA,
        "verdict": "failed" if failed else "passed",
        "exit_code": failed[0]["exit_code"] if failed else 0,
        "skipped_tests": skipped_tests,
        "gates": [
            {
                "label": result["label"],
                "command": result["command"],
                "exit_code": result["exit_code"],
                "status": "failed" if result["exit_code"] else "passed",
                "skipped": int(result.get("skipped", 0)),
            }
            for result in results
        ],
        "failed_gates": [result["label"] for result in failed],
    }


def verdict_line(payload: dict[str, object]) -> str:
    if payload["verdict"] == "passed":
        return SUCCESS_LINE
    failed_labels = ", ".join(str(label) for label in payload["failed_gates"])
    total = len(payload["gates"])
    failed_count = len(payload["failed_gates"])
    return f"verification FAILED ({failed_count} of {total} gates failed: {failed_labels})"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify the complete Azhou AI Hub repository")
    parser.add_argument("--python", default=sys.executable, help="Python interpreter for all Python gates")
    parser.add_argument(
        "--print-summary",
        action="store_true",
        help="Print a machine-readable JSON summary (before the final verdict line)",
    )
    args = parser.parse_args(argv)

    environment = os.environ.copy()
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    results = run_gates(args.python, environment=environment)
    payload = summary_payload(results)
    if payload["verdict"] == "passed" and payload["skipped_tests"] > 0:
        print(f"NOTE: {payload['skipped_tests']} test(s) skipped on {sys.platform}", flush=True)
    if args.print_summary:
        print(json.dumps(payload, indent=2), flush=True)
    print(verdict_line(payload), flush=True)
    return int(payload["exit_code"])


if __name__ == "__main__":
    raise SystemExit(main())
