from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).parents[1]
SCRIPT = ROOT / "skills" / "super-repo-pedant" / "scripts" / "validate_execution_protocol.py"
FIXTURES = ROOT / "benchmarks" / "super-repo-pedant" / "protocol"


class ValidateExecutionProtocolTest(unittest.TestCase):
    def run_validator(self, path: Path) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(SCRIPT), str(path)],
            cwd=ROOT,
            text=True,
            encoding="utf-8",
            capture_output=True,
            check=False,
        )

    def write_variant(self, value: dict) -> Path:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = Path(directory.name) / "execution.json"
        path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return path

    def valid_fixture(self) -> dict:
        return json.loads((FIXTURES / "valid.execution.json").read_text(encoding="utf-8"))

    def test_valid_protocol_passes(self) -> None:
        result = self.run_validator(FIXTURES / "valid.execution.json")
        self.assertEqual(0, result.returncode, result.stderr or result.stdout)
        self.assertTrue(json.loads(result.stdout)["valid"])

    def test_audit_rejects_nonzero_sync_count(self) -> None:
        protocol = self.valid_fixture()
        protocol["mode"] = "audit"
        protocol["events"][0]["message"] = protocol["events"][0]["message"].replace("evolve", "audit")
        result = self.run_validator(self.write_variant(protocol))
        self.assertIn("audit must report zero changes", result.stdout)
        self.assertEqual(1, result.returncode)
        protocol["events"][4]["message"] = "🧹 同步完成（changed=0）"
        result = self.run_validator(self.write_variant(protocol))
        self.assertEqual(0, result.returncode, result.stdout)

    def test_start_can_precede_scope_resolution(self) -> None:
        value = self.valid_fixture()
        value["events"][0]["message"] = f"🦊 阿舟 · Super Repo Pedant 启动（mode={value['mode']}, scope=unresolved）"
        result = self.run_validator(self.write_variant(value))
        self.assertEqual(0, result.returncode, result.stdout + result.stderr)

    def test_passed_result_requires_resolved_scope(self) -> None:
        value = self.valid_fixture()
        value["scope"] = "unresolved"
        value["events"][0]["message"] = f"🦊 阿舟 · Super Repo Pedant 启动（mode={value['mode']}, scope=unresolved）"
        result = self.run_validator(self.write_variant(value))
        self.assertEqual(1, result.returncode, result.stdout + result.stderr)
        self.assertTrue(any("scope" in error for error in json.loads(result.stdout)["errors"]))

    def test_default_protocol_uses_super_repo_pedant_namespace(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            protocol = project / ".azhou" / "super-repo-pedant" / "execution.json"
            protocol.parent.mkdir(parents=True)
            protocol.write_bytes((FIXTURES / "valid.execution.json").read_bytes())
            result = subprocess.run(
                [sys.executable, str(SCRIPT)],
                cwd=project,
                text=True,
                encoding="utf-8",
                capture_output=True,
                check=False,
            )
            self.assertEqual(0, result.returncode, result.stderr or result.stdout)
            self.assertTrue(json.loads(result.stdout)["valid"])

    def test_rejection_errors_print_utf8_under_cp1252_console(self) -> None:
        env = dict(os.environ, PYTHONIOENCODING="cp1252")
        result = subprocess.run(
            [sys.executable, str(SCRIPT), str(FIXTURES / "freeform-drift.execution.json")],
            cwd=ROOT,
            text=True,
            encoding="utf-8",
            capture_output=True,
            env=env,
            check=False,
        )
        self.assertEqual(1, result.returncode, result.stderr)
        self.assertNotIn("UnicodeEncodeError", result.stderr)
        payload = json.loads(result.stdout)
        self.assertFalse(payload["valid"])
        self.assertTrue(payload["errors"])

    def test_prior_v1_record_is_rejected_at_the_schema_version_gate(self) -> None:
        result = self.run_validator(FIXTURES / "prior-drift.execution.json")
        self.assertEqual(1, result.returncode)
        errors = json.loads(result.stdout)["errors"]
        self.assertTrue(any("schema_version" in error for error in errors))
        self.assertTrue(any("retired pipe grammar" in error for error in errors))
        self.assertTrue(
            any("super-repo-pedant.execution.v2" in error for error in errors)
        )

    def test_v2_freeform_brand_drift_is_rejected(self) -> None:
        result = self.run_validator(FIXTURES / "freeform-drift.execution.json")
        self.assertEqual(1, result.returncode)
        errors = json.loads(result.stdout)["errors"]
        self.assertTrue(any("events[0].message" in error for error in errors))
        self.assertTrue(any("inventory" in error for error in errors))
        self.assertTrue(any("verify_success" in error for error in errors))

    def test_injected_duplicate_field_in_authority_is_rejected(self) -> None:
        protocol = self.valid_fixture()
        protocol["events"][1]["message"] = (
            "🧭 范围锁定（authority=SKILL.md, projects=99, projects=1）"
        )
        result = self.run_validator(self.write_variant(protocol))
        self.assertEqual(1, result.returncode)
        errors = json.loads(result.stdout)["errors"]
        self.assertTrue(
            any("authority value must not contain the field delimiters" in error for error in errors)
        )

    def test_delimiter_inside_impact_value_is_rejected(self) -> None:
        protocol = self.valid_fixture()
        protocol["result"] = "failed"
        protocol["checks"][-1]["status"] = "failed"
        protocol["checks"][-1]["evidence"] = "Coverage tool returned an incomplete range."
        protocol["events"][-1] = {
            "stage": "verify_failure",
            "message": "❌ 验证失败（check=coverage, impact=late evidence, injected=1）",
        }
        result = self.run_validator(self.write_variant(protocol))
        self.assertEqual(1, result.returncode)
        errors = json.loads(result.stdout)["errors"]
        self.assertTrue(
            any("impact value must not contain the field delimiters" in error for error in errors)
        )

    def test_success_requires_every_check_and_must_be_last(self) -> None:
        protocol = self.valid_fixture()
        protocol["events"][-1]["completed_checks"].remove("coverage")
        protocol["events"].append(
            {"stage": "verify_failure", "message": "❌ 验证失败（check=coverage, impact=late evidence）"}
        )
        result = self.run_validator(self.write_variant(protocol))
        self.assertEqual(1, result.returncode)
        errors = json.loads(result.stdout)["errors"]
        self.assertTrue(any("completed_checks" in error for error in errors))
        self.assertTrue(any("last event" in error for error in errors))

    def test_failed_run_ends_with_exact_failure_anchor(self) -> None:
        protocol = self.valid_fixture()
        protocol["result"] = "failed"
        protocol["checks"][-1]["status"] = "failed"
        protocol["checks"][-1]["evidence"] = "Coverage tool returned an incomplete range."
        protocol["events"][-1] = {
            "stage": "verify_failure",
            "message": "❌ 验证失败（check=coverage, impact=one range needs direct read）",
        }
        result = self.run_validator(self.write_variant(protocol))
        self.assertEqual(0, result.returncode, result.stderr or result.stdout)


if __name__ == "__main__":
    unittest.main()
