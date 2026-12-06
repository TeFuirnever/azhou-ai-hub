from contextlib import ExitStack, redirect_stderr, redirect_stdout
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import traceback
import unittest
from unittest import mock

from test_session_insights_reflection import CLI, evidence, reflection


def load_module(path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@unittest.skipUnless(os.name == "nt", "requires native Windows NTFS publication")
class WindowsReflectionPublicationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.backend = load_module(CLI.with_name("reflection_windows_publish.py"))
        cls.script = load_module(CLI)

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.scratch = Path(temp.name).resolve()
        self.parent = self.scratch / "private"
        self.destination = self.parent / "发布 run"
        self.source = self.scratch / "selected.json"
        self.result = self.scratch / "result.json"
        selected = evidence()
        self.source.write_text(json.dumps(selected, ensure_ascii=False), encoding="utf-8")
        self.result.write_text(json.dumps(reflection(selected), ensure_ascii=False), encoding="utf-8")
        self.provision(self.parent)

    def provision(self, parent, *, allow_other=False):
        command = """
$ErrorActionPreference = 'Stop'
$sid = [System.Security.Principal.WindowsIdentity]::GetCurrent().User.Value
$acl = New-Object System.Security.AccessControl.DirectorySecurity
$acl.SetSecurityDescriptorSddlForm("O:${sid}D:P(A;;FA;;;${sid})" + $env:REFLECTION_FIXTURE_EXTRA_ACE)
[System.IO.Directory]::CreateDirectory($env:REFLECTION_FIXTURE_PARENT, $acl) | Out-Null
"""
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", command],
            env=dict(os.environ, REFLECTION_FIXTURE_PARENT=str(parent),
                     REFLECTION_FIXTURE_EXTRA_ACE="(A;;FR;;;WD)" if allow_other else ""),
            capture_output=True, timeout=30,
        )
        self.assertEqual(0, result.returncode, result.stderr)

    def arguments(self, destination):
        return ["render", "--evidence", str(self.source), "--input", str(self.result), "--out-dir", str(destination)]

    def render(self, destination):
        result = subprocess.run(
            [sys.executable, str(CLI), *self.arguments(destination)],
            capture_output=True, text=True, encoding="utf-8", timeout=30,
        )
        return result.returncode, result.stdout, result.stderr

    def render_with_fixture(self):
        out, err = io.StringIO(), io.StringIO()
        with (
            mock.patch.dict(sys.modules, {"reflection_windows_publish": self.backend}),
            mock.patch.object(sys, "argv", [str(CLI), *self.arguments(self.destination)]),
            redirect_stdout(out),
            redirect_stderr(err),
        ):
            code = self.script.main()
        return code, out.getvalue(), err.getvalue()

    def assert_hold(self, outcome, reason=None):
        code, stdout, stderr = outcome
        self.assertEqual(1, code, stdout + stderr)
        receipt = json.loads(stdout)
        self.assertEqual("fail", receipt["status"])
        self.assertEqual({}, receipt["artifacts"])
        self.assertNotIn("交付前确认", stdout + stderr)
        self.assertNotIn(str(self.scratch), stdout + stderr)
        if reason:
            self.assertIn(reason, receipt["holds"])

    def test_cli_publishes_complete_private_artifact_set_and_receipt(self):
        code, stdout, stderr = self.render(self.destination)
        if code:
            selected = evidence()
            try:
                self.backend.publish(str(self.destination), self.script.render_files(selected, reflection(selected)))
            except self.backend.PublicationError as error:
                cause = error.__context__
                backtrace = [] if cause is None else [(frame.name, frame.lineno) for frame in traceback.extract_tb(cause.__traceback__)]
                self.fail(f"Windows probe native error {getattr(cause, 'winerror', None)}, {backtrace}: {error}")
        self.assertEqual(0, code, stdout + stderr)
        report = (self.destination / "report.md").read_text(encoding="utf-8")
        self.assertIn("样例可能有助于交接", report)
        receipt = json.loads((self.destination / "receipt.json").read_text(encoding="utf-8"))
        self.assertEqual("pass", receipt["verification"]["structural_validation"])
        self.assertEqual("not_reviewed", receipt["verification"]["semantic_review"])
        self.assertEqual(self.backend.ARTIFACTS - {"receipt.json"}, set(receipt["artifacts"]))
        self.assertEqual(
            {name: hashlib.sha256((self.destination / name).read_bytes()).hexdigest()
             for name in receipt["artifacts"]},
            receipt["artifacts"],
        )
        self.assertEqual(self.backend.ARTIFACTS, {path.name for path in self.destination.iterdir()})
        self.assertEqual([self.destination], list(self.parent.iterdir()))
        api = self.backend.NativeFiles()
        with ExitStack() as stack:
            published = self.backend.pin_parent(api, self.destination, stack)
            for name in self.backend.ARTIFACTS:
                handle = api.relative(published, name, self.backend.READ_CONTROL | self.backend.SYNCHRONIZE, directory=False)
                stack.callback(api.close, handle)
                self.assertTrue(api.is_private(handle), name)

    def test_cli_refuses_a_parent_with_another_acl_principal(self):
        shared = self.scratch / "shared"
        self.provision(shared, allow_other=True)
        self.assert_hold(self.render(shared / "run"), "Windows output requires an owner-only protected ACL")
        self.assertEqual([], list(shared.iterdir()))

    def test_cli_refuses_a_reparse_point_in_the_parent_chain(self):
        descendant = self.parent / "child"
        self.provision(descendant)
        alias = self.scratch / "alias"
        alias.symlink_to(self.parent, target_is_directory=True)
        self.assert_hold(self.render(alias / "child" / "run"))
        self.assertEqual([], list(descendant.iterdir()))

    def test_cli_refuses_a_preexisting_destination_and_removes_its_stage(self):
        self.destination.mkdir()
        marker = self.destination / "owned-by-someone-else.txt"
        marker.write_bytes(b"foreign")
        self.assert_hold(self.render(self.destination))
        self.assertEqual(b"foreign", marker.read_bytes())
        self.assertEqual([self.destination], list(self.parent.iterdir()))
        self.assertEqual([marker], list(self.destination.iterdir()))

    def test_cli_pins_parent_through_native_rename(self):
        original = self.backend.NativeFiles.rename
        moved = self.scratch / "moved"

        def assert_pinned(api, *args):
            command = """import os, sys
try:
    os.rename(*sys.argv[1:])
except OSError as error:
    print(error.winerror)
"""
            attempt = subprocess.run(
                [sys.executable, "-c", command, str(self.parent), str(moved)],
                capture_output=True, timeout=15,
            )
            self.assertEqual(0, attempt.returncode, attempt.stderr)
            self.assertIn(attempt.stdout.strip(), (b"5", b"32", b"33"))
            self.assertFalse(moved.exists())
            return original(api, *args)

        with mock.patch.object(self.backend.NativeFiles, "rename", autospec=True, side_effect=assert_pinned) as rename:
            code, stdout, stderr = self.render_with_fixture()
        self.assertEqual(0, code, stdout + stderr)
        rename.assert_called_once()
        self.parent.rename(moved)
        self.assertTrue((moved / self.destination.name / "receipt.json").is_file())

    def test_cli_write_failure_cleans_owned_artifacts_and_stage(self):
        original = self.backend.NativeFiles.write_and_check
        writes = 0

        def fail_after_write(api, handle, data):
            nonlocal writes
            original(api, handle, data)
            writes += 1
            if writes == 2:
                raise OSError("synthetic write failure")

        with mock.patch.object(self.backend.NativeFiles, "write_and_check", autospec=True, side_effect=fail_after_write):
            self.assert_hold(self.render_with_fixture(), "Windows filesystem refused secure publication")
        self.assertEqual(2, writes)
        self.assertEqual([], list(self.parent.iterdir()))

    def test_cli_failed_cleanup_preserves_a_foreign_entry_under_the_private_stage(self):
        original = self.backend.NativeFiles.write_and_check

        def fail_with_foreign_entry(api, handle, data):
            original(api, handle, data)
            stage, = self.parent.iterdir()
            (stage / "unowned.txt").write_bytes(b"foreign fixture")
            raise OSError("synthetic write failure")

        with mock.patch.object(self.backend.NativeFiles, "write_and_check", autospec=True, side_effect=fail_with_foreign_entry):
            self.assert_hold(self.render_with_fixture(), "Windows publication failed; private staging cleanup could not be confirmed")
        self.assertFalse(self.destination.exists())
        stage, = self.parent.iterdir()
        self.assertTrue(stage.name.startswith(".reflection-"))
        entry, = stage.iterdir()
        self.assertEqual("unowned.txt", entry.name)
        self.assertEqual(b"foreign fixture", entry.read_bytes())
        with ExitStack() as stack:
            api = self.backend.NativeFiles()
            self.assertTrue(api.is_private(self.backend.pin_parent(api, stage, stack)))

    def test_cli_refuses_native_api_unavailability(self):
        with mock.patch.object(self.backend, "NativeFiles", side_effect=AttributeError("synthetic unavailable native API")):
            self.assert_hold(self.render_with_fixture(), "secure Windows publication unavailable")
        self.assertEqual([], list(self.parent.iterdir()))
