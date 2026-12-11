"""Run unittest and optionally record skips and module timings."""

import json
import os
from pathlib import Path
import platform
from time import perf_counter_ns
import unittest

from scripts.windows_shard_trial import select_tests


def main() -> None:
    report = os.environ.pop("AZHOU_UNIT_TEST_REPORT", "")

    mode = os.environ.pop("AZHOU_SHARD_TRIAL", "")

    class TimingResult(unittest.TextTestResult):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.modules = {}
            self.started_cases = []

        def startTest(self, test):
            super().startTest(test)
            if mode:
                self.started_cases.append(test.id())
            self.started_ns = perf_counter_ns()

        def stopTest(self, test):
            elapsed_ns = perf_counter_ns() - self.started_ns
            super().stopTest(test)
            module = type(test).__module__
            row = self.modules.setdefault(module, {"module": module, "tests_timed": 0, "elapsed_ns": 0})
            row["tests_timed"] += 1
            row["elapsed_ns"] += elapsed_ns

    class ReportingRunner(unittest.TextTestRunner):
        resultclass = TimingResult

        def run(self, test):
            manifest = None
            if mode:
                test, manifest = select_tests(test, mode)
            started_ns = perf_counter_ns()
            result = super().run(test)
            wall_ns = perf_counter_ns() - started_ns
            payload = {
                "schema": "azhou-hub.unit-tests.v1",
                "platform": platform.platform(),
                "python": platform.python_version(),
                "tests_run": result.testsRun,
                "failures": len(result.failures),
                "errors": len(result.errors),
                "expected_failures": len(result.expectedFailures),
                "unexpected_successes": len(result.unexpectedSuccesses),
                "skipped": [{"id": case.id(), "reason": reason} for case, reason in result.skipped],
                "timing": {
                    "wall_ns": wall_ns,
                    "modules": sorted(result.modules.values(), key=lambda row: (-row["elapsed_ns"], row["module"])),
                },
            }
            if mode:
                payload["shard_trial"] = {
                    **manifest, "mode": mode, "started_cases": result.started_cases,
                    "revision": os.environ["GITHUB_SHA"], "run": os.environ["GITHUB_RUN_ID"],
                    "attempt": os.environ["GITHUB_RUN_ATTEMPT"], "passed": result.wasSuccessful(),
                }
            Path(report).write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
            return result

    unittest.main(module=None, testRunner=ReportingRunner if report else None)


if __name__ == "__main__":
    main()
