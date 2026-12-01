"""Descriptor-anchored operations for an experimental project-copy update.

The caller authorizes the source and target; existing copies are not adopted.
"""
from __future__ import annotations

import ctypes
import errno
import hashlib
import json
import os
from pathlib import Path
import stat
import sys
try:
    from . import azhou_copy_update_plan as planning
except ImportError:
    import azhou_copy_update_plan as planning


class UpdateLockError(planning.PlanError):
    """A created lock could not be verified and may need inspection."""


class JournalError(planning.PlanError):
    """A recovery record may need manual inspection."""


class RecoveryJournal:
    """Retain an exclusive append-only local recovery record."""

    def __init__(self, directory_fd: int, name: str, prepared: dict[str, object]) -> None:
        if not name or name in {'.', '..'} or '/' in name or '\x00' in name:
            raise planning.PlanError('invalid recovery record name')
        self.directory_fd = os.dup(directory_fd)
        self.name = name
        self.fd: int | None = None
        self._content = b''
        try:
            self.fd = os.open(name, os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_APPEND | os.O_NOFOLLOW, 0o600, dir_fd=self.directory_fd)
            os.fchmod(self.fd, 0o600)
            self._last = planning._version(os.fstat(self.fd))
            self.append(prepared)
            os.fsync(self.directory_fd)
        except Exception as exc:
            created = self.fd is not None
            try:
                self.close()
            except Exception:
                if not created:
                    raise
            if created:
                raise JournalError('recovery record was created but could not be verified; inspect it before retrying') from exc
            raise

    def append(self, record: dict[str, object]) -> None:
        if self.fd is None:
            raise JournalError('recovery record is closed')
        try:
            entry = os.stat(self.name, dir_fd=self.directory_fd, follow_symlinks=False)
            opened = os.fstat(self.fd)
            if not stat.S_ISREG(entry.st_mode) or entry.st_nlink != 1 or planning._version(entry) != self._last or planning._version(opened) != self._last:
                raise JournalError('recovery record changed; inspect it before retrying')
            payload = json.dumps(record, ensure_ascii=True, sort_keys=True, separators=(',', ':')).encode('utf-8') + b'\n'
            expected = self._content + payload
            if len(expected) > 1024 * 1024:
                raise JournalError('recovery record size limit exceeded')
            offset = 0
            while offset < len(payload):
                written = os.write(self.fd, payload[offset:])
                if written <= 0:
                    raise OSError('short recovery record write')
                offset += written
            os.fsync(self.fd)
            opened = os.fstat(self.fd)
            os.lseek(self.fd, 0, os.SEEK_SET)
            content = bytearray()
            while chunk := os.read(self.fd, 64 * 1024):
                content.extend(chunk)
                if len(content) > len(expected):
                    raise JournalError('recovery record changed during write; inspect it before retrying')
            if bytes(content) != expected:
                raise JournalError('recovery record changed during write; inspect it before retrying')
            entry = os.stat(self.name, dir_fd=self.directory_fd, follow_symlinks=False)
            if planning._version(entry) != planning._version(opened) or planning._version(os.fstat(self.fd)) != planning._version(opened) or opened.st_size != len(expected):
                raise JournalError('recovery record changed during write; inspect it before retrying')
            self._last = planning._version(opened)
            self._content = expected
        except OSError as exc:
            raise JournalError('recovery record write failed; inspect it before retrying') from exc

    def close(self) -> None:
        error: OSError | None = None
        for attribute in ('fd', 'directory_fd'):
            descriptor = getattr(self, attribute)
            setattr(self, attribute, None)
            if descriptor is not None:
                try:
                    os.close(descriptor)
                except OSError as exc:
                    if error is None:
                        error = exc
        if error is not None:
            raise error


