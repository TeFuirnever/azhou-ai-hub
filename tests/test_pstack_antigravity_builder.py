from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "packages/pstack-agent-harness"
BUILDER = PACKAGE / "tools/build-antigravity.mjs"


@unittest.skipUnless(shutil.which("node"), "Node is unavailable")
class PstackAntigravityBuilderTest(unittest.TestCase):
    def run_builder(self, destination):
        return subprocess.run(["node", str(BUILDER), str(destination)], capture_output=True, text=True, encoding="utf-8")

    def test_build_contains_host_adapter_agents_and_disabled_hook(self):
        with tempfile.TemporaryDirectory() as parent:
            output = Path(parent).resolve() / "plugin"
            result = self.run_builder(output)
            self.assertEqual(0, result.returncode, result.stderr)
            receipt = json.loads(result.stdout)
            self.assertEqual("prepared", receipt["status"])
            self.assertEqual(64, len(receipt["source_sha256"]))
            self.assertEqual("pstack-azhouzhou", json.loads((output / "plugin.json").read_text())["name"])
            self.assertFalse(json.loads((output / "hooks.json").read_text())["pstack-session-start"]["enabled"])
            self.assertIn("Antigravity adapter", (output / "skills/arena/SKILL.md").read_text())
            self.assertIn("current session", (output / "skills/setup-pstack/SKILL.md").read_text())
            for suffix in ("", "-flash", "-pro"):
                self.assertTrue((output / "agents" / f"poteto-agent{suffix}.md").is_file())
            self.assertTrue((output / "NOTICE-skills.md").is_file())

    def test_existing_destination_is_never_replaced(self):
        with tempfile.TemporaryDirectory() as parent:
            output = Path(parent).resolve() / "plugin"
            output.mkdir()
            sentinel = output / "user-file"
            sentinel.write_text("keep me")
            result = self.run_builder(output)
            self.assertNotEqual(0, result.returncode)
            self.assertEqual("keep me", sentinel.read_text())
            self.assertEqual([sentinel], list(output.iterdir()))


if __name__ == "__main__":
    unittest.main()
