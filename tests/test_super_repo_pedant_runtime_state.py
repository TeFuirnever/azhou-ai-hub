from __future__ import annotations

import json
import shutil
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skills" / "super-repo-pedant" / "scripts"
INVENTORY = SCRIPTS / "inventory_knowledge.py"
MIGRATE = SCRIPTS / "migrate_state.py"


class RepoPedantRuntimeStateTest(unittest.TestCase):
    def run_script(self, script: Path, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(script), *args],
            text=True,
            encoding="utf-8",
            capture_output=True,
            check=False,
        )

    def project(self, root: Path) -> Path:
        project = root / "project"
        project.mkdir()
        (project / "README.md").write_text("# Project\n", encoding="utf-8")
        (project / "AGENTS.md").write_text("# Rules\n", encoding="utf-8")
        return project

    def test_inventory_defaults_to_repo_pedant_namespace(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            project = self.project(Path(directory))
            result = self.run_script(
                INVENTORY,
                "snapshot",
                "--project",
                str(project),
                "--memory-decision",
                "none_discovered::checked project and harness memory surfaces",
            )

            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            output = project / ".azhou" / "super-repo-pedant" / "inventory.json"
            self.assertTrue(output.is_file())
            self.assertFalse((project / ".repo-pedant").exists())
            self.assertEqual(str(output.resolve()), json.loads(result.stdout)["output"])

    def test_audit_records_and_imports_leave_reviewed_trees_unchanged(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            project = self.project(base)
            (project / ".git").mkdir()
            nested = project / "nested"
            nested.mkdir()
            scripts = project / ".agents" / "scripts"
            shutil.copytree(SCRIPTS, scripts, ignore=shutil.ignore_patterns("__pycache__"))
            second = base / "second"
            second.mkdir()
            alias = base / "alias"
            alias.symlink_to(second, target_is_directory=True)

            def snapshot():
                return {path: (path.read_bytes() if path.is_file() else None, path.stat().st_mtime_ns)
                        for root in (project, second) for path in (root, *root.rglob("*"))}

            before = snapshot()
            args = ("snapshot", "--project", str(nested), "--project", str(second), "--audit-parent")
            for unsafe in (project, nested, alias):
                result = self.run_script(scripts / INVENTORY.name, *args, str(unsafe))
                self.assertNotEqual(0, result.returncode)
                self.assertIn("outside every reviewed repository", result.stderr)
            outputs = []
            for _ in range(2):
                result = self.run_script(scripts / INVENTORY.name, *args, str(base))
                self.assertEqual(0, result.returncode, result.stderr)
                output = Path(json.loads(result.stdout)["output"])
                self.assertEqual(base.resolve(), output.parent.parent)
                self.assertTrue(output.is_file())
                outputs.append(output)
            self.assertNotEqual(*outputs)
            self.assertEqual(before, snapshot())

    def test_audit_refuses_external_git_storage(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            project = self.project(base)
            admin = base / "admin"
            shared = base / "shared"
            admin.mkdir()
            shared.mkdir()
            (project / ".git").write_text("gitdir: ../admin\n", encoding="utf-8")
            (admin / "commondir").write_text("../shared\n", encoding="utf-8")
            for path in (admin, shared):
                before = list(path.iterdir())
                result = self.run_script(INVENTORY, "snapshot", "--project", str(project), "--audit-parent", str(path))
                self.assertIn("outside every reviewed repository", result.stderr)
                self.assertEqual(2, result.returncode)
                self.assertEqual(before, list(path.iterdir()))

    def test_explicit_repo_pedant_state_migration_is_idempotent_and_preserves_source(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            project = self.project(Path(directory))
            source = project / ".repo-pedant"
            source.mkdir()
            (source / "execution.json").write_text('{"status":"pass"}\n', encoding="utf-8")

            planned = self.run_script(MIGRATE, "--project", str(project))
            self.assertEqual(0, planned.returncode, planned.stdout + planned.stderr)
            plan = json.loads(planned.stdout)
            self.assertEqual("planned", plan["status"])
            self.assertFalse((project / ".azhou").exists())

            applied = self.run_script(
                MIGRATE,
                "--project",
                str(project),
                "--apply",
                "--plan-id",
                plan["planId"],
            )
            self.assertEqual(0, applied.returncode, applied.stdout + applied.stderr)
            self.assertEqual("migrated", json.loads(applied.stdout)["status"])
            target = project / ".azhou" / "super-repo-pedant"
            self.assertTrue((source / "execution.json").is_file())
            self.assertTrue((target / "execution.json").is_file())

            repeated = self.run_script(
                MIGRATE,
                "--project",
                str(project),
                "--apply",
                "--plan-id",
                plan["planId"],
            )
            self.assertEqual(0, repeated.returncode, repeated.stdout + repeated.stderr)
            self.assertEqual("already-current", json.loads(repeated.stdout)["status"])


if __name__ == "__main__":
    unittest.main()
