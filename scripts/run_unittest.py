"""Run unittest and optionally write an exact record of skipped tests."""

import json
import os
from pathlib import Path
import platform
import unittest


def main() -> None:
    report = os.environ.pop("AZHOU_UNIT_TEST_REPORT", "")

    class ReportingRunner(unittest.TextTestRunner):
        def run(self, test):
            result = super().run(test)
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
            }
            Path(report).write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
            return result

    unittest.main(module=None, testRunner=ReportingRunner if report else None)


if __name__ == "__main__":
    main()
