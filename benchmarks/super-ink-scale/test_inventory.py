import importlib.util
from pathlib import Path
import unittest

path = Path(__file__).resolve().parents[2] / "skills/super-ink-scale/scripts/inventory.py"


class InventoryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("ink_inventory", path)
        cls.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.module)

    def test_scopes_nested_instructions_and_real_cursor_rules(self):
        for name in ("packages/tool/AGENTS.md", ".cursor/rules/on-save.mdc",
                     "skills/super-demo/references/guide.md", "docs/adr/42.md"):
            self.assertIsNotNone(self.module.role(name), name)

    def test_does_not_include_secrets_or_executables(self):
        for name in ("skills/a/.env", "skills/a/scripts/build.py", "docs/private.pem"):
            self.assertIsNone(self.module.role(name), name)

    def test_name_and_size_come_from_git_tree(self):
        raw = b"100644 blob abcd     108\tdocs/Architecture\tDraft.md\0"
        self.assertEqual(
            [{"path": "docs/Architecture\tDraft.md", "bytes": 108, "role": "review-candidate",
              "git_mode": "100644", "blob": "abcd"}],
            self.module.inventory(raw),
        )

    def test_symlink_is_held_not_followed(self):
        rows = self.module.inventory(b"120000 blob abcd 8\tAGENTS.md\0")
        self.assertEqual("hold-symlink", rows[0]["role"])
