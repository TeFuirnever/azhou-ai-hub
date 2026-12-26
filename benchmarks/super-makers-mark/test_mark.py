import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import unittest
import xml.etree.ElementTree as ET

SCRIPT = Path(__file__).resolve().parents[2] / "skills/super-makers-mark/scripts/mark.py"
spec = importlib.util.spec_from_file_location("mark", SCRIPT)
mark = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mark)


class MakerMarkTests(unittest.TestCase):
    def test_current_host_is_not_an_origin(self):
        env = dict(os.environ, CODEX_HOME="/unused", HOST="claude-code", ACTIVE_HOST="chatgpt-desktop")
        out = subprocess.check_output([sys.executable, SCRIPT, "preview", "--hub-participated"], env=env)
        self.assertEqual(out, b"Azhou AI Hub\n")

    def test_declared_pi_not_current_claude(self):
        self.assertEqual(mark.footer(True, "pi").decode(), "Azhou AI Hub · AI assistance: Pi")
        self.assertEqual(mark.footer(False, "codex-cli"), b"AI assistance: Codex CLI")

    def test_new_pr_body_from_dot_uses_actual_origin_not_review_tool(self):
        draft = b"## Outcome\n\nFix evidence boundary.\n\nAuthor: maintainer.\n"
        env = dict(os.environ, ACTIVE_HOST="codex-cli", GITHUB_REVIEWER="GitHub Codex")
        args = [sys.executable, SCRIPT, "add", "--reviewed-markdown",
                "--hub-participated", "--declared-origin", "chatgpt-dot"]
        expected = draft + mark.block("Azhou AI Hub · AI assistance: ChatGPT Dot".encode(), b"\n")
        body = subprocess.check_output(args, input=draft, env=env)
        self.assertEqual(body, expected)
        self.assertEqual(subprocess.check_output(args, input=body, env=env), body)
        self.assertEqual(subprocess.check_output(
            [sys.executable, SCRIPT, "remove", "--reviewed-markdown"], input=body), draft)

    def test_review_tool_cannot_be_declared_as_creation_origin(self):
        p = subprocess.run([sys.executable, SCRIPT, "add", "--reviewed-markdown",
                            "--hub-participated", "--declared-origin", "github-codex"],
                           input=b"## Outcome", capture_output=True)
        self.assertNotEqual(p.returncode, 0)
        self.assertEqual(p.stdout, b"")

    def test_new_pr_unknown_creation_origin_has_no_inferred_host(self):
        env = dict(os.environ, ACTIVE_HOST="chatgpt-dot", GITHUB_REVIEWER="GitHub Codex")
        body = subprocess.check_output([sys.executable, SCRIPT, "add", "--reviewed-markdown",
                                        "--hub-participated"], input=b"## Outcome", env=env)
        self.assertEqual(body, b"## Outcome" + mark.block(b"Azhou AI Hub", b"\n"))

    def test_no_evidence_no_mark(self):
        self.assertEqual(mark.footer(), b"")
        self.assertEqual(mark.transform(b"# Draft", "add"), b"# Draft")

    def test_roundtrip_and_repeat_preserve_manual_credit(self):
        for source in (b"# PR\n\nCredit: author.\n\n", b"# Offline\r\nAuthor: human\r\n", b"Draft"):
            line = mark.footer(True, "pi")
            result = mark.transform(source, "add", line)
            self.assertEqual(result.count(mark.OPEN), 1)
            self.assertEqual(mark.transform(result, "add", line), result)
            self.assertEqual(mark.transform(result, "remove"), source)

    def test_tampered_duplicate_or_changed_provenance_is_not_rewritten(self):
        original = mark.transform(b"# Draft\n", "add", mark.footer(True, "pi"))
        for artifact in (original + mark.OPEN, original.replace(b"Pi", b"New Model"), original + b"Human edits\n"):
            with self.assertRaises(ValueError):
                mark.transform(artifact, "remove")
        with self.assertRaises(ValueError):
            mark.transform(original, "add", mark.footer(True, "chatgpt-desktop"))

    def test_svg_uses_the_same_label_and_no_external_resources(self):
        for hub in (False, True):
            for origin in (None, *mark.HOSTS):
                line = mark.footer(hub, origin)
                for theme in mark.PALETTE:
                    image = mark.svg_badge(line, theme)
                    if not line:
                        self.assertEqual(image, b"")
                        continue
                    root = ET.fromstring(image)
                    ns = "{http://www.w3.org/2000/svg}"
                    self.assertEqual(root.find(f"{ns}title").text.encode(), line)
                    self.assertEqual("".join(root.find(f"{ns}text").itertext()).encode(), line)
                    self.assertFalse(any("href" in attr or attr.startswith("on") for e in root.iter() for attr in e.attrib))
                    self.assertEqual(root.attrib["role"], "img")

    def test_svg_is_preview_only(self):
        p = subprocess.run([sys.executable, SCRIPT, "add", "--format", "svg", "--reviewed-markdown", "--hub-participated"],
                           input=b"# Draft", capture_output=True)
        self.assertNotEqual(p.returncode, 0)
        self.assertEqual(p.stdout, b"")

    def test_unreviewed_file_no_stdout(self):
        p = subprocess.run([sys.executable, SCRIPT, "add", "--hub-participated"],
                           input=b'{"data": 1}', capture_output=True)
        self.assertNotEqual(p.returncode, 0)
        self.assertEqual(p.stdout, b"")


if __name__ == "__main__":
    unittest.main()
