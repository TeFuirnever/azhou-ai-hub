from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
import io
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from native_codex_fixture import install_fake_codex
from scripts import azhou_hub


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

    def test_only_project_install_hosts_are_accepted(self) -> None:
        for host in ("claude", "zcode", "pi", "dsh", "unknown"):
            with self.subTest(host=host):
                report = self.cli("--host", host, "--component", "hub-skills", expected=2)
                self.assertIn("--host", report)
                self.assertEqual([], list(self.project.iterdir()))

    def test_install_command_rejects_an_unregistered_host_even_after_parsing(self) -> None:
        args = azhou_hub.build_parser().parse_args([
            "install", "--workspace", str(self.project), "--component", "agent-rules-books", "--dry-run",
        ])
        args.host = "pi"
        report = io.StringIO()
        with redirect_stdout(report), redirect_stderr(report):
            status = azhou_hub.install_components(args, root=ROOT)
        self.assertEqual(1, status, report.getvalue())
        self.assertIn("unsupported install host: 'pi'", report.getvalue())
        self.assertNotIn("Project skill directory:", report.getvalue())
        self.assertEqual([], list(self.project.iterdir()))

    def test_project_host_defaults_and_explicit_workspace(self) -> None:
        args = ("--component", "agent-rules-books")
        self.assertEqual(self.cli(*args, "--dry-run"), self.cli(*args, "--host", "codex", "--dry-run"))
        for host, session in (("codex", "Codex chat"), ("antigravity-desktop", "Antigravity Desktop conversation")):
            with self.subTest(host=host):
                workspace = self.project.parent / f"other project {host}"
                workspace.mkdir()
                report = self.cli(*args, "--host", host, "--workspace", str(workspace))
                self.assertIn(f"Open a new {session}", report)
                self.assertTrue((workspace / ".agents" / "skills" / self.books[0] / "SKILL.md").is_file())
                self.assertEqual([], list(self.project.iterdir()))

    def test_install_uses_registered_skill_directory_without_changing_shared_flow(self) -> None:
        from unittest.mock import patch

        default = azhou_hub.INSTALL_HOSTS["codex"]
        custom = default._replace(skill_directory=Path(".example") / "skills")
        args = azhou_hub.build_parser().parse_args([
            "install", "--workspace", str(self.project), "--component", "agent-rules-books",
        ])
        report = io.StringIO()
        with patch.dict(azhou_hub.INSTALL_HOSTS, {"example": custom}), patch("builtins.input", return_value="yes"):
            args.host = "example"
            with redirect_stdout(report), redirect_stderr(report):
                self.assertEqual(0, azhou_hub.install_components(args, root=ROOT), report.getvalue())

        self.assertTrue((self.project / custom.skill_directory / self.books[0] / "SKILL.md").is_file())
        self.assertFalse(self.target.exists())
        self.assertFalse(self.home.exists())

    def test_project_hosts_reject_symlinked_agent_directory(self) -> None:
        outside = self.project.parent / "outside"
        outside.mkdir()
        (self.project / ".agents").symlink_to(outside, target_is_directory=True)
        for host in ("codex", "antigravity-desktop"):
            with self.subTest(host=host):
                report = self.cli("--host", host, "--component", "hub-skills", expected=1)
                self.assertIn("symlink", report)
                self.assertEqual([], list(outside.iterdir()))

    def test_project_host_conflict_preserves_existing_skill_and_blocks_other_copies(self) -> None:
        foreign = self.target / "super-ask-azhou"
        foreign.mkdir(parents=True)
        (foreign / "SKILL.md").write_text("foreign skill\n", encoding="utf-8")
        for host in ("codex", "antigravity-desktop"):
            with self.subTest(host=host):
                report = self.cli("--host", host, "--component", "hub-skills", expected=1)
                self.assertIn("conflict", report)
                self.assertEqual("foreign skill\n", (foreign / "SKILL.md").read_text(encoding="utf-8"))
                self.assertEqual({"super-ask-azhou"}, {path.name for path in self.target.iterdir()})
