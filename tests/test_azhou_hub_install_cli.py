from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from native_codex_fixture import install_fake_codex


ROOT = Path(__file__).resolve().parents[1]
BOOK_SOURCES = ROOT / "packages" / "agent-rules-books" / "skills"


class ComponentInstallCliTest(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.project = Path(temporary.name).resolve() / "project with spaces"
        self.project.mkdir()
        self.target = self.project / ".agents" / "skills"
        self.home = self.project / ".azhou" / "hub" / "targets" / "pstack"
        self.binary = install_fake_codex(self.project.parent / "codex")
        self.books = (
            ROOT / "skills/super-ask-azhou/references/book-skills.txt"
        ).read_text(encoding="utf-8").splitlines()

    def cli(self, *args: str, answer: str = "y", expected: int = 0) -> str:
        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts/azhou_hub.py"), "install", *args],
            cwd=self.project, input=answer + "\n", capture_output=True, text=True,
            encoding="utf-8", timeout=60,
        )
        self.assertEqual(expected, result.returncode, result.stdout + result.stderr)
        return result.stdout + result.stderr

    def test_preview_and_decline_leave_project_empty(self) -> None:
        args = ("--all", "--codex-bin", str(self.binary))
        self.assertIn("No files changed.", self.cli(*args, "--dry-run"))
        self.assertIn("Installation canceled.", self.cli(*args, answer="", expected=1))
        self.assertEqual([], list(self.project.iterdir()))

    def test_book_selection_installs_only_book_packages(self) -> None:
        report = self.cli("--component", "agent-rules-books")
        self.assertIn("Open a new Codex chat", report)
        self.assertEqual(set(self.books), {path.name for path in self.target.iterdir() if path.name != ".azhou"})
        for name in self.books:
            source = BOOK_SOURCES / name
            for path in source.iterdir():
                self.assertEqual(path.read_bytes(), (self.target / name / path.name).read_bytes())
        self.assertFalse(self.home.exists())

    def test_current_skills_finish_without_confirmation(self) -> None:
        args = ("--component", "agent-rules-books")
        self.cli(*args)
        report = self.cli(*args, answer="")
        self.assertIn("The selected skills are already installed. No files changed.", report)
        self.assertNotIn("Apply this installation plan?", report)

    def test_all_installs_native_plugin_and_reuses_skill_copies(self) -> None:
        args = ("--all", "--codex-bin", str(self.binary))
        report = self.cli(*args)
        self.assertIn("CODEX_HOME=", report)
        self.assertTrue((self.target / "super-ask-azhou" / "SKILL.md").is_file())
        self.assertTrue((self.target / "refactoring" / "SKILL.md").is_file())
        self.assertIn("session hook: off", (self.home / "pstack-models.md").read_text(encoding="utf-8"))
        self.assertTrue((self.home / "plugins" / "cache").is_dir())
        repeat = self.cli(*args)
        self.assertIn("super-ask-azhou: current", repeat)
        self.assertIn("refactoring: current", repeat)

    def test_foreign_pstack_target_blocks_skill_install_too(self) -> None:
        self.home.mkdir(parents=True)
        foreign = self.home / "foreign-state"
        foreign.write_text("keep", encoding="utf-8")
        result = self.cli("--all", "--codex-bin", str(self.binary), expected=1)
        self.assertIn("unowned Codex target", result)
        self.assertFalse(self.target.exists())
        self.assertEqual("keep", foreign.read_text(encoding="utf-8"))

    def test_antigravity_installs_both_skill_catalogs_in_project(self) -> None:
        args = ("--host", "antigravity-desktop", "--component", "hub-skills", "agent-rules-books")
        self.assertIn("No files changed.", self.cli(*args, "--dry-run"))
        self.assertIn("Installation canceled.", self.cli(*args, answer="", expected=1))
        self.assertEqual([], list(self.project.iterdir()))

        report = self.cli(*args)
        self.assertIn("Open a new Antigravity Desktop conversation", report)
        skill_names = {
            path.name for path in (ROOT / "skills").iterdir()
            if path.is_dir() and (path / "SKILL.md").is_file()
        }
        self.assertEqual(skill_names | set(self.books), {path.name for path in self.target.iterdir() if path.name != ".azhou"})
        for name in skill_names | set(self.books):
            source = (BOOK_SOURCES if name in self.books else ROOT / "skills") / name / "SKILL.md"
            self.assertEqual(source.read_bytes(), (self.target / name / "SKILL.md").read_bytes())
        self.assertFalse(self.home.exists())
        self.assertFalse((self.project / ".agents" / "hooks.json").exists())
        self.assertIn("already installed", self.cli(*args, answer=""))

    def test_antigravity_rejects_codex_only_options_before_writing(self) -> None:
        cases = (
            ("--all",),
            ("--component", "pstack"),
            ("--component", "hub-skills", "pstack"),
            ("--component", "hub-skills", "--codex-bin", str(self.binary)),
            ("--component", "agent-rules-books", "--codex-home", str(self.home)),
        )
        for options in cases:
            with self.subTest(options=options):
                report = self.cli("--host", "antigravity-desktop", *options, expected=1)
                self.assertIn("Antigravity Desktop", report)
                self.assertIn("select only hub-skills and/or agent-rules-books", report)
                self.assertEqual([], list(self.project.iterdir()))

    def test_antigravity_conflict_preserves_existing_skill_and_blocks_other_copies(self) -> None:
        foreign = self.target / "super-ask-azhou"
        foreign.mkdir(parents=True)
        (foreign / "SKILL.md").write_text("foreign skill\n", encoding="utf-8")
        report = self.cli("--host", "antigravity-desktop", "--component", "hub-skills", expected=1)
        self.assertIn("conflict", report)
        self.assertEqual("foreign skill\n", (foreign / "SKILL.md").read_text(encoding="utf-8"))
        self.assertEqual({"super-ask-azhou"}, {path.name for path in self.target.iterdir()})
