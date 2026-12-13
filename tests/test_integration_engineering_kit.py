from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import tomllib
import unittest
from unittest.mock import patch

from scripts import integration_common as common
from scripts import integration_engineering_kit as kit


class EngineeringKitTest(unittest.TestCase):
    def test_cli_build_matches_plan_and_native_layout_without_registration(self):
        with tempfile.TemporaryDirectory() as tmp:
            for host, activation, native, explicit in (
                ("claude-code", "native", 10, 0), ("codex", "explicit", 4, 6),
            ):
                with self.subTest(host=host):
                    output = Path(tmp) / host
                    cmd = [sys.executable, "scripts/azhou_hub.py", "integrations", kit.COMPONENT]

                    def run(*args):
                        return json.loads(subprocess.check_output(
                            [*cmd, *args, "--host", host], cwd=common.ROOT, text=True, encoding="utf-8",
                        ))

                    plan = run("plan")
                    self.assertFalse(output.exists())
                    self.assertEqual(run("build", "--output", str(output.absolute())),
                                     {**plan, "output": str(output.absolute())})
                    self.assertEqual(json.loads((output / "components.json").read_bytes()), plan)
                    self.assertEqual(plan["host"], host)
                    self.assertEqual(plan["activation"], {"hooks": False, "mcp": False, "project_roles": activation})
                    self.assertEqual(plan["adapter_sha256"], hashlib.sha256(Path(kit.__file__).read_bytes()).hexdigest())
                    inputs = {k: v for k, v in plan.items() if k not in {"status", "fingerprint"}}
                    self.assertEqual(plan["fingerprint"], common.plan_digest(inputs))
                    self.assertEqual(len(list((output / "agents").glob("*.md"))), native)
                    self.assertEqual(len(list((output / "project-roles/agents").glob("*.toml"))), explicit)
                    registrations = {".mcp.json", "mcp.json", "mcp_config.json", "hooks.json", "config.toml"}
                    self.assertFalse([p for p in output.rglob("*") if p.name.lower() in registrations])

    def test_role_preview_is_only_for_supported_project_roles(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp).resolve()
            for host in ("claude-code", "dsh", "pi", "zcode", "antigravity"):
                with self.subTest(host=host), self.assertRaises(SystemExit) as rejected, redirect_stderr(io.StringIO()):
                    kit.main(["roles", "--host", host, "--project", str(project)])
                self.assertEqual(rejected.exception.code, 2)
                self.assertEqual(list(project.iterdir()), [])

    def test_each_command_selects_one_adapter_including_role_preview_and_drift_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp).resolve()
            for host, action in (("claude-code", "build"), ("codex", "build"), ("codex", "roles")):
                args = ["--project", str(project)] if action == "roles" else ["--output", str(project / host)]
                with self.subTest(host=host, action=action), redirect_stdout(io.StringIO()):
                    with patch.object(kit, "kit_adapter", wraps=kit.kit_adapter) as select:
                        self.assertEqual(kit.main([action, "--host", host, *args]), 0)
                        select.assert_called_once_with(host)
            self.assertFalse((project / ".codex").exists())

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

    def test_codex_plugin_and_project_roles_are_separate(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "kit"
            result = kit.build("codex", output, common.ROOT)
            manifest = json.loads((output / ".codex-plugin/plugin.json").read_text())
            self.assertEqual(manifest["name"], "super-engineering-kit")
            self.assertEqual(manifest["skills"], "./skills/")
            self.assertFalse({"hooks", "mcpServers", "agents"} & set(manifest))
            self.assertEqual(len(list((output / "agents").glob("*.md"))), 4)
            self.assertFalse(list((output / "agents").glob("*.toml")))
            self.assertFalse(list(output.rglob("config.toml")))
            roles = output / "project-roles/agents"
            self.assertEqual(len(list(roles.glob("*.toml"))), 6)
            self.assertIn('name = "cursor-toolkit-thermo-nuclear-review-subagent"',
                          (roles / "cursor-toolkit-thermo-nuclear-review-subagent.toml").read_text())
            self.assertEqual(result["activation"]["project_roles"], "explicit")
            self.assertFalse((roles / "poteto-agent.toml").exists())
            self.assertEqual(
                (output / "skills/poteto-mode/SKILL.md").read_bytes(),
                (kit._pstack(common.ROOT, "codex") / "skills/poteto-mode/SKILL.md").read_bytes(),
            )
            self.assertTrue((output / "skills/cli-for-agents/SKILL.md").is_file())

    def test_toolkit_dispatch_and_roles_resolve_their_own_rubrics(self):
        with tempfile.TemporaryDirectory() as tmp:
            for host, directory, suffix in (
                ("claude-code", "agents", ".md"),
                ("codex", "project-roles/agents", ".toml"),
            ):
                with self.subTest(host=host):
                    output = Path(tmp) / host
                    kit.build(host, output, common.ROOT)
                    dispatch = output / "skills/cursor-toolkit-thermos/SKILL.md"
                    for skill in ("thermo-nuclear-review", "thermo-nuclear-code-quality-review"):
                        alias = f"cursor-toolkit-{skill}"
                        link = f"../{alias}/SKILL.md"
                        self.assertIn(link, dispatch.read_text())
                        self.assertNotIn(f"../{skill}/SKILL.md", dispatch.read_text())
                        rubric = dispatch.parent / link
                        self.assertIn(f"name: {alias}\n", rubric.read_text())
                        role = (output / directory / f"{alias}-subagent{suffix}").read_text()
                        prompt = tomllib.loads(role)["developer_instructions"] if suffix == ".toml" else role
                        self.assertIn(f"`{alias}`", prompt)
                        self.assertNotIn(f"`{skill}`", prompt)
                        self.assertNotIn(f'type: "{skill}-subagent"', prompt)

    def test_unsupported_host_and_existing_output_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp)
            with self.assertRaisesRegex(common.IntegrationError, "unsupported host"):
                kit.plan("pi", common.ROOT)
            with self.assertRaisesRegex(common.IntegrationError, "new directory"):
                kit.build("claude-code", output, common.ROOT)
            self.assertEqual(list(output.iterdir()), [])

    @unittest.skipUnless(os.name == "posix", "exclusive role publication is a POSIX candidate")
    def test_explicit_activation_refuses_stale_plans_and_existing_role_directories(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp).resolve() / "project"
            project.mkdir()
            payload = {"reviewer.toml": b'name = "reviewer"\n'}
            plan = kit.role_plan(project, payload)
            self.assertFalse((project / ".codex").exists())
            with self.assertRaisesRegex(common.IntegrationError, "plan changed"):
                kit.apply_roles(project, payload, "old")
            self.assertFalse((project / ".codex").exists())
            result = kit.apply_roles(project, payload, plan["plan_id"])
            role = project / ".codex/agents/reviewer.toml"
            self.assertEqual(role.read_bytes(), payload[role.name])
            self.assertEqual(result["status"], "applied")
            self.assertEqual(kit.role_plan(project, payload)["status"], "already_present")
            (role.parent / "other.toml").write_text("user owned")
            with self.assertRaisesRegex(common.IntegrationError, "existing project roles"):
                kit.role_plan(project, payload)
            self.assertEqual((role.parent / "other.toml").read_text(), "user owned")

    @unittest.skipUnless(os.name == "posix", "requires directory symlinks")
    def test_role_plan_refuses_symlinked_project_configuration(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            project, outside = base / "project", base / "outside"
            project.mkdir()
            outside.mkdir()
            (project / ".codex").symlink_to(outside, target_is_directory=True)
            with self.assertRaisesRegex(common.IntegrationError, "must not be a symlink"):
                kit.role_plan(project, {"reviewer.toml": b"role"})
            self.assertEqual(list(outside.iterdir()), [])

    def test_source_drift_cleans_only_the_owned_new_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "kit"
            with patch.object(kit, "_plan", side_effect=[{"fingerprint": "old"}, {"fingerprint": "new"}]):
                with self.assertRaisesRegex(common.IntegrationError, "changed"):
                    kit.build("claude-code", output, common.ROOT)
            self.assertFalse(output.exists())
