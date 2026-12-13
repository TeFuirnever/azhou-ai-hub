"""Check generated Agent Compatibility entry points and immutable inputs."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import tomllib
import unittest
from unittest.mock import patch

from scripts import check_repository
from scripts import integration_agent_compatibility as adapter
from scripts import integration_common as common
from scripts import integration_cursor_toolkit as toolkit


class HostLayoutParityTests(unittest.TestCase):
    paths = {
        "claude-code": (".claude-plugin/plugin.json", ".claude/skills", ".claude/agents"),
        "codex": (".codex-plugin/plugin.json", ".agents/skills", ".codex/agents"),
        "antigravity": ("plugin.json", ".agents/skills", ".agents/agents"),
        "zcode": (".zcode-plugin/plugin.json", ".agents/skills", ".zcode/agents"),
    }

    def test_shipping_layouts_keep_role_permissions_and_do_not_register_services(self):
        with tempfile.TemporaryDirectory() as tmp:
            for host, (manifest, skills, roles) in self.paths.items():
                for source, count in ((adapter, 4), (toolkit, 2)):
                    layouts = ["project"]
                    if source is adapter or host != "codex":
                        layouts.append("native")
                    if source is adapter and host != "antigravity":
                        layouts.append("marketplace")
                    for layout in layouts:
                        with self.subTest(component=source.COMPONENT, host=host, layout=layout):
                            output = Path(tmp) / f"{source.COMPONENT}-{host}-{layout}"
                            with patch.object(source, "plugin_host", wraps=source.plugin_host) as resolve:
                                result = source.build(host, layout, output, common.ROOT)
                                resolve.assert_called_once_with(source.COMPONENT, host, layout)
                            self.assertEqual(result, {**source.plan(host, layout, common.ROOT), "output": str(output)})
                            plugin = output / source.COMPONENT if layout == "marketplace" else output
                            self.assertTrue((plugin / (skills if layout == "project" else "skills")).is_dir())
                            self.assertEqual((plugin / manifest).exists(), layout != "project")
                            if layout != "project":
                                metadata = json.loads((plugin / manifest).read_bytes())
                                self.assertFalse({"hooks", "mcpServers"} & metadata.keys())
                                self.assertEqual("agents" in metadata, host == "zcode")
                            self.assertEqual((plugin / ".codex/config.toml").exists(),
                                             host == "codex" and layout == "project")
                            forbidden = {"hooks.json", ".mcp.json", "mcp.json", "mcp_config.json"}
                            self.assertFalse([p for p in output.rglob("*") if p.name.lower() in forbidden])
                            role_files = list((plugin / (roles if layout == "project" else "agents")).iterdir())
                            self.assertEqual(len(role_files), count)
                            for role in role_files:
                                text = role.read_text(encoding="utf-8")
                                if host == "codex":
                                    self.assertEqual(role.suffix, ".toml")
                                    self.assertEqual(set(tomllib.loads(text)), {"name", "description", "developer_instructions"})
                                else:
                                    expected = {
                                        "claude-code": ["model: inherit", "tools: Read, Grep, Glob, Bash"],
                                        "zcode": ["tools: [Read, Grep, Glob, Bash]"],
                                        "antigravity": ["model: inherit", "mainAgent: false", "subagent: true",
                                                        "commandExecutionPolicy: sandbox", "tools: [read_file, run_command]"],
                                    }
                                    self.assertEqual(text.split("\n---\n", 1)[0].splitlines()[3:], expected[host])

    def test_api_rejects_unsupported_routes_before_creating_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            for source, host, layout in (
                (adapter, "pi", "project"), (adapter, "dsh", "project"), (adapter, "codex", "bogus"),
                (adapter, "antigravity", "marketplace"), (toolkit, "codex", "native"),
                (toolkit, "dsh", "project"), (toolkit, "claude-code", "marketplace"),
            ):
                with self.subTest(component=source.COMPONENT, host=host, layout=layout):
                    output = Path(tmp) / f"{source.COMPONENT}-{host}-{layout}"
                    with self.assertRaises(common.IntegrationError):
                        source.plan(host, layout, common.ROOT)
                    with self.assertRaises(common.IntegrationError):
                        source.build(host, layout, output, common.ROOT)
                    self.assertFalse(output.exists())

    def test_cli_rejects_unsupported_routes_before_creating_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "no bundle"
            for source, host, layout, code in (
                (adapter, "pi", "project", 2), (toolkit, "dsh", "project", 2),
                (adapter, "antigravity", "marketplace", 1), (toolkit, "codex", "native", 1),
                (toolkit, "claude-code", "marketplace", 2), (adapter, "codex", "bogus", 2),
            ):
                with self.subTest(component=source.COMPONENT, host=host, layout=layout):
                    result = subprocess.run(
                        [sys.executable, "scripts/azhou_hub.py", "integrations", source.COMPONENT, "build",
                         "--host", host, "--layout", layout, "--output", str(output)],
                        cwd=common.ROOT, capture_output=True,
                    )
                    self.assertEqual(result.returncode, code)
                    self.assertFalse(output.exists())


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
