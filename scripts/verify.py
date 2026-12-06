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
import shlex
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]

SUMMARY_SCHEMA = "azhou-hub.verify-summary.v1"
SUCCESS_LINE = "verification passed"
LAUNCH_FAILURE_EXIT = 127
UNITTEST_SUMMARY_LINE = re.compile(r"^(?:OK|FAILED)\s*(?:\((?P<details>[^)]*)\))?\s*$")
UNITTEST_SKIPPED_PATTERN = re.compile(r"\bskipped=(\d+)\b")
POWERSHELL_QUOTING = re.compile(r"""[\s']""")


def _is_unittest_summary(line: str) -> bool:
    return UNITTEST_SUMMARY_LINE.match(line.strip()) is not None


def _parse_skipped_count(line: str) -> int:
    match = UNITTEST_SUMMARY_LINE.match(line.strip())
    if match is None:
        return 0
    skipped = UNITTEST_SKIPPED_PATTERN.search(match.group("details") or "")
    return int(skipped.group(1)) if skipped else 0


def _replace_unencodable(stream, text: str) -> str:
    encoding = stream.encoding or "ascii"
    try:
        text.encode(encoding)
    except UnicodeEncodeError:
        return text.encode(encoding, "replace").decode(encoding)
    return text


def _powershell_atom(argument: str) -> str:
    if argument and not POWERSHELL_QUOTING.search(argument):
        return argument
    return "'" + argument.replace("'", "''") + "'"


def powershell_command(command: list[str]) -> str:
    rendered = ["& " + _powershell_atom(command[0])]
    rendered.extend(_powershell_atom(argument) for argument in command[1:])
    return " ".join(rendered)


def rerun_command(command: list[str], windows: bool | None = None) -> str:
    if windows is None:
        windows = os.name == "nt"
    if windows:
        return powershell_command(command)
    return shlex.join(command)


def commands(python: str, base: str | None = None) -> list[tuple[str, list[str]]]:
    comment_command = [python, "scripts/check_comments.py"]
    if base is not None:
        comment_command.extend(["--base", base])
    return [
        ("repository policy", [python, "scripts/check_repository.py"]),
        ("source comment ratchet", comment_command),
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


def run_gates(python: str, *, environment: dict[str, str], base: str | None = None) -> list[dict[str, object]]:
    results: list[dict[str, object]] = []
    for label, command in commands(python, base):
        print(f"==> {label}", flush=True)
        skipped = 0
        try:
            if label == "unit tests":
                child_environment = dict(environment)
                child_environment["PYTHONIOENCODING"] = "utf-8"
                process = subprocess.Popen(
                    command,
                    cwd=ROOT,
                    env=child_environment,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    bufsize=1,
                )
                line = ""
                assert process.stdout is not None
                while char := process.stdout.read(1):
                    sys.stdout.write(_replace_unencodable(sys.stdout, char))
                    sys.stdout.flush()
                    line = (line + char)[-4096:]
                    if char == "\n":
                        if _is_unittest_summary(line):
                            skipped = _parse_skipped_count(line)
                        line = ""
                process.stdout.close()
                exit_code = process.wait()
                if _is_unittest_summary(line):
                    skipped = _parse_skipped_count(line)
            else:
                result = subprocess.run(command, cwd=ROOT, env=environment, check=False)
                exit_code = result.returncode
        except OSError:
            exit_code = LAUNCH_FAILURE_EXIT
        results.append(
            {
                "label": label,
                "command": rerun_command(command),
                "exit_code": exit_code,
                "skipped": skipped,
            }
        )
        if exit_code:
            print(f"FAILED: {label} (exit {exit_code})", file=sys.stderr, flush=True)
    return results


def default_base() -> str | None:
    try:
        result = subprocess.run(
            ["git", "merge-base", "origin/main", "HEAD"], cwd=ROOT,
            capture_output=True, text=True, encoding="utf-8", check=False,
        )
    except OSError:
        return None
    base = (result.stdout or "").strip()
    return base if result.returncode == 0 and base else None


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
    base_options = parser.add_mutually_exclusive_group()
    base_options.add_argument("--base", help="Check the comment baseline against this Git revision")
    base_options.add_argument("--no-base", action="store_true", help="Do not compare the comment baseline to a Git revision")
    parser.add_argument(
        "--print-summary",
        action="store_true",
        help="Print a machine-readable JSON summary (before the final verdict line)",
    )
    args = parser.parse_args(argv)

    environment = os.environ.copy()
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    base = args.base
    if base is None and not args.no_base and not environment.get("CI"):
        base = default_base()
        if base is None:
            print("NOTE: origin/main merge base unavailable; comment baseline growth is not checked. Use --base REV to select one.", flush=True)
    results = run_gates(args.python, environment=environment, base=base)
    payload = summary_payload(results)
    for result in results:
        if result["exit_code"]:
            print(f"Rerun {result['label']}: {result['command']}", flush=True)
    if payload["verdict"] == "passed" and payload["skipped_tests"] > 0:
        print(f"NOTE: {payload['skipped_tests']} test(s) skipped on {sys.platform}", flush=True)
    if args.print_summary:
        print(json.dumps(payload, indent=2), flush=True)
    print(verdict_line(payload), flush=True)
    return int(payload["exit_code"])


if __name__ == "__main__":
    raise SystemExit(main())
