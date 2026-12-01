"""Read-only, experimental planning primitives for a project copy update.

The caller must authorize the source catalog and target workspace. This module
only snapshots explicitly supplied paths; it does not install or move files.
"""
from __future__ import annotations

from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import stat
from typing import Iterator


MAX_FILES = 100_000
MAX_BYTES = 2 * 1024 * 1024 * 1024


class PlanError(ValueError):
    """A plan cannot safely bind its inputs."""


def _identity(value: os.stat_result) -> list[int]:
    return [value.st_dev, value.st_ino, value.st_mode, value.st_uid, value.st_gid]


def _version(value: os.stat_result) -> tuple[int, ...]:
    return (value.st_dev, value.st_ino, value.st_mode, value.st_uid, value.st_gid, value.st_nlink, value.st_size, value.st_mtime_ns, value.st_ctime_ns)


def _flags() -> int:
    if (
        os.name != 'posix'
        or not hasattr(os, 'O_NOFOLLOW')
        or not hasattr(os, 'O_DIRECTORY')
        or os.open not in os.supports_dir_fd
        or os.stat not in os.supports_dir_fd
        or os.listdir not in os.supports_fd
        or os.stat not in os.supports_follow_symlinks
    ):
        raise PlanError('safe directory descriptors are unavailable')
    return os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW


@contextmanager
def _walk(path: Path) -> Iterator[tuple[list[int], list[str], Path | None]]:
    if not path.is_absolute() or '..' in path.parts:
        raise PlanError('directory path must be absolute and contain no parent traversal')
    cwd = Path(os.getcwd())
    try:
        names = list(path.relative_to(cwd).parts)
        anchor: Path | None = cwd
        fds = [os.open('.', _flags())]
    except ValueError:
        names = list(path.parts[1:])
        anchor = None
        fds = [os.open('/', _flags())]
    try:
        for name in names:
            fds.append(os.open(name, _flags(), dir_fd=fds[-1]))
        if not _bound(fds, names, anchor):
            raise PlanError('directory path changed during opening')
        yield fds, names, anchor
    finally:
        for fd in reversed(fds):
            os.close(fd)


def _bound(fds: list[int], names: list[str], cwd_anchor: Path | None = None) -> bool:
    if len(fds) != len(names) + 1:
        return False
    try:
        if cwd_anchor is not None and (Path(os.getcwd()) != cwd_anchor or _identity(os.stat('.', follow_symlinks=False)) != _identity(os.fstat(fds[0]))):
            return False
        for parent, child, name in zip(fds, fds[1:], names):
            observed = os.stat(name, dir_fd=parent, follow_symlinks=False)
            if not stat.S_ISDIR(observed.st_mode) or _identity(observed) != _identity(os.fstat(child)):
                return False
    except OSError:
        return False
    return True


def _chain(fds: list[int]) -> list[list[int]]:
    return [_identity(os.fstat(fd)) for fd in fds]


def _inventory(fd: int) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    total = 0
    device = os.fstat(fd).st_dev

    def visit(directory: int, prefix: str) -> None:
        nonlocal total
        before = os.fstat(directory)
        for name in sorted(os.listdir(directory)):
            path = f'{prefix}/{name}' if prefix else name
            entry = os.stat(name, dir_fd=directory, follow_symlinks=False)
            if entry.st_dev != device:
                raise PlanError('inventory crosses a filesystem boundary')
            if len(rows) >= MAX_FILES:
                raise PlanError('inventory entry limit exceeded')
            if stat.S_ISDIR(entry.st_mode):
                child = os.open(name, _flags(), dir_fd=directory)
                try:
                    if _version(entry) != _version(os.fstat(child)):
                        raise PlanError('directory changed during inventory')
                    rows.append({'path': path, 'kind': 'directory', 'identity': _identity(entry), 'mode': stat.S_IMODE(entry.st_mode)})
                    visit(child, path)
                    if _version(entry) != _version(os.stat(name, dir_fd=directory, follow_symlinks=False)):
                        raise PlanError('directory changed during inventory')
                finally:
                    os.close(child)
            elif stat.S_ISREG(entry.st_mode):
                if entry.st_nlink != 1:
                    raise PlanError('hard-linked files require manual review')
                if stat.S_IMODE(entry.st_mode) & 0o7000:
                    raise PlanError('special file mode requires manual review')
                total += entry.st_size
                if total > MAX_BYTES:
                    raise PlanError('inventory byte limit exceeded')
                file_fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | getattr(os, 'O_NONBLOCK', 0), dir_fd=directory)
                try:
                    if _version(entry) != _version(os.fstat(file_fd)):
                        raise PlanError('file changed during inventory')
                    digest = hashlib.sha256()
                    count = 0
                    while chunk := os.read(file_fd, 1024 * 1024):
                        count += len(chunk)
                        if count > entry.st_size:
                            raise PlanError('file changed during inventory')
                        digest.update(chunk)
                    if count != entry.st_size or _version(entry) != _version(os.fstat(file_fd)) or _version(entry) != _version(os.stat(name, dir_fd=directory, follow_symlinks=False)):
                        raise PlanError('file changed during inventory')
                    rows.append({'path': path, 'kind': 'file', 'identity': _identity(entry), 'mode': stat.S_IMODE(entry.st_mode), 'size': entry.st_size, 'sha256': digest.hexdigest()})
                finally:
                    os.close(file_fd)
            else:
                raise PlanError('inventory contains a symlink or unsupported entry')
        if _version(before) != _version(os.fstat(directory)):
            raise PlanError('directory changed during inventory')

    visit(fd, '')
    return rows


