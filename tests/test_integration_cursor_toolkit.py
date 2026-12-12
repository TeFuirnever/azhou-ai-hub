"""Exercise portable outputs and source identity for the Cursor toolkit."""

import json
from pathlib import Path
import shutil
import tempfile
import tomllib
import unittest
from unittest.mock import patch

from scripts import integration_common as common
from scripts import integration_cursor_toolkit as adapter


class CursorToolkitTests(unittest.TestCase):
    def test_build_all_hosts(self):
        with tempfile.TemporaryDirectory() as temp:
            for host, (manifest, project_skills, project_agents) in adapter.HOSTS.items():
                for layout in (("project",) if host == "codex" else ("project", "native")):
                    with self.subTest(host=host, layout=layout):
                        output = Path(temp) / f"{host}-{layout}"
                        result = adapter.build(host, layout, output, common.ROOT)
                        self.assertEqual(result["fingerprint"], adapter.plan(host, layout, common.ROOT)["fingerprint"])
                        skill_dir = output / (project_skills if layout == "project" else "skills")
                        agent_dir = output / (project_agents if layout == "project" else "agents")
                        self.assertEqual({p.name for p in skill_dir.iterdir()},
                                         {name for names in adapter.SELECTION.values() for name in names})
                        self.assertTrue((skill_dir / "pr-review-canvas" / "renderer.js").is_file())
                        self.assertEqual(len(list(agent_dir.iterdir())), 2)
                        thermos = (skill_dir / "thermos" / "SKILL.md").read_text(encoding="utf-8")
                        self.assertIn("native subagent dispatcher", thermos)
                        self.assertIn("distinguish observed evidence from unverified hypotheses", thermos)
                        self.assertIn("do not assert behavioral equivalence", thermos)
                        self.assertIn("do not write files, notes, or memories", thermos)
                        if host == "claude-code" and layout == "native":
                            for name in ("thermo-nuclear-review-subagent", "thermo-nuclear-code-quality-review-subagent"):
                                self.assertIn(f"`cursor-toolkit:{name}`", thermos)
                        if host == "codex":
                            for role in agent_dir.iterdir():
                                self.assertEqual(tomllib.loads(role.read_text(encoding="utf-8"))["name"], role.stem)
                        else:
                            for role in agent_dir.iterdir():
                                text = role.read_text(encoding="utf-8")
                                self.assertIn(f"name: {role.stem}\n", text)
                                if host == "zcode":
                                    self.assertIn("tools: [Read, Grep, Glob, Bash]", text)
                                elif host == "claude-code":
                                    self.assertIn("tools: Read, Grep, Glob, Bash", text)
                                else:
                                    self.assertIn("subagent: true", text)
                                    self.assertIn("commandExecutionPolicy: sandbox", text)
                        if layout == "native":
                            self.assertEqual(json.loads((output / manifest).read_text(encoding="utf-8"))["name"],
                                             adapter.COMPONENT)
                        with self.assertRaisesRegex(common.IntegrationError, "new directory"):
                            adapter.build(host, layout, output, common.ROOT)

    def test_source_mismatch_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            package = root / "packages" / adapter.COMPONENT
            package.mkdir(parents=True)
            original = common.package_root(adapter.COMPONENT)
            shutil.copytree(original / "upstream", package / "upstream")
            shutil.copyfile(original / "hub-package.json", package / "hub-package.json")
            shutil.copyfile(original / "README.md", package / "README.md")
            (package / "upstream" / "cli-for-agent" / "README.md").write_text("modified", encoding="utf-8")
            with self.assertRaisesRegex(common.IntegrationError, "upstream tree changed"):
                adapter.plan("codex", "project", root)

    def test_changed_inputs_remove_partial_output(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "bundle"
            with patch.object(adapter, "plan", side_effect=[{"fingerprint": "before"}, {"fingerprint": "after"}]):
                with self.assertRaisesRegex(common.IntegrationError, "inputs changed"):
                    adapter.build("codex", "project", output, common.ROOT)
            self.assertFalse(output.exists())

    def test_readme_is_fingerprinted(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            package = root / "packages" / adapter.COMPONENT
            package.parent.mkdir()
            shutil.copytree(common.package_root(adapter.COMPONENT), package)
            before = adapter.plan("claude-code", "native", root)["fingerprint"]
            (package / "README.md").write_text("changed", encoding="utf-8")
            self.assertNotEqual(before, adapter.plan("claude-code", "native", root)["fingerprint"])

    def test_all_upstream_tree_identities_are_required(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            package = root / "packages" / adapter.COMPONENT
            package.parent.mkdir()
            shutil.copytree(common.package_root(adapter.COMPONENT), package)
            path = package / "hub-package.json"
            metadata = json.loads(path.read_text(encoding="utf-8"))
            del metadata["upstream_trees"]["thermos"]
            path.write_text(json.dumps(metadata), encoding="utf-8")
            with self.assertRaisesRegex(common.IntegrationError, "all three upstream tree identities"):
                adapter.plan("codex", "project", root)


if __name__ == "__main__":
    unittest.main()
