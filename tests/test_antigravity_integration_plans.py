from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "scripts" / "azhou_hub.py"


class AntigravityIntegrationPlanTest(unittest.TestCase):
    def plan(self, *args):
        result = subprocess.run([sys.executable, str(CLI), "integrations", *args], cwd=ROOT,
                                capture_output=True, text=True, encoding="utf-8", check=False)
        self.assertEqual(0, result.returncode, result.stderr + result.stdout)
        return json.loads(result.stdout)

    def test_pstack_plan_names_runtime_and_host_adapter_inputs(self):
        result = self.plan("pstack-antigravity", "plan")
        self.assertEqual("antigravity-desktop", result["harness"])
        self.assertEqual(64, len(result["source_lock_sha256"]))
        self.assertEqual({"hub-runtime/antigravity/adapter.md", "hub-runtime/antigravity/setup.md",
                          "hub-runtime/antigravity/session-start.mjs", "tools/build-antigravity.mjs"},
                         set(result["adapter_inputs"]))
        self.assertTrue(all(len(item["sha256"]) == 64 and isinstance(item["mode"], int)
                            for item in result["adapter_inputs"].values()))

    def test_workbench_plan_selects_native_plugin_without_installing(self):
        result = self.plan("azhou-agent-inspector", "plan", "--harness", "antigravity-desktop")
        self.assertEqual("azhou-agent-workbench", result["plugin"])
        self.assertTrue((Path(result["plugin_root"]) / "plugin.json").is_file())
        self.assertEqual(64, len(result["source_lock_sha256"]))
        self.assertEqual("experimental", result["status"])
        self.assertEqual("2026-12-01", result["evidence_report_date"])
        self.assertEqual([
            "isolated CLI installation verified in a disposable home",
            "one CLI MCP invocation observed in a synthetic project with the timing hook enabled",
            "one Desktop App 2.36.0 panel case observed with the timing hook enabled in a synthetic project",
            "one user-scope installation registered with the native CLI on 2026-12-02",
            "one installed Desktop panel displayed Token counts and average rate in a synthetic conversation",
            "0.12.14 installed in an existing macOS user profile and exercised in Desktop 2.36.0 on 2026-12-02",
        ], result["observations"])
        self.assertEqual(ROOT / "evidence" / "antigravity-recon-2026-12-01.md", Path(result["evidence"]))
        self.assertTrue(Path(result["evidence"]).is_file())
        self.assertTrue(Path(result["installation_evidence"]).is_file())
        self.assertTrue(Path(result["usage_evidence"]).is_file())
        self.assertTrue(Path(result["user_profile_evidence"]).is_file())
        self.assertEqual([
            "Token metrics require a readable complete session transcript of at most 8 MiB",
            "average output rate includes thinking tokens and model wait",
            "other Desktop versions and broader workflows unverified",
        ], result["limitations"])


if __name__ == "__main__":
    unittest.main()
