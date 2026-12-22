from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from scripts import azhou_integrations, integration_agent_inspector as workbench, integration_common as common


ROOT = Path(__file__).resolve().parents[1]
COMPONENT = "azhou-agent-inspector"
PACKAGE = ROOT / "packages" / COMPONENT


class WorkbenchPlanTest(unittest.TestCase):
    def run_plan(self, host):
        with tempfile.TemporaryDirectory() as home:
            result = subprocess.run(
                [sys.executable, "-B", str(ROOT / "scripts/azhou_hub.py"), "integrations", COMPONENT,
                 "plan", "--harness", host],
                cwd=home, env=dict(os.environ, HOME=home, USERPROFILE=home, XDG_CONFIG_HOME=home),
                capture_output=True, encoding="utf-8", check=False,
            )
            self.assertEqual([], list(Path(home).iterdir()))
            return result

    def test_native_plans_match_the_current_source_without_installing(self):
        marketplace = {"marketplace_root": str(PACKAGE), "plugin": "azhou-agent-inspector@azhou-agent-tools"}
        desktop = {
            "plugin": "azhou-agent-workbench",
            "plugin_root": str(PACKAGE / "plugins/antigravity"),
            "status": "experimental",
            "limitations": [
                "Controlled Desktop installation and invocation were observed for the recorded revision. "
                "Current installations and broader host coverage require separate verification.",
                "Token metrics require enabling the Token usage hook and a readable, "
                "complete session transcript of at most 8 MiB",
                "model invocation average includes thinking tokens and model wait",
            ],
        }
        digest = common.plan_digest(common.load_lock(COMPONENT, hub_root=ROOT))
        for host, fields in (("codex", marketplace), ("zcode", marketplace), ("antigravity-desktop", desktop)):
            with self.subTest(host=host):
                result = self.run_plan(host)
                self.assertEqual(0, result.returncode, result.stderr)
                self.assertEqual({"harness": host, "source_lock_sha256": digest,
                                  "instructions": str(PACKAGE / "README.md"), **fields}, json.loads(result.stdout))

    def test_pi_plan_uses_only_the_explicit_native_project_package(self):
        package = PACKAGE / "plugins/pi"
        result = self.run_plan("pi")
        self.assertEqual(0, result.returncode, result.stderr)
        payload = json.loads(result.stdout)
        self.assertEqual("pi", payload["harness"])
        self.assertEqual("project", payload["scope"])
        self.assertEqual(str(package), payload["package_root"])
        self.assertEqual({
            "install": ["pi", "install", str(package), "--local"],
            "doctor": ["pi", "list"],
            "remove": ["pi", "remove", str(package), "--local"],
        }, payload["commands"])
        manifest = json.loads((package / "package.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["name"], payload["package"])
        self.assertEqual({"extensions": ["./workbench.ts"], "skills": [], "prompts": [], "themes": []},
                         manifest["pi"])
        self.assertNotIn("dependencies", manifest)
        self.assertFalse((package / "hooks").exists())
        self.assertFalse((package / ".mcp.json").exists())
        self.assertFalse((PACKAGE / "examples/pi-workbench.ts").exists())
        lock = common.load_lock(COMPONENT, hub_root=ROOT)
        for name in ("package.json", "workbench.ts", "turn-evidence.mjs", "performance.sql",
                     "workbench-performance.mjs", "LICENSE"):
            self.assertIn(f"plugins/pi/{name}", lock["files"])

    def test_public_readmes_and_unreleased_migration_link_to_pi_native_workbench(self):
        guide = "packages/azhou-agent-inspector/README.md#pi-terminal-workbench"
        for name in ("README.md", "README.zh-CN.md"):
            with self.subTest(document=name):
                lines = (ROOT / name).read_text(encoding="utf-8").splitlines()
                summary = next(line for line in lines if line.startswith("- [Super Workbench]"))
                row = next(line for line in lines if line.startswith("| `azhou-agent-inspector`"))
                self.assertIn("Pi", summary)
                self.assertIn(guide, row)
        unreleased = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8").split("## [Unreleased]", 1)[1]
        unreleased = unreleased.split("\n## [", 1)[0]
        self.assertIn(guide, unreleased)
        self.assertIn("examples/pi-workbench.ts", unreleased)
        self.assertIn("pi install", unreleased)
        self.assertNotIn("opt-in terminal preview", unreleased)

    def test_unknown_host_never_falls_back_to_the_marketplace(self):
        result = self.run_plan("unknown-host")
        self.assertEqual(2, result.returncode)
        self.assertIn("--harness", result.stderr)
        self.assertEqual("", result.stdout)

    def test_zcode_package_declares_only_the_live_metrics_hooks_and_server(self):
        plugin = PACKAGE / "plugins/zcode"
        hooks = json.loads((plugin / "hooks/hooks.json").read_text(encoding="utf-8"))["hooks"]
        self.assertEqual({"SessionStart", "UserPromptSubmit", "Stop"}, set(hooks))
        self.assertEqual("startup|clear", hooks["SessionStart"][0]["matcher"])
        servers = json.loads((plugin / ".mcp.json").read_text(encoding="utf-8"))["mcpServers"]
        self.assertEqual({COMPONENT}, set(servers))
        self.assertIs(True, servers[COMPONENT]["enabled"])
        self.assertEqual("stdio", servers[COMPONENT]["type"])
        self.assertEqual(["${ZCODE_PLUGIN_ROOT}/mcp/tps-server.mjs"], servers[COMPONENT]["args"])

    def test_registering_one_native_route_enables_selection_and_dispatch(self):
        output = io.StringIO()
        with patch.dict(workbench.ADAPTERS, {"test-desktop": workbench.ADAPTERS["antigravity-desktop"]}):
            with redirect_stdout(output):
                code = azhou_integrations.main([COMPONENT, "plan", "--harness", "test-desktop"])
        self.assertEqual(0, code)
        plan = json.loads(output.getvalue())
        self.assertEqual("test-desktop", plan["harness"])
        self.assertEqual(str(PACKAGE / "plugins/antigravity"), plan["plugin_root"])
        self.assertNotIn("marketplace_root", plan)
