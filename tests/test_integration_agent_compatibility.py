"""Check generated Agent Compatibility entry points and immutable inputs."""

import json
from pathlib import Path
import tempfile
import tomllib
import unittest

from scripts import check_repository
from scripts import integration_agent_compatibility as adapter
from scripts import integration_common as common


class AgentCompatibilityTests(unittest.TestCase):
    def test_project_payload_for_each_host(self):
        source = common.package_root(adapter.COMPONENT)
        scanner_pin = json.loads((source / "scanner" / "package-lock.json").read_text())
        self.assertEqual(scanner_pin["packages"]["node_modules/agent-compatibility"]["version"], "0.1.7")
        original_skill = (source / "upstream/skills" / adapter.SKILL / "SKILL.md").read_text()
        original_roles = {agent.stem for agent in (source / "upstream/agents").glob("*.md")}
        self.assertEqual(len(original_roles), 4)
        with tempfile.TemporaryDirectory() as directory:
            for host, (_, skills, roles) in adapter.HOSTS.items():
                with self.subTest(host=host):
                    output = Path(directory) / host
                    receipt = adapter.build(host, "project", output, common.ROOT)
                    self.assertEqual(receipt["fingerprint"],
                                     adapter.plan(host, "project", common.ROOT)["fingerprint"])
                    skill = output / skills / adapter.SKILL
                    self.assertTrue((skill / "scanner/scan.py").is_file())
                    self.assertIn("round((deterministic_score", (skill / "SKILL.md").read_text())
                    self.assertIn("scanner score", check_repository.parse_skill_frontmatter(
                        (skill / "SKILL.md").read_text())["description"])
                    files = list((output / roles).iterdir())
                    self.assertEqual({file.stem for file in files}, original_roles)
                    self.assertTrue(all("@latest" not in file.read_text() for file in files))
                    self.assertEqual((source / "upstream/skills" / adapter.SKILL / "SKILL.md").read_text(),
                                     original_skill)
                    if host == "codex":
                        self.assertTrue(tomllib.loads((output / ".codex/config.toml").read_text())
                                        ["features"]["multi_agent_v2"])
                        for file in files:
                            self.assertEqual(tomllib.loads(file.read_text())["name"], file.stem)

    def test_native_manifest_and_output_collision(self):
        with tempfile.TemporaryDirectory() as directory:
            for host, (manifest, _, _) in adapter.HOSTS.items():
                with self.subTest(host=host):
                    output = Path(directory) / host
                    adapter.build(host, "native", output, common.ROOT)
                    before = (output / manifest).read_bytes()
                    self.assertEqual(json.loads(before)["name"], adapter.COMPONENT)
                    with self.assertRaisesRegex(common.IntegrationError, "new directory"):
                        adapter.build(host, "native", output, common.ROOT)
                    self.assertEqual((output / manifest).read_bytes(), before)

    def test_marketplaces_resolve_the_built_plugin(self):
        paths = {"codex": ".agents/plugins/marketplace.json",
                 "claude-code": ".claude-plugin/marketplace.json",
                 "zcode": "marketplace.json"}
        with tempfile.TemporaryDirectory() as directory:
            for host, market_path in paths.items():
                with self.subTest(host=host):
                    output = Path(directory) / host
                    adapter.build(host, "marketplace", output, common.ROOT)
                    market = json.loads((output / market_path).read_text())
                    self.assertEqual(market["name"], "azhou-agent-compatibility")
                    self.assertEqual(market["plugins"][0]["name"], adapter.COMPONENT)
                    plugin = output / adapter.COMPONENT
                    self.assertTrue((plugin / adapter.HOSTS[host][0]).is_file())
                    self.assertTrue((plugin / "skills" / adapter.SKILL / "scanner/scan.py").is_file())
                    self.assertEqual(len(list((plugin / "agents").iterdir())), 4)
                    if host == "claude-code":
                        skill = (plugin / "skills" / adapter.SKILL / "SKILL.md").read_text()
                        for role in ("compatibility-scan-review", "startup-review", "validation-review", "docs-reliability-review"):
                            self.assertIn(f"`agent-compatibility:{role}`", skill)
                        manifest = json.loads((plugin / adapter.HOSTS[host][0]).read_text())
                        self.assertNotIn("agents", manifest)
            with self.assertRaisesRegex(common.IntegrationError, "directly"):
                adapter.plan("antigravity", "marketplace", common.ROOT)
