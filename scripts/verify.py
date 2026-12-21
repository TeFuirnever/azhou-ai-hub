#!/usr/bin/env python3
"""Run the same deterministic gates locally and in GitHub Actions.

Every gate runs to completion; the last line of output is always the single
aggregate verdict, so a piped or tailed capture can never end on a passing
note while the run actually failed. ``--print-summary`` additionally emits a
machine-readable JSON summary before that verdict line.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]

SUMMARY_SCHEMA = "azhou-hub.verify-summary.v1"
SUCCESS_LINE = "verification passed"
LAUNCH_FAILURE_EXIT = 127
UNITTEST_REPORT_SCHEMA = "azhou-hub.unit-tests.v1"
UNITTEST_SUMMARY_LINE = re.compile(r"^(?:OK|FAILED)\s*(?:\((?P<details>[^)]*)\))?\s*$")
UNITTEST_SKIPPED_PATTERN = re.compile(r"\bskipped=(\d+)\b")
ANSI_ESCAPE = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
POWERSHELL_QUOTING = re.compile(r"""[\s'"`@$;|&<>(){}#,]""")


def _is_unittest_summary(line: str) -> bool:
    return UNITTEST_SUMMARY_LINE.match(ANSI_ESCAPE.sub("", line).strip()) is not None


def _parse_skipped_count(line: str) -> int:
    match = UNITTEST_SUMMARY_LINE.match(ANSI_ESCAPE.sub("", line).strip())
    if match is None:
        return 0
    skipped = UNITTEST_SKIPPED_PATTERN.search(match.group("details") or "")
    return int(skipped.group(1)) if skipped else 0


def _read_reported_skips(report_path: str) -> int | None:
    try:
        with open(report_path, encoding="utf-8") as stream:
            payload = json.load(stream)
    except (OSError, UnicodeError, ValueError):
        return None
    if not isinstance(payload, dict) or payload.get("schema") != UNITTEST_REPORT_SCHEMA:
        return None
    skipped = payload.get("skipped")
    if not isinstance(skipped, list):
        return None
    return len(skipped)


def _read_report_bytes(report_path: str) -> bytes | None:
    try:
        with open(report_path, "rb") as stream:
            return stream.read()
    except OSError:
        return None


def _bind_caller_report_path(caller_report: str | None) -> str | None:
    if not caller_report:
        return None
    if os.path.isabs(caller_report):
        return caller_report
    return os.path.join(os.getcwd(), caller_report)


def _deliver_unit_test_report(report_path: str, payload: bytes) -> None:
    with open(report_path, "wb") as stream:
        stream.write(payload)


def _run_unit_tests_gate(command: list[str], environment: dict[str, str]) -> tuple[int, int]:
    caller_report = _bind_caller_report_path(environment.get("AZHOU_UNIT_TEST_REPORT"))
    handle, report_path = tempfile.mkstemp(prefix="azhou-hub-unit-tests-", suffix=".json")
    os.close(handle)
    try:
        child_environment = dict(environment)
        child_environment["PYTHONIOENCODING"] = "utf-8"
        child_environment["NO_COLOR"] = "1"
        child_environment["AZHOU_UNIT_TEST_REPORT"] = report_path
        try:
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
        except OSError:
            return LAUNCH_FAILURE_EXIT, 0
        skipped = 0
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
        current = _read_report_bytes(report_path)
        reported = _read_reported_skips(report_path) if current else None
        if reported is not None:
            skipped = reported
        elif _is_unittest_summary(line):
            skipped = _parse_skipped_count(line)
        if caller_report is not None and current:
            try:
                _deliver_unit_test_report(caller_report, current)
            except OSError as exc:
                print(
                    f"FAILED: unit test report delivery to {caller_report} ({exc})",
                    file=sys.stderr,
                    flush=True,
                )
                exit_code = exit_code or LAUNCH_FAILURE_EXIT
        return exit_code, skipped
    finally:
        try:
            os.unlink(report_path)
        except OSError:
            pass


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
    rendered = ["& " + _powershell_quote_executable(command[0])]
    rendered.extend(_powershell_atom(argument) for argument in command[1:])
    return " ".join(rendered)


def _powershell_quote_executable(path: str) -> str:
    return "'" + path.replace("'", "''") + "'"


def rerun_command(command: list[str], windows: bool | None = None) -> str:
    if windows is None:
        windows = os.name == "nt"
    if windows:
        return powershell_command(command)
    return shlex.join(command)


LOSSLESS_DECODE_SNIPPET = (
    "import base64, os, subprocess, sys; "
    "sys.exit(subprocess.call([os.fsdecode(p) for p in base64.b64decode(sys.argv[1]).split(b'\\0')]))"
)


def _lossless_command_bytes(command: list[str]) -> bytes:
    return b"\0".join(os.fsencode(argument) for argument in command)


def decode_and_run_command(encoded: str) -> str:
    runner = "python" if os.name == "nt" else "python3"
    return f'{runner} -c "{LOSSLESS_DECODE_SNIPPET}" {encoded}'


def benchmark_commands(python: str) -> list[tuple[str, list[str]]]:
    return [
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
        (
            "foundation-cli benchmark wiring",
            [python, "benchmarks/foundation-cli/benchmark.py", "check"],
        ),
        (
            "super-brainstorming benchmark wiring",
            [python, "benchmarks/super-brainstorming/benchmark.py", "check"],
        ),
        (
            "super-frontend-design benchmark wiring",
            [python, "benchmarks/super-frontend-design/benchmark.py", "check"],
        ),
        (
            "super-ask-azhou benchmark wiring",
            [python, "benchmarks/super-ask-azhou/benchmark.py", "check"],
        ),
        (
            "super-archify benchmark wiring",
            [python, "benchmarks/super-archify/benchmark.py", "check"],
        ),
        (
            "super-diagram-design benchmark wiring",
            [python, "benchmarks/super-diagram-design/benchmark.py", "check"],
        ),
        (
            "super-asd-ste100 benchmark wiring",
            [python, "benchmarks/super-asd-ste100/benchmark.py", "check"],
        ),
        (
            "super-eli5 benchmark wiring",
            [python, "benchmarks/super-eli5/benchmark.py", "check"],
        ),
        (
            "super-rederive benchmark wiring",
            [python, "benchmarks/super-rederive/benchmark.py", "check"],
        ),
        (
            "super-gh-axi benchmark wiring",
            [python, "benchmarks/super-gh-axi/benchmark.py", "check"],
        ),
        (
            "super-imagegen benchmark wiring",
            [python, "benchmarks/super-imagegen/benchmark.py", "check"],
        ),
        (
            "super-lavish benchmark wiring",
            [python, "benchmarks/super-lavish/benchmark.py", "check"],
        ),
        (
            "super-i-have-adhd benchmark wiring",
            [python, "benchmarks/super-i-have-adhd/benchmark.py", "check"],
        ),
        (
            "super-margin-sieve benchmark wiring",
            [python, "benchmarks/super-margin-sieve/benchmark.py", "check"],
        ),
        (
            "super-agent-cast benchmark wiring",
            [python, "benchmarks/super-agent-cast/benchmark.py", "check"],
        ),
        (
            "super-makers-mark benchmark wiring",
            [python, "benchmarks/super-makers-mark/benchmark.py", "check"],
        ),
        (
            "super-sounding-line benchmark wiring",
            [python, "benchmarks/super-sounding-line/benchmark.py", "check"],
        ),
        (
            "super-ink-scale benchmark wiring",
            [python, "benchmarks/super-ink-scale/benchmark.py", "check"],
        ),
    ]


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
        *benchmark_commands(python),
        ("working-tree whitespace", ["git", "diff", "--check"]),
        ("staged whitespace", ["git", "diff", "--cached", "--check"]),
    ]


