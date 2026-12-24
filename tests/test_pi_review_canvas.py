"""Offline fixtures for the shared Review Canvas renderer."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from scripts.integration_common import ROOT
from scripts.integration_engineering_kit import build

FILES = [[{"filename": "src/foo-bar.ts", "patch": "@@ -1 +1 @@\n-old\n+</script> & new"}],
         [{"filename": "src/foo_bar.ts", "patch": "@@ -1 +1 @@\n-old\n+second page"},
          {"filename": "image.png", "patch": None}]]
COMMENTS = [[{"id": 1, "body": "<review> first page"}],
            [{"id": 2, "body": "second comment"}]]


class CanvasFixtureTest(unittest.TestCase):
    def run_tool(self, directory, files=FILES, comments=COMMENTS, *, host="pi"):
        fixture = {"title": "Snapshot & review", "changed_files": 3, "review_comments": 2,
                   "files": files, "comments": comments}
        output = directory / "review.html"
        kit = directory / "kit"
        build(host, kit, ROOT)
        if host == "zcode":
            kit /= "super-engineering-kit"
        cli = kit / "skills/pr-review-canvas/render_pi_review_canvas.py"
        result = subprocess.run([sys.executable, str(cli), str(output)],
                                input=json.dumps(fixture), capture_output=True, encoding="utf-8", timeout=15)
        return output, result

    def test_all_pages_exact_filenames_and_inert_text(self):
        for host in ("pi", "zcode"):
            with self.subTest(host=host), tempfile.TemporaryDirectory() as work:
                output, result = self.run_tool(Path(work), host=host)
                self.assertEqual(result.returncode, 0, result.stderr)
                rendered = output.read_text(encoding="utf-8")
                self.assertIn('data-diff="src/foo-bar.ts"', rendered)
                self.assertIn('data-diff="src/foo_bar.ts"', rendered)
                self.assertIn(r"\u003c/script\u003e \u0026 new", rendered)
                self.assertIn("&lt;review&gt; first page", rendered)
                self.assertIn("second comment", rendered)
                self.assertIn("Patch not supplied", rendered)
                self.assertNotIn("fonts.googleapis", rendered)

    def test_short_or_duplicate_page_sets_fail_without_artifact(self):
        for host in ("pi", "zcode"):
            for files, comments in ((FILES[:1], COMMENTS), (FILES, COMMENTS[:1]),
                                    ([FILES[0], [FILES[0][0], FILES[1][1]]], COMMENTS),
                                    (FILES, [COMMENTS[0], COMMENTS[0]])):
                with self.subTest(host=host, files=files, comments=comments), tempfile.TemporaryDirectory() as work:
                    output, result = self.run_tool(Path(work), files, comments, host=host)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse(output.exists())
                    self.assertIn("snapshot", result.stderr)

    @unittest.skipUnless(os.environ.get("AZHOU_TEST_CHROME"), "requires an explicit Chrome binary")
    def test_headless_offline_file_renders_both_diffs_and_comments(self):
        for host in ("pi", "zcode"):
            with self.subTest(host=host), tempfile.TemporaryDirectory() as work:
                work = Path(work)
                output, result = self.run_tool(work, host=host)
                self.assertEqual(result.returncode, 0, result.stderr)
                browser = subprocess.run([
                    os.environ["AZHOU_TEST_CHROME"], "--headless", "--disable-gpu",
                    "--disable-background-networking", "--no-first-run", "--dump-dom",
                    f"--user-data-dir={work / 'chrome'}", output.as_uri(),
                ], capture_output=True, encoding="utf-8", timeout=30, check=True)
                self.assertIn('class="diff-code">&lt;/script&gt; &amp; new</td>', browser.stdout)
                self.assertIn('class="diff-code">second page</td>', browser.stdout)
                self.assertIn("&lt;review&gt; first page", browser.stdout)
                self.assertNotIn("<review>", browser.stdout)
