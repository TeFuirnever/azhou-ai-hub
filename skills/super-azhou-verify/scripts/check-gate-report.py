#!/usr/bin/env python3
"""Derive the super-azhou-verify gate verdict from captured output plus exit code.

green (exit 0): exit code 0, last non-empty captured line is the gate's own
passing summary, the selected text or structured verdict check agrees,
and every identifiable Foundation
setup JSON result is intact and reports pass or dry_run.
red (exit 1): anything else; conflicting lines are printed.
Skip/unavailable lines are always listed so the receipt quotes them instead
of upgrading them to pass. Stdlib only; read-only.
"""

from __future__ import annotations

import argparse
import json
import re
import sys

FAILURE_PATTERN = re.compile(r"(?i)\bfailed\b|failures?=\d+")
SKIP_PATTERN = re.compile(r"(?i)\bskipped\b|\bnot run\b|\bunavailable\b")
ARGPARSE_USAGE = re.compile(r"(?i)^usage:\s+\S")
ARGPARSE_ERROR = re.compile(r"(?i)^\S.*?: error:\s+\S")


SETUP_RECEIPT_START = re.compile(
    r'(?m)^[ \t]*(\{)[ \t\r\n]*"schema(?:_|\\u005[fF])version"[ \t\r\n]*:[ \t\r\n]*'
    r'"azhou-ai-hub\.setup\.v1(?=["\r\n]|$)'
)
SCHEMA_FIRST_PREFIX = re.compile(
    r'(?m)^[ \t]*(\{)[ \t\r\n]*"schema(?:_|\\u005[fF])?(?:version)?(?:"|\\|$)'
)
OBJECT_LINE_START = re.compile(r"(?m)^([ \t]*)(\{)")
SETUP_SCHEMA_HINT = re.compile(
    r'"schema(?:_|\\u005[fF])version"[ \t\r\n]*:[ \t\r\n]*"azhou-ai-hub\.setup\.v1(?=["\r\n]|$)'
)


def unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate key {key!r}")
        result[key] = value
    return result


def reject_constant(value: str) -> None:
    raise ValueError(f"invalid JSON constant {value!r}")


def setup_conflicts(text: str, *, depth: int = 0) -> list[str]:
    conflicts = []
    decoder = json.JSONDecoder(object_pairs_hook=unique_object, parse_constant=reject_constant)
    strict_starts = {match.start(1) for match in SETUP_RECEIPT_START.finditer(text)}
    strict_starts.update(match.start(1) for match in SCHEMA_FIRST_PREFIX.finditer(text))
    indent_by_start: dict[int, int] = {match.start(2): len(match.group(1)) for match in OBJECT_LINE_START.finditer(text)}
    all_starts = sorted(strict_starts | set(indent_by_start))
    covered_until = 0
    for index, start in enumerate(all_starts):
        try:
            receipt, end = decoder.raw_decode(text, start)
        except (ValueError, RecursionError):
            if start in strict_starts:
                conflicts.append("malformed or truncated Foundation setup receipt")
                continue
            if start < covered_until:
                continue
            start_indent = indent_by_start.get(start, 0)
            next_top = len(text)
            for candidate in all_starts[index + 1:]:
                if indent_by_start.get(candidate, 0) <= start_indent:
                    next_top = candidate
                    break
            if SETUP_SCHEMA_HINT.search(text[start:next_top]):
                conflicts.append("malformed or truncated Foundation setup receipt")
            continue
        covered_until = max(covered_until, end)
        if not isinstance(receipt, dict) or receipt.get("schema_version") != "azhou-ai-hub.setup.v1":
            continue
        line_end = text.find("\n", end)
        if text[end:line_end if line_end != -1 else len(text)].strip():
            conflicts.append("unexpected trailing content after Foundation setup receipt")
        if receipt.get("status") not in ("pass", "dry_run"):
            conflicts.append(f"non-passing Foundation setup receipt status: {receipt.get('status')!r}")

    if depth < 3:
        wrapper_decoder = json.JSONDecoder()

        def visit(value: object) -> None:
            if isinstance(value, str):
                nested = value.lstrip()
                if nested.startswith(("{", "[", '"')) and "schema" in nested:
                    conflicts.extend(setup_conflicts(value, depth=depth + 1))
            elif isinstance(value, dict):
                for nested_value in value.values():
                    visit(nested_value)
            elif isinstance(value, list):
                for nested_value in value:
                    visit(nested_value)

        for match in re.finditer(r"(?m)^[ \t]*[\{\[\"]", text):
            start = match.start() + len(match.group(0)) - 1
            try:
                value, _ = wrapper_decoder.raw_decode(text, start)
            except (ValueError, RecursionError):
                continue
            visit(value)
    return list(dict.fromkeys(conflicts))


