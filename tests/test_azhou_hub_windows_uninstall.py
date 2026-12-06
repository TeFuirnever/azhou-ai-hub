from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from scripts import azhou_hub


SKILL = "super-azhou-info"


@unittest.skipUnless(os.name == "nt", "requires native Windows uninstall semantics")
class WindowsUninstallTest(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.target = Path(temp.name).resolve() / "skills"
        self.installed = self.target / SKILL
        self.hub = self.target / ".azhou" / "hub"
        self.receipt = self.hub / "receipts" / f"{SKILL}.json"
        self.records = self.hub / "uninstalled"
        setup = ("setup", "--managed", "--mode", "copy", "--skill", SKILL)
        plan = self.cli_json(*setup, expected_status="dry_run")
        self.cli_json(*setup, "--apply", "--plan-id", plan["planId"], expected_status="pass")
        self.original_receipt = self.receipt.read_bytes()
        self.uninstall = ("uninstall", "--receipt", self.receipt, "--apply")

    def cli(self, *args: object) -> tuple[int, str]:
        output = io.StringIO()
        with redirect_stdout(output):
            code = azhou_hub.main([*map(str, args), "--target", str(self.target)])
        return code, output.getvalue()

    def cli_json(self, *args: object, expected_status: str, expected_exit: int = 0) -> dict:
        code, output = self.cli(*args, "--json")
        self.assertEqual(expected_exit, code, output)
        payload = json.loads(output)
        self.assertEqual(expected_status, payload["status"], payload)
        return payload

    def assert_removed_with_original_receipt(self) -> None:
        self.assertFalse(self.installed.exists())
        self.assertEqual(self.original_receipt, self.receipt.read_bytes())

    def assert_rename_denied(self, directory: Path) -> None:
        destination = directory.with_name(directory.name + "-moved")
        self.assertTrue(directory.is_dir())
        self.assertFalse(destination.exists())
        with self.assertRaises(OSError) as denied:
            directory.rename(destination)
        self.assertIn(denied.exception.winerror, (5, 32, 33))
        self.assertTrue(directory.is_dir())
        self.assertFalse(destination.exists())

    def assert_recorded_under_original_path(self) -> None:
        self.assert_removed_with_original_receipt()
        record, = self.records.iterdir()
        self.assertTrue(record.samefile(self.receipt))

    def test_uninstall_pins_the_record_directory_before_linking(self) -> None:
        link = os.link

        def check_pinned_directory(source, destination, **options):
            self.assertEqual(self.records, Path(destination).parent)
            self.assert_rename_denied(self.records)
            return link(source, destination, **options)

        with mock.patch.object(os, "link", side_effect=check_pinned_directory) as publish:
            self.cli_json(*self.uninstall, expected_status="pass")
        publish.assert_called_once()
        self.assert_recorded_under_original_path()

    def test_uninstall_preserves_a_foreign_record_and_reports_its_identity(self) -> None:
        link = os.link
        foreign = b"independent fixture entry\n"

        def publish_with_collision(source, destination, **options):
            with Path(destination).open("xb") as entry:
                entry.write(foreign)
            return link(source, destination, **options)

        with mock.patch.object(os, "link", side_effect=publish_with_collision) as publish:
            result = self.cli_json(*self.uninstall, expected_status="partial", expected_exit=1)
        publish.assert_called_once()
        recovery = result["recovery"]
        record, = self.records.iterdir()
        self.assertEqual(record.name, recovery["record_name"])
        self.assertEqual("present", recovery["record_state"])
        self.assertEqual(record.stat().st_ino, recovery["record_identity"]["inode"])
        self.assertEqual(self.receipt.stat().st_ino, recovery["receipt_identity"]["inode"])
        self.assertNotEqual(recovery["receipt_identity"], recovery["record_identity"])
        self.assertEqual(foreign, record.read_bytes())
        self.assert_removed_with_original_receipt()

    def test_uninstall_retains_directory_identity_when_path_observation_is_unavailable(self) -> None:
        identity = azhou_hub._path_identity
        pinned = None

        def fail_publication(source, destination, **options):
            nonlocal pinned
            pinned = self.records.stat()
            raise PermissionError("fixture publication denied")

        def observe(path):
            if pinned is not None and path == self.records:
                return None
            return identity(path)

        with (
            mock.patch.object(os, "link", side_effect=fail_publication) as publish,
            mock.patch.object(azhou_hub, "_path_identity", side_effect=observe),
        ):
            result = self.cli_json(*self.uninstall, expected_status="partial", expected_exit=1)
        publish.assert_called_once()
        recovery = result["recovery"]
        self.assertIsNone(recovery["observed_directory"])
        self.assertEqual(pinned.st_ino, recovery["directory_identity"]["inode"])
        self.assertEqual(pinned.st_dev, recovery["directory_identity"]["device"])
        self.assertEqual("unknown", recovery["record_state"])
        self.assertIsNone(recovery["record_identity"])
        self.assertEqual([], list(self.records.iterdir()))
        self.assert_removed_with_original_receipt()

    def test_uninstall_reports_the_snapshot_if_directory_moves_after_held_verification(self) -> None:
        verify = azhou_hub._verify_uninstall_record
        moved = self.records.with_name("records-after-verification")
        checks = 0

        def verify_at_checkpoint(*args, **kwargs):
            nonlocal checks
            checks += 1
            if checks == 1:
                self.assert_rename_denied(self.records)
            if checks == 2:
                self.records.rename(moved)
            return verify(*args, **kwargs)

        with mock.patch.object(azhou_hub, "_verify_uninstall_record", side_effect=verify_at_checkpoint):
            result = self.cli_json(*self.uninstall, expected_status="partial", expected_exit=1)
        self.assertEqual(2, checks)
        recovery = result["recovery"]
        self.assertEqual(str(self.records), recovery["observed_directory"])
        self.assertEqual(moved.stat().st_ino, recovery["directory_identity"]["inode"])
        self.assertEqual("present", recovery["record_state"])
        self.assertIn("may have changed", recovery["next_action"])
        self.assertTrue((moved / recovery["record_name"]).samefile(self.receipt))
        self.assertFalse(self.records.exists())
        self.assert_removed_with_original_receipt()

    def test_uninstall_partial_shows_manual_review_and_identity_in_text(self) -> None:
        with mock.patch.object(os, "link", side_effect=PermissionError("fixture denied\x1b[31m")) as publish:
            code, output = self.cli(*self.uninstall)
        publish.assert_called_once()
        self.assertEqual(1, code, output)
        self.assertEqual("partial", output.splitlines()[0])
        self.assertIn(json.dumps(str(self.records), ensure_ascii=False), output)
        self.assertIn("Directory identity:", output)
        self.assertIn(f"'inode': {self.records.stat().st_ino}", output)
        self.assertIn("state: missing", output)
        self.assertNotIn("\x1b", output)
        self.assertIn("Do not automatically delete or retry", output)
        self.assertEqual([], list(self.records.iterdir()))
        self.assert_removed_with_original_receipt()

    def test_uninstall_pins_the_hub_directory_before_creating_the_record_directory(self) -> None:
        ensure = azhou_hub.azhou_runtime_state.ensure_private_directory
        checked = []

        def check_pinned_hub(path, **options):
            if path == self.records:
                self.assertFalse(self.records.exists())
                self.assert_rename_denied(self.hub)
                checked.append(path)
            return ensure(path, **options)

        with mock.patch.object(azhou_hub.azhou_runtime_state, "ensure_private_directory", side_effect=check_pinned_hub):
            self.cli_json(*self.uninstall, expected_status="pass")
        self.assertEqual([self.records], checked)
        self.assert_recorded_under_original_path()
        moved = self.hub.with_name("hub-after-uninstall")
        self.hub.rename(moved)
        moved.rename(self.hub)
