from pathlib import Path
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import unittest

from scripts import engineering_kit_catalog as catalog
from scripts import integration_common as common
from scripts import integration_engineering_kit as kit


def file_identity(root):
    return {path.relative_to(root).as_posix(): (hashlib.sha256(path.read_bytes()).hexdigest(),
            bool(path.stat().st_mode & 0o111)) for path in root.rglob("*") if path.is_file()}


class ZCodeKitTest(unittest.TestCase):
    def test_marketplace_layout_and_repeat_build(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            output = root / "one"
            result = kit.build("zcode", output, common.ROOT)
            package = output / kit.COMPONENT
            plan = kit.plan("zcode", common.ROOT)
            self.assertEqual(result, {**plan, "output": str(output)})
            self.assertEqual(json.loads((package / "components.json").read_bytes()), plan)
            self.assertEqual(plan["activation"], {"hooks": False, "mcp": False, "project_roles": "unsupported"})
            market = json.loads((output / "marketplace.json").read_bytes())
            self.assertEqual(len(market["plugins"]), 1)
            self.assertEqual(market["plugins"][0]["source"], "./" + kit.COMPONENT)
            self.assertEqual(json.loads((package / ".zcode-plugin/plugin.json").read_bytes())["skills"], "./skills/")
            names = {row["native_name"] for row in plan["catalog"]["skills"] if row["gate"] == "packaged"}
            self.assertEqual(names, catalog.ZCODE_PSTACK | {"pr-review-canvas"})
            self.assertEqual(len(names), 32)
            canvas = package / "skills/pr-review-canvas"
            self.assertIn("# PR Review Canvas for ZCode", (canvas / "SKILL.md").read_text())
            self.assertEqual((canvas / "render_pi_review_canvas.py").read_bytes(),
                             (common.ROOT / "packages/cursor-toolkit/render_pi_review_canvas.py").read_bytes())
            self.assertEqual({x.parent.name for x in package.glob("skills/*/SKILL.md")}, names)
            self.assertFalse({p.name.lower() for p in package.rglob("*")} &
                             {"agents", "hooks", "hooks.json", "mcp.json", ".mcp.json",
                              "mcp_config.json", "project-roles", "commands"})
            second = root / "two"
            kit.build("zcode", second, common.ROOT)
            self.assertEqual(file_identity(output), file_identity(second))

    @unittest.skipUnless(os.environ.get("AZHOU_TEST_ZCODE_CJS") and shutil.which("node"),
                         "requires explicitly supplied native ZCode CLI bundle")
    def test_native_lifecycle_in_disposable_home(self):
        binary = Path(os.environ["AZHOU_TEST_ZCODE_CJS"]).resolve(strict=True)
        with tempfile.TemporaryDirectory(prefix="azhou-kit-zcode-") as tmp:
            base = Path(tmp).resolve()
            home, output = base / "home", base / "kit"
            home.mkdir()
            kit.build("zcode", output, common.ROOT)
            package = output / kit.COMPONENT
            env = {"HOME": str(home), "PATH": os.environ.get("PATH", ""),
                   "TMPDIR": str(base), "TERM": "dumb",
                   **{f"XDG_{name.upper()}_HOME": str(base / name)
                      for name in ("config", "cache", "data")}}
            def zcode(*args):
                return json.loads(subprocess.check_output(
                    ["node", str(binary), *args, "--json"], cwd=base,
                    env=env, text=True, encoding="utf-8", timeout=60))
            def names():
                return {row["qualifiedName"] for row in zcode("skills", "list", "--cwd", str(base))["skills"]
                        if row.get("pluginName") == kit.COMPONENT}
            expected = {kit.COMPONENT + ":" + name for name in catalog.ZCODE_PSTACK | {"pr-review-canvas"}}
            self.assertEqual(names(), set())
            checked = zcode("plugins", "validate", str(package))
            self.assertTrue(checked["ok"])
            self.assertEqual(checked["diagnostics"], [])
            marketplace = zcode("plugins", "marketplace", "add", str(output))
            self.assertEqual(marketplace["pluginCount"], 1)
            plugin_id = kit.COMPONENT + "@" + marketplace["id"]
            installed = zcode("plugins", "install", plugin_id)
            self.assertTrue(installed["ok"])
            self.assertEqual(len(installed["installed"]), 1)
            record = installed["installed"][0]
            self.assertEqual(record["scope"], "user")
            cache = Path(record["installPath"])
            self.assertTrue(cache.is_relative_to(home))
            self.assertEqual(file_identity(cache), file_identity(package))
            self.assertEqual(names(), expected)
            zcode("plugins", "install", plugin_id)
            self.assertEqual(names(), expected)
            disabled = zcode("plugins", "disable", plugin_id)["plugin"]
            self.assertEqual(disabled["commandRootCount"], 0)
            self.assertEqual(disabled["mcpServerNames"], [])
            self.assertEqual(disabled["hookDetails"], [])
            self.assertEqual(names(), set())
            zcode("plugins", "enable", plugin_id)
            self.assertEqual(names(), expected)
            self.assertTrue(zcode("plugins", "uninstall", plugin_id, "--force")["removed"])
            self.assertEqual(names(), set())
            self.assertTrue(zcode("plugins", "marketplace", "remove", marketplace["id"])["removed"])