def argparse_conflicts(lines: list[str]) -> list[str]:
    conflicts = []
    inside_gate_output = False
    for index, line in enumerate(lines):
        if line.startswith("==> "):
            inside_gate_output = True
            continue
        if not ARGPARSE_ERROR.match(line):
            continue
        if inside_gate_output:
            continue
        previous = index - 1
        while previous >= 0 and lines[previous][:1].isspace() and lines[previous].strip():
            previous -= 1
        if previous >= 0 and ARGPARSE_USAGE.match(lines[previous]):
            conflicts.append(f"argument parser error line: {line.strip()}")
    return conflicts


def passing_summary_start(lines: list[str]) -> int | None:
    starts = (index for index in range(len(lines) - 2, -1, -1) if lines[index].startswith("{"))
    start = next(starts, None)
    if start is None:
        return None
    try:
        summary = json.loads(
            "\n".join(lines[start:-1]), object_pairs_hook=unique_object, parse_constant=reject_constant,
        )
    except (ValueError, RecursionError):
        return None
    if not isinstance(summary, dict) or summary.get("schema") != "azhou-hub.verify-summary.v1":
        return None
    if (summary.get("verdict") != "passed" or type(summary.get("exit_code")) is not int
            or summary["exit_code"] != 0 or summary.get("failed_gates") != []):
        return None
    gates = summary.get("gates")
    if not isinstance(gates, list) or not gates:
        return None
    labels = set()
    skipped = 0
    for gate in gates:
        if not isinstance(gate, dict) or gate.get("status") != "passed":
            return None
        label, count = gate.get("label"), gate.get("skipped")
        if not isinstance(label, str) or not label.strip() or label in labels:
            return None
        if not isinstance(gate.get("command"), str) or not gate["command"].strip():
            return None
        if type(gate.get("exit_code")) is not int or gate["exit_code"] != 0:
            return None
        if type(count) is not int or count < 0:
            return None
        labels.add(label)
        skipped += count
    if type(summary.get("skipped_tests")) is not int or summary["skipped_tests"] != skipped:
        return None
    return start


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exit-code", type=int, required=True)
    parser.add_argument("--output-file")
    parser.add_argument("--require-summary", action="store_true", help="Check the verifier JSON footer, not gate log text")
    parser.add_argument("--success-marker", default="verification passed")
    args = parser.parse_args(argv)
    if args.output_file:
        with open(args.output_file, encoding="utf-8", errors="replace") as handle:
            text = handle.read()
    else:
        text = sys.stdin.read()
    lines = text.splitlines()
    non_empty = [line for line in lines if line.strip()]
    conflicts: list[str] = []
    if args.exit_code != 0:
        conflicts.append(f"exit code is {args.exit_code}, not 0")
    if not non_empty or non_empty[-1].strip() != args.success_marker:
        conflicts.append("last captured line is not the gate's passing summary")
    diagnostic_lines = lines
    if args.require_summary:
        summary_start = passing_summary_start(non_empty)
        if summary_start is None:
            conflicts.append("missing, invalid, or non-passing verifier JSON summary")
        else:
            diagnostic_lines = non_empty[:summary_start]
    else:
        for line in lines:
            if FAILURE_PATTERN.search(line):
                conflicts.append(f"failure verdict line: {line.strip()}")
    conflicts.extend(argparse_conflicts(lines))
    conflicts.extend(setup_conflicts(text))
    skips = [line.strip() for line in diagnostic_lines if SKIP_PATTERN.search(line)]
    if conflicts:
        print("verdict: red")
        for item in conflicts:
            print(f"conflict: {item}")
        return 1
    print("verdict: green")
    for item in skips:
        print(f"skipped: {item}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
