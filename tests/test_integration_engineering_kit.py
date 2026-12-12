from pathlib import Path
import json
import tempfile
import unittest
from unittest.mock import patch

from scripts import integration_common as common
from scripts import integration_engineering_kit as kit


class EngineeringKitTest(unittest.TestCase):
    def test_build_uses_one_manifest_and_keeps_both_reviewer_families(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "kit"
            result = kit.build("claude-code", output, common.ROOT)
            manifests = list(output.rglob("plugin.json"))
            self.assertEqual(manifests, [output / ".claude-plugin/plugin.json"])
            manifest = json.loads(manifests[0].read_text())
            self.assertEqual(manifest["name"], "super-engineering-kit")
            self.assertFalse({"hooks", "mcpServers"} & set(manifest))
            self.assertFalse((output / "hooks").exists())
            self.assertFalse(list(output.rglob(".mcp.json")))
            default = (output / "skills/thermos/SKILL.md").read_text()
            self.assertIn('subagent_type: "super-engineering-kit:thermo-nuclear-review-subagent"', default)
            adapter = (output / "docs/harness/claude-code.md").read_text()
            self.assertIn("super-engineering-kit:poteto-agent", adapter)
            self.assertNotIn("pstack-azhouzhou:", adapter)
            help_text = (output / "skills/poteto-help/SKILL.md").read_text()
            self.assertNotIn("pstack-azhouzhou@", help_text)
            secondary = (output / "skills/cursor-toolkit-thermos/SKILL.md").read_text()
            self.assertIn("name: cursor-toolkit-thermos", secondary)
            self.assertIn("super-engineering-kit:cursor-toolkit-thermo-nuclear-review-subagent", secondary)
            self.assertNotIn("`cursor-toolkit:", secondary)
            self.assertNotIn('subagent_type: "thermo-nuclear-', secondary)
            self.assertIn('subagent_type: "super-engineering-kit:cursor-toolkit-thermo-nuclear-review-subagent"', secondary)
            self.assertTrue((output / "agents/thermo-nuclear-review-subagent.md").is_file())
            self.assertTrue((output / "agents/cursor-toolkit-thermo-nuclear-review-subagent.md").is_file())
            compat = output / "skills/check-agent-compatibility"
            self.assertIn("super-engineering-kit:compatibility-scan-review", (compat / "SKILL.md").read_text())
            self.assertTrue((compat / "scanner/package-lock.json").is_file())
            self.assertEqual(set(result["components"]), {"pstack", "cursor-toolkit", "agent-compatibility"})
            self.assertEqual(len(list((output / "licenses").glob("*.txt"))), 5)

    def test_unsupported_host_and_existing_output_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp)
            with self.assertRaisesRegex(common.IntegrationError, "Claude Code"):
                kit.plan("codex", common.ROOT)
            with self.assertRaisesRegex(common.IntegrationError, "new directory"):
                kit.build("claude-code", output, common.ROOT)
            self.assertEqual(list(output.iterdir()), [])

    def test_source_drift_cleans_only_the_owned_new_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "kit"
            with patch.object(kit, "plan", side_effect=[{"fingerprint": "old"}, {"fingerprint": "new"}]):
                with self.assertRaisesRegex(common.IntegrationError, "changed"):
                    kit.build("claude-code", output, common.ROOT)
            self.assertFalse(output.exists())
