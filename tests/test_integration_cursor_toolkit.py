"""Exercise portable outputs and source identity for the Cursor toolkit."""

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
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
context.renderDiff(target, '--- a/file\n+++ b/file\n@@ -1,2 +1,2 @@\n--- sql comment\n+++ sql addition\n-tail\n\\ No newline at end of file\n+head\n\\ No newline at end of file');
if (!target.innerHTML.includes('<td class="diff-ln">1</td><td class="diff-ln"></td><td class="diff-code">-- sql comment') ||
    !target.innerHTML.includes('<td class="diff-ln"></td><td class="diff-ln">1</td><td class="diff-code">++ sql addition') ||
    !target.innerHTML.includes('<td class="diff-ln">2</td><td class="diff-ln"></td><td class="diff-code">tail') ||
    !target.innerHTML.includes('<td class="diff-ln"></td><td class="diff-ln">2</td><td class="diff-code">head') ||
    target.innerHTML.includes('No newline at end of file')) throw Error(target.innerHTML);
context.renderDiff(target, '@@ -1 +1 @@\n-old\n+new\n');
if ((target.innerHTML.match(/<tr /g) || []).length !== 3) throw Error(target.innerHTML);
const arrayDiff = ['@@ -1 +1 @@', '-old', '+new', ''];
context.renderDiff(target, arrayDiff);
if ((target.innerHTML.match(/<tr /g) || []).length !== 3 || arrayDiff.length !== 4) throw Error(target.innerHTML);
context.renderDiff(target, ['@@ -1,2 +1,3 @@', ' line1', '+line2', '']);
if (!target.innerHTML.includes('<td class="diff-ln">2</td><td class="diff-ln">3</td><td class="diff-code"></td>')) throw Error(target.innerHTML);
context.renderDiff(target, ['@@ -1 +1 @@', '-old', '+new', '', '']);
if ((target.innerHTML.match(/<tr /g) || []).length !== 3) throw Error(target.innerHTML);
context.renderDiff(target, ['@@ -1 +1 @@', '-old', '+new', '', '@@ -5 +5 @@', '-before', '+after']);
if ((target.innerHTML.match(/<tr /g) || []).length !== 6 ||
    target.innerHTML.includes('<td class="diff-ln">2</td><td class="diff-ln">2</td>')) throw Error(target.innerHTML);
