"""Partition Windows unittest modules and combine attempt-bound receipts."""

from collections import Counter
import json
import os
from pathlib import Path
import sys
import unittest

A_MODULES = frozenset({
    'test_antigravity_hook_adapters',
    'test_antigravity_integration_plans',
    'test_arch_doc_provenance',
    'test_arch_doc_receipt',
    'test_arch_doc_verify',
    'test_archify',
    'test_azhou_runtime_state_recovery',
    'test_azhou_verify_gate_report',
    'test_brand_startup_discipline',
    'test_check_repository',
    'test_closeout_hook',
    'test_eli5_audience_assertion',
    'test_eli5_audience_boundaries',
    'test_excalidraw_benchmark',
    'test_excalidraw_lib',
    'test_excalidraw_style_docs',
    'test_host_receipt',
    'test_integration_common',
    'test_inventory_knowledge',
    'test_promotion_binding',
    'test_pstack_antigravity_builder',
    'test_pstack_copilot_hook_policy',
    'test_regression_rate',
    'test_release_manifest',
    'test_release_tag_binding',
    'test_replay_isolated',
    'test_scripted_skill_benchmarks',
    'test_session_insights_call_recorder',
    'test_session_insights_windows_publication',
    'test_skill_package',
    'test_skill_scripts_help',
    'test_subprocess_encoding',
    'test_subprocess_utf8_encoding',
    'test_super_gh_axi',
    'test_super_grill_me',
    'test_super_lavish',
    'test_super_rederive',
    'test_super_repo_pedant_parity',
    'test_super_repo_pedant_runtime_state',
    'test_unittest_report',
    'test_validate_execution_protocol',
    'test_verify_packages',
})

SLOTS = ("a", "b")
COUNTS = ("tests_run", "failures", "errors", "expected_failures", "unexpected_successes")
IDENTITY_VARS = ("GITHUB_SHA", "GITHUB_RUN_ID", "GITHUB_RUN_ATTEMPT")


def run_identity():
    return tuple(os.environ[key] for key in IDENTITY_VARS)


def iter_cases(suite):
    for case in suite:
        if isinstance(case, unittest.TestSuite):
            yield from iter_cases(case)
        else:
            yield case


def select(suite, slot):
    if slot not in SLOTS:
        raise ValueError("unknown Windows test shard")
    cases = list(iter_cases(suite))
    inventory = [case.id() for case in cases]
    if not inventory or len(inventory) != len(set(inventory)):
        raise ValueError("empty or duplicate unittest discovery")
    if any(isinstance(case, unittest.loader._FailedTest) for case in cases):
        raise ValueError("unittest discovery error")
    selected = [case for case in cases if (type(case).__module__ in A_MODULES) == (slot == "a")]
    return unittest.TestSuite(selected), inventory


def _natural(value):
    return type(value) is int and value >= 0


def _ids(values):
    if not isinstance(values, list) or not values or any(not isinstance(value, str) or not value for value in values):
        raise ValueError("missing or invalid test IDs")
    if len(set(values)) != len(values):
        raise ValueError("duplicate test IDs")
    return set(values)


def _check(report, slot, identity):
    meta = report["shard"]
    if (report["schema"] != "azhou-hub.unit-tests.v1" or not report["platform"].startswith("Windows")
            or meta["slot"] != slot):
        raise ValueError("unexpected Windows receipt")
    if (meta["sha"], meta["run"], meta["attempt"]) != identity:
        raise ValueError("stale Windows receipt")
    if (not all(_natural(report[key]) for key in COUNTS)
            or any(report[key] for key in ("failures", "errors", "unexpected_successes"))):
        raise ValueError("invalid or failed Windows test results")
    inventory, started = _ids(meta["inventory"]), _ids(meta["started"])
    if not started <= inventory or report["tests_run"] != len(started) or report["expected_failures"] > len(started):
        raise ValueError("invalid Windows test coverage")
    skips = report["skipped"]
    if not isinstance(skips, list) or any(not isinstance(row["reason"], str) for row in skips):
        raise ValueError("invalid skip results")
    if skips and not _ids([row["id"] for row in skips]) <= started:
        raise ValueError("skip for unstarted test")
    timing = report["timing"]
    if not _natural(timing["wall_ns"]) or not isinstance(timing["modules"], list):
        raise ValueError("invalid test timings")
    for row in timing["modules"]:
        if (not isinstance(row["module"], str) or not _natural(row["tests_timed"])
                or not _natural(row["elapsed_ns"])):
            raise ValueError("invalid module timing")
    return inventory, started


def combine(reports, identity):
    if set(reports) != set(SLOTS):
        raise ValueError("missing Windows receipt")
    a, b = (reports[slot] for slot in SLOTS)
    try:
        inventory_a, started_a = _check(a, "a", identity)
        inventory_b, started_b = _check(b, "b", identity)
        if inventory_a != inventory_b or started_a & started_b or started_a | started_b != inventory_a:
            raise ValueError("missing or duplicated Windows tests")
        if any(a[key] != b[key] for key in ("platform", "python")):
            raise ValueError("incompatible Windows runners")
        modules = a["timing"]["modules"] + b["timing"]["modules"]
        if any(count > 1 for count in Counter(row["module"] for row in modules).values()):
            raise ValueError("module split across Windows shards")
        return {
            **{key: a[key] for key in ("schema", "platform", "python")},
            **{key: a[key] + b[key] for key in COUNTS},
            "skipped": sorted(a["skipped"] + b["skipped"], key=lambda row: (row["id"], row["reason"])),
            "timing": {
                "wall_ns": max(a["timing"]["wall_ns"], b["timing"]["wall_ns"]),
                "modules": sorted(modules, key=lambda row: (-row["elapsed_ns"], row["module"])),
            },
        }
    except (AttributeError, KeyError, TypeError) as exc:
        raise ValueError("malformed Windows receipt") from exc


def read_reports(root, attempt):
    reports = {}
    for slot in SLOTS:
        path = root / f"windows-shard-{attempt}-{slot}" / "report.json"
        if not path.is_file():
            raise ValueError(f"Missing Windows shard {slot} for attempt {attempt}. Use Re-run all jobs.")
        reports[slot] = json.loads(path.read_text(encoding="utf-8"))
    return reports


def main():
    identity = run_identity()
    try:
        report = combine(read_reports(Path(sys.argv[1]), identity[2]), identity)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    Path(sys.argv[2]).write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Verified {report['tests_run']} Windows tests, including {len(report['skipped'])} skips.")


if __name__ == "__main__":
    main()
