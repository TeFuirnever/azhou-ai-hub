from __future__ import annotations

import errno
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

from scripts import azhou_runtime_state


DIR_FDS = (
    os.open in os.supports_dir_fd and os.mkdir in os.supports_dir_fd
    and hasattr(os, "O_DIRECTORY") and hasattr(os, "O_NOFOLLOW")
)
ROOT = Path(__file__).parents[1]


def publishes(destination: str | Path, target: Path) -> bool:
    """True when a publication names ``target``, by its path or by its name below the descriptor of its parent."""
    return Path(destination) == target or destination == target.name


FIRST_CREATE_RACER = r"""
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, sys.argv[1])
from scripts import azhou_runtime_state

root, gate, index = sys.argv[2], Path(sys.argv[3]), sys.argv[4]
publish = azhou_runtime_state._publish_exclusive_rename


def publish_together(source, destination, **kwargs):
    (gate / f"ready-{index}").write_text("ready\n", encoding="utf-8")
    deadline = time.monotonic() + 30
    while not (gate / "go").exists():
        if time.monotonic() > deadline:
            raise SystemExit(4)
        time.sleep(0.001)
    return publish(source, destination, **kwargs)


azhou_runtime_state._publish_exclusive_rename = publish_together
try:
    azhou_runtime_state.ensure_private_directory(os.path.join(root, ".azhou", "hub"), root=root)
except azhou_runtime_state.StateError as error:
    print(error, file=sys.stderr)
    raise SystemExit(3)
"""


