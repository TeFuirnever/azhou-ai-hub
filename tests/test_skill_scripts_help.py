"""Verify that Hub-maintained skill scripts support --help safely without side effects."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from scripts.check_repository import VENDORED_SKILL_PACKAGES, VENDORED_SKILL_SUBTREES

ROOT = Path(__file__).resolve().parents[1]
VENDORED_BYTE_PINNED_SKIP = frozenset(
    {
        "skills/super-brainstorming/scripts/start-server.sh",
        "skills/super-archify/scripts/delivery-update-child.mjs",
        "skills/super-archify/scripts/generate-brand-marks.mjs",
        "skills/super-archify/scripts/generate-validators.mjs",
    }
)
NON_CLI_HELPER_MODULES = frozenset(
    {
        "skills/super-archify/scripts/update-contract.mjs",
        "skills/super-brainstorming/scripts/helper.js",
        "skills/super-brainstorming/scripts/server.cjs",
    }
)


def _iter_hub_skill_scripts(suffixes: tuple[str, ...]) -> list[Path]:
    scripts: list[Path] = []
    for path in sorted((ROOT / "skills").glob("*/scripts/*")):
        if not path.is_file() or path.suffix.lower() not in suffixes:
            continue
        if path.name == "__init__.py" or "azhou_runtime_state" in path.name:
            continue
        rel = path.relative_to(ROOT).as_posix()
        if rel in VENDORED_BYTE_PINNED_SKIP or rel in NON_CLI_HELPER_MODULES:
            continue
        if rel.startswith(VENDORED_SKILL_PACKAGES) or rel.startswith(VENDORED_SKILL_SUBTREES):
            continue
        if path.suffix.lower() == ".py" and "__main__" not in path.read_text(encoding="utf-8"):
            continue
        scripts.append(path)
    return scripts


def _assert_help_clean(test_case: unittest.TestCase, runner: str, script: Path) -> None:
    rel = script.relative_to(ROOT).as_posix()
    with tempfile.TemporaryDirectory() as directory:
        temp_dir = Path(directory)
        result = subprocess.run(
            [runner, str(script), "--help"],
            cwd=temp_dir,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=5,
            check=False,
        )
        test_case.assertEqual(
            0,
            result.returncode,
            f"{rel} --help exited {result.returncode}: {result.stdout}{result.stderr}",
        )
        test_case.assertTrue(
            (result.stdout + result.stderr).strip(),
            f"{rel} --help produced no output",
        )
        test_case.assertEqual(
            [],
            list(temp_dir.iterdir()),
            f"{rel} --help created unexpected files in cwd",
        )


class SkillScriptsHelpTest(unittest.TestCase):
    def test_python_skill_scripts_support_help_without_side_effects(self) -> None:
        scripts = _iter_hub_skill_scripts((".py",))
        self.assertGreater(len(scripts), 0)
        for script in scripts:
            with self.subTest(script=script.relative_to(ROOT).as_posix()):
                _assert_help_clean(self, sys.executable, script)

    @unittest.skipUnless(shutil.which("node"), "node is not available")
    def test_node_skill_scripts_support_help_without_side_effects(self) -> None:
        scripts = _iter_hub_skill_scripts((".mjs", ".js"))
        self.assertGreater(len(scripts), 0)
        for script in scripts:
            with self.subTest(script=script.relative_to(ROOT).as_posix()):
                _assert_help_clean(self, "node", script)

    @unittest.skipIf(os.name == "nt", "POSIX shell scripts")
    @unittest.skipUnless(shutil.which("sh"), "sh is not available")
    def test_shell_skill_scripts_support_help_without_side_effects(self) -> None:
        scripts = _iter_hub_skill_scripts((".sh",))
        self.assertGreater(len(scripts), 0)
        for script in scripts:
            with self.subTest(script=script.relative_to(ROOT).as_posix()):
                _assert_help_clean(self, "sh", script)


if __name__ == "__main__":
    unittest.main()