class UpdateLock:
    """Coordinate with Foundation's target lock without following path symlinks."""

    def __init__(self, target: Path) -> None:
        self.target = target
        self._walk = None
        self._target_fds: list[int] = []
        self._target_names: list[str] = []
        self._anchor: Path | None = None
        self._state_fds: list[int] = []
        self._lock_identity: list[int] | None = None
        self._created = False
        self._state_created = False
        self._pending_created = False

    def acquire(self) -> None:
        if self._walk is not None:
            raise planning.PlanError('update lock is already open')
        self._walk = planning._walk(self.target)
        try:
            self._target_fds, self._target_names, self._anchor = self._walk.__enter__()
            current = self._target_fds[-1]
            for name in ('.azhou', 'hub'):
                if not self._state_bound():
                    raise planning.PlanError('update lock parent changed during opening')
                created_state = None
                try:
                    os.mkdir(name, mode=0o700, dir_fd=current)
                    self._state_created = True
                    self._pending_created = True
                    created_state = os.stat(name, dir_fd=current, follow_symlinks=False)
                    if not stat.S_ISDIR(created_state.st_mode):
                        raise planning.PlanError('update lock state changed before opening')
                except FileExistsError:
                    pass
                fd = os.open(name, planning._flags(), dir_fd=current)
                self._state_fds.append(fd)
                if created_state is not None and planning._identity(os.fstat(fd)) != planning._identity(created_state):
                    raise planning.PlanError('update lock state changed before opening')
                self._pending_created = False
                current = fd
            if not self._bound():
                raise planning.PlanError('update lock parent changed during opening')
            try:
                os.mkdir('mutation.lock', mode=0o700, dir_fd=current)
            except FileExistsError as exc:
                raise planning.PlanError('project mutation lock already exists; inspect its owner before retrying') from exc
            self._created = True
            created_lock = os.stat('mutation.lock', dir_fd=current, follow_symlinks=False)
            self._lock_identity = planning._identity(created_lock)
            if not stat.S_ISDIR(created_lock.st_mode):
                raise planning.PlanError('update lock changed before opening')
            lock_fd = os.open('mutation.lock', planning._flags(), dir_fd=current)
            self._state_fds.append(lock_fd)
            if planning._identity(os.fstat(lock_fd)) != self._lock_identity:
                raise planning.PlanError('update lock changed before opening')
            if not self._bound(include_lock=True):
                raise planning.PlanError('update lock changed during acquisition')
        except Exception as exc:
            unverified_state = self._pending_created or (self._state_created and not self._state_bound())
            if not self.close() or unverified_state:
                raise UpdateLockError('update lock or its state directories may remain or have moved; inspect the target before retrying') from exc
            raise

    def _state_bound(self) -> bool:
        if not self._target_fds or not planning._bound(self._target_fds, self._target_names, self._anchor):
            return False
        names = ['.azhou', 'hub', 'mutation.lock'][:len(self._state_fds)]
        return planning._bound([self._target_fds[-1], *self._state_fds], names)

    def _bound(self, *, include_lock: bool = False) -> bool:
        if not self._target_fds or not planning._bound(self._target_fds, self._target_names, self._anchor):
            return False
        suffix = ['.azhou', 'hub'] + (['mutation.lock'] if include_lock else [])
        return planning._bound([self._target_fds[-1], *self._state_fds[:len(suffix)]], suffix)

    def close(self) -> bool:
        removed = not self._created
        try:
            if self._lock_identity is not None and self._bound(include_lock=True):
                try:
                    current = os.stat('mutation.lock', dir_fd=self._state_fds[-2], follow_symlinks=False)
                    if planning._identity(current) == self._lock_identity:
                        os.rmdir('mutation.lock', dir_fd=self._state_fds[-2])
                        removed = True
                except OSError:
                    pass
        finally:
            for fd in reversed(self._state_fds):
                os.close(fd)
            self._state_fds = []
            if self._walk is not None:
                self._walk.__exit__(None, None, None)
            self._walk = None
            self._target_fds = []
            self._target_names = []
            self._lock_identity = None
            self._created = False
            self._state_created = False
            self._pending_created = False
        return removed


def _open_descendant(root_fd: int, parts: tuple[str, ...], expected: dict[tuple[str, ...], list[int]]) -> int:
    current = os.dup(root_fd)
    try:
        for index, part in enumerate(parts):
            child = os.open(part, planning._flags(), dir_fd=current)
            os.close(current)
            current = child
            if planning._identity(os.fstat(current)) != expected[parts[:index + 1]]:
                raise planning.PlanError('staging directory changed')
        return current
    except Exception:
        os.close(current)
        raise


