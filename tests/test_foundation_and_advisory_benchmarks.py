"""Tests for the Foundation shared suite and four advisory skill benchmark wiring suites."""

from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FOUNDATION_SKILLS = (
    "super-azhou-info",
    "super-azhou-doctor",
    "super-azhou-setup",
    "super-azhou-verify",
)
ADVISORY_SKILLS = (
    "super-gh-axi",
    "super-imagegen",
    "super-lavish",
    "super-i-have-adhd",
)


def _run_suite(suite_dir: Path) -> tuple[dict, dict]:
    manifest = json.loads((suite_dir / "manifest.json").read_text(encoding="utf-8"))
    script = suite_dir / "benchmark.py"
    help_res = subprocess.run(
        [sys.executable, str(script), "--help"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=15,
        check=False,
    )
    if help_res.returncode != 0:
        raise AssertionError(f"{script} --help failed: {help_res.stderr}")
    if "usage" not in (help_res.stdout + help_res.stderr).lower():
        raise AssertionError(f"{script} --help did not print usage")

    check_res = subprocess.run(
        [sys.executable, str(script), "check"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
        check=False,
    )
    if check_res.returncode != 0:
        raise AssertionError(f"{script} check failed: {check_res.stdout}{check_res.stderr}")
    return manifest, json.loads(check_res.stdout)


class FoundationAndAdvisoryBenchmarksTest(unittest.TestCase):
    def test_foundation_shared_benchmark_suite_covers_all_four_skills(self) -> None:
        manifest, payload = _run_suite(ROOT / "benchmarks" / "foundation-cli")
        self.assertEqual(1, manifest["schema_version"])
        self.assertEqual("foundation-cli", manifest["suite"])
        self.assertEqual("foundation-shared", manifest["category"])
        self.assertTrue(manifest["wiring_only"])
        self.assertEqual("fixtures prove verifier wiring only", manifest["note"])
        self.assertEqual(list(FOUNDATION_SKILLS), manifest["skills"])

        self.assertEqual(1, payload["schema_version"])
        self.assertEqual("foundation-cli", payload["suite"])
        self.assertEqual(list(FOUNDATION_SKILLS), payload["skills"])
        self.assertEqual("fixtures prove verifier wiring only", payload["note"])
        self.assertTrue(payload["valid"])
        self.assertEqual([], payload["errors"])
        self.assertRegex(payload["package_digest"], r"^[0-9a-f]{64}$")
        self.assertEqual(set(FOUNDATION_SKILLS), set(payload["package_digests"]))
        for name in FOUNDATION_SKILLS:
            self.assertRegex(payload["package_digests"][name], r"^[0-9a-f]{64}$")
        self.assertEqual(manifest["checks"], [item["name"] for item in payload["checks"]])
        for item in payload["checks"]:
            self.assertEqual("passed", item["status"])
            self.assertTrue(item["detail"])

    def test_advisory_benchmark_suites_check_and_help(self) -> None:
        for skill in ADVISORY_SKILLS:
            with self.subTest(skill=skill):
                manifest, payload = _run_suite(ROOT / "benchmarks" / skill)
                self.assertEqual(1, manifest["schema_version"])
                self.assertEqual(skill, manifest["skill"])
                self.assertEqual("advisory-wrapper", manifest["category"])
                self.assertTrue(manifest["wiring_only"])
                self.assertEqual("fixtures prove verifier wiring only", manifest["note"])

                self.assertEqual(1, payload["schema_version"])
                self.assertEqual(skill, payload["skill"])
                self.assertEqual("fixtures prove verifier wiring only", payload["note"])
                self.assertTrue(payload["valid"])
                self.assertEqual([], payload["errors"])
                self.assertRegex(payload["package_digest"], r"^[0-9a-f]{64}$")
                self.assertEqual(manifest["checks"], [item["name"] for item in payload["checks"]])
                for item in payload["checks"]:
                    self.assertEqual("passed", item["status"])
                    self.assertTrue(item["detail"])


if __name__ == "__main__":
    unittest.main()
