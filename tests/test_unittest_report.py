import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


class UnittestReportTest(unittest.TestCase):
    def test_report_records_skips_and_preserves_failure_exit(self):
        with tempfile.TemporaryDirectory() as temp:
            fixture = Path(temp) / "test_fixture.py"
            fixture.write_text(
                "import unittest\n"
                "class Cases(unittest.TestCase):\n"
                "    @unittest.skip('platform dependency')\n"
                "    def test_skipped(self):\n"
                "        self.fail()\n"
                "    def test_failed(self):\n"
                "        self.fail('real failure')\n",
                encoding="utf-8",
            )
            (Path(temp) / "test_other.py").write_text(
                "import unittest\nclass Cases(unittest.TestCase):\n    def test_passed(self):\n        pass\n",
                encoding="utf-8",
            )
            report = Path(temp) / "report.json"
            result = subprocess.run(
                [sys.executable, "-m", "scripts.run_unittest", "discover", "-s", temp],
                cwd=ROOT, env=dict(os.environ, AZHOU_UNIT_TEST_REPORT=str(report)),
                capture_output=True, text=True, encoding="utf-8", timeout=30,
            )
            self.assertEqual(1, result.returncode, result.stderr)
            payload = json.loads(report.read_text(encoding="utf-8"))
            self.assertEqual(3, payload["tests_run"])
            self.assertEqual(1, payload["failures"])
            self.assertEqual(0, payload["errors"])
            self.assertEqual(
                [{"id": "test_fixture.Cases.test_skipped", "reason": "platform dependency"}],
                payload["skipped"],
            )
            timing = payload["timing"]
            self.assertGreater(timing["wall_ns"], 0)
            modules = timing["modules"]
            self.assertEqual({"test_fixture": 2, "test_other": 1}, {
                entry["module"]: entry["tests_timed"] for entry in modules
            })
            self.assertGreater(sum(entry["elapsed_ns"] for entry in modules), 0)
            self.assertLessEqual(sum(entry["elapsed_ns"] for entry in modules), timing["wall_ns"])
            self.assertEqual(sorted(modules, key=lambda entry: (-entry["elapsed_ns"], entry["module"])), modules)