class AzhouRuntimeStateTest(unittest.TestCase):
    def test_namespace_resolution_and_private_creation(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            state = azhou_runtime_state.state_path(root, "super-llm-wiki")

            self.assertEqual(root.resolve() / ".azhou" / "super-llm-wiki", state)
            azhou_runtime_state.ensure_private_directory(state, root=root)

            self.assertTrue(state.is_dir())
            if os.name != "nt":
                self.assertEqual(0o700, state.stat().st_mode & 0o777)
            self.assertFalse((root / ".gitignore").exists())

    def test_namespace_resolution_rejects_traversal_and_symlinks(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            outside = root / "outside"
            outside.mkdir()
            (root / ".azhou").symlink_to(outside, target_is_directory=True)

            with self.assertRaises(azhou_runtime_state.StateError):
                azhou_runtime_state.state_path(root, "../escape")
            with self.assertRaises(azhou_runtime_state.StateError):
                azhou_runtime_state.state_path(root, "repo-pedant", "../escape")
            with self.assertRaises(azhou_runtime_state.StateError):
                azhou_runtime_state.state_path(root, "repo-pedant")

    def test_chained_migration_skips_the_prior_receipt_as_content(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            legacy = root / ".repo-pedant"
            legacy.mkdir()
            (legacy / "execution.json").write_text('{"status":"pass"}\n', encoding="utf-8")

            first = azhou_runtime_state.plan_directory_migration(
                root,
                namespace="repo-pedant",
                source=".repo-pedant",
                allowed_sources=(".repo-pedant",),
            )
            azhou_runtime_state.apply_directory_migration(first)
            prior_receipt = (root / ".azhou" / "repo-pedant" / azhou_runtime_state.MIGRATION_RECEIPT).read_bytes()

            second = azhou_runtime_state.plan_directory_migration(
                root,
                namespace="super-repo-pedant",
                source=".azhou/repo-pedant",
                allowed_sources=(".repo-pedant", ".azhou/repo-pedant"),
            )
            self.assertEqual("planned", second["status"])
            self.assertNotIn(
                azhou_runtime_state.MIGRATION_RECEIPT,
                {row["path"] for row in second["contents"]},
            )
            applied = azhou_runtime_state.apply_directory_migration(second)
            self.assertEqual("verified", azhou_runtime_state.verify_directory_migration(applied)["status"])

            target = root / ".azhou" / "super-repo-pedant"
            self.assertEqual((legacy / "execution.json").read_bytes(), (target / "execution.json").read_bytes())
            receipt = json.loads((target / azhou_runtime_state.MIGRATION_RECEIPT).read_text(encoding="utf-8"))
            self.assertEqual(second["planId"], receipt["planId"])
            self.assertEqual(prior_receipt, (root / ".azhou" / "repo-pedant" / azhou_runtime_state.MIGRATION_RECEIPT).read_bytes())

    def test_migration_is_stable_atomic_idempotent_and_preserves_source(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / ".repo-pedant"
            source.mkdir()
            (source / "execution.json").write_text('{"status":"pass"}\n', encoding="utf-8")

            first = azhou_runtime_state.plan_directory_migration(
                root,
                namespace="super-repo-pedant",
                source=".repo-pedant",
                allowed_sources=(".repo-pedant",),
            )
            second = azhou_runtime_state.plan_directory_migration(
                root,
                namespace="super-repo-pedant",
                source=".repo-pedant",
                allowed_sources=(".repo-pedant",),
            )

            self.assertEqual(first, second)
            self.assertEqual("planned", first["status"])
            self.assertTrue(first["sourcePreserved"])
            self.assertFalse((root / ".azhou").exists())

            applied = azhou_runtime_state.apply_directory_migration(first)
            target = root / ".azhou" / "super-repo-pedant"
            self.assertEqual("migrated", applied["status"])
            self.assertTrue((source / "execution.json").is_file())
            self.assertEqual((source / "execution.json").read_bytes(), (target / "execution.json").read_bytes())
            receipt = json.loads((target / ".migration-receipt.json").read_text(encoding="utf-8"))
            self.assertEqual(first["planId"], receipt["planId"])
            self.assertTrue(receipt["sourcePreserved"])
            self.assertEqual("verified", azhou_runtime_state.verify_directory_migration(applied)["status"])

            repeated = azhou_runtime_state.plan_directory_migration(
                root,
                namespace="super-repo-pedant",
                source=".repo-pedant",
                allowed_sources=(".repo-pedant",),
            )
            self.assertEqual("already-current", repeated["status"])
            self.assertEqual("already-current", azhou_runtime_state.apply_directory_migration(repeated)["status"])

    @unittest.skipUnless(DIR_FDS, "directory descriptors are unavailable")
    def test_migration_receipt_stage_symlink_swap_does_not_chmod_an_unrelated_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            receipt = root / ".migration-receipt.json"
            victim = root / "unrelated"
            victim.write_text("keep\n", encoding="utf-8")
            victim.chmod(0o644)
            parent = os.open(root, azhou_runtime_state._DIRECTORY_FLAGS)
            self.addCleanup(os.close, parent)
            fsync = os.fsync

            def swap_after_fsync(descriptor: int) -> None:
                fsync(descriptor)
                stage = next(path for path in root.iterdir() if path not in (victim, receipt))
                stage.rename(root / "original-stage")
                stage.symlink_to(victim)

            with mock.patch.object(os, "fsync", side_effect=swap_after_fsync):
                with self.assertRaises(azhou_runtime_state.StateError):
                    azhou_runtime_state._write_receipt(receipt, {"test": True}, directory_fd=parent)
            self.assertEqual(0o644, stat.S_IMODE(victim.stat().st_mode))
            self.assertEqual("keep\n", victim.read_text(encoding="utf-8"))
            self.assertFalse(receipt.exists() or receipt.is_symlink())

    @unittest.skipUnless(DIR_FDS, "directory descriptors are unavailable")
    def test_migration_receipt_does_not_overwrite_an_entry_created_during_publication(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            receipt = root / ".migration-receipt.json"
            parent = os.open(root, azhou_runtime_state._DIRECTORY_FLAGS)
            self.addCleanup(os.close, parent)
            fsync = os.fsync

            def occupy_after_fsync(descriptor: int) -> None:
                fsync(descriptor)
                receipt.write_text("other process\n", encoding="utf-8")

            with mock.patch.object(os, "fsync", side_effect=occupy_after_fsync):
                with self.assertRaises(azhou_runtime_state.StateError):
                    azhou_runtime_state._write_receipt(receipt, {"test": True}, directory_fd=parent)
            self.assertEqual("other process\n", receipt.read_text(encoding="utf-8"))
            self.assertEqual([receipt.name], [path.name for path in root.iterdir()])

    def test_migration_preserves_the_staging_directory_when_another_receipt_appears(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / ".repo-pedant"
            source.mkdir()
            (source / "inventory.json").write_text("original\n", encoding="utf-8")
            plan = azhou_runtime_state.plan_directory_migration(
                root, namespace="super-repo-pedant", source=".repo-pedant", allowed_sources=(".repo-pedant",),
            )
            fsync = os.fsync
            contested = []

            def occupy_after_fsync(descriptor: int) -> None:
                fsync(descriptor)
                stage = next((root / ".azhou").glob(".super-repo-pedant-migration-*"))
                receipt = stage / azhou_runtime_state.MIGRATION_RECEIPT
                receipt.write_text("other process\n", encoding="utf-8")
                contested.append(receipt)

            with mock.patch.object(os, "fsync", side_effect=occupy_after_fsync):
                with self.assertRaises(azhou_runtime_state.StateError):
                    azhou_runtime_state.apply_directory_migration(plan)
            self.assertEqual("other process\n", contested[0].read_text(encoding="utf-8"))
            self.assertEqual("original\n", (contested[0].parent / "inventory.json").read_text(encoding="utf-8"))
            self.assertFalse(Path(plan["target"]).exists())
            self.assertTrue(source.is_dir())

    @unittest.skipUnless(DIR_FDS, "directory descriptors are unavailable")
    def test_migration_refuses_to_publish_when_the_receipt_name_was_swapped_after_publication(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            source = root / ".repo-pedant"
            source.mkdir()
            (source / "inventory.json").write_text("source\n", encoding="utf-8")
            victim = root / "victim.json"
            victim.write_text("victim\n", encoding="utf-8")
            victim_identity = (victim.stat().st_dev, victim.stat().st_ino)
            plan = azhou_runtime_state.plan_directory_migration(
                root, namespace="repo-pedant", source=".repo-pedant", allowed_sources=(".repo-pedant",),
            )
            target = Path(plan["target"])
            real_write = azhou_runtime_state._write_receipt
            swapped: list[Path] = []

            def write_then_swap(path, payload, **kwargs):
                identity = real_write(path, payload, **kwargs)
                stage = path.parent
                path.rename(root / "real-receipt.json")
                os.link(victim, path)
                swapped.append(path)
                return identity

            real_publish = azhou_runtime_state._publish_exclusive_rename

            def fail_publish(source_path: str | Path, target_path: str | Path, **kwargs) -> None:
                if publishes(target_path, target):
                    raise OSError(errno.EIO, "simulated publication failure")
                real_publish(source_path, target_path, **kwargs)

            with mock.patch.object(azhou_runtime_state, "_write_receipt", side_effect=write_then_swap), \
                    mock.patch.object(azhou_runtime_state, "_publish_exclusive_rename", side_effect=fail_publish):
                with self.assertRaisesRegex(
                    azhou_runtime_state.MigrationRace,
                    "replaced after it was published",
                ):
                    azhou_runtime_state.apply_directory_migration(plan)

            self.assertFalse(target.exists() or target.is_symlink())
            stage = next((root / ".azhou").glob(".repo-pedant-migration-*"))
            held = (stage / azhou_runtime_state.MIGRATION_RECEIPT).stat()
            self.assertEqual(victim_identity, (held.st_dev, held.st_ino))
            self.assertEqual("victim\n", (stage / azhou_runtime_state.MIGRATION_RECEIPT).read_text(encoding="utf-8"))
            self.assertEqual("victim\n", victim.read_text(encoding="utf-8"))
            preserved = json.loads((root / "real-receipt.json").read_text(encoding="utf-8"))
            self.assertEqual(plan["planId"], preserved["planId"])

    def test_migration_receipt_swap_reports_the_publication_failure_without_descriptor_support(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            source = root / ".repo-pedant"
            source.mkdir()
            (source / "inventory.json").write_text("source\n", encoding="utf-8")
            victim = root / "victim.json"
            victim.write_text("victim\n", encoding="utf-8")
            victim_identity = (victim.stat().st_dev, victim.stat().st_ino)
            plan = azhou_runtime_state.plan_directory_migration(
                root, namespace="repo-pedant", source=".repo-pedant", allowed_sources=(".repo-pedant",),
            )
            target = Path(plan["target"])
            real_write = azhou_runtime_state._write_receipt

            def write_then_swap(path, payload, **kwargs):
                identity = real_write(path, payload, **kwargs)
                path.rename(root / "real-receipt.json")
                os.link(victim, path)
                return identity

            real_publish = azhou_runtime_state._publish_exclusive_rename

            def fail_publish(source_path: str | Path, target_path: str | Path, **kwargs) -> None:
                if publishes(target_path, target):
                    raise OSError(errno.EIO, "simulated publication failure")
                real_publish(source_path, target_path, **kwargs)

            with mock.patch.object(azhou_runtime_state, "DIR_FD_SUPPORTED", False), \
                    mock.patch.object(azhou_runtime_state, "_write_receipt", side_effect=write_then_swap), \
                    mock.patch.object(azhou_runtime_state, "_publish_exclusive_rename", side_effect=fail_publish):
                with self.assertRaisesRegex(
                    OSError,
                    "simulated publication failure",
                ) as refused:
                    azhou_runtime_state.apply_directory_migration(plan)

            self.assertNotIsInstance(refused.exception, azhou_runtime_state.MigrationRace)
            self.assertFalse(target.exists() or target.is_symlink())
            stage = next((root / ".azhou").glob(".repo-pedant-migration-*"))
            held = (stage / azhou_runtime_state.MIGRATION_RECEIPT).stat()
            self.assertEqual(victim_identity, (held.st_dev, held.st_ino))
            self.assertEqual("source\n", (stage / "inventory.json").read_text(encoding="utf-8"))
            preserved = json.loads((root / "real-receipt.json").read_text(encoding="utf-8"))
            self.assertEqual(plan["planId"], preserved["planId"])
            self.assertTrue(source.is_dir())

    @unittest.skipIf(os.name == "nt", "emulates the Windows sharing rule on POSIX hosts")
    def test_receipt_write_without_descriptors_withdraws_the_staging_name_only_after_closing_its_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            receipt = root / azhou_runtime_state.MIGRATION_RECEIPT
            real_open, real_unlink = os.open, os.unlink
            created: list[int] = []
            refused: list[str] = []

            def open_and_record(path, flags, *args, **kwargs):
                descriptor = real_open(path, flags, *args, **kwargs)
                if flags & os.O_CREAT and os.fsdecode(path).endswith(".tmp"):
                    created.append(descriptor)
                return descriptor

            def refuse_while_open(path, *args, **kwargs):
                if created:
                    try:
                        os.fstat(created[-1])
                    except OSError:
                        pass
                    else:
                        refused.append(os.fsdecode(path))
                        raise OSError(
                            errno.EACCES, "The process cannot access the file because it is being used by another process",
                            os.fsdecode(path), 32,
                        )
                return real_unlink(path, *args, **kwargs)

            with mock.patch.object(azhou_runtime_state.os, "open", side_effect=open_and_record), \
                    mock.patch.object(azhou_runtime_state.os, "unlink", side_effect=refuse_while_open):
                descriptor, identity = azhou_runtime_state._write_receipt(receipt, {"test": True})

            self.assertEqual([], refused)
            self.assertIsNone(descriptor)
            self.assertEqual(1, len(created))
            with self.assertRaises(OSError):
                os.fstat(created[0])
            held = receipt.lstat()
            self.assertEqual((held.st_dev, held.st_ino), identity)
            self.assertEqual({"test": True}, json.loads(receipt.read_text(encoding="utf-8")))
            self.assertEqual([receipt.name], [path.name for path in root.iterdir()])

    @unittest.skipUnless(os.name == "nt", "Windows itself refuses to unlink a file that is still open")
    def test_receipt_write_without_descriptors_publishes_on_windows(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            receipt = Path(directory) / azhou_runtime_state.MIGRATION_RECEIPT

            descriptor, identity = azhou_runtime_state._write_receipt(receipt, {"test": True})

            self.assertIsNone(descriptor)
            held = receipt.lstat()
            self.assertEqual((held.st_dev, held.st_ino), identity)
            self.assertEqual({"test": True}, json.loads(receipt.read_text(encoding="utf-8")))
            self.assertEqual([receipt.name], [path.name for path in receipt.parent.iterdir()])

    @unittest.skipUnless(DIR_FDS, "directory descriptors are unavailable")
    def test_migration_keeps_the_receipt_descriptor_open_until_publication_and_cleanup_finish(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            source = root / ".repo-pedant"
            source.mkdir()
            (source / "inventory.json").write_text("source\n", encoding="utf-8")
            plan = azhou_runtime_state.plan_directory_migration(
                root, namespace="repo-pedant", source=".repo-pedant", allowed_sources=(".repo-pedant",),
            )
            target = Path(plan["target"])
            real_write = azhou_runtime_state._write_receipt
            real_publish = azhou_runtime_state._publish_exclusive_rename
            real_discard = azhou_runtime_state._discard_created_staging
            real_close = os.close
            held: dict[str, int] = {}
            events: list[tuple[str, int | None]] = []

            def write_and_record(path, payload, **kwargs):
                descriptor, identity = real_write(path, payload, **kwargs)
                held["receipt"] = descriptor
                return descriptor, identity

            def publish_and_observe(source_path, target_path, **kwargs):
                if not publishes(target_path, target):
                    return real_publish(source_path, target_path, **kwargs)
                events.append(("publish", held.get("receipt")))
                os.fstat(held["receipt"])
                raise OSError(errno.EIO, "simulated publication failure")

            def discard_and_record(*args, **kwargs):
                events.append(("cleanup", None))
                real_discard(*args, **kwargs)
                events.append(("cleanup-done", None))

            def close_and_record(descriptor: int) -> None:
                events.append(("close", descriptor))
                real_close(descriptor)

            with mock.patch.object(azhou_runtime_state, "_write_receipt", side_effect=write_and_record), \
                    mock.patch.object(azhou_runtime_state, "_publish_exclusive_rename", side_effect=publish_and_observe), \
                    mock.patch.object(azhou_runtime_state, "_discard_created_staging", side_effect=discard_and_record), \
                    mock.patch.object(azhou_runtime_state.os, "close", side_effect=close_and_record):
                with self.assertRaisesRegex(OSError, "simulated publication failure"):
                    azhou_runtime_state.apply_directory_migration(plan)

            self.assertTrue(any(kind == "cleanup-done" for kind, _ in events))
            publish_at = events.index(("publish", held["receipt"]))
            cleanup_done_at = events.index(("cleanup-done", None))
            receipt_closes = [
                index for index, (kind, descriptor) in enumerate(events)
                if kind == "close" and descriptor == held["receipt"] and index > publish_at
            ]
            self.assertTrue(receipt_closes)
            self.assertGreater(min(receipt_closes), cleanup_done_at)
            self.assertFalse(target.exists() or target.is_symlink())
            self.assertEqual([], list((root / ".azhou").glob(".repo-pedant-migration-*")))
            self.assertTrue(source.is_dir())

    @unittest.skipUnless(DIR_FDS, "directory descriptors are unavailable")
    def test_receipt_write_keeps_the_creation_descriptor_open_until_the_temporary_cleanup_finishes(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            stage_dir = root / "stage"
            stage_dir.mkdir()
            receipt = stage_dir / azhou_runtime_state.MIGRATION_RECEIPT
            stage_descriptor = os.open(stage_dir, azhou_runtime_state._DIRECTORY_FLAGS)
            real_open = os.open
            real_close = os.close
            real_unlink = os.unlink
            created: list[int] = []
            observed: list[bool] = []
            events: list[tuple[str, object]] = []

            def fail_fsync(descriptor: int) -> None:
                raise OSError(errno.EIO, "injected fsync failure")

            def open_and_record(path, flags, *args, **kwargs):
                descriptor = real_open(path, flags, *args, **kwargs)
                if flags & os.O_CREAT and flags & os.O_EXCL:
                    created.append(descriptor)
                    events.append(("open", descriptor))
                return descriptor

            def close_and_record(descriptor: int) -> None:
                events.append(("close", descriptor))
                real_close(descriptor)

            def unlink_and_observe(path, *args, **kwargs):
                if created:
                    try:
                        os.fstat(created[-1])
                        observed.append(True)
                    except OSError:
                        observed.append(False)
                events.append(("unlink", os.fsdecode(path)))
                return real_unlink(path, *args, **kwargs)

            with mock.patch.object(azhou_runtime_state.os, "fsync", side_effect=fail_fsync), \
                    mock.patch.object(azhou_runtime_state.os, "open", side_effect=open_and_record), \
                    mock.patch.object(azhou_runtime_state.os, "close", side_effect=close_and_record), \
                    mock.patch.object(azhou_runtime_state.os, "unlink", side_effect=unlink_and_observe):
                with self.assertRaisesRegex(OSError, "injected fsync failure"):
                    azhou_runtime_state._write_receipt(receipt, {"test": True}, directory_fd=stage_descriptor)
            real_close(stage_descriptor)

            self.assertEqual([True], observed)
            self.assertEqual(1, len(created))
            unlink_names = [name for kind, name in events if kind == "unlink"]
            self.assertEqual(1, len(unlink_names))
            self.assertTrue(unlink_names[0].endswith(".tmp"), unlink_names)
            unlink_at = next(index for index, (kind, _) in enumerate(events) if kind == "unlink")
            receipt_closes = [
                index for index, (kind, descriptor) in enumerate(events)
                if kind == "close" and descriptor == created[0]
            ]
            self.assertTrue(receipt_closes)
            self.assertGreater(min(receipt_closes), unlink_at)
            self.assertEqual([], list(stage_dir.iterdir()))

    @unittest.skipUnless(DIR_FDS, "directory descriptors are unavailable")
    def test_receipt_write_releases_the_descriptor_when_the_temporary_name_cannot_be_withdrawn(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            source = root / ".repo-pedant"
            source.mkdir()
            (source / "inventory.json").write_text("source\n", encoding="utf-8")
            plan = azhou_runtime_state.plan_directory_migration(
                root, namespace="repo-pedant", source=".repo-pedant", allowed_sources=(".repo-pedant",),
            )
            target = Path(plan["target"])
            real_open = os.open
            real_unlink = os.unlink
            created: list[int] = []

            def open_and_track(path, flags, *args, **kwargs):
                descriptor = real_open(path, flags, *args, **kwargs)
                if flags & os.O_CREAT and flags & os.O_EXCL and os.fsdecode(path).endswith(".tmp"):
                    created.append(descriptor)
                return descriptor

            def refuse_temporary_withdrawal(path, *args, **kwargs):
                if kwargs.get("dir_fd") is not None and os.fsdecode(path).endswith(".tmp"):
                    raise OSError(errno.EACCES, "injected withdrawal refusal")
                return real_unlink(path, *args, **kwargs)

            with mock.patch.object(azhou_runtime_state.os, "open", side_effect=open_and_track), \
                    mock.patch.object(azhou_runtime_state.os, "unlink", side_effect=refuse_temporary_withdrawal):
                with self.assertRaisesRegex(
                    azhou_runtime_state.MigrationRace,
                    "entries this migration did not create",
                ):
                    azhou_runtime_state.apply_directory_migration(plan)

            self.assertEqual(1, len(created))
            with self.assertRaises(OSError):
                os.fstat(created[0])
            self.assertFalse(target.exists() or target.is_symlink())
            stage = next((root / ".azhou").glob(".repo-pedant-migration-*"))
            self.assertTrue((stage / azhou_runtime_state.MIGRATION_RECEIPT).is_file())
            self.assertTrue((source / "inventory.json").is_file())

    @unittest.skipUnless(DIR_FDS, "directory descriptors are unavailable")
    def test_migration_holds_staging_subdirectory_descriptors_until_the_final_recheck_and_removal(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            source = root / ".repo-pedant"
            (source / "later").mkdir(parents=True)
            (source / "later" / "payload.json").write_text("payload\n", encoding="utf-8")
            (source / "a.json").write_text("a\n", encoding="utf-8")
            plan = azhou_runtime_state.plan_directory_migration(
                root, namespace="repo-pedant", source=".repo-pedant", allowed_sources=(".repo-pedant",),
            )
            target = Path(plan["target"])
            real_copy = azhou_runtime_state._copy_tree_fd_relative
            real_publish = azhou_runtime_state._publish_exclusive_rename
            real_discard = azhou_runtime_state._discard_created_staging
            real_close = os.close
            real_rmdir = os.rmdir
            descriptors: list[int] = []
            observations: list[bool] = []
            events: list[tuple[str, int | None]] = []

            def copy_and_capture(source_fd, destination_fd, identities=None, **kwargs):
                rows = real_copy(source_fd, destination_fd, identities, **kwargs)
                descriptors.extend(entry.descriptor for entry in rows.values() if entry.descriptor is not None)
                return rows

            def publish_and_fail(source_path, target_path, **kwargs):
                if not publishes(target_path, target):
                    return real_publish(source_path, target_path, **kwargs)
                raise OSError(errno.EIO, "simulated publication failure")

            def discard_and_record(*args, **kwargs):
                events.append(("cleanup", None))
                real_discard(*args, **kwargs)
                events.append(("cleanup-done", None))

            def close_and_record(descriptor: int) -> None:
                events.append(("close", descriptor))
                real_close(descriptor)

            def rmdir_and_observe(path, *args, **kwargs):
                if not descriptors:
                    return real_rmdir(path, *args, **kwargs)
                observed = []
                for descriptor in descriptors:
                    try:
                        os.fstat(descriptor)
                        observed.append(True)
                    except OSError:
                        observed.append(False)
                observations.append(all(observed))
                return real_rmdir(path, *args, **kwargs)

            with mock.patch.object(azhou_runtime_state, "_copy_tree_fd_relative", side_effect=copy_and_capture), \
                    mock.patch.object(azhou_runtime_state, "_publish_exclusive_rename", side_effect=publish_and_fail), \
                    mock.patch.object(azhou_runtime_state, "_discard_created_staging", side_effect=discard_and_record), \
                    mock.patch.object(azhou_runtime_state.os, "close", side_effect=close_and_record), \
                    mock.patch.object(azhou_runtime_state.os, "rmdir", side_effect=rmdir_and_observe):
                with self.assertRaisesRegex(OSError, "simulated publication failure"):
                    azhou_runtime_state.apply_directory_migration(plan)

            self.assertTrue(observations)
            self.assertTrue(all(observations))
            self.assertTrue(any(kind == "cleanup-done" for kind, _ in events))
            cleanup_done = events.index(("cleanup-done", None))
            for descriptor in descriptors:
                closes = [
                    index for index, (kind, closed) in enumerate(events)
                    if kind == "close" and closed == descriptor and index > cleanup_done
                ]
                self.assertTrue(closes, descriptor)
            self.assertFalse(target.exists() or target.is_symlink())
            self.assertEqual([], list((root / ".azhou").glob(".repo-pedant-migration-*")))
            self.assertTrue(source.is_dir())

    def test_migration_does_not_delete_a_directory_substituted_for_its_stage(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            source = root / ".repo-pedant"
            source.mkdir()
            (source / "inventory.json").write_text("source\n", encoding="utf-8")
            unrelated = root / "unrelated"
            unrelated.mkdir()
            (unrelated / "keep.txt").write_text("keep\n", encoding="utf-8")
            plan = azhou_runtime_state.plan_directory_migration(
                root, namespace="repo-pedant", source=".repo-pedant", allowed_sources=(".repo-pedant",),
            )
            mkdtemp, mkdir = tempfile.mkdtemp, os.mkdir
            substituted = []

            def substitute(stage: Path) -> str:
                stage.rename(root / "original-stage")
                unrelated.rename(stage)
                substituted.append(stage)
                return str(stage)

            def substitute_mkdtemp(*args, **kwargs):
                return substitute(Path(mkdtemp(*args, **kwargs)))

            def substitute_mkdir(name, mode=0o777, *, dir_fd=None):
                mkdir(name, mode, dir_fd=dir_fd)
                if dir_fd is not None and os.fsdecode(name).startswith(".repo-pedant-migration-"):
                    substitute(Path(plan["target"]).parent / os.fsdecode(name))

            with mock.patch.object(azhou_runtime_state.tempfile, "mkdtemp", side_effect=substitute_mkdtemp), \
                    mock.patch.object(azhou_runtime_state.os, "mkdir", side_effect=substitute_mkdir):
                with self.assertRaises(azhou_runtime_state.StateError):
                    azhou_runtime_state.apply_directory_migration(plan)
            self.assertEqual(1, len(substituted))
            self.assertEqual(["keep.txt"], sorted(path.name for path in substituted[0].iterdir()))
            self.assertEqual("keep\n", (substituted[0] / "keep.txt").read_text(encoding="utf-8"))
            self.assertFalse(Path(plan["target"]).exists())

    @unittest.skipUnless(DIR_FDS, "directory descriptors are unavailable")
    def test_migration_cleanup_refuses_a_directory_swapped_in_during_recursive_discard(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            source = root / ".repo-pedant"
            (source / "later").mkdir(parents=True)
            (source / "later" / "payload.json").write_text("payload\n", encoding="utf-8")
            (source / "top.json").write_text("top\n", encoding="utf-8")
            planted = root / "planted"
            planted.mkdir(mode=0o755)
            planted_identity = (planted.stat().st_dev, planted.stat().st_ino)
            plan = azhou_runtime_state.plan_directory_migration(
                root, namespace="repo-pedant", source=".repo-pedant", allowed_sources=(".repo-pedant",),
            )
            target = Path(plan["target"])
            real_unlink = os.unlink
            real_publish = azhou_runtime_state._publish_exclusive_rename
            swapped: list[Path] = []

            def unlink_then_swap(path, *args, **kwargs):
                real_unlink(path, *args, **kwargs)
                name = os.fsdecode(path)
                if kwargs.get("dir_fd") is not None:
                    hit = name == "payload.json"
                else:
                    hit = ".repo-pedant-migration-" in name and name.endswith(f"{os.sep}later{os.sep}payload.json")
                if hit and not swapped:
                    stage = next((root / ".azhou").glob(".repo-pedant-migration-*"))
                    swapped.append(stage / "later")
                    (stage / "later").rename(root / "real-later")
                    planted.rename(stage / "later")

            def fail_publish(source_path: str | Path, target_path: str | Path, **kwargs) -> None:
                if publishes(target_path, target):
                    raise OSError(errno.EIO, "simulated publication failure")
                real_publish(source_path, target_path, **kwargs)

            with mock.patch.object(azhou_runtime_state.os, "unlink", side_effect=unlink_then_swap), \
                    mock.patch.object(azhou_runtime_state, "_publish_exclusive_rename", side_effect=fail_publish):
                with self.assertRaisesRegex(
                    azhou_runtime_state.MigrationRace,
                    "changed while the staging tree was being discarded",
                ):
                    azhou_runtime_state.apply_directory_migration(plan)

            self.assertFalse(target.exists() or target.is_symlink())
            stage = next((root / ".azhou").glob(".repo-pedant-migration-*"))
            held = (stage / "later").stat()
            self.assertEqual(planted_identity, (held.st_dev, held.st_ino))
            self.assertTrue((root / "real-later").is_dir())
            self.assertTrue(source.is_dir())

    @unittest.skipUnless(DIR_FDS, "directory descriptors are unavailable")
    def test_migration_cleanup_refuses_a_stage_top_swapped_in_before_removal(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            source = root / ".repo-pedant"
            source.mkdir()
            (source / "a.json").write_text("a\n", encoding="utf-8")
            planted = root / "planted-empty"
            planted.mkdir(mode=0o755)
            planted_identity = (planted.stat().st_dev, planted.stat().st_ino)
            plan = azhou_runtime_state.plan_directory_migration(
                root, namespace="repo-pedant", source=".repo-pedant", allowed_sources=(".repo-pedant",),
            )
            target = Path(plan["target"])
            real_unlink = os.unlink
            real_publish = azhou_runtime_state._publish_exclusive_rename
            swapped: list[Path] = []

            def unlink_then_swap(path, *args, **kwargs):
                real_unlink(path, *args, **kwargs)
                name = os.fsdecode(path)
                hit = (
                    (kwargs.get("dir_fd") is not None and name == "a.json")
                    or (kwargs.get("dir_fd") is None and name.endswith(f"{os.sep}a.json") and ".repo-pedant-migration-" in name)
                )
                if hit and not swapped:
                    stage = next((root / ".azhou").glob(".repo-pedant-migration-*"))
                    swapped.append(stage)
                    stage.rename(root / "real-stage")
                    planted.rename(stage)

            def fail_publish(source_path: str | Path, target_path: str | Path, **kwargs) -> None:
                if publishes(target_path, target):
                    raise OSError(errno.EIO, "simulated publication failure")
                real_publish(source_path, target_path, **kwargs)

            with mock.patch.object(azhou_runtime_state.os, "unlink", side_effect=unlink_then_swap), \
                    mock.patch.object(azhou_runtime_state, "_publish_exclusive_rename", side_effect=fail_publish):
                with self.assertRaisesRegex(
                    azhou_runtime_state.MigrationRace,
                    "changed while the staging tree was being discarded",
                ):
                    azhou_runtime_state.apply_directory_migration(plan)

            self.assertFalse(target.exists() or target.is_symlink())
            stage = next((root / ".azhou").glob(".repo-pedant-migration-*"))
            held = stage.stat()
            self.assertEqual(planted_identity, (held.st_dev, held.st_ino))
            self.assertTrue((root / "real-stage").is_dir())
            self.assertTrue(source.is_dir())

    @unittest.skipUnless(DIR_FDS, "directory descriptors are unavailable")
    def test_migration_reports_foreign_staging_entries_found_at_the_final_withdrawal(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            source = root / ".repo-pedant"
            source.mkdir()
            (source / "a.json").write_text("a\n", encoding="utf-8")
            plan = azhou_runtime_state.plan_directory_migration(
                root, namespace="repo-pedant", source=".repo-pedant", allowed_sources=(".repo-pedant",),
            )
            target = Path(plan["target"])
            real_unlink = os.unlink
            real_publish = azhou_runtime_state._publish_exclusive_rename
            intruder: list[Path] = []

            def unlink_then_intrude(path, *args, **kwargs):
                real_unlink(path, *args, **kwargs)
                name = os.fsdecode(path)
                hit = (
                    (kwargs.get("dir_fd") is not None and name == "a.json")
                    or (
                        kwargs.get("dir_fd") is None and name.endswith(f"{os.sep}a.json")
                        and ".repo-pedant-migration-" in name
                    )
                )
                if hit and not intruder:
                    stage = next((root / ".azhou").glob(".repo-pedant-migration-*"))
                    intruder.append(stage / "stranger.json")
                    intruder[0].write_text("stranger\n", encoding="utf-8")

            def fail_publish(source_path: str | Path, target_path: str | Path, **kwargs) -> None:
                if publishes(target_path, target):
                    raise OSError(errno.EIO, "simulated publication failure")
                real_publish(source_path, target_path, **kwargs)

            with mock.patch.object(azhou_runtime_state.os, "unlink", side_effect=unlink_then_intrude), \
                    mock.patch.object(azhou_runtime_state, "_publish_exclusive_rename", side_effect=fail_publish):
                with self.assertRaisesRegex(
                    azhou_runtime_state.MigrationRace,
                    "entries this migration did not create",
                ) as refused:
                    azhou_runtime_state.apply_directory_migration(plan)

            stage = next((root / ".azhou").glob(".repo-pedant-migration-*"))
            self.assertIn(str(stage), str(refused.exception))
            self.assertEqual("stranger\n", (stage / "stranger.json").read_text(encoding="utf-8"))
            self.assertFalse(target.exists() or target.is_symlink())
            self.assertTrue(source.is_dir())

    @unittest.skipUnless(DIR_FDS, "directory descriptors are unavailable")
    def test_migration_cleanup_reports_foreign_entries_even_without_recorded_identities(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            source = root / ".repo-pedant"
            source.mkdir()
            (source / "inventory.json").write_text("source\n", encoding="utf-8")
            plan = azhou_runtime_state.plan_directory_migration(
                root, namespace="repo-pedant", source=".repo-pedant", allowed_sources=(".repo-pedant",),
            )
            target = Path(plan["target"])
            real_open = os.open
            planted: list[Path] = []

            def plant_then_fail_source_open(path, flags, *args, **kwargs):
                if Path(path) == source:
                    stage = next((root / ".azhou").glob(".repo-pedant-migration-*"))
                    stranger = stage / "stranger.json"
                    stranger.write_text("stranger\n", encoding="utf-8")
                    planted.append(stranger)
                    raise OSError(errno.EIO, "injected source failure")
                return real_open(path, flags, *args, **kwargs)

            with mock.patch.object(azhou_runtime_state.os, "open", side_effect=plant_then_fail_source_open):
                with self.assertRaisesRegex(
                    azhou_runtime_state.MigrationRace,
                    "entries this migration did not create",
                ) as refused:
                    azhou_runtime_state.apply_directory_migration(plan)

            self.assertIn(str(planted[0].parent), str(refused.exception))
            self.assertEqual("stranger\n", planted[0].read_text(encoding="utf-8"))
            self.assertFalse(target.exists() or target.is_symlink())
            self.assertTrue((source / "inventory.json").is_file())

    @unittest.skipUnless(DIR_FDS, "directory descriptors are unavailable")
    def test_migration_cleanup_reports_the_staging_path_when_the_withdrawal_review_fails(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            source = root / ".repo-pedant"
            source.mkdir()
            (source / "inventory.json").write_text("source\n", encoding="utf-8")
            plan = azhou_runtime_state.plan_directory_migration(
                root, namespace="repo-pedant", source=".repo-pedant", allowed_sources=(".repo-pedant",),
            )
            target = Path(plan["target"])
            real_publish = azhou_runtime_state._publish_exclusive_rename
            real_tree = azhou_runtime_state._discard_created_tree

            def fail_publish(source_path: str | Path, target_path: str | Path, **kwargs) -> None:
                if publishes(target_path, target):
                    raise OSError(errno.EIO, "simulated publication failure")
                real_publish(source_path, target_path, **kwargs)

            def fail_review(*args, **kwargs):
                raise OSError(errno.EIO, "injected listing failure")

            with mock.patch.object(azhou_runtime_state, "_publish_exclusive_rename", side_effect=fail_publish), \
                    mock.patch.object(azhou_runtime_state, "_discard_created_tree", side_effect=fail_review):
                with self.assertRaisesRegex(
                    azhou_runtime_state.StateError,
                    "injected listing failure",
                ) as refused:
                    azhou_runtime_state.apply_directory_migration(plan)

            self.assertNotIsInstance(refused.exception, azhou_runtime_state.MigrationRace)
            stage = next((root / ".azhou").glob(".repo-pedant-migration-*"))
            self.assertIn(str(stage), str(refused.exception))
            self.assertTrue((stage / "inventory.json").is_file())
            self.assertFalse(target.exists() or target.is_symlink())
            self.assertTrue((source / "inventory.json").is_file())

    def test_apply_rejects_changed_plan(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / ".repo-pedant"
            source.mkdir()
            payload = source / "inventory.json"
            payload.write_text("one\n", encoding="utf-8")
            plan = azhou_runtime_state.plan_directory_migration(
                root,
                namespace="super-repo-pedant",
                source=".repo-pedant",
                allowed_sources=(".repo-pedant",),
            )

            payload.write_text("two\n", encoding="utf-8")
            with self.assertRaises(azhou_runtime_state.StateError):
                azhou_runtime_state.apply_directory_migration(plan)
            self.assertFalse((root / ".azhou").exists())

    @unittest.skipUnless(DIR_FDS, "directory descriptors are unavailable")
    def test_apply_cleans_up_after_an_interrupted_publication(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / ".repo-pedant"
            source.mkdir()
            (source / "inventory.json").write_text("one\n", encoding="utf-8")
            current = azhou_runtime_state.plan_directory_migration(
                root,
                namespace="super-repo-pedant",
                source=".repo-pedant",
                allowed_sources=(".repo-pedant",),
            )
            real_publish = azhou_runtime_state._publish_exclusive_rename
            target = Path(current["target"])

            def fail_publish(source_path: str | Path, target_path: str | Path, **kwargs) -> None:
                if publishes(target_path, target):
                    raise OSError("simulated interruption")
                real_publish(source_path, target_path, **kwargs)

            with mock.patch.object(azhou_runtime_state, "_publish_exclusive_rename", side_effect=fail_publish):
                with self.assertRaises(OSError):
                    azhou_runtime_state.apply_directory_migration(current)

            self.assertFalse((root / ".azhou" / "super-repo-pedant").exists())
            self.assertEqual([], list((root / ".azhou").glob(".super-repo-pedant-migration-*")))

    @unittest.skipUnless(DIR_FDS, "directory descriptors are unavailable")
    def test_apply_rejects_source_change_during_copy_before_publication(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / ".repo-pedant"
            source.mkdir()
            payload = source / "inventory.json"
            payload.write_text("one\n", encoding="utf-8")
            plan = azhou_runtime_state.plan_directory_migration(
                root,
                namespace="super-repo-pedant",
                source=".repo-pedant",
                allowed_sources=(".repo-pedant",),
            )
            real_copy = azhou_runtime_state._copy_tree_fd_relative

            def mutate_after_copy(source_fd: int, destination_fd: int, identities=None, **kwargs: object):
                rows = real_copy(source_fd, destination_fd, identities, **kwargs)
                payload.write_text("two\n", encoding="utf-8")
                return rows

            with mock.patch.object(azhou_runtime_state, "_copy_tree_fd_relative", side_effect=mutate_after_copy):
                with self.assertRaisesRegex(
                    azhou_runtime_state.StateError,
                    "source changed while copying",
                ):
                    azhou_runtime_state.apply_directory_migration(plan)

            self.assertFalse((root / ".azhou" / "super-repo-pedant").exists())
            self.assertEqual([], list((root / ".azhou").glob(".super-repo-pedant-migration-*")))

    @unittest.skipIf(os.name == "nt", "symlink fixture requires POSIX permissions")
    def test_migration_does_not_write_through_a_replaced_staging_path(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            source = root / ".repo-pedant"
            source.mkdir()
            (source / "inventory.json").write_text("one\n", encoding="utf-8")
            unrelated = root / "unrelated"
            unrelated.mkdir(mode=0o755)
            victim = unrelated / "inventory.json"
            victim.write_text("victim\n", encoding="utf-8")
            victim.chmod(0o644)
            plan = azhou_runtime_state.plan_directory_migration(
                root, namespace="repo-pedant", source=".repo-pedant", allowed_sources=(".repo-pedant",),
            )
            target = Path(plan["target"])
            real_listdir = os.listdir
            replaced: list[object] = []

            def listdir_and_replace(entry):
                names = real_listdir(entry)
                hit = (
                    not replaced and not names
                    and (isinstance(entry, int) or ".repo-pedant-migration-" in str(entry))
                )
                stage = next((root / ".azhou").glob(".repo-pedant-migration-*"), None) if hit else None
                if stage is not None:
                    replaced.append(entry)
                    stage.rename(root / "moved-stage")
                    stage.symlink_to(unrelated, target_is_directory=True)
                return names

            with mock.patch.object(azhou_runtime_state.os, "listdir", side_effect=listdir_and_replace):
                with self.assertRaisesRegex(
                    azhou_runtime_state.StateError,
                    "changed before publication",
                ):
                    azhou_runtime_state.apply_directory_migration(plan)
            self.assertEqual("victim\n", victim.read_text(encoding="utf-8"))
            self.assertEqual(0o644, stat.S_IMODE(victim.stat().st_mode))
            self.assertEqual(["inventory.json"], sorted(path.name for path in unrelated.iterdir()))
            self.assertFalse(target.exists() or target.is_symlink())
            self.assertEqual(1, len(replaced))

    @unittest.skipUnless(DIR_FDS, "directory descriptors are unavailable")
    def test_migration_never_reaches_the_directory_swapped_in_for_its_staging_parent(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            source = root / ".repo-pedant"
            source.mkdir()
            (source / "inventory.json").write_text("one\n", encoding="utf-8")
            unrelated = root / "unrelated"
            unrelated.mkdir(mode=0o755)
            moved = root / "moved-parent"
            plan = azhou_runtime_state.plan_directory_migration(
                root, namespace="repo-pedant", source=".repo-pedant", allowed_sources=(".repo-pedant",),
            )
            target, parent = Path(plan["target"]), Path(plan["target"]).parent
            mkdir, mkdtemp = os.mkdir, tempfile.mkdtemp
            swapped: list[Path] = []

            def swap_parent() -> None:
                if not swapped:
                    parent.rename(moved)
                    parent.symlink_to(unrelated, target_is_directory=True)
                    swapped.append(parent)

            def mkdir_then_swap(name, mode=0o777, *, dir_fd=None):
                if dir_fd is not None and os.fsdecode(name).startswith(".repo-pedant-migration-"):
                    swap_parent()
                return mkdir(name, mode, dir_fd=dir_fd)

            def mkdtemp_then_swap(*args, **kwargs):
                swap_parent()
                return mkdtemp(*args, **kwargs)

            with mock.patch.object(azhou_runtime_state.os, "mkdir", side_effect=mkdir_then_swap), \
                    mock.patch.object(azhou_runtime_state.tempfile, "mkdtemp", side_effect=mkdtemp_then_swap):
                result = azhou_runtime_state.apply_directory_migration(plan)

            self.assertEqual([parent], swapped)
            self.assertEqual("migrated", result["status"])
            self.assertTrue(parent.is_symlink())
            self.assertEqual([], list(unrelated.iterdir()))
            published = moved / target.name
            self.assertEqual("one\n", (published / "inventory.json").read_text(encoding="utf-8"))
            receipt = json.loads((published / azhou_runtime_state.MIGRATION_RECEIPT).read_text(encoding="utf-8"))
            self.assertEqual(plan["planId"], receipt["planId"])
            self.assertEqual([], list(moved.glob(".repo-pedant-migration-*")))
            self.assertEqual("one\n", (source / "inventory.json").read_text(encoding="utf-8"))

    @unittest.skipUnless(DIR_FDS, "directory descriptors are unavailable")
    def test_migration_preserves_the_staging_directory_when_the_publish_name_is_taken_below_the_held_parent(self) -> None:
        for swapped in (False, True):
            with self.subTest(swapped=swapped), tempfile.TemporaryDirectory() as directory:
                root = Path(directory).resolve()
                source = root / ".repo-pedant"
                source.mkdir()
                (source / "inventory.json").write_text("original\n", encoding="utf-8")
                unrelated = root / "unrelated"
                unrelated.mkdir(mode=0o755)
                moved = root / "moved-parent"
                plan = azhou_runtime_state.plan_directory_migration(
                    root, namespace="repo-pedant", source=".repo-pedant", allowed_sources=(".repo-pedant",),
                )
                target, parent = Path(plan["target"]), Path(plan["target"]).parent
                held = moved if swapped else parent
                mkdir, mkdtemp = os.mkdir, tempfile.mkdtemp
                real_publish = azhou_runtime_state._publish_exclusive_rename
                parents_swapped: list[Path] = []
                taken: list[Path] = []

                def swap_parent() -> None:
                    if not parents_swapped and swapped:
                        parent.rename(moved)
                        parent.symlink_to(unrelated, target_is_directory=True)
                        parents_swapped.append(parent)

                def mkdir_then_swap(name, mode=0o777, *, dir_fd=None):
                    if dir_fd is not None and os.fsdecode(name).startswith(".repo-pedant-migration-"):
                        swap_parent()
                    return mkdir(name, mode, dir_fd=dir_fd)

                def mkdtemp_then_swap(*args, **kwargs):
                    swap_parent()
                    return mkdtemp(*args, **kwargs)

                def occupy_then_publish(source_path: str | Path, target_path: str | Path, **kwargs) -> None:
                    if publishes(target_path, target) and not taken:
                        taken.append(held / target.name)
                        (held / target.name).mkdir()
                        (held / target.name / "stranger.txt").write_text("stranger\n", encoding="utf-8")
                    return real_publish(source_path, target_path, **kwargs)

                with mock.patch.object(azhou_runtime_state.os, "mkdir", side_effect=mkdir_then_swap), \
                        mock.patch.object(azhou_runtime_state.tempfile, "mkdtemp", side_effect=mkdtemp_then_swap), \
                        mock.patch.object(azhou_runtime_state, "_publish_exclusive_rename", side_effect=occupy_then_publish):
                    with self.assertRaisesRegex(
                        azhou_runtime_state.MigrationRace, "migration target appeared during publication",
                    ) as refused:
                        azhou_runtime_state.apply_directory_migration(plan)

                self.assertEqual([swapped], [bool(parents_swapped)])
                self.assertEqual(1, len(taken))
                self.assertIn(str(target.parent), str(refused.exception))
                self.assertEqual("stranger\n", (taken[0] / "stranger.txt").read_text(encoding="utf-8"))
                self.assertEqual(["stranger.txt"], sorted(path.name for path in taken[0].iterdir()))
                stage = next(held.glob(".repo-pedant-migration-*"))
                self.assertEqual("original\n", (stage / "inventory.json").read_text(encoding="utf-8"))
                receipt = json.loads((stage / azhou_runtime_state.MIGRATION_RECEIPT).read_text(encoding="utf-8"))
                self.assertEqual(plan["planId"], receipt["planId"])
                self.assertEqual([], list(unrelated.iterdir()))
                self.assertTrue(source.is_dir())

    @unittest.skipUnless(DIR_FDS, "directory descriptors are unavailable")
    def test_migration_secures_and_publishes_a_nested_source_tree(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / ".repo-pedant"
            (source / "nested" / "deeper").mkdir(parents=True)
            (source / "nested" / "deeper" / "payload.json").write_text("payload\n", encoding="utf-8")
            (source / "top.json").write_text("top\n", encoding="utf-8")
            plan = azhou_runtime_state.plan_directory_migration(
                root, namespace="repo-pedant", source=".repo-pedant", allowed_sources=(".repo-pedant",),
            )
            applied = azhou_runtime_state.apply_directory_migration(plan)
            self.assertEqual("migrated", applied["status"])
            target = Path(plan["target"])
            self.assertEqual("payload\n", (target / "nested" / "deeper" / "payload.json").read_text(encoding="utf-8"))
            self.assertEqual("top\n", (target / "top.json").read_text(encoding="utf-8"))
            if os.name != "nt":
                self.assertEqual(0o600, stat.S_IMODE((target / "nested" / "deeper" / "payload.json").stat().st_mode))
                self.assertEqual(0o700, stat.S_IMODE((target / "nested" / "deeper").stat().st_mode))
            self.assertEqual("verified", azhou_runtime_state.verify_directory_migration(applied)["status"])
            self.assertTrue((source / "nested" / "deeper" / "payload.json").is_file())

    @unittest.skipUnless(DIR_FDS, "directory descriptors are unavailable")
    def test_migration_refuses_a_populated_directory_swapped_into_a_new_staging_subdirectory(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            source = root / ".repo-pedant"
            (source / "nested").mkdir(parents=True)
            (source / "nested" / "payload.json").write_text("payload\n", encoding="utf-8")
            planted = root / "planted"
            planted.mkdir(mode=0o755)
            planted.chmod(0o755)
            (planted / "keep.txt").write_text("keep\n", encoding="utf-8")
            plan = azhou_runtime_state.plan_directory_migration(
                root, namespace="repo-pedant", source=".repo-pedant", allowed_sources=(".repo-pedant",),
            )
            mkdir = os.mkdir
            swapped: list[Path] = []

            def create_then_swap(path, mode=0o777, *, dir_fd=None):
                mkdir(path, mode, dir_fd=dir_fd)
                stage = (
                    next((root / ".azhou").glob(".repo-pedant-migration-*"), None)
                    if dir_fd is not None and not str(path).startswith(".")
                    else None
                )
                if stage is not None and not swapped:
                    swapped.append(stage / path)
                    (stage / path).rename(root / "created-nested")
                    planted.rename(stage / path)

            with mock.patch.object(azhou_runtime_state.os, "mkdir", side_effect=create_then_swap):
                with self.assertRaisesRegex(
                    azhou_runtime_state.MigrationRace,
                    "replaced before it was copied into",
                ):
                    azhou_runtime_state.apply_directory_migration(plan)

            self.assertEqual(0o755, stat.S_IMODE(swapped[0].stat().st_mode))
            self.assertEqual(["keep.txt"], sorted(path.name for path in swapped[0].iterdir()))
            self.assertFalse(Path(plan["target"]).exists() or Path(plan["target"]).is_symlink())
            self.assertTrue((source / "nested" / "payload.json").is_file())

    @unittest.skipUnless(DIR_FDS, "directory descriptors are unavailable")
    def test_migration_refuses_a_hard_link_swapped_in_after_content_verification(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            source = root / ".repo-pedant"
            (source / "nested").mkdir(parents=True)
            (source / "nested" / "payload.json").write_text("payload\n", encoding="utf-8")
            victim = root / "victim.json"
            victim.write_text("victim\n", encoding="utf-8")
            victim.chmod(0o644)
            plan = azhou_runtime_state.plan_directory_migration(
                root, namespace="repo-pedant", source=".repo-pedant", allowed_sources=(".repo-pedant",),
            )
            inventory = azhou_runtime_state._inventory_fd
            swapped: list[int] = []

            def swap_after_stage_verification(entry, **kwargs):
                rows = inventory(entry, **kwargs)
                if not kwargs.get("omit_receipt") and not kwargs.get("prefix") and not swapped:
                    swapped.append(entry)
                    stage = next((root / ".azhou").glob(".repo-pedant-migration-*"))
                    created = stage / "nested" / "payload.json"
                    created.unlink()
                    os.link(victim, created)
                return rows

            with mock.patch.object(azhou_runtime_state, "_inventory_fd", side_effect=swap_after_stage_verification):
                with self.assertRaisesRegex(
                    azhou_runtime_state.MigrationRace,
                    "not the one this migration created",
                ):
                    azhou_runtime_state.apply_directory_migration(plan)

            self.assertEqual(0o644, stat.S_IMODE(victim.stat().st_mode))
            self.assertEqual("victim\n", victim.read_text(encoding="utf-8"))
            self.assertFalse(Path(plan["target"]).exists() or Path(plan["target"]).is_symlink())

    @unittest.skipUnless(DIR_FDS, "directory descriptors are unavailable")
    def test_migration_reports_resource_exhaustion_when_a_staging_file_cannot_be_created(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            source = root / ".repo-pedant"
            source.mkdir()
            (source / "inventory.json").write_text("payload\n", encoding="utf-8")
            plan = azhou_runtime_state.plan_directory_migration(
                root, namespace="repo-pedant", source=".repo-pedant", allowed_sources=(".repo-pedant",),
            )
            real_open = os.open

            def exhaust_staging_creations(path, flags, *args, **kwargs):
                if flags & os.O_CREAT and kwargs.get("dir_fd") is not None:
                    raise OSError(errno.ENOSPC, "No space left on device")
                return real_open(path, flags, *args, **kwargs)

            with mock.patch.object(azhou_runtime_state.os, "open", side_effect=exhaust_staging_creations):
                with self.assertRaisesRegex(
                    azhou_runtime_state.StateError,
                    "No space left on device",
                ) as refused:
                    azhou_runtime_state.apply_directory_migration(plan)
            self.assertNotIsInstance(refused.exception, azhou_runtime_state.MigrationRace)
            self.assertFalse(Path(plan["target"]).exists() or Path(plan["target"]).is_symlink())
            self.assertEqual([], list((root / ".azhou").glob(".repo-pedant-migration-*")))
            self.assertTrue((source / "inventory.json").is_file())

    @unittest.skipUnless(DIR_FDS, "directory descriptors are unavailable")
    def test_migration_reports_original_failure_for_non_race_staging_errors(self) -> None:
        for error_number, message in ((errno.EMFILE, "Too many open files"), (errno.EACCES, "Permission denied")):
            with self.subTest(errno=error_number):
                with tempfile.TemporaryDirectory() as directory:
                    root = Path(directory).resolve()
                    source = root / ".repo-pedant"
                    source.mkdir()
                    (source / "inventory.json").write_text("payload\n", encoding="utf-8")
                    plan = azhou_runtime_state.plan_directory_migration(
                        root, namespace="repo-pedant", source=".repo-pedant", allowed_sources=(".repo-pedant",),
                    )
                    real_open = os.open

                    def deny_staging_creation(path, flags, *args, **kwargs):
                        if flags & os.O_CREAT and kwargs.get("dir_fd") is not None:
                            raise OSError(error_number, message)
                        return real_open(path, flags, *args, **kwargs)

                    with mock.patch.object(azhou_runtime_state.os, "open", side_effect=deny_staging_creation):
                        with self.assertRaisesRegex(
                            azhou_runtime_state.StateError,
                            message,
                        ) as refused:
                            azhou_runtime_state.apply_directory_migration(plan)
                    self.assertNotIsInstance(refused.exception, azhou_runtime_state.MigrationRace)
                    self.assertEqual(error_number, refused.exception.__cause__.errno)
                    self.assertFalse(Path(plan["target"]).exists() or Path(plan["target"]).is_symlink())
                    self.assertEqual([], list((root / ".azhou").glob(".repo-pedant-migration-*")))
                    self.assertTrue((source / "inventory.json").is_file())

    @unittest.skipUnless(DIR_FDS, "directory descriptors are unavailable")
    def test_migration_keeps_the_original_failure_when_a_created_subdirectory_cannot_be_opened(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            source = root / ".repo-pedant"
            (source / "later").mkdir(parents=True)
            (source / "later" / "payload.json").write_text("payload\n", encoding="utf-8")
            (source / "a.json").write_text("a\n", encoding="utf-8")
            plan = azhou_runtime_state.plan_directory_migration(
                root, namespace="repo-pedant", source=".repo-pedant", allowed_sources=(".repo-pedant",),
            )
            target = Path(plan["target"])
            real_open = os.open
            real_mkdir = os.mkdir
            created: set[tuple[str, int]] = set()

            def track_mkdir(path, mode=0o777, *, dir_fd=None):
                real_mkdir(path, mode, dir_fd=dir_fd)
                if dir_fd is not None and not os.fsdecode(path).startswith("."):
                    created.add((os.fsdecode(path), dir_fd))

            def deny_first_open(path, flags, *args, **kwargs):
                key = (os.fsdecode(path), kwargs.get("dir_fd"))
                if key in created:
                    created.discard(key)
                    raise OSError(errno.EMFILE, "Too many open files")
                return real_open(path, flags, *args, **kwargs)

            with mock.patch.object(azhou_runtime_state.os, "mkdir", side_effect=track_mkdir), \
                    mock.patch.object(azhou_runtime_state.os, "open", side_effect=deny_first_open):
                with self.assertRaisesRegex(
                    azhou_runtime_state.StateError,
                    "Too many open files",
                ) as refused:
                    azhou_runtime_state.apply_directory_migration(plan)

            self.assertNotIsInstance(refused.exception, azhou_runtime_state.MigrationRace)
            self.assertIn("later", str(refused.exception))
            self.assertIn("staging tree", str(refused.exception))
            self.assertEqual(errno.EMFILE, refused.exception.__cause__.errno)
            self.assertFalse(target.exists() or target.is_symlink())
            stage = next((root / ".azhou").glob(".repo-pedant-migration-*"))
            self.assertTrue((stage / "later").is_dir())
            self.assertTrue((source / "later" / "payload.json").is_file())

    @unittest.skipUnless(DIR_FDS, "directory descriptors are unavailable")
    def test_migration_releases_the_subdirectory_descriptor_when_its_identity_cannot_be_confirmed(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            source = root / ".repo-pedant"
            (source / "later").mkdir(parents=True)
            (source / "later" / "payload.json").write_text("payload\n", encoding="utf-8")
            (source / "a.json").write_text("a\n", encoding="utf-8")
            plan = azhou_runtime_state.plan_directory_migration(
                root, namespace="repo-pedant", source=".repo-pedant", allowed_sources=(".repo-pedant",),
            )
            target = Path(plan["target"])
            real_mkdir = os.mkdir
            real_open = os.open
            real_fstat = os.fstat
            created: set[tuple[str, int]] = set()
            staged: list[int] = []

            def track_mkdir(path, mode=0o777, *, dir_fd=None):
                real_mkdir(path, mode, dir_fd=dir_fd)
                if dir_fd is not None and not os.fsdecode(path).startswith("."):
                    created.add((os.fsdecode(path), dir_fd))

            def open_and_track(path, flags, *args, **kwargs):
                descriptor = real_open(path, flags, *args, **kwargs)
                key = (os.fsdecode(path), kwargs.get("dir_fd"))
                if key in created:
                    created.discard(key)
                    staged.append(descriptor)
                return descriptor

            def fail_created_fstat(descriptor: int) -> object:
                if staged and descriptor == staged[0]:
                    raise OSError(errno.EIO, "injected stat failure")
                return real_fstat(descriptor)

            with mock.patch.object(azhou_runtime_state.os, "mkdir", side_effect=track_mkdir), \
                    mock.patch.object(azhou_runtime_state.os, "open", side_effect=open_and_track), \
                    mock.patch.object(azhou_runtime_state.os, "fstat", side_effect=fail_created_fstat):
                with self.assertRaisesRegex(
                    azhou_runtime_state.StagingResidueError,
                    "later",
                ) as refused:
                    azhou_runtime_state.apply_directory_migration(plan)

            self.assertNotIsInstance(refused.exception, azhou_runtime_state.MigrationRace)
            self.assertIn("staging tree", str(refused.exception))
            self.assertEqual(errno.EIO, refused.exception.__cause__.errno)
            with self.assertRaises(OSError):
                os.fstat(staged[0])
            self.assertFalse(target.exists() or target.is_symlink())
            stage = next((root / ".azhou").glob(".repo-pedant-migration-*"))
            self.assertTrue((stage / "later").is_dir())
            self.assertTrue((source / "later" / "payload.json").is_file())

    @unittest.skipUnless(DIR_FDS, "directory descriptors are unavailable")
    def test_migration_cleans_a_newly_created_subdirectory_when_a_nested_write_hits_resource_limits(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            source = root / ".repo-pedant"
            (source / "later").mkdir(parents=True)
            (source / "later" / "payload.json").write_text("payload\n", encoding="utf-8")
            (source / "a.json").write_text("a\n", encoding="utf-8")
            plan = azhou_runtime_state.plan_directory_migration(
                root, namespace="repo-pedant", source=".repo-pedant", allowed_sources=(".repo-pedant",),
            )
            real_write = os.write
            exhausted: list[int] = []

            def exhaust_after_first_write(descriptor: int, data: bytes) -> int:
                if exhausted:
                    raise OSError(errno.ENOSPC, "No space left on device")
                exhausted.append(descriptor)
                return real_write(descriptor, data)

            with mock.patch.object(azhou_runtime_state.os, "write", side_effect=exhaust_after_first_write):
                with self.assertRaisesRegex(
                    azhou_runtime_state.StateError,
                    "No space left on device",
                ) as refused:
                    azhou_runtime_state.apply_directory_migration(plan)
            self.assertNotIsInstance(refused.exception, azhou_runtime_state.MigrationRace)
            self.assertFalse(Path(plan["target"]).exists() or Path(plan["target"]).is_symlink())
            self.assertEqual([], list((root / ".azhou").glob(".repo-pedant-migration-*")))
            self.assertTrue((source / "later" / "payload.json").is_file())
            self.assertTrue((source / "a.json").is_file())

    @unittest.skipUnless(DIR_FDS, "directory descriptors are unavailable")
    def test_migration_reports_and_cleans_up_when_a_staging_write_hits_resource_limits(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            source = root / ".repo-pedant"
            source.mkdir()
            (source / "first.json").write_text("first\n", encoding="utf-8")
            (source / "second.json").write_text("second\n", encoding="utf-8")
            plan = azhou_runtime_state.plan_directory_migration(
                root, namespace="repo-pedant", source=".repo-pedant", allowed_sources=(".repo-pedant",),
            )
            real_write = os.write
            exhausted = []

            def exhaust_after_first_write(descriptor: int, data: bytes) -> int:
                if exhausted:
                    raise OSError(errno.ENOSPC, "No space left on device")
                exhausted.append(descriptor)
                return real_write(descriptor, data)

            with mock.patch.object(azhou_runtime_state.os, "write", side_effect=exhaust_after_first_write):
                with self.assertRaisesRegex(
                    azhou_runtime_state.StateError,
                    "No space left on device",
                ) as refused:
                    azhou_runtime_state.apply_directory_migration(plan)
            self.assertNotIsInstance(refused.exception, azhou_runtime_state.MigrationRace)
            self.assertFalse(Path(plan["target"]).exists() or Path(plan["target"]).is_symlink())
            self.assertEqual([], list((root / ".azhou").glob(".repo-pedant-migration-*")))
            self.assertTrue((source / "first.json").is_file() and (source / "second.json").is_file())

    @unittest.skipUnless(DIR_FDS, "directory descriptors are unavailable")
    def test_migration_preserves_a_non_empty_directory_swapped_in_before_stage_review(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            source = root / ".repo-pedant"
            (source / "nested").mkdir(parents=True)
            (source / "nested" / "payload.json").write_text("payload\n", encoding="utf-8")
            planted = root / "planted"
            planted.mkdir(mode=0o755)
            planted.chmod(0o755)
            (planted / "keep.txt").write_text("keep\n", encoding="utf-8")
            plan = azhou_runtime_state.plan_directory_migration(
                root, namespace="repo-pedant", source=".repo-pedant", allowed_sources=(".repo-pedant",),
            )
            inventory = azhou_runtime_state._inventory_fd
            swapped: list[Path] = []

            def swap_before_stage_review(entry, **kwargs):
                if not kwargs.get("omit_receipt") and not kwargs.get("prefix") and not swapped:
                    stage = next((root / ".azhou").glob(".repo-pedant-migration-*"))
                    swapped.append(stage / "nested")
                    (stage / "nested").rename(root / "moved-nested")
                    planted.rename(stage / "nested")
                return inventory(entry, **kwargs)

            with mock.patch.object(azhou_runtime_state, "_inventory_fd", side_effect=swap_before_stage_review):
                with self.assertRaisesRegex(
                    azhou_runtime_state.MigrationRace,
                    "entries this migration did not create",
                ):
                    azhou_runtime_state.apply_directory_migration(plan)

            self.assertEqual(0o755, stat.S_IMODE(swapped[0].stat().st_mode))
            self.assertEqual(["keep.txt"], sorted(path.name for path in swapped[0].iterdir()))
            self.assertEqual(["payload.json"], sorted(path.name for path in (root / "moved-nested").iterdir()))
            self.assertTrue(swapped[0].parent.is_dir())
            self.assertFalse(Path(plan["target"]).exists() or Path(plan["target"]).is_symlink())
            self.assertTrue((source / "nested" / "payload.json").is_file())

    @unittest.skipUnless(DIR_FDS, "directory descriptors are unavailable")
    def test_migration_refuses_publication_when_the_staging_top_was_relaxed_during_copy(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            source = root / ".repo-pedant"
            source.mkdir()
            (source / "inventory.json").write_text("one\n", encoding="utf-8")
            plan = azhou_runtime_state.plan_directory_migration(
                root, namespace="repo-pedant", source=".repo-pedant", allowed_sources=(".repo-pedant",),
            )
            real_copy = azhou_runtime_state._copy_tree_fd_relative

            def relax_after_copy(source_fd: int, destination_fd: int, identities=None, **kwargs: object):
                rows = real_copy(source_fd, destination_fd, identities, **kwargs)
                stage = next((root / ".azhou").glob(".repo-pedant-migration-*"))
                os.chmod(stage, 0o777)
                return rows

            with mock.patch.object(azhou_runtime_state, "_copy_tree_fd_relative", side_effect=relax_after_copy):
                with self.assertRaisesRegex(
                    azhou_runtime_state.StateError,
                    "relaxed",
                ):
                    azhou_runtime_state.apply_directory_migration(plan)

            self.assertFalse(Path(plan["target"]).exists() or Path(plan["target"]).is_symlink())
            self.assertEqual([], list((root / ".azhou").glob(".repo-pedant-migration-*")))
            self.assertTrue((source / "inventory.json").is_file())

    @unittest.skipUnless(DIR_FDS, "directory descriptors are unavailable")
    def test_private_directory_refuses_a_component_swapped_for_a_symlink_during_creation(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            unrelated = root / "unrelated"
            unrelated.mkdir()
            (unrelated / "keep.txt").write_text("keep\n", encoding="utf-8")
            unrelated.chmod(0o755)
            receipts = root / ".azhou" / "hub" / "receipts"
            mkdir = os.mkdir

            def create_then_swap(path, mode=0o777, *, dir_fd=None):
                mkdir(path, mode, dir_fd=dir_fd)
                if Path(path).name.startswith(".receipts"):
                    receipts.symlink_to(unrelated, target_is_directory=True)

            with mock.patch.object(azhou_runtime_state.os, "mkdir", side_effect=create_then_swap):
                with self.assertRaises(azhou_runtime_state.StateError):
                    azhou_runtime_state.ensure_private_directory(receipts, root=root)

            self.assertEqual(0o755, stat.S_IMODE(unrelated.stat().st_mode))
            self.assertEqual(["keep.txt"], sorted(path.name for path in unrelated.iterdir()))
            self.assertTrue(receipts.is_symlink())
            self.assertEqual([], [path.name for path in receipts.parent.iterdir() if path.name.startswith(".receipts")])

    @unittest.skipUnless(DIR_FDS, "directory descriptors are unavailable")
    def test_private_directory_does_not_chmod_a_real_directory_swapped_after_mkdir(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            unrelated = root / "unrelated"
            unrelated.mkdir(mode=0o755)
            unrelated.chmod(0o755)
            (unrelated / "keep.txt").write_text("keep\n", encoding="utf-8")
            receipts = root / ".azhou" / "hub" / "receipts"
            mkdir = os.mkdir

            def create_then_swap(path, mode=0o777, *, dir_fd=None):
                mkdir(path, mode, dir_fd=dir_fd)
                if Path(path).name.startswith(".receipts"):
                    unrelated.rename(receipts)

            with mock.patch.object(azhou_runtime_state.os, "mkdir", side_effect=create_then_swap):
                with self.assertRaises(azhou_runtime_state.StateError):
                    azhou_runtime_state.ensure_private_directory(receipts, root=root)
            self.assertEqual(0o755, stat.S_IMODE(receipts.stat().st_mode))
            self.assertEqual("keep\n", (receipts / "keep.txt").read_text(encoding="utf-8"))
            self.assertEqual([], [path.name for path in receipts.parent.iterdir() if path.name.startswith(".receipts")])

    @unittest.skipUnless(DIR_FDS, "directory descriptors are unavailable")
    def test_private_directory_refuses_a_private_directory_swapped_after_mkdir(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            unrelated = root / "unrelated"
            unrelated.mkdir(mode=0o700)
            unrelated.chmod(0o700)
            receipts = root / ".azhou" / "hub" / "receipts"
            mkdir = os.mkdir

            def create_then_swap(path, mode=0o777, *, dir_fd=None):
                mkdir(path, mode, dir_fd=dir_fd)
                if Path(path).name.startswith(".receipts"):
                    unrelated.rename(receipts)

            with mock.patch.object(azhou_runtime_state.os, "mkdir", side_effect=create_then_swap):
                with self.assertRaises(azhou_runtime_state.StateError):
                    azhou_runtime_state.ensure_private_directory(receipts, root=root)
            self.assertEqual(0o700, stat.S_IMODE(receipts.stat().st_mode))
            self.assertEqual([], list(receipts.iterdir()))
            self.assertEqual([], [path.name for path in receipts.parent.iterdir() if path.name.startswith(".receipts")])

    @unittest.skipUnless(DIR_FDS, "directory descriptors are unavailable")
    def test_private_directory_refuses_a_directory_swapped_into_the_staging_name(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            planted = root / "unrelated"
            planted.mkdir(mode=0o755)
            planted.chmod(0o755)
            (planted / "keep.txt").write_text("keep\n", encoding="utf-8")
            receipts = root / ".azhou" / "hub" / "receipts"
            mkdir = os.mkdir

            def create_then_swap(path, mode=0o777, *, dir_fd=None):
                mkdir(path, mode, dir_fd=dir_fd)
                if Path(path).name.startswith(".receipts"):
                    stage = receipts.parent / path
                    stage.rename(root / "moved-aside")
                    planted.rename(stage)

            with mock.patch.object(azhou_runtime_state.os, "mkdir", side_effect=create_then_swap):
                with self.assertRaises(azhou_runtime_state.StateError):
                    azhou_runtime_state.ensure_private_directory(receipts, root=root)

            self.assertFalse(receipts.exists() or receipts.is_symlink())
            swapped = next(path for path in receipts.parent.iterdir() if path.name.startswith(".receipts"))
            self.assertEqual(0o755, stat.S_IMODE(swapped.stat().st_mode))
            self.assertEqual("keep\n", (swapped / "keep.txt").read_text(encoding="utf-8"))

    def test_private_directory_refuses_a_symlink_that_stays_inside_the_root(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            unrelated = root / "unrelated" / "nested"
            unrelated.mkdir(parents=True)
            (root / ".azhou" / "hub").mkdir(parents=True)
            (root / ".azhou" / "hub" / "receipts").symlink_to(unrelated, target_is_directory=True)

            def modes() -> tuple[int, int]:
                return stat.S_IMODE(unrelated.stat().st_mode), stat.S_IMODE(unrelated.parent.stat().st_mode)

            before = modes()
            with self.assertRaises(azhou_runtime_state.StateError):
                azhou_runtime_state.ensure_private_directory(root / ".azhou/hub/receipts", root=root)

            self.assertEqual(before, modes())
            self.assertTrue((root / ".azhou/hub/receipts").is_symlink())

    @unittest.skipUnless(DIR_FDS, "directory descriptors are unavailable")
    def test_private_directory_descriptor_secures_existing_directories_without_touching_the_root(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            receipts = root / ".azhou" / "hub" / "receipts"
            receipts.mkdir(parents=True)
            root.chmod(0o755)
            with azhou_runtime_state.private_directory_fd(root, ".azhou", "hub", "receipts") as descriptor:
                self.assertEqual(receipts.stat().st_ino, os.fstat(descriptor).st_ino)
                os.mkdir("written-through-the-descriptor", mode=0o700, dir_fd=descriptor)
            for private_dir in (root / ".azhou", root / ".azhou" / "hub", receipts):
                self.assertEqual(0o700, stat.S_IMODE(private_dir.stat().st_mode), private_dir)
            self.assertEqual(0o755, stat.S_IMODE(root.stat().st_mode))
            self.assertTrue((receipts / "written-through-the-descriptor").is_dir())
            with azhou_runtime_state.private_directory_fd(root, ".azhou", "hub", "receipts") as reopened:
                self.assertEqual(1, len(os.listdir(reopened)))

    @unittest.skipUnless(DIR_FDS, "directory descriptors are unavailable")
    def test_concurrent_first_creation_keeps_one_private_directory_and_tells_the_loser_to_retry(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            azhou = root / ".azhou"
            azhou.mkdir()
            gate = root / "gate"
            gate.mkdir()
            children = [
                subprocess.Popen(
                    [sys.executable, "-c", FIRST_CREATE_RACER, str(ROOT), str(root), str(gate), str(index)],
                    cwd=ROOT, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                    text=True, encoding="utf-8",
                )
                for index in range(2)
            ]
            try:
                deadline = time.monotonic() + 30
                while not all((gate / f"ready-{index}").exists() for index in range(2)):
                    if time.monotonic() > deadline or any(child.poll() is not None for child in children):
                        self.fail(f"racing processes stopped before publication: {[child.poll() for child in children]}")
                    time.sleep(0.005)
                (gate / "go").write_text("go\n", encoding="utf-8")
                outputs = [child.communicate(timeout=30) for child in children]
                outcomes = [(child.returncode, *output) for child, output in zip(children, outputs)]
            finally:
                for child in children:
                    if child.poll() is None:
                        child.kill()
                        child.communicate()

            self.assertEqual([0, 3], sorted(code for code, _out, _err in outcomes), outcomes)
            message = next(error for code, _out, error in outcomes if code == 3)
            self.assertIn(f"private directory entry appeared before publication: {azhou / 'hub'}", message)
            self.assertIn("Run this command again", message)
            self.assertEqual([("", "")], [(out, error) for code, out, error in outcomes if code == 0])
            self.assertEqual(["hub"], [path.name for path in azhou.iterdir()])
            self.assertEqual(0o700, stat.S_IMODE((azhou / "hub").stat().st_mode))

    @unittest.skipIf(os.name == "nt", "POSIX path resolution is purely textual")
    def test_state_path_refuses_a_component_swapped_for_a_symlink_between_check_and_resolution(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            unrelated = root / "unrelated"
            unrelated.mkdir()
            (unrelated / "keep.txt").write_text("keep\n", encoding="utf-8")
            unrelated.chmod(0o755)
            receipts = root / ".azhou" / "hub" / "receipts"
            receipts.mkdir(parents=True)
            receipts.rename(root / "moved-receipts")
            receipts.symlink_to(unrelated, target_is_directory=True)
            is_symlink = Path.is_symlink

            def unchecked_for_receipts(path: Path) -> bool:
                return False if path == receipts else is_symlink(path)

            with mock.patch.object(Path, "is_symlink", autospec=True, side_effect=unchecked_for_receipts):
                with self.assertRaises(azhou_runtime_state.StateError) as refused:
                    azhou_runtime_state.state_path(root, "hub", "receipts")

            self.assertIn("changed while it was being resolved", str(refused.exception))
            self.assertEqual(0o755, stat.S_IMODE(unrelated.stat().st_mode))
            self.assertEqual(["keep.txt"], sorted(path.name for path in unrelated.iterdir()))

    @unittest.skipIf(os.name == "nt" or sys.platform not in ("darwin", "linux"), "POSIX renameat exclusive semantics")
    def test_publish_exclusive_rename_supports_relative_paths_without_dir_fd(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            (root / "src").mkdir()
            (root / "src" / "item.txt").write_text("ok\n", encoding="utf-8")
            previous = Path.cwd()
            os.chdir(root)
            try:
                azhou_runtime_state._publish_exclusive_rename("src", "dst")
                self.assertEqual("ok\n", (root / "dst" / "item.txt").read_text(encoding="utf-8"))
                (root / "other").mkdir()
                with self.assertRaises(FileExistsError):
                    azhou_runtime_state._publish_exclusive_rename("other", "dst")
            finally:
                os.chdir(previous)

    def test_apply_migration_fallback_preserves_nested_migration_receipt(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            source = root / ".legacy-state"
            nested = source / "subdir"
            nested.mkdir(parents=True)
            (source / azhou_runtime_state.MIGRATION_RECEIPT).write_text('{"root": true}\n', encoding="utf-8")
            (nested / azhou_runtime_state.MIGRATION_RECEIPT).write_text('{"nested": true}\n', encoding="utf-8")
            plan = azhou_runtime_state.plan_directory_migration(
                root,
                namespace="super-repo-pedant",
                source=".legacy-state",
                allowed_sources=(".legacy-state",),
            )
            with mock.patch.object(azhou_runtime_state, "DIR_FD_SUPPORTED", False):
                receipt = azhou_runtime_state.apply_directory_migration(plan)
            self.assertEqual("migrated", receipt["status"])
            target = Path(receipt["target"])
            self.assertEqual(
                '{"nested": true}\n',
                (target / "subdir" / azhou_runtime_state.MIGRATION_RECEIPT).read_text(encoding="utf-8"),
            )


if __name__ == "__main__":
    unittest.main()
