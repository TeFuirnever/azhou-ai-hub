from __future__ import annotations

import os
import errno
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

from scripts import azhou_copy_update_apply as update
from scripts import azhou_copy_update_plan as planning
from scripts import azhou_hub


@unittest.skipUnless(
    os.name == 'posix' and hasattr(os, 'O_NOFOLLOW') and hasattr(os, 'O_DIRECTORY')
    and os.open in os.supports_dir_fd and os.stat in os.supports_dir_fd
    and os.stat in os.supports_follow_symlinks and os.listdir in os.supports_fd,
    'safe directory descriptor operations are unavailable',
)
class CopyUpdateStageTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()
        self.source = self.root / 'source'
        self.target = self.root / 'target'
        self.source.mkdir()
        self.target.mkdir()
        (self.source / 'SKILL.md').write_text('new source', encoding='utf-8')
        (self.source / 'bin').mkdir()
        binary = self.source / 'bin' / 'tool'
        binary.write_text('synthetic script', encoding='utf-8')
        binary.chmod(0o755)
        (self.source / 'node_modules').mkdir()
        (self.source / 'node_modules' / 'dependency').write_text('not packaged')
        (self.target / 'sample').mkdir()
        (self.target / 'sample' / 'local.txt').write_text('keep user data')
        self.source_fd = os.open(self.source, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        self.target_fd = os.open(self.target, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        self.addCleanup(os.close, self.source_fd)
        self.addCleanup(os.close, self.target_fd)
        self.inventory = planning._inventory(self.source_fd)

    def stage(self) -> dict[str, object]:
        return update.stage_copy(self.source_fd, self.target_fd, '.sample-stage', self.inventory, frozenset(azhou_hub.IGNORED_PACKAGE_PARTS))

    def test_stage_matches_installable_package_and_preserves_old_copy(self) -> None:
        stage_result = self.stage()
        stage = self.target / '.sample-stage'
        self.assertEqual(stage_result['identity'], planning._identity(stage.stat()))
        self.assertEqual(azhou_hub.package_digest(self.source), azhou_hub.package_digest(stage))
        self.assertTrue((stage / 'bin' / 'tool').stat().st_mode & 0o111)
        self.assertFalse((stage / 'node_modules').exists())
        self.assertEqual('keep user data', (self.target / 'sample' / 'local.txt').read_text())

    def test_existing_stage_is_never_replaced(self) -> None:
        stage = self.target / '.sample-stage'
        stage.mkdir()
        (stage / 'sentinel').write_text('foreign')
        with self.assertRaises(FileExistsError):
            self.stage()
        self.assertEqual('foreign', (stage / 'sentinel').read_text())
        self.assertEqual('keep user data', (self.target / 'sample' / 'local.txt').read_text())

    def test_stage_replaced_before_open_is_not_written(self) -> None:
        real_open = os.open
        detached = self.root / 'detached-stage'
        def replace_stage(path, *args, **kwargs):
            if path == '.sample-stage':
                (self.target / '.sample-stage').rename(detached)
                (self.target / '.sample-stage').mkdir()
                (self.target / '.sample-stage' / 'sentinel').write_text('foreign')
            return real_open(path, *args, **kwargs)
        flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
        with mock.patch.object(planning, '_flags', return_value=flags), mock.patch.object(os, 'open', side_effect=replace_stage):
            with self.assertRaisesRegex(planning.PlanError, 'stage changed'):
                self.stage()
        self.assertEqual(['sentinel'], [p.name for p in (self.target / '.sample-stage').iterdir()])
        self.assertEqual('foreign', (self.target / '.sample-stage' / 'sentinel').read_text())
        self.assertTrue(detached.is_dir())
        self.assertEqual('keep user data', (self.target / 'sample' / 'local.txt').read_text())

    def test_nested_stage_directory_replaced_before_open_is_not_written(self) -> None:
        real_open = os.open
        directory = self.target / '.sample-stage' / 'bin'
        detached = self.root / 'detached-bin'
        def replace_directory(name, *args, **kwargs):
            if name == 'bin' and directory.exists() and not detached.exists():
                directory.rename(detached)
                directory.mkdir()
                (directory / 'sentinel').write_text('foreign')
            return real_open(name, *args, **kwargs)
        flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
        with mock.patch.object(planning, '_flags', return_value=flags), mock.patch.object(os, 'open', side_effect=replace_directory):
            with self.assertRaisesRegex(planning.PlanError, 'staging directory changed'):
                self.stage()
        self.assertEqual(['sentinel'], [p.name for p in directory.iterdir()])
        self.assertEqual('foreign', (directory / 'sentinel').read_text())
        self.assertEqual('keep user data', (self.target / 'sample' / 'local.txt').read_text())

    def test_source_drift_leaves_stage_and_old_copy_for_inspection(self) -> None:
        (self.source / 'SKILL.md').write_text('changed after preview')
        with self.assertRaisesRegex(planning.PlanError, 'source file changed'):
            self.stage()
        self.assertTrue((self.target / '.sample-stage').is_dir())
        self.assertEqual('keep user data', (self.target / 'sample' / 'local.txt').read_text())

    def test_replaced_staged_file_is_not_accepted_even_with_same_bytes(self) -> None:
        inspect = planning._inventory
        detached = self.root / 'detached-file'
        def replace_before_inspection(fd):
            stage_file = self.target / '.sample-stage' / 'SKILL.md'
            stage_file.rename(detached)
            stage_file.write_text('new source')
            return inspect(fd)
        with mock.patch.object(planning, '_inventory', side_effect=replace_before_inspection):
            with self.assertRaisesRegex(planning.PlanError, 'staged copy changed'):
                self.stage()
        self.assertEqual('new source', detached.read_text())
        self.assertEqual('keep user data', (self.target / 'sample' / 'local.txt').read_text())

    def test_staged_file_permissions_cannot_drift_before_publication(self) -> None:
        inspect = planning._inventory
        def change_mode_before_inspection(fd):
            (self.target / '.sample-stage' / 'SKILL.md').chmod(0o666)
            return inspect(fd)
        with mock.patch.object(planning, '_inventory', side_effect=change_mode_before_inspection):
            with self.assertRaisesRegex(planning.PlanError, 'staged copy changed'):
                self.stage()
        self.assertEqual('keep user data', (self.target / 'sample' / 'local.txt').read_text())

    def test_backup_move_preserves_original_and_refuses_collision(self) -> None:
        backup = self.root / 'backup'
        backup.mkdir()
        backup_fd = os.open(backup, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        self.addCleanup(os.close, backup_fd)
        (backup / 'sample').mkdir()
        (backup / 'sample' / 'sentinel').write_text('foreign')
        with self.assertRaises(OSError):
            update.rename_exclusive_at(self.target_fd, 'sample', backup_fd, 'sample')
        self.assertEqual('foreign', (backup / 'sample' / 'sentinel').read_text())
        self.assertEqual('keep user data', (self.target / 'sample' / 'local.txt').read_text())
        os.rename(backup / 'sample', backup / 'occupied')
        original_inode = (self.target / 'sample').stat().st_ino
        update.rename_exclusive_at(self.target_fd, 'sample', backup_fd, 'sample')
        self.assertEqual(original_inode, (backup / 'sample').stat().st_ino)
        self.assertEqual('keep user data', (backup / 'sample' / 'local.txt').read_text())
        self.assertFalse((self.target / 'sample').exists())

    def test_unavailable_exclusive_rename_fails_without_moving(self) -> None:
        with mock.patch.object(update.ctypes, 'CDLL', return_value=SimpleNamespace()):
            with self.assertRaises(OSError) as caught:
                update.rename_exclusive_at(self.target_fd, 'sample', self.target_fd, 'backup')
        self.assertEqual(errno.ENOTSUP, caught.exception.errno)
        self.assertEqual('keep user data', (self.target / 'sample' / 'local.txt').read_text())


if __name__ == '__main__':
    unittest.main()