def stage_copy(source_fd: int, target_fd: int, stage_name: str, source_inventory: list[dict[str, object]], ignored_parts: frozenset[str]) -> dict[str, object]:
    """Create a verified stage without replacing an existing entry."""
    if not stage_name or stage_name in {'.', '..'} or '/' in stage_name or '\x00' in stage_name:
        raise planning.PlanError('invalid staging name')
    os.mkdir(stage_name, mode=0o700, dir_fd=target_fd)
    created_stage = os.stat(stage_name, dir_fd=target_fd, follow_symlinks=False)
    if not stat.S_ISDIR(created_stage.st_mode):
        raise planning.PlanError('stage changed before opening')
    stage_fd = os.open(stage_name, planning._flags(), dir_fd=target_fd)
    stage_identity = planning._identity(os.fstat(stage_fd))
    if stage_identity != planning._identity(created_stage):
        os.close(stage_fd)
        raise planning.PlanError('stage changed before opening')
    directories: dict[tuple[str, ...], list[int]] = {}
    created_files: dict[str, list[int]] = {}
    source_dirs = {
        tuple(str(row['path']).split('/')): row['identity']
        for row in source_inventory if row['kind'] == 'directory'
    }
    files = [
        row for row in source_inventory
        if row['kind'] == 'file'
        and not any(part in ignored_parts for part in str(row['path']).split('/'))
        and Path(str(row['path'])).name != '.DS_Store'
    ]
    try:
        for row in files:
            parts = tuple(str(row['path']).split('/'))
            if not parts or any(not part or part in {'.', '..'} for part in parts):
                raise planning.PlanError('invalid source inventory path')
            if int(row['mode']) & 0o7000:
                raise planning.PlanError('special file mode requires manual review')
            for depth in range(1, len(parts)):
                directory = parts[:depth]
                if directory in directories:
                    continue
                parent = _open_descendant(stage_fd, directory[:-1], directories)
                try:
                    os.mkdir(directory[-1], mode=0o700, dir_fd=parent)
                    created_directory = os.stat(directory[-1], dir_fd=parent, follow_symlinks=False)
                    if not stat.S_ISDIR(created_directory.st_mode):
                        raise planning.PlanError('staging directory changed before opening')
                    child = os.open(directory[-1], planning._flags(), dir_fd=parent)
                    try:
                        if planning._identity(os.fstat(child)) != planning._identity(created_directory):
                            raise planning.PlanError('staging directory changed before opening')
                        directories[directory] = planning._identity(os.fstat(child))
                        os.fsync(child)
                        os.fsync(parent)
                    finally:
                        os.close(child)
                finally:
                    os.close(parent)
            source_parent = _open_descendant(source_fd, parts[:-1], source_dirs)
            stage_parent = _open_descendant(stage_fd, parts[:-1], directories)
            try:
                input_fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | getattr(os, 'O_NONBLOCK', 0), dir_fd=source_parent)
                try:
                    before = os.fstat(input_fd)
                    if planning._identity(before) != row['identity'] or before.st_nlink != 1 or before.st_size != row['size']:
                        raise planning.PlanError('source file changed before staging')
                    output_fd = os.open(parts[-1], os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=stage_parent)
                    try:
                        digest = hashlib.sha256()
                        file_identity = planning._identity(os.fstat(output_fd))
                        created_files[str(row['path'])] = [file_identity[0], file_identity[1], file_identity[3], file_identity[4]]
                        total = 0
                        while chunk := os.read(input_fd, 1024 * 1024):
                            total += len(chunk)
                            if total > before.st_size:
                                raise planning.PlanError('source file changed during staging')
                            digest.update(chunk)
                            offset = 0
                            while offset < len(chunk):
                                written = os.write(output_fd, chunk[offset:])
                                if written <= 0:
                                    raise OSError('short staged file write')
                                offset += written
                        if total != before.st_size or digest.hexdigest() != row['sha256'] or planning._version(before) != planning._version(os.fstat(input_fd)) or planning._version(before) != planning._version(os.stat(parts[-1], dir_fd=source_parent, follow_symlinks=False)):
                            raise planning.PlanError('source file changed during staging')
                        os.fchmod(output_fd, int(row['mode']) & 0o777)
                        os.fsync(output_fd)
                    finally:
                        os.close(output_fd)
                    os.fsync(stage_parent)
                finally:
                    os.close(input_fd)
            finally:
                os.close(source_parent)
                os.close(stage_parent)
        actual = planning._inventory(stage_fd)
        expected_files = {str(row['path']): (row['sha256'], row['size'], int(row['mode']) & 0o777) for row in files}
        actual_files = {str(row['path']): (row['sha256'], row['size'], int(row['mode']) & 0o777) for row in actual if row['kind'] == 'file'}
        actual_file_ids = {str(row['path']): [row['identity'][0], row['identity'][1], row['identity'][3], row['identity'][4]] for row in actual if row['kind'] == 'file'}
        actual_dirs = {tuple(str(row['path']).split('/')): row['identity'] for row in actual if row['kind'] == 'directory'}
        if actual_files != expected_files or actual_file_ids != created_files or actual_dirs != directories or planning._identity(os.stat(stage_name, dir_fd=target_fd, follow_symlinks=False)) != stage_identity:
            raise planning.PlanError('staged copy changed or differs from source')
        os.fsync(stage_fd)
        os.fsync(target_fd)
        return {'identity': stage_identity, 'inventory': actual}
    finally:
        os.close(stage_fd)


