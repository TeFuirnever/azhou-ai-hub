from collections import Counter
from copy import deepcopy
import json
import os
from pathlib import Path
import sys
import unittest

A_MODULES = frozenset(["test_antigravity_hook_adapters", "test_antigravity_integration_plans", "test_arch_doc_provenance", "test_arch_doc_receipt", "test_arch_doc_verify", "test_archify", "test_azhou_runtime_state_recovery", "test_azhou_verify_gate_report", "test_brand_startup_discipline", "test_check_repository", "test_closeout_hook", "test_eli5_audience_assertion", "test_eli5_audience_boundaries", "test_excalidraw_benchmark", "test_excalidraw_lib", "test_excalidraw_style_docs", "test_host_receipt", "test_integration_common", "test_inventory_knowledge", "test_promotion_binding", "test_pstack_antigravity_builder", "test_pstack_copilot_hook_policy", "test_regression_rate", "test_release_manifest", "test_release_tag_binding", "test_replay_isolated", "test_scripted_skill_benchmarks", "test_session_insights_call_recorder", "test_session_insights_windows_publication", "test_skill_package", "test_skill_scripts_help", "test_subprocess_encoding", "test_subprocess_utf8_encoding", "test_super_gh_axi", "test_super_grill_me", "test_super_lavish", "test_super_rederive", "test_super_repo_pedant_parity", "test_super_repo_pedant_runtime_state", "test_unittest_report", "test_validate_execution_protocol", "test_verify_packages"])


def iter_tests(suite):
    for test in suite:
        if isinstance(test, unittest.TestSuite):
            yield from iter_tests(test)
        else:
            yield test


def select_tests(suite, mode):
    if mode not in ("serial", "a", "b"):
        raise ValueError("unknown shard")
    cases = list(iter_tests(suite))
    ids = [case.id() for case in cases]
    if not ids or len(ids) != len(set(ids)):
        raise ValueError("invalid discovery IDs")
    if any(isinstance(case, unittest.loader._FailedTest) for case in cases):
        raise ValueError("discovery error")
    def shard(case):
        module = type(case).__module__
        return "a" if module in A_MODULES else "b"
    selected = cases if mode == "serial" else [case for case in cases if shard(case) == mode]
    if not selected:
        raise ValueError("empty shard")
    return unittest.TestSuite(selected), {"expected_ids": ids, "selected_ids": [case.id() for case in selected]}


def validate(reports, include_serial):
    names = {"a", "b", "serial"} if include_serial else {"a", "b"}
    if set(reports) != names:
        raise ValueError("missing report")
    full = None
    for name, report in reports.items():
        meta = report["shard_trial"]
        if (report["schema"] != "azhou-hub.unit-tests.v1"
                or not report["platform"].startswith("Windows")
                or meta["mode"] != name or not meta["passed"]
                or any(report[key] for key in ("failures", "errors", "unexpected_successes"))):
            raise ValueError("invalid or failed suite")
        if tuple(meta[key] for key in ("revision", "run", "attempt")) != tuple(
            os.environ[key] for key in ("GITHUB_SHA", "GITHUB_RUN_ID", "GITHUB_RUN_ATTEMPT")
        ):
            raise ValueError("stale report")
        expected, selected, started = (Counter(meta[key]) for key in ("expected_ids", "selected_ids", "started_cases"))
        if not selected or any(n != 1 for n in expected.values()) or selected - expected:
            raise ValueError("invalid discovery")
        if selected != started or report["tests_run"] != sum(started.values()):
            raise ValueError("a discovered case did not start")
        if full is None:
            full = expected
        if expected != full:
            raise ValueError("different discovery across runners")
    a, b = (reports[key] for key in ("a", "b"))
    covered_a, covered_b = (Counter(x["shard_trial"]["started_cases"]) for x in (a, b))
    if covered_a & covered_b or covered_a + covered_b != full:
        raise ValueError("duplicate or lost case")
    merged = {k: a[k] for k in ("schema", "platform", "python")}
    if any(b[k] != merged[k] for k in ("schema", "platform", "python")):
        raise ValueError("incompatible Windows runners")
    for key in ("tests_run", "failures", "errors", "expected_failures", "unexpected_successes"):
        merged[key] = a[key] + b[key]
    merged["skipped"] = sorted(a["skipped"] + b["skipped"], key=lambda x: (x["id"], x["reason"]))
    merged["timing"] = {
        "wall_ns": max(a["timing"]["wall_ns"], b["timing"]["wall_ns"]),
        "modules": sorted(a["timing"]["modules"] + b["timing"]["modules"], key=lambda x: (-x["elapsed_ns"], x["module"])),
    }
    if include_serial:
        serial = reports["serial"]
        if (Counter(serial["shard_trial"]["started_cases"]) != full
                or any(serial[k] != merged[k] for k in ("platform", "python", "expected_failures"))
                or sorted(serial["skipped"], key=lambda x: (x["id"], x["reason"])) != merged["skipped"]):
            raise ValueError("does not match serial outcome")
    return merged


def main():
    include_serial = sys.argv[1] == "compare"
    names = ("a", "b", "serial") if include_serial else ("a", "b")
    reports = {name: json.loads((Path("receipts") / f"trial-{name}" / "trial.json").read_text(encoding="utf-8")) for name in names}
    merged = validate(reports, include_serial)
    for mutation in ("missing", "failed", "duplicate", "stale"):
        bad = deepcopy(reports)
        if mutation == "missing":
            del bad["a"]
        elif mutation == "failed":
            bad["a"]["shard_trial"]["passed"] = False
        elif mutation == "stale":
            bad["a"]["shard_trial"]["attempt"] = "wrong"
        else:
            bad["b"]["shard_trial"]["selected_ids"] += bad["a"]["shard_trial"]["selected_ids"][:1]
            bad["b"]["shard_trial"]["started_cases"] += bad["a"]["shard_trial"]["started_cases"][:1]
            bad["b"]["tests_run"] += 1
        try:
            validate(bad, include_serial)
        except ValueError:
            pass
        else:
            raise AssertionError(f"accepted bad report: {mutation}")
    print(json.dumps({"case_count": merged["tests_run"], "skip_count": len(merged["skipped"]),
                      "negative_controls": ["missing", "failed", "duplicate", "stale"],
                      "suite_seconds": {mode: round(r["timing"]["wall_ns"] / 1e9, 3) for mode, r in reports.items()}}))
    if not include_serial:
        Path("windows-unit-tests.json").write_text(json.dumps(merged, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
