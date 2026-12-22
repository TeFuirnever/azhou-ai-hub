from pathlib import Path
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from scripts import engineering_kit_catalog as catalog
from scripts import integration_common as common
from scripts import integration_engineering_kit as kit


def file_identity(root):
    return {
        path.relative_to(root).as_posix(): (hashlib.sha256(path.read_bytes()).hexdigest(),
                                           bool(path.stat().st_mode & 0o111))
        for path in root.rglob("*") if path.is_file()
    }


@unittest.skipUnless(shutil.which("node"), "requires Node for the upstream Antigravity builder")
class AntigravityKitTest(unittest.TestCase):
    def test_catalog_layout_and_repeated_build(self):
        with tempfile.TemporaryDirectory() as tmp:
            first, second = Path(tmp) / "first", Path(tmp) / "second"
            plan = kit.plan("antigravity", common.ROOT)
            rows = plan["catalog"]["skills"]
            packaged = {row["native_name"] for row in rows if row["gate"] == "packaged"}
            self.assertEqual(len(rows), 80)
            self.assertEqual(len(packaged), 52)
            self.assertEqual(sum(row["gate"] == "adapter-required" for row in rows), 18)
            self.assertEqual(sum(row["gate"] == "independent-dispatch-required" for row in rows), 10)
            self.assertEqual(plan["activation"], {"hooks": False, "mcp": False, "project_roles": "unsupported"})
            self.assertEqual(kit.build("antigravity", first, common.ROOT), {**plan, "output": str(first)})
            kit.build("antigravity", second, common.ROOT)
            self.assertEqual(file_identity(first), file_identity(second))
            self.assertEqual(json.loads((first / "components.json").read_bytes()), plan)
            self.assertEqual({path.parent.name for path in first.glob("skills/*/SKILL.md")}, packaged)
            self.assertEqual(kit.plan("antigravity", common.ROOT), plan)
            self.assertEqual(
                json.loads((first / "plugin.json").read_bytes())["$schema"],
                "https://antigravity.google/schemas/v1/plugin.json",
            )
            self.assertFalse({p.name.lower() for p in first.rglob("*")} &
                             {"agents", "hooks", "hooks.json", "mcp.json", ".mcp.json",
                              "mcp_config.json", "project-roles"})
            for name in ("thermo-nuclear-review", "thermo-nuclear-code-quality-review"):
                alias = "cursor-toolkit-" + name
                source = common.package_root("cursor-toolkit", hub_root=common.ROOT) / "upstream/thermos/skills" / name / "SKILL.md"
                expected = source.read_bytes().replace(f"name: {name}".encode(), f"name: {alias}".encode(), 1)
                self.assertEqual((first / "skills" / alias / "SKILL.md").read_bytes(), expected)
            self.assertFalse({"thermos", "cursor-toolkit-thermos", "check-agent-compatibility",
                              "setup-pstack", "maintain-verification-skill"} & packaged)
            verifier = (first / "skills/create-verification-skill/SKILL.md").read_text()
            self.assertEqual(verifier.count(".agents/skills/verify-<app>/"), 3)
            self.assertNotIn(".cursor/skills", verifier)
            self.assertNotIn("/maintain-verification-skill", verifier)
            self.assertIn("Existing or symlinked destinations", verifier)
            canvas = (first / "skills/pr-review-canvas/SKILL.md").read_text()
            self.assertIn("# PR Review Canvas for Antigravity", canvas)
            self.assertIn("does not fetch a PR", canvas)
            self.assertTrue((first / "skills/pr-review-canvas/render_pi_review_canvas.py").is_file())
            for row in rows:
                if row["id"].startswith("pstack/") and row["gate"] == "packaged":
                    skill = first / "skills" / row["native_name"] / "SKILL.md"
                    self.assertIn("../../docs/harness/antigravity.md", skill.read_text())
            self.assertTrue((first / "docs/harness/antigravity.md").is_file())

    def test_changed_builder_input_rejects_and_cleans_candidate_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "kit"
            sentinel = output.parent / "unrelated"
            sentinel.write_text("unchanged")
            real = kit.antigravity.plan
            seen = 0
            def drift(root):
                nonlocal seen
                seen += 1
                result = real(root)
                if seen > 1:
                    result["adapter_inputs"]["tools/build-antigravity.mjs"]["sha256"] = "0" * 64
                return result
            with patch.object(kit.antigravity, "plan", drift):
                with self.assertRaisesRegex(common.IntegrationError, "inputs changed while building"):
                    kit.build("antigravity", output, common.ROOT)
            self.assertFalse(output.exists())
            self.assertEqual(sentinel.read_text(), "unchanged")
            with self.assertRaisesRegex(common.IntegrationError, "new directory"):
                kit.build("antigravity", output.parent, common.ROOT)
            self.assertEqual(sentinel.read_text(), "unchanged")

    def test_dependency_and_runtime_registration_fail_closed(self):
        source = (kit._pstack(common.ROOT, "skills-root") / "skills")
        entries = catalog.inventory([p.name for p in source.iterdir()], kit.toolkit.SELECTION,
                                    kit.compatibility.SKILL)
        projected = catalog.antigravity_projections(entries)
        subset = tuple(p for p in projected if p.id.name != "benchmark-checklist")
        result = catalog.resolve(entries, subset)
        explanation = next(row for row in result if row.entry.id.name == "principle-explain-the-number")
        self.assertEqual(explanation.gate, catalog.Gate.DEPENDENCY_REQUIRED)
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "skill"
            src.mkdir()
            (src / "SKILL.md").write_text("---\\nname: skill\\n---\\n")
            (src / "hooks.json").write_text("{}")
            dst = Path(tmp) / "output"
            with self.assertRaisesRegex(common.IntegrationError, "unexpected runtime registration"):
                kit._copy_skill(src, dst)
            self.assertFalse(dst.exists())

    @unittest.skipUnless(os.environ.get("AZHOU_TEST_AGY"), "requires explicitly provided agy CLI")
    def test_native_install_listing_and_removal_in_disposable_profile(self):
        binary = Path(os.environ["AZHOU_TEST_AGY"]).resolve(strict=True)
        with tempfile.TemporaryDirectory(prefix="azhou-kit-agy-") as tmp:
            base = Path(tmp).resolve()
            home, output = base / "home", base / "kit"
            home.mkdir()
            before = kit.build("antigravity", output, common.ROOT)
            names = {row["native_name"] for row in before["catalog"]["skills"] if row["gate"] == "packaged"}
            env = {"HOME": str(home), "PATH": os.environ.get("PATH", ""),
                   "TMPDIR": str(base), "TERM": "dumb",
                   **{f"XDG_{name.upper()}_HOME": str(base / name)
                      for name in ("config", "cache", "data")}}
            def agy(*args):
                return subprocess.check_output([str(binary), "plugin", *args], cwd=base,
                                               env=env, text=True, encoding="utf-8", timeout=60)
            self.assertEqual(json.loads(agy("list", "--json")), [])
            validation = json.loads(agy("validate", str(output), "--strict", "--json"))
            self.assertEqual(validation["components"], {"agents": 0, "hooks": 0, "mcpServers": 0,
                                                       "rules": 0, "sidecars": 0, "skills": 52, "themes": 0})
            self.assertFalse([row for row in validation["findings"] if row["severity"] != "note"])
            agy("install", str(output))
            registered = json.loads(agy("list", "--json"))
            self.assertEqual(len(registered), 1)
            plugin = registered[0]
            self.assertEqual(plugin["name"], kit.COMPONENT)
            self.assertEqual(set(plugin["skills"]), names)
            installed = Path(plugin["path"])
            self.assertTrue(installed.is_relative_to(home))
            self.assertEqual(file_identity(installed), file_identity(output))
            agy("install", str(output))
            self.assertEqual(json.loads(agy("list", "--json")), registered)
            agy("uninstall", kit.COMPONENT)
            self.assertEqual(json.loads(agy("list", "--json")), [])
            self.assertFalse(installed.exists())