def rename_exclusive_at(source_fd: int, source_name: str, target_fd: int, target_name: str) -> None:
    for name in (source_name, target_name):
        if not name or name in {'.', '..'} or '/' in name or '\x00' in name:
            raise planning.PlanError('rename requires single path components')
    library = ctypes.CDLL(None, use_errno=True)
    if sys.platform == 'darwin':
        rename = getattr(library, 'renameatx_np', None)
        flag = 0x00000004
    elif sys.platform.startswith('linux'):
        rename = getattr(library, 'renameat2', None)
        flag = 1
    else:
        rename = None
    if rename is None:
        raise OSError(errno.ENOTSUP, 'exclusive descriptor-relative rename unavailable')
    rename.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint)
    rename.restype = ctypes.c_int
    if rename(source_fd, os.fsencode(source_name), target_fd, os.fsencode(target_name), flag) != 0:
        code = ctypes.get_errno()
        raise OSError(code, os.strerror(code))


def execute_plan(plan: dict[str, object], ignored_parts: frozenset[str]) -> dict[str, object]:
    """Apply a revalidated, caller-authorized plan while its target lock is held."""
    plan_copy = dict(plan)
    plan_id = plan_copy.pop('planId', None)
    encoded = json.dumps(plan_copy, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')
    if not isinstance(plan_id, str) or hashlib.sha256(encoded).hexdigest() != plan_id:
        raise planning.PlanError('update plan integrity check failed')
    source = Path(str(plan['source']))
    installed = Path(str(plan['installed']))
    backup = Path(str(plan['backup']))
    stage_name = f'.{installed.name}.stage-{plan_id[:16]}'
    journal_name = f'{installed.name}.update-{plan_id[:16]}.jsonl'
    stage_path = installed.parent / stage_name
    journal_path = backup.parent / journal_name
    journal: RecoveryJournal | None = None
    record_created = False
    phase = 'before-record'
    staged: dict[str, object] | None = None
    try:
        with planning._walk(source) as (source_fds, source_names, source_anchor), planning._walk(installed) as (installed_fds, installed_names, installed_anchor), planning._walk(backup.parent) as (backup_fds, backup_names, backup_anchor):
            source_fd, installed_fd, target_fd, backup_fd = source_fds[-1], installed_fds[-1], installed_fds[-2], backup_fds[-1]
            def parents_bound() -> bool:
                return all((
                    planning._bound(source_fds, source_names, source_anchor),
                    planning._bound(installed_fds[:-1], installed_names[:-1], installed_anchor),
                    planning._bound(backup_fds, backup_names, backup_anchor),
                    planning._chain(source_fds) == plan['source_chain'],
                    planning._chain(installed_fds[:-1]) == plan['installed_chain'][:-1],
                    planning._chain(backup_fds) == plan['backup_chain'],
                    planning._private_backup_directory(backup_fd),
                ))
            if (
                planning._chain(source_fds) != plan['source_chain']
                or planning._chain(installed_fds) != plan['installed_chain']
                or planning._chain(backup_fds) != plan['backup_chain']
                or not planning._bound(installed_fds, installed_names, installed_anchor)
                or planning._receipt_state(target_fd) != plan['receipt_state']
                or planning._inventory(source_fd) != plan['source_inventory']
                or planning._inventory(installed_fd) != plan['installed_inventory']
                or not parents_bound()
            ):
                raise planning.PlanError('update plan changed before staging')
            try:
                os.stat(backup.name, dir_fd=backup_fd, follow_symlinks=False)
            except FileNotFoundError:
                pass
            else:
                raise planning.PlanError('backup destination already exists')
            prepared = {
                'schema': 'azhou-ai-hub.copy-update-recovery.experimental.v1',
                'event': 'prepared', 'planId': plan_id, 'source': str(source),
                'installed': str(installed), 'backup': str(backup), 'stage': str(stage_path),
                'installed_identity': planning._identity(os.fstat(installed_fd)),
            }
            try:
                journal = RecoveryJournal(backup_fd, journal_name, prepared)
            except FileExistsError as exc:
                raise planning.PlanError('recovery record already exists; inspect it before retrying') from exc
            except JournalError:
                record_created = True
                raise
            record_created = True
            phase = 'prepared'
            staged = stage_copy(source_fd, target_fd, stage_name, plan['source_inventory'], ignored_parts)
            journal.append({'event': 'staged', 'stage_identity': staged['identity']})
            phase = 'staged'
            if (
                not parents_bound()
                or not planning._bound(installed_fds, installed_names, installed_anchor)
                or planning._receipt_state(target_fd) != plan['receipt_state']
                or planning._inventory(source_fd) != plan['source_inventory']
                or planning._inventory(installed_fd) != plan['installed_inventory']
            ):
                raise planning.PlanError('source, installed copy or parent changed before backup')
            stage_fd = os.open(stage_name, planning._flags(), dir_fd=target_fd)
            try:
                if planning._identity(os.fstat(stage_fd)) != staged['identity'] or planning._inventory(stage_fd) != staged['inventory']:
                    raise planning.PlanError('staged copy changed before backup')
                rename_exclusive_at(target_fd, installed.name, backup_fd, backup.name)
                phase = 'backup-moved'
                os.fsync(target_fd)
                os.fsync(backup_fd)
                if not parents_bound() or planning._identity(os.stat(backup.name, dir_fd=backup_fd, follow_symlinks=False)) != prepared['installed_identity'] or planning._inventory(installed_fd) != plan['installed_inventory']:
                    raise planning.PlanError('backup identity or parent changed after move')
                journal.append({'event': 'backup-moved', 'backup_identity': prepared['installed_identity']})
                if not parents_bound() or planning._receipt_state(target_fd) != plan['receipt_state'] or planning._inventory(source_fd) != plan['source_inventory'] or planning._identity(os.stat(stage_name, dir_fd=target_fd, follow_symlinks=False)) != staged['identity'] or planning._inventory(stage_fd) != staged['inventory']:
                    raise planning.PlanError('staged copy or parent changed before publication')
                rename_exclusive_at(target_fd, stage_name, target_fd, installed.name)
                phase = 'published'
                os.fsync(target_fd)
                if not parents_bound() or planning._receipt_state(target_fd) != plan['receipt_state'] or planning._inventory(source_fd) != plan['source_inventory'] or planning._identity(os.stat(installed.name, dir_fd=target_fd, follow_symlinks=False)) != staged['identity'] or planning._inventory(stage_fd) != staged['inventory'] or planning._identity(os.stat(backup.name, dir_fd=backup_fd, follow_symlinks=False)) != prepared['installed_identity'] or planning._inventory(installed_fd) != plan['installed_inventory']:
                    raise planning.PlanError('published copy, backup or parent changed')
                journal.append({'event': 'published', 'installed_identity': staged['identity']})
                journal.append({'event': 'completed'})
                phase = 'completed'
            finally:
                os.close(stage_fd)
        result: dict[str, object] = {
            'status': 'pass', 'applied': True, 'planId': plan_id,
            'installed': str(installed), 'backup': str(backup), 'recovery_record': str(journal_path),
        }
    except Exception as exc:
        if journal is not None:
            try:
                journal.append({'event': 'partial', 'phase': phase, 'error_type': type(exc).__name__})
            except Exception:
                pass
        if record_created:
            result = {
                'status': 'partial', 'applied': None, 'planId': plan_id,
                'error': str(exc), 'last_observed_phase': phase, 'expected_installed': str(installed),
                'expected_backup': str(backup), 'expected_stage': str(stage_path), 'expected_recovery_record': str(journal_path),
                'expected_original_identity': plan['installed_chain'][-1],
                'expected_stage_identity': staged['identity'] if staged is not None else None,
                'next_action': 'Stop concurrent changes. Paths may have moved: verify identities and inspect the installed copy, stage, backup and recovery record before deciding how to recover. Do not delete or retry automatically.',
            }
        else:
            result = {'status': 'fail', 'applied': False, 'planId': plan_id, 'error': str(exc)}
    finally:
        if journal is not None:
            try:
                journal.close()
            except Exception:
                result['status'] = 'partial'
                result['journal_close_error'] = 'Recovery record close failed.'
                result['expected_stage'] = str(stage_path)
                result['expected_original_identity'] = plan['installed_chain'][-1]
                result['expected_stage_identity'] = staged['identity'] if staged is not None else None
                result['next_action'] = 'Stop concurrent changes. Paths may have moved: verify identities and inspect the installed copy, stage, backup and recovery record before deciding how to recover. Do not delete or retry automatically.'
    return result
