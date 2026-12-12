"""Exercise portable outputs and source identity for the Cursor toolkit."""

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import tomllib
import unittest
from unittest.mock import patch

from scripts import integration_common as common
from scripts import integration_cursor_toolkit as adapter


class CursorToolkitTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "Node is required for the review renderer")
    def test_review_canvas_hidden_imports_keep_line_numbers(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "bundle"
            adapter.build("zcode", "project", output, common.ROOT)
            renderer = output / ".agents/skills/pr-review-canvas/renderer.js"
            js = r"""
const fs = require('fs'), vm = require('vm');
const context = {document: {addEventListener() {}}};
vm.createContext(context);
vm.runInContext(fs.readFileSync(process.argv[1], 'utf8'), context);
const target = {innerHTML: ''};
context.renderDiff(target, '@@ -1,3 +1,3 @@\n import x from "x"\n-old()\n+new()\n tail');
if (!target.innerHTML.includes('<td class="diff-ln">2</td><td class="diff-ln"></td><td class="diff-code">old()') ||
    !target.innerHTML.includes('<td class="diff-ln"></td><td class="diff-ln">2</td><td class="diff-code">new()') ||
    target.innerHTML.includes('import x')) throw Error(target.innerHTML);
context.renderDiff(target, '@@ -8,2 +8,2 @@\n-import old from "x"\n+import replacement from "y"\n-call()\n+run()');
if (!target.innerHTML.includes('<td class="diff-ln">9</td><td class="diff-ln"></td><td class="diff-code">call()') ||
    !target.innerHTML.includes('<td class="diff-ln"></td><td class="diff-ln">9</td><td class="diff-code">run()')) throw Error(target.innerHTML);
"""
            subprocess.run(["node", "-e", js, str(renderer)], check=True, capture_output=True, text=True, encoding="utf-8")

    @unittest.skipUnless(shutil.which("jq"), "jq is required to check the paginated review command")
    def test_review_canvas_combines_paginated_file_patches(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "bundle"
            adapter.build("codex", "project", output, common.ROOT)
            text = (output / ".agents/skills/pr-review-canvas/SKILL.md").read_text(encoding="utf-8")
            match = re.search(r"gh api repos/\{owner\}/\{repo\}/pulls/\{number\}/files ([^\n]+)\\\n  \| jq '([^']+)'", text)
            self.assertIsNotNone(match)
            self.assertIn("--paginate --slurp", match.group(1))
            pages = [[{"filename": "src/foo-bar.ts", "patch": "-a\n+b"}],
                     [{"filename": "src/foo_bar.ts", "patch": "-c\n+d"}]]
            result = subprocess.run(["jq", "-c", match.group(2)], input=json.dumps(pages),
                                    check=True, capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(json.loads(result.stdout), {"src/foo-bar.ts": "-a\n+b", "src/foo_bar.ts": "-c\n+d"})
            self.assertIn('data-diff="path/to/file.ts"', text)
            self.assertIn('HTML-escaping attribute values', text)

    @unittest.skipIf(os.name == "nt", "POSIX executable fixture")
    @unittest.skipUnless(shutil.which("bash") and shutil.which("jq"), "bash and jq are required")
    def test_review_canvas_reports_failed_github_fetch(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            output = root / "bundle"
            adapter.build("codex", "project", output, common.ROOT)
            text = (output / ".agents/skills/pr-review-canvas/SKILL.md").read_text(encoding="utf-8")
            command = re.search(r"```bash\n(set -o pipefail\ngh api[^`]+)\n```", text)
            self.assertIsNotNone(command)
            gh = root / "gh"
            gh.write_text("#!/bin/sh\nexit 7\n", encoding="utf-8")
            gh.chmod(0o755)
            script = command.group(1).replace("/tmp/pr-patches-{number}.json", str(root / "patches.json"))
            env = dict(os.environ, PATH=str(root) + os.pathsep + os.environ.get("PATH", ""))
            result = subprocess.run(["bash", "-c", script], env=env, capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(result.returncode, 7)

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