context.renderDiff(target, '@@ -1,2 +1,3 @@\n line1\n+line2\n\n');
if ((target.innerHTML.match(/<tr /g) || []).length !== 4 ||
    !target.innerHTML.includes('<td class="diff-ln">2</td><td class="diff-ln">3</td><td class="diff-code"></td>')) throw Error(target.innerHTML);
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

    def test_numerical_report_keeps_evidence_and_rejects_prose(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "bundle"
            adapter.build("zcode", "project", output, common.ROOT)
            command = [sys.executable, "-I", "-B", str(output / ".agents/skills/thermos/render_cases.py")]
            data = {"location": "billing.py:2", "source": "test.py:4", "cases": [[[3, 1], 0, 12]]}

            def run():
                return subprocess.run(command, input=json.dumps(data), capture_output=True, text=True, encoding="utf-8")

            result = run()
            self.assertEqual(result.returncode, 0, result.stderr)
            table = result.stdout
            self.assertIn("| `(3, 1)` | `0` | `12` |", table)
            for report in (table, table + "Always doubles", table.replace("`12`", "`13`")):
                payload = json.dumps({"report": report, "evidence": data})
                check = subprocess.run([*command, "--check"], input=payload, capture_output=True, encoding="utf-8")
                self.assertEqual(check.returncode == 0, report == table)
            data.update(location="app/[id]/price.ts:8", source="tests/(shop)/a`b.ts:12")
            result = run()
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("`app/[id]/price.ts:8` · `` tests/(shop)/a`b.ts:12 ``", result.stdout)
            payload = json.dumps({"report": result.stdout, "evidence": data})
            subprocess.run([*command, "--check"], input=payload, encoding="utf-8", check=True)
            for invalid in (":1", "a:0", "a:1x", "a\nb:3", "a\r:2", "a\x00:2", None):
                data["source"] = invalid
                self.assertNotEqual(run().returncode, 0, invalid)
            data["source"] = "test.py:4"
            for invalid in (True, "roughly double", float("inf")):
                data["cases"][0][2] = invalid
                result = run()
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, "")

    def test_renderer_pipes_use_utf8_under_legacy_windows_encoding(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "bundle"
            adapter.build("zcode", "project", output, common.ROOT)
            renderer = output / ".agents/skills/thermos/render_cases.py"
            bootstrap = (
                "import runpy, sys; sys.stdin.reconfigure(encoding='cp1252'); "
                "sys.stdout.reconfigure(encoding='cp1252'); sys.argv.pop(0); "
                "runpy.run_path(sys.argv[0], run_name='__main__')"
            )
            command = [sys.executable, "-I", "-B", "-c", bootstrap, str(renderer)]
            data = {"location": "账单.py:2", "source": "test.py:4", "cases": [[[3, 1], 0, 12]]}

            def invoke(payload, *flags):
                result = subprocess.run([*command, *flags], input=json.dumps(payload, ensure_ascii=False),
                                        capture_output=True, encoding="utf-8")
                self.assertEqual(result.returncode, 0, result.stderr)
                return result.stdout

            invoke({**data, "location": "billing.py:2"})
            report = invoke(data)
            self.assertIn("`Δ` `账单.py:2` · `test.py:4`", report)
            invoke({"report": report, "evidence": data}, "--check")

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
                        self.assertTrue((skill_dir / "thermos" / "render_cases.py").is_file())
                        self.assertIn("both reviewers and the final synthesis", thermos)
                        self.assertNotIn("Surface the unified verdict", thermos)
                        self.assertIn("Do not translate", thermos)
                        if host == "zcode":
                            self.assertIn("render_cases.py --check", thermos)
                            header = "| `args` | `baseline(*args)` | `changed(*args)` |"
                            self.assertIn(header, thermos)
                            command = [sys.executable, "-I", "-B", str(skill_dir / "thermos/render_cases.py")]
                            evidence = {"location": "a.py:1", "source": "b.py:2", "cases": [[[1], 2, 3]]}
                            report = subprocess.check_output(command, input=json.dumps(evidence), text=True, encoding="utf-8")
                            self.assertTrue(report.startswith("`Δ` "))
                            self.assertIn(header, report)
                            for value, expected in ((report, 0), (report.replace("args", "输入"), 1)):
                                result = subprocess.run(command + ["--check"], capture_output=True, text=True, encoding="utf-8",
                                                        input=json.dumps({"report": value, "evidence": evidence}))
                                self.assertEqual(result.returncode, expected)
                        if host == "claude-code":
                            self.assertNotIn("run_in_background: true", thermos)
                        for rubric in ("thermo-nuclear-review", "thermo-nuclear-code-quality-review"):
                            relative = f"../{rubric}/SKILL.md"
                            self.assertIn(relative, thermos)
                            self.assertTrue((skill_dir / "thermos" / relative).is_file())
                        self.assertIn("fresh independent verifier subagent", thermos)
                        self.assertIn("synthesis is unverified", thermos)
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
            shutil.copytree(common.package_root(adapter.COMPONENT), package)
            (package / "upstream" / "cli-for-agent" / "README.md").write_text("modified", encoding="utf-8")
            with self.assertRaisesRegex(common.IntegrationError, "upstream tree changed"):
                adapter.plan("codex", "project", root)

    def test_changed_inputs_remove_partial_output(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "bundle"
            with patch.object(adapter, "_plan", side_effect=[{"fingerprint": "before"}, {"fingerprint": "after"}]):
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