def _receipt_directory_state(target_fd: int, components: tuple[str, ...], label: str) -> dict[str, object]:
    fds: list[int] = []
    current = target_fd
    opened: list[str] = []

    def bound() -> bool:
        return _bound([target_fd, *fds], opened)

    try:
        for name in components:
            try:
                fd = os.open(name, _flags(), dir_fd=current)
            except FileNotFoundError:
                try:
                    os.stat(name, dir_fd=current, follow_symlinks=False)
                except FileNotFoundError:
                    if not bound():
                        raise PlanError('receipt path changed during planning')
                    return {'state': 'absent'}
                raise PlanError('receipt path changed during planning')
            fds.append(fd)
            opened.append(name)
            current = fd
        if os.listdir(current):
            raise PlanError(f'{label} receipts need individual ownership review')
        if not bound():
            raise PlanError('receipt path changed during planning')
        return {'state': 'empty', 'identities': [_identity(os.fstat(fd)) for fd in fds]}
    finally:
        for fd in reversed(fds):
            os.close(fd)


def _receipt_state(target_fd: int) -> dict[str, object]:
    current = _receipt_directory_state(target_fd, ('.azhou', 'hub', 'receipts'), 'managed')
    legacy = _receipt_directory_state(target_fd, ('.azhou-ai-hub', 'receipts'), 'legacy')
    return current if legacy['state'] == 'absent' else {**current, 'legacy': legacy}


def _same_filesystem(first: int, second: int) -> bool:
    return os.fstat(first).st_dev == os.fstat(second).st_dev


def _private_backup_directory(fd: int) -> bool:
    info = os.fstat(fd)
    return info.st_uid == os.geteuid() and stat.S_IMODE(info.st_mode) & 0o077 == 0


def _physical_overlap(source_fds: list[int], installed_fds: list[int], backup_fds: list[int]) -> bool:
    source = _identity(os.fstat(source_fds[-1]))[:2]
    installed = _identity(os.fstat(installed_fds[-1]))[:2]
    target = _identity(os.fstat(installed_fds[-2]))[:2]
    backup = _identity(os.fstat(backup_fds[-1]))[:2]
    source_chain = [_identity(os.fstat(fd))[:2] for fd in source_fds]
    installed_chain = [_identity(os.fstat(fd))[:2] for fd in installed_fds]
    backup_chain = [_identity(os.fstat(fd))[:2] for fd in backup_fds]
    return (source in installed_chain or installed in source_chain or source in backup_chain
            or backup in source_chain or target in backup_chain or backup == installed)


def plan_copy_update(source: Path, installed: Path, backup_dir: Path) -> dict[str, object]:
    """Bind a read-only plan; the caller must verify package and workspace authority."""
    source, installed, backup_dir = map(Path, (source, installed, backup_dir))
    if any(not p.is_absolute() or '..' in p.parts for p in (source, installed, backup_dir)):
        raise PlanError('all paths must be absolute and contain no parent traversal')
    if source.name != installed.name or not installed.name or installed.name in {'.', '..'}:
        raise PlanError('source and installed package names must match')
    if source == installed or source in installed.parents or installed in source.parents:
        raise PlanError('source and installed package must not overlap')
    if backup_dir == installed.parent or installed.parent in backup_dir.parents or source == backup_dir or source in backup_dir.parents or backup_dir in source.parents:
        raise PlanError('backup directory overlaps a package or the skill root')
    backup_name = installed.name + '.previous'
    with _walk(source) as (source_fds, source_names, source_anchor), _walk(installed) as (installed_fds, installed_names, installed_anchor), _walk(backup_dir) as (backup_fds, backup_names, backup_anchor):
        if len(installed_fds) < 2:
            raise PlanError('installed package cannot be the current working directory')
        source_fd, installed_fd, backup_fd = source_fds[-1], installed_fds[-1], backup_fds[-1]
        target_fd = installed_fds[-2]
        if _physical_overlap(source_fds, installed_fds, backup_fds):
            raise PlanError('source, installed copy or backup overlap by filesystem identity')
        if not _same_filesystem(target_fd, backup_fd) or not _same_filesystem(target_fd, installed_fd):
            raise PlanError('backup must be on the same filesystem as the installed copy')
        if not _private_backup_directory(backup_fd):
            raise PlanError('backup directory must be owned by the current user with no group or other permissions')
        receipts = _receipt_state(target_fd)
        try:
            os.stat(backup_name, dir_fd=backup_fd, follow_symlinks=False)
        except FileNotFoundError:
            pass
        else:
            raise PlanError('backup destination already exists')
        source_files = _inventory(source_fd)
        if not any(row['path'] == 'SKILL.md' and row['kind'] == 'file' for row in source_files):
            raise PlanError('source package is missing SKILL.md')
        installed_files = _inventory(installed_fd)
        if receipts != _receipt_state(target_fd):
            raise PlanError('receipt state changed during planning')
        if not all((_bound(source_fds, source_names, source_anchor), _bound(installed_fds, installed_names, installed_anchor), _bound(backup_fds, backup_names, backup_anchor))):
            raise PlanError('directory path changed during planning')
        try:
            os.stat(backup_name, dir_fd=backup_fd, follow_symlinks=False)
        except FileNotFoundError:
            pass
        else:
            raise PlanError('backup destination appeared during planning')
        plan: dict[str, object] = {
            'schema': 'azhou-ai-hub.copy-update-plan.experimental.v1',
            'source': str(source), 'installed': str(installed), 'backup': str(backup_dir / backup_name),
            'source_chain': _chain(source_fds), 'installed_chain': _chain(installed_fds), 'backup_chain': _chain(backup_fds),
            'source_inventory': source_files, 'installed_inventory': installed_files, 'receipt_state': receipts,
        }
    encoded = json.dumps(plan, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    return {**plan, 'planId': hashlib.sha256(encoded).hexdigest()}
