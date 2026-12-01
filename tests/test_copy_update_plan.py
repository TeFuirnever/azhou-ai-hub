from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

from scripts import azhou_copy_update_plan as update
from scripts import azhou_hub


@unittest.skipUnless(
    os.name == 'posix' and hasattr(os, 'O_NOFOLLOW') and hasattr(os, 'O_DIRECTORY')
    and os.open in os.supports_dir_fd and os.stat in os.supports_dir_fd
    and os.stat in os.supports_follow_symlinks and os.listdir in os.supports_fd,
    'safe directory descriptor operations are unavailable',
)
class CopyUpdatePlanTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()
        self.source = self.root / 'checkout' / 'skills' / 'example'
        self.installed = self.root / 'project' / '.agents' / 'skills' / 'example'
        self.backup = self.root / 'project' / 'backups'
        for path in (self.source, self.installed, self.backup):
            path.mkdir(parents=True)
        self.backup.chmod(0o700)
        (self.source / 'SKILL.md').write_text('new source', encoding='utf-8')
        (self.installed / 'SKILL.md').write_text('old source', encoding='utf-8')
        (self.installed / 'node_modules').mkdir()
        (self.installed / 'node_modules' / 'local.txt').write_text('user data', encoding='utf-8')

    def plan(self) -> dict[str, object]:
        return update.plan_copy_update(self.source, self.installed, self.backup)

    def test_read_only_plan_binds_all_installed_files_and_backup(self) -> None:
        before = (self.installed / 'node_modules' / 'local.txt').read_bytes()
        result = self.plan()
        self.assertEqual(str(self.backup / 'example.previous'), result['backup'])
        self.assertIn('node_modules/local.txt', {item['path'] for item in result['installed_inventory']})
        self.assertEqual(before, (self.installed / 'node_modules' / 'local.txt').read_bytes())
        self.assertEqual([], list(self.backup.iterdir()))
        self.assertEqual(result['planId'], self.plan()['planId'])

    def test_user_data_and_source_changes_invalidate_the_plan(self) -> None:
        initial = self.plan()['planId']
        (self.installed / 'node_modules' / 'local.txt').write_text('changed by user', encoding='utf-8')
        changed_user = self.plan()['planId']
        self.assertNotEqual(initial, changed_user)
        (self.source / 'SKILL.md').write_text('newer source', encoding='utf-8')
        self.assertNotEqual(changed_user, self.plan()['planId'])

    def test_existing_backup_is_never_a_valid_plan(self) -> None:
        (self.backup / 'example.previous').mkdir()
        with self.assertRaisesRegex(update.PlanError, 'backup destination already exists'):
            self.plan()
        self.assertEqual('old source', (self.installed / 'SKILL.md').read_text())

    def test_backup_symlink_is_refused_without_touching_its_target(self) -> None:
        outside = self.root / 'outside'
        outside.mkdir()
        (outside / 'keep').write_text('untouched')
        (self.backup / 'example.previous').symlink_to(outside, target_is_directory=True)
        with self.assertRaisesRegex(update.PlanError, 'backup destination already exists'):
            self.plan()
        self.assertEqual('untouched', (outside / 'keep').read_text())

    def test_backup_on_another_filesystem_is_refused(self) -> None:
        with mock.patch.object(update, '_same_filesystem', return_value=False):
            with self.assertRaisesRegex(update.PlanError, 'same filesystem'):
                self.plan()
        self.assertEqual('old source', (self.installed / 'SKILL.md').read_text())
        self.assertEqual([], list(self.backup.iterdir()))

    def test_backup_directory_must_be_private(self) -> None:
        self.backup.chmod(0o755)
        with self.assertRaisesRegex(update.PlanError, 'no group or other permissions'):
            self.plan()
        self.assertEqual('old source', (self.installed / 'SKILL.md').read_text())

    def test_receipts_are_not_adopted_or_overwritten(self) -> None:
        receipts = self.installed.parent / '.azhou' / 'hub' / 'receipts'
        receipts.mkdir(parents=True)
        receipt = receipts / 'existing.json'
        receipt.write_text('existing receipt', encoding='utf-8')
        with self.assertRaisesRegex(update.PlanError, 'ownership review'):
            self.plan()
        self.assertEqual('existing receipt', receipt.read_text())

    def test_empty_legacy_receipt_directory_is_bound_to_the_plan(self) -> None:
        before = self.plan()['planId']
        legacy = self.installed.parent / '.azhou-ai-hub' / 'receipts'
        legacy.mkdir(parents=True)
        after = self.plan()['planId']
        self.assertNotEqual(before, after)
        self.assertEqual(after, self.plan()['planId'])
        (legacy / 'other.json').write_text('existing legacy receipt')
        with self.assertRaisesRegex(update.PlanError, 'legacy receipts need individual ownership review'):
            self.plan()
        self.assertEqual('existing legacy receipt', (legacy / 'other.json').read_text())

    def test_symlinked_legacy_receipt_directory_is_not_followed(self) -> None:
        outside = self.root / 'outside-receipts'
        outside.mkdir()
        (outside / 'sentinel').write_text('untouched')
        legacy = self.installed.parent / '.azhou-ai-hub'
        legacy.symlink_to(outside, target_is_directory=True)
        with self.assertRaises(OSError):
            self.plan()
        self.assertEqual('untouched', (outside / 'sentinel').read_text())

    def test_project_mutation_lock_does_not_invalidate_preview_without_receipts(self) -> None:
        before = self.plan()['planId']
        with azhou_hub._mutation_lock(self.installed.parent):
            self.assertEqual(before, self.plan()['planId'])

    def test_receipt_created_during_planning_is_not_ignored(self) -> None:
        scan = update._inventory
        calls = 0
        receipts = self.installed.parent / '.azhou' / 'hub' / 'receipts'
        def create_receipt(fd):
            nonlocal calls
            calls += 1
            result = scan(fd)
            if calls == 1:
                receipts.mkdir(parents=True)
                (receipts / 'new.json').write_text('concurrent receipt')
            return result
        with mock.patch.object(update, '_inventory', side_effect=create_receipt):
            with self.assertRaisesRegex(update.PlanError, 'ownership review'):
                self.plan()
        self.assertEqual('concurrent receipt', (receipts / 'new.json').read_text())
        self.assertEqual('old source', (self.installed / 'SKILL.md').read_text())

    def test_nested_symlink_and_special_file_are_refused(self) -> None:
        link = self.installed / 'redirect'
        link.symlink_to(self.source, target_is_directory=True)
        with self.assertRaisesRegex(update.PlanError, 'symlink or unsupported'):
            self.plan()
        link.unlink()
        os.mkfifo(self.installed / 'fifo')
        with self.assertRaisesRegex(update.PlanError, 'symlink or unsupported'):
            self.plan()

    def test_receipt_path_symlink_is_refused(self) -> None:
        outside = self.root / 'outside'
        outside.mkdir()
        (self.installed.parent / '.azhou').symlink_to(outside, target_is_directory=True)
        with self.assertRaises(OSError):
            self.plan()
        self.assertEqual([], list(outside.iterdir()))

    def test_inventory_limits_fail_without_changing_files(self) -> None:
        with mock.patch.object(update, 'MAX_BYTES', 1):
            with self.assertRaisesRegex(update.PlanError, 'byte limit'):
                self.plan()
        self.assertEqual('old source', (self.installed / 'SKILL.md').read_text())

    def test_hard_link_to_another_file_is_not_read(self) -> None:
        private = self.root / 'outside.txt'
        private.write_text('outside synthetic content')
        os.link(private, self.installed / 'hard-link')
        with self.assertRaisesRegex(update.PlanError, 'hard-linked'):
            self.plan()
        self.assertEqual('outside synthetic content', private.read_text())

    def test_special_file_mode_is_refused_before_update(self) -> None:
        file = self.installed / 'SKILL.md'
        file.chmod(0o4755)
        if not file.stat().st_mode & 0o4000:
            self.skipTest('filesystem does not preserve the setuid bit')
        with self.assertRaisesRegex(update.PlanError, 'special file mode'):
            self.plan()
        self.assertEqual('old source', file.read_text())

    def test_file_changed_during_read_rejects_the_plan(self) -> None:
        read = os.read
        changed = False
        def change_after_read(fd, size):
            nonlocal changed
            data = read(fd, size)
            if not changed:
                changed = True
                (self.source / 'SKILL.md').write_text('changed while reading')
            return data
        with mock.patch.object(os, 'read', side_effect=change_after_read):
            with self.assertRaisesRegex(update.PlanError, 'changed during inventory'):
                self.plan()
        self.assertEqual('old source', (self.installed / 'SKILL.md').read_text())

    def test_mounted_subdirectory_is_not_traversed(self) -> None:
        original_stat = os.stat
        def mount_probe(path, *args, **kwargs):
            result = original_stat(path, *args, **kwargs)
            if path == 'node_modules':
                return SimpleNamespace(st_dev=result.st_dev + 1)
            return result
        flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
        with mock.patch.object(update, '_flags', return_value=flags), mock.patch.object(os, 'stat', side_effect=mount_probe):
            with self.assertRaisesRegex(update.PlanError, 'filesystem boundary'):
                self.plan()
        self.assertEqual('user data', (self.installed / 'node_modules' / 'local.txt').read_text())

    def test_intermediate_directory_symlink_is_refused(self) -> None:
        parent = self.root / 'redirect'
        parent.symlink_to(self.installed.parent, target_is_directory=True)
        with self.assertRaises(OSError):
            update.plan_copy_update(self.source, parent / 'example', self.backup)

    def test_parent_replacement_during_scan_is_detected(self) -> None:
        scan = update._inventory
        calls = 0
        moved = self.root / 'project' / '.agents' / 'moved-skills'
        def replace_parent(fd):
            nonlocal calls
            calls += 1
            result = scan(fd)
            if calls == 1:
                self.installed.parent.rename(moved)
                self.installed.parent.symlink_to(moved, target_is_directory=True)
            return result
        with mock.patch.object(update, '_inventory', side_effect=replace_parent):
            with self.assertRaisesRegex(update.PlanError, 'directory path changed'):
                self.plan()
        self.assertEqual('old source', (moved / 'example' / 'SKILL.md').read_text())
        self.assertEqual([], list(self.backup.iterdir()))

    def test_backup_inside_skill_root_is_refused(self) -> None:
        nested = self.installed.parent / 'backups'
        nested.mkdir()
        with self.assertRaisesRegex(update.PlanError, 'overlaps'):
            update.plan_copy_update(self.source, self.installed, nested)

    def test_physical_aliases_are_refused_even_when_names_differ(self) -> None:
        flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
        source_fd = os.open(self.source, flags)
        target_fd = os.open(self.installed.parent, flags)
        installed_fd = os.open(self.installed, flags)
        backup_fd = os.open(self.backup, flags)
        for fd in (source_fd, target_fd, installed_fd, backup_fd):
            self.addCleanup(os.close, fd)
        self.assertFalse(update._physical_overlap([source_fd], [target_fd, installed_fd], [backup_fd]))
        self.assertTrue(update._physical_overlap([source_fd], [target_fd, source_fd], [backup_fd]))
        self.assertTrue(update._physical_overlap([source_fd], [target_fd, installed_fd], [target_fd]))

    def test_project_local_walk_does_not_require_opening_system_root(self) -> None:
        repo = Path(__file__).resolve().parents[1]
        program = '''
import os, sys
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, sys.argv[1])
from scripts import azhou_copy_update_plan as plan
real_open = os.open
def deny_root(path, *args, **kwargs):
    if path == '/':
        raise PermissionError('synthetic root denial')
    return real_open(path, *args, **kwargs)
flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
with patch.object(plan, '_flags', return_value=flags), patch.object(os, 'open', side_effect=deny_root):
    plan.plan_copy_update(*(Path(x) for x in sys.argv[2:]))
'''
        command = [sys.executable, '-c', program, str(repo), str(self.source), str(self.installed), str(self.backup)]
        local = subprocess.run(command, cwd=self.root, capture_output=True, text=True, encoding='utf-8')
        self.assertEqual(0, local.returncode, local.stderr)
        outside = subprocess.run(command, cwd=self.root / 'project', capture_output=True, text=True, encoding='utf-8')
        self.assertNotEqual(0, outside.returncode)
        self.assertIn('synthetic root denial', outside.stderr)

    def test_project_local_walk_rejects_moved_working_directory(self) -> None:
        repo = Path(__file__).resolve().parents[1]
        program = '''
import os, sys
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, sys.argv[1])
from scripts import azhou_copy_update_plan as plan
workspace = Path.cwd()
moved = workspace.with_name(workspace.name + '-moved')
scan = plan._inventory
calls = 0
def move_workspace(fd):
    global calls
    calls += 1
    result = scan(fd)
    if calls == 1:
        workspace.rename(moved)
        workspace.symlink_to(moved, target_is_directory=True)
    return result
try:
    with patch.object(plan, '_inventory', side_effect=move_workspace):
        try:
            plan.plan_copy_update(*(Path(x) for x in sys.argv[2:]))
        except plan.PlanError as exc:
            assert 'directory path changed' in str(exc), str(exc)
        else:
            raise AssertionError('moved workspace was accepted')
finally:
    if workspace.is_symlink():
        workspace.unlink()
        moved.rename(workspace)
'''
        command = [sys.executable, '-c', program, str(repo), str(self.source), str(self.installed), str(self.backup)]
        result = subprocess.run(command, cwd=self.root, capture_output=True, text=True, encoding='utf-8')
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual('old source', (self.installed / 'SKILL.md').read_text())


if __name__ == '__main__':
    unittest.main()
