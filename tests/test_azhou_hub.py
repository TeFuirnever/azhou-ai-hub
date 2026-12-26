from __future__ import annotations

from contextlib import ExitStack, chdir, nullcontext, redirect_stderr, redirect_stdout
import ctypes
from ctypes import wintypes
import errno
import hashlib
import hmac
import io
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import types
import unittest
from unittest import mock

from scripts import azhou_hub, azhou_runtime_state
from scripts import azhou_windows_path_guard
from scripts import verify as verify_script


class PathGuardStub:
    """Stands in for the Windows path guard so the path-based publisher can be exercised on any platform."""

    def __enter__(self) -> "PathGuardStub":
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def hold(self, path: Path, *, directory: bool, purpose: str = "pin") -> None:
        return None

    def private_mode(self, path: Path) -> None:
        return None


ROOT = Path(__file__).parents[1]
AZHOU_SKILL_NAMES = (
    "super-azhou-doctor",
    "super-azhou-info",
    "super-azhou-setup",
    "super-azhou-verify",
)


class AzhouHubCliTest(unittest.TestCase):
    def _json_main(self, argv: list[str], *, root: Path | None = None, auto_plan: bool = True) -> tuple[int, dict]:
        if auto_plan and "setup" in argv and "--apply" in argv and "--plan-id" not in argv:
            dry_argv = [item for item in argv if item not in {"--apply"}]
            dry_result, dry_payload = self._json_main(dry_argv, root=root, auto_plan=False)
            if dry_payload.get("planId"):
                argv = [*argv, "--plan-id", dry_payload["planId"]]
        stream = io.StringIO()
        with redirect_stdout(stream):
            result = azhou_hub.main(argv, root=root or azhou_hub.ROOT)
        return result, json.loads(stream.getvalue())

    def _fake_windows_api(self, kernel: types.SimpleNamespace, last_error: list[int]) -> ExitStack:
        """Swap the Windows API surface of azhou_windows_path_guard for one recording fake kernel."""
        module = azhou_windows_path_guard.ctypes
        stack = ExitStack()
        stack.enter_context(mock.patch.object(module, "WinDLL", return_value=kernel, create=True))
        stack.enter_context(mock.patch.object(module, "get_last_error", lambda: last_error[0], create=True))
        stack.enter_context(
            mock.patch.object(module, "set_last_error", lambda value: last_error.insert(0, value), create=True)
        )
        stack.enter_context(mock.patch.object(module, "WinError", lambda code=0: OSError(f"WinError {code}"), create=True))
        return stack

    @staticmethod
    def _create_file_call(path: str, access: int) -> tuple:
        """The complete CreateFileW arguments the guard must pass to open ``path`` with ``access``."""
        return (path, access, 0x1 | 0x2, None, 3, 0x02000000 | 0x00200000, None)

    def _unreadable_uninstall_records(self, records: Path) -> ExitStack:
        """Deny access to the uninstall records the way an unreadable directory would, without chmod."""
        blocked = records.resolve()
        real_stat, real_lstat, real_iterdir = os.stat, os.lstat, Path.iterdir

        def deny_stat(path, *args, **kwargs):
            if Path(os.fsdecode(path)).parent == blocked:
                raise PermissionError(errno.EACCES, "unreadable uninstall records", os.fsdecode(path))
            return real_stat(path, *args, **kwargs)

        def deny_lstat(path, *args, **kwargs):
            if Path(os.fsdecode(path)).parent == blocked:
                raise PermissionError(errno.EACCES, "unreadable uninstall records", os.fsdecode(path))
            return real_lstat(path, *args, **kwargs)

        def deny_iterdir(path):
            if path.resolve() == blocked:
                raise PermissionError(errno.EACCES, "unreadable uninstall records", str(path))
            return real_iterdir(path)

        stack = ExitStack()
        stack.enter_context(mock.patch.object(os, "stat", side_effect=deny_stat))
        stack.enter_context(mock.patch.object(os, "lstat", side_effect=deny_lstat))
        stack.enter_context(mock.patch.object(Path, "iterdir", autospec=True, side_effect=deny_iterdir))
        return stack

    def _fixture_repo(self, directory: str) -> tuple[Path, Path, Path]:
        root = Path(directory) / "repo"
        source = root / "skills" / "sample"
        source.mkdir(parents=True)
        (source / "SKILL.md").write_text("sample\n", encoding="utf-8")
        (root / "README.md").write_text("fixture\n", encoding="utf-8")
        (root / "docs").mkdir()
        (root / "docs" / "skill-standard.md").write_text("fixture\n", encoding="utf-8")
        (root / "scripts").mkdir()
        (root / "scripts" / "verify.py").write_text("raise SystemExit(0)\n", encoding="utf-8")
        return root, source, Path(directory) / "installed"

    def _managed_fixture(self, directory: str, mode: str = "link") -> tuple[Path, Path, Path]:
        root, source, target = self._fixture_repo(directory)
        receipt = target / ".azhou/hub" / "receipts" / "sample.json"
        result, payload = self._json_main(
            [
                "setup", "--managed", "--receipt", str(receipt), "--skill", "sample",
                "--target", str(target), "--mode", mode, "--apply", "--json",
            ],
            root=root,
        )
        self.assertEqual(0, result, payload)
        self.assertEqual("pass", payload["status"])
        return root, target, receipt

    def _setup_skills(self, **kwargs):
        if kwargs.get("dry_run"):
            return azhou_hub.setup_skills(**kwargs)
        preview = azhou_hub.setup_skills(**{**kwargs, "dry_run": True})
        if "planId" not in preview:
            return azhou_hub.setup_skills(**kwargs)
        return azhou_hub.setup_skills(**kwargs, plan_id=preview["planId"])

    def _legacy_package_digest(self, package: Path) -> str:
        digest = hashlib.sha256()
        for path in sorted(
            (candidate for candidate in package.rglob("*") if candidate.is_file()),
            key=lambda candidate: candidate.relative_to(package).as_posix(),
        ):
            digest.update(path.relative_to(package).as_posix().encode("utf-8"))
            digest.update(b"\0")
            digest.update(path.read_bytes())
            digest.update(b"\0")
        return digest.hexdigest()

    def _write_legacy_receipt(
        self, receipt: Path, *, mode: str, source: Path, destination: Path
    ) -> None:
        legacy = json.loads(receipt.read_text(encoding="utf-8"))
        source_digest = self._legacy_package_digest(source)
        legacy["schema"] = "azhou-ai-hub.install-receipt.v1"
        legacy["skills"][0].update(
            {
                "installed_identity": mode,
                "source_digest": source_digest,
                "installed_digest": (
                    source_digest
                    if mode == "link"
                    else self._legacy_package_digest(destination)
                ),
            }
        )
        legacy.pop("integrity_digest")
        canonical = json.dumps(
            legacy, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode("utf-8")
        legacy["integrity_digest"] = hashlib.sha256(canonical).hexdigest()
        receipt.write_text(json.dumps(legacy), encoding="utf-8")

    def test_info_json_exposes_stable_commands_and_installable_skills(self) -> None:
        stream = io.StringIO()
        with redirect_stdout(stream):
            result = azhou_hub.main(["info", "--json"])

        self.assertEqual(0, result)
        payload = json.loads(stream.getvalue())
        self.assertEqual("azhou-ai-hub.info.v1", payload["schema_version"])
        self.assertEqual(["doctor", "info", "setup", "verify", "version"], payload["primary_commands"])
        self.assertEqual(payload["primary_commands"], payload["commands"])
        self.assertEqual(
            ["super-ask-azhou", "hub", "super-repo-pedant"],
            payload["runtime_state"]["namespaces"],
        )
        self.assertEqual(
            [".azhou-ai-hub/receipts", ".azhou/repo-pedant", ".repo-pedant"],
            payload["runtime_state"]["compatibility_sources"],
        )
        self.assertEqual(
            [
                "super-agent-cast",
                "super-arch-doc",
                "super-archify",
                "super-asd-ste100",
                "super-ask-azhou",
                *AZHOU_SKILL_NAMES,
                "super-brainstorming",
                "super-diagram-design",
                "super-eli5",
                "super-excalidraw-diagram",
                "super-frontend-design",
                "super-gh-axi",
                "super-i-have-adhd",
                "super-imagegen",
                "super-ink-scale",
                "super-lavish",
                "super-makers-mark",
                "super-margin-sieve",
                "super-rederive",
                "super-repo-pedant",
                "super-session-insights",
                "super-sounding-line",
            ],
            payload["installable_skills"],
        )

    def test_info_skill_distinguishes_checkout_inventory_from_install_and_discovery(self) -> None:
        info_skill = (ROOT / "skills" / "super-azhou-info" / "SKILL.md").read_text(encoding="utf-8")
        _, frontmatter, workflow = info_skill.split("---", 2)
        self.assertIn("哪些技能可安装", frontmatter)
        self.assertNotIn("现在装了哪些 skill", frontmatter)
        self.assertIn("`doctor --target <skill-root> --json`", workflow)
        self.assertIn("native discovery", workflow)

        with tempfile.TemporaryDirectory() as directory:
            root, _, target = self._fixture_repo(directory)
            target.mkdir()
            result, info = self._json_main(["info", "--json"], root=root)
            self.assertEqual(0, result)
            self.assertEqual(["sample"], info["installable_skills"])
            _, doctor = self._json_main(["doctor", "--target", str(target), "--json"], root=root)
            check = next(item for item in doctor["checks"] if item["name"] == "target:sample")
            self.assertEqual("warn", check["status"])
            self.assertEqual("not installed at target", check["details"])
            self.assertEqual([], list(target.iterdir()))

    def test_azhou_skill_packages_install_and_doctor_cleanly(self) -> None:
        for name in AZHOU_SKILL_NAMES:
            with self.subTest(skill=name), tempfile.TemporaryDirectory() as directory:
                target = Path(directory) / "skills"
                args = [
                    "setup", "--skill", name, "--target", str(target),
                    "--mode", "copy", "--json",
                ]

                result, dry_run = self._json_main(args)

                self.assertEqual(0, result, dry_run)
                self.assertEqual("dry_run", dry_run["status"])
                self.assertFalse(target.exists())

                result, applied = self._json_main([*args[:-1], "--apply", "--json"])

                self.assertEqual(0, result, applied)
                self.assertEqual("pass", applied["status"])
                self.assertEqual("installed", applied["skills"][0]["status"])

                result, doctor = self._json_main(
                    ["doctor", "--skill", name, "--target", str(target), "--json"]
                )

                self.assertEqual(0, result, doctor)
                self.assertEqual("healthy", doctor["status"])
                checks = {check["name"]: check for check in doctor["checks"]}
                self.assertEqual("pass", checks["target:hub-receipts"]["status"])
                checks = {check["name"]: check for check in doctor["checks"]}
                self.assertEqual("pass", checks[f"target:{name}"]["status"])

    def test_task_skill_real_packages_complete_managed_lifecycle(self) -> None:
        for name in ("super-repo-pedant", "super-excalidraw-diagram"):
            with self.subTest(skill=name), tempfile.TemporaryDirectory() as directory:
                target = Path(directory) / "skills"
                receipt = target / ".azhou/hub" / "receipts" / f"{name}.json"
                destination = target / name

                result, setup = self._json_main(
                    [
                        "setup", "--managed", "--receipt", str(receipt),
                        "--skill", name, "--target", str(target),
                        "--mode", "copy", "--apply", "--json",
                    ]
                )
                self.assertEqual(0, result, setup)
                self.assertEqual("pass", setup["status"])
                self.assertTrue(destination.is_dir())
                self.assertFalse(destination.is_symlink())

                result, migrated = self._json_main(
                    [
                        "migrate", "--receipt", str(receipt), "--target", str(target),
                        "--mode", "link", "--apply", "--json",
                    ]
                )
                self.assertEqual(0, result, migrated)
                self.assertEqual("pass", migrated["status"])
                self.assertTrue(destination.is_symlink())

                destination.unlink()
                result, repaired = self._json_main(
                    [
                        "repair", "--receipt", str(receipt), "--target", str(target),
                        "--apply", "--json",
                    ]
                )
                self.assertEqual(0, result, repaired)
                self.assertEqual("pass", repaired["status"])
                self.assertTrue(destination.is_symlink())

                result, migrated = self._json_main(
                    [
                        "migrate", "--receipt", str(receipt), "--target", str(target),
                        "--mode", "copy", "--apply", "--json",
                    ]
                )
                self.assertEqual(0, result, migrated)
                self.assertEqual("pass", migrated["status"])
                self.assertTrue(destination.is_dir())
                self.assertFalse(destination.is_symlink())

                result, doctor = self._json_main(
                    ["doctor", "--skill", name, "--target", str(target), "--json"]
                )
                self.assertEqual(0, result, doctor)
                self.assertEqual("healthy", doctor["status"])

                result, uninstalled = self._json_main(
                    [
                        "uninstall", "--receipt", str(receipt), "--target", str(target),
                        "--apply", "--json",
                    ]
                )
                self.assertEqual(0, result, uninstalled)
                self.assertEqual("pass", uninstalled["status"])
                self.assertFalse(destination.exists() or destination.is_symlink())

    def test_version_json_never_manufactures_a_release_version(self) -> None:
        stream = io.StringIO()
        with redirect_stdout(stream):
            result = azhou_hub.main(["version", "--json"])

        self.assertEqual(0, result)
        payload = json.loads(stream.getvalue())
        self.assertEqual("azhou-ai-hub.version.v1", payload["schema_version"])
        self.assertIn("commit", payload)
        self.assertIn("dirty", payload)
        self.assertNotIn("installed_version", payload)

    def test_setup_link_is_idempotent(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "skills"

            first = self._setup_skills(
                root=azhou_hub.ROOT,
                target=target,
                skills=["super-repo-pedant"],
                mode="link",
                dry_run=False,
            )
            second = self._setup_skills(
                root=azhou_hub.ROOT,
                target=target,
                skills=["super-repo-pedant"],
                mode="link",
                dry_run=False,
            )

            installed = target / "super-repo-pedant"
            self.assertTrue(installed.is_symlink())
            self.assertEqual((azhou_hub.ROOT / "skills/super-repo-pedant").resolve(), installed.resolve())
            self.assertEqual("pass", first["status"])
            self.assertEqual("installed", first["skills"][0]["status"])
            self.assertEqual("pass", second["status"])
            self.assertEqual("current", second["skills"][0]["status"])

    def test_setup_copy_is_idempotent_and_detects_source_drift(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "repo"
            source = root / "skills" / "sample"
            source.mkdir(parents=True)
            (source / "SKILL.md").write_text("version one\n", encoding="utf-8")
            target = Path(directory) / "installed"

            first = self._setup_skills(
                root=root,
                target=target,
                skills=["sample"],
                mode="copy",
                dry_run=False,
            )
            current = self._setup_skills(
                root=root,
                target=target,
                skills=["sample"],
                mode="copy",
                dry_run=False,
            )
            (source / "SKILL.md").write_text("version two\n", encoding="utf-8")
            stale = self._setup_skills(
                root=root,
                target=target,
                skills=["sample"],
                mode="copy",
                dry_run=False,
            )

            self.assertEqual("installed", first["skills"][0]["status"])
            self.assertEqual("current", current["skills"][0]["status"])
            self.assertEqual("fail", stale["status"])
            self.assertEqual("conflict", stale["skills"][0]["status"])
            self.assertEqual("version one\n", (target / "sample" / "SKILL.md").read_text(encoding="utf-8"))

    @unittest.skipIf(os.name == "nt", "POSIX permission bits are not portable to Windows")
    def test_doctor_rejects_executable_permission_drift_in_a_copy(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, source, target = self._fixture_repo(directory)
            executable = source / "run.sh"
            executable.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            executable.chmod(0o755)
            result, payload = self._json_main(
                ["setup", "--skill", "sample", "--target", str(target), "--mode", "copy", "--apply", "--json"],
                root=root,
            )
            self.assertEqual(0, result, payload)
            (target / "sample" / "run.sh").chmod(0o644)

            result, payload = self._json_main(
                ["doctor", "--skill", "sample", "--target", str(target), "--json"],
                root=root,
            )

            self.assertEqual(1, result)
            target_check = next(check for check in payload["checks"] if check["name"] == "target:sample")
            self.assertEqual("fail", target_check["status"])
            self.assertEqual("target contains different or unowned content", target_check["details"])

    def test_setup_mode_defaults_and_help_on_windows_and_posix(self) -> None:
        for platform, expected in (("win32", "copy"), ("darwin", "link"), ("linux", "link")):
            with self.subTest(platform=platform):
                with mock.patch.object(azhou_hub.sys, "platform", platform):
                    parser = azhou_hub.build_parser()
                argv = ["setup", "--target", str(ROOT)]
                self.assertEqual(expected, parser.parse_args(argv).mode)
                for explicit in ("link", "copy"):
                    self.assertEqual(explicit, parser.parse_args([*argv, "--mode", explicit]).mode)
                out = io.StringIO()
                with redirect_stdout(out), self.assertRaises(SystemExit) as stopped:
                    parser.parse_args(["setup", "--help"])
                self.assertEqual(0, stopped.exception.code)
                self.assertIn(f"default: {expected}", out.getvalue())

    def test_setup_native_default_is_bound_to_reviewed_plan(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, source, target = self._fixture_repo(directory)
            command = ["setup", "--managed", "--skill", "sample", "--target", str(target), "--json"]
            result, preview = self._json_main(command, root=root)
            self.assertEqual(0, result, preview)
            expected = "copy" if sys.platform == "win32" else "link"
            self.assertEqual(expected, preview["mode"])
            self.assertFalse(target.exists())
            alternative = "link" if expected == "copy" else "copy"
            result, refused = self._json_main(
                [*command, "--apply", "--plan-id", preview["planId"], "--mode", alternative], root=root,
            )
            self.assertEqual(1, result, refused)
            self.assertIn("setup plan changed", refused["error"])
            self.assertNotEqual(preview["planId"], refused["planId"])
            self.assertFalse((target / "sample").exists())
            self.assertFalse((target / ".azhou/hub/receipts/sample.json").exists())
            if expected == "copy":
                with mock.patch.object(Path, "symlink_to", side_effect=AssertionError("default must not create a link")):
                    result, applied = self._json_main(
                        [*command, "--apply", "--plan-id", preview["planId"]], root=root,
                    )
                self.assertEqual(0, result, applied)
                self.assertEqual("copy", json.loads(Path(applied["receipt"]).read_text(encoding="utf-8"))["mode"])
                self.assertFalse((target / "sample").is_symlink())
                self.assertEqual((source / "SKILL.md").read_bytes(), (target / "sample" / "SKILL.md").read_bytes())

    def test_setup_link_permission_failure_requires_a_fresh_copy_plan(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, source, target = self._fixture_repo(directory)
            command = ["setup", "--managed", "--skill", "sample", "--target", str(target), "--json"]
            _, preview = self._json_main([*command, "--mode", "link"], root=root)
            denied = PermissionError("privilege not held")
            denied.winerror = 1314
            with mock.patch.object(Path, "symlink_to", side_effect=denied):
                result, failed = self._json_main(
                    [*command, "--mode", "link", "--apply", "--plan-id", preview["planId"]], root=root,
                )
            self.assertEqual(1, result, failed)
            self.assertEqual("rolled_back", failed["status"])
            self.assertEqual("link", failed["mode"])
            self.assertEqual(preview["planId"], failed["planId"])
            details = failed["skills"][0]["details"]
            for text in ("WinError 1314", "--mode copy", "Developer Mode", "new plan ID"):
                self.assertIn(text, details)
            self.assertFalse((target / "sample").exists())
            self.assertFalse((target / ".azhou/hub/receipts/sample.json").exists())
            _, preview_copy = self._json_main([*command, "--mode", "copy"], root=root)
            self.assertNotEqual(preview["planId"], preview_copy["planId"])
            result, applied = self._json_main(
                [*command, "--mode", "copy", "--apply", "--plan-id", preview_copy["planId"]], root=root,
            )
            self.assertEqual(0, result, applied)
            self.assertEqual("copy", json.loads(Path(applied["receipt"]).read_text(encoding="utf-8"))["mode"])
            self.assertEqual((source / "SKILL.md").read_bytes(), (target / "sample" / "SKILL.md").read_bytes())

    def test_setup_dry_run_writes_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "skills"

            receipt = self._setup_skills(
                root=azhou_hub.ROOT,
                target=target,
                skills=["super-repo-pedant"],
                mode="link",
                dry_run=True,
            )

            self.assertEqual("dry_run", receipt["status"])
            self.assertEqual("planned", receipt["skills"][0]["status"])
            self.assertFalse(target.exists())

    def test_setup_cli_rejects_relative_target(self) -> None:
        result, payload = self._json_main(["setup", "--skill", "super-repo-pedant", "--target", "relative", "--json"])
        self.assertEqual(1, result)
        self.assertEqual("fail", payload["status"])
        self.assertIn("absolute path", payload["error"])

    def test_managed_lifecycle_cli_rejects_relative_target(self) -> None:
        for command in ("repair", "migrate", "uninstall"):
            with self.subTest(command=command):
                argv = [command, "--receipt", "receipt.json", "--target", "relative"]
                if command == "migrate":
                    argv.extend(["--mode", "copy"])
                result, payload = self._json_main([*argv, "--json"])
                self.assertEqual(1, result)
                self.assertEqual("fail", payload["status"])
                self.assertIn("absolute path", payload["error"])

    def test_setup_collision_is_fail_closed(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "skills"
            collision = target / "super-repo-pedant"
            collision.mkdir(parents=True)
            marker = collision / "keep.txt"
            marker.write_text("user owned\n", encoding="utf-8")

            receipt = self._setup_skills(
                root=azhou_hub.ROOT,
                target=target,
                skills=["super-repo-pedant"],
                mode="link",
                dry_run=False,
            )

            self.assertEqual("fail", receipt["status"])
            self.assertEqual("conflict", receipt["skills"][0]["status"])
            self.assertEqual("user owned\n", marker.read_text(encoding="utf-8"))

    def test_setup_conflict_blocks_other_planned_installs(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "repo"
            for name in ("conflict", "planned"):
                source = root / "skills" / name
                source.mkdir(parents=True)
                (source / "SKILL.md").write_text(f"{name}\n", encoding="utf-8")
            target = Path(directory) / "skills"
            collision = target / "conflict"
            collision.mkdir(parents=True)
            (collision / "SKILL.md").write_text("user owned\n", encoding="utf-8")

            receipt = self._setup_skills(
                root=root,
                target=target,
                skills=["conflict", "planned"],
                mode="link",
                dry_run=False,
            )

            self.assertEqual("fail", receipt["status"])
            self.assertFalse((target / "planned").exists())

    def _second_checkout_with_identical_package(self, directory: Path) -> Path:
        root = directory / "second-checkout"
        source = root / "skills" / "sample"
        source.mkdir(parents=True)
        (source / "SKILL.md").write_text("sample\n", encoding="utf-8")
        return root

    def test_setup_dry_run_reports_same_source_link_with_distinct_semantics(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            first_root, _source, target = self._fixture_repo(directory)
            installed = self._setup_skills(
                root=first_root,
                target=target,
                skills=["sample"],
                mode="link",
                dry_run=False,
            )
            self.assertEqual("pass", installed["status"], installed)
            second_root = self._second_checkout_with_identical_package(Path(directory))

            dry = self._setup_skills(
                root=second_root,
                target=target,
                skills=["sample"],
                mode="link",
                dry_run=True,
            )

            self.assertEqual("dry_run_same_source", dry["status"])
            self.assertFalse(dry["applied"])
            self.assertTrue(dry.get("planId"))
            self.assertEqual("conflict-same-source", dry["skills"][0]["status"])
            self.assertIn("identical canonical package", dry["skills"][0]["details"])
            self.assertTrue((target / "sample").is_symlink())
            self.assertEqual((first_root / "skills" / "sample").resolve(), (target / "sample").resolve())

    def test_setup_cli_exit_code_separates_same_source_dry_run_from_apply_and_conflict(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            first_root, _source, target = self._fixture_repo(directory)
            result, installed = self._json_main(
                ["setup", "--skill", "sample", "--target", str(target), "--mode", "link", "--apply", "--json"],
                root=first_root,
            )
            self.assertEqual(0, result, installed)
            second_root = self._second_checkout_with_identical_package(Path(directory))

            result, dry = self._json_main(
                ["setup", "--skill", "sample", "--target", str(target), "--mode", "link", "--json"],
                root=second_root,
            )
            self.assertEqual(3, result)
            self.assertEqual("dry_run_same_source", dry["status"])
            self.assertEqual("conflict-same-source", dry["skills"][0]["status"])
            self.assertTrue(dry.get("planId"))

            result, applied = self._json_main(
                ["setup", "--skill", "sample", "--target", str(target), "--mode", "link", "--apply", "--json"],
                root=second_root,
            )
            self.assertEqual(1, result)
            self.assertEqual("fail", applied["status"])
            self.assertEqual("conflict-same-source", applied["skills"][0]["status"])
            self.assertFalse(applied["applied"])
            self.assertTrue((target / "sample").is_symlink())
            self.assertEqual((first_root / "skills" / "sample").resolve(), (target / "sample").resolve())

    def test_setup_symlink_to_different_content_remains_a_real_conflict(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            first_root, _source, target = self._fixture_repo(directory)
            result, installed = self._json_main(
                ["setup", "--skill", "sample", "--target", str(target), "--mode", "link", "--apply", "--json"],
                root=first_root,
            )
            self.assertEqual(0, result, installed)
            other_root = Path(directory) / "other-checkout"
            other_source = other_root / "skills" / "sample"
            other_source.mkdir(parents=True)
            (other_source / "SKILL.md").write_text("different content\n", encoding="utf-8")

            result, dry = self._json_main(
                ["setup", "--skill", "sample", "--target", str(target), "--mode", "link", "--json"],
                root=other_root,
            )

            self.assertEqual(1, result)
            self.assertEqual("fail", dry["status"])
            self.assertEqual("conflict", dry["skills"][0]["status"])
            self.assertIn("destination symlink resolves to", dry["skills"][0]["details"])

    def test_setup_rejects_a_target_root_that_is_a_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "skills"
            target.write_text("not a directory\n", encoding="utf-8")

            receipt = self._setup_skills(
                root=azhou_hub.ROOT,
                target=target,
                skills=["super-repo-pedant"],
                mode="link",
                dry_run=False,
            )

            self.assertEqual("fail", receipt["status"])
            self.assertEqual("target root exists and is not a directory", receipt["error"])

    def test_setup_cli_returns_json_when_a_target_parent_is_a_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "repo"
            source = root / "skills" / "sample"
            source.mkdir(parents=True)
            (source / "SKILL.md").write_text("sample\n", encoding="utf-8")
            blocked_parent = Path(directory) / "blocked"
            blocked_parent.write_text("not a directory\n", encoding="utf-8")
            stream = io.StringIO()

            with redirect_stdout(stream):
                result = azhou_hub.main(
                    [
                        "setup",
                        "--skill",
                        "sample",
                        "--target",
                        str(blocked_parent / "skills"),
                        "--apply",
                        "--json",
                    ],
                    root=root,
                )

            self.assertEqual(1, result)
            payload = json.loads(stream.getvalue())
            self.assertEqual("azhou-ai-hub.setup.v1", payload["schema_version"])
            self.assertEqual("fail", payload["status"])
            self.assertIn("not a directory", payload["error"])

    def test_setup_rejects_skill_names_that_escape_the_canonical_root(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "skills"

            receipt = self._setup_skills(
                root=azhou_hub.ROOT,
                target=target,
                skills=["../outside"],
                mode="link",
                dry_run=False,
            )

            self.assertEqual("fail", receipt["status"])
            self.assertEqual("conflict", receipt["skills"][0]["status"])
            self.assertFalse(target.exists())

    def test_setup_cli_defaults_to_dry_run_and_requires_apply_for_mutation(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, source, target = self._fixture_repo(directory)
            argv = ["setup", "--skill", "sample", "--target", str(target), "--json"]
            preview_result, preview = self._json_main(argv, root=root)
            self.assertEqual(0, preview_result, preview)
            self.assertEqual("dry_run", preview["status"])
            self.assertFalse(preview["applied"])
            self.assertFalse(target.exists())
            expected = "copy" if sys.platform == "win32" else "link"
            self.assertEqual(expected, preview["mode"])

            apply_result, applied = self._json_main(
                [*argv, "--apply", "--plan-id", preview["planId"]], root=root,
            )
            self.assertEqual(0, apply_result, applied)
            self.assertEqual("pass", applied["status"])
            self.assertTrue(applied["applied"])
            self.assertEqual(expected, applied["mode"])
            self.assertEqual(preview["planId"], applied["planId"])
            destination = target / "sample"
            self.assertEqual(expected == "link", destination.is_symlink())
            self.assertEqual((source / "SKILL.md").read_bytes(), (destination / "SKILL.md").read_bytes())
            self.assertFalse((target / ".azhou/hub/receipts/sample.json").exists())

    def test_doctor_reports_codex_discovery_at_the_requested_project(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, _, _ = self._fixture_repo(directory)
            project = root.resolve()
            skill_path = str(project / ".agents/skills/sample/SKILL.md")
            enabled = {"name": "sample", "path": skill_path, "scope": "repo", "enabled": True}
            for entries, complete, expected_status, expected_detail in (
                ([enabled], True, "pass", "enabled copy"),
                ([{**enabled, "enabled": False}], True, "fail", "disabled"),
                ([], True, "fail", "did not find"),
                ([], False, "fail", "could not be verified"),
                ([enabled], False, "pass", "enabled copy"),
                ([enabled, {**enabled, "path": str(project / "other/sample/SKILL.md"), "scope": "user"}],
                 True, "warn", "multiple enabled copies"),
            ):
                with self.subTest(entries=entries, complete=complete), mock.patch(
                    "codex_skill_discovery.read_skills", return_value=(entries, complete),
                ) as read:
                    exit_code, payload = self._json_main(
                        ["doctor", "--codex-project", str(project), "--skill", "sample", "--json"], root=root,
                    )
                    read.assert_called_once_with(project, {"sample"})
                    check = next(row for row in payload["checks"] if row["name"] == "codex:sample")
                    self.assertEqual(expected_status, check["status"])
                    self.assertIn(expected_detail, check["details"])
                    self.assertEqual(int(expected_status == "fail"), exit_code)
                    self.assertEqual({"project": str(project), "catalog_read": True, "catalog_complete": complete, "entries": entries},
                                     payload["codex_discovery"])

    def test_doctor_harness_selection_shares_discovery_contract(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, source, _ = self._fixture_repo(directory)
            project = root.resolve()
            for host, adapter, label in (
                ("codex", "codex_skill_discovery", "Codex"),
                ("pi", "pi_skill_discovery", "Pi"),
            ):
                entry = {"name": "sample", "path": str(source.resolve() / "SKILL.md"),
                         "scope": "project", "enabled": True}
                for entries, status in (([entry], "pass"), ([], "fail")):
                    with self.subTest(host=host, status=status), mock.patch(
                        f"{adapter}.read_skills", return_value=(entries, True),
                    ) as read:
                        exit_code, payload = self._json_main(
                            ["doctor", "--harness-project", host, str(project),
                             "--skill", "sample", "--json", "--trust-harness-project"], root=root,
                        )
                        read.assert_called_once_with(project, {"sample"})
                        self.assertEqual(int(status == "fail"), exit_code)
                        check = next(row for row in payload["checks"] if row["name"] == f"{host}:sample")
                        self.assertEqual(status, check["status"])
                        self.assertIn(label, check["details"])
                        self.assertEqual(entries, payload[f"{host}_discovery"]["entries"])

    def test_doctor_only_harness_is_not_an_install_host(self) -> None:
        from harness_skill_discovery import ADAPTERS, CatalogAdapter

        with tempfile.TemporaryDirectory() as directory:
            root, source, target = self._fixture_repo(directory)
            project = root.resolve()
            host = "catalog-only-fixture"
            module = "catalog_only_fixture"
            entry = {"name": "sample", "path": str(source.resolve() / "SKILL.md"),
                     "scope": "project", "enabled": True}
            native = types.ModuleType(module)
            native.read_skills = mock.Mock(return_value=([entry], True))
            probe = ["doctor", "--harness-project", host, str(project), "--skill", "sample", "--json"]

            with mock.patch.dict(ADAPTERS, {host: CatalogAdapter("Catalog fixture", module, needs_trust=True)}), \
                    mock.patch.dict(sys.modules, {module: native}):
                blocked, payload = self._json_main(probe, root=root)
                self.assertEqual(1, blocked)
                self.assertFalse(payload[f"{host}_discovery"]["catalog_read"])
                native.read_skills.assert_not_called()

                allowed, payload = self._json_main([*probe, "--trust-harness-project"], root=root)
                self.assertEqual(0, allowed)
                self.assertEqual([entry], payload[f"{host}_discovery"]["entries"])

                with redirect_stderr(io.StringIO()) as stderr, self.assertRaises(SystemExit) as exit:
                    azhou_hub.main(["install", "--host", host, "--component", "pstack",
                                    "--workspace", str(target), "--dry-run"], root=root)
                self.assertEqual(2, exit.exception.code)
                self.assertIn("argument --host: invalid choice", stderr.getvalue())
                native.read_skills.assert_called_once_with(project, {"sample"})
                self.assertFalse(target.exists())

    def test_doctor_rejects_retired_harness_before_loading_a_reader(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, _, _ = self._fixture_repo(directory)
            with mock.patch("harness_skill_discovery.CatalogAdapter.reader") as reader:
                reader.return_value.return_value = ([], False)
                exit_code, payload = self._json_main(
                    ["doctor", "--harness-project", "dsh", str(root.resolve()),
                     "--trust-harness-project", "--json"], root=root,
                )
            reader.assert_not_called()
            self.assertEqual(1, exit_code)
            self.assertFalse(payload["dsh_discovery"]["catalog_read"])
            self.assertIn("No native Skill catalog adapter", payload["checks"][-1]["details"])

    def test_doctor_pi_probe_requires_explicit_project_trust(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, _, _ = self._fixture_repo(directory)
            with mock.patch("pi_skill_discovery.read_skills") as read:
                exit_code, payload = self._json_main(
                    ["doctor", "--harness-project", "pi", str(root.resolve()), "--json"], root=root,
                )
            read.assert_not_called()
            self.assertEqual(1, exit_code)
            self.assertFalse(payload["pi_discovery"]["catalog_read"])
            self.assertIn("--trust-harness-project", payload["checks"][-1]["details"])

    def test_doctor_rejects_a_second_harness_project_before_approval(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, _, _ = self._fixture_repo(directory)
            other = root.parent / "other"
            other.mkdir()
            with mock.patch("pi_skill_discovery.read_skills", return_value=([], False)) as read, redirect_stderr(io.StringIO()) as stderr:
                with self.assertRaises(SystemExit) as exit:
                    azhou_hub.main([
                        "doctor", "--harness-project", "pi", str(root),
                        "--trust-harness-project", "--harness-project", "pi", str(other),
                    ], root=root)
            read.assert_not_called()
            self.assertEqual(2, exit.exception.code)
            self.assertIn("at most once", stderr.getvalue())

    def test_pi_catalog_requires_host_reported_absolute_project_skill_path(self) -> None:
        from pi_skill_discovery import DiscoveryError, read_skills

        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory).resolve()
            path = str(project / ".agents" / "skills" / "sample" / "SKILL.md")
            info = {"scope": "project", "path": path}
            row = {"name": "skill:sample", "source": "skill", "sourceInfo": info}
            for paths, expected in (
                ([row, {"name": "sample", "source": "extension"}], path),
                ([{**row, "sourceInfo": {**info, "path": "relative/SKILL.md"}}], None),
                ([{**row, "sourceInfo": {**info, "scope": "user"}}], None),
            ):
                with self.subTest(paths=paths), mock.patch("pi_skill_discovery._catalog", return_value=paths):
                    if expected is None:
                        with self.assertRaises(DiscoveryError):
                            read_skills(project, {"sample"})
                    else:
                        entries, complete = read_skills(project, {"sample"})
                        self.assertEqual([{"name": "sample", "path": path, "scope": "project", "enabled": True}], entries)
                        self.assertFalse(complete)

    def test_doctor_distinguishes_codex_probe_error_from_missing_skill(self) -> None:
        from codex_skill_discovery import DiscoveryError

        with tempfile.TemporaryDirectory() as directory:
            root, _, _ = self._fixture_repo(directory)
            project = root.resolve()
            with mock.patch("codex_skill_discovery.read_skills", side_effect=DiscoveryError("Catalog unavailable")):
                exit_code, payload = self._json_main(
                    ["doctor", "--codex-project", str(project), "--skill", "sample", "--json"], root=root,
                )
            self.assertEqual(1, exit_code)
            self.assertFalse(payload["codex_discovery"]["catalog_read"])
            self.assertIn({"name": "codex_discovery", "status": "fail", "details": "Catalog unavailable"},
                          payload["checks"])

    def test_doctor_reports_wrong_link_target_as_failure(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "skills"
            wrong = Path(directory) / "wrong"
            wrong.mkdir()
            target.mkdir()
            (target / "super-repo-pedant").symlink_to(wrong, target_is_directory=True)

            report = azhou_hub.run_doctor(
                root=azhou_hub.ROOT,
                target=target,
                skills=["super-repo-pedant"],
                run_verification=False,
            )

            self.assertFalse(report["valid"])
            self.assertEqual("unhealthy", report["status"])
            target_check = next(check for check in report["checks"] if check["name"] == "target:super-repo-pedant")
            self.assertEqual("fail", target_check["status"])

    def test_doctor_rejects_a_target_with_a_file_ancestor(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            blocked_parent = Path(directory) / "blocked"
            blocked_parent.write_text("not a directory\n", encoding="utf-8")

            report = azhou_hub.run_doctor(
                root=azhou_hub.ROOT,
                target=blocked_parent / "skills",
                skills=["super-repo-pedant"],
                run_verification=False,
            )

            self.assertFalse(report["valid"])
            self.assertEqual("unhealthy", report["status"])
            target_check = next(check for check in report["checks"] if check["name"] == "installation_target")
            self.assertEqual("fail", target_check["status"])
            self.assertIn("target ancestor is not a directory", target_check["details"])

    def _doctor_verify_fixture(self, script: str) -> tuple[int, dict]:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for relevant in ("README.md", "docs/skill-standard.md", "scripts/verify.py"):
                path = root / relevant
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(script if relevant == "scripts/verify.py" else "", encoding="utf-8")
            with redirect_stderr(io.StringIO()):
                return self._json_main(["doctor", "--verify", "--json"], root=root)

    def test_doctor_verification_status_controls_exit_health(self) -> None:
        for child_exit, message, expected in (
            (0, "verification passed", "pass"),
            (7, "broken gate", "fail"),
        ):
            with self.subTest(child_exit=child_exit):
                code, report = self._doctor_verify_fixture(
                    f"import sys\nprint({message!r}, file=sys.stderr)\nraise SystemExit({child_exit})\n"
                )
                verification = next(check for check in report["checks"] if check["name"] == "repository_verification")
                self.assertEqual(0 if child_exit == 0 else 1, code, report)
                self.assertEqual(expected, verification["status"])
                self.assertIn(f"exit {child_exit}; last output: {message}", verification["details"])

    def test_doctor_verification_times_out_while_silent_or_printing(self) -> None:
        for child_output in ("", 'print("still running " * 10000)'):
            with self.subTest(continuous_output=bool(child_output)):
                script = (
                    "import time\n"
                    "end = time.monotonic() + 6\n"
                    "while time.monotonic() < end:\n"
                    f"    {child_output or 'pass'}\n"
                    "    time.sleep(0.02)\n"
                )
                with mock.patch.object(azhou_hub, "DOCTOR_VERIFY_TIMEOUT_SECONDS", 1):
                    start = time.monotonic()
                    code, report = self._doctor_verify_fixture(script)
                verification = next(check for check in report["checks"] if check["name"] == "repository_verification")
                self.assertLess(time.monotonic() - start, 5)
                self.assertEqual(1, code, report)
                self.assertEqual("fail", verification["status"])
                self.assertIn("timed out after 1s", verification["details"])
                self.assertLess(len(verification["details"]), azhou_hub.DOCTOR_VERIFY_TAIL_BYTES + 100)
                if child_output:
                    self.assertIn("still running", verification["details"])

    @unittest.skipUnless(os.name == "posix", "exercises the POSIX process group")
    def test_doctor_verification_times_out_when_descendant_holds_output_open(self) -> None:
        script = (
            "import subprocess, sys\n"
            "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(6)'])\n"
        )
        with mock.patch.object(azhou_hub, "DOCTOR_VERIFY_TIMEOUT_SECONDS", 1):
            start = time.monotonic()
            code, report = self._doctor_verify_fixture(script)
        verification = next(check for check in report["checks"] if check["name"] == "repository_verification")
        self.assertLess(time.monotonic() - start, 5)
        self.assertEqual(1, code, report)
        self.assertEqual("fail", verification["status"])
        self.assertIn("timed out after 1s", verification["details"])

    def test_verify_command_preserves_the_authoritative_exit_code(self) -> None:
        completed = mock.Mock(returncode=9)
        with mock.patch("scripts.azhou_hub.subprocess.run", return_value=completed) as run:
            result = azhou_hub.main(["verify", "--python", "/custom/python"])

        self.assertEqual(9, result)
        run.assert_called_once_with(
            ["/custom/python", str(azhou_hub.ROOT / "scripts/verify.py"), "--python", "/custom/python"],
            cwd=azhou_hub.ROOT,
            check=False,
        )

    def test_verify_can_request_the_authoritative_verifier_summary(self) -> None:
        with mock.patch("scripts.azhou_hub.subprocess.run", return_value=mock.Mock(returncode=0)) as run:
            result = azhou_hub.main(["verify", "--python", "/custom/python", "--print-summary"])

        self.assertEqual(0, result)
        run.assert_called_once_with(
            ["/custom/python", str(azhou_hub.ROOT / "scripts/verify.py"),
             "--python", "/custom/python", "--print-summary"],
            cwd=azhou_hub.ROOT,
            check=False,
        )

    def test_authoritative_verify_rejects_the_retired_promotion_evidence_flag(self) -> None:
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            with self.assertRaises(SystemExit) as raised:
                verify_script.main(["--promotion-evidence"])
        self.assertNotEqual(0, raised.exception.code)

    def test_verify_checkout_entrypoints_forward_args_and_exit_code(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            scripts = root / "scripts"
            scripts.mkdir()
            for filename in ("azhou_hub.py", "azhou_runtime_state.py"):
                shutil.copy2(azhou_hub.ROOT / "scripts" / filename, scripts / filename)
            (scripts / "verify.py").write_text(
                "import json, os, sys\n"
                "print(json.dumps({'cwd': os.getcwd(), 'args': sys.argv[1:]}))\n"
                "raise SystemExit(6)\n",
                encoding="utf-8",
            )

            for entry in (("scripts/azhou_hub.py",), ("-m", "scripts.azhou_hub")):
                with self.subTest(entry=entry):
                    result = subprocess.run(
                        [sys.executable, "-E", "-S", "-B", *entry, "verify", "--print-summary"],
                        cwd=root, check=False, capture_output=True, text=True, encoding="utf-8",
                    )
                    self.assertEqual(6, result.returncode, result.stdout + result.stderr)
                    self.assertEqual(
                        {"cwd": str(root), "args": ["--python", sys.executable, "--print-summary"]},
                        json.loads(result.stdout),
                    )
                    self.assertEqual("", result.stderr)

            (scripts / "azhou_runtime_state.py").unlink()
            result = subprocess.run(
                [sys.executable, "-E", "-S", "-B", "scripts/azhou_hub.py", "verify"],
                cwd=root, check=False, capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual("", result.stdout, "verifier ran from an incomplete checkout")
            self.assertIn("No module named 'azhou_runtime_state'", result.stderr)
            self.assertNotEqual(0, result.returncode)

    def _treehouse_fixture(self, directory: str) -> tuple[Path, Path, Path]:
        pool = Path(directory) / "pool"
        root = pool / "1" / "repo"
        root.mkdir(parents=True)
        (root / "README.md").write_text("fixture\n", encoding="utf-8")
        (root / "docs").mkdir()
        (root / "docs" / "skill-standard.md").write_text("fixture\n", encoding="utf-8")
        (root / "scripts").mkdir()
        (root / "scripts" / "verify.py").write_text("fixture\n", encoding="utf-8")
        admin = Path(directory) / "source" / ".git" / "worktrees" / "slot"
        admin.mkdir(parents=True)
        (root / ".git").write_text(f"gitdir: {admin}\n", encoding="utf-8")
        (admin / "gitdir").write_text(f"{root / '.git'}\n", encoding="utf-8")
        (admin / "commondir").write_text("../..\n", encoding="utf-8")
        key = bytes(range(32))
        (pool / "treehouse-state.key").write_bytes(key)
        signed = {"name": "1", "path": str(root), "seeded_paths": [], "seed_backend": "", "seed_auth_identity": ""}
        digest = hmac.new(key, json.dumps(signed, separators=(",", ":"), ensure_ascii=False).encode(), hashlib.sha256).hexdigest()
        state = pool / "treehouse-state.json"
        state.write_text(json.dumps({"version": 4, "worktrees": [
            {"name": "1", "path": str(root), "leased": True, "lease_id": "lease-1", "lease_holder": "tester", "seed_inventory_known": True, "seed_inventory_digest": digest},
            {"path": str(pool / "missing"), "leased": False},
        ]}), encoding="utf-8")
        return root, pool, state

    def _treehouse_run(self, *, version: str = "treehouse version 3.1.8", error: BaseException | None = None):
        def run(command, **kwargs):
            if command[:2] == ["treehouse", "--version"]:
                if error:
                    raise error
                return mock.Mock(returncode=0, stdout=version, stderr="")
            if command and command[0] == "git":
                return mock.Mock(returncode=0, stdout="ok\n", stderr="")
            raise AssertionError(f"unexpected subprocess: {command}")
        return run

    def test_doctor_treehouse_reads_recorded_lease_without_healing_state(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, pool, state = self._treehouse_fixture(directory)
            before = (state.read_bytes(), state.stat().st_mtime_ns, state.stat().st_ctime_ns)
            with mock.patch("scripts.azhou_hub.subprocess.run", side_effect=self._treehouse_run()) as runner:
                report = azhou_hub.run_doctor(root=root, target=None, skills=[], run_verification=False, treehouse_root=pool)
            check = next(item for item in report["checks"] if item["name"] == "treehouse")
            self.assertEqual("pass", check["status"], check)
            self.assertIn("not a writer lock", check["details"])
            self.assertTrue(report["valid"])
            self.assertEqual(before, (state.read_bytes(), state.stat().st_mtime_ns, state.stat().st_ctime_ns))
            self.assertEqual([["treehouse", "--version"]], [call.args[0] for call in runner.call_args_list if call.args[0][0] == "treehouse"])

    def test_doctor_treehouse_unavailable_version_timeout_and_boundary_fail(self) -> None:
        for error, version in ((FileNotFoundError("treehouse"), "3.1.8"), (TimeoutError("timed out"), "3.1.8"), (None, "invalid"), (None, "2.2.9")):
            with self.subTest(error=error, version=version), tempfile.TemporaryDirectory() as directory:
                root, pool, _ = self._treehouse_fixture(directory)
                with mock.patch("scripts.azhou_hub.subprocess.run", side_effect=self._treehouse_run(version=version, error=error)):
                    report = azhou_hub.run_doctor(root=root, target=None, skills=[], run_verification=False, treehouse_root=pool)
                self.assertEqual("fail", next(item for item in report["checks"] if item["name"] == "treehouse")["status"])
        with tempfile.TemporaryDirectory() as directory:
            root, pool, state = self._treehouse_fixture(directory)
            outside = Path(directory) / "outside"
            outside.mkdir()
            before = state.read_bytes()
            with mock.patch("scripts.azhou_hub.subprocess.run", side_effect=self._treehouse_run()) as runner:
                report = azhou_hub.run_doctor(root=root, target=None, skills=[], run_verification=False, treehouse_root=outside)
            self.assertFalse(report["valid"])
            self.assertEqual(before, state.read_bytes())
            self.assertFalse(any(call.args[0][0] == "treehouse" for call in runner.call_args_list))

    def test_treehouse_snapshot_fails_closed_on_invalid_state(self) -> None:
        for case in ("missing", "malformed", "duplicate-key", "future-version", "old-version", "nonmember", "unleased", "missing-holder", "duplicate-row", "destroying", "recovery", "recovery-type", "recovered-holder", "invalid-digest", "nonascii-digest", "legacy-invalid-known", "missing-key", "invalid-key", "symlink-key", "seeded-type", "symlink", "bad-backlink", "bad-common"):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as directory:
                root, pool, state = self._treehouse_fixture(directory)
                data = json.loads(state.read_text())
                row = data["worktrees"][0]
                if case == "missing":
                    state.unlink()
                elif case == "malformed":
                    state.write_text("{", encoding="utf-8")
                elif case == "duplicate-key":
                    state.write_text('{"version":4,"version":4,"worktrees":[]}', encoding="utf-8")
                elif case == "symlink":
                    state.unlink()
                    state.symlink_to(root / "README.md")
                elif case == "missing-key":
                    (pool / "treehouse-state.key").unlink()
                elif case == "invalid-key":
                    (pool / "treehouse-state.key").write_bytes(b"short")
                elif case == "symlink-key":
                    key = pool / "treehouse-state.key"
                    key.unlink()
                    key.symlink_to(root / "README.md")
                elif case == "bad-backlink":
                    (Path(directory) / "source/.git/worktrees/slot/gitdir").write_text("/wrong\n")
                elif case == "bad-common":
                    (Path(directory) / "source/.git/worktrees/slot/commondir").write_text(".\n")
                else:
                    if case == "future-version": data["version"] = 5
                    if case == "old-version": data["version"] = 3
                    if case == "nonmember": row["path"] = str(pool / "other")
                    if case == "unleased": row["leased"] = False
                    if case == "missing-holder": row["lease_holder"] = ""
                    if case == "duplicate-row": data["worktrees"].append(row.copy())
                    if case == "destroying": row["destroying"] = True
                    if case == "recovery": row["recovery_reason"] = "quarantined"
                    if case == "recovery-type": row["recovery_error"] = []
                    if case == "recovered-holder": row["lease_holder"] = "recovered: state file was corrupt or truncated; verify before reuse"
                    if case == "invalid-digest": row["seed_inventory_digest"] = "0" * 64
                    if case == "nonascii-digest": row["seed_inventory_digest"] = "中" * 64
                    if case == "legacy-invalid-known":
                        data["version"] = 0
                        row["seed_inventory_known"] = 0
                        row["seed_inventory_digest"] = ""
                    if case == "seeded-type": row["seeded_paths"] = ""
                    state.write_text(json.dumps(data), encoding="utf-8")
                with self.assertRaises((OSError, ValueError, RuntimeError)):
                    azhou_hub._treehouse_lease_snapshot(root, pool)

    def test_treehouse_snapshot_accepts_unversioned_legacy_state(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, pool, state = self._treehouse_fixture(directory)
            data = json.loads(state.read_text())
            data.pop("version")
            data["worktrees"][0].pop("seed_inventory_known")
            data["worktrees"][0].pop("seed_inventory_digest")
            state.write_text(json.dumps(data))
            (pool / "treehouse-state.key").unlink()
            self.assertEqual("pass", azhou_hub._treehouse_lease_snapshot(root, pool)[0])

    def test_treehouse_snapshot_rejects_state_changed_during_inspection(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, pool, state = self._treehouse_fixture(directory)
            original = azhou_hub._stable_read_regular_file
            reads = 0
            def changing(path, *, limit):
                nonlocal reads
                result = original(path, limit=limit)
                if path == state.resolve():
                    reads += 1
                    if reads == 2:
                        return result[0] + b" ", result[1]
                return result
            with mock.patch("scripts.azhou_hub._stable_read_regular_file", side_effect=changing):
                with self.assertRaisesRegex(RuntimeError, "changed during inspection"):
                    azhou_hub._treehouse_lease_snapshot(root, pool)

    def _host_tree_snapshot(self, root: Path) -> dict[str, tuple]:
        snapshot: dict[str, tuple] = {}
        for path in sorted(root.rglob("*")):
            relative = str(path.relative_to(root))
            if path.is_symlink():
                snapshot[relative] = ("symlink", os.readlink(path))
            elif path.is_dir():
                snapshot[relative] = ("dir",)
            else:
                snapshot[relative] = ("file", path.stat().st_size, path.read_bytes())
        return snapshot

    def _stale_host_fixture(self, directory: Path) -> tuple[Path, Path]:
        root, source, _ = self._fixture_repo(str(directory))
        host = directory / "host"
        (host / "skills" / "llm-wiki" / "scripts").mkdir(parents=True)
        (host / "skills" / "llm-wiki" / "SKILL.md").write_text("stale\n", encoding="utf-8")
        (host / "skills" / "llm-wiki" / "scripts" / "llm_wiki.py").write_text("stale hook\n", encoding="utf-8")
        (host / "skills" / "wiki-target").mkdir()
        (host / "skills" / "wiki").symlink_to(host / "skills" / "wiki-target", target_is_directory=True)
        (host / "settings.json").write_text(
            json.dumps(
                {
                    "hooks": {
                        "SessionStart": [{"command": f"python {host}/skills/llm-wiki/scripts/llm_wiki.py"}],
                        "SessionEnd": [{"command": f"python {host}/skills/sample/scripts/sample.py"}],
                    }
                }
            ),
            encoding="utf-8",
        )
        (host / "config.toml").write_text(
            'pre_compact_command = "python /somewhere/else/bin --root /x/skills/llm-wiki/store"\n',
            encoding="utf-8",
        )
        return root, host

    def test_doctor_reports_missing_host_hook_directories_and_old_name_matches(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, host = self._stale_host_fixture(Path(directory))
            before = self._host_tree_snapshot(host)

            report = azhou_hub.run_doctor(root=root, target=None, skills=[], run_verification=False, host_root=host)

            check = next(item for item in report["checks"] if item["name"] == "host_migration")
            self.assertEqual("fail", check["status"])
            self.assertIn("old-name match: llm-wiki (directory copy; ownership not verified)", check["details"])
            self.assertIn("foreign skill: wiki (symlink -> ", check["details"])
            self.assertIn("non-canonical skill reference with an existing target: settings.json: skills/llm-wiki/", check["details"])
            self.assertIn(f"missing skill directory reference: config.toml: {Path('/x/skills/llm-wiki')}", check["details"])
            self.assertNotIn("skills/sample/", check["details"])
            self.assertFalse(report["valid"])
            self.assertEqual("unhealthy", report["status"])

            self.assertEqual(before, self._host_tree_snapshot(host), "host migration probe must not mutate the host")

    def test_doctor_host_migration_ignores_legitimate_foreign_skill(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, source, _ = self._fixture_repo(directory)
            host = Path(directory) / "host"
            foreign = host / "skills" / "tdd" / "scripts"
            foreign.mkdir(parents=True)
            (host / "skills" / "tdd" / "SKILL.md").write_text("---\nname: tdd\n---\n", encoding="utf-8")
            (foreign / "notice.py").write_text("print('hi')\n", encoding="utf-8")
            (host / "settings.json").write_text(
                json.dumps({"hooks": {"SessionEnd": [{"command": f"python {host}/skills/tdd/scripts/notice.py"}]}}),
                encoding="utf-8",
            )
            before = self._host_tree_snapshot(host)

            report = azhou_hub.run_doctor(root=root, target=None, skills=[], run_verification=False, host_root=host)

            check = next(item for item in report["checks"] if item["name"] == "host_migration")
            self.assertEqual("pass", check["status"])
            self.assertNotIn("missing skill directory reference: ", check["details"])
            self.assertNotIn("residual install: ", check["details"])
            self.assertIn("foreign skill: tdd", check["details"])
            self.assertTrue(report["valid"])
            self.assertEqual(before, self._host_tree_snapshot(host), "host migration probe must not mutate the host")

    def test_doctor_shared_skill_root_does_not_treat_lock_inventory_or_a_name_as_proof(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, _, _ = self._fixture_repo(directory)
            host = Path(directory) / "host"
            namesake = host / "skills" / "gh-axi"
            namesake.mkdir(parents=True)
            (namesake / "SKILL.md").write_text("independent package", encoding="utf-8")
            (host / "skills" / "other-tool").mkdir()
            (host / ".skill-lock.json").write_text(
                json.dumps({"inventory": "skills/simplify/SKILL.md"}), encoding="utf-8",
            )
            (host / "settings.json").write_text(
                json.dumps({"hooks": {"SessionStart": [{"command": "open skills/gh-axi/SKILL.md"}]}}),
                encoding="utf-8",
            )
            (host / "config.toml").write_text('# example: skills/not-installed/SKILL.md\n', encoding="utf-8")
            before = self._host_tree_snapshot(host)
            status, details = azhou_hub._doctor_host_migration(root, host)
            self.assertEqual("pass", status, details)
            self.assertNotIn(".skill-lock.json", details)
            self.assertNotIn("not-installed", details)
            self.assertIn("old-name match: gh-axi", details)
            self.assertIn("ownership not verified", details)
            self.assertIn("foreign skill: other-tool", details)
            self.assertNotIn("residual install:", details)
            self.assertEqual(before, self._host_tree_snapshot(host))

            missing = Path(directory) / "separate with spaces" / "skills" / "gh-axi" / "SKILL.md"
            (host / "settings.json").write_text(
                json.dumps({"hooks": {"SessionStart": [{"command": f'open "{missing}"'}]}}),
                encoding="utf-8",
            )
            status, details = azhou_hub._doctor_host_migration(root, host)
            self.assertEqual("fail", status)
            self.assertIn(f"missing skill directory reference: settings.json: {missing.parent}", details)

    def test_doctor_shared_root_with_full_managed_catalog(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            host = Path(directory).resolve() / "shared host"
            target = host / "skills"
            foreign = ["agent-browser", *(f"other-{i}" for i in range(82))]
            for name in [*foreign, "gh-axi"]:
                path = target / name
                path.mkdir(parents=True)
                (path / "SKILL.md").write_text(f"Independent {name}\n", encoding="utf-8")
            (host / ".skill-lock.json").write_text(
                json.dumps({"inventory": ["skills/simplify/", "skills/agent-browser/"]}), encoding="utf-8",
            )
            catalog = azhou_hub.canonical_skills()
            self.assertIn("super-gh-axi", catalog)
            for name in catalog:
                code, result = self._json_main([
                    "setup", "--target", str(target), "--skill", name, "--mode", "copy", "--managed", "--apply", "--json",
                ])
                self.assertEqual(0, code, result)
                self.assertTrue(result["applied"], name)

            def doctor(root: Path | None, status: str, migration: str) -> str:
                args = ["doctor", "--target", str(target), "--json"]
                if root is not None:
                    args.extend(["--host-root", str(root)])
                before = self._host_tree_snapshot(host)
                code, report = self._json_main(args)
                self.assertTrue(before == self._host_tree_snapshot(host), "Doctor changed the shared root")
                self.assertEqual(int(status == "unhealthy"), code, report)
                self.assertEqual(status, report["status"], report)
                checks = {item["name"]: item for item in report["checks"]}
                receipts = checks["target:hub-receipts"]
                self.assertEqual("pass", receipts["status"], receipts)
                self.assertIn(f"{len(catalog)} checkout-managed receipt(s) verified", receipts["details"])
                for skill in catalog:
                    self.assertEqual("pass", checks[f"target:{skill}"]["status"], skill)
                self.assertEqual(migration, checks["host_migration"]["status"])
                return checks["host_migration"]["details"]

            details = doctor(host, "healthy", "pass")
            self.assertEqual(len(foreign), details.count("foreign skill:"))
            self.assertIn("old-name match: gh-axi", details)
            self.assertIn("ownership not verified", details)
            self.assertNotIn("residual install:", details)
            self.assertNotIn(".skill-lock.json", details)
            self.assertIn("directory containing skills/", doctor(target, "degraded", "warn"))
            doctor(None, "healthy", "skip")

            missing = host.parent / "another root" / "skills" / "gh-axi"
            (host / "settings.json").write_text(
                json.dumps({"hooks": {"SessionStart": [{"command": f'open "{missing / "SKILL.md"}"'}]}}),
                encoding="utf-8",
            )
            self.assertIn(f"missing skill directory reference: settings.json: {missing}", doctor(host, "unhealthy", "fail"))
            missing.mkdir(parents=True)
            (missing / "SKILL.md").write_text("Independent gh-axi\n", encoding="utf-8")
            doctor(host, "healthy", "pass")

    def test_doctor_does_not_guess_the_target_inside_a_quoted_shell_program(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, _, _ = self._fixture_repo(directory)
            host = Path(directory) / "host"
            (host / "skills").mkdir(parents=True)
            skill_dir = Path(directory) / "external" / "skills" / "tdd"
            skill_dir.mkdir(parents=True)
            command = f'sh -c "/bin/cat {skill_dir / "SKILL.md"}"'
            (host / "settings.json").write_text(
                json.dumps({"hooks": {"SessionStart": [{"command": command}]}}), encoding="utf-8",
            )
            for exists in (True, False):
                with self.subTest(exists=exists):
                    if not exists:
                        skill_dir.rmdir()
                    status, details = azhou_hub._doctor_host_migration(root, host)
                    self.assertEqual("warn", status, details)
                    self.assertIn("ambiguous skill directory reference: settings.json", details)
                    self.assertNotIn("missing skill directory reference", details)

    def test_doctor_distinguishes_quoted_path_punctuation_from_nested_programs(self) -> None:
        for text, expected in (
            ('sh -c "/bin/cat /srv/a,b/skills/tdd/run"', (None, True)),
            ('sh -c "cat /srv/a,b/skills/tdd/run"', (None, True)),
            ('cat "/srv/a=/b/skills/tdd/run"', (Path("/srv/a=/b/skills/tdd"), False)),
            ('cat /srv/a,b/skills/tdd/run', (Path("/srv/a,b/skills/tdd"), False)),
        ):
            with self.subTest(text=text):
                match = azhou_hub.HOST_SKILL_PATH_PATTERN.search(text)
                self.assertIsNotNone(match)
                self.assertEqual(expected, azhou_hub._referenced_skill_directory(text, match))

    def test_doctor_skill_path_respects_shell_command_separators(self) -> None:
        for separator in (";", "&&", "|"):
            with self.subTest(separator=separator):
                text = f"cd /tmp{separator}/srv/skills/tdd/run"
                match = azhou_hub.HOST_SKILL_PATH_PATTERN.search(text)
                self.assertIsNotNone(match)
                self.assertEqual((Path("/srv/skills/tdd"), False), azhou_hub._referenced_skill_directory(text, match))

    def test_doctor_host_migration_judges_absolute_references_by_their_target(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, _, _ = self._fixture_repo(directory)
            shared_root = Path(directory) / "shared space"
            (shared_root / "skills" / "tdd" / "scripts").mkdir(parents=True)
            (shared_root / "skills" / "tdd" / "scripts" / "notice.py").write_text("print('hi')\n", encoding="utf-8")
            host = Path(directory) / "host"
            (host / "skills").mkdir(parents=True)
            (host / "settings.json").write_text(
                json.dumps(
                    {
                        "hooks": {
                            "SessionStart": [
                                {"command": f'python "{shared_root / "skills" / "other" / "scripts" / "other.py"}"'},
                                {"command": f'python "{shared_root / "skills" / "tdd" / "scripts" / "notice.py"}"'},
                            ]
                        }
                    }
                ),
                encoding="utf-8",
            )
            (shared_root / "skills" / "other" / "scripts").mkdir(parents=True)
            (shared_root / "skills" / "other" / "scripts" / "other.py").write_text("print('ok')\n", encoding="utf-8")
            hook = shared_root / "skills" / "tdd" / "scripts" / "notice.py"
            (host / "config.toml").write_text(
                f"""pre_compact_command = 'python "{hook}"'\n""", encoding="utf-8",
            )

            report = azhou_hub.run_doctor(root=root, target=None, skills=[], run_verification=False, host_root=host)

            check = next(item for item in report["checks"] if item["name"] == "host_migration")
            self.assertEqual("pass", check["status"])
            self.assertNotIn("missing skill directory reference: ", check["details"])
            self.assertTrue(report["valid"])

            shared_root.rename(Path(directory) / "shared-gone")
            stale = azhou_hub.run_doctor(root=root, target=None, skills=[], run_verification=False, host_root=host)
            stale_check = next(item for item in stale["checks"] if item["name"] == "host_migration")
            self.assertEqual("fail", stale_check["status"])
            self.assertIn(f"missing skill directory reference: config.toml: {shared_root / 'skills' / 'tdd'}", stale_check["details"])
            self.assertFalse(stale["valid"])

    def test_doctor_host_migration_still_flags_dead_foreign_references(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, _, _ = self._fixture_repo(directory)
            host = Path(directory) / "host"
            (host / "skills").mkdir(parents=True)
            (host / "settings.json").write_text(
                json.dumps({"hooks": {"SessionEnd": [{"command": f"python {host}/skills/gone/scripts/x.py"}]}}),
                encoding="utf-8",
            )

            report = azhou_hub.run_doctor(root=root, target=None, skills=[], run_verification=False, host_root=host)

            check = next(item for item in report["checks"] if item["name"] == "host_migration")
            self.assertEqual("fail", check["status"])
            self.assertIn(f"missing skill directory reference: settings.json: {host / 'skills' / 'gone'}", check["details"])
            self.assertFalse(report["valid"])

    def test_known_renames_match_the_host_migration_doc(self) -> None:
        doc = (ROOT / "skills" / "super-azhou-doctor" / "references" / "host-migration.md").read_text(encoding="utf-8")
        table_rows = {
            match.group(1).strip(): match.group(2).strip()
            for match in re.finditer(r"^\| ([a-z0-9-]+) \| (super-[a-z0-9-]+) \|$", doc, re.MULTILINE)
        }
        self.assertEqual(azhou_hub.KNOWN_RENAMES, table_rows)

    def test_doctor_cli_forwards_host_root_and_fails_on_stale_paths(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, host = self._stale_host_fixture(Path(directory))

            result, payload = self._json_main(["doctor", "--host-root", str(host), "--json"], root=root)

            self.assertEqual(1, result)
            check = next(item for item in payload["checks"] if item["name"] == "host_migration")
            self.assertEqual("fail", check["status"])
            self.assertIn("non-canonical skill reference with an existing target: settings.json: skills/llm-wiki/", check["details"])

    def test_doctor_host_migration_passes_on_clean_host(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, source, _ = self._fixture_repo(directory)
            host = Path(directory) / "host"
            (host / "skills").mkdir(parents=True)
            (host / "skills" / "sample").symlink_to(source, target_is_directory=True)
            (host / "settings.json").write_text(
                json.dumps({"hooks": {"SessionStart": [{"command": f"python {host}/skills/sample/scripts/sample.py"}]}}),
                encoding="utf-8",
            )

            report = azhou_hub.run_doctor(root=root, target=None, skills=[], run_verification=False, host_root=host)

            check = next(item for item in report["checks"] if item["name"] == "host_migration")
            self.assertEqual("pass", check["status"])
            self.assertIn("no missing non-canonical skill directories referenced", check["details"])
            self.assertTrue(report["valid"])

    def test_doctor_host_migration_edge_cases(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, _, _ = self._fixture_repo(directory)
            empty_host = Path(directory) / "empty"
            empty_host.mkdir()
            report = azhou_hub.run_doctor(root=root, target=None, skills=[], run_verification=False, host_root=empty_host)
            check = next(item for item in report["checks"] if item["name"] == "host_migration")
            self.assertEqual("warn", check["status"])
            self.assertIn("nothing scanned", check["details"])

            residual_only = Path(directory) / "residual"
            (residual_only / "skills").mkdir(parents=True)
            (residual_only / "skills" / "llm-wiki").mkdir()
            report = azhou_hub.run_doctor(root=root, target=None, skills=[], run_verification=False, host_root=residual_only)
            check = next(item for item in report["checks"] if item["name"] == "host_migration")
            self.assertEqual("pass", check["status"])
            self.assertIn("old-name match: llm-wiki (directory copy; ownership not verified)", check["details"])
            self.assertTrue(report["valid"])

            not_a_directory = Path(directory) / "blocked"
            not_a_directory.write_text("not a directory\n", encoding="utf-8")
            report = azhou_hub.run_doctor(root=root, target=None, skills=[], run_verification=False, host_root=not_a_directory)
            check = next(item for item in report["checks"] if item["name"] == "host_migration")
            self.assertEqual("fail", check["status"])
            self.assertIn("host root is not a directory", check["details"])

            report = azhou_hub.run_doctor(root=root, target=None, skills=[], run_verification=False)
            check = next(item for item in report["checks"] if item["name"] == "host_migration")
            self.assertEqual("skip", check["status"])
            self.assertEqual("no --host-root supplied", check["details"])

    def test_managed_dry_run_writes_no_target_or_receipt(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, _, target = self._fixture_repo(directory)
            receipt = target / ".azhou/hub" / "receipts" / "sample.json"
            result, payload = self._json_main(["setup", "--managed", "--receipt", str(receipt), "--skill", "sample", "--target", str(target), "--json"], root=root)
            self.assertEqual(0, result)
            self.assertEqual("dry_run", payload["status"])
            self.assertFalse(target.exists())
            self.assertFalse(receipt.exists())

    def test_setup_apply_requires_plan_id_without_side_effects(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, _, target = self._fixture_repo(directory)
            result, payload = self._json_main(
                ["setup", "--skill", "sample", "--target", str(target), "--apply", "--json"],
                root=root,
                auto_plan=False,
            )
            self.assertEqual(1, result)
            self.assertIn("plan-id", payload["error"])
            self.assertFalse(target.exists())

    def test_setup_rejects_source_drift_after_review(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, source, target = self._fixture_repo(directory)
            _, planned = self._json_main(
                ["setup", "--skill", "sample", "--target", str(target), "--mode", "copy", "--json"],
                root=root,
            )
            source.joinpath("SKILL.md").write_text("changed\n", encoding="utf-8")
            result, payload = self._json_main(
                ["setup", "--skill", "sample", "--target", str(target), "--mode", "copy", "--apply", "--plan-id", planned["planId"], "--json"],
                root=root,
            )
            self.assertEqual(1, result)
            self.assertIn("plan changed", payload["error"])
            self.assertFalse((target / "sample").exists())

    def test_setup_python_api_requires_plan_id(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, _, target = self._fixture_repo(directory)
            payload = azhou_hub.setup_skills(root=root, target=target, skills=["sample"], mode="copy", dry_run=False)
            self.assertEqual("fail", payload["status"])
            self.assertIn("plan-id", payload["error"])
            self.assertFalse(target.exists())

    def test_setup_plan_id_is_deterministic(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, _, target = self._fixture_repo(directory)
            first = azhou_hub.setup_skills(root=root, target=target, skills=["sample"], mode="copy", dry_run=True)
            second = azhou_hub.setup_skills(root=root, target=target, skills=["sample"], mode="copy", dry_run=True)
            self.assertEqual(first["planId"], second["planId"])

    def test_published_command_lines_match_the_real_parsers(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, _, target = self._fixture_repo(directory)
            receipt = target / ".azhou" / "hub" / "receipts" / "sample.json"
            parser = azhou_hub.build_parser(root)
            for command in (
                ["setup", "--skill", "sample", "--target", str(target), "--mode", "link", "--json"],
                ["setup", "--skill", "sample", "--target", str(target), "--mode", "link", "--apply", "--plan-id", "reviewed", "--json"],
                ["repair", "--receipt", str(receipt), "--target", str(target), "--json"],
                ["repair", "--receipt", str(receipt), "--target", str(target), "--apply", "--json"],
                ["migrate", "--receipt", str(receipt), "--target", str(target), "--mode", "copy", "--apply", "--json"],
                ["uninstall", "--receipt", str(receipt), "--target", str(target), "--apply", "--json"],
            ):
                parser.parse_args(command)
            for command in (
                ["repair", "--receipt", str(receipt), "--target", str(target), "--apply", "--plan-id", "reviewed"],
                ["migrate", "--receipt", str(receipt), "--target", str(target), "--mode", "copy", "--apply", "--plan-id", "reviewed"],
                ["uninstall", "--receipt", str(receipt), "--target", str(target), "--apply", "--plan-id", "reviewed"],
            ):
                with self.subTest(command=command[0]):
                    with self.assertRaises(SystemExit):
                        parser.parse_args(command)
            parser.parse_args(["migrate-receipts", "--target", str(target), "--plan-id", "reviewed", "--json"])

    def test_setup_rolls_back_safely_when_source_drifts_during_copy(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, source, target = self._fixture_repo(directory)
            preview = azhou_hub.setup_skills(root=root, target=target, skills=["sample"], mode="copy", dry_run=True)
            original_copy = azhou_hub._copy_package

            def copy_then_drift(source_path: Path, destination: Path) -> None:
                original_copy(source_path, destination)
                source.joinpath("SKILL.md").write_text("drifted\n", encoding="utf-8")

            with mock.patch("scripts.azhou_hub._copy_package", side_effect=copy_then_drift):
                payload = azhou_hub.setup_skills(root=root, target=target, skills=["sample"], mode="copy", dry_run=False, plan_id=preview["planId"])
            self.assertEqual("rolled_back", payload["status"])
            self.assertFalse((target / "sample").exists())

    def test_managed_setup_reports_failed_operation_and_full_path(self) -> None:
        for step in ("create staging subdirectory", "copy into staging file", "publish staged skill", "publish managed receipt"):
            with self.subTest(step=step), tempfile.TemporaryDirectory() as directory, chdir(directory):
                root, source, target = self._fixture_repo(directory)
                (source / "nested").mkdir()
                (source / "nested" / "notes.md").write_text("notes\n", encoding="utf-8")
                target = target / "shared harness with spaces"
                receipt = target / ".azhou" / "hub" / "receipts" / "sample.json"
                argv = ["setup", "--target", str(target), "--mode", "copy", "--skill", "sample", "--managed"]
                if step == "publish managed receipt":
                    argv += ["--receipt", str(receipt.relative_to(directory))]
                _, preview = self._json_main([*argv, "--json"], root=root)
                apply = [*argv, "--apply", "--plan-id", preview["planId"]]
                seen = []

                def deny(_source, path=None, **_kwargs):
                    seen.append(str(path or _source))
                    raise PermissionError(errno.EACCES, "Access is denied")

                def deny_receipt(path, _receipt):
                    seen.append(preview["planned_receipt"])
                    raise PermissionError(errno.EACCES, "Access is denied")

                actual_mkdir = Path.mkdir

                def maybe_deny_mkdir(path, *args, **kwargs):
                    if path.name == "nested" and path.parent.name.startswith(".sample.stage-"):
                        deny(path)
                    return actual_mkdir(path, *args, **kwargs)

                with ExitStack() as stack:
                    if step == "create staging subdirectory":
                        stack.enter_context(mock.patch.object(Path, "mkdir", autospec=True, side_effect=maybe_deny_mkdir))
                    elif step == "copy into staging file":
                        stack.enter_context(mock.patch.object(shutil, "copy2", side_effect=deny))
                    elif step == "publish staged skill":
                        stack.enter_context(mock.patch.object(azhou_hub, "_publish_exclusively", side_effect=deny))
                    else:
                        stack.enter_context(mock.patch.object(azhou_hub, "_write_receipt", side_effect=deny_receipt))
                    output = io.StringIO()
                    with redirect_stdout(output):
                        self.assertEqual(1, azhou_hub.main(apply, root=root))
                    result, payload = self._json_main([*apply, "--json"], root=root)

                details = payload.get("error") or payload["skills"][0]["details"]
                self.assertEqual(1, result)
                self.assertEqual("rolled_back", payload["status"])
                self.assertFalse(payload["applied"])
                for rendered, path in ((output.getvalue(), seen[0]), (details, seen[1])):
                    self.assertIn(step, rendered)
                    self.assertIn(path, rendered)
                    self.assertIn("Access is denied", rendered)
                self.assertFalse((target / "sample").exists())
                self.assertFalse(receipt.exists())
                self.assertEqual([], list(target.glob(".sample.stage-*")))

    def test_managed_copy_windows_share_failure_does_not_retry_or_overwrite(self) -> None:
        for code, scenario in ((5, "transient"), (5, "permanent"), (32, "permanent"), (33, "competitor")):
            with self.subTest(code=code, scenario=scenario), tempfile.TemporaryDirectory() as directory, chdir(directory):
                root, _, target = self._fixture_repo(directory)
                argv = ["setup", "--target", str(target), "--mode", "copy", "--skill", "sample", "--managed", "--json"]
                _, preview = self._json_main(argv, root=root)
                apply = [*argv, "--apply", "--plan-id", preview["planId"]]
                destination = target / "sample"
                receipt = Path(preview["planned_receipt"])
                actual_publish = azhou_hub._publish_exclusively
                attempted = []

                def publish(stage, target_path, **kwargs):
                    attempted.append(target_path)
                    if scenario == "transient" and len(attempted) > 1:
                        return actual_publish(stage, target_path, **kwargs)
                    if scenario == "competitor":
                        destination.mkdir()
                        (destination / "unowned.txt").write_text("keep me", encoding="utf-8")
                    denied = PermissionError(errno.EACCES, "simulated Windows deny")
                    denied.winerror = code
                    raise denied

                with mock.patch.object(azhou_hub, "_publish_exclusively", side_effect=publish):
                    rc, failed = self._json_main(apply, root=root)
                self.assertEqual(1, rc)
                self.assertEqual("rolled_back", failed["status"])
                self.assertEqual([destination.resolve()], attempted)
                self.assertFalse(receipt.exists())
                self.assertEqual([], list(target.glob(".sample.stage-*")))
                if scenario == "competitor":
                    self.assertEqual("keep me", (destination / "unowned.txt").read_text(encoding="utf-8"))
                else:
                    self.assertFalse(destination.exists())
                details = failed["skills"][0]["details"]
                self.assertIn(f"WinError {code}", details)
                self.assertIn("No overwrite or automatic retry", details)
                self.assertIn("fresh dry run", details)
                if scenario == "transient":
                    rc, installed = self._json_main(apply, root=root)
                    self.assertEqual(0, rc)
                    self.assertEqual("pass", installed["status"])
                    self.assertTrue(receipt.is_file())

    def test_managed_copy_reports_staging_cleanup_not_confirmed(self) -> None:
        with tempfile.TemporaryDirectory() as directory, chdir(directory):
            root, _, target = self._fixture_repo(directory)
            argv = ["setup", "--target", str(target), "--mode", "copy", "--skill", "sample", "--managed", "--json"]
            _, preview = self._json_main(argv, root=root)
            denied = PermissionError(errno.EACCES, "simulated Windows deny")
            denied.winerror = 5
            with mock.patch.object(azhou_hub, "_publish_exclusively", side_effect=denied), \
                    mock.patch.object(shutil, "rmtree") as remove:
                rc, failed = self._json_main([*argv, "--apply", "--plan-id", preview["planId"]], root=root)
            self.assertEqual(1, rc)
            self.assertEqual("partial", failed["status"])
            self.assertFalse(failed["applied"])
            self.assertFalse(Path(preview["planned_receipt"]).exists())
            self.assertFalse((target / "sample").exists())
            stage, = target.glob(".sample.stage-*")
            remove.assert_called_once_with(stage.resolve(), ignore_errors=True)
            details = failed["skills"][0]["details"]
            self.assertIn("Staging cleanup could not be confirmed", details)
            self.assertIn(str(stage.resolve()), details)
            self.assertIn("Do not reapply", details)

    def test_copy_staging_cleanup_partial_still_rolls_back_previous_install(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, source, target = self._fixture_repo(directory)
            shutil.copytree(source, source.with_name("second"))
            argv = ["setup", "--target", str(target), "--mode", "copy", "--skill", "sample", "--skill", "second", "--json"]
            _, preview = self._json_main(argv, root=root)
            actual_publish = azhou_hub._publish_exclusively
            actual_remove = shutil.rmtree
            denied = PermissionError(errno.EACCES, "simulated Windows deny")
            denied.winerror = 5

            def publish(stage, destination, **kwargs):
                if destination.name == "second":
                    raise denied
                return actual_publish(stage, destination, **kwargs)

            def remove(path, *args, **kwargs):
                if not Path(path).name.startswith(".second.stage-"):
                    return actual_remove(path, *args, **kwargs)

            with mock.patch.object(azhou_hub, "_publish_exclusively", side_effect=publish), \
                    mock.patch.object(shutil, "rmtree", side_effect=remove):
                rc, failed = self._json_main([*argv, "--apply", "--plan-id", preview["planId"]], root=root)
            self.assertEqual(1, rc)
            self.assertEqual("partial", failed["status"])
            self.assertFalse(failed["applied"])
            self.assertEqual(["rolled_back", "error"], [row["status"] for row in failed["skills"]])
            self.assertFalse((target / "sample").exists())
            self.assertFalse((target / "second").exists())
            stage, = target.glob(".second.stage-*")
            self.assertIn(str(stage.resolve()), failed["skills"][1]["details"])
            self.assertIn("Do not reapply", failed["skills"][1]["details"])

    def test_migrate_copy_staging_cleanup_not_confirmed_reports_partial(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, target, receipt = self._managed_fixture(directory)
            old_receipt = receipt.read_bytes()
            destination = target / "sample"
            old_link = os.readlink(destination)
            denied = PermissionError(errno.EACCES, "simulated Windows deny")
            denied.winerror = 5
            actual_remove = shutil.rmtree

            def remove(path, *args, **kwargs):
                if not (Path(path).name.startswith("..sample.migrate-") and ".stage-" in Path(path).name):
                    return actual_remove(path, *args, **kwargs)

            with mock.patch.object(azhou_hub, "_publish_exclusively", side_effect=denied), \
                    mock.patch.object(shutil, "rmtree", side_effect=remove):
                rc, failed = self._json_main(
                    ["migrate", "--receipt", str(receipt), "--target", str(target), "--mode", "copy", "--apply", "--json"],
                    root=root,
                )
            self.assertEqual(1, rc)
            self.assertEqual("partial", failed["status"])
            self.assertTrue(destination.is_symlink())
            self.assertEqual(old_link, os.readlink(destination))
            self.assertEqual(old_receipt, receipt.read_bytes())
            stage, = target.glob("..sample.migrate-*.stage-*")
            self.assertIn(str(stage.resolve()), failed["error"])
            self.assertIn("do not automatically delete or retry", failed["error"])

    def test_copy_staging_cleanup_unreadable_reports_partial(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, _, target = self._fixture_repo(directory)
            argv = ["setup", "--target", str(target), "--mode", "copy", "--skill", "sample", "--managed", "--json"]
            _, preview = self._json_main(argv, root=root)
            actual_lstat = Path.lstat
            denied = PermissionError(errno.EACCES, "simulated Windows deny")
            denied.winerror = 32

            def lstat(path, *args, **kwargs):
                if path.name.startswith(".sample.stage-"):
                    raise PermissionError(errno.EACCES, "simulated unreadable staging path")
                return actual_lstat(path, *args, **kwargs)

            with mock.patch.object(azhou_hub, "_publish_exclusively", side_effect=denied), \
                    mock.patch.object(Path, "lstat", autospec=True, side_effect=lstat):
                rc, failed = self._json_main([*argv, "--apply", "--plan-id", preview["planId"]], root=root)
            self.assertEqual(1, rc)
            self.assertEqual("partial", failed["status"])
            self.assertFalse(failed["applied"])
            self.assertFalse((target / "sample").exists())
            self.assertFalse(Path(preview["planned_receipt"]).exists())
            self.assertIn("Staging cleanup could not be confirmed", failed["skills"][0]["details"])

    @unittest.skipUnless(os.name == "nt", "requires a real Windows directory handle")
    def test_managed_copy_windows_native_lock_releases_before_explicit_retry(self) -> None:
        with tempfile.TemporaryDirectory() as directory, chdir(directory):
            root, _, target = self._fixture_repo(directory)
            argv = ["setup", "--target", str(target), "--mode", "copy", "--skill", "sample", "--managed", "--json"]
            _, preview = self._json_main(argv, root=root)
            apply = [*argv, "--apply", "--plan-id", preview["planId"]]
            actual_publish = azhou_hub._publish_exclusively

            def lock_stage_then_publish(stage, destination, **kwargs):
                with azhou_windows_path_guard.PathGuard() as guard:
                    guard.hold(stage, directory=True)
                    actual_publish(stage, destination, **kwargs)

            with mock.patch.object(azhou_hub, "_publish_exclusively", side_effect=lock_stage_then_publish) as publish:
                rc, failed = self._json_main(apply, root=root)
            self.assertEqual(1, rc)
            self.assertEqual("rolled_back", failed["status"])
            self.assertRegex(failed["skills"][0]["details"], r"publish staged skill .*WinError (5|32|33)")
            self.assertEqual(1, publish.call_count)
            self.assertFalse((target / "sample").exists())
            self.assertFalse(Path(preview["planned_receipt"]).exists())
            self.assertEqual([], list(target.glob(".sample.stage-*")))
            _, fresh = self._json_main(argv, root=root)
            self.assertEqual(preview["planId"], fresh["planId"])
            rc, installed = self._json_main(apply, root=root)
            self.assertEqual(0, rc)
            self.assertEqual("pass", installed["status"])
            self.assertTrue(Path(preview["planned_receipt"]).is_file())

    @unittest.skipUnless(os.name == "nt", "requires a real Windows directory handle")
    def test_managed_copy_windows_native_persistent_lock_reports_partial(self) -> None:
        with tempfile.TemporaryDirectory() as directory, chdir(directory):
            root, _, target = self._fixture_repo(directory)
            argv = ["setup", "--target", str(target), "--mode", "copy", "--skill", "sample", "--managed", "--json"]
            _, preview = self._json_main(argv, root=root)
            apply = [*argv, "--apply", "--plan-id", preview["planId"]]
            actual_publish = azhou_hub._publish_exclusively

            with azhou_windows_path_guard.PathGuard() as guard:
                def lock_stage_then_publish(stage, destination, **kwargs):
                    guard.hold(stage, directory=True)
                    actual_publish(stage, destination, **kwargs)

                with mock.patch.object(azhou_hub, "_publish_exclusively", side_effect=lock_stage_then_publish) as publish:
                    rc, failed = self._json_main(apply, root=root)
                self.assertEqual(1, rc)
                self.assertEqual("partial", failed["status"])
                self.assertFalse(failed["applied"])
                self.assertEqual(1, publish.call_count)
                self.assertFalse((target / "sample").exists())
                self.assertFalse(Path(preview["planned_receipt"]).exists())
                stage, = target.glob(".sample.stage-*")
                self.assertTrue(stage.is_dir())
                details = failed["skills"][0]["details"]
                self.assertRegex(details, r"publish staged skill .*WinError (5|32|33)")
                self.assertIn("Staging cleanup could not be confirmed", details)
                self.assertIn(str(stage.resolve()), details)
                self.assertIn("Do not reapply", details)

    def test_setup_preserves_directory_created_during_copy(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, _, target = self._fixture_repo(directory)
            preview = azhou_hub.setup_skills(root=root, target=target, skills=["sample"], mode="copy", dry_run=True)
            original_copy = shutil.copy2
            external_identity = None

            def copy_and_create_destination(*args, **kwargs):
                nonlocal external_identity
                result = original_copy(*args, **kwargs)
                destination = target / "sample"
                if external_identity is None:
                    destination.mkdir()
                    external_identity = azhou_hub._path_identity(destination)
                return result

            with mock.patch.object(azhou_hub.shutil, "copy2", side_effect=copy_and_create_destination):
                payload = azhou_hub.setup_skills(root=root, target=target, skills=["sample"], mode="copy", dry_run=False, plan_id=preview["planId"])

            self.assertEqual("rolled_back", payload["status"])
            self.assertEqual(external_identity, azhou_hub._path_identity(target / "sample"))
            self.assertEqual([], list((target / "sample").iterdir()))
            self.assertEqual([], list(target.glob(".sample.stage-*")))

    @unittest.skipIf(os.name == "nt", "Windows uses the native no-replace rename")
    def test_setup_fails_closed_when_exclusive_publication_is_unavailable(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, _, target = self._fixture_repo(directory)
            preview = azhou_hub.setup_skills(root=root, target=target, skills=["sample"], mode="copy", dry_run=True)
            with mock.patch.object(azhou_runtime_state.ctypes, "CDLL", return_value=object()):
                payload = azhou_hub.setup_skills(root=root, target=target, skills=["sample"], mode="copy", dry_run=False, plan_id=preview["planId"])
            self.assertEqual("rolled_back", payload["status"])
            self.assertIn("publication is unavailable", payload["skills"][0]["details"])
            self.assertFalse((target / "sample").exists())
            self.assertEqual([], list(target.glob(".sample.stage-*")))

    def test_setup_published_copy_without_proof_reports_partial(self) -> None:
        for failure in ("identity", "digest"):
            with self.subTest(failure=failure), tempfile.TemporaryDirectory() as directory:
                root, _, target = self._fixture_repo(directory)
                destination = target.resolve() / "sample"
                argv = ["setup", "--target", str(target), "--mode", "copy", "--skill", "sample", "--managed", "--json"]
                _, preview = self._json_main(argv, root=root)
                actual_identity, actual_digest = azhou_hub._path_identity, azhou_hub.package_digest

                def identity(path, *args, **kwargs):
                    if Path(path) == destination and path.exists():
                        return None
                    return actual_identity(path, *args, **kwargs)

                def digest(path, *args, **kwargs):
                    if Path(path) == destination and path.exists():
                        raise PermissionError(errno.EACCES, "cannot inspect published copy")
                    return actual_digest(path, *args, **kwargs)

                seam = mock.patch.object(azhou_hub, "_path_identity", side_effect=identity) if failure == "identity" \
                    else mock.patch.object(azhou_hub, "package_digest", side_effect=digest)
                with seam:
                    rc, failed = self._json_main([*argv, "--apply", "--plan-id", preview["planId"]], root=root)
                self.assertEqual(1, rc)
                self.assertEqual("partial", failed["status"])
                self.assertFalse(failed["applied"])
                self.assertFalse(Path(preview["planned_receipt"]).exists())
                self.assertEqual("sample\n", (destination / "SKILL.md").read_text(encoding="utf-8"))
                self.assertEqual([], list(target.glob(".sample.stage-*")))
                self.assertIn(str(destination), failed["skills"][0]["details"])
                self.assertIn("do not automatically delete or retry", failed["skills"][0]["details"])

    def test_setup_preserves_target_when_copy_proof_seam_is_mutated(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, source, target = self._fixture_repo(directory)
            preview = azhou_hub.setup_skills(root=root, target=target, skills=["sample"], mode="copy", dry_run=True)
            original_digest = azhou_hub.package_digest
            calls = 0

            def digest_then_mutate(path: Path) -> str:
                nonlocal calls
                calls += 1
                value = original_digest(path)
                if calls == 2:
                    installed = target / "sample"
                    installed.joinpath("SKILL.md").write_text("user-owned\n", encoding="utf-8")
                    source.joinpath("SKILL.md").write_text("drifted\n", encoding="utf-8")
                return value

            with mock.patch("scripts.azhou_hub.package_digest", side_effect=digest_then_mutate):
                payload = azhou_hub.setup_skills(root=root, target=target, skills=["sample"], mode="copy", dry_run=False, plan_id=preview["planId"])
            self.assertEqual("partial", payload["status"])
            self.assertEqual("user-owned\n", (target / "sample/SKILL.md").read_text(encoding="utf-8"))

    def test_setup_multiskill_source_drift_cannot_return_pass(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, source, target = self._fixture_repo(directory)
            second = root / "skills" / "second"
            second.mkdir()
            second.joinpath("SKILL.md").write_text("second\n", encoding="utf-8")
            preview = azhou_hub.setup_skills(root=root, target=target, skills=["sample", "second"], mode="copy", dry_run=True)
            original_copy = azhou_hub._copy_package
            calls = 0

            def copy_then_drift(source_path: Path, destination: Path) -> None:
                nonlocal calls
                calls += 1
                if calls == 2:
                    source.joinpath("SKILL.md").write_text("drifted\n", encoding="utf-8")
                original_copy(source_path, destination)

            with mock.patch("scripts.azhou_hub._copy_package", side_effect=copy_then_drift):
                payload = azhou_hub.setup_skills(root=root, target=target, skills=["sample", "second"], mode="copy", dry_run=False, plan_id=preview["planId"])
            self.assertEqual("rolled_back", payload["status"])
            self.assertFalse((target / "sample").exists())
            self.assertFalse((target / "second").exists())
            self.assertEqual(preview["planId"], payload["planId"])

    def test_setup_preserves_target_when_receipt_failure_mutates_destination(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, _, target = self._fixture_repo(directory)
            receipt = target / ".azhou/hub/receipts/sample.json"
            preview = azhou_hub.setup_skills(root=root, target=target, skills=["sample"], mode="copy", dry_run=True, receipt_path=receipt)

            def write_and_mutate(_path: Path, _receipt: dict) -> None:
                installed = target / "sample"
                shutil.rmtree(installed)
                installed.mkdir()
                installed.joinpath("SKILL.md").write_text("user-owned\n", encoding="utf-8")
                raise OSError("injected receipt failure")

            with mock.patch("scripts.azhou_hub._write_receipt", side_effect=write_and_mutate):
                payload = azhou_hub.setup_skills(root=root, target=target, skills=["sample"], mode="copy", dry_run=False, receipt_path=receipt, plan_id=preview["planId"])
            self.assertEqual("partial", payload["status"])
            self.assertEqual("user-owned\n", (target / "sample/SKILL.md").read_text(encoding="utf-8"))
            self.assertEqual("left_in_place", payload["skills"][0]["status"])
            self.assertIn("left in place because it changed or could not be removed", payload["skills"][0]["details"])
            self.assertIn("do not automatically delete or retry.", payload["skills"][0]["details"])
            self.assertIn("Some installed skills could not be removed and are left in place", payload["error"])
            self.assertNotIn("run this command again", payload["error"])
            shown = io.StringIO()
            with redirect_stdout(shown):
                azhou_hub._print_setup(payload)
            self.assertIn("[LEFT_IN_PLACE] sample:", shown.getvalue())
            self.assertNotIn("[INSTALLED]", shown.getvalue())

    def test_setup_plan_binds_absolute_canonical_source_root(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, source, target = self._fixture_repo(directory)
            alternate = Path(directory) / "alternate"
            shutil.copytree(root / "skills", alternate / "skills")
            _, first = self._json_main(["setup", "--skill", "sample", "--target", str(target), "--json"], root=root)
            _, second = self._json_main(["setup", "--skill", "sample", "--target", str(target), "--json"], root=alternate)
            self.assertEqual((source / "SKILL.md").read_bytes(), (alternate / "skills/sample/SKILL.md").read_bytes())
            self.assertNotEqual(first["planId"], second["planId"])

    def test_setup_rejects_reviewed_plan_from_alternate_root(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, _, target = self._fixture_repo(directory)
            alternate = Path(directory) / "alternate"
            shutil.copytree(root / "skills", alternate / "skills")
            _, planned = self._json_main(["setup", "--skill", "sample", "--target", str(target), "--json"], root=root)
            result, payload = self._json_main(["setup", "--skill", "sample", "--target", str(target), "--apply", "--plan-id", planned["planId"], "--json"], root=alternate)
            self.assertEqual(1, result)
            self.assertIn("plan changed", payload["error"])
            self.assertFalse((target / "sample").exists())

    def test_setup_rejects_destination_change_after_review(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, _, target = self._fixture_repo(directory)
            _, planned = self._json_main(["setup", "--skill", "sample", "--target", str(target), "--json"], root=root)
            target.mkdir()
            (target / "sample").mkdir()
            (target / "sample/SKILL.md").write_text("user-owned\n", encoding="utf-8")
            result, payload = self._json_main(["setup", "--skill", "sample", "--target", str(target), "--apply", "--plan-id", planned["planId"], "--json"], root=root)
            self.assertEqual(1, result)
            self.assertIn("plan changed", payload["error"])
            self.assertEqual("user-owned\n", (target / "sample/SKILL.md").read_text(encoding="utf-8"))

    def test_setup_plan_id_ignores_details_only_changes(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, _, target = self._fixture_repo(directory)
            _, planned = self._json_main(["setup", "--skill", "sample", "--target", str(target), "--json"], root=root)
            original = azhou_hub.inspect_installation
            with mock.patch("scripts.azhou_hub.inspect_installation", side_effect=lambda source, destination, mode: (lambda result: (result[0], "different prose"))(original(source, destination, mode))):
                result, payload = self._json_main(["setup", "--skill", "sample", "--target", str(target), "--apply", "--plan-id", planned["planId"], "--json"], root=root)
            self.assertEqual(0, result, payload)

    def test_managed_apply_writes_atomic_receipt_and_requires_opt_in(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, _, target = self._fixture_repo(directory)
            receipt = target / ".azhou/hub" / "receipts" / "sample.json"
            result, payload = self._json_main(["setup", "--managed", "--receipt", str(receipt), "--skill", "sample", "--target", str(target), "--apply", "--json"], root=root)
            self.assertEqual(0, result)
            self.assertTrue(receipt.is_file())
            receipt_payload = json.loads(receipt.read_text())
            self.assertEqual("azhou-ai-hub.install-receipt.v2", receipt_payload["schema"])
            self.assertEqual({"device", "inode", "mode"}, set(receipt_payload["skills"][0]["installed_identity"]))
            result, payload = self._json_main(["setup", "--receipt", str(receipt), "--skill", "sample", "--target", str(Path(directory) / "other"), "--json"], root=root)
            self.assertEqual(1, result)
            self.assertEqual("fail", payload["status"])

    def test_managed_setup_defaults_to_a_receipt_under_the_explicit_target(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, _, target = self._fixture_repo(directory)
            receipt = azhou_runtime_state.state_path(target, "hub", "receipts", "sample.json")
            command = ["setup", "--managed", "--skill", "sample", "--target", str(target), "--mode", "copy", "--json"]
            result, preview = self._json_main(command, root=root)
            self.assertEqual(0, result, preview)
            self.assertEqual(str(receipt), preview["planned_receipt"])
            self.assertFalse(target.exists())
            _, explicit = self._json_main(command + ["--receipt", str(receipt)], root=root)
            self.assertEqual(preview["planId"], explicit["planId"])
            result, applied = self._json_main(command + ["--apply", "--plan-id", preview["planId"]], root=root)
            self.assertEqual(0, result, applied)
            self.assertEqual(str(receipt), applied["receipt"])
            self.assertTrue(receipt.is_file())

    def test_managed_setup_rejects_a_default_receipt_owned_by_another_skill(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, source, target = self._fixture_repo(directory)
            other = root / "skills" / "second"
            other.mkdir()
            (other / "SKILL.md").write_text("second\n", encoding="utf-8")
            receipt = azhou_runtime_state.state_path(target, "hub", "receipts", "sample.json")
            command = ["setup", "--target", str(target), "--mode", "copy", "--json"]
            result, payload = self._json_main(command + ["--skill", "second", "--managed", "--receipt", str(receipt), "--apply"], root=root)
            self.assertEqual(0, result, payload)
            (target / "sample").mkdir()
            (target / "sample" / "SKILL.md").write_bytes((source / "SKILL.md").read_bytes())
            saved = receipt.read_bytes()

            result, preview = self._json_main(command + ["--skill", "sample", "--managed"], root=root)
            self.assertEqual(1, result, preview)
            self.assertEqual("conflict", preview["skills"][0]["status"])
            self.assertEqual(saved, receipt.read_bytes())
            self.assertTrue((target / "second" / "SKILL.md").is_file())

    def test_setup_help_distinguishes_managed_plans_from_bulk_copies(self) -> None:
        output = io.StringIO()
        with mock.patch.dict(os.environ, COLUMNS="80"), redirect_stdout(output), self.assertRaises(SystemExit) as stopped:
            azhou_hub.main(["setup", "--help"])
        self.assertEqual(0, stopped.exception.code)
        help_text = " ".join(output.getvalue().split())
        self.assertIn("repeat only without --managed", help_text)
        self.assertIn("exactly one --skill per plan", help_text)
        self.assertIn("unmanaged copies", help_text)
        self.assertIn("install --component hub-skills", help_text)

    def test_managed_setup_rejects_multiple_skills_without_writing(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory).resolve() / "skills"
            code, plan = self._json_main([
                "setup", "--target", str(target), "--mode", "copy", "--managed",
                "--skill", "super-arch-doc", "--skill", "super-archify", "--json",
            ])
            self.assertEqual(1, code)
            self.assertIn("separate plan", plan["error"])
            self.assertFalse(plan["applied"])
            self.assertFalse(target.exists())

    def test_setup_text_only_prompts_to_apply_when_there_is_work(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, _, target = self._fixture_repo(directory)
            target = target.with_name("O’Brien's skills")
            command = ["setup", "--target", str(target), "--skill", "sample", "--mode", "copy"]
            preview = io.StringIO()
            with redirect_stdout(preview):
                result = azhou_hub.main(command, root=root)
            self.assertEqual(0, result)
            self.assertFalse(target.exists())
            plan_id = next(line.removeprefix("Plan ID: ") for line in preview.getvalue().splitlines() if line.startswith("Plan ID: "))
            printed = next(line.strip() for line in preview.getvalue().splitlines() if " --apply " in line or " '--apply' " in line)
            if os.name == "nt":
                self.assertTrue(printed.startswith("& "))
                self.assertIn(str(target).replace("'", "''").replace("’", "’’"), printed)
                apply_args = [*command, "--apply", "--plan-id", plan_id]
                powershell = shutil.which("pwsh") or shutil.which("powershell")
                if powershell:
                    script = root / "scripts/azhou_hub.py"
                    script.parent.mkdir(exist_ok=True)
                    script.write_text("import json, sys\nprint(json.dumps(sys.argv[1:]))\n", encoding="utf-8")
                    argv = subprocess.check_output([powershell, "-NoProfile", "-Command", printed], encoding="utf-8")
                    emitted_args = json.loads(argv)
                    parser = azhou_hub.build_parser(root)
                    self.assertEqual(parser.parse_args(apply_args), parser.parse_args(emitted_args))
                    apply_args = emitted_args
            else:
                python, script, *apply_args = shlex.split(printed)
                self.assertEqual(sys.executable, python)
                self.assertEqual(root / "scripts/azhou_hub.py", Path(script))
                self.assertEqual(plan_id, apply_args[-1])
            result, installed = self._json_main([*apply_args, "--json"], root=root, auto_plan=False)
            self.assertEqual(0, result, installed)
            self.assertTrue((target / "sample" / "SKILL.md").is_file())

            preview = io.StringIO()
            with redirect_stdout(preview):
                result = azhou_hub.main(command, root=root)
            self.assertEqual(0, result)
            self.assertIn("The selected skills are already installed. No action needed.", preview.getvalue())
            self.assertNotIn("--apply", preview.getvalue())

    def test_lifecycle_text_explains_uninstall_plan_and_migration_refusal(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, target, receipt = self._managed_fixture(directory, mode="copy")
            common = ["--target", str(target), "--receipt", str(receipt)]
            preview = io.StringIO()
            with redirect_stdout(preview):
                result = azhou_hub.main(["uninstall", *common], root=root)
            self.assertEqual(0, result)
            destination = json.dumps(str(target.resolve() / "sample"), ensure_ascii=False)
            self.assertIn(f"[WILL REMOVE] sample at {destination}", preview.getvalue())
            self.assertIn("No files changed.", preview.getvalue())
            self.assertIn("If they change after this preview, run the preview again.", preview.getvalue())
            self.assertTrue((target / "sample").is_dir())

            preview = io.StringIO()
            with redirect_stdout(preview):
                result = azhou_hub.main(["migrate", *common, "--mode", "link"], root=root)
            self.assertEqual(0, result)
            self.assertIn(f"[PLANNED] sample at {destination}", preview.getvalue())

            (target / "sample/SKILL.md").write_text("user-owned", encoding="utf-8")
            refused = io.StringIO()
            with redirect_stdout(refused):
                result = azhou_hub.main(["migrate", *common, "--mode", "link", "--apply"], root=root)
            self.assertEqual(1, result)
            self.assertIn("managed copy digest differs", refused.getvalue())
            self.assertEqual("user-owned", (target / "sample/SKILL.md").read_text(encoding="utf-8"))

    def test_uninstall_text_only_prompt_to_record_an_active_receipt(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, target, receipt = self._managed_fixture(directory, mode="copy")
            shutil.rmtree(target / "sample")
            command = ["uninstall", "--target", str(target), "--receipt", str(receipt)]

            pending = io.StringIO()
            with redirect_stdout(pending):
                self.assertEqual(0, azhou_hub.main(command, root=root))
            self.assertIn("Run with --apply to record the uninstall.", pending.getvalue())

            result, applied = self._json_main([*command, "--apply", "--json"], root=root)
            self.assertEqual(0, result, applied)
            finished = io.StringIO()
            with redirect_stdout(finished):
                self.assertEqual(0, azhou_hub.main(command, root=root))
            self.assertIn("No action needed.", finished.getvalue())
            self.assertNotIn("--apply", finished.getvalue())

    def test_legacy_receipts_require_explicit_reviewed_namespace_migration(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, target, current_receipt = self._managed_fixture(directory, mode="copy")
            legacy_receipt = target / ".azhou-ai-hub" / "receipts" / "sample.json"
            legacy_receipt.parent.mkdir(parents=True)
            shutil.copy2(current_receipt, legacy_receipt)
            shutil.rmtree(target / ".azhou")

            result, planned = self._json_main(
                ["migrate-receipts", "--target", str(target), "--json"],
                root=root,
            )
            self.assertEqual(0, result, planned)
            self.assertEqual("planned", planned["status"])
            preview = io.StringIO()
            with redirect_stdout(preview):
                result = azhou_hub.main(["migrate-receipts", "--target", str(target)], root=root)
            self.assertEqual(0, result)
            self.assertIn(legacy_receipt.parent.resolve().as_posix(), preview.getvalue())
            self.assertIn(f"--apply --plan-id {planned['planId']}", preview.getvalue())
            self.assertTrue(legacy_receipt.is_file())
            self.assertFalse(current_receipt.exists())

            result, migrated = self._json_main(
                [
                    "migrate-receipts",
                    "--target",
                    str(target),
                    "--apply",
                    "--plan-id",
                    planned["planId"],
                    "--json",
                ],
                root=root,
            )
            self.assertEqual(0, result, migrated)
            self.assertEqual("migrated", migrated["status"])
            self.assertTrue(legacy_receipt.is_file())
            self.assertTrue(current_receipt.is_file())

            result, repeated = self._json_main(
                [
                    "migrate-receipts",
                    "--target",
                    str(target),
                    "--apply",
                    "--plan-id",
                    planned["planId"],
                    "--json",
                ],
                root=root,
            )
            self.assertEqual(0, result, repeated)
            self.assertEqual("already-current", repeated["status"])

    def test_migrate_receipts_with_no_legacy_directory_is_a_clean_no_op(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, _, target = self._fixture_repo(directory)
            target.mkdir()
            result, payload = self._json_main(
                ["migrate-receipts", "--target", str(target), "--json"],
                root=root,
            )
            self.assertEqual(0, result, payload)
            self.assertEqual("nothing-to-migrate", payload["status"])
            self.assertFalse(payload["applied"])
            self.assertEqual("nothing to migrate", payload["message"])
            self.assertFalse((target / ".azhou-ai-hub").exists())

            stream = io.StringIO()
            with redirect_stdout(stream):
                code = azhou_hub.main(
                    ["migrate-receipts", "--target", str(target), "--apply", "--plan-id", "unused"],
                    root=root,
                )
            self.assertEqual(0, code)
            self.assertEqual("nothing to migrate", stream.getvalue().strip())

    def test_receipt_write_failure_rolls_back_managed_install(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, _, target = self._fixture_repo(directory)
            receipt = target / ".azhou/hub" / "receipts" / "sample.json"
            with mock.patch("scripts.azhou_hub._write_receipt", side_effect=OSError("disk full")):
                result, payload = self._json_main(["setup", "--managed", "--receipt", str(receipt), "--skill", "sample", "--target", str(target), "--apply", "--json"], root=root)
            self.assertEqual(1, result)
            self.assertEqual("rolled_back", payload["status"])
            self.assertFalse((target / "sample").exists() or (target / "sample").is_symlink())

    def test_managed_setup_refuses_receiptless_adoption_and_preserves_valid_receipt(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, source, target = self._fixture_repo(directory)
            target.mkdir()
            destination = target / "sample"
            destination.symlink_to(source, target_is_directory=True)
            link = os.readlink(destination)
            receipt = target / ".azhou/hub" / "receipts" / "sample.json"
            argv = ["setup", "--managed", "--receipt", str(receipt), "--skill", "sample",
                    "--target", str(target), "--json"]

            result, payload = self._json_main([*argv, "--mode", "link", "--apply"], root=root)
            self.assertEqual(1, result)
            self.assertIn("cannot adopt", payload["skills"][0]["details"])
            self.assertFalse(receipt.exists())
            self.assertEqual(link, os.readlink(destination))

            with mock.patch.object(azhou_hub.sys, "platform", "win32"):
                result, blocked_copy = self._json_main(argv, root=root)
            self.assertNotEqual(0, result)
            self.assertEqual("copy", blocked_copy["mode"])
            self.assertIn(blocked_copy["skills"][0]["status"], {"conflict", "conflict-same-source"})
            self.assertFalse(blocked_copy["applied"])
            self.assertFalse(receipt.exists())
            self.assertEqual(link, os.readlink(destination))

            destination.unlink()
            result, installed = self._json_main([*argv, "--mode", "link", "--apply"], root=root)
            self.assertEqual(0, result, installed)
            self.assertEqual(source.resolve(), destination.resolve())
            installed_link = os.readlink(destination)
            original_receipt = receipt.read_bytes()
            self.assertEqual("link", json.loads(original_receipt)["mode"])
            result, current = self._json_main([*argv, "--mode", "link", "--apply"], root=root)
            self.assertEqual(0, result, current)
            self.assertEqual("current", current["skills"][0]["status"])
            self.assertFalse(current["applied"])
            self.assertEqual(original_receipt, receipt.read_bytes())

            with mock.patch.object(azhou_hub.sys, "platform", "win32"):
                result, blocked_copy = self._json_main(argv, root=root)
            self.assertNotEqual(0, result)
            self.assertEqual("copy", blocked_copy["mode"])
            self.assertFalse(blocked_copy["applied"])
            self.assertEqual(original_receipt, receipt.read_bytes())
            self.assertEqual(installed_link, os.readlink(destination))

    def test_managed_receipt_must_be_target_owned_and_dry_run_creates_no_directories(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, _, target = self._fixture_repo(directory)
            outside = Path(directory) / "outside" / "receipt.json"
            result, payload = self._json_main(["setup", "--managed", "--receipt", str(outside), "--skill", "sample", "--target", str(target), "--json"], root=root)
            self.assertEqual(1, result)
            self.assertEqual("fail", payload["status"])
            self.assertFalse(target.exists())
            self.assertFalse(outside.parent.exists())

    def test_managed_receipt_rejects_azhou_or_receipts_symlink(self) -> None:
        for link_part in (".azhou", "receipts"):
            with self.subTest(link_part=link_part), tempfile.TemporaryDirectory() as directory:
                root, _, target = self._fixture_repo(directory)
                target.mkdir()
                anchor = Path(directory) / "anchor"
                anchor.mkdir()
                if link_part == ".azhou":
                    (target / link_part).symlink_to(anchor, target_is_directory=True)
                else:
                    metadata = target / ".azhou/hub"
                    metadata.mkdir(parents=True)
                    (metadata / link_part).symlink_to(anchor, target_is_directory=True)
                receipt = target / ".azhou/hub" / "receipts" / "sample.json"
                result, payload = self._json_main(["setup", "--managed", "--receipt", str(receipt), "--skill", "sample", "--target", str(target), "--json"], root=root)
                self.assertEqual(1, result)
                self.assertEqual("fail", payload["status"])
                self.assertFalse((anchor / "sample.json").exists())

    def test_existing_mutation_lock_blocks_managed_setup_and_lifecycle_apply(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, _, target = self._fixture_repo(directory)
            target.mkdir()
            lock = target / ".azhou/hub" / "mutation.lock"
            lock.mkdir(parents=True)
            receipt = target / ".azhou/hub" / "receipts" / "sample.json"
            result, payload = self._json_main(["setup", "--managed", "--receipt", str(receipt), "--skill", "sample", "--target", str(target), "--apply", "--json"], root=root)
            self.assertEqual(1, result)
            self.assertFalse((target / "sample").exists() or (target / "sample").is_symlink())

            result, payload = self._json_main(["setup", "--skill", "sample", "--target", str(target), "--apply", "--json"], root=root)
            self.assertEqual(1, result)
            self.assertFalse((target / "sample").exists() or (target / "sample").is_symlink())

            lock.rmdir()
            managed_directory = Path(directory) / "managed"
            managed_directory.mkdir()
            root, target, receipt = self._managed_fixture(str(managed_directory), mode="copy")
            shutil.rmtree(target / "sample")
            lock = target / ".azhou/hub" / "mutation.lock"
            lock.mkdir(parents=True)
            result, payload = self._json_main(["repair", "--receipt", str(receipt), "--target", str(target), "--apply", "--json"], root=root)
            self.assertEqual(1, result)
            self.assertFalse((target / "sample").exists())

    def test_invalid_empty_or_multi_skill_receipt_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, target, receipt = self._managed_fixture(directory, mode="copy")
            valid = json.loads(receipt.read_text(encoding="utf-8"))
            for skills in ([], [valid["skills"][0], dict(valid["skills"][0])]):
                with self.subTest(skill_count=len(skills)):
                    forged = dict(valid)
                    forged["skills"] = skills
                    forged["integrity_digest"] = azhou_hub._receipt_digest(forged)
                    receipt.write_text(json.dumps(forged), encoding="utf-8")
                    result, payload = self._json_main(["repair", "--receipt", str(receipt), "--target", str(target), "--json"], root=root)
                    self.assertEqual(1, result)
                    self.assertIn("receipt_invalid", payload["error"])
            receipt.write_text(json.dumps(valid), encoding="utf-8")

            for key in ("target", "source_root"):
                with self.subTest(field=key):
                    forged = dict(valid)
                    forged[key] = 42
                    forged["integrity_digest"] = azhou_hub._receipt_digest(forged)
                    receipt.write_text(json.dumps(forged), encoding="utf-8")
                    result, payload = self._json_main(["repair", "--receipt", str(receipt), "--target", str(target), "--json"], root=root)
                    self.assertEqual(1, result)
                    self.assertIn("receipt_invalid", payload["error"])

    def test_copy_receipt_rejects_symlinked_destination_even_when_digest_matches(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, target, receipt = self._managed_fixture(directory, mode="copy")
            installed = target / "sample"
            shadow = Path(directory) / "shadow"
            shutil.copytree(installed, shadow)
            shutil.rmtree(installed)
            installed.symlink_to(shadow, target_is_directory=True)

            result, payload = self._json_main(
                ["uninstall", "--receipt", str(receipt), "--target", str(target), "--apply", "--json"],
                root=root,
            )
            self.assertEqual(1, result)
            self.assertEqual("fail", payload["status"])
            self.assertTrue(installed.is_symlink())
            self.assertTrue((shadow / "SKILL.md").is_file())

    def test_setup_rollback_failure_reports_partial(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, _, target = self._fixture_repo(directory)
            second = root / "skills" / "second"
            second.mkdir()
            (second / "SKILL.md").write_text("second\n", encoding="utf-8")
            original_copy = azhou_hub._copy_package
            calls = 0

            def copy_then_fail(source: Path, destination: Path) -> None:
                nonlocal calls
                calls += 1
                if calls == 1:
                    original_copy(source, destination)
                    return
                raise OSError("injected install failure")

            with mock.patch("scripts.azhou_hub._copy_package", side_effect=copy_then_fail), mock.patch("scripts.azhou_hub.shutil.rmtree", side_effect=OSError("injected rollback failure")):
                payload = self._setup_skills(root=root, target=target, skills=["sample", "second"], mode="copy", dry_run=False)
            self.assertEqual("partial", payload["status"])
            self.assertTrue((target / "sample").exists())

    def test_repair_missing_current_drift_and_forged_receipt(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, target, receipt = self._managed_fixture(directory, mode="copy")
            shutil.rmtree(target / "sample")
            result, payload = self._json_main(["repair", "--receipt", str(receipt), "--target", str(target), "--json"], root=root)
            self.assertEqual(0, result)
            self.assertEqual("dry_run", payload["status"])
            result, payload = self._json_main(["repair", "--receipt", str(receipt), "--target", str(target), "--apply", "--json"], root=root)
            self.assertEqual(0, result)
            self.assertTrue((target / "sample" / "SKILL.md").is_file())
            result, payload = self._json_main(["repair", "--receipt", str(receipt), "--target", str(target), "--apply", "--json"], root=root)
            self.assertEqual(0, result)
            self.assertEqual("current", payload["skills"][0]["status"])
            (target / "sample" / "SKILL.md").write_text("drift\n", encoding="utf-8")
            result, payload = self._json_main(["repair", "--receipt", str(receipt), "--target", str(target), "--apply", "--json"], root=root)
            self.assertEqual(1, result)
            self.assertEqual("fail", payload["status"])
            forged = json.loads(receipt.read_text(encoding="utf-8"))
            forged["skills"][0]["source"] = str(Path(directory) / "forged")
            receipt.write_text(json.dumps(forged), encoding="utf-8")
            result, payload = self._json_main(["repair", "--receipt", str(receipt), "--target", str(target), "--json"], root=root)
            self.assertEqual(1, result)
            self.assertIn("receipt_invalid", payload["error"])

    def test_uninstall_exact_drift_and_idempotent_missing_artifact(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, target, receipt = self._managed_fixture(directory, mode="link")
            result, payload = self._json_main(["uninstall", "--receipt", str(receipt), "--target", str(target), "--json"], root=root)
            self.assertEqual(0, result)
            self.assertEqual("dry_run", payload["status"])
            self.assertTrue((target / "sample").is_symlink())
            result, payload = self._json_main(["uninstall", "--receipt", str(receipt), "--target", str(target), "--apply", "--json"], root=root)
            self.assertEqual(0, result)
            self.assertFalse((target / "sample").exists() or (target / "sample").is_symlink())
            result, payload = self._json_main(["uninstall", "--receipt", str(receipt), "--target", str(target), "--apply", "--json"], root=root)
            self.assertEqual(0, result)
            self.assertEqual("already_absent", payload["skills"][0]["status"])

    def test_doctor_accepts_recorded_uninstall_but_rejects_unexpected_changes(self) -> None:
        for mode in ("copy", "link"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as directory:
                root, target, receipt = self._managed_fixture(directory, mode=mode)
                args = ["doctor", "--target", str(target), "--skill", "sample", "--json"]
                exit_code, before = self._json_main(args, root=root)
                self.assertEqual(0, exit_code, before)
                receipt_bytes = receipt.read_bytes()
                exit_code, removed = self._json_main(
                    ["uninstall", "--receipt", str(receipt), "--target", str(target), "--apply", "--json"], root=root,
                )
                self.assertEqual(0, exit_code, removed)
                self.assertEqual(receipt_bytes, receipt.read_bytes())
                self.assertEqual("uninstalled", azhou_hub._load_receipt(receipt)[0]["lifecycle_state"])
                exit_code, after = self._json_main(args, root=root)
                self.assertEqual(0, exit_code, after)
                self.assertEqual("pass", next(c for c in after["checks"] if c["name"] == "target:hub-receipts")["status"])
                exit_code, repair = self._json_main(
                    ["repair", "--receipt", str(receipt), "--target", str(target), "--apply", "--json"], root=root,
                )
                self.assertEqual(1, exit_code, repair)
                shutil.copytree(root / "skills" / "sample", target / "sample")
                exit_code, replaced = self._json_main(args, root=root)
                self.assertEqual(1, exit_code, replaced)
                exit_code, refused = self._json_main(
                    ["uninstall", "--receipt", str(receipt), "--target", str(target), "--apply", "--json"], root=root,
                )
                self.assertEqual(1, exit_code, refused)
                self.assertTrue((target / "sample" / "SKILL.md").exists())

    def test_doctor_still_reports_unexpected_missing_install(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, target, receipt = self._managed_fixture(directory, mode="copy")
            shutil.rmtree(target / "sample")
            exit_code, report = self._json_main(
                ["doctor", "--target", str(target), "--skill", "sample", "--json"], root=root,
            )
            self.assertEqual(1, exit_code, report)
            self.assertEqual("fail", next(c for c in report["checks"] if c["name"] == "target:hub-receipts")["status"])
            self.assertNotIn("lifecycle_state", json.loads(receipt.read_text()))
            exit_code, repaired = self._json_main(
                ["uninstall", "--receipt", str(receipt), "--target", str(target), "--apply", "--json"], root=root,
            )
            self.assertEqual(0, exit_code, repaired)
            self.assertEqual("uninstalled", azhou_hub._load_receipt(receipt)[0]["lifecycle_state"])
            exit_code, report = self._json_main(
                ["doctor", "--target", str(target), "--skill", "sample", "--json"], root=root,
            )
            self.assertEqual(0, exit_code, report)

    def test_doctor_rejects_replaced_uninstall_record(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, target, receipt = self._managed_fixture(directory, mode="copy")
            exit_code, result = self._json_main(
                ["uninstall", "--receipt", str(receipt), "--target", str(target), "--apply", "--json"], root=root,
            )
            self.assertEqual(0, exit_code, result)
            marker = next((receipt.parent.parent / "uninstalled").iterdir())
            marker.unlink()
            shutil.copy2(receipt, marker)
            exit_code, report = self._json_main(
                ["doctor", "--target", str(target), "--skill", "sample", "--json"], root=root,
            )
            self.assertEqual(1, exit_code, report)
            self.assertIn("does not match receipt", next(c for c in report["checks"] if c["name"] == "target:hub-receipts")["details"])

    def test_doctor_accepts_previous_embedded_uninstall_state(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, target, receipt = self._managed_fixture(directory, mode="copy")
            shutil.rmtree(target / "sample")
            payload = json.loads(receipt.read_text())
            payload["lifecycle_state"] = "uninstalled"
            payload["integrity_digest"] = azhou_hub._receipt_digest(payload)
            receipt.write_text(json.dumps(payload))
            exit_code, report = self._json_main(
                ["doctor", "--target", str(target), "--skill", "sample", "--json"], root=root,
            )
            self.assertEqual(0, exit_code, report)
            self.assertEqual("pass", next(c for c in report["checks"] if c["name"] == "target:hub-receipts")["status"])

    @unittest.skipUnless(azhou_hub.LINK_SUPPORTS_DIR_FD, "directory handles are unavailable")
    def test_uninstall_record_creation_does_not_follow_a_redirected_directory(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, target, receipt = self._managed_fixture(directory, mode="copy")
            records = receipt.parent.parent / "uninstalled"
            moved = Path(directory) / "moved-records"
            outside = Path(directory) / "outside"
            outside.mkdir()
            link = os.link

            def redirect_before_link(*args, **kwargs):
                records.rename(moved)
                records.symlink_to(outside, target_is_directory=True)
                return link(*args, **kwargs)

            with mock.patch.object(azhou_hub.os, "link", side_effect=redirect_before_link):
                exit_code, result = self._json_main(
                    ["uninstall", "--receipt", str(receipt), "--target", str(target), "--apply", "--json"], root=root,
                )
            self.assertEqual(1, exit_code, result)
            self.assertEqual("partial", result["status"])
            self.assertEqual([], list(outside.iterdir()))
            self.assertTrue(receipt.is_file())
            recovery = result["recovery"]
            self.assertEqual(str(moved.resolve()), recovery["observed_directory"])
            self.assertEqual("present", recovery["record_state"])
            self.assertEqual(recovery["receipt_identity"], recovery["record_identity"])
            self.assertEqual([recovery["record_name"]], [p.name for p in moved.iterdir()])
            self.assertIn("Do not automatically delete", recovery["next_action"])

    @unittest.skipUnless(azhou_hub.LINK_SUPPORTS_DIR_FD, "directory handles are unavailable")
    def test_uninstall_partial_preserves_replaced_record_and_reports_its_identity(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, target, receipt = self._managed_fixture(directory, mode="copy")
            records = receipt.parent.parent / "uninstalled"
            link = os.link

            def replace_after_link(*args, **kwargs):
                result = link(*args, **kwargs)
                marker = records / args[1]
                marker.unlink()
                marker.write_text("another process owns this", encoding="utf-8")
                return result

            with mock.patch.object(azhou_hub.os, "link", side_effect=replace_after_link):
                exit_code, result = self._json_main(
                    ["uninstall", "--receipt", str(receipt), "--target", str(target), "--apply", "--json"], root=root,
                )
            self.assertEqual(1, exit_code, result)
            self.assertEqual("partial", result["status"])
            recovery = result["recovery"]
            self.assertEqual("present", recovery["record_state"])
            self.assertNotEqual(recovery["receipt_identity"], recovery["record_identity"])
            self.assertEqual("another process owns this", (records / recovery["record_name"]).read_text(encoding="utf-8"))

    @unittest.skipUnless(azhou_hub.LINK_SUPPORTS_DIR_FD, "directory handles are unavailable")
    def test_uninstall_partial_reports_identity_when_directory_path_is_unavailable(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, target, receipt = self._managed_fixture(directory, mode="copy")
            records = receipt.parent.parent / "uninstalled"
            moved = Path(directory) / "moved-records"
            link = os.link

            def move_before_link(*args, **kwargs):
                records.rename(moved)
                return link(*args, **kwargs)

            with mock.patch.object(azhou_hub.os, "link", side_effect=move_before_link), \
                 mock.patch.object(azhou_hub, "_directory_fd_path", return_value=None):
                exit_code, result = self._json_main(
                    ["uninstall", "--receipt", str(receipt), "--target", str(target), "--apply", "--json"], root=root,
                )
            self.assertEqual(1, exit_code, result)
            recovery = result["recovery"]
            self.assertIsNone(recovery["observed_directory"])
            self.assertEqual(moved.stat().st_ino, recovery["directory_identity"]["inode"])
            self.assertTrue((moved / recovery["record_name"]).exists())

    @unittest.skipUnless(azhou_hub.LINK_SUPPORTS_DIR_FD, "directory handles are unavailable")
    def test_uninstall_partial_reports_observation_if_directory_moves_after_first_check(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, target, receipt = self._managed_fixture(directory, mode="copy")
            records = receipt.parent.parent / "uninstalled"
            moved = Path(directory) / "moved-records"
            verify = azhou_hub._verify_uninstall_record
            checks = 0

            def move_before_final_check(*args, **kwargs):
                nonlocal checks
                checks += 1
                if checks == 2:
                    records.rename(moved)
                return verify(*args, **kwargs)

            with mock.patch.object(azhou_hub, "_verify_uninstall_record", side_effect=move_before_final_check):
                exit_code, result = self._json_main(
                    ["uninstall", "--receipt", str(receipt), "--target", str(target), "--apply", "--json"], root=root,
                )
            self.assertEqual(1, exit_code, result)
            self.assertEqual("partial", result["status"])
            self.assertEqual(str(records.resolve()), result["recovery"]["observed_directory"])
            self.assertIn("may have changed", result["recovery"]["next_action"])
            self.assertTrue((moved / result["recovery"]["record_name"]).exists())

    @unittest.skipUnless(azhou_hub.LINK_SUPPORTS_DIR_FD, "directory handles are unavailable")
    def test_uninstall_partial_explains_manual_review_without_json(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            scope = Path(directory) / "scope-\x1b[31m"
            scope.mkdir()
            root, target, receipt = self._managed_fixture(str(scope), mode="copy")
            records = receipt.parent.parent / "uninstalled"
            moved = scope / "moved-records"
            link = os.link
            output = io.StringIO()

            def move_before_link(*args, **kwargs):
                records.rename(moved)
                return link(*args, **kwargs)

            with mock.patch.object(azhou_hub.os, "link", side_effect=move_before_link), redirect_stdout(output):
                exit_code = azhou_hub.main(
                    ["uninstall", "--receipt", str(receipt), "--target", str(target), "--apply"], root=root,
                )
            self.assertEqual(1, exit_code)
            self.assertIn("partial", output.getvalue())
            self.assertIn(json.dumps(str(moved.resolve()), ensure_ascii=True), output.getvalue())
            self.assertNotIn("\x1b", output.getvalue())
            self.assertIn("Do not automatically delete or retry", output.getvalue())

    @unittest.skipUnless(azhou_hub.LINK_SUPPORTS_DIR_FD, "directory handles are unavailable")
    def test_uninstall_record_directory_creation_does_not_follow_redirected_hub(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, target, receipt = self._managed_fixture(directory, mode="copy")
            hub = receipt.parent.parent
            moved = Path(directory) / "moved-hub"
            outside = Path(directory) / "outside"
            outside.mkdir()
            mkdir = os.mkdir

            def redirect_before_creation(path, mode=0o777, *, dir_fd=None):
                if path == "uninstalled" and dir_fd is not None:
                    hub.rename(moved)
                    hub.symlink_to(outside, target_is_directory=True)
                return mkdir(path, mode, dir_fd=dir_fd)

            with mock.patch.object(azhou_hub.os, "mkdir", side_effect=redirect_before_creation):
                exit_code, result = self._json_main(
                    ["uninstall", "--receipt", str(receipt), "--target", str(target), "--apply", "--json"], root=root,
                )
            self.assertEqual(1, exit_code, result)
            self.assertEqual("partial", result["status"])
            self.assertEqual([], list(outside.iterdir()))
            self.assertTrue((moved / "receipts" / receipt.name).is_file())

    def test_doctor_rejects_malformed_lifecycle_state_without_crashing(self) -> None:
        for invalid in ([], {}, None, 1):
            with self.subTest(invalid=invalid), tempfile.TemporaryDirectory() as directory:
                root, target, receipt = self._managed_fixture(directory, mode="copy")
                data = json.loads(receipt.read_text())
                data["lifecycle_state"] = invalid
                data["integrity_digest"] = azhou_hub._receipt_digest(data)
                receipt.write_text(json.dumps(data))
                exit_code, report = self._json_main(
                    ["doctor", "--target", str(target), "--skill", "sample", "--json"], root=root,
                )
                self.assertEqual(1, exit_code, report)
                check = next(c for c in report["checks"] if c["name"] == "target:hub-receipts")
                self.assertEqual("fail", check["status"])
                self.assertIn("unsupported lifecycle state", check["details"])

    def test_receipt_write_failure_after_uninstall_reports_partial(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, target, receipt = self._managed_fixture(directory, mode="copy")
            with mock.patch.object(azhou_hub, "_mark_receipt_uninstalled", side_effect=OSError("disk full")):
                exit_code, result = self._json_main(
                    ["uninstall", "--receipt", str(receipt), "--target", str(target), "--apply", "--json"], root=root,
                )
            self.assertEqual(1, exit_code, result)
            self.assertEqual("partial", result["status"])
            self.assertFalse((target / "sample").exists())
            self.assertNotIn("lifecycle_state", json.loads(receipt.read_text()))
            exit_code, report = self._json_main(
                ["doctor", "--target", str(target), "--skill", "sample", "--json"], root=root,
            )
            self.assertEqual(1, exit_code, report)

    def test_unavailable_hard_links_leave_receipt_intact_and_report_partial(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, target, receipt = self._managed_fixture(directory, mode="copy")
            original = receipt.read_bytes()
            with mock.patch.object(azhou_hub.os, "link", side_effect=OSError("hard links unavailable")):
                exit_code, result = self._json_main(
                    ["uninstall", "--receipt", str(receipt), "--target", str(target), "--apply", "--json"], root=root,
                )
            self.assertEqual(1, exit_code, result)
            self.assertEqual("partial", result["status"])
            self.assertEqual(original, receipt.read_bytes())
            exit_code, report = self._json_main(
                ["doctor", "--target", str(target), "--skill", "sample", "--json"], root=root,
            )
            self.assertEqual(1, exit_code, report)

    @unittest.skipIf(os.name == "nt", "Windows uses its own path guard")
    def test_unsupported_platform_refuses_before_removing_install(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, target, receipt = self._managed_fixture(directory, mode="copy")
            with mock.patch.object(azhou_hub, "LINK_SUPPORTS_DIR_FD", False):
                exit_code, result = self._json_main(
                    ["uninstall", "--receipt", str(receipt), "--target", str(target), "--apply", "--json"], root=root,
                )
            self.assertEqual(1, exit_code, result)
            self.assertEqual("fail", result["status"])
            self.assertIn("unavailable", result["error"])
            self.assertTrue((target / "sample" / "SKILL.md").is_file())

    def test_uninstall_does_not_recreate_a_concurrently_archived_receipt(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, target, receipt = self._managed_fixture(directory, mode="copy")
            archive = Path(directory) / "archived.json"
            remove = azhou_hub._remove_exact_installation

            def archive_during_removal(*args, **kwargs):
                result = remove(*args, **kwargs)
                receipt.rename(archive)
                return result

            with mock.patch.object(azhou_hub, "_remove_exact_installation", side_effect=archive_during_removal):
                exit_code, result = self._json_main(
                    ["uninstall", "--receipt", str(receipt), "--target", str(target), "--apply", "--json"], root=root,
                )
            self.assertEqual(1, exit_code, result)
            self.assertEqual("partial", result["status"])
            self.assertFalse(receipt.exists())
            self.assertTrue(archive.is_file())
            self.assertNotIn("lifecycle_state", json.loads(archive.read_text()))

    @unittest.skipIf(os.name == "nt", "Windows prevents replacement while record is published")
    def test_uninstall_never_overwrites_receipt_replaced_at_record_creation(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, target, receipt = self._managed_fixture(directory, mode="copy")
            archive = Path(directory) / "original.json"
            original = receipt.read_bytes()
            link = os.link

            def replace_before_link(*args, **kwargs):
                receipt.rename(archive)
                shutil.copy2(archive, receipt)
                return link(*args, **kwargs)

            with mock.patch.object(azhou_hub.os, "link", side_effect=replace_before_link):
                exit_code, result = self._json_main(
                    ["uninstall", "--receipt", str(receipt), "--target", str(target), "--apply", "--json"], root=root,
                )
            self.assertEqual(1, exit_code, result)
            self.assertEqual("partial", result["status"])
            self.assertEqual(original, receipt.read_bytes())
            self.assertEqual(original, archive.read_bytes())
            exit_code, report = self._json_main(
                ["doctor", "--target", str(target), "--skill", "sample", "--json"], root=root,
            )
            self.assertEqual(1, exit_code, report)
            self.assertEqual("fail", next(c for c in report["checks"] if c["name"] == "target:hub-receipts")["status"])

    def test_windows_receipt_guard_pins_target_before_directory_mutation(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory).resolve()
            receipt = target / ".azhou" / "hub" / "receipts" / "sample.json"
            actions: list[tuple[str, Path]] = []
            mkdir = Path.mkdir

            def record_mkdir(path, *args, **kwargs):
                actions.append(("mkdir", Path(path)))
                return mkdir(path, *args, **kwargs)

            class Guard:
                def __enter__(self):
                    return self

                def __exit__(self, *_args):
                    return None

                def hold(self, item, *, directory, purpose="pin"):
                    actions.append(("hold", Path(item), purpose))

                def private_mode(self, item):
                    actions.append(("private_mode", Path(item)))

            fake = types.SimpleNamespace(PathGuard=Guard)
            with mock.patch.dict(sys.modules, {"azhou_windows_path_guard": fake}), \
                    mock.patch.object(Path, "mkdir", record_mkdir), \
                    mock.patch.object(azhou_hub, "_receipt_path_problem", return_value=None), \
                    mock.patch.object(azhou_hub, "_publish_receipt_through_path"):
                azhou_hub._publish_receipt_behind_path_guard(receipt, receipt, target, b"record", None)
            self.assertEqual(
                [
                    ("hold", target, "pin"),
                    ("mkdir", target / ".azhou"),
                    ("hold", target / ".azhou", "mutate"),
                    ("private_mode", target / ".azhou"),
                    ("mkdir", target / ".azhou" / "hub"),
                    ("hold", target / ".azhou" / "hub", "mutate"),
                    ("private_mode", target / ".azhou" / "hub"),
                    ("mkdir", target / ".azhou" / "hub" / "receipts"),
                    ("hold", target / ".azhou" / "hub" / "receipts", "mutate"),
                    ("private_mode", target / ".azhou" / "hub" / "receipts"),
                ],
                actions,
            )

    @unittest.skipIf(os.name == "nt", "symlink fixture requires POSIX privileges")
    def test_windows_receipt_guard_refuses_a_component_swapped_in_before_it_is_held(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory).resolve()
            unrelated = target / "unrelated"
            unrelated.mkdir()
            (unrelated / "keep.txt").write_text("keep\n", encoding="utf-8")
            unrelated.chmod(0o755)
            receipt = target / ".azhou" / "hub" / "receipts" / "sample.json"
            mkdir = Path.mkdir
            adjusted: list[Path] = []

            def create_then_swap(path, *args, **kwargs):
                mkdir(path, *args, **kwargs)
                if Path(path) == target / ".azhou":
                    path.rename(target / ".azhou-moved")
                    (target / ".azhou").symlink_to(unrelated, target_is_directory=True)

            class Guard:
                def __enter__(self):
                    return self

                def __exit__(self, *_args):
                    return None

                def hold(self, item, *, directory, purpose="pin"):
                    if Path(item).is_symlink():
                        raise OSError(f"unsafe path component: {item}")

                def private_mode(self, item):
                    adjusted.append(Path(item))

            published: list[Path] = []
            fake = types.SimpleNamespace(PathGuard=Guard)
            with mock.patch.dict(sys.modules, {"azhou_windows_path_guard": fake}), \
                    mock.patch.object(Path, "mkdir", create_then_swap), \
                    mock.patch.object(azhou_hub, "_receipt_path_problem", return_value=None), \
                    mock.patch.object(azhou_hub, "_publish_receipt_through_path", side_effect=lambda leaf, *_args, **_kwargs: published.append(Path(leaf))):
                with self.assertRaises(OSError):
                    azhou_hub._publish_receipt_behind_path_guard(receipt, receipt, target, b"record", None)
            self.assertEqual([], published)
            self.assertEqual([], adjusted)
            self.assertEqual(0o755, stat.S_IMODE(unrelated.stat().st_mode))
            self.assertEqual(["keep.txt"], sorted(item.name for item in unrelated.iterdir()))
            self.assertFalse((unrelated / "hub").exists() or (unrelated / "receipts").exists())

    @unittest.skipIf(os.name == "nt", "symlink fixture requires POSIX privileges")
    def test_windows_receipt_guard_refuses_a_non_empty_directory_swapped_in_before_it_is_held(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory).resolve()
            unrelated = target / "unrelated"
            unrelated.mkdir()
            (unrelated / "keep.txt").write_text("keep\n", encoding="utf-8")
            unrelated.chmod(0o755)
            receipt = target / ".azhou" / "hub" / "receipts" / "sample.json"
            mkdir = Path.mkdir
            adjusted: list[Path] = []

            def create_then_swap(path, *args, **kwargs):
                mkdir(path, *args, **kwargs)
                if Path(path) == target / ".azhou":
                    path.rename(target / ".azhou-moved")
                    unrelated.rename(target / ".azhou")

            class Guard:
                def __enter__(self):
                    return self

                def __exit__(self, *_args):
                    return None

                def hold(self, item, *, directory, purpose="pin"):
                    if Path(item).is_symlink():
                        raise OSError(f"unsafe path component: {item}")

                def private_mode(self, item):
                    adjusted.append(Path(item))

            published: list[Path] = []
            fake = types.SimpleNamespace(PathGuard=Guard)
            with mock.patch.dict(sys.modules, {"azhou_windows_path_guard": fake}), \
                    mock.patch.object(Path, "mkdir", create_then_swap), \
                    mock.patch.object(azhou_hub, "_receipt_path_problem", return_value=None), \
                    mock.patch.object(azhou_hub, "_publish_receipt_through_path", side_effect=lambda leaf, *_args, **_kwargs: published.append(Path(leaf))):
                with self.assertRaises(azhou_hub.ReceiptWriteError):
                    azhou_hub._publish_receipt_behind_path_guard(receipt, receipt, target, b"record", None)
            self.assertEqual([], published)
            self.assertEqual([], adjusted)
            swapped = target / ".azhou"
            self.assertEqual(0o755, stat.S_IMODE(swapped.stat().st_mode))
            self.assertEqual(["keep.txt"], sorted(item.name for item in swapped.iterdir()))
            self.assertFalse((target / ".azhou-moved" / "hub").exists())

    @unittest.skipIf(os.name == "nt", "fakes the Windows API on POSIX hosts")
    def test_windows_path_guard_reads_ancestors_and_writes_only_mutated_components(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory).resolve()
            receipt = target / ".azhou" / "hub" / "receipts" / "sample.json"
            calls: list[tuple] = []
            closed: list[int] = []
            opened_handles: list[int] = []
            cleared: list[str] = []
            last_error: list[int] = []
            access_by_handle: dict[int, int] = {}
            path_by_handle: dict[int, str] = {}
            handles = iter(range(1, 1000))
            invalid = ctypes.c_void_p(-1).value

            def under_target(path: str) -> bool:
                return path == str(target) or path.startswith(str(target) + os.sep)

            def create_file(path, access, share, *args):
                path = str(path)
                calls.append((path, access, share, *args))
                if access & 0x100 and not under_target(path):
                    ctypes.set_last_error(5)
                    return invalid
                handle = next(handles)
                opened_handles.append(handle)
                access_by_handle[handle] = access
                path_by_handle[handle] = path
                return handle

            def get_information(handle, pointer):
                info = ctypes.cast(pointer, ctypes.POINTER(azhou_windows_path_guard._FileInformation)).contents
                path = path_by_handle[handle]
                info.attributes = 0x10 | (0x1 if path != str(target) and path.startswith(str(target) + os.sep) else 0)
                return 1

            def set_information(handle, _class, pointer, _size):
                if not access_by_handle.get(handle, 0) & 0x100:
                    ctypes.set_last_error(5)
                    return 0
                basic = ctypes.cast(pointer, ctypes.POINTER(azhou_windows_path_guard._FileBasicInfo)).contents
                cleared.append(path_by_handle[handle])
                return 1

            def close_handle(handle):
                closed.append(handle)
                return 1

            kernel = types.SimpleNamespace(
                CreateFileW=create_file,
                GetFileInformationByHandle=get_information,
                SetFileInformationByHandle=set_information,
                CloseHandle=close_handle,
                DeviceIoControl=lambda *_args: self.fail("a component without the reparse attribute must not be queried"),
            )
            with self._fake_windows_api(kernel, last_error), \
                    mock.patch.dict(sys.modules, {"azhou_windows_path_guard": types.SimpleNamespace(PathGuard=azhou_windows_path_guard.PathGuard)}), \
                    mock.patch.object(azhou_hub, "_publish_receipt_through_path") as publisher:
                azhou_hub._publish_receipt_behind_path_guard(receipt, receipt, target, b"record", None)
            self.assertEqual(1, publisher.call_count)
            self.assertEqual([], [call for call in calls if not call[1] & 0x80])
            self.assertEqual([], [call for call in calls if call[2:] != self._create_file_call("", 0)[2:]])
            self.assertEqual([], [call for call in calls if call[1] & 0x100 and not under_target(call[0])])
            for component in (target, target / ".azhou", target / ".azhou" / "hub", receipt.parent):
                expected = 0x1 | 0x80 if component == target else 0x1 | 0x80 | 0x100
                self.assertEqual(
                    [self._create_file_call(str(component), expected)], [call for call in calls if call[0] == str(component)]
                )
            self.assertEqual(
                sorted(str(component) for component in (target / ".azhou", target / ".azhou" / "hub", receipt.parent)),
                sorted(cleared),
            )
            self.assertEqual(sorted(opened_handles), sorted(closed))
            self.assertEqual(len(set(closed)), len(closed))

    @unittest.skipIf(os.name == "nt", "fakes the Windows API on POSIX hosts")
    def test_windows_path_guard_refuses_only_reparse_points_that_lead_elsewhere(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            synced = root / "synced"
            synced.mkdir()
            symlinked, junction, placeholder, unchecked = (synced / name for name in ("symlinked", "junction", "placeholder", "unchecked"))
            for component in (symlinked, junction, placeholder, unchecked):
                component.mkdir()
            tags = {
                synced: 0x9000101A, placeholder: 0x9000F01A, unchecked: 0x80000013,
                symlinked: 0xA000000C, junction: 0xA0000003,
            }
            calls: list[tuple] = []
            closed: list[int] = []
            opened_handles: list[int] = []
            queried: list[int] = []
            cleared: list[int] = []
            controls: list[tuple[str, int]] = []
            handle_by_path: dict[str, int] = {}
            path_by_handle: dict[int, str] = {}
            handles = iter(range(1, 1000))
            denied: list[bool] = []

            def create_file(path, access, share, *args):
                calls.append((str(path), access, share, *args))
                handle = next(handles)
                opened_handles.append(handle)
                handle_by_path[str(path)] = handle
                path_by_handle[handle] = str(path)
                return handle

            def get_information(handle, pointer):
                info = ctypes.cast(pointer, ctypes.POINTER(azhou_windows_path_guard._FileInformation)).contents
                queried.append(handle)
                info.attributes = 0x10 | (0x400 | 0x1 if Path(path_by_handle[handle]) in tags else 0)
                return 1

            def set_information(handle, _class, _pointer, _size):
                cleared.append(handle)
                return 1

            def device_io_control(handle, code, _in, _in_size, out, _out_size, returned, _overlapped):
                controls.append((path_by_handle[handle], code))
                if denied:
                    ctypes.set_last_error(4390)
                    return 0
                header = tags[Path(path_by_handle[handle])].to_bytes(4, "little") + (64).to_bytes(2, "little") + b"\0\0"
                ctypes.memmove(out, header, len(header))
                returned._obj.value = len(header)
                return 1

            kernel = types.SimpleNamespace(
                CreateFileW=create_file,
                GetFileInformationByHandle=get_information,
                SetFileInformationByHandle=set_information,
                CloseHandle=lambda handle: closed.append(handle) or 1,
                DeviceIoControl=device_io_control,
            )
            with self._fake_windows_api(kernel, []):
                with azhou_windows_path_guard.PathGuard() as guard:
                    guard.hold(synced, directory=True, purpose="mutate")
                    guard.private_mode(synced)
                    guard.hold(placeholder, directory=True)
                    self.assertEqual([handle_by_path[str(synced)]], cleared)
                    self.assertEqual(2, queried.count(handle_by_path[str(synced)]))
                    for component in (symlinked, junction):
                        with self.assertRaisesRegex(OSError, "unsafe path component"):
                            guard.hold(component, directory=True)
                    denied.append(True)
                    with self.assertRaisesRegex(OSError, "WinError 4390"):
                        guard.hold(unchecked, directory=True)
                self.assertEqual(
                    [(str(component), 0x900A8) for component in (synced, placeholder, symlinked, junction, unchecked)], controls
                )
                self.assertEqual([], [call for call in calls if call[2:] != self._create_file_call("", 0)[2:]])
                self.assertEqual(sorted(opened_handles), sorted(closed))
                self.assertEqual(len(set(closed)), len(closed))

    @unittest.skipIf(os.name == "nt", "fakes the Windows API on POSIX hosts")
    def test_windows_path_guard_falls_back_to_traverse_access_for_components_that_deny_listing(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            sealed = root / "sealed"
            sealed.mkdir()
            pinned = sealed / "receipts"
            pinned.mkdir()
            document = sealed / "receipt.json"
            document.write_text("record\n", encoding="utf-8")
            calls: list[tuple] = []
            closed: list[int] = []
            opened_handles: list[int] = []
            handles = iter(range(1, 1000))
            invalid = ctypes.c_void_p(-1).value

            def create_file(path, access, share, *args):
                path = str(path)
                calls.append((path, access, share, *args))
                if access & 0x1 and path.startswith(str(sealed) + os.sep):
                    ctypes.set_last_error(5)
                    return invalid
                handle = next(handles)
                opened_handles.append(handle)
                return handle

            def get_information(handle, pointer):
                info = ctypes.cast(pointer, ctypes.POINTER(azhou_windows_path_guard._FileInformation)).contents
                info.attributes = 0x10
                return 1

            kernel = types.SimpleNamespace(
                CreateFileW=create_file,
                GetFileInformationByHandle=get_information,
                SetFileInformationByHandle=lambda *_args: 1,
                CloseHandle=lambda handle: closed.append(handle) or 1,
                DeviceIoControl=lambda *_args: self.fail("a component without the reparse attribute must not be queried"),
            )
            with self._fake_windows_api(kernel, []):
                with azhou_windows_path_guard.PathGuard() as guard:
                    guard.hold(pinned, directory=True, purpose="pin")
                    self.assertEqual(
                        [self._create_file_call(str(sealed), 0x1 | 0x80)],
                        [call for call in calls if call[0] == str(sealed)],
                    )
                    self.assertEqual(
                        [self._create_file_call(str(pinned), 0x1 | 0x80), self._create_file_call(str(pinned), 0x20 | 0x80)],
                        [call for call in calls if call[0] == str(pinned)],
                    )
                    self.assertEqual([], [call for call in calls if call[2:] != self._create_file_call("", 0)[2:]])
                    self.assertEqual([], closed)
                self.assertEqual(sorted(opened_handles), sorted(closed))
                self.assertEqual(len(set(closed)), len(closed))

                calls.clear()
                closed.clear()
                opened_handles.clear()
                with self.assertRaises(OSError):
                    with azhou_windows_path_guard.PathGuard() as fallback:
                        fallback.hold(document, directory=False, purpose="pin")
                self.assertEqual(
                    [self._create_file_call(str(document), 0x1 | 0x80)], [call for call in calls if call[0] == str(document)]
                )
                self.assertEqual([], [call for call in calls if call[2:] != self._create_file_call("", 0)[2:]])
                self.assertEqual(sorted(opened_handles), sorted(closed))
                self.assertEqual(len(set(closed)), len(closed))

    @unittest.skipUnless(os.name == "nt", "Windows sharing semantics required")
    def test_windows_publication_blocks_cross_process_directory_and_receipt_renames(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, target, receipt = self._managed_fixture(directory, mode="copy")
            records = receipt.parent.parent / "uninstalled"
            original = receipt.read_bytes()
            link = os.link
            attempted = []

            def try_redirect_before_link(*args, **kwargs):
                for path in (receipt, records, receipt.parent.parent):
                    destination = path.with_name(path.name + "-moved")
                    command = (
                        "import json, os, sys\n"
                        "try: os.rename(sys.argv[1], sys.argv[2])\n"
                        "except OSError as exc: print(json.dumps({'winerror': exc.winerror})); sys.exit(0)\n"
                        "sys.exit(9)\n"
                    )
                    result = subprocess.run([sys.executable, "-c", command, str(path), str(destination)],
                                            capture_output=True, text=True, encoding="utf-8", timeout=15)
                    self.assertEqual(0, result.returncode, f"{path}: {result.stderr}")
                    self.assertIn(json.loads(result.stdout)["winerror"], (5, 32, 33))
                    self.assertFalse(destination.exists())
                    attempted.append(path)
                return link(*args, **kwargs)

            with mock.patch.object(azhou_hub.os, "link", side_effect=try_redirect_before_link):
                exit_code, result = self._json_main(
                    ["uninstall", "--receipt", str(receipt), "--target", str(target), "--apply", "--json"], root=root,
                )
            self.assertEqual(0, exit_code, result)
            self.assertEqual(3, len(attempted))
            self.assertEqual(original, receipt.read_bytes())
            exit_code, report = self._json_main(
                ["doctor", "--target", str(target), "--skill", "sample", "--json"], root=root,
            )
            self.assertEqual(0, exit_code, report)
            moved = records.with_name("uninstalled-moved")
            records.rename(moved)
            moved.rename(records)

    @unittest.skipUnless(os.name == "nt", "Windows sharing semantics required")
    def test_windows_traverse_only_pin_still_blocks_cross_process_rename_and_delete_opens(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            pinned = Path(directory).resolve() / "component"
            pinned.mkdir()
            (pinned / "keep.txt").write_text("keep\n", encoding="utf-8")
            kernel = ctypes.WinDLL("kernel32", use_last_error=True)
            create_file = kernel.CreateFileW
            create_file.argtypes = [
                wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
                wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE,
            ]
            create_file.restype = wintypes.HANDLE
            invalid = ctypes.c_void_p(-1).value
            handle = create_file(str(pinned), 0x20 | 0x80, 0x1 | 0x2, None, 3, 0x02000000 | 0x00200000, None)
            self.assertNotEqual(invalid, handle, ctypes.WinError(ctypes.get_last_error()))
            try:
                moved = pinned.with_name(pinned.name + "-moved")
                command = (
                    "import json, os, sys\n"
                    "try: os.rename(sys.argv[1], sys.argv[2])\n"
                    "except OSError as exc: print(json.dumps({'winerror': exc.winerror})); sys.exit(0)\n"
                    "sys.exit(9)\n"
                )
                result = subprocess.run(
                    [sys.executable, "-c", command, str(pinned), str(moved)],
                    capture_output=True, text=True, encoding="utf-8", timeout=15,
                )
                self.assertEqual(0, result.returncode, f"{pinned}: {result.stderr}")
                self.assertIn(json.loads(result.stdout)["winerror"], (5, 32, 33))
                self.assertFalse(moved.exists())
                delete_open = create_file(
                    str(pinned), 0x10000, 0x1 | 0x2 | 0x4, None, 3, 0x02000000 | 0x00200000, None,
                )
                self.assertEqual(invalid, delete_open, "MS-FSA: an open requesting DELETE must fail while a handle without FILE_SHARE_DELETE is held")
                self.assertEqual(32, ctypes.get_last_error())
            finally:
                kernel.CloseHandle(handle)
            moved = pinned.with_name(pinned.name + "-moved")
            self.assertFalse(moved.exists())
            self.assertTrue((pinned / "keep.txt").is_file())

    @unittest.skipUnless(os.name == "nt", "Windows CLI acceptance required")
    def test_windows_cli_managed_install_uninstall_and_doctor(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "project" / ".agents" / "skills"
            target.mkdir(parents=True)
            receipt = target / ".azhou" / "hub" / "receipts" / "super-ask-azhou.json"

            def run(*args):
                process = subprocess.run(
                    [sys.executable, str(ROOT / "scripts" / "azhou_hub.py"), *map(str, args), "--json"],
                    capture_output=True, text=True, encoding="utf-8", timeout=60,
                )
                self.assertEqual(0, process.returncode, process.stderr + process.stdout)
                return json.loads(process.stdout)

            setup = ("setup", "--target", target, "--skill", "super-ask-azhou", "--mode", "copy", "--managed", "--receipt", receipt)
            plan = run(*setup)
            self.assertFalse((target / "super-ask-azhou").exists())
            self.assertEqual("pass", run(*setup, "--apply", "--plan-id", plan["planId"])["status"])
            original = receipt.read_bytes()
            before = run("doctor", "--target", target, "--skill", "super-ask-azhou")
            self.assertEqual("healthy", before["status"])
            uninstall = ("uninstall", "--target", target, "--receipt", receipt)
            self.assertEqual("dry_run", run(*uninstall)["status"])
            self.assertEqual("pass", run(*uninstall, "--apply")["status"])
            self.assertEqual(original, receipt.read_bytes())
            self.assertFalse((target / "super-ask-azhou").exists())
            after = run("doctor", "--target", target, "--skill", "super-ask-azhou")
            self.assertEqual("pass", next(c for c in after["checks"] if c["name"] == "target:hub-receipts")["status"])
            self.assertEqual("already_absent", run(*uninstall, "--apply")["skills"][0]["status"])

    def test_uninstall_reports_partial_if_receipt_becomes_malformed(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, target, receipt = self._managed_fixture(directory, mode="copy")
            remove = azhou_hub._remove_exact_installation

            def corrupt_during_removal(*args, **kwargs):
                result = remove(*args, **kwargs)
                receipt.write_text('{"schema": []}')
                return result

            with mock.patch.object(azhou_hub, "_remove_exact_installation", side_effect=corrupt_during_removal):
                exit_code, result = self._json_main(
                    ["uninstall", "--receipt", str(receipt), "--target", str(target), "--apply", "--json"], root=root,
                )
            self.assertEqual(1, exit_code, result)
            self.assertEqual("partial", result["status"])
            self.assertEqual({"schema": []}, json.loads(receipt.read_text()))
            self.assertFalse((target / "sample").exists())

    def test_uninstall_rejects_redirected_receipts_directory(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, target, receipt = self._managed_fixture(directory, mode="copy")
            moved = Path(directory) / "moved-receipts"
            remove = azhou_hub._remove_exact_installation

            def redirect_during_removal(*args, **kwargs):
                result = remove(*args, **kwargs)
                receipt.parent.rename(moved)
                receipt.parent.symlink_to(moved, target_is_directory=True)
                return result

            with mock.patch.object(azhou_hub, "_remove_exact_installation", side_effect=redirect_during_removal):
                exit_code, result = self._json_main(
                    ["uninstall", "--receipt", str(receipt), "--target", str(target), "--apply", "--json"], root=root,
                )
            self.assertEqual(1, exit_code, result)
            self.assertEqual("partial", result["status"])
            self.assertNotIn("lifecycle_state", json.loads((moved / receipt.name).read_text()))
            self.assertFalse((target / "sample").exists())

    def test_reinstall_explains_archiving_completed_receipt(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, target, receipt = self._managed_fixture(directory, mode="copy")
            exit_code, result = self._json_main(
                ["uninstall", "--receipt", str(receipt), "--target", str(target), "--apply", "--json"], root=root,
            )
            self.assertEqual(0, exit_code, result)
            exit_code, plan = self._json_main(
                ["setup", "--managed", "--receipt", str(receipt), "--skill", "sample",
                 "--target", str(target), "--mode", "copy", "--json"], root=root,
            )
            self.assertEqual(1, exit_code, plan)
            self.assertIn("archive the uninstalled receipt", plan["skills"][0]["details"])

    def test_uninstall_refuses_drifted_managed_copy(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, target, receipt = self._managed_fixture(directory, mode="copy")
            (target / "sample" / "SKILL.md").write_text("owned by user\n", encoding="utf-8")
            result, payload = self._json_main(["uninstall", "--receipt", str(receipt), "--target", str(target), "--apply", "--json"], root=root)
            self.assertEqual(1, result)
            self.assertEqual("fail", payload["status"])
            self.assertTrue((target / "sample").is_dir())

    def test_uninstall_refuses_a_byte_identical_replacement(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, target, receipt = self._managed_fixture(directory, mode="copy")
            installed = target / "sample"
            shutil.rmtree(installed)
            shutil.copytree(root / "skills" / "sample", installed)

            result, payload = self._json_main(
                ["uninstall", "--receipt", str(receipt), "--target", str(target), "--apply", "--json"],
                root=root,
            )

            self.assertEqual(1, result)
            self.assertEqual("fail", payload["status"])
            self.assertEqual("conflict", payload["skills"][0]["status"])
            self.assertTrue((installed / "SKILL.md").is_file())

    def test_repair_upgrades_genuine_legacy_receipt_digests_for_link_and_copy(self) -> None:
        for mode in ("link", "copy"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as directory:
                root, target, receipt = self._managed_fixture(directory, mode=mode)
                source = root / "skills" / "sample"
                destination = target / "sample"
                legacy_source_digest = self._legacy_package_digest(source)
                self.assertNotEqual(legacy_source_digest, azhou_hub.package_digest(source))
                self._write_legacy_receipt(
                    receipt, mode=mode, source=source, destination=destination
                )

                result, payload = self._json_main(
                    [
                        "uninstall", "--receipt", str(receipt), "--target", str(target),
                        "--apply", "--json",
                    ],
                    root=root,
                )
                self.assertEqual(1, result)
                self.assertEqual("fail", payload["status"])

                result, payload = self._json_main(
                    [
                        "repair", "--receipt", str(receipt), "--target", str(target),
                        "--apply", "--json",
                    ],
                    root=root,
                )
                self.assertEqual(0, result, payload)
                self.assertEqual("pass", payload["status"])
                upgraded = json.loads(receipt.read_text(encoding="utf-8"))
                item = upgraded["skills"][0]
                self.assertEqual("azhou-ai-hub.install-receipt.v2", upgraded["schema"])
                self.assertEqual({"device", "inode", "mode"}, set(item["installed_identity"]))
                self.assertEqual(azhou_hub.package_digest(source), item["source_digest"])
                expected_installed = (
                    item["source_digest"] if mode == "link" else azhou_hub.package_digest(destination)
                )
                self.assertEqual(expected_installed, item["installed_digest"])

                result, payload = self._json_main(
                    [
                        "uninstall", "--receipt", str(receipt), "--target", str(target),
                        "--apply", "--json",
                    ],
                    root=root,
                )
                self.assertEqual(0, result, payload)
                self.assertFalse(destination.exists() or destination.is_symlink())

    def test_repair_recreates_a_missing_artifact_from_a_genuine_legacy_receipt(self) -> None:
        for mode in ("link", "copy"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as directory:
                root, target, receipt = self._managed_fixture(directory, mode=mode)
                source = root / "skills" / "sample"
                destination = target / "sample"
                self._write_legacy_receipt(
                    receipt, mode=mode, source=source, destination=destination
                )
                if mode == "link":
                    destination.unlink()
                else:
                    shutil.rmtree(destination)

                result, payload = self._json_main(
                    [
                        "repair", "--receipt", str(receipt), "--target", str(target),
                        "--apply", "--json",
                    ],
                    root=root,
                )

                self.assertEqual(0, result, payload)
                self.assertEqual("pass", payload["status"])
                self.assertTrue(destination.exists())
                upgraded = json.loads(receipt.read_text(encoding="utf-8"))
                item = upgraded["skills"][0]
                self.assertEqual("azhou-ai-hub.install-receipt.v2", upgraded["schema"])
                self.assertEqual(azhou_hub.package_digest(source), item["source_digest"])
                expected_installed = (
                    item["source_digest"]
                    if mode == "link"
                    else azhou_hub.package_digest(destination)
                )
                self.assertEqual(expected_installed, item["installed_digest"])

    def test_uninstall_refuses_identity_swap_after_preflight(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, target, receipt = self._managed_fixture(directory, mode="copy")
            installed = target / "sample"
            original_identity = azhou_hub._path_identity(installed)
            self.assertIsNotNone(original_identity)
            calls = 0

            real_path_identity = azhou_hub._path_identity

            def swapped_identity(path: Path):
                nonlocal calls
                if path.resolve() != installed.resolve():
                    return real_path_identity(path)
                calls += 1
                if calls == 1:
                    return original_identity
                return original_identity[0], original_identity[1] + 1, original_identity[2]

            with mock.patch("scripts.azhou_hub._path_identity", side_effect=swapped_identity):
                result, payload = self._json_main(
                    ["uninstall", "--receipt", str(receipt), "--target", str(target), "--apply", "--json"],
                    root=root,
                )

            self.assertEqual(1, result)
            self.assertEqual("partial", payload["status"])
            self.assertTrue((installed / "SKILL.md").is_file())

    def _simulated_reboot(self, installed: Path, *, device_delta: int = 1, inode_delta: int = 0):
        real_identity = azhou_hub._path_identity
        changed_path = installed.resolve()

        def observe(path: Path):
            observed = real_identity(path)
            if observed is not None and path.resolve() == changed_path:
                return observed[0] + device_delta, observed[1] + inode_delta, observed[2]
            return observed

        return observe

    def test_doctor_accepts_a_device_only_change_after_reboot(self) -> None:
        for mode in ("link", "copy"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as directory:
                root, target, receipt = self._managed_fixture(directory, mode=mode)
                installed = target / "sample"
                with mock.patch("scripts.azhou_hub._path_identity", side_effect=self._simulated_reboot(installed)):
                    result, report = self._json_main(["doctor", "--skill", "sample", "--target", str(target), "--json"], root=root)
                self.assertEqual(0, result, report)
                self.assertTrue(report["valid"], report)
                checks = {check["name"]: check for check in report["checks"]}
                self.assertEqual("pass", checks["target:hub-receipts"]["status"])
                self.assertEqual("pass", checks["target:sample"]["status"])
                self.assertIn("1 checkout-managed receipt(s) verified", checks["target:hub-receipts"]["details"])

    def test_lifecycle_previews_accept_a_device_only_change_after_reboot(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, target, receipt = self._managed_fixture(directory, mode="copy")
            installed = target / "sample"
            rebooted = self._simulated_reboot(installed)
            with mock.patch("scripts.azhou_hub._path_identity", side_effect=rebooted):
                result, repair = self._json_main(["repair", "--receipt", str(receipt), "--target", str(target), "--json"], root=root)
                self.assertEqual(0, result, repair)
                self.assertEqual(("dry_run", "current"), (repair["status"], repair["skills"][0]["status"]))
                result, uninstall = self._json_main(["uninstall", "--receipt", str(receipt), "--target", str(target), "--json"], root=root)
                self.assertEqual(0, result, uninstall)
                self.assertEqual(("dry_run", "current"), (uninstall["status"], uninstall["skills"][0]["status"]))
                result, same_mode = self._json_main(
                    ["migrate", "--receipt", str(receipt), "--target", str(target), "--mode", "copy", "--json"], root=root,
                )
                self.assertEqual(0, result, same_mode)
                self.assertEqual(("dry_run", "current"), (same_mode["status"], same_mode["skills"][0]["status"]))
                result, switch = self._json_main(
                    ["migrate", "--receipt", str(receipt), "--target", str(target), "--mode", "link", "--json"], root=root,
                )
                self.assertEqual(0, result, switch)
                self.assertEqual(("dry_run", "planned"), (switch["status"], switch["skills"][0]["status"]))
            self.assertTrue((installed / "SKILL.md").is_file())
            self.assertEqual("copy", json.loads(receipt.read_text(encoding="utf-8"))["mode"])

    def test_repair_and_migrate_apply_succeed_after_a_device_only_change(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, target, receipt = self._managed_fixture(directory, mode="copy")
            installed = target / "sample"
            with mock.patch("scripts.azhou_hub._path_identity", side_effect=self._simulated_reboot(installed)):
                result, payload = self._json_main(
                    ["repair", "--receipt", str(receipt), "--target", str(target), "--apply", "--json"], root=root,
                )
                self.assertEqual(0, result, payload)
                self.assertEqual("pass", payload["status"])
                self.assertEqual("current", payload["skills"][0]["status"])
                self.assertTrue((installed / "SKILL.md").is_file())
                result, payload = self._json_main(
                    ["migrate", "--receipt", str(receipt), "--target", str(target), "--mode", "link", "--apply", "--json"], root=root,
                )
                self.assertEqual(0, result, payload)
                self.assertEqual("pass", payload["status"])
                self.assertTrue(installed.is_symlink())
                self.assertEqual("link", json.loads(receipt.read_text(encoding="utf-8"))["mode"])

    def test_uninstall_apply_succeeds_after_a_device_only_change(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, target, receipt = self._managed_fixture(directory, mode="copy")
            installed = target / "sample"
            with mock.patch("scripts.azhou_hub._path_identity", side_effect=self._simulated_reboot(installed)):
                result, payload = self._json_main(
                    ["uninstall", "--receipt", str(receipt), "--target", str(target), "--apply", "--json"], root=root,
                )
            self.assertEqual(0, result, payload)
            self.assertEqual("pass", payload["status"])
            self.assertEqual("removed", payload["skills"][0]["status"])
            self.assertFalse(installed.exists())
            records = list((target / ".azhou" / "hub" / "uninstalled").iterdir())
            self.assertEqual(1, len(records))
            self.assertTrue(os.path.samefile(records[0], receipt))

    def test_an_inode_difference_still_conflicts_after_a_device_change(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, target, receipt = self._managed_fixture(directory, mode="copy")
            installed = target / "sample"
            rebooted = self._simulated_reboot(installed, inode_delta=1)
            with mock.patch("scripts.azhou_hub._path_identity", side_effect=rebooted):
                result, payload = self._json_main(
                    ["uninstall", "--receipt", str(receipt), "--target", str(target), "--apply", "--json"], root=root,
                )
            self.assertEqual(1, result, payload)
            self.assertEqual("fail", payload["status"])
            self.assertFalse(payload["applied"])
            self.assertEqual("conflict", payload["skills"][0]["status"])
            self.assertIn("managed artifact identity differs from receipt", payload["skills"][0]["details"])
            self.assertTrue((installed / "SKILL.md").is_file())

    @unittest.skipIf(os.name == "nt", "POSIX permission bits")
    def test_a_mode_difference_still_conflicts_after_a_device_change(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, target, receipt = self._managed_fixture(directory, mode="copy")
            installed = target / "sample"
            recorded_mode = json.loads(receipt.read_text(encoding="utf-8"))["skills"][0]["installed_identity"]["mode"]
            installed.chmod(recorded_mode ^ 0o200)
            self.assertNotEqual(recorded_mode, azhou_hub._path_identity(installed)[2])
            with mock.patch("scripts.azhou_hub._path_identity", side_effect=self._simulated_reboot(installed)):
                result, payload = self._json_main(
                    ["uninstall", "--receipt", str(receipt), "--target", str(target), "--apply", "--json"], root=root,
                )
            self.assertEqual(1, result, payload)
            self.assertEqual("fail", payload["status"])
            self.assertEqual("conflict", payload["skills"][0]["status"])
            self.assertIn("managed artifact identity differs from receipt", payload["skills"][0]["details"])
            self.assertTrue((installed / "SKILL.md").is_file())

    def test_byte_drift_still_conflicts_after_a_device_change(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, target, receipt = self._managed_fixture(directory, mode="copy")
            installed = target / "sample"
            content = installed / "SKILL.md"
            changed = content.read_bytes() + b"\nuser change\n"
            content.write_bytes(changed)
            with mock.patch("scripts.azhou_hub._path_identity", side_effect=self._simulated_reboot(installed)):
                result, payload = self._json_main(
                    ["uninstall", "--receipt", str(receipt), "--target", str(target), "--apply", "--json"], root=root,
                )
            self.assertEqual(1, result, payload)
            self.assertEqual("fail", payload["status"])
            self.assertEqual("conflict", payload["skills"][0]["status"])
            self.assertIn("managed copy digest differs", payload["skills"][0]["details"])
            self.assertEqual(changed, content.read_bytes())

    def test_new_receipts_keep_recording_the_live_identity_after_reboot(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, _source, target = self._fixture_repo(directory)
            receipt = target / ".azhou" / "hub" / "receipts" / "sample.json"
            installed = target / "sample"
            argv = [
                "setup", "--managed", "--receipt", str(receipt), "--skill", "sample",
                "--target", str(target), "--mode", "copy", "--apply", "--json",
            ]
            with mock.patch("scripts.azhou_hub._path_identity", side_effect=self._simulated_reboot(installed)):
                result, payload = self._json_main(argv, root=root)
                live = azhou_hub._identity_payload(azhou_hub._path_identity(installed))
            self.assertEqual(0, result, payload)
            self.assertEqual("pass", payload["status"])
            self.assertIsNotNone(live)
            recorded = json.loads(receipt.read_text(encoding="utf-8"))["skills"][0]["installed_identity"]
            self.assertEqual(live, recorded)

    def _simulated_reboot_of(self, *paths: Path):
        real_identity = azhou_hub._path_identity
        renumbered = {path.resolve() for path in paths}

        def observe(path: Path):
            observed = real_identity(path)
            if observed is not None and path.resolve() in renumbered:
                return observed[0] + 1, observed[1], observed[2]
            return observed

        return observe

    def test_uninstall_record_survives_a_device_only_change_after_reboot(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, target, receipt = self._managed_fixture(directory, mode="copy")
            result, payload = self._json_main(
                ["uninstall", "--receipt", str(receipt), "--target", str(target), "--apply", "--json"], root=root,
            )
            self.assertEqual(0, result, payload)
            records = list((target / ".azhou" / "hub" / "uninstalled").iterdir())
            self.assertEqual(1, len(records))
            with mock.patch("scripts.azhou_hub._path_identity", side_effect=self._simulated_reboot_of(receipt, *records)):
                result, report = self._json_main(["doctor", "--skill", "sample", "--target", str(target), "--json"], root=root)
                self.assertEqual(0, result, report)
                self.assertEqual("pass", self._receipt_row(report)["status"], report)
                result, payload = self._json_main(
                    ["setup", "--skill", "sample", "--target", str(target), "--mode", "copy", "--json"], root=root, auto_plan=False,
                )
                self.assertEqual(1, result, payload)
                self.assertIn("archive the uninstalled receipt", payload["skills"][0]["details"])
                result, payload = self._json_main(
                    ["uninstall", "--receipt", str(receipt), "--target", str(target), "--apply", "--json"], root=root,
                )
            self.assertEqual(0, result, payload)
            self.assertEqual("already_absent", payload["skills"][0]["status"])

    def test_namespace_migration_accepts_a_device_only_change_after_reboot(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, target, current_receipt = self._managed_fixture(directory, mode="copy")
            legacy_receipt = target / ".azhou-ai-hub" / "receipts" / "sample.json"
            legacy_receipt.parent.mkdir(parents=True)
            shutil.copy2(current_receipt, legacy_receipt)
            shutil.rmtree(target / ".azhou")
            with mock.patch("scripts.azhou_hub._path_identity", side_effect=self._simulated_reboot(target / "sample")):
                result, planned = self._json_main(["migrate-receipts", "--target", str(target), "--json"], root=root)
                self.assertEqual(0, result, planned)
                self.assertEqual("planned", planned["status"])
                result, migrated = self._json_main(
                    ["migrate-receipts", "--target", str(target), "--apply", "--plan-id", planned["planId"], "--json"], root=root,
                )
            self.assertEqual(0, result, migrated)
            self.assertEqual("migrated", migrated["status"])
            self.assertTrue(legacy_receipt.is_file())
            self.assertTrue(current_receipt.is_file())
            self.assertTrue((target / "sample" / "SKILL.md").is_file())

    @unittest.skipUnless(shutil.which("git"), "git is unavailable")
    def test_doctor_keeps_the_moved_on_route_after_a_device_only_change(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, source, _target = self._git_fixture_repo(directory)
            target = _target.resolve()
            result, installed = self._json_main(
                ["setup", "--managed", "--skill", "sample", "--target", str(target), "--mode", "copy", "--apply", "--json"], root=root,
            )
            self.assertEqual(0, result, installed)
            self._move_fixture_checkout_on(root, source)

            with mock.patch("scripts.azhou_hub._path_identity", side_effect=self._simulated_reboot(target / "sample")):
                result, report = self._json_main(["doctor", "--skill", "sample", "--target", str(target), "--json"], root=root)

            self.assertEqual(1, result, report)
            self.assertEqual("unhealthy", report["status"])
            checks = {check["name"]: check for check in report["checks"]}
            self.assertEqual("pass", checks["target:sample"]["status"], checks)
            self.assertIn("matches its receipt; the checkout has moved on since install", checks["target:sample"]["details"])
            self.assertEqual("fail", checks["target:hub-receipts"]["status"])
            self.assertIn("source digest or path no longer matches receipt", checks["target:hub-receipts"]["details"])

    def test_migrate_same_target_dry_run_and_success(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, target, receipt = self._managed_fixture(directory, mode="link")
            result, payload = self._json_main(["migrate", "--receipt", str(receipt), "--target", str(target), "--mode", "copy", "--json"], root=root)
            self.assertEqual(0, result)
            self.assertEqual("dry_run", payload["status"])
            self.assertTrue((target / "sample").is_symlink())
            result, payload = self._json_main(["migrate", "--receipt", str(receipt), "--target", str(target), "--mode", "copy", "--apply", "--json"], root=root)
            self.assertEqual(0, result)
            self.assertTrue((target / "sample").is_dir())
            self.assertFalse((target / "sample").is_symlink())
            self.assertEqual("copy", json.loads(receipt.read_text(encoding="utf-8"))["mode"])

    def test_migrate_same_mode_refuses_a_replaced_managed_artifact(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, target, receipt = self._managed_fixture(directory, mode="link")
            installed = target / "sample"
            installed.unlink()
            installed.mkdir()
            (installed / "SKILL.md").write_text("owned by user\n", encoding="utf-8")

            result, payload = self._json_main(
                ["migrate", "--receipt", str(receipt), "--target", str(target), "--mode", "link", "--apply", "--json"],
                root=root,
            )

            self.assertEqual(1, result)
            self.assertEqual("fail", payload["status"])
            self.assertEqual("conflict", payload["skills"][0]["status"])
            self.assertEqual("owned by user\n", (installed / "SKILL.md").read_text(encoding="utf-8"))

    def test_migrate_failure_keeps_old_installation_or_reports_partial(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, target, receipt = self._managed_fixture(directory, mode="link")
            with mock.patch("scripts.azhou_hub._write_receipt", side_effect=OSError("receipt unavailable")):
                result, payload = self._json_main(["migrate", "--receipt", str(receipt), "--target", str(target), "--mode", "copy", "--apply", "--json"], root=root)
            self.assertEqual(1, result)
            self.assertIn(payload["status"], {"partial", "rolled_back"})
            self.assertTrue((target / "sample").is_symlink())
            self.assertEqual("link", json.loads(receipt.read_text(encoding="utf-8"))["mode"])

    def test_migrate_preserves_destination_created_after_backup(self) -> None:
        for identical in (False, True):
            with self.subTest(identical=identical), tempfile.TemporaryDirectory() as directory:
                root, target, receipt = self._managed_fixture(directory, mode="link")
                destination = target / "sample"
                real_replace = os.replace
                real_publish = azhou_hub._publish_exclusively
                external_identity = None

                def create_external(source, backup):
                    nonlocal external_identity
                    if Path(source) == destination.parent.resolve() / destination.name and ".backup-" in Path(backup).name:
                        if identical:
                            shutil.copytree(root / "skills/sample", destination)
                        else:
                            destination.mkdir()
                        external_identity = azhou_hub._path_identity(destination)

                def replace_and_race(source, backup):
                    real_replace(source, backup)
                    create_external(source, backup)

                def publish_and_race(source, backup):
                    real_publish(source, backup)
                    create_external(source, backup)

                with mock.patch.object(azhou_hub.os, "replace", side_effect=replace_and_race), mock.patch.object(azhou_hub, "_publish_exclusively", side_effect=publish_and_race):
                    result, payload = self._json_main(["migrate", "--receipt", str(receipt), "--target", str(target), "--mode", "copy", "--apply", "--json"], root=root)

                self.assertEqual(1, result)
                self.assertEqual("partial", payload["status"])
                self.assertIsNotNone(external_identity)
                self.assertEqual(external_identity, azhou_hub._path_identity(destination))
                self.assertEqual(identical, (destination / "SKILL.md").exists())
                backups = list(target.glob(".sample.backup-*"))
                self.assertEqual(1, len(backups))
                self.assertTrue(backups[0].is_symlink())
                self.assertEqual(backups[0].name, Path(payload["backups"][0]).name)
                self.assertIn("inspect the destination and retained backup", payload["next_action"])
                self.assertEqual("link", json.loads(receipt.read_text(encoding="utf-8"))["mode"])
                output = io.StringIO()
                with redirect_stdout(output):
                    azhou_hub._print_lifecycle("migrate", payload, target)
                self.assertIn(backups[0].name, output.getvalue())
                self.assertIn("inspect the destination and retained backup", output.getvalue())

    @unittest.skipIf(os.name == "nt", "POSIX permission bits")
    def test_managed_setup_enforces_private_receipt_directory_permissions(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            _, target, receipt = self._managed_fixture(directory, mode="copy")
            for private_dir in (
                target / ".azhou",
                target / ".azhou" / "hub",
                target / ".azhou" / "hub" / "receipts",
            ):
                self.assertEqual(0o700, stat.S_IMODE(private_dir.stat().st_mode), private_dir)
            self.assertEqual(0o600, stat.S_IMODE(receipt.stat().st_mode), receipt)

    def _redirect_receipt_location(self, kind: str, receipt: Path, spare: Path) -> None:
        unrelated = receipt.parent.parent.parent / f"unrelated-{kind}"
        unrelated.mkdir()
        (unrelated / "marker.txt").write_text("unrelated\n", encoding="utf-8")
        unrelated.chmod(0o755)
        if kind == "leaf":
            victim = unrelated / "victim.txt"
            victim.write_text("precious-data\n", encoding="utf-8")
            if receipt.parent.exists():
                receipt.rename(spare / "original-receipt.json")
            else:
                receipt.parent.mkdir(parents=True)
            receipt.symlink_to(victim)
            return
        if receipt.parent.exists():
            receipt.parent.rename(spare / "moved-receipts")
        receipt.parent.symlink_to(unrelated, target_is_directory=True)

    def _assert_redirected_content_is_untouched(self, receipt: Path, kind: str, spare: Path, receipt_bytes: bytes | None) -> None:
        unrelated = receipt.parent.parent.parent / f"unrelated-{kind}"
        self.assertEqual(0o755, stat.S_IMODE(unrelated.stat().st_mode), unrelated)
        expected = ["marker.txt", "victim.txt"] if kind == "leaf" else ["marker.txt"]
        self.assertEqual(expected, sorted(path.name for path in unrelated.iterdir()))
        if kind == "leaf":
            self.assertEqual("precious-data\n", (unrelated / "victim.txt").read_text(encoding="utf-8"))
        if receipt_bytes is not None:
            saved = spare / ("original-receipt.json" if kind == "leaf" else "moved-receipts/sample.json")
            self.assertEqual(receipt_bytes, saved.read_bytes())
        held = receipt.parent if kind == "leaf" else spare / "moved-receipts"
        if receipt_bytes is not None or kind == "leaf":
            self.assertEqual(["sample.json"], sorted(path.name for path in held.iterdir()))

    def _assert_redirected_receipt_fails_closed(self, command: str, mode: str, kind: str) -> None:
        with tempfile.TemporaryDirectory() as directory:
            if command == "setup":
                root, _source, installed_root = self._fixture_repo(directory)
                installed_root.mkdir()
            else:
                _root, installed_root, _receipt = self._managed_fixture(directory, mode=mode)
                root = _root
            target = installed_root.resolve()
            receipt = target / ".azhou" / "hub" / "receipts" / "sample.json"
            installed = target / "sample"
            spare = Path(directory) / "spare"
            spare.mkdir()
            receipt_bytes = None if command == "setup" else receipt.read_bytes()

            def redirect() -> None:
                self._redirect_receipt_location(kind, receipt, spare)

            common = ["--receipt", str(receipt), "--target", str(target)]
            if command == "setup":
                argv = ["setup", "--managed", "--skill", "sample", "--mode", mode, *common, "--apply", "--json"]
                new_receipt = azhou_hub._new_receipt

                def redirect_then_build(*args, **kwargs):
                    redirect()
                    return new_receipt(*args, **kwargs)

                with mock.patch.object(azhou_hub, "_new_receipt", side_effect=redirect_then_build):
                    result, payload = self._json_main(argv, root=root)
            elif command == "repair":
                shutil.rmtree(installed) if mode == "copy" else installed.unlink()
                copy_package, symlink_to = azhou_hub._copy_package, Path.symlink_to

                def copy_then_redirect(source_path: Path, destination: Path) -> None:
                    copy_package(source_path, destination)
                    if destination == installed:
                        redirect()

                def link_then_redirect(self: Path, link_target: Path, *, target_is_directory: bool = False) -> None:
                    symlink_to(self, link_target, target_is_directory=target_is_directory)
                    if self == installed:
                        redirect()

                with mock.patch.object(azhou_hub, "_copy_package", side_effect=copy_then_redirect), \
                        mock.patch.object(Path, "symlink_to", link_then_redirect):
                    result, payload = self._json_main(["repair", *common, "--apply", "--json"], root=root)
            else:
                publish, redirected = azhou_hub._publish_exclusively, []

                def publish_then_redirect(source_path: Path, destination: Path) -> None:
                    publish(source_path, destination)
                    if not redirected and Path(source_path) == installed:
                        redirected.append(True)
                        redirect()

                with mock.patch.object(azhou_hub, "_publish_exclusively", side_effect=publish_then_redirect):
                    result, payload = self._json_main(
                        ["migrate", *common, "--mode", "copy" if mode == "link" else "link", "--apply", "--json"], root=root,
                    )
                self.assertEqual([True], redirected)

            self.assertEqual(1, result, payload)
            self.assertEqual("rolled_back", payload["status"], payload)
            self.assertFalse(payload["applied"])
            self.assertIn("symlink", json.dumps(payload))
            if command == "migrate":
                self.assertEqual(mode == "link", installed.is_symlink())
                self.assertEqual((root / "skills/sample/SKILL.md").read_bytes(), (installed / "SKILL.md").read_bytes())
            else:
                self.assertFalse(installed.exists() or installed.is_symlink())
            self._assert_redirected_content_is_untouched(receipt, kind, spare, receipt_bytes)
            self.assertEqual([], list(target.glob(".sample.*")))

            failure = payload["error"]
            self.assertIn("then run this command again", failure)
            if kind == "leaf":
                self.assertIn(f"receipt path contains a symlink: {receipt}", failure)
            shown = io.StringIO()
            with redirect_stdout(shown):
                if command == "setup":
                    azhou_hub._print_setup(payload)
                else:
                    azhou_hub._print_lifecycle(command, payload, target)
            if command == "setup":
                self.assertEqual("rolled_back", payload["skills"][0]["status"], payload)
                self.assertIn("installed, then removed when the setup was rolled back", payload["skills"][0]["details"])
                self.assertIn("installed and then removed; nothing from this setup remains on disk. ", failure)
                self.assertIn(f"remains on disk. {'Remove the symlink' if kind == 'leaf' else 'Check'} ", failure)
                self.assertIn("[ROLLED_BACK] sample:", shown.getvalue())
                self.assertNotIn("[INSTALLED]", shown.getvalue())
            else:
                expected = "The rebuilt files were removed; nothing from this command remains on disk. " if command == "repair" else "previous installation is back in place"
                self.assertIn(expected, failure)
                headline = "repair failed verification: " if command == "repair" else "migration failed: "
                self.assertTrue(shown.getvalue().splitlines()[1].startswith(headline), shown.getvalue())

    @unittest.skipIf(os.name == "nt", "POSIX directory descriptors publish the receipt")
    def test_receipt_publication_fails_closed_when_its_location_becomes_a_symlink(self) -> None:
        for command in ("setup", "repair", "migrate"):
            for mode in ("link", "copy"):
                for kind in ("directory", "leaf"):
                    with self.subTest(command=command, mode=mode, kind=kind):
                        self._assert_redirected_receipt_fails_closed(command, mode, kind)

    @unittest.skipIf(os.name == "nt", "POSIX directory descriptors publish the receipt")
    def test_receipt_publication_fails_closed_when_the_receipts_directory_moves_after_it_was_opened(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, _source, target = self._fixture_repo(directory)
            target = target.resolve()
            target.mkdir()
            receipt = target / ".azhou" / "hub" / "receipts" / "sample.json"
            unrelated = target / "unrelated"
            unrelated.mkdir()
            moved = Path(directory) / "moved-receipts"
            fchmod = os.fchmod
            moved_after_open = []

            def secure_then_move(fd: int, mode: int) -> None:
                fchmod(fd, mode)
                if not moved_after_open and receipt.parent.is_dir() and os.fstat(fd).st_ino == receipt.parent.stat().st_ino:
                    moved_after_open.append(True)
                    receipt.parent.rename(moved)
                    receipt.parent.symlink_to(unrelated, target_is_directory=True)

            with mock.patch.object(azhou_hub.os, "fchmod", side_effect=secure_then_move):
                result, payload = self._json_main(
                    ["setup", "--managed", "--receipt", str(receipt), "--skill", "sample", "--target", str(target),
                     "--mode", "copy", "--apply", "--json"],
                    root=root,
                )

            self.assertEqual(1, result, payload)
            self.assertEqual("rolled_back", payload["status"], payload)
            self.assertEqual([True], moved_after_open)
            self.assertFalse((target / "sample").exists() or (target / "sample").is_symlink())
            self.assertEqual([], list(unrelated.iterdir()))
            self.assertEqual(0o755, stat.S_IMODE(unrelated.stat().st_mode))

    def test_receipt_publication_requires_the_receipt_target(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "installed"
            with self.assertRaises(azhou_hub.PackageError):
                azhou_hub._write_receipt(target / "receipt.json", {"schema": azhou_hub.RECEIPT_SCHEMA})
            self.assertFalse(target.exists())

    @unittest.skipIf(os.name == "nt", "POSIX directory descriptors publish the receipt")
    def test_receipt_publication_never_follows_a_symlinked_receipt_leaf(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, _source, target = self._fixture_repo(directory)
            target = target.resolve()
            target.mkdir()
            receipts = target / ".azhou" / "hub" / "receipts"
            receipts.mkdir(parents=True)
            victims = target / "unrelated-leaf"
            victims.mkdir()
            victims.chmod(0o755)
            victim = victims / "victim.txt"
            victim.write_text("precious-data\n", encoding="utf-8")
            (receipts / "sample.json").symlink_to(victim)

            with self.assertRaises(azhou_hub.PackageError):
                azhou_hub._write_receipt(receipts / "sample.json", {"schema": azhou_hub.RECEIPT_SCHEMA, "target": str(target)})

            self.assertEqual("precious-data\n", victim.read_text(encoding="utf-8"))
            self.assertEqual(0o755, stat.S_IMODE(victims.stat().st_mode))
            self.assertTrue((receipts / "sample.json").is_symlink())
            self.assertEqual([], list(receipts.glob(".sample.json*")))

    def _commit_fixture(self, root: Path, *, first: bool = False) -> str:
        environment = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
        author = ["-c", "user.name=fixture", "-c", "user.email=fixture@example.invalid", "-c", "commit.gpgsign=false"]
        stages = [["init", "-q"]] if first else []
        stages.extend([["add", "-A"], [*author, "commit", "-q", "-m", "fixture"]])
        for stage in stages:
            subprocess.run(["git", *stage], cwd=root, env=environment, check=True, capture_output=True)
        return subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=root, env=environment, check=True, capture_output=True,
            text=True, encoding="utf-8",
        ).stdout.strip()

    def _git_fixture_repo(self, directory: str) -> tuple[Path, Path, Path]:
        root, source, target = self._fixture_repo(directory)
        self._commit_fixture(root, first=True)
        return root, source, target

    def _move_fixture_checkout_on(self, root: Path, source: Path) -> str:
        source.joinpath("SKILL.md").write_text("sample moved on\n", encoding="utf-8")
        return self._commit_fixture(root)

    @unittest.skipUnless(shutil.which("git"), "git is unavailable")
    def test_doctor_blames_only_the_receipt_row_when_the_checkout_moves_on(self) -> None:
        for mode in ("copy", "link"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as directory:
                root, source, _target = self._git_fixture_repo(directory)
                target = _target.resolve()
                result, installed = self._json_main(
                    ["setup", "--managed", "--skill", "sample", "--target", str(target), "--mode", mode, "--apply", "--json"], root=root,
                )
                self.assertEqual(0, result, installed)
                receipt = json.loads((target / ".azhou/hub/receipts/sample.json").read_text(encoding="utf-8"))
                installed_from = receipt["repo_commit"]
                self.assertRegex(installed_from, r"^[0-9a-f]{40}$")
                current = self._move_fixture_checkout_on(root, source)
                self.assertNotEqual(installed_from, current)

                result, report = self._json_main(["doctor", "--skill", "sample", "--target", str(target), "--json"], root=root)

                self.assertEqual(1, result, report)
                self.assertEqual("unhealthy", report["status"])
                checks = {check["name"]: check for check in report["checks"]}
                self.assertEqual("pass", checks["target:sample"]["status"], checks)
                self.assertIn("matches its receipt; the checkout has moved on since install", checks["target:sample"]["details"])
                self.assertEqual("fail", checks["target:hub-receipts"]["status"])
                details = checks["target:hub-receipts"]["details"]
                self.assertIn("source digest or path no longer matches receipt", details)
                self.assertIn(f"written at commit {installed_from} and this checkout is at {current}", details)
                self.assertIn("Nothing on disk was changed", details)
                receipt_file = target / ".azhou/hub/receipts/sample.json"
                plain = details.replace("'", "")
                self.assertIn(f"check out {installed_from}, run ", plain)
                self.assertIn(
                    f"uninstall --receipt {receipt_file} --target {target} to review the removal and repeat it with "
                    f"--apply, then move {receipt_file} out of {receipt_file.parent}",
                    plain,
                )
                self.assertIn(f"To install again, check out {current} again and run managed setup", plain)

    @unittest.skipUnless(shutil.which("git"), "git is unavailable")
    def test_lifecycle_refusals_name_the_recorded_commit_when_the_checkout_moves_on(self) -> None:
        for mode in ("copy", "link"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as directory:
                root, source, _target = self._git_fixture_repo(directory)
                target = _target.resolve()
                receipt = target / ".azhou" / "hub" / "receipts" / "sample.json"
                installed = target / "sample"
                result, setup = self._json_main(
                    ["setup", "--managed", "--skill", "sample", "--target", str(target), "--mode", mode, "--apply", "--json"], root=root,
                )
                self.assertEqual(0, result, setup)
                receipt_bytes = receipt.read_bytes()
                installed_state = os.readlink(installed) if mode == "link" else (installed / "SKILL.md").read_bytes()
                installed_from = json.loads(receipt_bytes)["repo_commit"]
                current = self._move_fixture_checkout_on(root, source)
                common = ["--receipt", str(receipt), "--target", str(target)]
                commands = {
                    "repair": ["repair", *common],
                    "migrate": ["migrate", *common, "--mode", "copy" if mode == "link" else "link"],
                    "migrate same mode": ["migrate", *common, "--mode", mode],
                    "uninstall": ["uninstall", *common],
                    "managed setup": ["setup", "--managed", "--skill", "sample", "--target", str(target), "--mode", mode],
                }
                for label, argv in commands.items():
                    with self.subTest(command=label):
                        result, payload = self._json_main([*argv, "--json"], root=root)
                        self.assertEqual(1, result, payload)
                        output = json.dumps(payload)
                        self.assertIn("source digest or path no longer matches receipt", output)
                        self.assertIn(f"written at commit {installed_from} and this checkout is at {current}", output)
                        self.assertIn("Nothing on disk was changed", output)
                        plain = output.replace("'", "").replace("\\\\", "\\")
                        self.assertIn(f"check out {installed_from}, run ", plain)
                        self.assertIn(
                            f"uninstall --receipt {receipt} --target {target} to review the removal and repeat it with "
                            f"--apply, then move {receipt} out of {receipt.parent}",
                            plain,
                        )
                        again = {"uninstall": None, "managed setup": "run this command again"}.get(label, "run managed setup")
                        if again is None:
                            self.assertNotIn("To install again", plain)
                        else:
                            self.assertIn(f"To install again, check out {current} again and {again}", plain)
                        self.assertNotIn("different or unowned content", output)
                self.assertEqual(receipt_bytes, receipt.read_bytes())
                self.assertEqual(installed_state, os.readlink(installed) if mode == "link" else (installed / "SKILL.md").read_bytes())
                self.assertEqual(mode == "link", installed.is_symlink())

                refused = io.StringIO()
                with redirect_stdout(refused):
                    result = azhou_hub.main(["uninstall", *common], root=root)

                self.assertEqual(1, result)
                self.assertIn(f"check out {installed_from}, run ", refused.getvalue())
                self.assertNotIn("To install again", refused.getvalue())
                self.assertIn("Nothing on disk was changed", refused.getvalue())

    def test_drift_refusals_without_a_recorded_commit_point_at_the_recorded_source(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, target, receipt = self._managed_fixture(directory, mode="copy")
            source = root / "skills" / "sample"
            source.joinpath("SKILL.md").write_text("sample moved on\n", encoding="utf-8")

            result, payload = self._json_main(
                ["uninstall", "--receipt", str(receipt), "--target", str(target), "--json"], root=root,
            )

            self.assertEqual(1, result, payload)
            details = payload["skills"][0]["details"].replace("'", "")
            self.assertIn("source digest or path no longer matches receipt", details)
            self.assertIn(f"recover the source that matches the receipt at {source.resolve()}", details)
            self.assertIn(
                f"uninstall --receipt {receipt.resolve()} --target {target.resolve()} to review the removal and repeat "
                f"it with --apply, then move {receipt.resolve()} out of {receipt.resolve().parent}",
                details,
            )
            self.assertNotIn("To install again", details)
            self.assertIn("Nothing on disk was changed", details)
            self.assertNotIn("None", details)

    def test_plain_setup_refuses_beside_an_uninstalled_managed_receipt(self) -> None:
        for mode in ("copy", "link"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as directory:
                root, _target, _receipt = self._managed_fixture(directory, mode=mode)
                target = _target.resolve()
                receipt = target / ".azhou" / "hub" / "receipts" / "sample.json"
                result, removed = self._json_main(
                    ["uninstall", "--receipt", str(receipt), "--target", str(target), "--apply", "--json"], root=root,
                )
                self.assertEqual(0, result, removed)
                receipt_bytes = receipt.read_bytes()
                for requested in ("copy", "link"):
                    with self.subTest(requested=requested):
                        result, plan = self._json_main(
                            ["setup", "--skill", "sample", "--target", str(target), "--mode", requested, "--json"], root=root,
                        )
                        self.assertEqual(1, result, plan)
                        self.assertEqual("fail", plan["status"])
                        details = plan["skills"][0]["details"]
                        self.assertIn(str(receipt), details)
                        self.assertIn("Nothing on disk was changed", details)
                        self.assertIn(f"Move {receipt} out of {receipt.parent}", details.replace("'", ""))
                        self.assertIn("then run this command again", details)
                        self.assertFalse((target / "sample").exists() or (target / "sample").is_symlink())
                        self.assertEqual(receipt_bytes, receipt.read_bytes())

                refused = io.StringIO()
                with redirect_stdout(refused):
                    result = azhou_hub.main(["setup", "--skill", "sample", "--target", str(target), "--mode", mode], root=root)

                self.assertEqual(1, result)
                self.assertIn(str(receipt), refused.getvalue())
                self.assertIn(f"Move {receipt} out of {receipt.parent}", refused.getvalue().replace("'", ""))

                receipt.rename(receipt.parent.parent / "archived-sample.json")
                result, installed = self._json_main(
                    ["setup", "--skill", "sample", "--target", str(target), "--mode", mode, "--apply", "--json"], root=root,
                )
                self.assertEqual(0, result, installed)
                self.assertEqual("pass", installed["status"])
                result, report = self._json_main(["doctor", "--skill", "sample", "--target", str(target), "--json"], root=root)
                self.assertEqual(0, result, report)
                checks = {check["name"]: check for check in report["checks"]}
                self.assertEqual(["pass", "pass"], [checks["target:sample"]["status"], checks["target:hub-receipts"]["status"]], report)

    def test_setup_refuses_reinstall_of_uninstall_records_left_by_another_checkout(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "repo"
            source = root / "skills" / "sample"
            source.mkdir(parents=True)
            (source / "SKILL.md").write_text("sample\n", encoding="utf-8")
            (root / "README.md").write_text("fixture\n", encoding="utf-8")
            (root / "docs").mkdir()
            (root / "docs" / "skill-standard.md").write_text("fixture\n", encoding="utf-8")
            (root / "scripts").mkdir()
            (root / "scripts" / "verify.py").write_text("raise SystemExit(0)\n", encoding="utf-8")
            other = Path(directory) / "other-checkout"
            other_source = other / "skills" / "sample"
            other_source.mkdir(parents=True)
            (other_source / "SKILL.md").write_text("sample\n", encoding="utf-8")
            (other / "README.md").write_text("fixture\n", encoding="utf-8")
            (other / "docs").mkdir()
            (other / "docs" / "skill-standard.md").write_text("fixture\n", encoding="utf-8")
            (other / "scripts").mkdir()
            (other / "scripts" / "verify.py").write_text("raise SystemExit(0)\n", encoding="utf-8")
            target = Path(directory) / "installed"
            receipt = target / ".azhou" / "hub" / "receipts" / "sample.json"
            result, payload = self._json_main(
                ["setup", "--managed", "--receipt", str(receipt), "--skill", "sample", "--target", str(target),
                 "--mode", "copy", "--apply", "--json"], root=other,
            )
            self.assertEqual(0, result, payload)
            result, removed = self._json_main(
                ["uninstall", "--receipt", str(receipt), "--target", str(target), "--apply", "--json"], root=other,
            )
            self.assertEqual(0, result, removed)
            records = receipt.parent.parent / "uninstalled"
            with self._unreadable_uninstall_records(records):
                result, plan = self._json_main(
                    ["setup", "--skill", "sample", "--target", str(target), "--mode", "copy", "--json"], root=root,
                )
                self.assertEqual(1, result, plan)
                self.assertEqual("fail", plan["status"])
                details = plan["skills"][0]["details"]
                self.assertIn(str(receipt.resolve()), details)
                self.assertIn("cannot be determined", details)
                self.assertIn("Nothing on disk was changed", details)
                self.assertFalse((target / "sample").exists() or (target / "sample").is_symlink())

                result, managed = self._json_main(
                    ["setup", "--managed", "--receipt", str(receipt.parent / "again.json"), "--skill", "sample",
                     "--target", str(target), "--mode", "copy", "--json"], root=root,
                )
                self.assertEqual(1, result, managed)
                self.assertEqual("fail", managed["status"])
                self.assertIn("cannot be determined", managed["skills"][0]["details"])
                self.assertFalse((target / "sample").exists() or (target / "sample").is_symlink())

    def test_setup_refuses_reinstall_while_uninstall_records_are_unreadable(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, _target, _receipt = self._managed_fixture(directory, mode="copy")
            target, receipt = _target.resolve(), _receipt.resolve()
            other_source = root / "skills" / "other"
            other_source.mkdir()
            (other_source / "SKILL.md").write_text("other\n", encoding="utf-8")
            other_receipt = target / ".azhou" / "hub" / "receipts" / "other.json"
            result, payload = self._json_main(
                ["setup", "--managed", "--receipt", str(other_receipt), "--skill", "other", "--target", str(target),
                 "--mode", "copy", "--apply", "--json"], root=root,
            )
            self.assertEqual(0, result, payload)
            result, removed = self._json_main(
                ["uninstall", "--receipt", str(other_receipt), "--target", str(target), "--apply", "--json"], root=root,
            )
            self.assertEqual(0, result, removed)
            shutil.rmtree(target / "sample")
            records = receipt.parent.parent / "uninstalled"
            with self._unreadable_uninstall_records(records):
                result, plan = self._json_main(
                    ["setup", "--skill", "sample", "--target", str(target), "--mode", "copy", "--json"], root=root,
                )
                self.assertEqual(1, result, plan)
                self.assertEqual("fail", plan["status"])
                details = plan["skills"][0]["details"]
                self.assertIn(str(receipt), details)
                self.assertIn("cannot be determined", details)
                self.assertIn("Nothing on disk was changed", details)
                self.assertFalse((target / "sample").exists() or (target / "sample").is_symlink())

                result, managed = self._json_main(
                    ["setup", "--managed", "--receipt", str(receipt), "--skill", "sample", "--target", str(target),
                     "--mode", "copy", "--json"], root=root,
                )
                self.assertEqual(1, result, managed)
                self.assertEqual("fail", managed["status"])
                self.assertIn("cannot check uninstall record", managed["skills"][0]["details"])
                self.assertFalse((target / "sample").exists() or (target / "sample").is_symlink())

    def test_setup_and_install_direct_a_missing_managed_install_to_repair(self) -> None:
        for mode in ("copy", "link"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as directory:
                root, _source, _target = self._fixture_repo(directory)
                target = (Path(directory) / "workspace" / ".agents" / "skills").resolve()
                target.mkdir(parents=True)
                receipt = target / ".azhou" / "hub" / "receipts" / "sample.json"
                result, setup = self._json_main(
                    ["setup", "--managed", "--skill", "sample", "--target", str(target), "--mode", mode, "--apply", "--json"], root=root,
                )
                self.assertEqual(0, result, setup)
                installed = target / "sample"
                shutil.rmtree(installed) if mode == "copy" else installed.unlink()
                receipt_bytes = receipt.read_bytes()
                variants = (
                    ["setup", "--skill", "sample", "--target", str(target), "--mode", mode, "--json"],
                    ["setup", "--managed", "--skill", "sample", "--target", str(target), "--mode", mode, "--json"],
                    ["install", "--component", "hub-skills", "--workspace", str(target.parent.parent), "--dry-run"],
                )
                for argv in variants:
                    with self.subTest(command=argv[0], managed="--managed" in argv):
                        stdout, stderr = io.StringIO(), io.StringIO()
                        with redirect_stdout(stdout), redirect_stderr(stderr):
                            result = azhou_hub.main(argv, root=root)
                        self.assertEqual(1, result, stdout.getvalue() + stderr.getvalue())
                        output = stdout.getvalue() + stderr.getvalue()
                        self.assertIn("records this skill but its files are absent from the target", output)
                        self.assertIn("Nothing on disk was changed", output)
                        self.assertIn("to review the repair, then repeat it with --apply to restore", output)
                        self.assertFalse(installed.exists() or installed.is_symlink())
                        self.assertEqual(receipt_bytes, receipt.read_bytes())

                result, report = self._json_main(["doctor", "--skill", "sample", "--target", str(target), "--json"], root=root)
                self.assertEqual(1, result, report)
                checks = {check["name"]: check for check in report["checks"]}
                self.assertIn("to review the repair, then repeat it with --apply to restore", checks["target:hub-receipts"]["details"])

                result, repaired = self._json_main(
                    ["repair", "--receipt", str(receipt), "--target", str(target), "--apply", "--json"], root=root,
                )
                self.assertEqual(0, result, repaired)
                self.assertEqual("managed artifact restored from its receipt", repaired["skills"][0]["details"])
                result, report = self._json_main(["doctor", "--skill", "sample", "--target", str(target), "--json"], root=root)
                self.assertEqual(0, result, report)
                checks = {check["name"]: check for check in report["checks"]}
                self.assertEqual(["pass", "pass"], [checks["target:sample"]["status"], checks["target:hub-receipts"]["status"]], report)

    def test_lifecycle_refusals_name_the_uninstalled_receipt_to_archive(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, _target, _receipt = self._managed_fixture(directory, mode="copy")
            target, receipt = _target.resolve(), _receipt.resolve()
            result, removed = self._json_main(
                ["uninstall", "--receipt", str(receipt), "--target", str(target), "--apply", "--json"], root=root,
            )
            self.assertEqual(0, result, removed)
            common = ["--receipt", str(receipt), "--target", str(target)]
            for argv in (
                ["repair", *common],
                ["repair", *common, "--apply"],
                ["migrate", *common, "--mode", "link"],
                ["migrate", *common, "--mode", "link", "--apply"],
            ):
                with self.subTest(command=argv[0], apply="--apply" in argv):
                    result, payload = self._json_main([*argv, "--json"], root=root)
                    self.assertEqual(1, result, payload)
                    self.assertIn(str(receipt), payload["error"])
                    self.assertIn("Nothing on disk was changed", payload["error"])
                    self.assertIn(f"Move {receipt} out of {receipt.parent}", payload["error"].replace("'", ""))
                    self.assertIn("then run managed setup to reinstall", payload["error"])
                    self.assertNotIn("then run setup again", payload["error"])

                stream = io.StringIO()
                with redirect_stdout(stream):
                    self.assertEqual(1, azhou_hub.main(["repair", *common], root=root))
                lines = stream.getvalue().splitlines()
                self.assertTrue(lines[1].startswith("archive the uninstalled receipt"), lines)

    def test_unmanaged_conflicts_explain_how_to_clear_the_existing_content(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, _source, target = self._fixture_repo(directory)
            stale = "installed from an earlier checkout\n"
            installed = target / "sample"
            installed.mkdir(parents=True)
            installed.joinpath("SKILL.md").write_text(stale, encoding="utf-8")
            for mode in ("copy", "link"):
                with self.subTest(mode=mode):
                    result, plan = self._json_main(
                        ["setup", "--skill", "sample", "--target", str(target), "--mode", mode, "--json"], root=root,
                    )
                    self.assertEqual(1, result, plan)
                    self.assertEqual("conflict", plan["skills"][0]["status"])
                    details = plan["skills"][0]["details"]
                    self.assertIn("different or unowned content", details)
                    self.assertIn("This CLI never overwrites it. Nothing on disk was changed.", details)
                    self.assertIn("check it for local edits and move it out of the target, then run this command again", details)
            self.assertEqual(stale, installed.joinpath("SKILL.md").read_text(encoding="utf-8"))

            bulk = root.parent / ".agents" / "skills" / "sample"
            bulk.mkdir(parents=True)
            bulk.joinpath("SKILL.md").write_text(stale, encoding="utf-8")
            stdout, stderr = io.StringIO(), io.StringIO()
            with redirect_stdout(stdout), redirect_stderr(stderr):
                result = azhou_hub.main(["install", "--component", "hub-skills", "--workspace", str(root.parent), "--dry-run"], root=root)
            self.assertEqual(1, result)
            self.assertIn("check it for local edits and move it out of the target", stdout.getvalue())
            self.assertIn("Install blocked", stderr.getvalue())
            self.assertEqual(stale, bulk.joinpath("SKILL.md").read_text(encoding="utf-8"))

            shutil.rmtree(installed)
            elsewhere = Path(directory) / "elsewhere"
            elsewhere.mkdir()
            installed.symlink_to(elsewhere, target_is_directory=True)
            result, plan = self._json_main(
                ["setup", "--skill", "sample", "--target", str(target), "--mode", "link", "--json"], root=root,
            )
            self.assertEqual(1, result, plan)
            details = plan["skills"][0]["details"]
            self.assertIn(f"destination symlink resolves to {elsewhere.resolve()}", details)
            self.assertIn("remove that symlink after confirming nothing depends on it, then run this command again", details)
            self.assertTrue(installed.is_symlink())

    def _two_skill_git_fixture(self, directory: str) -> tuple[Path, Path]:
        root, source, _target = self._fixture_repo(directory)
        second = root / "skills" / "second"
        second.mkdir()
        second.joinpath("SKILL.md").write_text("second\n", encoding="utf-8")
        self._commit_fixture(root, first=True)
        return root, source

    def _receipt_row(self, report: dict) -> dict:
        return next(check for check in report["checks"] if check["name"] == "target:hub-receipts")

    def _command_words(self, command: str) -> list[str]:
        if os.name == "nt":
            self.assertTrue(command.startswith("& "), command)
            return [word.replace("''", "'") for word in re.findall(r"'((?:[^']|'')*)'", command)]
        return shlex.split(command)

    @unittest.skipUnless(shutil.which("git"), "git is unavailable")
    def test_doctor_explains_every_stale_managed_install_not_only_the_first(self) -> None:
        for mode in ("copy", "link"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as directory:
                root, _source = self._two_skill_git_fixture(directory)
                target = (Path(directory) / "installed").resolve()
                for name in ("sample", "second"):
                    result, installed = self._json_main(
                        ["setup", "--managed", "--skill", name, "--target", str(target), "--mode", mode, "--apply", "--json"],
                        root=root,
                    )
                    self.assertEqual(0, result, installed)
                for name in ("sample", "second"):
                    (root / "skills" / name / "SKILL.md").write_text(f"{name} moved on\n", encoding="utf-8")
                current = self._commit_fixture(root)

                result, report = self._json_main(
                    ["doctor", "--skill", "sample", "--skill", "second", "--target", str(target), "--json"], root=root,
                )

                self.assertEqual(1, result, report)
                checks = {check["name"]: check for check in report["checks"]}
                for name in ("sample", "second"):
                    self.assertEqual("pass", checks[f"target:{name}"]["status"], checks)
                    self.assertIn(
                        "matches its receipt; the checkout has moved on since install", checks[f"target:{name}"]["details"],
                    )
                self.assertEqual("fail", checks["target:hub-receipts"]["status"])
                details = checks["target:hub-receipts"]["details"]
                for name in ("sample", "second"):
                    self.assertIn(f"{name}.json: source digest or path no longer matches receipt", details)
                self.assertEqual(2, details.count(f"this checkout is at {current}"))
                self.assertEqual(2, details.count("Nothing on disk was changed"))

    @unittest.skipUnless(shutil.which("git"), "git is unavailable")
    def test_plain_setup_and_install_route_a_stale_managed_copy_instead_of_calling_it_foreign(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, source, _target = self._git_fixture_repo(directory)
            workspace = Path(directory) / "workspace"
            target = (workspace / ".agents" / "skills").resolve()
            target.mkdir(parents=True)
            receipt = target / ".azhou" / "hub" / "receipts" / "sample.json"
            result, installed = self._json_main(
                ["setup", "--managed", "--skill", "sample", "--target", str(target), "--mode", "copy", "--apply", "--json"],
                root=root,
            )
            self.assertEqual(0, result, installed)
            installed_from = json.loads(receipt.read_text(encoding="utf-8"))["repo_commit"]
            current = self._move_fixture_checkout_on(root, source)
            installed_bytes = (target / "sample" / "SKILL.md").read_bytes()

            result, plan = self._json_main(
                ["setup", "--skill", "sample", "--target", str(target), "--mode", "copy", "--json"], root=root,
            )
            self.assertEqual(1, result, plan)
            self.assertEqual("conflict", plan["skills"][0]["status"])
            details = plan["skills"][0]["details"].replace("'", "")
            self.assertIn(f"written at commit {installed_from} and this checkout is at {current}", details)
            self.assertIn(f"check out {installed_from}, run ", details)
            self.assertIn(f"To install again, check out {current} again and run this command again", details)
            self.assertIn(
                f"uninstall --receipt {receipt} --target {target} to review the removal and repeat it with --apply, "
                f"then move {receipt} out of {receipt.parent}",
                details,
            )
            self.assertIn("Nothing on disk was changed", details)
            self.assertNotIn("move it out of the target", details)

            stdout, stderr = io.StringIO(), io.StringIO()
            with redirect_stdout(stdout), redirect_stderr(stderr):
                result = azhou_hub.main(
                    ["install", "--component", "hub-skills", "--workspace", str(workspace), "--dry-run"], root=root,
                )
            self.assertEqual(1, result)
            self.assertIn(f"check out {installed_from}, run ", stdout.getvalue())
            self.assertIn(f"To install again, check out {current} again and run this command again", stdout.getvalue())
            self.assertIn("Nothing on disk was changed", stdout.getvalue())
            self.assertNotIn("move it out of the target", stdout.getvalue() + stderr.getvalue())
            self.assertEqual(installed_bytes, (target / "sample" / "SKILL.md").read_bytes())

    def test_plain_setup_over_a_healthy_managed_installation_names_the_uninstall_route(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, _target, _receipt = self._managed_fixture(directory, mode="copy")
            target, receipt = _target.resolve(), _receipt.resolve()

            result, plan = self._json_main(
                ["setup", "--skill", "sample", "--target", str(target), "--mode", "link", "--json"], root=root,
            )
            self.assertEqual(1, result, plan)
            self.assertEqual("conflict", plan["skills"][0]["status"])
            details = plan["skills"][0]["details"].replace("'", "")
            self.assertIn(f"destination holds the managed copy installation that {receipt} records", details)
            self.assertIn("Nothing on disk was changed", details)
            self.assertIn("to review the removal, repeat it with --apply", details)
            self.assertNotIn("move it out of the target", details)
            self.assertTrue((target / "sample" / "SKILL.md").is_file())

            result, removed = self._json_main(
                ["uninstall", "--receipt", str(receipt), "--target", str(target), "--apply", "--json"], root=root,
            )
            self.assertEqual(0, result, removed)
            receipt.rename(receipt.parent.parent / "archived-sample.json")
            result, installed = self._json_main(
                ["setup", "--skill", "sample", "--target", str(target), "--mode", "link", "--apply", "--json"], root=root,
            )
            self.assertEqual(0, result, installed)
            self.assertEqual("pass", installed["status"])
            self.assertTrue((target / "sample").is_symlink())

    def test_a_rolled_back_setup_reports_every_removed_skill_as_rolled_back(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, _source, target = self._fixture_repo(directory)
            second = root / "skills" / "second"
            second.mkdir()
            second.joinpath("SKILL.md").write_text("second\n", encoding="utf-8")
            command = ["setup", "--skill", "sample", "--skill", "second", "--target", str(target), "--mode", "copy"]
            result, plan = self._json_main([*command, "--json"], root=root)
            self.assertEqual(0, result, plan)
            copy_package = azhou_hub._copy_package

            def fail_the_second(source_path: Path, destination: Path) -> None:
                if destination.name == "second":
                    raise OSError("disk full")
                copy_package(source_path, destination)

            with mock.patch.object(azhou_hub, "_copy_package", side_effect=fail_the_second):
                result, payload = self._json_main([*command, "--apply", "--plan-id", plan["planId"], "--json"], root=root)
            self.assertEqual(1, result, payload)
            self.assertEqual("rolled_back", payload["status"])
            rows = {row["name"]: row for row in payload["skills"]}
            self.assertEqual("rolled_back", rows["sample"]["status"])
            self.assertIn("installed, then removed when the setup was rolled back", rows["sample"]["details"])
            self.assertIn("disk full", rows["sample"]["details"])
            self.assertEqual("error", rows["second"]["status"])
            self.assertFalse((target / "sample").exists())
            self.assertFalse((target / "second").exists())

            shown = io.StringIO()
            with redirect_stdout(shown):
                azhou_hub._print_setup(payload)
            self.assertIn("[ROLLED_BACK] sample:", shown.getvalue())
            self.assertNotIn("[INSTALLED]", shown.getvalue())

    def test_a_partially_rolled_back_setup_names_the_skill_left_in_place(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, _source, target = self._fixture_repo(directory)
            second = root / "skills" / "second"
            second.mkdir()
            second.joinpath("SKILL.md").write_text("second\n", encoding="utf-8")
            command = ["setup", "--skill", "sample", "--skill", "second", "--target", str(target), "--mode", "copy"]
            result, plan = self._json_main([*command, "--json"], root=root)
            self.assertEqual(0, result, plan)
            copy_package = azhou_hub._copy_package

            def fail_the_second(source_path: Path, destination: Path) -> None:
                if destination.name == "second":
                    (target / "sample" / "SKILL.md").write_text("edited by someone else\n", encoding="utf-8")
                    raise OSError("disk full")
                copy_package(source_path, destination)

            with mock.patch.object(azhou_hub, "_copy_package", side_effect=fail_the_second):
                result, payload = self._json_main([*command, "--apply", "--plan-id", plan["planId"], "--json"], root=root)
            self.assertEqual(1, result, payload)
            self.assertEqual("partial", payload["status"])
            rows = {row["name"]: row for row in payload["skills"]}
            self.assertEqual("left_in_place", rows["sample"]["status"])
            self.assertIn("left in place because it changed or could not be removed: disk full", rows["sample"]["details"])
            self.assertIn("do not automatically delete or retry.", rows["sample"]["details"])
            self.assertEqual("error", rows["second"]["status"])
            self.assertEqual("edited by someone else\n", (target / "sample" / "SKILL.md").read_text(encoding="utf-8"))
            self.assertFalse((target / "second").exists())

    def test_printed_repair_step_is_a_complete_command_that_previews_then_applies(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, _source, _plain = self._fixture_repo(directory)
            target = (Path(directory) / "sp ace" / "installed").resolve()
            receipt = target / ".azhou" / "hub" / "receipts" / "sample.json"
            result, installed = self._json_main(
                ["setup", "--managed", "--skill", "sample", "--target", str(target), "--mode", "copy", "--apply", "--json"],
                root=root,
            )
            self.assertEqual(0, result, installed)
            shutil.rmtree(target / "sample")
            plain = ["setup", "--skill", "sample", "--target", str(target), "--mode", "copy", "--json"]

            result, plan = self._json_main(plain, root=root)
            self.assertEqual(1, result, plan)
            details = plan["skills"][0]["details"]
            self.assertTrue(
                details.endswith(" to review the repair, then repeat it with --apply to restore the managed installation"),
                details,
            )
            command = details.split("Run ", 1)[1].split(" to review the repair", 1)[0]
            argv = self._command_words(command)
            self.assertEqual(
                [
                    sys.executable, str(root / "scripts" / "azhou_hub.py"), "repair",
                    "--receipt", str(receipt), "--target", str(target),
                ],
                argv,
            )
            self.assertIn(f"--receipt {receipt} --target {target}", command.replace("'", ""))

            result, preview = self._json_main([*argv[2:], "--json"], root=root)
            self.assertEqual(0, result, preview)
            self.assertEqual("dry_run", preview["status"])
            self.assertFalse((target / "sample").exists())
            result, repaired = self._json_main([*argv[2:], "--apply", "--json"], root=root)
            self.assertEqual(0, result, repaired)
            self.assertEqual("pass", repaired["status"])
            self.assertTrue((target / "sample" / "SKILL.md").is_file())

            result, removed = self._json_main(
                ["uninstall", "--receipt", str(receipt), "--target", str(target), "--apply", "--json"], root=root,
            )
            self.assertEqual(0, result, removed)
            result, plan = self._json_main(plain, root=root)
            self.assertEqual(1, result, plan)
            self.assertIn(
                f"Move '{receipt}' out of '{receipt.parent}', then run this command again", plan["skills"][0]["details"],
            )

    def test_doctor_accepts_valid_custom_receipt_names(self) -> None:
        for name in ("custom-receipt", "custom-receipt.bak"):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as directory:
                root, _source, target = self._fixture_repo(directory)
                target = target.resolve()
                receipt = target / ".azhou" / "hub" / "receipts" / name
                setup = ["setup", "--managed", "--receipt", str(receipt), "--skill", "sample", "--target", str(target), "--mode", "copy", "--apply", "--json"]
                result, payload = self._json_main(setup, root=root)
                self.assertEqual(0, result, payload)
                result, report = self._json_main(["doctor", "--skill", "sample", "--target", str(target), "--json"], root=root)
                self.assertEqual(0, result, report)
                self.assertEqual("pass", self._receipt_row(report)["status"])
                self.assertTrue(receipt.is_file())

    def test_renamed_uninstalled_receipt_still_blocks_reinstallation(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, target, receipt = self._managed_fixture(directory, mode="copy")
            target, receipt = target.resolve(), receipt.resolve()
            result, payload = self._json_main(
                ["uninstall", "--receipt", str(receipt), "--target", str(target), "--apply", "--json"], root=root,
            )
            self.assertEqual(0, result, payload)
            renamed = receipt.with_name("custom-receipt")
            receipt.rename(renamed)
            result, report = self._json_main(["doctor", "--skill", "sample", "--target", str(target), "--json"], root=root)
            self.assertEqual("fail", self._receipt_row(report)["status"], report)
            self.assertIn("differently named uninstall record", self._receipt_row(report)["details"])
            result, payload = self._json_main(
                ["setup", "--skill", "sample", "--target", str(target), "--mode", "copy", "--json"], root=root,
            )
            self.assertEqual(1, result, payload)
            self.assertIn("differently named uninstall record", str(payload).lower())
            self.assertIn("do not automatically move or retry", str(payload).lower())
            for command in ("repair", "uninstall"):
                result, payload = self._json_main(
                    [command, "--receipt", str(renamed), "--target", str(target), "--apply", "--json"], root=root,
                )
                self.assertEqual(1, result, payload)
                self.assertIn("differently named uninstall record", str(payload).lower())
            self.assertTrue(renamed.is_file())

    def test_unreadable_uninstall_records_do_not_validate_an_active_receipt(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, target, receipt = self._managed_fixture(directory, mode="copy")
            records = (receipt.parent.parent / "uninstalled").resolve()
            records.mkdir()
            lstat = Path.lstat

            def guarded_lstat(path, *args, **kwargs):
                if path == records:
                    raise PermissionError("injected records access failure")
                return lstat(path, *args, **kwargs)

            with mock.patch.object(Path, "lstat", guarded_lstat):
                payload, error = azhou_hub._load_receipt(receipt)
            self.assertIsNotNone(error)
            self.assertIn("cannot check uninstall record", error)
            self.assertTrue(payload.get("_uninstall_record_unverifiable"))
            self.assertNotEqual("uninstalled", payload.get("lifecycle_state"))

    def test_doctor_does_not_treat_matching_skill_bytes_as_install_ownership(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, target, receipt = self._managed_fixture(directory, mode="copy")
            unmanaged = target.parent / "copied"
            shutil.copytree(target / "sample", unmanaged / "sample")

            def check_row(install_target: Path) -> dict:
                result, report = self._json_main(
                    ["doctor", "--skill", "sample", "--target", str(install_target.resolve()), "--json"], root=root
                )
                self.assertEqual(0, result, report)
                return next(row for row in report["checks"] if row["name"] == "target:sample")

            unowned_row = check_row(unmanaged)
            self.assertEqual("pass", unowned_row["status"])
            self.assertIn("matches canonical package digest", unowned_row["details"])
            self.assertIn("installation owner was not verified", unowned_row["details"])
            self.assertIn("confirm the original installation method and scope", unowned_row["details"])
            self.assertNotIn("installation owner was not verified", check_row(target)["details"])
            self.assertTrue(receipt.is_file())
            self.assertEqual(["sample"], sorted(path.name for path in unmanaged.iterdir()))

    def test_doctor_receipt_rows_name_the_entry_and_the_next_step(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, _target, _receipt = self._managed_fixture(directory, mode="copy")
            target, receipt = _target.resolve(), _receipt.resolve()
            doctor = ["doctor", "--skill", "sample", "--target", str(target), "--json"]
            shutil.rmtree(target / "sample")

            result, report = self._json_main(doctor, root=root)
            self.assertEqual(1, result, report)
            details = self._receipt_row(report)["details"].replace("'", "")
            self.assertIn(
                f"sample.json: a managed receipt at {receipt} records this skill but its files are absent from the target",
                details,
            )
            self.assertIn("to review the repair, then repeat it with --apply to restore", details)

            result, repaired = self._json_main(
                ["repair", "--receipt", str(receipt), "--target", str(target), "--apply", "--json"], root=root,
            )
            self.assertEqual(0, result, repaired)
            result, removed = self._json_main(
                ["uninstall", "--receipt", str(receipt), "--target", str(target), "--apply", "--json"], root=root,
            )
            self.assertEqual(0, result, removed)
            renamed = receipt.with_name("sample.json.bak")
            receipt.rename(renamed)

            result, report = self._json_main(doctor, root=root)
            self.assertEqual(1, result, report)
            self.assertIn("differently named uninstall record", self._receipt_row(report)["details"])
            self.assertTrue(renamed.is_file())

            archived = receipt.parent / "archive"
            archived.mkdir()
            renamed.rename(archived / "sample.json")
            result, report = self._json_main(doctor, root=root)
            self.assertEqual(1, result, report)
            self.assertIn(f"contains an unsupported entry: {archived}", self._receipt_row(report)["details"].replace("'", ""))
            self.assertTrue((archived / "sample.json").is_file())

    def test_install_lists_conflicts_before_the_block_notice_and_names_its_own_command(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, _source, _plain = self._fixture_repo(directory)
            workspace = Path(directory) / "workspace"
            target = (workspace / ".agents" / "skills").resolve()
            target.mkdir(parents=True)
            receipt = target / ".azhou" / "hub" / "receipts" / "sample.json"
            result, installed = self._json_main(
                ["setup", "--managed", "--skill", "sample", "--target", str(target), "--mode", "copy", "--apply", "--json"],
                root=root,
            )
            self.assertEqual(0, result, installed)
            result, removed = self._json_main(
                ["uninstall", "--receipt", str(receipt), "--target", str(target), "--apply", "--json"], root=root,
            )
            self.assertEqual(0, result, removed)
            receipt_bytes = receipt.read_bytes()

            with tempfile.TemporaryFile("w+", encoding="utf-8") as merged:
                with os.fdopen(os.dup(merged.fileno()), "w", encoding="utf-8") as buffered_stdout, \
                        os.fdopen(os.dup(merged.fileno()), "w", encoding="utf-8", buffering=1) as unbuffered_stderr:
                    with redirect_stdout(buffered_stdout), redirect_stderr(unbuffered_stderr):
                        result = azhou_hub.main(
                            ["install", "--component", "hub-skills", "--workspace", str(workspace), "--dry-run"], root=root,
                        )
                merged.seek(0)
                output = merged.read()

            self.assertEqual(1, result, output)
            lines = output.splitlines()
            conflict = next(index for index, line in enumerate(lines) if line.startswith("  sample: conflict. "))
            blocked = next(index for index, line in enumerate(lines) if line.startswith("Install blocked: "))
            self.assertLess(conflict, blocked, lines)
            self.assertIn("then run this command again", lines[conflict])
            self.assertNotIn("then run setup again", output)
            self.assertIn("one or more skills have conflicts, so no skill was installed", lines[blocked])
            self.assertEqual(receipt_bytes, receipt.read_bytes())
            self.assertEqual([".azhou"], sorted(path.name for path in target.iterdir()))

    @unittest.skipUnless(shutil.which("git"), "git is unavailable")
    def test_an_uninstalled_receipt_with_a_moved_on_checkout_points_at_archiving(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, source, _target = self._git_fixture_repo(directory)
            target = _target.resolve()
            receipt = target / ".azhou" / "hub" / "receipts" / "sample.json"
            result, installed = self._json_main(
                ["setup", "--managed", "--skill", "sample", "--target", str(target), "--mode", "copy", "--apply", "--json"],
                root=root,
            )
            self.assertEqual(0, result, installed)
            result, removed = self._json_main(
                ["uninstall", "--receipt", str(receipt), "--target", str(target), "--apply", "--json"], root=root,
            )
            self.assertEqual(0, result, removed)
            self._move_fixture_checkout_on(root, source)
            uninstall = ["uninstall", "--receipt", str(receipt), "--target", str(target), "--json"]
            doctor = ["doctor", "--skill", "sample", "--target", str(target), "--json"]

            result, report = self._json_main(doctor, root=root)
            self.assertEqual(1, result, report)
            details = self._receipt_row(report)["details"]
            self.assertIn(
                f"{receipt} records a completed uninstall of this skill. Nothing on disk was changed. "
                f"Move {receipt} out of {receipt.parent} to clear it, then run this command again", details.replace("'", ""),
            )
            self.assertNotIn("check out", details)

            result, refused = self._json_main(uninstall, root=root)
            self.assertEqual(1, result, refused)
            details = refused["skills"][0]["details"]
            self.assertIn(
                f"{receipt} records a completed uninstall of this skill. Nothing on disk was changed. "
                f"Move {receipt} out of {receipt.parent} to clear it", details.replace("'", ""),
            )
            self.assertNotIn("run this command again", details)
            self.assertNotIn("reinstall", details)

            shutil.copytree(root / "skills" / "sample", target / "sample")
            result, refused = self._json_main(uninstall, root=root)
            self.assertEqual(1, result, refused)
            details = refused["skills"][0]["details"]
            self.assertIn(f"{receipt} records a completed uninstall, yet the target still holds {target / 'sample'}", details.replace("'", ""))
            self.assertIn("Nothing on disk was changed", details)
            self.assertIn("move it out of the target", details)
            self.assertNotIn("yourself", details)
            result, report = self._json_main(doctor, root=root)
            self.assertEqual(1, result, report)
            self.assertIn("the target still holds", self._receipt_row(report)["details"])
            self.assertTrue((target / "sample" / "SKILL.md").is_file())

    @unittest.skipIf(os.name == "nt", "POSIX directory descriptors publish the receipt")
    def test_refused_receipt_locations_name_the_path_and_the_step_before_anything_changes(self) -> None:
        for kind in ("leaf", "directory"):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as directory:
                root, _target, _receipt = self._managed_fixture(directory, mode="copy")
                target, receipt = _target.resolve(), _receipt.resolve()
                spare = Path(directory) / "spare"
                spare.mkdir()
                self._redirect_receipt_location(kind, receipt, spare)
                common = ["--receipt", str(receipt), "--target", str(target)]
                commands = (
                    ["setup", "--managed", "--skill", "sample", "--target", str(target), "--mode", "copy"],
                    ["repair", *common],
                    ["uninstall", *common],
                    ["migrate", *common, "--mode", "link"],
                )
                for argv in commands:
                    with self.subTest(command=argv[0]):
                        result, payload = self._json_main([*argv, "--json"], root=root)
                        self.assertEqual(1, result, payload)
                        error = payload["error"].replace("'", "")
                        self.assertIn("symlink", error)
                        self.assertIn("Nothing on disk was changed", error)
                        self.assertIn("then run this command again", error)
                        if kind == "leaf":
                            self.assertIn(f"receipt path contains a symlink: {receipt}", error)
                            self.assertIn(
                                f"Remove the symlink {receipt} after confirming nothing depends on it, then run this command again",
                                error,
                            )
                        else:
                            self.assertIn(
                                f"Check {receipt.parent} and every directory above it up to the target: remove any symlink "
                                "and move any non-directory elsewhere",
                                error,
                            )
                self.assertTrue((target / "sample" / "SKILL.md").is_file())

    @unittest.skipIf(os.name == "nt", "POSIX directory descriptors publish the receipt")
    def test_receipt_directory_is_reached_through_its_own_components_never_a_resolved_path(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, _source, _target = self._fixture_repo(directory)
            target = _target.resolve()
            target.mkdir()
            receipts = target / ".azhou" / "hub" / "receipts"
            unrelated = target / "unrelated"
            unrelated.mkdir()
            (unrelated / "keep.txt").write_text("keep\n", encoding="utf-8")
            unrelated.chmod(0o755)
            armed, swapped = [], []
            path_problem, resolve, open_ = azhou_hub._receipt_path_problem, Path.resolve, os.open

            def plant_symlink() -> None:
                receipts.parent.mkdir(parents=True, exist_ok=True)
                if receipts.is_symlink() or receipts.exists():
                    receipts.rename(target / "moved-receipts")
                receipts.symlink_to(unrelated, target_is_directory=True)

            def check_then_arm(*args, **kwargs):
                problem = path_problem(*args, **kwargs)
                if (target / "sample").exists():
                    armed.append(True)
                return problem

            def resolve_receipts_through_a_planted_symlink(self: Path, *args, **kwargs):
                if armed and not swapped and self == receipts and (target / "sample").exists():
                    swapped.append("resolved")
                    plant_symlink()
                return resolve(self, *args, **kwargs)

            def open_receipts_after_a_planted_symlink(name, *args, **kwargs):
                if armed and not swapped and name == "receipts" and kwargs.get("dir_fd") is not None:
                    swapped.append("opened")
                    plant_symlink()
                return open_(name, *args, **kwargs)

            with mock.patch.object(azhou_hub, "_receipt_path_problem", side_effect=check_then_arm), \
                    mock.patch.object(Path, "resolve", autospec=True, side_effect=resolve_receipts_through_a_planted_symlink), \
                    mock.patch.object(os, "open", side_effect=open_receipts_after_a_planted_symlink):
                result, payload = self._json_main(
                    ["setup", "--managed", "--skill", "sample", "--target", str(target), "--mode", "copy", "--apply", "--json"],
                    root=root,
                )

            self.assertEqual(1, result, payload)
            self.assertEqual("rolled_back", payload["status"], payload)
            self.assertEqual(1, len(swapped))
            self.assertFalse((target / "sample").exists() or (target / "sample").is_symlink())
            self.assertEqual(0o755, stat.S_IMODE(unrelated.stat().st_mode), unrelated)
            self.assertEqual(["keep.txt"], sorted(path.name for path in unrelated.iterdir()))
            self.assertIn("symlink", payload["error"])
            self.assertIn("then run this command again", payload["error"])

    @unittest.skipIf(os.name == "nt", "POSIX directory descriptors publish the receipt")
    def test_a_receipt_entry_appearing_after_the_check_is_never_overwritten(self) -> None:
        for planted in ("symlink", "file"):
            with self.subTest(planted=planted), tempfile.TemporaryDirectory() as directory:
                root, _source, _target = self._fixture_repo(directory)
                target = _target.resolve()
                target.mkdir()
                receipt = target / ".azhou" / "hub" / "receipts" / "sample.json"
                victim = target / "victim.txt"
                victim.write_text("precious-data\n", encoding="utf-8")
                fsync, planted_by_test = os.fsync, []

                def plant_then_fsync(descriptor: int) -> None:
                    if not planted_by_test:
                        planted_by_test.append(True)
                        if planted == "symlink":
                            receipt.symlink_to(victim)
                        else:
                            receipt.write_text("written by someone else\n", encoding="utf-8")
                    fsync(descriptor)

                with mock.patch.object(os, "fsync", side_effect=plant_then_fsync):
                    result, payload = self._json_main(
                        ["setup", "--managed", "--skill", "sample", "--target", str(target), "--mode", "copy", "--apply", "--json"],
                        root=root,
                    )

                self.assertEqual(1, result, payload)
                self.assertEqual("rolled_back", payload["status"], payload)
                self.assertFalse((target / "sample").exists() or (target / "sample").is_symlink())
                self.assertEqual("precious-data\n", victim.read_text(encoding="utf-8"))
                self.assertIn(f"receipt path appeared while the receipt was being written: {receipt}", payload["error"])
                if planted == "symlink":
                    self.assertTrue(receipt.is_symlink())
                    self.assertIn(
                        f"Remove the symlink {receipt} after confirming nothing depends on it, then run this command again",
                        payload["error"].replace("'", ""),
                    )
                else:
                    self.assertEqual("written by someone else\n", receipt.read_text(encoding="utf-8"))
                    self.assertIn("nothing from this setup remains on disk. Run this command again", payload["error"])
                self.assertEqual([], [path.name for path in receipt.parent.iterdir() if path.name.startswith(".sample.json.stage-")])

    @unittest.skipIf(os.name == "nt", "POSIX directory descriptors publish the receipt")
    def test_repair_replaces_only_the_receipt_it_read(self) -> None:
        for swapped in ("rewritten", "replaced"):
            with self.subTest(swapped=swapped), tempfile.TemporaryDirectory() as directory:
                root, target, receipt = self._managed_fixture(directory, mode="copy")
                shutil.rmtree(target / "sample")
                fsync, swapped_by_test = os.fsync, []

                def swap_then_fsync(descriptor: int) -> None:
                    if not swapped_by_test:
                        swapped_by_test.append(True)
                        if swapped == "rewritten":
                            receipt.write_text("rewritten in place\n", encoding="utf-8")
                        else:
                            receipt.rename(receipt.with_name("moved-aside.json"))
                            receipt.write_text("written by someone else\n", encoding="utf-8")
                    fsync(descriptor)

                with mock.patch.object(os, "fsync", side_effect=swap_then_fsync):
                    result, payload = self._json_main(
                        ["repair", "--receipt", str(receipt), "--target", str(target), "--apply", "--json"], root=root,
                    )

                self.assertEqual(1, result, payload)
                self.assertEqual("rolled_back", payload["status"], payload)
                self.assertFalse((target / "sample").exists() or (target / "sample").is_symlink())
                expected = "rewritten in place\n" if swapped == "rewritten" else "written by someone else\n"
                self.assertEqual(expected, receipt.read_text(encoding="utf-8"))
                self.assertIn(f"the receipt at {receipt.resolve()} changed while the new one was being written", payload["error"])
                self.assertIn("The rebuilt files were removed; nothing from this command remains on disk. ", payload["error"])
                self.assertEqual([], [path.name for path in receipt.parent.iterdir() if path.name.startswith(".sample.json.stage-")])

    @unittest.skipIf(os.name == "nt", "POSIX directory descriptors publish the receipt")
    def test_setup_refuses_when_the_receipt_cannot_be_published_exclusively(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, _source, target = self._fixture_repo(directory)
            with mock.patch.object(os, "link", side_effect=PermissionError(errno.EPERM, "Operation not permitted")):
                result, payload = self._json_main(
                    ["setup", "--managed", "--skill", "sample", "--target", str(target.resolve()), "--mode", "copy", "--apply", "--json"],
                    root=root,
                )

            self.assertEqual(1, result, payload)
            self.assertEqual("rolled_back", payload["status"], payload)
            self.assertFalse((target / "sample").exists() or (target / "sample").is_symlink())
            self.assertEqual([], list((target / ".azhou" / "hub" / "receipts").iterdir()))
            self.assertIn("the managed receipt cannot be published exclusively here", payload["error"])
            self.assertIn("nothing from this setup remains on disk. Resolve the cause, then run this command again", payload["error"])

            result, installed = self._json_main(
                ["setup", "--managed", "--skill", "sample", "--target", str(target.resolve()), "--mode", "copy", "--apply", "--json"],
                root=root,
            )
            self.assertEqual(0, result, installed)
            self.assertEqual(["sample.json"], sorted(path.name for path in (target / ".azhou" / "hub" / "receipts").iterdir()))

    @unittest.skipUnless(azhou_runtime_state.DIR_FD_SUPPORTED, "directory descriptor publication unavailable")
    def test_receipt_stage_replaced_by_identical_file_is_not_published_or_deleted(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory).resolve() / "target"
            target.mkdir()
            receipt = target / ".azhou" / "hub" / "receipts" / "sample.json"
            content = b'{"same": true}\n'
            original_fsync = os.fsync
            staged = []

            def swap_after_fsync(descriptor: int) -> None:
                original_fsync(descriptor)
                stage = next(receipt.parent.glob(".sample.json.stage-*"))
                stage.rename(receipt.parent / "moved-original")
                stage.write_bytes(content)
                stage.chmod(0o600)
                staged.append(stage)

            with azhou_runtime_state.private_directory_fd(target, ".azhou", "hub", "receipts") as directory_fd:
                with mock.patch.object(os, "fsync", side_effect=swap_after_fsync):
                    with self.assertRaises(azhou_hub.PackageError):
                        azhou_hub._publish_receipt_through_directory(receipt, directory_fd, content, target=target)
            self.assertFalse(receipt.exists())
            self.assertEqual(content, staged[0].read_bytes())
            self.assertEqual(content, (receipt.parent / "moved-original").read_bytes())

    @unittest.skipIf(os.name == "nt", "an open staging file cannot be unlinked on Windows")
    def test_staged_receipt_is_written_through_its_creation_descriptor(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory).resolve()
            receipts = target / ".azhou" / "hub" / "receipts"
            receipts.mkdir(parents=True)
            receipt, victim = receipts / "sample.json", target / "victim.txt"
            victim.write_text("precious-data\n", encoding="utf-8")
            fchmod, swapped = os.fchmod, []

            def swap_stage_before_the_write(descriptor: int, mode: int) -> None:
                if not swapped:
                    swapped.append(True)
                    stage = next(path for path in receipts.iterdir() if path.name.startswith(".sample.json."))
                    stage.unlink()
                    stage.symlink_to(victim)
                fchmod(descriptor, mode)

            with mock.patch.object(os, "fchmod", side_effect=swap_stage_before_the_write):
                with self.assertRaises(azhou_hub.ReceiptWriteError) as refused:
                    azhou_hub._publish_receipt_through_path(receipt, b"{}\n", target=target)

            self.assertEqual([True], swapped)
            self.assertEqual("receipt staging file changed while the receipt was being written", str(refused.exception))
            self.assertEqual("precious-data\n", victim.read_text(encoding="utf-8"))
            self.assertFalse(receipt.exists() or receipt.is_symlink())
            planted = next(path for path in receipts.iterdir() if path.name.startswith(".sample.json."))
            self.assertEqual(os.path.normcase(os.path.realpath(victim)), os.path.normcase(os.path.realpath(planted)))
            planted.unlink()
            self.assertEqual([], list(receipts.iterdir()))

    def test_path_publication_leaves_only_the_receipt(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory).resolve()
            receipts = target / ".azhou" / "hub" / "receipts"
            receipts.mkdir(parents=True)
            receipt = receipts / "sample.json"

            self.assertIsNone(azhou_hub._publish_receipt_through_path(receipt, b"{}\n", target=target))

            self.assertEqual(b"{}\n", receipt.read_bytes())
            self.assertEqual(["sample.json"], sorted(path.name for path in receipts.iterdir()))
            if os.name != "nt":
                self.assertEqual(0o600, stat.S_IMODE(receipt.stat().st_mode))

    @unittest.skipIf(os.name == "nt", "an open staging file cannot be renamed on Windows")
    def test_path_publication_refuses_a_staging_file_replaced_by_an_identical_copy(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory).resolve()
            receipts = target / ".azhou" / "hub" / "receipts"
            receipts.mkdir(parents=True)
            receipt = receipts / "sample.json"
            content = b'{"same": true}\n'
            fsync, replaced = os.fsync, []

            def replace_after_fsync(descriptor: int) -> None:
                fsync(descriptor)
                if not replaced:
                    replaced.append(True)
                    stage = next(path for path in receipts.iterdir() if path.name.startswith(".sample.json."))
                    stage.rename(receipts / "moved-original")
                    stage.write_bytes(content)
                    stage.chmod(0o600)

            with mock.patch.object(os, "fsync", side_effect=replace_after_fsync):
                with self.assertRaises(azhou_hub.ReceiptWriteError) as refused:
                    self._publish_through_path_guard(receipt, target, content, None)

            self.assertEqual([True], replaced)
            self.assertIn("receipt staging file changed while the receipt was being written", str(refused.exception))
            self.assertFalse(receipt.exists() or receipt.is_symlink())
            self.assertEqual(content, (receipts / "moved-original").read_bytes())
            replacement = next(path for path in receipts.iterdir() if path.name.startswith(".sample.json."))
            self.assertEqual(content, replacement.read_bytes())

    def test_path_guard_publication_creates_and_replaces_only_the_expected_receipt(self) -> None:
        held: list[tuple[Path, bool]] = []

        class Guard:
            def __enter__(self) -> "Guard":
                return self

            def __exit__(self, *_args: object) -> None:
                return None

            def hold(self, path: Path, *, directory: bool, purpose: str = "pin") -> None:
                held.append((path, directory))

            def private_mode(self, path: Path) -> None:
                return None

        with tempfile.TemporaryDirectory() as directory:
            root, target, receipt = self._managed_fixture(directory, mode="copy")
            target, receipt = target.resolve(), receipt.resolve()
            loaded = json.loads(receipt.read_text(encoding="utf-8"))
            content = azhou_hub._receipt_bytes(loaded)
            with mock.patch.dict(sys.modules, {"azhou_windows_path_guard": types.SimpleNamespace(PathGuard=Guard)}):
                with self.assertRaises(azhou_hub.ReceiptWriteError) as refused:
                    azhou_hub._publish_receipt_behind_path_guard(receipt, receipt, target, content, None)
                self.assertIn("receipt path appeared while the receipt was being written", str(refused.exception))

                azhou_hub._publish_receipt_behind_path_guard(
                    receipt, receipt, target, content, (azhou_hub._path_identity(receipt), loaded["integrity_digest"]),
                )

                fresh = target / "fresh"
                fresh.mkdir()
                new_receipt = fresh / ".azhou" / "hub" / "receipts" / "sample.json"
                azhou_hub._publish_receipt_behind_path_guard(new_receipt, new_receipt, fresh, content, None)

            self.assertEqual(
                [
                    (target, True), (target / ".azhou", True), (target / ".azhou" / "hub", True), (receipt.parent, True),
                    (target, True), (target / ".azhou", True), (target / ".azhou" / "hub", True), (receipt.parent, True),
                    (fresh, True), (fresh / ".azhou", True), (fresh / ".azhou" / "hub", True), (new_receipt.parent, True),
                ],
                held,
            )
            self.assertEqual(content, receipt.read_bytes())
            self.assertEqual(content, new_receipt.read_bytes())
            if os.name != "nt":
                self.assertEqual(0o700, stat.S_IMODE(new_receipt.parent.stat().st_mode))
                self.assertEqual(0o600, stat.S_IMODE(new_receipt.stat().st_mode))
            self.assertEqual([], [path.name for path in new_receipt.parent.iterdir() if path.name.startswith(".sample.json.")])

    def test_path_receipt_withdrawal_failure_keeps_recovery_information(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory).resolve()
            receipt = target / ".azhou" / "hub" / "receipts" / "sample.json"
            receipt.parent.mkdir(parents=True)
            receipt.write_bytes(b"receipt")
            identity = azhou_hub._path_identity(receipt)
            with mock.patch.object(azhou_hub, "_remove_receipt_entry", return_value=False):
                failure = azhou_hub._path_publication_failure(
                    receipt, None, identity, b"receipt", receipt.with_name(".sample.json.absent"), None, True, OSError("injected"),
                    None, target,
                )
            self.assertTrue(receipt.is_file())
            self.assertEqual("present", failure.recovery["record_state"])
            self.assertIn("inspect", failure.step.lower())

    @unittest.skipIf(os.name == "nt", "POSIX directory descriptors publish the receipt")
    def test_failed_receipt_withdrawal_reports_that_it_remains(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, _source, target = self._fixture_repo(directory)
            target = target.resolve()
            target.mkdir()
            receipt = target / ".azhou" / "hub" / "receipts" / "sample.json"
            moved = Path(directory) / "moved-receipts"
            real_link = os.link
            switched = []

            def publish_then_move(source, destination, *args, **kwargs):
                result = real_link(source, destination, *args, **kwargs)
                if not switched and str(source).startswith(".sample.json.stage-") and kwargs.get("src_dir_fd") is not None:
                    switched.append(True)
                    receipt.parent.rename(moved)
                return result

            argv = ["setup", "--managed", "--skill", "sample", "--target", str(target), "--mode", "copy", "--apply", "--json"]
            with mock.patch.object(os, "link", side_effect=publish_then_move), \
                    mock.patch.object(azhou_hub, "_remove_receipt_entry", return_value=False):
                result, payload = self._json_main(argv, root=root)
            self.assertEqual(1, result, payload)
            self.assertEqual([True], switched)
            self.assertTrue((moved / "sample.json").is_file())
            self.assertEqual("present", payload["recovery"]["record_state"])
            self.assertIn("could not be removed", payload["error"])
            self.assertNotIn("was moved before it could be verified", payload["error"])
            self.assertNotIn("receipt written into it was removed", payload["error"])

    @unittest.skipIf(os.name == "nt", "POSIX directory descriptors publish the receipt")
    def test_failed_receipt_withdrawal_says_whether_the_receipt_stays_or_was_carried_away(self) -> None:
        for carried_away in (False, True):
            with self.subTest(carried_away=carried_away), tempfile.TemporaryDirectory() as directory:
                root, _source, target = self._fixture_repo(directory)
                target = target.resolve()
                target.mkdir()
                receipt = target / ".azhou" / "hub" / "receipts" / "sample.json"
                carried = receipt.with_name("carried-away.json")
                real_link, read_entry, switched = os.link, azhou_hub._read_receipt_entry, []

                def publish_then_disturb(source, destination, *args, **kwargs):
                    result = real_link(source, destination, *args, **kwargs)
                    if not switched and str(source).startswith(".sample.json.stage-") and kwargs.get("src_dir_fd") is not None:
                        switched.append(True)
                        if carried_away:
                            receipt.rename(carried)
                    return result

                def dispute_published_content(name, directory_fd):
                    return b"" if name == receipt.name else read_entry(name, directory_fd)

                with mock.patch.object(os, "link", side_effect=publish_then_disturb), \
                        mock.patch.object(azhou_hub, "_read_receipt_entry", side_effect=dispute_published_content):
                    result, payload = self._json_main(
                        ["setup", "--managed", "--skill", "sample", "--target", str(target), "--mode", "copy", "--apply", "--json"],
                        root=root,
                    )

                self.assertEqual(1, result, payload)
                self.assertEqual([True], switched)
                self.assertEqual("partial", payload["status"], payload)
                self.assertFalse((target / "sample").exists() or (target / "sample").is_symlink())
                self.assertEqual(
                    f"Stop concurrent changes and inspect {receipt.parent} manually; do not automatically delete or retry",
                    payload["next_action"].replace("'", ""),
                )
                self.assertNotIn("could not be confirmed removed", payload["error"])
                published = carried if carried_away else receipt
                self.assertEqual("copy", json.loads(published.read_text(encoding="utf-8"))["mode"])
                self.assertEqual([published.name], sorted(path.name for path in receipt.parent.iterdir()))
                if carried_away:
                    self.assertEqual("moved", payload["recovery"]["record_state"])
                    self.assertIn("was moved before it could be verified; the receipt written by this command", payload["error"])
                    self.assertNotIn("could not be removed", payload["error"])
                else:
                    self.assertEqual("present", payload["recovery"]["record_state"])
                    self.assertIn("could not be removed; the receipt written by this command", payload["error"])
                    self.assertNotIn("was moved before it could be verified", payload["error"])

    @unittest.skipIf(os.name == "nt", "POSIX directory descriptors publish the receipt")
    def test_a_receipt_published_into_a_moved_directory_is_withdrawn_or_reported(self) -> None:
        for command in ("setup", "repair", "migrate"):
            for renamed in (False, True):
                with self.subTest(command=command, renamed=renamed), tempfile.TemporaryDirectory() as directory:
                    if command == "setup":
                        root, _source, _target = self._fixture_repo(directory)
                        target = _target.resolve()
                        target.mkdir()
                        receipt = target / ".azhou" / "hub" / "receipts" / "sample.json"
                        argv = ["setup", "--managed", "--skill", "sample", "--target", str(target), "--mode", "copy", "--apply", "--json"]
                        original = None
                    else:
                        root, _target, _receipt = self._managed_fixture(directory, mode="copy")
                        target, receipt = _target.resolve(), _receipt.resolve()
                        original = receipt.read_bytes()
                        if command == "repair":
                            shutil.rmtree(target / "sample")
                            argv = ["repair", "--receipt", str(receipt), "--target", str(target), "--apply", "--json"]
                        else:
                            argv = ["migrate", "--receipt", str(receipt), "--target", str(target), "--mode", "link", "--apply", "--json"]
                    moved = Path(directory) / "moved-receipts"
                    publish = {"link": os.link, "replace": os.replace}
                    moved_by_test = []

                    def publish_then_move(operation):
                        def run(source, destination, *args, **kwargs):
                            result = publish[operation](source, destination, *args, **kwargs)
                            if not moved_by_test and str(source).startswith(".sample.json.stage-") and kwargs.get("src_dir_fd") is not None:
                                moved_by_test.append(True)
                                receipt.parent.rename(moved)
                                if renamed:
                                    (moved / "sample.json").rename(moved / "renamed-elsewhere.json")
                            return result
                        return run

                    with mock.patch.object(os, "link", side_effect=publish_then_move("link")), \
                            mock.patch.object(os, "replace", side_effect=publish_then_move("replace")):
                        result, payload = self._json_main(argv, root=root)

                    self.assertEqual(1, result, payload)
                    self.assertEqual([True], moved_by_test)
                    failure = payload["error"]
                    shown_moved, shown_directory = moved.resolve(), receipt.parent
                    self.assertIn(f"the receipts directory was moved from {shown_directory} to {shown_moved}", failure)
                    if command == "setup":
                        self.assertFalse((target / "sample").exists() or (target / "sample").is_symlink())
                    elif command == "repair":
                        self.assertFalse((target / "sample").exists() or (target / "sample").is_symlink())
                    else:
                        self.assertTrue((target / "sample" / "SKILL.md").is_file())
                    if not renamed:
                        self.assertEqual("rolled_back", payload["status"], payload)
                        self.assertIn("the receipt written into it was removed", failure)
                        self.assertIn(
                            f"move {shown_moved} back to {shown_directory} after confirming nothing depends on it, then run this command again",
                            failure.replace("'", ""),
                        )
                        self.assertNotIn("recovery", payload)
                        if command == "setup":
                            self.assertEqual([], list(moved.iterdir()))
                            self.assertIn("nothing from this setup remains on disk. ", failure)
                        else:
                            self.assertEqual(["sample.json"], sorted(path.name for path in moved.iterdir()))
                            self.assertEqual(original, (moved / "sample.json").read_bytes())
                            self.assertIn("and the previous receipt is back in place", failure)
                    else:
                        self.assertEqual("partial", payload["status"], payload)
                        self.assertEqual(command != "setup", payload["applied"])
                        self.assertIn("was moved before it could be verified: it may still be in that directory", failure)
                        self.assertNotIn("could not be removed", failure)
                        self.assertIn(
                            "Stop concurrent changes and inspect that directory manually; do not automatically delete or retry",
                            failure,
                        )
                        names = sorted(path.name for path in moved.iterdir())
                        if command == "setup":
                            self.assertEqual(["renamed-elsewhere.json"], names)
                            self.assertIn("The skills in this plan were installed and then removed. ", failure)
                        else:
                            self.assertEqual(["renamed-elsewhere.json", "sample.json"], names)
                            self.assertEqual(original, (moved / "sample.json").read_bytes())
                        observation = payload["recovery"]
                        self.assertEqual(str(receipt), observation["receipt"])
                        self.assertEqual(str(shown_directory), observation["expected_directory"])
                        self.assertEqual(str(shown_moved), observation["observed_directory"])
                        self.assertEqual(("sample.json", "moved"), (observation["record_name"], observation["record_state"]))
                        self.assertEqual((moved / "renamed-elsewhere.json").stat().st_ino, observation["record_identity"]["inode"])
                        self.assertIn("Do not automatically delete or retry", observation["next_action"])
                        self.assertEqual(
                            "Stop concurrent changes and inspect that directory manually; do not automatically delete or retry",
                            payload["next_action"],
                        )
                    if command != "setup":
                        shown = io.StringIO()
                        with redirect_stdout(shown):
                            azhou_hub._print_lifecycle(command, payload, target)
                        self.assertIn(failure, shown.getvalue())
                        if renamed:
                            self.assertIn(f"Observed record directory (may have changed): {json.dumps(str(shown_moved))}", shown.getvalue())
                            self.assertIn("Record name: sample.json; state: moved", shown.getvalue())
                            self.assertIn(payload["next_action"], shown.getvalue())

    @unittest.skipIf(os.name == "nt", "POSIX directory descriptors publish the receipt")
    def test_failed_migration_prints_the_next_action_that_also_names_the_retained_backup(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, _target, receipt = self._managed_fixture(directory, mode="copy")
            target, receipt = _target.resolve(), receipt.resolve()
            moved = Path(directory) / "moved-receipts"
            real_link, switched = os.link, []

            def publish_then_move(source, destination, *args, **kwargs):
                result = real_link(source, destination, *args, **kwargs)
                if not switched and str(source).startswith(".sample.json.stage-") and kwargs.get("src_dir_fd") is not None:
                    switched.append(True)
                    receipt.parent.rename(moved)
                return result

            with mock.patch.object(os, "link", side_effect=publish_then_move), \
                    mock.patch.object(azhou_hub, "_remove_receipt_entry", return_value=False), \
                    mock.patch.object(azhou_hub, "_remove_exact_installation", return_value=False):
                stdout, stderr = io.StringIO(), io.StringIO()
                with redirect_stdout(stdout), redirect_stderr(stderr):
                    result = azhou_hub.main(
                        ["migrate", "--receipt", str(receipt), "--target", str(target), "--mode", "link", "--apply"], root=root,
                    )

            self.assertEqual((1, [True]), (result, switched))
            self.assertEqual("", stderr.getvalue())
            composed = (
                "Stop concurrent changes and inspect that directory manually; do not automatically delete or retry "
                "Stop concurrent changes and inspect the destination and retained backup before recovery."
            )
            shown = stdout.getvalue()
            self.assertIn(composed + "\n", shown)
            self.assertNotIn("inspect the receipts directory manually; paths and identities are observations", shown)
            backup = next(path for path in target.iterdir() if path.name.startswith(".sample.backup-"))
            self.assertIn(f"Retained backup: {json.dumps(str(backup))}", shown)
            self.assertIn("Record name: sample.json; state: present", shown)
            self.assertTrue((target / "sample").is_symlink())
            self.assertEqual((root / "skills" / "sample" / "SKILL.md").read_bytes(), (backup / "SKILL.md").read_bytes())

    def test_an_uninstalled_receipt_under_a_custom_name_still_blocks_a_reinstall(self) -> None:
        for name in ("kept-under-another-name.json", "kept-without-a-suffix"):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as directory:
                root, _source, _target = self._fixture_repo(directory)
                target = (Path(directory) / "workspace" / ".agents" / "skills").resolve()
                target.mkdir(parents=True)
                receipt = target / ".azhou" / "hub" / "receipts" / name
                result, installed = self._json_main(
                    ["setup", "--managed", "--receipt", str(receipt), "--skill", "sample", "--target", str(target), "--mode", "copy", "--apply", "--json"],
                    root=root,
                )
                self.assertEqual(0, result, installed)
                result, removed = self._json_main(
                    ["uninstall", "--receipt", str(receipt), "--target", str(target), "--apply", "--json"], root=root,
                )
                self.assertEqual(0, result, removed)
                receipt_bytes = receipt.read_bytes()

                commands = (
                    ["setup", "--skill", "sample", "--target", str(target), "--mode", "copy", "--json"],
                    ["setup", "--skill", "sample", "--target", str(target), "--mode", "link", "--json"],
                    ["install", "--component", "hub-skills", "--workspace", str(target.parent.parent), "--dry-run"],
                    ["setup", "--managed", "--skill", "sample", "--target", str(target), "--mode", "copy", "--json"],
                    ["setup", "--managed", "--receipt", str(receipt.with_name("second-name.json")), "--skill", "sample", "--target", str(target), "--mode", "copy", "--json"],
                )
                for argv in commands:
                    with self.subTest(command=" ".join(argv[1:5])):
                        stdout, stderr = io.StringIO(), io.StringIO()
                        with redirect_stdout(stdout), redirect_stderr(stderr):
                            result = azhou_hub.main(argv, root=root)

                        self.assertEqual(1, result, stdout.getvalue() + stderr.getvalue())
                        output = stdout.getvalue() + stderr.getvalue()
                        self.assertIn(f"{receipt} records a completed uninstall of this skill", output.replace("'", "").replace("\\\\", "\\"))
                        self.assertIn("Nothing on disk was changed", output)
                        self.assertIn(f"Move {receipt} out of {receipt.parent}", output.replace("'", "").replace("\\\\", "\\"))
                        self.assertIn("then run this command again", output)
                        self.assertFalse((target / "sample").exists() or (target / "sample").is_symlink())
                        self.assertEqual(receipt_bytes, receipt.read_bytes())
                        self.assertEqual([name], sorted(path_name.name for path_name in receipt.parent.iterdir()))

                receipt.rename(receipt.parent.parent / f"archived-{name}")
                result, installed = self._json_main(
                    ["setup", "--skill", "sample", "--target", str(target), "--mode", "copy", "--apply", "--json"], root=root,
                )
                self.assertEqual(0, result, installed)
                result, report = self._json_main(["doctor", "--skill", "sample", "--target", str(target), "--json"], root=root)
                self.assertEqual(0, result, report)

    def test_parsed_custom_receipt_without_suffix_blocks_reinstall_when_uninstall_records_unreadable(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, _source, _target = self._fixture_repo(directory)
            target = (Path(directory) / "workspace" / ".agents" / "skills").resolve()
            target.mkdir(parents=True)
            receipt = target / ".azhou" / "hub" / "receipts" / "kept-without-a-suffix"
            result, installed = self._json_main(
                ["setup", "--managed", "--receipt", str(receipt), "--skill", "sample", "--target", str(target), "--mode", "copy", "--apply", "--json"],
                root=root,
            )
            self.assertEqual(0, result, installed)
            result, removed = self._json_main(
                ["uninstall", "--receipt", str(receipt), "--target", str(target), "--apply", "--json"], root=root,
            )
            self.assertEqual(0, result, removed)
            receipt_bytes = receipt.read_bytes()
            records = receipt.parent.parent / "uninstalled"
            commands = (
                ["setup", "--skill", "sample", "--target", str(target), "--mode", "copy", "--json"],
                ["install", "--component", "hub-skills", "--workspace", str(target.parent.parent), "--dry-run"],
                ["setup", "--managed", "--skill", "sample", "--target", str(target), "--mode", "copy", "--json"],
                ["setup", "--managed", "--receipt", str(receipt.with_name("second-name.json")), "--skill", "sample", "--target", str(target), "--mode", "copy", "--json"],
            )
            with self._unreadable_uninstall_records(records):
                for argv in commands:
                    with self.subTest(command=" ".join(argv[1:5])):
                        stdout, stderr = io.StringIO(), io.StringIO()
                        with redirect_stdout(stdout), redirect_stderr(stderr):
                            result = azhou_hub.main(argv, root=root)
                        self.assertEqual(1, result, stdout.getvalue() + stderr.getvalue())
                        output = (stdout.getvalue() + stderr.getvalue()).replace("'", "").replace("\\\\", "\\")
                        self.assertIn(str(receipt.resolve()), output)
                        self.assertIn("cannot be determined", output)
                        self.assertIn("Nothing on disk was changed", output)
                        self.assertFalse((target / "sample").exists() or (target / "sample").is_symlink())
                        self.assertEqual(receipt_bytes, receipt.read_bytes())

    def test_uninstalled_receipt_from_another_checkout_blocks_plain_reinstall(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, target, receipt = self._managed_fixture(directory, mode="copy")
            result, removed = self._json_main(
                ["uninstall", "--receipt", str(receipt), "--target", str(target), "--apply", "--json"], root=root,
            )
            self.assertEqual(0, result, removed)
            other = Path(directory) / "other-checkout"
            other_source = other / "skills" / "sample"
            other_source.mkdir(parents=True)
            (other_source / "SKILL.md").write_text("different checkout\n", encoding="utf-8")
            before = receipt.read_bytes()
            result, report = self._json_main(
                ["setup", "--skill", "sample", "--target", str(target), "--mode", "copy", "--apply", "--json"], root=other,
            )
            self.assertEqual(1, result, report)
            self.assertIn("records a completed uninstall", str(report))
            self.assertEqual(before, receipt.read_bytes())
            self.assertFalse((target / "sample").exists())

    def test_reserved_migration_name_cannot_be_used_for_new_managed_receipts(self) -> None:
        for name in (azhou_runtime_state.MIGRATION_RECEIPT, azhou_runtime_state.MIGRATION_RECEIPT.upper()):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as directory:
                root, _source, target = self._fixture_repo(directory)
                receipt = target / ".azhou" / "hub" / "receipts" / name
                result, report = self._json_main(
                    ["setup", "--managed", "--receipt", str(receipt), "--skill", "sample", "--target", str(target), "--mode", "copy", "--json"], root=root,
                )
                self.assertEqual(1, result, report)
                self.assertFalse(target.exists())

    def test_migration_metadata_does_not_block_plain_setup(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, _source, target = self._fixture_repo(directory)
            receipt = target / ".azhou" / "hub" / "receipts" / azhou_runtime_state.MIGRATION_RECEIPT
            receipt.parent.mkdir(parents=True)
            receipt.write_text(json.dumps({"schemaVersion": "migration-metadata"}), encoding="utf-8")
            result, report = self._json_main(
                ["setup", "--skill", "sample", "--target", str(target), "--mode", "copy", "--json"], root=root,
            )
            self.assertEqual(0, result, report)
            self.assertEqual("dry_run", report["status"])

    def test_historical_uninstalled_receipt_at_reserved_name_still_blocks_reinstall(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, target, receipt = self._managed_fixture(directory, mode="copy")
            reserved = receipt.with_name(azhou_runtime_state.MIGRATION_RECEIPT)
            receipt.rename(reserved)
            result, removed = self._json_main(
                ["uninstall", "--receipt", str(reserved), "--target", str(target), "--apply", "--json"], root=root,
            )
            self.assertEqual(0, result, removed)
            before = reserved.read_bytes()
            result, report = self._json_main(
                ["setup", "--skill", "sample", "--target", str(target), "--mode", "copy", "--apply", "--json"], root=root,
            )
            self.assertEqual(1, result, report)
            self.assertIn("records a completed uninstall", str(report))
            self.assertEqual(before, reserved.read_bytes())
            self.assertFalse((target / "sample").exists())

    def _checkout_fixture(self, root: Path, commit: str) -> None:
        environment = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
        subprocess.run(["git", "checkout", "-q", commit], cwd=root, env=environment, check=True, capture_output=True)

    @unittest.skipUnless(shutil.which("git"), "git is unavailable")
    def test_plain_setup_over_a_stale_managed_link_names_the_route_instead_of_reporting_it_installed(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, source, _target = self._git_fixture_repo(directory)
            target = _target.resolve()
            receipt = target / ".azhou" / "hub" / "receipts" / "sample.json"
            result, installed = self._json_main(
                ["setup", "--managed", "--skill", "sample", "--target", str(target), "--mode", "link", "--apply", "--json"], root=root,
            )
            self.assertEqual(0, result, installed)
            installed_from = json.loads(receipt.read_text(encoding="utf-8"))["repo_commit"]
            current = self._move_fixture_checkout_on(root, source)
            link = os.readlink(target / "sample")
            for requested in ("link", "copy"):
                with self.subTest(requested=requested):
                    result, plan = self._json_main(
                        ["setup", "--skill", "sample", "--target", str(target), "--mode", requested, "--json"], root=root,
                    )
                    self.assertEqual(1, result, plan)
                    self.assertEqual("fail", plan["status"])
                    details = plan["skills"][0]["details"]
                    self.assertIn(f"written at commit {installed_from} and this checkout is at {current}", details)
                    self.assertIn(f"check out {installed_from}, run ", details.replace("'", ""))
                    self.assertIn(f"To install again, check out {current} again and run this command again", details)
                    self.assertIn("Nothing on disk was changed", details)
                    self.assertNotIn("already installed", json.dumps(plan))

            shown = io.StringIO()
            with redirect_stdout(shown):
                result = azhou_hub.main(["setup", "--skill", "sample", "--target", str(target)], root=root)

            self.assertEqual(1, result)
            self.assertIn("[CONFLICT] sample:", shown.getvalue())
            self.assertIn(f"check out {installed_from}, run ", shown.getvalue())
            self.assertNotIn("already installed", shown.getvalue())
            self.assertEqual(link, os.readlink(target / "sample"))

            self._checkout_fixture(root, installed_from)
            common = ["--receipt", str(receipt), "--target", str(target)]
            result, preview = self._json_main(["uninstall", *common, "--json"], root=root)
            self.assertEqual(0, result, preview)
            result, removed = self._json_main(["uninstall", *common, "--apply", "--json"], root=root)
            self.assertEqual(0, result, removed)
            receipt.rename(receipt.parent.parent / "archived-sample.json")
            self._checkout_fixture(root, current)
            result, installed = self._json_main(
                ["setup", "--skill", "sample", "--target", str(target), "--mode", "link", "--apply", "--json"], root=root,
            )
            self.assertEqual(0, result, installed)
            self.assertEqual("pass", installed["status"])
            self.assertTrue((target / "sample").is_symlink())

    @unittest.skipUnless(shutil.which("git"), "git is unavailable")
    def test_a_missing_managed_install_with_a_moved_on_checkout_gets_a_route_that_works(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, source, _target = self._git_fixture_repo(directory)
            target = (Path(directory) / "workspace" / ".agents" / "skills").resolve()
            target.mkdir(parents=True)
            receipt = target / ".azhou" / "hub" / "receipts" / "sample.json"
            result, installed = self._json_main(
                ["setup", "--managed", "--skill", "sample", "--target", str(target), "--mode", "copy", "--apply", "--json"], root=root,
            )
            self.assertEqual(0, result, installed)
            shutil.rmtree(target / "sample")
            installed_from = json.loads(receipt.read_text(encoding="utf-8"))["repo_commit"]
            current = self._move_fixture_checkout_on(root, source)
            receipt_bytes = receipt.read_bytes()
            commands = (
                ["setup", "--skill", "sample", "--target", str(target), "--mode", "copy", "--json"],
                ["setup", "--managed", "--skill", "sample", "--target", str(target), "--mode", "copy", "--json"],
                ["install", "--component", "hub-skills", "--workspace", str(target.parent.parent), "--dry-run"],
            )
            for argv in commands:
                with self.subTest(command=argv[0], managed="--managed" in argv):
                    stdout, stderr = io.StringIO(), io.StringIO()
                    with redirect_stdout(stdout), redirect_stderr(stderr):
                        result = azhou_hub.main(argv, root=root)

                    self.assertEqual(1, result, stdout.getvalue() + stderr.getvalue())
                    output = stdout.getvalue() + stderr.getvalue()
                    self.assertNotIn("to review the repair", output)
                    self.assertIn("source digest or path no longer matches receipt", output)
                    self.assertIn(f"written at commit {installed_from} and this checkout is at {current}", output)
                    self.assertIn(f"check out {installed_from}, run ", output.replace("'", "").replace("\\\\", "\\"))
                    self.assertIn(f"To install again, check out {current} again and run this command again", output)
                    self.assertIn("Nothing on disk was changed", output)
                    self.assertFalse((target / "sample").exists() or (target / "sample").is_symlink())
                    self.assertEqual(receipt_bytes, receipt.read_bytes())

            result, refused = self._json_main(["repair", "--receipt", str(receipt), "--target", str(target), "--json"], root=root)
            self.assertEqual(1, result, refused)

            self._checkout_fixture(root, installed_from)
            common = ["--receipt", str(receipt), "--target", str(target)]
            result, preview = self._json_main(["uninstall", *common, "--json"], root=root)
            self.assertEqual(0, result, preview)
            self.assertEqual("already_absent", preview["skills"][0]["status"])
            result, removed = self._json_main(["uninstall", *common, "--apply", "--json"], root=root)
            self.assertEqual(0, result, removed)
            receipt.rename(receipt.parent.parent / "archived-sample.json")
            self._checkout_fixture(root, current)
            result, installed = self._json_main(
                ["setup", "--skill", "sample", "--target", str(target), "--mode", "copy", "--apply", "--json"], root=root,
            )
            self.assertEqual(0, result, installed)
            self.assertEqual("pass", installed["status"])
            self.assertTrue((target / "sample" / "SKILL.md").is_file())

    @unittest.skipIf(os.name == "nt", "POSIX directory descriptors publish the receipt")
    def test_repair_keeps_the_previous_receipt_when_the_published_one_is_tampered_with(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, _target, _receipt = self._managed_fixture(directory, mode="copy")
            target, receipt = _target.resolve(), _receipt.resolve()
            shutil.rmtree(target / "sample")
            original = receipt.read_bytes()
            moved = Path(directory) / "moved-receipts"
            link, tampered = os.link, []

            def link_then_tamper(source, destination, *args, **kwargs):
                result = link(source, destination, *args, **kwargs)
                if not tampered and str(source).startswith(".sample.json.stage-") and kwargs.get("src_dir_fd") is not None:
                    tampered.append(True)
                    receipt.parent.rename(moved)
                    (moved / "sample.json").write_text("tampered while it was being written\n", encoding="utf-8")
                return result

            with mock.patch.object(os, "link", side_effect=link_then_tamper):
                result, payload = self._json_main(
                    ["repair", "--receipt", str(receipt), "--target", str(target), "--apply", "--json"], root=root,
                )

            self.assertEqual(1, result, payload)
            self.assertEqual([True], tampered)
            self.assertEqual("partial", payload["status"], payload)
            self.assertFalse((target / "sample").exists())
            kept = next(path for path in moved.iterdir() if path.name.startswith(".sample.json.previous-"))
            self.assertEqual(original, kept.read_bytes())
            self.assertEqual("tampered while it was being written\n", (moved / "sample.json").read_text(encoding="utf-8"))
            self.assertEqual(sorted(["sample.json", kept.name]), sorted(path.name for path in moved.iterdir()))
            failure = payload["error"]
            self.assertIn(f"the receipts directory was moved from {receipt.parent} to {moved.resolve()}", failure)
            self.assertIn(f"the previous receipt could not be put back and is kept as {kept.resolve()}", failure.replace("'", ""))
            self.assertIn("The rebuilt files were removed. Stop concurrent changes and inspect that directory manually", failure)
            self.assertEqual(kept.name, payload["recovery"]["retained_receipt"])
            self.assertEqual("present", payload["recovery"]["record_state"])

    def test_path_publication_removes_its_own_receipt_when_the_verification_cannot_read_it(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory).resolve()
            receipts = target / ".azhou" / "hub" / "receipts"
            receipts.mkdir(parents=True)
            receipt = receipts / "sample.json"
            holds, unreadable = azhou_hub._path_holds_content, []

            def fail_once(path: Path, content: bytes) -> bool:
                if path == receipt and not unreadable:
                    unreadable.append(True)
                    return False
                return holds(path, content)

            with mock.patch.object(azhou_hub, "_path_holds_content", side_effect=fail_once):
                with self.assertRaises(azhou_hub.PackageError):
                    azhou_hub._publish_receipt_through_path(receipt, b"{}\n", target=target)

            self.assertEqual([True], unreadable)
            self.assertEqual([], list(receipts.iterdir()))

    @unittest.skipIf(os.name == "nt", "POSIX directory descriptors publish the receipt")
    def test_update_never_replaces_an_entry_taken_before_the_previous_receipt_is_moved_aside(self) -> None:
        for planted in ("file", "symlink"):
            with self.subTest(planted=planted), tempfile.TemporaryDirectory() as directory:
                root, _target, _receipt = self._managed_fixture(directory, mode="copy")
                target, receipt = _target.resolve(), _receipt.resolve()
                shutil.rmtree(target / "sample")
                victim = target / "victim.txt"
                victim.write_text("precious-data\n", encoding="utf-8")
                link, publish, taken = os.link, azhou_hub._publish_exclusively, []

                def take_the_receipt_path() -> None:
                    taken.append(True)
                    receipt.unlink()
                    if planted == "symlink":
                        receipt.symlink_to(victim)
                    else:
                        receipt.write_text("another process owns this\n", encoding="utf-8")

                def take_then_link(source, destination, *args, **kwargs):
                    if not taken and source == receipt.name and str(destination).startswith(".sample.json.previous-"):
                        take_the_receipt_path()
                    return link(source, destination, *args, **kwargs)

                def take_then_move(source, destination, *args, **kwargs):
                    if not taken and source == receipt.name and str(destination).startswith(".sample.json.previous-"):
                        take_the_receipt_path()
                    return publish(source, destination, *args, **kwargs)

                with mock.patch.object(os, "link", side_effect=take_then_link), \
                        mock.patch.object(azhou_hub, "_publish_exclusively", side_effect=take_then_move):
                    result, payload = self._json_main(
                        ["repair", "--receipt", str(receipt), "--target", str(target), "--apply", "--json"], root=root,
                    )

                self.assertEqual(1, result, payload)
                self.assertEqual("rolled_back", payload["status"], payload)
                self.assertEqual([True], taken)
                self.assertNotIn("recovery", payload)
                self.assertIn(f"the receipt at {receipt} changed while the new one was being written", payload["error"])
                self.assertIn(
                    "The rebuilt files were removed; nothing from this command remains on disk. Resolve the cause, then run this command again",
                    payload["error"],
                )
                self.assertFalse((target / "sample").exists() or (target / "sample").is_symlink())
                self.assertEqual("precious-data\n", victim.read_text(encoding="utf-8"))
                if planted == "symlink":
                    self.assertEqual(os.path.normcase(os.path.realpath(victim)), os.path.normcase(os.path.realpath(receipt)))
                else:
                    self.assertEqual("another process owns this\n", receipt.read_text(encoding="utf-8"))
                self.assertEqual(["sample.json"], sorted(path.name for path in receipt.parent.iterdir()))

    @unittest.skipIf(os.name == "nt", "POSIX directory descriptors publish the receipt")
    def test_update_refuses_when_the_receipt_path_is_taken_after_the_previous_receipt_was_moved_aside(self) -> None:
        for command in ("repair", "migrate"):
            for planted in ("file", "symlink"):
                with self.subTest(command=command, planted=planted), tempfile.TemporaryDirectory() as directory:
                    root, _target, _receipt = self._managed_fixture(directory, mode="copy")
                    target, receipt = _target.resolve(), _receipt.resolve()
                    original = receipt.read_bytes()
                    victim = target / "victim.txt"
                    victim.write_text("precious-data\n", encoding="utf-8")
                    if command == "repair":
                        shutil.rmtree(target / "sample")
                        argv = ["repair", "--receipt", str(receipt), "--target", str(target), "--apply", "--json"]
                    else:
                        argv = ["migrate", "--receipt", str(receipt), "--target", str(target), "--mode", "link", "--apply", "--json"]
                    link, publish, taken = os.link, azhou_hub._publish_exclusively, []

                    def take_the_receipt_path() -> None:
                        taken.append(True)
                        if receipt.exists() or receipt.is_symlink():
                            receipt.unlink()
                        if planted == "symlink":
                            receipt.symlink_to(victim)
                        else:
                            receipt.write_text("another process owns this\n", encoding="utf-8")

                    def link_then_take(source, destination, *args, **kwargs):
                        result = link(source, destination, *args, **kwargs)
                        if not taken and source == receipt.name and str(destination).startswith(".sample.json.previous-"):
                            take_the_receipt_path()
                        return result

                    def move_then_take(source, destination, *args, **kwargs):
                        result = publish(source, destination, *args, **kwargs)
                        if not taken and source == receipt.name and str(destination).startswith(".sample.json.previous-"):
                            take_the_receipt_path()
                        return result

                    with mock.patch.object(os, "link", side_effect=link_then_take), \
                            mock.patch.object(azhou_hub, "_publish_exclusively", side_effect=move_then_take):
                        result, payload = self._json_main(argv, root=root)

                    self.assertEqual(1, result, payload)
                    self.assertEqual([True], taken)
                    self.assertEqual("partial", payload["status"], payload)
                    kept = next(path for path in receipt.parent.iterdir() if ".previous-" in path.name)
                    self.assertEqual(original, kept.read_bytes())
                    self.assertEqual("precious-data\n", victim.read_text(encoding="utf-8"))
                    if planted == "symlink":
                        self.assertEqual(os.path.normcase(os.path.realpath(victim)), os.path.normcase(os.path.realpath(receipt)))
                    else:
                        self.assertEqual("another process owns this\n", receipt.read_text(encoding="utf-8"))
                    failure = payload["error"]
                    self.assertIn(f"receipt path appeared while the receipt was being written: {receipt}", failure)
                    self.assertIn(f"the previous receipt could not be put back and is kept as {kept}", failure)
                    self.assertIn(
                        f"Stop concurrent changes and inspect {receipt.parent} manually; do not automatically delete or retry", failure,
                    )
                    self.assertEqual(kept.name, payload["recovery"]["retained_receipt"])
                    self.assertEqual("absent", payload["recovery"]["record_state"])
                    self.assertEqual([], [path.name for path in receipt.parent.iterdir() if ".stage-" in path.name])
                    if command == "repair":
                        self.assertFalse((target / "sample").exists() or (target / "sample").is_symlink())
                        self.assertIn("The rebuilt files were removed; nothing from this command remains on disk. Stop concurrent changes", failure)
                    else:
                        self.assertTrue((target / "sample" / "SKILL.md").is_file())
                        self.assertIn("The mode switch was undone and the previous installation is back in place. Stop concurrent changes", failure)

    @unittest.skipIf(os.name == "nt", "POSIX directory descriptors publish the receipt")
    def test_repair_refuses_when_the_receipt_cannot_be_moved_aside_exclusively(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, _target, _receipt = self._managed_fixture(directory, mode="copy")
            target, receipt = _target.resolve(), _receipt.resolve()
            shutil.rmtree(target / "sample")
            original = receipt.read_bytes()
            publish = azhou_hub._publish_exclusively

            def refuse_receipt_moves(source, destination, *args, **kwargs):
                if source == receipt.name:
                    raise OSError(errno.ENOTSUP, "atomic exclusive publication is unavailable", str(destination))
                return publish(source, destination, *args, **kwargs)

            with mock.patch.object(azhou_hub, "_publish_exclusively", side_effect=refuse_receipt_moves):
                result, payload = self._json_main(
                    ["repair", "--receipt", str(receipt), "--target", str(target), "--apply", "--json"], root=root,
                )

            self.assertEqual(1, result, payload)
            self.assertEqual("rolled_back", payload["status"], payload)
            self.assertFalse((target / "sample").exists() or (target / "sample").is_symlink())
            self.assertEqual(original, receipt.read_bytes())
            self.assertEqual(["sample.json"], sorted(path.name for path in receipt.parent.iterdir()))
            self.assertIn("the managed receipt cannot be replaced safely here", payload["error"])
            self.assertIn(
                "The rebuilt files were removed; nothing from this command remains on disk. Resolve the cause, then run this command again",
                payload["error"],
            )

    def test_path_publication_never_replaces_an_entry_that_appears_before_it(self) -> None:
        for planted in ("file", "symlink"):
            with self.subTest(planted=planted), tempfile.TemporaryDirectory() as directory:
                target = Path(directory).resolve()
                receipts = target / ".azhou" / "hub" / "receipts"
                receipts.mkdir(parents=True)
                receipt, victim = receipts / "sample.json", target / "victim.txt"
                victim.write_text("precious-data\n", encoding="utf-8")
                fsync, planted_by_test = os.fsync, []

                def plant_then_fsync(descriptor: int) -> None:
                    if not planted_by_test:
                        planted_by_test.append(True)
                        if planted == "symlink":
                            receipt.symlink_to(victim)
                        else:
                            receipt.write_text("written by someone else\n", encoding="utf-8")
                    fsync(descriptor)

                with mock.patch.object(os, "fsync", side_effect=plant_then_fsync):
                    with self.assertRaises(azhou_hub.ReceiptWriteError) as refused:
                        self._publish_through_path_guard(receipt, target, b"{}\n", None)

                self.assertEqual([True], planted_by_test)
                self.assertIn(
                    f"receipt path appeared while the receipt was being written: {receipt}", str(refused.exception).replace("'", "")
                )
                self.assertEqual("precious-data\n", victim.read_text(encoding="utf-8"))
                if planted == "symlink":
                    self.assertEqual(os.path.normcase(os.path.realpath(victim)), os.path.normcase(os.path.realpath(receipt)))
                    self.assertIn(
                        f"Remove the symlink {receipt} after confirming nothing depends on it, then run this command again",
                        refused.exception.step.replace("'", ""),
                    )
                else:
                    self.assertEqual("written by someone else\n", receipt.read_text(encoding="utf-8"))
                    self.assertEqual("Run this command again", refused.exception.step)
                self.assertEqual(["sample.json"], sorted(path.name for path in receipts.iterdir()))

    def _publish_through_path_guard(self, receipt: Path, target: Path, content: bytes, replaces) -> None:
        with mock.patch.dict(sys.modules, {"azhou_windows_path_guard": types.SimpleNamespace(PathGuard=PathGuardStub)}):
            azhou_hub._publish_receipt_behind_path_guard(receipt, receipt, target, content, replaces)

    def test_path_publication_refuses_when_the_receipt_path_is_taken_after_the_previous_receipt_was_moved_aside(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, _target, _receipt = self._managed_fixture(directory, mode="copy")
            target, receipt = _target.resolve(), _receipt.resolve()
            loaded = json.loads(receipt.read_text(encoding="utf-8"))
            original = receipt.read_bytes()
            publish, moved = azhou_hub._publish_exclusively, []

            def move_then_take(source, destination, *args, **kwargs):
                result = publish(source, destination, *args, **kwargs)
                if not moved and Path(source) == receipt:
                    moved.append(destination)
                    receipt.write_text("another process owns this\n", encoding="utf-8")
                return result

            with mock.patch.object(azhou_hub, "_publish_exclusively", side_effect=move_then_take):
                with self.assertRaises(azhou_hub.ReceiptWriteError) as refused:
                    self._publish_through_path_guard(
                        receipt, target, b'{"written by this command": true}\n',
                        (azhou_hub._path_identity(receipt), loaded["integrity_digest"]),
                    )

            self.assertEqual(1, len(moved))
            kept = Path(moved[0])
            self.assertEqual(original, kept.read_bytes())
            self.assertEqual("another process owns this\n", receipt.read_text(encoding="utf-8"))
            self.assertIn(
                f"receipt path appeared while the receipt was being written: {receipt}", str(refused.exception).replace("'", "")
            )
            self.assertIn(
                f"the previous receipt could not be put back and is kept as {kept}", str(refused.exception).replace("'", "")
            )
            self.assertEqual(
                f"Stop concurrent changes and inspect {receipt.parent} manually; do not automatically delete or retry",
                refused.exception.step.replace("'", ""),
            )
            self.assertEqual(sorted(["sample.json", kept.name]), sorted(path.name for path in receipt.parent.iterdir()))

    def test_path_publication_keeps_the_previous_receipt_when_the_new_one_cannot_be_verified(self) -> None:
        for readable_again in (True, False):
            with self.subTest(readable_again=readable_again), tempfile.TemporaryDirectory() as directory:
                root, _target, _receipt = self._managed_fixture(directory, mode="copy")
                target, receipt = _target.resolve(), _receipt.resolve()
                loaded = json.loads(receipt.read_text(encoding="utf-8"))
                original, written = receipt.read_bytes(), b'{"written by this command": true}\n'
                holds, unreadable = azhou_hub._path_holds_content, []

                def read_back(path: Path, content: bytes) -> bool:
                    if path == receipt and (not readable_again or not unreadable):
                        unreadable.append(True)
                        return False
                    return holds(path, content)

                with mock.patch.object(azhou_hub, "_path_holds_content", side_effect=read_back):
                    with self.assertRaises(azhou_hub.PackageError) as failed:
                        self._publish_through_path_guard(
                            receipt, target, written, (azhou_hub._path_identity(receipt), loaded["integrity_digest"]),
                        )

                self.assertTrue(unreadable)
                if readable_again:
                    self.assertIn(
                        "the receipt written by this command was removed. The previous receipt is back in place.", str(failed.exception),
                    )
                    self.assertEqual(original, receipt.read_bytes())
                    self.assertEqual(["sample.json"], sorted(path.name for path in receipt.parent.iterdir()))
                else:
                    kept = next(path for path in receipt.parent.iterdir() if ".previous-" in path.name)
                    self.assertIn(
                        f"could not be verified; the previous receipt could not be put back and is kept as {kept}",
                        str(failed.exception).replace("'", ""),
                    )
                    self.assertEqual(written, receipt.read_bytes())
                    self.assertEqual(original, kept.read_bytes())
                    self.assertEqual(sorted(["sample.json", kept.name]), sorted(path.name for path in receipt.parent.iterdir()))

    def test_path_publication_reports_a_receipt_carried_away_before_it_could_be_verified_as_moved(self) -> None:
        for replacing in (False, True):
            with self.subTest(replacing=replacing), tempfile.TemporaryDirectory() as directory:
                root, _target, _receipt = self._managed_fixture(directory, mode="copy")
                target, receipt = _target.resolve(), _receipt.resolve()
                original = receipt.read_bytes()
                loaded = json.loads(receipt.read_text(encoding="utf-8"))
                if not replacing:
                    receipt.unlink()
                carried = receipt.with_name("carried-away.json")
                content = b'{"written by this command": true}\n'
                link, carried_away = os.link, []

                def link_then_carry(source, destination, *args, **kwargs):
                    result = link(source, destination, *args, **kwargs)
                    if not carried_away and Path(source).parent == receipt.parent and Path(source).name.startswith(".sample.json."):
                        carried_away.append(True)
                        receipt.rename(carried)
                    return result

                with mock.patch.object(os, "link", side_effect=link_then_carry):
                    with self.assertRaises(azhou_hub.ReceiptWriteError) as refused:
                        self._publish_through_path_guard(
                            receipt, target, content,
                            (azhou_hub._path_identity(receipt), loaded["integrity_digest"]) if replacing else None,
                        )

                self.assertEqual([True], carried_away)
                failure = refused.exception
                self.assertEqual("moved", failure.recovery["record_state"])
                self.assertEqual(str(receipt), failure.recovery["receipt"])
                self.assertEqual(str(receipt.parent), failure.recovery["observed_directory"])
                self.assertTrue(azhou_hub._receipt_may_remain(failure.recovery))
                self.assertIn("was moved before it could be verified", str(failure))
                self.assertIn("may still be in", str(failure))
                self.assertNotIn("was removed", str(failure))
                self.assertEqual(
                    f"Stop concurrent changes and inspect {receipt.parent} manually; do not automatically delete or retry",
                    failure.step.replace("'", ""),
                )
                self.assertIn("Do not automatically delete or retry", failure.recovery["next_action"])
                self.assertEqual(content, carried.read_bytes())
                if replacing:
                    self.assertIn("The previous receipt is back in place.", str(failure))
                    self.assertNotIn("retained_receipt", failure.recovery)
                    self.assertEqual(original, receipt.read_bytes())
                    self.assertEqual(sorted(["carried-away.json", "sample.json"]), sorted(path.name for path in receipt.parent.iterdir()))
                else:
                    self.assertNotIn("previous receipt", str(failure))
                    self.assertEqual(["carried-away.json"], sorted(path.name for path in receipt.parent.iterdir()))

    @unittest.skipIf(os.name == "nt", "POSIX directory descriptors publish the receipt")
    def test_publication_is_withdrawn_when_an_opened_directory_is_replaced_by_a_symlink_to_itself(self) -> None:
        for command in ("setup", "repair", "migrate"):
            for component in ("hub", "receipts"):
                with self.subTest(command=command, component=component), tempfile.TemporaryDirectory() as directory:
                    if command == "setup":
                        root, _source, _target = self._fixture_repo(directory)
                        target = _target.resolve()
                        target.mkdir()
                        receipt = target / ".azhou" / "hub" / "receipts" / "sample.json"
                        argv = ["setup", "--managed", "--skill", "sample", "--target", str(target), "--mode", "copy", "--apply", "--json"]
                        original = None
                    else:
                        root, _target, _receipt = self._managed_fixture(directory, mode="copy")
                        target, receipt = _target.resolve(), _receipt.resolve()
                        original = receipt.read_bytes()
                        if command == "repair":
                            shutil.rmtree(target / "sample")
                            argv = ["repair", "--receipt", str(receipt), "--target", str(target), "--apply", "--json"]
                        else:
                            argv = ["migrate", "--receipt", str(receipt), "--target", str(target), "--mode", "link", "--apply", "--json"]
                    opened = receipt.parent if component == "receipts" else receipt.parent.parent
                    moved = opened.with_name(f"{opened.name}-moved")
                    link, swapped = os.link, []

                    def link_then_swap(source, destination, *args, **kwargs):
                        result = link(source, destination, *args, **kwargs)
                        if not swapped and str(source).startswith(".sample.json.stage-") and kwargs.get("src_dir_fd") is not None:
                            swapped.append(True)
                            opened.rename(moved)
                            opened.symlink_to(moved.name, target_is_directory=True)
                        return result

                    with mock.patch.object(os, "link", side_effect=link_then_swap):
                        result, payload = self._json_main(argv, root=root)

                    self.assertEqual(1, result, payload)
                    self.assertEqual([True], swapped)
                    self.assertEqual("rolled_back", payload["status"], payload)
                    self.assertNotIn("recovery", payload)
                    self.assertTrue(opened.is_symlink())
                    self.assertEqual(moved.resolve(), opened.resolve())
                    held = moved / "receipts" if component == "hub" else moved
                    self.assertEqual([] if command == "setup" else ["sample.json"], sorted(path.name for path in held.iterdir()))
                    if original is not None:
                        self.assertEqual(original, (held / "sample.json").read_bytes())
                    failure = payload["error"]
                    self.assertIn(f"contains a symlink: {opened}; the receipt written into it was removed", failure)
                    self.assertIn(
                        f"Check {receipt.parent} and every directory above it up to the target: remove any symlink and move any "
                        "non-directory elsewhere after confirming nothing depends on it, then run this command again",
                        failure,
                    )
                    if command == "setup":
                        self.assertFalse((target / "sample").exists() or (target / "sample").is_symlink())
                        self.assertIn("nothing from this setup remains on disk. Check ", failure)
                    elif command == "repair":
                        self.assertFalse((target / "sample").exists() or (target / "sample").is_symlink())
                        self.assertIn(", and the previous receipt is back in place. The rebuilt files were removed; nothing from this command remains on disk. ", failure)
                    else:
                        self.assertTrue((target / "sample" / "SKILL.md").is_file())
                        self.assertIn(", and the previous receipt is back in place. The mode switch was undone and the previous installation is back in place. ", failure)

    def test_path_publication_is_withdrawn_when_a_directory_above_the_receipts_becomes_a_symlink(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory).resolve()
            receipt = target / ".azhou" / "hub" / "receipts" / "sample.json"
            hub, moved = target / ".azhou" / "hub", target / ".azhou" / "hub-moved"
            link, swapped = os.link, []

            def link_then_swap(source, destination, *args, **kwargs):
                result = link(source, destination, *args, **kwargs)
                if not swapped and Path(destination) == receipt:
                    swapped.append(True)
                    hub.rename(moved)
                    hub.symlink_to(moved.name, target_is_directory=True)
                return result

            with mock.patch.object(os, "link", side_effect=link_then_swap):
                with self.assertRaises(azhou_hub.ReceiptWriteError) as refused:
                    self._publish_through_path_guard(receipt, target, b"{}\n", None)

            self.assertEqual([True], swapped)
            self.assertTrue(hub.is_symlink())
            self.assertEqual([], list((moved / "receipts").iterdir()))
            self.assertIn(
                f"contains a symlink: {hub}; the receipt written by this command was removed", str(refused.exception).replace("'", "")
            )
            self.assertIn("remove any symlink and move any non-directory elsewhere", refused.exception.step)

    @unittest.skipIf(os.name == "nt", "POSIX directory descriptors publish the receipt")
    def test_update_refuses_when_the_entry_moved_aside_is_no_longer_the_previous_receipt(self) -> None:
        step = "Stop concurrent changes and inspect the receipts directory manually; do not automatically delete or retry"
        for take_the_path in (False, True):
            with self.subTest(take_the_path=take_the_path), tempfile.TemporaryDirectory() as directory:
                root, _target, _receipt = self._managed_fixture(directory, mode="copy")
                target, receipt = _target.resolve(), _receipt.resolve()
                shutil.rmtree(target / "sample")
                publish, swapped = azhou_hub._publish_exclusively, []

                def move_then_swap(source, destination, *args, **kwargs):
                    result = publish(source, destination, *args, **kwargs)
                    if not swapped and source == receipt.name and str(destination).startswith(".sample.json.previous-"):
                        swapped.append(destination)
                        parent = kwargs["directory_fd"]
                        os.unlink(destination, dir_fd=parent)
                        descriptor = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644, dir_fd=parent)
                        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
                            handle.write("written by someone else\n")
                        if take_the_path:
                            receipt.write_text("another process owns this\n", encoding="utf-8")
                    return result

                with mock.patch.object(azhou_hub, "_publish_exclusively", side_effect=move_then_swap):
                    result, payload = self._json_main(
                        ["repair", "--receipt", str(receipt), "--target", str(target), "--apply", "--json"], root=root,
                    )

                self.assertEqual(1, result, payload)
                self.assertEqual(1, len(swapped))
                self.assertIn(f"the receipt at {receipt} changed while the new one was being written", payload["error"])
                self.assertFalse((target / "sample").exists() or (target / "sample").is_symlink())
                names = sorted(path.name for path in receipt.parent.iterdir())
                if take_the_path:
                    self.assertEqual("partial", payload["status"], payload)
                    self.assertIn(
                        f"the entry found in its place could not be put back and is kept as {receipt.parent / swapped[0]}",
                        payload["error"],
                    )
                    self.assertIn(f"The rebuilt files were removed; nothing from this command remains on disk. {step}", payload["error"])
                    self.assertEqual(step, payload["next_action"])
                    self.assertEqual("displaced", payload["recovery"]["record_state"])
                    self.assertEqual(swapped[0], payload["recovery"]["record_name"])
                    self.assertNotIn("retained_receipt", payload["recovery"])
                    self.assertEqual("another process owns this\n", receipt.read_text(encoding="utf-8"))
                    self.assertEqual("written by someone else\n", (receipt.parent / swapped[0]).read_text(encoding="utf-8"))
                    self.assertEqual(sorted(["sample.json", swapped[0]]), names)
                else:
                    self.assertEqual("rolled_back", payload["status"], payload)
                    self.assertNotIn("recovery", payload)
                    self.assertIn(
                        "The rebuilt files were removed; nothing from this command remains on disk. Resolve the cause, then run "
                        "this command again",
                        payload["error"],
                    )
                    self.assertEqual("written by someone else\n", receipt.read_text(encoding="utf-8"))
                    self.assertEqual(["sample.json"], names)

    def test_path_publication_refuses_when_the_entry_moved_aside_is_no_longer_the_previous_receipt(self) -> None:
        for take_the_path in (False, True):
            with self.subTest(take_the_path=take_the_path), tempfile.TemporaryDirectory() as directory:
                root, _target, _receipt = self._managed_fixture(directory, mode="copy")
                target, receipt = _target.resolve(), _receipt.resolve()
                loaded = json.loads(receipt.read_text(encoding="utf-8"))
                publish, swapped = azhou_hub._publish_exclusively, []

                def move_then_swap(source, destination, *args, **kwargs):
                    result = publish(source, destination, *args, **kwargs)
                    if not swapped and Path(source) == receipt and ".previous-" in Path(destination).name:
                        swapped.append(Path(destination))
                        Path(destination).unlink()
                        Path(destination).write_text("written by someone else\n", encoding="utf-8")
                        if take_the_path:
                            receipt.write_text("another process owns this\n", encoding="utf-8")
                    return result

                with mock.patch.object(azhou_hub, "_publish_exclusively", side_effect=move_then_swap):
                    with self.assertRaises(azhou_hub.ReceiptWriteError) as refused:
                        self._publish_through_path_guard(
                            receipt, target, b'{"written by this command": true}\n',
                            (azhou_hub._path_identity(receipt), loaded["integrity_digest"]),
                        )

                self.assertEqual(1, len(swapped))
                self.assertIn(
                    f"the receipt at {receipt} changed while the new one was being written", str(refused.exception).replace("'", "")
                )
                names = sorted(path.name for path in receipt.parent.iterdir())
                if take_the_path:
                    self.assertIn(
                        f"the entry found in its place could not be put back and is kept as {swapped[0]}",
                        str(refused.exception).replace("'", ""),
                    )
                    self.assertEqual(
                        "Stop concurrent changes and inspect the receipts directory manually; do not automatically delete or retry",
                        refused.exception.step,
                    )
                    self.assertEqual("another process owns this\n", receipt.read_text(encoding="utf-8"))
                    self.assertEqual("written by someone else\n", swapped[0].read_text(encoding="utf-8"))
                    self.assertEqual(sorted(["sample.json", swapped[0].name]), names)
                else:
                    self.assertEqual("Resolve the cause, then run this command again", refused.exception.step)
                    self.assertEqual("written by someone else\n", receipt.read_text(encoding="utf-8"))
                    self.assertEqual(["sample.json"], names)

    def _workspace_target(self, directory: str) -> tuple[Path, Path]:
        target = (Path(directory) / "workspace" / ".agents" / "skills").resolve()
        target.mkdir(parents=True)
        return target, target / ".azhou" / "hub" / "receipts" / "sample.json"

    @unittest.skipIf(os.name == "nt" or not hasattr(os, "geteuid") or os.geteuid() == 0, "directory permissions bind only non-root POSIX users")
    def test_setup_names_the_receipt_and_stage_left_behind_when_the_receipts_directory_becomes_unreadable(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, _source, _target = self._fixture_repo(directory)
            target = _target.resolve()
            target.mkdir()
            receipt = target / ".azhou" / "hub" / "receipts" / "sample.json"
            link, sealed = os.link, []

            def link_then_seal(source, destination, *args, **kwargs):
                result = link(source, destination, *args, **kwargs)
                if str(source).startswith(".sample.json.stage-") and kwargs.get("src_dir_fd") is not None:
                    sealed.append(True)
                    receipt.parent.chmod(0o000)
                return result

            try:
                with mock.patch.object(os, "link", side_effect=link_then_seal):
                    result, payload = self._json_main(
                        ["setup", "--managed", "--skill", "sample", "--target", str(target), "--mode", "copy", "--apply", "--json"],
                        root=root,
                    )
            finally:
                receipt.parent.chmod(0o700)

            self.assertEqual([True], sealed)
            self.assertEqual(1, result, payload)
            self.assertEqual("partial", payload["status"], payload)
            self.assertFalse((target / "sample").exists() or (target / "sample").is_symlink())
            recovery = payload["recovery"]
            self.assertEqual((str(receipt), "unknown"), (recovery["receipt"], recovery["record_state"]))
            self.assertEqual(str(receipt.parent), str(Path(recovery["staging_receipt"]).parent))
            self.assertIn("Permission denied", payload["error"])
            self.assertIn(str(receipt), payload["error"])
            self.assertIn(str(receipt.parent), payload["error"])
            self.assertNotIn("nothing from this setup remains on disk", payload["error"])
            published, stage = receipt.read_bytes(), Path(recovery["staging_receipt"])
            self.assertEqual("copy", json.loads(published)["mode"])
            self.assertEqual(published, stage.read_bytes())
            self.assertEqual(sorted(["sample.json", stage.name]), sorted(path.name for path in receipt.parent.iterdir()))

    @unittest.skipIf(os.name == "nt", "POSIX directory descriptors publish the receipt")
    def test_setup_reports_a_staging_file_it_cannot_remove_after_a_failed_write(self) -> None:
        for refuse_removal in (False, True):
            with self.subTest(refuse_removal=refuse_removal), tempfile.TemporaryDirectory() as directory:
                root, _source, _target = self._fixture_repo(directory)
                target = _target.resolve()
                target.mkdir()
                receipt = target / ".azhou" / "hub" / "receipts" / "sample.json"
                failed, unlink = [], os.unlink

                def fail_once(descriptor: int) -> None:
                    if not failed:
                        failed.append(True)
                        raise OSError(errno.ENOSPC, "No space left on device")

                def keep_stage(name, *args, **kwargs):
                    if os.path.basename(os.fsdecode(name)).startswith(".sample.json.stage-"):
                        raise PermissionError(errno.EACCES, "staging file is busy")
                    return unlink(name, *args, **kwargs)

                with ExitStack() as stack:
                    stack.enter_context(mock.patch.object(os, "fsync", side_effect=fail_once))
                    if refuse_removal:
                        stack.enter_context(mock.patch.object(os, "unlink", side_effect=keep_stage))
                    result, payload = self._json_main(
                        ["setup", "--managed", "--skill", "sample", "--target", str(target), "--mode", "copy", "--apply", "--json"],
                        root=root,
                    )

                self.assertEqual([True], failed)
                self.assertEqual(1, result, payload)
                self.assertFalse((target / "sample").exists() or (target / "sample").is_symlink())
                self.assertIn("cannot write the managed receipt", payload["error"])
                self.assertFalse(receipt.exists())
                names = sorted(path.name for path in receipt.parent.iterdir())
                if refuse_removal:
                    self.assertEqual("partial", payload["status"], payload)
                    self.assertNotIn("nothing from this setup remains on disk", payload["error"])
                    recovery = payload["recovery"]
                    self.assertEqual(("absent", str(receipt.parent / names[0])), (recovery["record_state"], recovery["staging_receipt"]))
                    self.assertIn("may remain as " + str(receipt.parent / names[0]), payload["error"])
                    shown = io.StringIO()
                    with redirect_stdout(shown):
                        azhou_hub._print_setup(payload)
                    self.assertIn(payload["error"], shown.getvalue())
                else:
                    self.assertEqual("rolled_back", payload["status"], payload)
                    self.assertNotIn("recovery", payload)
                    self.assertIn("nothing from this setup remains on disk. Resolve the cause, then run this command again", payload["error"])
                    self.assertEqual([], names)

    @unittest.skipIf(os.name == "nt", "POSIX directory descriptors publish the receipt")
    def test_setup_removes_its_staging_file_through_the_held_directory_after_a_failed_write(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, _source, _target = self._fixture_repo(directory)
            target = _target.resolve()
            target.mkdir()
            receipt = target / ".azhou" / "hub" / "receipts" / "sample.json"
            moved = Path(directory) / "moved-receipts"
            fsync, planted = os.fsync, []

            def swap_then_fail(descriptor: int) -> None:
                fsync(descriptor)
                if not planted:
                    receipt.parent.rename(moved)
                    receipt.parent.mkdir()
                    planted.append(next(path.name for path in moved.iterdir() if path.name.startswith(".sample.json.stage-")))
                    (receipt.parent / planted[0]).write_bytes(b"written by someone else\n")
                raise OSError(errno.ENOSPC, "No space left on device")

            with mock.patch.object(os, "fsync", side_effect=swap_then_fail):
                result, payload = self._json_main(
                    ["setup", "--managed", "--skill", "sample", "--target", str(target), "--mode", "copy", "--apply", "--json"],
                    root=root,
                )

            self.assertEqual(1, len(planted))
            self.assertEqual(1, result, payload)
            self.assertEqual("rolled_back", payload["status"], payload)
            self.assertNotIn("recovery", payload)
            self.assertIn("cannot write the managed receipt", payload["error"])
            self.assertIn("nothing from this setup remains on disk", payload["error"])
            self.assertFalse(receipt.exists())
            self.assertFalse((target / "sample").exists() or (target / "sample").is_symlink())
            self.assertEqual([], list(moved.iterdir()))
            self.assertEqual([planted[0]], sorted(path.name for path in receipt.parent.iterdir()))
            self.assertEqual(b"written by someone else\n", (receipt.parent / planted[0]).read_bytes())

    @unittest.skipIf(os.name == "nt", "POSIX directory descriptors publish the receipt")
    def test_setup_and_repair_warn_when_a_verified_publication_cannot_remove_its_staging_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, _source, _target = self._fixture_repo(directory)
            target = _target.resolve()
            target.mkdir()
            receipt = target / ".azhou" / "hub" / "receipts" / "sample.json"
            remove = azhou_hub._remove_receipt_entry

            def keep_stage(name, directory_fd=None):
                return False if str(name).startswith(".sample.json.stage-") else remove(name, directory_fd)

            with mock.patch.object(azhou_hub, "_remove_receipt_entry", side_effect=keep_stage):
                result, payload = self._json_main(
                    ["setup", "--managed", "--skill", "sample", "--target", str(target), "--mode", "copy", "--apply", "--json"],
                    root=root,
                )
                self.assertEqual(0, result, payload)
                self.assertEqual("pass", payload["status"], payload)
                stage = Path(payload["warning"].rsplit(" may remain as ", 1)[1])
                self.assertTrue(stage.name.startswith(".sample.json.stage-"))
                self.assertEqual(receipt.read_bytes(), stage.read_bytes())
                self.assertTrue((target / "sample" / "SKILL.md").is_file())
                shown = io.StringIO()
                with redirect_stdout(shown):
                    azhou_hub._print_setup(payload)
                self.assertIn(f"[WARN] {payload['warning']}", shown.getvalue())

                stage.unlink()
                shutil.rmtree(target / "sample")
                result, repaired = self._json_main(
                    ["repair", "--receipt", str(receipt), "--target", str(target), "--apply", "--json"], root=root,
                )
            self.assertEqual(0, result, repaired)
            self.assertEqual("pass", repaired["status"], repaired)
            self.assertTrue(repaired["warning"].startswith("the staging file written by this command "))
            stage = Path(repaired["warning"].rsplit(" may remain as ", 1)[1])
            self.assertEqual(receipt.read_bytes(), stage.read_bytes())
            self.assertEqual(sorted(["sample.json", stage.name]), sorted(path.name for path in receipt.parent.iterdir()))
            shown = io.StringIO()
            with redirect_stdout(shown):
                azhou_hub._print_lifecycle("repair", repaired, target)
            self.assertIn(f"[WARN] {repaired['warning']}", shown.getvalue())

    def test_setup_refuses_a_reinstall_whose_uninstall_state_cannot_be_determined(self) -> None:
        read_text = Path.read_text

        def unreadable_receipt(receipt: Path):
            def deny(path, *args, **kwargs):
                if path == receipt:
                    raise PermissionError(errno.EACCES, "receipt is unreadable", str(path))
                return read_text(path, *args, **kwargs)

            return mock.patch.object(Path, "read_text", deny)

        def records_become_a_file(receipt: Path):
            records = receipt.parent.parent / "uninstalled"
            record = next(records.iterdir())
            record.unlink()
            records.rmdir()
            records.write_text("not a directory\n", encoding="utf-8")
            return nullcontext()

        def record_recreated_elsewhere(receipt: Path):
            record = next((receipt.parent.parent / "uninstalled").iterdir())
            content = record.read_bytes()
            record.unlink()
            record.write_bytes(content)
            return nullcontext()

        def unreadable_receipts(receipt: Path):
            listdir = os.listdir

            def deny(path, *args, **kwargs):
                if not isinstance(path, int) and Path(os.fsdecode(path)) == receipt.parent:
                    raise PermissionError(errno.EACCES, "receipts are unreadable", str(path))
                return listdir(path, *args, **kwargs)

            return mock.patch.object(os, "listdir", deny)

        breakers = {
            "receipt unreadable": unreadable_receipt,
            "records replaced by a file": records_become_a_file,
            "record recreated with a new identity": record_recreated_elsewhere,
            "records unreadable": lambda receipt: self._unreadable_uninstall_records(receipt.parent.parent / "uninstalled"),
            "receipts unreadable": unreadable_receipts,
        }
        for name, break_state in breakers.items():
            with self.subTest(scenario=name), tempfile.TemporaryDirectory() as directory:
                root, _source, _target = self._fixture_repo(directory)
                target, receipt = self._workspace_target(directory)
                result, installed = self._json_main(
                    ["setup", "--managed", "--receipt", str(receipt), "--skill", "sample", "--target", str(target),
                     "--mode", "copy", "--apply", "--json"], root=root,
                )
                self.assertEqual(0, result, installed)
                result, removed = self._json_main(
                    ["uninstall", "--receipt", str(receipt), "--target", str(target), "--apply", "--json"], root=root,
                )
                self.assertEqual(0, result, removed)
                before = sorted((entry.name, (receipt.parent / entry.name).read_bytes()) for entry in os.scandir(receipt.parent))

                with break_state(receipt):
                    for argv in (
                        ["setup", "--skill", "sample", "--target", str(target), "--mode", "copy", "--json"],
                        ["setup", "--skill", "sample", "--target", str(target), "--mode", "copy", "--apply", "--json"],
                        ["setup", "--managed", "--skill", "sample", "--target", str(target), "--mode", "copy", "--json"],
                        ["setup", "--managed", "--receipt", str(receipt.with_name("again.json")), "--skill", "sample",
                         "--target", str(target), "--mode", "copy", "--json"],
                    ):
                        with self.subTest(command=" ".join(argv[:4])):
                            result, plan = self._json_main(argv, root=root)
                            self.assertEqual(1, result, plan)
                            self.assertEqual("fail", plan["status"], plan)
                            details = plan["skills"][0]["details"]
                            self.assertIn("Nothing on disk was changed", details)
                            shown = receipt.parent if name == "receipts unreadable" else receipt
                            self.assertIn(str(shown), details.replace("'", ""))
                            self.assertRegex(details, "cannot be determined|records a completed uninstall")
                            self.assertFalse((target / "sample").exists() or (target / "sample").is_symlink())

                    stdout, stderr = io.StringIO(), io.StringIO()
                    with redirect_stdout(stdout), redirect_stderr(stderr):
                        result = azhou_hub.main(
                            ["install", "--component", "hub-skills", "--workspace", str(target.parent.parent), "--dry-run"], root=root,
                        )
                    self.assertEqual(1, result, stdout.getvalue() + stderr.getvalue())
                    self.assertIn("cannot be determined", stdout.getvalue() + stderr.getvalue())
                    self.assertFalse((target / "sample").exists() or (target / "sample").is_symlink())
                    self.assertEqual(before, sorted((entry.name, (receipt.parent / entry.name).read_bytes()) for entry in os.scandir(receipt.parent)))

    def test_doctor_and_setup_treat_publisher_leftovers_as_residue_not_receipts(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, _target, _receipt = self._managed_fixture(directory, mode="copy")
            target, receipt = _target.resolve(), _receipt.resolve()
            residue = [
                receipt.with_name(f".{receipt.name}.{suffix}")
                for suffix in ("stage-" + "a1" * 16, "previous-" + "b2" * 16, "c3d4e5f6")
            ]
            for path in residue:
                path.write_bytes(b"")

            result, report = self._json_main(["doctor", "--skill", "sample", "--target", str(target), "--json"], root=root)
            self.assertEqual(0, result, report)
            self.assertTrue(report["valid"])
            row = self._receipt_row(report)
            self.assertEqual("warn", row["status"])
            self.assertIn("1 checkout-managed receipt(s) verified", row["details"])
            for path in residue:
                self.assertIn(str(path), row["details"])
            self.assertIn(
                f"move them out of {receipt.parent} (not into a subdirectory of it), then run this command again",
                row["details"].replace("'", ""),
            )

            for command, extra, path in (
                ("setup", ["--managed", "--skill", "sample", "--mode", "copy"], residue[0]),
                ("repair", [], residue[1]),
                ("uninstall", [], residue[1]),
                ("migrate", ["--mode", "copy"], residue[2]),
            ):
                with self.subTest(command=command):
                    result, refused = self._json_main(
                        [command, "--receipt", str(path), "--target", str(target), *extra, "--json"], root=root,
                    )
                    self.assertEqual(1, result, refused)
                    self.assertIn(
                        f"{path.name} is a name Hub commands keep for their own staging and backup files. Nothing on disk was "
                        "changed. Choose another receipt name and run this command again",
                        refused.get("error") or refused["skills"][0]["details"],
                    )
            self.assertEqual(sorted(["sample.json", *(path.name for path in residue)]), sorted(path.name for path in receipt.parent.iterdir()))

            orphan = Path(directory) / "interrupted" / ".azhou" / "hub" / "receipts" / f".sample.json.stage-{'a1' * 16}"
            orphan.parent.mkdir(parents=True)
            orphan.write_bytes(b"")
            interrupted = orphan.parents[3]
            result, report = self._json_main(["doctor", "--skill", "sample", "--target", str(interrupted), "--json"], root=root)
            self.assertEqual("warn", self._receipt_row(report)["status"], report)
            self.assertIn(orphan.name, self._receipt_row(report)["details"])
            result, plan = self._json_main(
                ["setup", "--skill", "sample", "--target", str(interrupted), "--mode", "copy", "--json"], root=root,
            )
            self.assertEqual(0, result, plan)
            self.assertEqual("dry_run", plan["status"])
            self.assertEqual([], [row for row in plan["skills"] if row["status"] == "conflict"])

    def _receipt_scan_setups(self, target: Path, receipts: Path) -> tuple[list[str], list[str]]:
        """The plain and the managed setup previews that both scan the receipts below ``receipts``."""
        return (
            ["setup", "--skill", "sample", "--target", str(target), "--mode", "copy", "--json"],
            [
                "setup", "--managed", "--receipt", str(receipts / "again.json"), "--skill", "sample",
                "--target", str(target), "--mode", "copy", "--json",
            ],
        )

    def _install_listing(self, target: Path) -> list[str]:
        return ["install", "--component", "hub-skills", "--workspace", str(target.parent.parent), "--dry-run"]

    def _assert_setup_scan_refuses(self, root: Path, argv: list[str], *expected: str) -> None:
        result, plan = self._json_main(argv, root=root)
        self.assertEqual(1, result, plan)
        self.assertEqual("fail", plan["status"], plan)
        details = (plan.get("error") or plan["skills"][0]["details"]).replace("'", "")
        for text in expected:
            self.assertIn(text, details)

    def _assert_install_scan_refuses(self, root: Path, target: Path, *expected: str) -> None:
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            result = azhou_hub.main(self._install_listing(target), root=root)
        self.assertEqual(1, result, stdout.getvalue() + stderr.getvalue())
        self.assertIn("Install blocked", stderr.getvalue())
        for text in expected:
            self.assertIn(text, stdout.getvalue().replace("'", ""))

    def _assert_receipt_scan_refuses(self, root: Path, target: Path, receipts: Path, *expected: str) -> None:
        for argv in self._receipt_scan_setups(target, receipts):
            with self.subTest(command=" ".join(argv[:4])):
                self._assert_setup_scan_refuses(root, argv, *expected)
        self._assert_install_scan_refuses(root, target, *expected)

    def test_setup_and_doctor_refuse_receipts_beside_an_entry_that_is_not_a_regular_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, _source, _target = self._fixture_repo(directory)
            target = (Path(directory) / "workspace" / ".agents" / "skills").resolve()
            target.mkdir(parents=True)
            receipts = target / ".azhou" / "hub" / "receipts"
            receipts.mkdir(parents=True)
            spare = Path(directory) / "spare"
            spare.mkdir()
            for name, kind in (
                ("archive", "directory"), ("archive", "symlink"),
                (f".sample.json.stage-{'c3' * 16}", "directory"), (f".sample.json.previous-{'c3' * 16}", "symlink"),
            ):
                with self.subTest(name=name, kind=kind), ExitStack() as stack:
                    entry = receipts / name
                    if kind == "directory":
                        entry.mkdir()
                        stack.callback(entry.rmdir)
                    else:
                        entry.symlink_to(spare, target_is_directory=True)
                        stack.callback(entry.unlink)
                    self._assert_receipt_scan_refuses(
                        root, target, receipts,
                        f"contains an unsupported entry: {entry}. Only regular receipt files may stay here.",
                        f"Move it out of {receipts} (not into a subdirectory of it), then run this command again",
                    )
                    result, report = self._json_main(["doctor", "--skill", "sample", "--target", str(target), "--json"], root=root)
                    self.assertEqual(1, result, report)
                    self.assertIn(f"contains an unsupported entry: {entry}", self._receipt_row(report)["details"].replace("'", ""))
                    self.assertEqual([entry.name], sorted(path.name for path in receipts.iterdir()))
                    self.assertTrue(entry.is_dir() if kind == "directory" else entry.is_symlink())

            receipts.rmdir()
            receipts.write_text("not a directory\n", encoding="utf-8")
            self._assert_receipt_scan_refuses(
                root, target, receipts,
                f"target/.azhou/hub/receipts exists and is not a directory: {receipts}.",
                f"Move {receipts} elsewhere after confirming nothing depends on it, then run this command again",
            )
            result, report = self._json_main(["doctor", "--skill", "sample", "--target", str(target), "--json"], root=root)
            self.assertEqual(1, result, report)
            self.assertEqual("fail", self._receipt_row(report)["status"], report)
            self.assertIn(
                f"target/.azhou/hub/receipts exists and is not a directory: {receipts}",
                self._receipt_row(report)["details"].replace("'", ""),
            )
            self.assertEqual("not a directory\n", receipts.read_text(encoding="utf-8"))

            receipts.unlink()
            receipts.parent.rmdir()
            receipts.parent.write_text("not a directory\n", encoding="utf-8")
            plain, _managed = self._receipt_scan_setups(target, receipts)
            result, plan = self._json_main(plain, root=root)
            self.assertEqual(0, result, plan)
            self.assertEqual("dry_run", plan["status"], plan)
            self.assertEqual([], [row for row in plan["skills"] if row["status"] == "conflict"])
            result, report = self._json_main(["doctor", "--skill", "sample", "--target", str(target), "--json"], root=root)
            self.assertEqual(
                ("pass", "no checkout-managed receipts in .azhou/hub/receipts"),
                (self._receipt_row(report)["status"], self._receipt_row(report)["details"]),
            )

    def test_setup_and_doctor_keep_the_private_copies_of_an_interrupted_receipt_replacement(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, _source, _target = self._fixture_repo(directory)
            target, receipt = self._workspace_target(directory)
            receipts = receipt.parent
            receipts.mkdir(parents=True)
            previous = receipts / f".{receipt.name}.previous-{'a1' * 16}"
            stage = receipts / f".{receipt.name}.stage-{'b2' * 16}"
            before, replacement = b"the receipt as it was before that command\n", b"what that command wrote instead\n"
            previous.write_bytes(before)
            stage.write_bytes(replacement)
            for with_stage in (True, False):
                with self.subTest(with_stage=with_stage):
                    if not with_stage:
                        stage.unlink()
                    private = [previous, stage] if with_stage else [previous]
                    them = "them" if with_stage else "it"
                    restore = "restore the right one" if with_stage else "restore it"
                    expected = [
                        f"the receipt {receipt} is missing while an interrupted Hub command left ",
                        f"Do not move or delete {them}: inspect {them} and {restore} as {receipt} first, then run this command again",
                        *(str(path) for path in private),
                    ]
                    self._assert_receipt_scan_refuses(root, target, receipts, *expected)
                    self.assertFalse((target / "sample").exists() or (target / "sample").is_symlink())
                    result, report = self._json_main(["doctor", "--skill", "sample", "--target", str(target), "--json"], root=root)
                    self.assertEqual(1, result, report)
                    details = self._receipt_row(report)["details"].replace("'", "")
                    self.assertEqual("fail", self._receipt_row(report)["status"])
                    for text in expected:
                        self.assertIn(text, details)
                    self.assertNotIn("move them out", details)
                    self.assertNotIn("move it out", details)
                    self.assertEqual(before, previous.read_bytes())
                    if with_stage:
                        self.assertEqual(replacement, stage.read_bytes())
                    self.assertEqual(
                        sorted(path.name for path in private), sorted(path.name for path in receipts.iterdir())
                    )

    def test_readable_files_that_are_not_receipts_do_not_block_setup_and_are_reported_by_doctor(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, _source, _target = self._fixture_repo(directory)
            target, receipt = self._workspace_target(directory)
            receipts = receipt.parent
            receipts.mkdir(parents=True)
            junk = [receipts / ".DS_Store", receipts / "._sample.json", receipts / "sample.json~"]
            for path in junk:
                path.write_bytes(b"\x00\x00\x00\x01Bud1\x00\x00\x00\x00\x00\x00\x00\x00not json")
            plain, other = self._receipt_scan_setups(target, receipts)
            managed = [
                "setup", "--managed", "--receipt", str(receipt), "--skill", "sample",
                "--target", str(target), "--mode", "copy", "--json",
            ]
            for argv in (plain, other, managed):
                with self.subTest(command=" ".join(argv[:6])):
                    result, plan = self._json_main(argv, root=root)
                    self.assertEqual(0, result, plan)
                    self.assertEqual("dry_run", plan["status"], plan)
                    self.assertEqual([], [row for row in plan["skills"] if row["status"] == "conflict"])
            stdout, stderr = io.StringIO(), io.StringIO()
            with redirect_stdout(stdout), redirect_stderr(stderr):
                result = azhou_hub.main(self._install_listing(target), root=root)
            self.assertEqual(0, result, stdout.getvalue() + stderr.getvalue())
            self.assertEqual("", stderr.getvalue())
            doctor = ["doctor", "--skill", "sample", "--target", str(target), "--json"]
            result, report = self._json_main(doctor, root=root)
            self.assertEqual(0, result, report)
            self.assertTrue(report["valid"])
            row = self._receipt_row(report)
            self.assertEqual("warn", row["status"], report)
            details = row["details"].replace("'", "")
            self.assertIn("0 checkout-managed receipt(s) verified", details)
            for path in junk:
                self.assertIn(str(path), details)
            self.assertIn(" are not receipts and were ignored", details)
            self.assertEqual(sorted(path.name for path in junk), sorted(path.name for path in receipts.iterdir()))

            result, installed = self._json_main([*managed[:-1], "--apply", "--json"], root=root)
            self.assertEqual(0, result, installed)
            self.assertEqual("pass", installed["status"], installed)
            result, report = self._json_main(doctor, root=root)
            self.assertEqual(0, result, report)
            details = self._receipt_row(report)["details"].replace("'", "")
            self.assertEqual("warn", self._receipt_row(report)["status"], report)
            self.assertIn("1 checkout-managed receipt(s) verified", details)
            for path in junk:
                self.assertIn(str(path), details)

    @unittest.skipIf(os.name == "nt" or not hasattr(os, "geteuid") or os.geteuid() == 0, "directory permissions bind only non-root POSIX users")
    def test_doctor_and_setup_report_receipts_below_an_unreadable_directory_instead_of_passing(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, _source, _target = self._fixture_repo(directory)
            target, receipt = self._workspace_target(directory)
            plain, _other = self._receipt_scan_setups(target, receipt.parent)
            managed = [
                "setup", "--managed", "--receipt", str(receipt), "--skill", "sample",
                "--target", str(target), "--mode", "copy", "--json",
            ]
            result, installed = self._json_main([*managed[:-1], "--apply", "--json"], root=root)
            self.assertEqual(0, result, installed)
            (target / ".azhou").chmod(0o000)
            try:
                stdout, stderr = io.StringIO(), io.StringIO()
                with redirect_stdout(stdout), redirect_stderr(stderr):
                    result = azhou_hub.main(["doctor", "--skill", "sample", "--target", str(target), "--json"], root=root)
                self.assertEqual(1, result, stdout.getvalue() + stderr.getvalue())
                self.assertEqual("", stderr.getvalue())
                row = self._receipt_row(json.loads(stdout.getvalue()))
                self.assertEqual("fail", row["status"])
                self.assertIn("Permission denied", row["details"])
                self.assertIn(
                    f"restore read and search access to {receipt.parent} and every directory above it up to the target",
                    row["details"].replace("'", ""),
                )
                self._assert_setup_scan_refuses(root, plain, "cannot be determined", "restore read and search access to")
                result, refused = self._json_main(managed, root=root)
                self.assertEqual((1, "fail"), (result, refused["status"]), refused)
                self._assert_install_scan_refuses(root, target, "cannot be determined")
                self.assertTrue((target / "sample" / "SKILL.md").is_file())
            finally:
                (target / ".azhou").chmod(0o700)

    def test_an_unreadable_managed_copy_is_reported_as_a_conflict_not_a_traceback(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, _source, _target = self._fixture_repo(directory)
            target, receipt = self._workspace_target(directory)
            result, installed = self._json_main(
                ["setup", "--managed", "--receipt", str(receipt), "--skill", "sample", "--target", str(target),
                 "--mode", "copy", "--apply", "--json"], root=root,
            )
            self.assertEqual(0, result, installed)
            read_bytes = Path.read_bytes

            def deny(path, *args, **kwargs):
                if path == target / "sample" / "SKILL.md":
                    raise PermissionError(errno.EACCES, "managed copy is unreadable", str(path))
                return read_bytes(path, *args, **kwargs)

            with mock.patch.object(Path, "read_bytes", deny):
                result, plan = self._json_main(
                    ["setup", "--skill", "sample", "--target", str(target), "--mode", "copy", "--json"], root=root,
                )
                result_doctor, report = self._json_main(["doctor", "--skill", "sample", "--target", str(target), "--json"], root=root)
                stdout, stderr = io.StringIO(), io.StringIO()
                with redirect_stdout(stdout), redirect_stderr(stderr):
                    listed = azhou_hub.main(
                        ["install", "--component", "hub-skills", "--workspace", str(target.parent.parent), "--dry-run"], root=root,
                    )

            self.assertEqual(1, result, plan)
            self.assertEqual(("fail", "conflict"), (plan["status"], plan["skills"][0]["status"]))
            self.assertIn("cannot compare package digest", plan["skills"][0]["details"])
            self.assertEqual(1, result_doctor, report)
            self.assertEqual("fail", self._receipt_row(report)["status"])
            self.assertIn("cannot compare package digest", self._receipt_row(report)["details"])
            self.assertEqual(1, listed, stdout.getvalue() + stderr.getvalue())
            self.assertIn("cannot compare package digest", stdout.getvalue() + stderr.getvalue())
            self.assertNotIn("Traceback", stdout.getvalue() + stderr.getvalue())
            self.assertEqual("sample\n", (target / "sample" / "SKILL.md").read_text(encoding="utf-8"))

    def test_managed_setup_keeps_both_the_destination_guidance_and_the_receipt_state(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, _target, _receipt = self._managed_fixture(directory, mode="copy")
            target, receipt = _target.resolve(), _receipt.resolve()
            shutil.rmtree(target / "sample")
            (target / "sample").mkdir()
            (target / "sample" / "SKILL.md").write_text("edited by the user\n", encoding="utf-8")

            result, plan = self._json_main(
                ["setup", "--managed", "--receipt", str(receipt), "--skill", "sample", "--target", str(target), "--mode", "copy", "--json"],
                root=root,
            )

            self.assertEqual(1, result, plan)
            self.assertEqual(("fail", "conflict"), (plan["status"], plan["skills"][0]["status"]))
            details = plan["skills"][0]["details"]
            guidance = "To install here, check it for local edits and move it out of the target, then run this command again"
            self.assertIn(guidance, details)
            self.assertIn("managed artifact identity differs from receipt", details)
            self.assertLess(details.index(guidance), details.index("managed artifact identity differs from receipt"))

    def test_doctor_reads_a_receipt_stored_under_the_reserved_migration_name(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, _target, receipt = self._managed_fixture(directory, mode="copy")
            target, receipt = _target.resolve(), receipt.resolve()
            reserved = receipt.with_name(azhou_runtime_state.MIGRATION_RECEIPT)
            receipt.rename(reserved)

            result, report = self._json_main(["doctor", "--skill", "sample", "--target", str(target), "--json"], root=root)
            self.assertEqual(0, result, report)
            self.assertEqual("pass", self._receipt_row(report)["status"])
            self.assertIn("1 checkout-managed receipt(s) verified", self._receipt_row(report)["details"])

            shutil.rmtree(target / "sample")
            result, report = self._json_main(["doctor", "--skill", "sample", "--target", str(target), "--json"], root=root)
            self.assertEqual(1, result, report)
            self.assertEqual("fail", self._receipt_row(report)["status"])
            self.assertIn(f"{reserved.name}: a managed receipt at", self._receipt_row(report)["details"])

            reserved.write_text(json.dumps({"schemaVersion": "migration-metadata"}), encoding="utf-8")
            result, report = self._json_main(["doctor", "--skill", "sample", "--target", str(target), "--json"], root=root)
            self.assertEqual("pass", self._receipt_row(report)["status"], report)
            self.assertIn("0 checkout-managed receipt(s) verified", self._receipt_row(report)["details"])

    @unittest.skipUnless(azhou_runtime_state.DIR_FD_SUPPORTED, "directory descriptors are unavailable")
    def test_migrate_receipts_reports_a_failed_migration_as_a_json_failure(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, target, current_receipt = self._managed_fixture(directory, mode="copy")
            target = target.resolve()
            legacy_receipt = target / ".azhou-ai-hub" / "receipts" / "sample.json"
            legacy_receipt.parent.mkdir(parents=True)
            shutil.copy2(current_receipt, legacy_receipt)
            shutil.rmtree(target / ".azhou")
            result, planned = self._json_main(["migrate-receipts", "--target", str(target), "--json"], root=root)
            self.assertEqual(0, result, planned)
            self.assertEqual("planned", planned["status"])

            with mock.patch.object(os, "link", side_effect=PermissionError(errno.EPERM, "hard links refused")):
                result, failed = self._json_main(
                    ["migrate-receipts", "--target", str(target), "--apply", "--plan-id", planned["planId"], "--json"], root=root,
                )

            self.assertEqual(1, result, failed)
            self.assertEqual(("fail", False), (failed["status"], failed["applied"]))
            self.assertIn("cannot publish the migration receipt", failed["error"])
            self.assertTrue(legacy_receipt.is_file())
            self.assertFalse((target / ".azhou" / "hub" / "receipts").exists())
            self.assertEqual([], [path.name for path in (target / ".azhou").rglob("*") if path.name.startswith((".hub-migration-", ".migration-receipt"))])


if __name__ == "__main__":
    unittest.main()
