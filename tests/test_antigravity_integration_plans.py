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
        self.assertTrue(Path(result["instructions"]).is_file())
        self.assertIn("Controlled Desktop installation and invocation were observed for the recorded revision. "
                      "Current installations and broader host coverage require separate verification.",
                      result["limitations"])
        self.assertNotIn("observations", result)


if __name__ == "__main__":
    unittest.main()