def run_gates(python: str, *, environment: dict[str, str], base: str | None = None,
              benchmarks_only: bool = False) -> list[dict[str, object]]:
    results: list[dict[str, object]] = []
    selected = benchmark_commands(python) if benchmarks_only else commands(python, base)
    for label, command in selected:
        print(f"==> {label}", flush=True)
        skipped = 0
        try:
            if label == "unit tests":
                exit_code, skipped = _run_unit_tests_gate(command, environment)
            else:
                result = subprocess.run(command, cwd=ROOT, env=environment, check=False)
                exit_code = result.returncode
        except OSError:
            exit_code = LAUNCH_FAILURE_EXIT
        results.append(
            {
                "label": label,
                "command": rerun_command(command),
                "argv": list(command),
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
    base_options.add_argument("--benchmarks-only", action="store_true", help="Run only benchmark wiring suites")
    parser.add_argument(
        "--print-summary",
        action="store_true",
        help="Print a machine-readable JSON summary (before the final verdict line)",
    )
    args = parser.parse_args(argv)

    environment = os.environ.copy()
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    base = args.base
    if base is None and not args.no_base and not args.benchmarks_only and not environment.get("CI"):
        base = default_base()
        if base is None:
            print("NOTE: origin/main merge base unavailable; comment baseline growth is not checked. Use --base REV to select one.", flush=True)
    results = run_gates(args.python, environment=environment, base=base, benchmarks_only=args.benchmarks_only)
    payload = summary_payload(results)
    if args.benchmarks_only:
        payload["schema"] = "azhou-hub.benchmark-verify-summary.v1"
    for result in results:
        if result["exit_code"]:
            hint = f"Rerun {result['label']}: {result['command']}"
            rendered = _replace_unencodable(sys.stdout, hint)
            if rendered == hint:
                print(rendered, flush=True)
                continue
            encoded = base64.b64encode(_lossless_command_bytes(result["argv"])).decode("ascii")
            print(f"Rerun lossless base64 {result['label']}: {encoded}", flush=True)
            print(f"Rerun decode+run {result['label']}: {decode_and_run_command(encoded)}", flush=True)
    if payload["verdict"] == "passed" and payload["skipped_tests"] > 0:
        print(f"NOTE: {payload['skipped_tests']} test(s) skipped on {sys.platform}", flush=True)
    if args.print_summary:
        print(json.dumps(payload, indent=2), flush=True)
    print(("benchmark " if args.benchmarks_only else "") + verdict_line(payload), flush=True)
    return int(payload["exit_code"])


if __name__ == "__main__":
    raise SystemExit(main())
