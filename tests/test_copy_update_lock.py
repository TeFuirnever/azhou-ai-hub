from __future__ import annotations

import os
from pathlib import Path
import json
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from scripts import azhou_copy_update_apply as update
from scripts import azhou_hub


@unittest.skipUnless(
    os.name == 'posix' and hasattr(os, 'O_NOFOLLOW') and hasattr(os, 'O_DIRECTORY')
    and os.open in os.supports_dir_fd and os.stat in os.supports_dir_fd
    and os.stat in os.supports_follow_symlinks and os.listdir in os.supports_fd,
    'safe directory descriptor operations are unavailable',
)
class CopyUpdateLockTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()
        self.target = self.root / 'skills'
        self.target.mkdir()

    def test_existing_foundation_lock_blocks_update_lock(self) -> None:
        with azhou_hub._mutation_lock(self.target):
            lock = update.UpdateLock(self.target)
            with self.assertRaisesRegex(update.planning.PlanError, 'lock already exists'):
                lock.acquire()
            self.assertTrue((self.target / '.azhou/hub/mutation.lock').is_dir())
        self.assertFalse((self.target / '.azhou/hub/mutation.lock').exists())

    def test_update_lock_blocks_existing_foundation_mutations(self) -> None:
        lock = update.UpdateLock(self.target)
        lock.acquire()
        self.addCleanup(lock.close)
        with self.assertRaises(azhou_hub.PackageError):
            with azhou_hub._mutation_lock(self.target):
                self.fail('conflicting Foundation operation acquired the lock')
        self.assertTrue((self.target / '.azhou/hub/mutation.lock').is_dir())

    def test_symlinked_target_is_refused_without_creating_a_lock(self) -> None:
        link = self.root / 'link'
        link.symlink_to(self.target, target_is_directory=True)
        lock = update.UpdateLock(link)
        with self.assertRaises(OSError):
            lock.acquire()
        self.assertFalse((self.target / '.azhou').exists())

    def test_replaced_lock_is_not_removed(self) -> None:
        lock = update.UpdateLock(self.target)
        lock.acquire()
        path = self.target / '.azhou/hub/mutation.lock'
        moved = path.with_name('original-lock')
        path.rename(moved)
        path.mkdir()
        (path / 'sentinel').write_text('foreign')
        self.assertFalse(lock.close())
        self.assertEqual('foreign', (path / 'sentinel').read_text())
        self.assertTrue(moved.is_dir())

    def test_lock_replaced_before_open_is_not_removed(self) -> None:
        real_open = os.open
        path = self.target / '.azhou/hub/mutation.lock'
        original = path.with_name('original-lock')
        def replace_lock(name, *args, **kwargs):
            if name == 'mutation.lock':
                path.rename(original)
                path.mkdir()
            return real_open(name, *args, **kwargs)
        flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
        lock = update.UpdateLock(self.target)
        with mock.patch.object(update.planning, '_flags', return_value=flags), mock.patch.object(os, 'open', side_effect=replace_lock):
            with self.assertRaises(update.UpdateLockError):
                lock.acquire()
        self.assertTrue(path.is_dir())
        self.assertTrue(original.is_dir())

    def test_unverifiable_created_lock_is_reported_and_preserved(self) -> None:
        real_open = os.open
        def deny_lock(path, *args, **kwargs):
            if path == 'mutation.lock':
                raise PermissionError('synthetic denial')
            return real_open(path, *args, **kwargs)
        flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
        lock = update.UpdateLock(self.target)
        with mock.patch.object(update.planning, '_flags', return_value=flags), mock.patch.object(os, 'open', side_effect=deny_lock):
            with self.assertRaisesRegex(update.UpdateLockError, 'may remain'):
                lock.acquire()
        self.assertTrue((self.target / '.azhou/hub/mutation.lock').is_dir())

    def test_moved_state_parent_during_lock_setup_is_reported(self) -> None:
        mkdir = os.mkdir
        state = self.target / '.azhou'
        moved = self.root / 'moved-state'
        def move_state_after_create(path, *args, **kwargs):
            result = mkdir(path, *args, **kwargs)
            if path == 'hub':
                state.rename(moved)
                state.symlink_to(moved, target_is_directory=True)
            return result
        lock = update.UpdateLock(self.target)
        with mock.patch.object(os, 'mkdir', side_effect=move_state_after_create):
            with self.assertRaisesRegex(update.UpdateLockError, 'have moved'):
                lock.acquire()
        self.assertTrue((moved / 'hub').is_dir())
        self.assertFalse((moved / 'hub' / 'mutation.lock').exists())

    def test_new_state_directory_replaced_before_open_is_not_written(self) -> None:
        real_open = os.open
        state = self.target / '.azhou'
        original = self.root / 'original-state'
        def replace_state(name, *args, **kwargs):
            if name == '.azhou':
                state.rename(original)
                state.mkdir()
                (state / 'sentinel').write_text('foreign')
            return real_open(name, *args, **kwargs)
        flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
        lock = update.UpdateLock(self.target)
        with mock.patch.object(update.planning, '_flags', return_value=flags), mock.patch.object(os, 'open', side_effect=replace_state):
            with self.assertRaises(update.UpdateLockError):
                lock.acquire()
        self.assertEqual(['sentinel'], [p.name for p in state.iterdir()])
        self.assertEqual('foreign', (state / 'sentinel').read_text())
        self.assertTrue(original.is_dir())

    def test_replaced_parent_is_not_followed_or_cleaned(self) -> None:
        lock = update.UpdateLock(self.target)
        lock.acquire()
        moved = self.root / 'moved'
        self.target.rename(moved)
        self.target.mkdir()
        sentinel = self.target / 'sentinel'
        sentinel.write_text('foreign')
        self.assertFalse(lock.close())
        self.assertEqual('foreign', sentinel.read_text())
        self.assertTrue((moved / '.azhou/hub/mutation.lock').is_dir())

    def test_other_process_observes_lock_and_can_acquire_after_release(self) -> None:
        lock = update.UpdateLock(self.target)
        lock.acquire()
        self.addCleanup(lock.close)
        program = '''
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from scripts.azhou_copy_update_apply import UpdateLock
from scripts.azhou_copy_update_plan import PlanError
lock = UpdateLock(Path(sys.argv[2]))
try:
    lock.acquire()
except PlanError:
    print('busy')
else:
    print('acquired' if lock.close() else 'partial')
'''
        command = [sys.executable, '-c', program, str(Path(__file__).resolve().parents[1]), str(self.target)]
        blocked = subprocess.run(command, capture_output=True, text=True, encoding='utf-8', timeout=10)
        self.assertEqual(0, blocked.returncode, blocked.stderr)
        self.assertEqual('busy', blocked.stdout.strip())
        self.assertTrue(lock.close())
        acquired = subprocess.run(command, capture_output=True, text=True, encoding='utf-8', timeout=10)
        self.assertEqual(0, acquired.returncode, acquired.stderr)
        self.assertEqual('acquired', acquired.stdout.strip())

    def test_recovery_record_is_private_and_never_replaces_an_existing_file(self) -> None:
        directory_fd = os.open(self.root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        self.addCleanup(os.close, directory_fd)
        journal = update.RecoveryJournal(directory_fd, 'recovery.jsonl', {'event': 'prepared'})
        self.addCleanup(journal.close)
        journal.append({'event': 'backup-moved'})
        path = self.root / 'recovery.jsonl'
        self.assertEqual(0o600, stat.S_IMODE(path.stat().st_mode))
        self.assertEqual(['prepared', 'backup-moved'], [json.loads(line)['event'] for line in path.read_text().splitlines()])
        original = path.read_bytes()
        with self.assertRaises(FileExistsError):
            update.RecoveryJournal(directory_fd, 'recovery.jsonl', {'event': 'another'})
        self.assertEqual(original, path.read_bytes())

    def test_replaced_recovery_record_is_preserved_without_append(self) -> None:
        directory_fd = os.open(self.root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        self.addCleanup(os.close, directory_fd)
        journal = update.RecoveryJournal(directory_fd, 'recovery.jsonl', {'event': 'prepared'})
        self.addCleanup(journal.close)
        record = self.root / 'recovery.jsonl'
        record.rename(self.root / 'original.jsonl')
        record.write_text('foreign')
        with self.assertRaisesRegex(update.JournalError, 'changed'):
            journal.append({'event': 'backup-moved'})
        self.assertEqual('foreign', record.read_text())
        self.assertEqual('prepared', json.loads((self.root / 'original.jsonl').read_text())['event'])

    def test_failed_record_write_leaves_existing_evidence_for_inspection(self) -> None:
        directory_fd = os.open(self.root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        self.addCleanup(os.close, directory_fd)
        with mock.patch.object(os, 'fsync', side_effect=OSError('synthetic fsync failure')):
            with self.assertRaisesRegex(update.JournalError, 'was created'):
                update.RecoveryJournal(directory_fd, 'recovery.jsonl', {'event': 'prepared'})
        self.assertTrue((self.root / 'recovery.jsonl').is_file())

    def test_record_close_attempts_both_descriptors_when_one_fails(self) -> None:
        directory_fd = os.open(self.root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        self.addCleanup(os.close, directory_fd)
        journal = update.RecoveryJournal(directory_fd, 'recovery.jsonl', {'event': 'prepared'})
        file_fd, owned_directory_fd = journal.fd, journal.directory_fd
        real_close = os.close
        closed = []

        def close_then_fail(fd):
            real_close(fd)
            closed.append(fd)
            if fd == file_fd:
                raise OSError('synthetic close failure')

        with mock.patch.object(os, 'close', side_effect=close_then_fail):
            with self.assertRaisesRegex(OSError, 'synthetic close failure'):
                journal.close()
        self.assertEqual([file_fd, owned_directory_fd], closed)
        journal.close()


if __name__ == '__main__':
    unittest.main()
