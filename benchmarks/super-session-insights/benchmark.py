#!/usr/bin/env python3
"""Benchmark integrity check for the super-session-insights aggregate/report pipeline.

Fixtures prove wiring only: synthetic Codex/ZCode stores are built
at check time inside a temporary directory (nothing secret-shaped is checked
in), the CLI runs as a subprocess against them, and golden aggregates pin the
metric semantics. They are never evidence about model behavior.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CLI = ROOT / "skills" / "super-session-insights" / "scripts" / "session_insights.py"
MANIFEST = Path(__file__).resolve().parent / "manifest.json"

ALPHA = "-Users-test-dev-alpha"
BETA = "-Users-test-dev-beta"

SEED_SK = "sk-" + "FAKE" * 12
SEED_GHP = "ghp" + "_" + "0123456789abcdef" * 3
SEED_AKIA = "AKIA" + "0" * 16
SEED_AIZA = "AIza" + "Ab1" * 12 + "Ab1"
SEED_PEM = "-----BEGIN " + "PRIVATE KEY-----"
SEEDED_SECRETS = (SEED_SK, SEED_GHP, SEED_AKIA, SEED_AIZA, SEED_PEM)

FIRST_PROMPT_SHARED = "帮我修复登录 bug"
EXCERPT_SENTINEL = "换个思路，先写最小复现"


def line(record: dict) -> str:
    return json.dumps(record, ensure_ascii=False)


def codex_record(timestamp: str, record_type: str, payload: dict) -> str:
    return line({"timestamp": timestamp, "type": record_type, "payload": payload})


def codex_meta(timestamp: str, session_id: str, cwd: str, thread_source: str | None) -> str:
    payload = {"session_id": session_id, "cwd": cwd}
    if thread_source is not None:
        payload["thread_source"] = thread_source
    return codex_record(timestamp, "session_meta", payload)


def codex_message(timestamp: str, role: str, text: str) -> str:
    item_type = "output_text" if role == "assistant" else "input_text"
    return codex_record(
        timestamp,
        "response_item",
        {"type": "message", "role": role, "content": [{"type": item_type, "text": text}]},
    )


def codex_call(timestamp: str, name: str, namespace: str | None = None) -> str:
    payload = {"type": "function_call", "name": name, "arguments": "{}", "call_id": f"call_{name}"}
    if namespace is not None:
        payload["namespace"] = namespace
    return codex_record(timestamp, "response_item", payload)


def build_store(root: Path) -> None:
    """Build the synthetic multi-harness store declared in manifest.json."""
    home = str(Path.home())
    long_prompt = (
        f"{SEED_PEM}\n请检查 {home}/project/config 里的密钥 {SEED_SK}、{SEED_GHP}、{SEED_AKIA}、{SEED_AIZA}\n"
        + "长尾说明" * 60
    )

    codex_store = root / "sessions"
    (codex_store / "2026" / "09" / "01").mkdir(parents=True)
    (codex_store / "2026" / "09" / "01" / "rollout-2026-09-01T00-00-00-aaaaaaaa.jsonl").write_text(
        line({"type": "turn_context", "timestamp": "2026-09-01T00:00:00Z"}) + "\n",
        encoding="utf-8",
    )

    c1 = "c11111111-1111-1111-1111-111111111111"
    c1_file = codex_store / "2026" / "09" / "05" / "rollout-2026-09-05T08-00-00-bbbbbbbb.jsonl"
    c1_file.parent.mkdir(parents=True)
    c1_lines = [
        codex_meta("2026-09-05T08:00:00Z", c1, "/Users/test/dev/alpha", "user"),
        codex_record("2026-09-05T08:00:05Z", "turn_context", {"cwd": "/Users/test/dev/alpha"}),
        codex_message("2026-09-05T08:00:10Z", "user", "<environment_context>cwd info</environment_context>"),
        codex_record(
            "2026-09-05T08:00:20Z",
            "response_item",
            {
                "type": "message",
                "role": "developer",
                "content": [{"type": "input_text", "text": "injected instructions"}],
            },
        ),
        codex_message("2026-09-05T08:01:00Z", "user", FIRST_PROMPT_SHARED),
        codex_message("2026-09-05T08:01:30Z", "assistant", "我来看一下"),
        codex_call("2026-09-05T08:02:00Z", "Read"),
        codex_call("2026-09-05T08:02:30Z", "click", namespace="browser"),
        codex_message("2026-09-05T08:03:00Z", "user", "再跑一遍"),
        codex_record(
            "2026-09-05T08:03:30Z",
            "event_msg",
            {"type": "turn_aborted", "reason": "interrupted"},
        ),
        codex_message("2026-09-05T08:04:00Z", "assistant", "已确认"),
    ]
    c1_file.write_text("\n".join(c1_lines) + "\n{this codex line is not json\n", encoding="utf-8")

    c2 = "c22222222-2222-2222-2222-222222222222"
    c2_file = codex_store / "2026" / "09" / "05" / "rollout-2026-09-05T09-30-00-cccccccc.jsonl"
    c2_file.write_text(
        "\n".join(
            [
                codex_meta("2026-09-05T09:30:00Z", c2, "/Users/test/dev/alpha", "subagent"),
                codex_message("2026-09-05T09:30:10Z", "user", "subagent rollout task"),
                codex_message("2026-09-05T09:30:20Z", "assistant", "subagent done"),
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    c3 = "c33333333-3333-3333-3333-333333333333"
    c3_file = codex_store / "2026" / "09" / "06" / "rollout-2026-09-06T20-15-00-dddddddd.jsonl"
    c3_file.parent.mkdir(parents=True)
    c3_file.write_text(
        "\n".join(
            [
                codex_meta("2026-09-06T20:15:00Z", c3, "/Users/test/dev/beta", "user"),
                codex_message("2026-09-06T20:15:00Z", "user", long_prompt),
                codex_message("2026-09-06T20:16:00Z", "assistant", "已排好"),
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    c4 = "c44444444-4444-4444-4444-444444444444"
    (codex_store / "2026" / "09" / "04").mkdir(parents=True)
    (codex_store / "2026" / "09" / "04" / "rollout-2026-09-04T12-00-00-eeeeeeee.jsonl").write_text(
        "\n".join(
            [
                codex_meta("2026-09-04T12:00:00Z", c4, "/Users/test/dev/alpha", "user"),
                codex_record("2026-09-04T12:00:05Z", "turn_context", {"cwd": "/Users/test/dev/alpha"}),
                codex_record("2026-09-04T12:00:10Z", "turn_context", {"cwd": "/Users/test/dev/alpha"}),
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    c5 = "c55555555-5555-5555-5555-555555555555"
    (codex_store / "2026" / "09" / "03").mkdir(parents=True)
    (codex_store / "2026" / "09" / "03" / "rollout-2026-09-03T10-00-00-ffffffff.jsonl").write_text(
        "\n".join(
            [
                codex_meta("2026-09-03T10:00:00Z", c5, "/Users/test/dev/alpha", None),
                codex_message("2026-09-03T10:00:10Z", "user", "old-format rollout without thread_source"),
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    c6 = "c66666666-6666-6666-6666-666666666666"
    (codex_store / "2026" / "08" / "01").mkdir(parents=True)
    (codex_store / "2026" / "08" / "01" / "rollout-2026-08-01T10-00-00-0aaaaaaa.jsonl").write_text(
        "\n".join(
            [
                codex_meta("2026-08-01T10:00:00Z", c6, "/Users/test/dev/alpha", "user"),
                codex_message("2026-08-01T10:00:10Z", "user", "八月的旧 codex 会话"),
                codex_message("2026-08-01T10:00:20Z", "assistant", "好"),
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    (codex_store / "2026" / "09" / "06" / "not-a-rollout.jsonl").write_text(
        line({"type": "unknown_store_shape"}) + "\n",
        encoding="utf-8",
    )

    zcode_dir = root / "v2" / "sessions" / "deadbeefworkspace"
    zcode_dir.mkdir(parents=True)
    (zcode_dir / "claude-import-0123456789abcdef01234567.json").write_text(
        json.dumps({"meta": {"status": "done"}, "messages": []}, ensure_ascii=False),
        encoding="utf-8",
    )
    (zcode_dir / "session-data.json").write_text(
        json.dumps({"meta": {"status": "done"}, "messages": []}, ensure_ascii=False),
        encoding="utf-8",
    )
    (root / "v2" / "sessions" / "otherworkspace").mkdir(parents=True)


def run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(CLI), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )


def cli_json(*args: str) -> dict:
    completed = run_cli(*args)
    if completed.returncode != 0:
        raise AssertionError(f"CLI exit {completed.returncode}: {completed.stderr.strip()}")
    return json.loads(completed.stdout)


GOLDEN_CODEX_AGGREGATE: dict = {
    "status": "ok",
    "newest_session_at": "2026-09-06T20:16:00+00:00",
    "window_start": "2026-08-07T20:16:00+00:00",
    "session_count": 2,
    "skipped_subagent_sessions": 4,
    "files_scanned": 7,
    "malformed_lines": 1,
    "active_days": 2,
    "hour_histogram_utc": [
        0, 0, 0, 0, 0, 0, 0, 0, 7, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 2, 0, 0, 0,
    ],
    "project_distribution": {
        ".../dev-alpha": 1,
        ".../dev-beta": 1,
    },
    "tool_calls": {"Read": 1, "browser.click": 1},
    "turns": 3,
    "user_messages": 3,
    "assistant_messages": 3,
    "interruptions": 1,
    "interruption_rate": 0.3333,
    "error_count": 0,
    "repeated_first_prompt_count": 0,
    "inputs": {"file_count": 7},
}
GOLDEN_CODEX_DAYS60_SPOT = {"session_count": 3, "active_days": 3}
GOLDEN_CODEX_CAP1_SPOT = {"session_count": 1}


def check_manifest(errors: list[str]) -> None:
    try:
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        errors.append(f"manifest: unreadable ({type(exc).__name__})")
        return
    if manifest.get("schema_version") != 1:
        errors.append("manifest: schema_version must be 1")
    if manifest.get("skill") != "super-session-insights":
        errors.append("manifest: skill must be super-session-insights")
    fixtures = manifest.get("fixtures", {})
    for key in ("codex", "zcode"):
        if not fixtures.get(key):
            errors.append(f"manifest: fixtures.{key} must be declared")
    if not manifest.get("goldens"):
        errors.append("manifest: goldens inventory missing")


def cmd_check(_: argparse.Namespace) -> int:
    errors: list[str] = []
    check_manifest(errors)
    if errors:
        print(json.dumps({"valid": False, "errors": errors}, ensure_ascii=False, indent=2))
        return 1

    with tempfile.TemporaryDirectory() as directory:
        store = Path(directory) / "store"
        build_store(store)

        aggregate = cli_json(
            "aggregate", "--harness", "all", "--store-root", str(store)
        )
        codex = aggregate["harnesses"]["codex"]
        codex_digest_value = codex.get("inputs", {}).pop("composite_sha256", None)
        if not (isinstance(codex_digest_value, str) and len(codex_digest_value) == 64):
            errors.append("codex inputs.composite_sha256 missing or malformed")
        if codex != GOLDEN_CODEX_AGGREGATE:
            errors.append(
                "codex golden aggregate drift:\n"
                + json.dumps({"expected": GOLDEN_CODEX_AGGREGATE, "actual": codex}, ensure_ascii=False, indent=2)
            )
        zcode_section = aggregate["harnesses"]["zcode"]
        if zcode_section != {"status": "unsupported", "hold": "zcode unsupported"}:
            errors.append(f"fail-closed section drift for zcode: {zcode_section}")
        antigravity_section = aggregate["harnesses"]["antigravity-desktop"]
        if antigravity_section != {"status": "unsupported", "hold": "antigravity-desktop unsupported"}:
            errors.append(f"fail-closed section drift for antigravity-desktop: {antigravity_section}")
        if aggregate["holds"] != ["zcode unsupported", "antigravity-desktop unsupported"]:
            errors.append(f"holds drift: {aggregate['holds']}")
        zcode_detect = cli_json("detect", "--harness", "zcode", "--store-root", str(store))
        zcode_detect_entry = zcode_detect["harnesses"]["zcode"]
        if (
            zcode_detect_entry.get("store_present") is not True
            or zcode_detect_entry.get("status") != "unsupported"
            or zcode_detect_entry.get("hold") != "zcode unsupported"
        ):
            errors.append(f"zcode fail-closed detect drift: {zcode_detect_entry}")
        zcode_discover = cli_json("discover", "--harness", "zcode", "--store-root", str(store))
        if zcode_discover.get("status") != "unsupported" or zcode_discover.get("hold") != "zcode unsupported":
            errors.append(f"zcode fail-closed discover drift: {zcode_discover.get('status')}")
        zcode_metadata = cli_json("metadata", "--harness", "zcode", "--store-root", str(store))
        if zcode_metadata.get("status") != "unsupported" or zcode_metadata.get("hold") != "zcode unsupported":
            errors.append(f"zcode fail-closed metadata drift: {zcode_metadata.get('status')}")

        codex_days60 = cli_json(
            "aggregate", "--harness", "codex", "--store-root", str(store),
            "--days", "60",
        )["harnesses"]["codex"]
        for key, expected in GOLDEN_CODEX_DAYS60_SPOT.items():
            if codex_days60.get(key) != expected:
                errors.append(f"codex --days 60 spot check failed: {key}={codex_days60.get(key)} != {expected}")

        codex_capped = cli_json(
            "aggregate", "--harness", "codex", "--store-root", str(store),
            "--max-sessions", "1",
        )["harnesses"]["codex"]
        for key, expected in GOLDEN_CODEX_CAP1_SPOT.items():
            if codex_capped.get(key) != expected:
                errors.append(f"codex --max-sessions 1 spot check failed: {key}={codex_capped.get(key)} != {expected}")

        digest_first = codex_digest_value
        digest_second = cli_json(
            "aggregate", "--harness", "codex", "--store-root", str(store)
        )["harnesses"]["codex"]["inputs"]["composite_sha256"]
        if digest_first != digest_second:
            errors.append("composite digest not stable across two runs on untouched files")

        touched = store / "sessions/2026/09/05/rollout-2026-09-05T08-00-00-bbbbbbbb.jsonl"
        with touched.open("a", encoding="utf-8") as handle:
            handle.write(codex_record("2026-09-05T08:04:01Z", "unknown_event", {}) + "\n")
        os.utime(touched, None)
        digest_third = cli_json(
            "aggregate", "--harness", "codex", "--store-root", str(store)
        )["harnesses"]["codex"]["inputs"]["composite_sha256"]
        if digest_third == digest_first:
            errors.append("composite digest did not change after a fixture file content change")

        cache_cwd = Path(directory) / "cache-cwd"
        cache_cwd.mkdir()
        cache_path = cache_cwd / ".azhou" / "super-session-insights" / "metadata-cache.json"

        def cached_aggregate(*extra: str, harness: str = "codex") -> tuple[str, dict]:
            completed = subprocess.run(
                [
                    sys.executable, str(CLI), "aggregate",
                    "--harness", harness, "--store-root", str(store), *extra,
                ],
                cwd=cache_cwd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
            )
            if completed.returncode != 0:
                raise AssertionError(f"cached aggregate exit {completed.returncode}: {completed.stderr.strip()}")
            return completed.stdout, json.loads(completed.stdout)

        cold_out, _ = cached_aggregate()
        if not cache_path.is_file():
            errors.append("cache: excerpts-off aggregate did not write the metadata cache")
        else:
            blob = cache_path.read_text(encoding="utf-8")
            try:
                cached_schema = json.loads(blob).get("schema")
            except ValueError:
                cached_schema = None
            if cached_schema != "super-session-insights.metadata-cache.v1":
                errors.append(f"cache: schema drift: {cached_schema}")
            if '"first_prompt"' in blob:
                errors.append("cache: stores the raw first-prompt text key")
            for needle in (FIRST_PROMPT_SHARED, EXCERPT_SENTINEL, *SEEDED_SECRETS, ALPHA, BETA):
                if needle in blob:
                    errors.append("cache: contains transcript text or store-identifying names")
                    break
            home_path = str(Path.home())
            if home_path != "/" and home_path in blob:
                errors.append("cache: contains the absolute home path")

        warm_out, _warm = cached_aggregate()
        if warm_out != cold_out:
            errors.append("cache: warm-cache output differs from the cold run")
        cache_path.unlink(missing_ok=True)
        rebuilt_out, _rebuilt = cached_aggregate()
        if rebuilt_out != cold_out:
            errors.append("cache: deleted-cache output differs from the cold run")
        cache_path.write_text("{corrupt", encoding="utf-8")
        corrupt_out, _corrupt = cached_aggregate()
        if corrupt_out != cold_out:
            errors.append("cache: a corrupt cache file changed the aggregate output")

        def store_key(harness: str) -> str:
            resolved = str(store.resolve())
            return hashlib.sha256(f"{harness}\n{resolved}".encode("utf-8")).hexdigest()

        def poison_entry(harness: str, mutate) -> None:
            payload = json.loads(cache_path.read_text(encoding="utf-8"))
            section = payload["stores"][store_key(harness)]
            mutate(next(iter(section["files"].values())))
            cache_path.write_text(json.dumps(payload), encoding="utf-8")

        poisons = {
            "empty metadata": lambda entry: entry.update({"metadata": {}}),
            "missing field": lambda entry: entry["metadata"].pop("malformed_lines", None),
            "wrong type": lambda entry: entry["metadata"].update({"malformed_lines": "0", "message_lines": None}),
            "non-dict metadata": lambda entry: entry.update({"metadata": 42}),
            "nested tool_calls": lambda entry: entry["metadata"].update({"tool_calls": {"Read": "broken"}}),
        }
        for harness, cold_reference in (("codex", cold_out),):
            for name, mutate in poisons.items():
                cached_aggregate(harness=harness)
                poison_entry(harness, mutate)
                poisoned_out, _poisoned = cached_aggregate(harness=harness)
                if poisoned_out != cold_reference:
                    errors.append(f"cache: a poisoned {harness} entry ({name}) changed the aggregate output")

        excerpt_cwd = Path(directory) / "excerpt-cwd"
        excerpt_cwd.mkdir()
        excerpt_run = subprocess.run(
            [
                sys.executable, str(CLI), "aggregate",
                "--harness", "codex", "--store-root", str(store), "--include-excerpts",
            ],
            cwd=excerpt_cwd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        if excerpt_run.returncode != 0:
            errors.append(f"cache: excerpts aggregate failed: {excerpt_run.stderr.strip()}")
        elif (excerpt_cwd / ".azhou" / "super-session-insights" / "metadata-cache.json").exists():
            errors.append("cache: an excerpts-on run wrote the metadata cache")
        else:
            excerpts = json.loads(excerpt_run.stdout)["harnesses"]["codex"].get("excerpts", [])
            if not any(FIRST_PROMPT_SHARED in entry.get("first_prompt", "") for entry in excerpts):
                errors.append("cache: excerpts-on run lost the first-prompt text")

        out_dir = Path(directory) / "out"
        plain_aggregate = out_dir / "aggregate.json"
        completed = run_cli(
            "aggregate", "--harness", "all", "--store-root", str(store),
            "--out", str(plain_aggregate),
        )
        if completed.returncode != 0:
            errors.append(f"aggregate --out failed: {completed.stderr.strip()}")
        plain_report = out_dir / "report-plain.md"
        receipt = cli_json(
            "report", "--aggregate", str(plain_aggregate), "--out", str(plain_report)
        )
        if receipt.get("schema") != "super-session-insights.report.v1":
            errors.append(f"receipt schema drift: {receipt.get('schema')}")
        if len(receipt.get("inputs", [])) != 1:
            errors.append("receipt: expected inputs for the Codex store only")
        text = plain_report.read_text(encoding="utf-8")
        home = str(Path.home())
        if home != "/" and home in text:
            errors.append("privacy: plain report contains the absolute home path")
        aggregate_text = json.dumps(aggregate, ensure_ascii=False)
        for surface, surface_text in (("aggregate", aggregate_text), ("plain report", text)):
            for encoded in (ALPHA, BETA):
                if encoded in surface_text:
                    errors.append(f"privacy: {surface} contains an encoded project directory name")
        for secret in SEEDED_SECRETS:
            if secret in text:
                errors.append("privacy: plain report contains a seeded secret-shaped string")
        if EXCERPT_SENTINEL in text or FIRST_PROMPT_SHARED in text:
            errors.append("privacy: excerpts-off report contains transcript text")
        if "zcode unsupported" not in text:
            errors.append("report missing hold line: zcode unsupported")

        rich_aggregate = out_dir / "aggregate-excerpts.json"
        completed = run_cli(
            "aggregate", "--harness", "all", "--store-root", str(store),
            "--include-excerpts", "--out", str(rich_aggregate),
        )
        if completed.returncode != 0:
            errors.append(f"aggregate --include-excerpts failed: {completed.stderr.strip()}")
        rich_report = out_dir / "report-excerpts.md"
        cli_json(
            "report", "--aggregate", str(rich_aggregate),
            "--out", str(rich_report), "--include-excerpts",
        )
        rich_text = rich_report.read_text(encoding="utf-8")
        if FIRST_PROMPT_SHARED not in rich_text:
            errors.append("excerpts-on report lost the shared first prompt")
        if "[redacted-secret]" not in rich_text:
            errors.append("excerpts-on report shows no redaction marker")
        if home != "/" and home in rich_text:
            errors.append("privacy: excerpts-on report contains the absolute home path")
        if "~" not in rich_text:
            errors.append("excerpts-on report shows no home-path redaction")
        for secret in SEEDED_SECRETS:
            if secret in rich_text:
                errors.append("privacy: excerpts-on report contains a seeded secret-shaped string")
        if "Review before sharing" not in rich_text:
            errors.append("report missing the fixed review-before-sharing footer")
        for encoded in (ALPHA, BETA):
            if encoded in rich_text:
                errors.append("privacy: excerpts-on report contains an encoded project directory name")

        zcode_only = cli_json("aggregate", "--harness", "zcode", "--store-root", str(store))
        zcode_probe = zcode_only["harnesses"]["zcode"]
        numeric_keys = {"session_count", "active_days", "tool_calls", "turns"} & set(zcode_probe)
        if numeric_keys:
            errors.append(f"zcode fail-closed section carries speculative metrics: {sorted(numeric_keys)}")

        roast_report = out_dir / "report-roast.md"
        roast_receipt = cli_json(
            "report", "--aggregate", str(plain_aggregate), "--out", str(roast_report), "--tone", "roast"
        )
        roast_text = roast_report.read_text(encoding="utf-8")
        plain_lines = plain_report.read_text(encoding="utf-8").splitlines(keepends=True)

        def heading_index(lines: list[str], suffix: str) -> int | None:
            return next(
                (index for index, line in enumerate(lines) if line.startswith("## ") and line.rstrip("\n").endswith(suffix)),
                None,
            )

        roast_start = heading_index(roast_text.splitlines(keepends=True), "roast")
        plain_receipt_at = heading_index(plain_lines, "Receipt")
        plain_body = "".join(plain_lines[:plain_receipt_at]) if plain_receipt_at is not None else ""
        roast_heading = next(
            (line for line in roast_text.splitlines(keepends=True) if line.startswith("## ") and line.rstrip("\n").endswith("roast")),
            None,
        )
        if roast_heading is None or plain_receipt_at is None:
            errors.append("roast: the roast section is missing from the roast report")
        else:
            roast_lines_all = roast_text.splitlines(keepends=True)
            roast_start = roast_lines_all.index(roast_heading)
            roast_end = next(
                (
                    index
                    for index in range(roast_start + 1, len(roast_lines_all))
                    if roast_lines_all[index].startswith("## ")
                ),
                len(roast_lines_all),
            )
            stripped = "".join(roast_lines_all[:roast_start] + roast_lines_all[roast_end:])
            stripped_receipt_at = heading_index(stripped.splitlines(keepends=True), "Receipt")
            stripped_body = (
                "".join(stripped.splitlines(keepends=True)[:stripped_receipt_at])
                if stripped_receipt_at is not None
                else ""
            )
            if stripped_body != plain_body:
                errors.append("roast: stripping the roast section changed the machine body")
            rendered_lines = [
                line
                for line in roast_lines_all[roast_start:roast_end]
                if line.startswith("- ")
            ]
            if not rendered_lines:
                errors.append("roast: no roast lines rendered")
            for roast_line in rendered_lines:
                numbers = re.findall(r"\d+(?:\.\d+)?", roast_line)
                if not numbers:
                    errors.append(f"roast: line cites no statistic: {roast_line}")
                for number in numbers:
                    if number not in plain_body:
                        errors.append(f"roast: line cites a value absent from the machine body: {number}")
        roast_machine = {key: value for key, value in roast_receipt.items() if key != "artifacts"}
        plain_machine = {key: value for key, value in receipt.items() if key != "artifacts"}
        if roast_machine != plain_machine:
            errors.append("roast: receipt machine fields drifted across tones")
        if any(line.startswith("## ") and line.rstrip("\n").endswith("roast") for line in plain_lines):
            errors.append("roast: the default report rendered a roast section")

    verdict = {"valid": not errors, "errors": errors}
    print(json.dumps(verdict, ensure_ascii=False, indent=2))
    return 0 if not errors else 1


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    check = subparsers.add_parser("check", help="validate manifest, fixtures, goldens, and negative controls")
    check.set_defaults(func=cmd_check)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
