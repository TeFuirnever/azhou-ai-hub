from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile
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
class CopyUpdateExecutionTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()
        self.source = self.root / 'checkout' / 'sample'
        self.installed = self.root / 'project' / '.agents' / 'skills' / 'sample'
        self.backups = self.root / 'project' / 'backups'
        for path in (self.source, self.installed, self.backups):
            path.mkdir(parents=True)
        self.backups.chmod(0o700)
        (self.source / 'SKILL.md').write_text('new source')
        (self.installed / 'SKILL.md').write_text('old source')
        (self.installed / 'user-file').write_text('preserve user data')
        self.plan = planning.plan_copy_update(self.source, self.installed, self.backups)
        self.lock = update.UpdateLock(self.installed.parent)
        self.lock.acquire()
        self.addCleanup(self.lock.close)
        self.assertEqual(self.plan['planId'], planning.plan_copy_update(self.source, self.installed, self.backups)['planId'])

    def run_update(self) -> dict[str, object]:
        return update.execute_plan(self.plan, frozenset(azhou_hub.IGNORED_PACKAGE_PARTS))

    def events(self, result: dict[str, object]) -> list[str]:
        path = Path(str(result.get('expected_recovery_record') or result['recovery_record']))
        return [json.loads(line)['event'] for line in path.read_text().splitlines()]

    def test_existing_recovery_record_is_not_overwritten(self) -> None:
        record = self.backups / f"sample.update-{self.plan['planId'][:16]}.jsonl"
        record.write_text('foreign')
        result = self.run_update()
        self.assertEqual('fail', result['status'])
        self.assertIn('recovery record already exists', result['error'])
        self.assertEqual('foreign', record.read_text())
        self.assertEqual('preserve user data', (self.installed / 'user-file').read_text())
        self.assertFalse((self.backups / 'sample.previous').exists())

    def test_backup_collision_after_staging_keeps_both_copies(self) -> None:
        rename = update.rename_exclusive_at
        calls = 0
        def create_backup_then_move(source_fd, source_name, target_fd, target_name):
            nonlocal calls
            calls += 1
            if calls == 1:
                os.mkdir(target_name, dir_fd=target_fd)
            return rename(source_fd, source_name, target_fd, target_name)
        with mock.patch.object(update, 'rename_exclusive_at', side_effect=create_backup_then_move):
            result = self.run_update()
        self.assertEqual('partial', result['status'])
        self.assertIsNone(result['applied'])
        self.assertEqual('preserve user data', (self.installed / 'user-file').read_text())
        self.assertTrue((self.backups / 'sample.previous').is_dir())
        self.assertTrue(Path(str(result['expected_stage'])).is_dir())
        self.assertEqual(['prepared', 'staged', 'partial'], self.events(result))

    def test_competing_new_target_is_preserved_after_backup(self) -> None:
        rename = update.rename_exclusive_at
        calls = 0
        def create_target_after_backup(source_fd, source_name, target_fd, target_name):
            nonlocal calls
            calls += 1
            rename(source_fd, source_name, target_fd, target_name)
            if calls == 1:
                self.installed.mkdir()
                (self.installed / 'foreign').write_text('other process')
        with mock.patch.object(update, 'rename_exclusive_at', side_effect=create_target_after_backup):
            result = self.run_update()
        self.assertEqual('partial', result['status'])
        self.assertEqual('other process', (self.installed / 'foreign').read_text())
        self.assertEqual('preserve user data', (self.backups / 'sample.previous' / 'user-file').read_text())
        self.assertTrue(Path(str(result['expected_stage'])).is_dir())
        self.assertEqual(['prepared', 'staged', 'backup-moved', 'partial'], self.events(result))

    def test_changed_source_after_staging_stops_before_moving_old_copy(self) -> None:
        stage = update.stage_copy
        def change_source_after_staging(*args):
            result = stage(*args)
            (self.source / 'SKILL.md').write_text('changed while staging')
            return result
        with mock.patch.object(update, 'stage_copy', side_effect=change_source_after_staging):
            result = self.run_update()
        self.assertEqual('partial', result['status'])
        self.assertEqual('preserve user data', (self.installed / 'user-file').read_text())
        self.assertFalse((self.backups / 'sample.previous').exists())
        self.assertTrue(Path(str(result['expected_stage'])).is_dir())
        self.assertEqual(['prepared', 'staged', 'partial'], self.events(result))

    def test_backup_permissions_changed_after_staging_stop_before_move(self) -> None:
        stage = update.stage_copy
        def change_backup_after_staging(*args):
            result = stage(*args)
            self.backups.chmod(0o755)
            return result
        with mock.patch.object(update, 'stage_copy', side_effect=change_backup_after_staging):
            result = self.run_update()
        self.assertEqual('partial', result['status'])
        self.assertEqual('preserve user data', (self.installed / 'user-file').read_text())
        self.assertFalse((self.backups / 'sample.previous').exists())
        self.assertTrue(Path(str(result['expected_stage'])).is_dir())
        self.assertEqual(['prepared', 'staged', 'partial'], self.events(result))

    def test_recovery_write_failure_after_backup_retains_original(self) -> None:
        append = update.RecoveryJournal.append
        def fail_backup_event(journal, record):
            if record.get('event') == 'backup-moved':
                raise update.JournalError('synthetic failure')
            return append(journal, record)
        with mock.patch.object(update.RecoveryJournal, 'append', new=fail_backup_event):
            result = self.run_update()
        self.assertEqual('partial', result['status'])
        self.assertFalse(self.installed.exists())
        self.assertEqual('preserve user data', (self.backups / 'sample.previous' / 'user-file').read_text())
        self.assertTrue(Path(str(result['expected_stage'])).is_dir())
        self.assertEqual(['prepared', 'staged', 'partial'], self.events(result))

    def test_record_creation_and_close_failure_reports_partial(self) -> None:
        close = update.RecoveryJournal.close

        def close_then_fail(journal):
            close(journal)
            raise OSError('synthetic close failure')

        with mock.patch.object(update.RecoveryJournal, 'append', side_effect=update.JournalError('synthetic write failure')):
            with mock.patch.object(update.RecoveryJournal, 'close', new=close_then_fail):
                result = self.run_update()
        self.assertEqual('partial', result['status'])
        self.assertIsNone(result['applied'])
        self.assertTrue(Path(str(result['expected_recovery_record'])).is_file())
        self.assertEqual('preserve user data', (self.installed / 'user-file').read_text())
        self.assertFalse((self.backups / 'sample.previous').exists())

    def test_receipt_created_after_backup_stops_before_publication(self) -> None:
        rename = update.rename_exclusive_at
        calls = 0
        receipts = self.installed.parent / '.azhou' / 'hub' / 'receipts'
        def create_receipt_after_backup(source_fd, source_name, target_fd, target_name):
            nonlocal calls
            calls += 1
            rename(source_fd, source_name, target_fd, target_name)
            if calls == 1:
                receipts.mkdir()
                (receipts / 'other.json').write_text('concurrent receipt')
        with mock.patch.object(update, 'rename_exclusive_at', side_effect=create_receipt_after_backup):
            result = self.run_update()
        self.assertEqual('partial', result['status'])
        self.assertFalse(self.installed.exists())
        self.assertEqual('concurrent receipt', (receipts / 'other.json').read_text())
        self.assertEqual('preserve user data', (self.backups / 'sample.previous' / 'user-file').read_text())
        self.assertTrue(Path(str(result['expected_stage'])).is_dir())
        self.assertEqual(['prepared', 'staged', 'backup-moved', 'partial'], self.events(result))

    def test_legacy_receipt_created_after_staging_stops_before_backup(self) -> None:
        stage = update.stage_copy
        receipts = self.installed.parent / '.azhou-ai-hub' / 'receipts'

        def create_legacy_after_staging(*args):
            result = stage(*args)
            receipts.mkdir(parents=True)
            (receipts / 'other.json').write_text('concurrent legacy receipt')
            return result

        with mock.patch.object(update, 'stage_copy', side_effect=create_legacy_after_staging):
            result = self.run_update()
        self.assertEqual('partial', result['status'])
        self.assertEqual('preserve user data', (self.installed / 'user-file').read_text())
        self.assertEqual('concurrent legacy receipt', (receipts / 'other.json').read_text())
        self.assertFalse((self.backups / 'sample.previous').exists())
        self.assertTrue(Path(str(result['expected_stage'])).is_dir())
        self.assertEqual(['prepared', 'staged', 'partial'], self.events(result))

    def test_legacy_receipt_created_after_backup_stops_before_publication(self) -> None:
        rename = update.rename_exclusive_at
        receipts = self.installed.parent / '.azhou-ai-hub' / 'receipts'

        def create_legacy_after_backup(source_fd, source_name, target_fd, target_name):
            rename(source_fd, source_name, target_fd, target_name)
            receipts.mkdir(parents=True)
            (receipts / 'other.json').write_text('concurrent legacy receipt')

        with mock.patch.object(update, 'rename_exclusive_at', side_effect=create_legacy_after_backup):
            result = self.run_update()
        self.assertEqual('partial', result['status'])
        self.assertFalse(self.installed.exists())
        self.assertEqual('concurrent legacy receipt', (receipts / 'other.json').read_text())
        self.assertEqual('preserve user data', (self.backups / 'sample.previous' / 'user-file').read_text())
        self.assertTrue(Path(str(result['expected_stage'])).is_dir())
        self.assertEqual(['prepared', 'staged', 'backup-moved', 'partial'], self.events(result))

    def test_parent_replaced_during_backup_is_reported_as_partial(self) -> None:
        rename = update.rename_exclusive_at
        target = self.installed.parent
        moved = target.with_name('moved-skills')
        calls = 0
        def move_parent_during_backup(source_fd, source_name, target_fd, target_name):
            nonlocal calls
            calls += 1
            rename(source_fd, source_name, target_fd, target_name)
            if calls == 1:
                target.rename(moved)
                target.mkdir()
                (target / 'sentinel').write_text('foreign')
        with mock.patch.object(update, 'rename_exclusive_at', side_effect=move_parent_during_backup):
            result = self.run_update()
        self.assertEqual('partial', result['status'])
        self.assertEqual('foreign', (target / 'sentinel').read_text())
        self.assertEqual('preserve user data', (self.backups / 'sample.previous' / 'user-file').read_text())
        self.assertTrue(any(p.name.startswith('.sample.stage-') for p in moved.iterdir()))
        self.assertIn('Paths may have moved', result['next_action'])
        self.assertFalse(self.lock.close())


if __name__ == '__main__':
    unittest.main()
