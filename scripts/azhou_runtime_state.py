"""Shared path and conservative migration primitives for Azhou runtime state."""

from __future__ import annotations

from contextlib import ExitStack, contextmanager
import ctypes
import errno
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import sys
import tempfile
from typing import Any, Iterable, Iterator, NamedTuple
import uuid


SCHEMA_VERSION = "azhou.runtime-state.v1"
MIGRATION_RECEIPT = ".migration-receipt.json"
_NAMESPACE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
DIR_FD_SUPPORTED = (
    os.open in os.supports_dir_fd and os.mkdir in os.supports_dir_fd
    and hasattr(os, "O_DIRECTORY") and hasattr(os, "O_NOFOLLOW")
)
_DIRECTORY_FLAGS = (
    os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
)
_FILE_READ_FLAGS = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
_FILE_WRITE_FLAGS = (
    os.O_WRONLY | os.O_CREAT | os.O_EXCL
    | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0) | getattr(os, "O_CLOEXEC", 0)
)
_STAGING_RACE_ERRNOS = frozenset(
    value for value in (
        errno.EEXIST, errno.ENOTDIR, errno.EISDIR, errno.ELOOP, getattr(errno, "ENOTEMPTY", None),
    ) if value is not None
)


class StateError(RuntimeError):
    """Raised when a runtime-state path or migration cannot be proven safe."""


class MigrationRace(StateError):
    """A migration staging entry changed and must be preserved for inspection."""


class StagingResidueError(StateError):
    """A created staging entry could not be confirmed and stays in the staging tree for inspection."""


class _CreatedIdentity(NamedTuple):
    descriptor: int | None
    device: int
    inode: int


def _canonical_root(root: Path | str) -> Path:
    raw = Path(root).expanduser().absolute()
    if raw.is_symlink():
        raise StateError(f"authorized root cannot be a symlink: {raw}")
    if raw.exists() and not raw.is_dir():
        raise StateError(f"authorized root is not a directory: {raw}")
    return raw.resolve(strict=False)


def _validate_namespace(namespace: str) -> str:
    if not _NAMESPACE.fullmatch(namespace):
        raise StateError(f"invalid Azhou runtime-state namespace: {namespace!r}")
    return namespace


def _relative_parts(*parts: str | Path) -> tuple[str, ...]:
    flattened: list[str] = []
    for value in parts:
        path = Path(value)
        if path.is_absolute():
            raise StateError(f"runtime-state path must be relative: {value}")
        for part in path.parts:
            if part in {"", "."}:
                continue
            if part == "..":
                raise StateError(f"runtime-state path cannot traverse upward: {value}")
            flattened.append(part)
    return tuple(flattened)


def _contained_path(root: Path, parts: Iterable[str]) -> Path:
    candidate = root
    for part in parts:
        candidate /= part
        if candidate.is_symlink():
            raise StateError(f"runtime-state path contains a symlink: {candidate}")
    resolved = candidate.resolve(strict=False)
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise StateError(f"runtime-state path escapes authorized root: {candidate}") from exc
    if os.name != "nt" and resolved != candidate:
        raise StateError(f"runtime-state path changed while it was being resolved: {candidate}")
    return resolved


def relative_path(root: Path | str, value: str | Path) -> Path:
    """Resolve one project-relative path without following a contained symlink."""

    canonical_root = _canonical_root(root)
    return _contained_path(canonical_root, _relative_parts(value))


def state_path(root: Path | str, namespace: str, *parts: str | Path) -> Path:
    """Resolve `.azhou/<namespace>/...` below one explicit authorized root."""

    canonical_root = _canonical_root(root)
    namespace = _validate_namespace(namespace)
    return _contained_path(
        canonical_root,
        (".azhou", namespace, *_relative_parts(*parts)),
    )


def _private_directory_parts(path: Path | str, canonical_root: Path) -> tuple[Path, tuple[str, ...]]:
    raw = Path(path).expanduser()
    if not raw.is_absolute():
        raw = canonical_root / raw
    try:
        relative = raw.absolute().relative_to(canonical_root)
    except ValueError as exc:
        raise StateError(f"private directory escapes authorized root: {raw}") from exc
    return _contained_path(canonical_root, relative.parts), relative.parts


def _directory_error(name: str, *, parent_fd: int | None, display: Path, error: OSError) -> StateError:
    try:
        info = os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
    except OSError:
        info = None
    if info is not None and stat.S_ISLNK(info.st_mode):
        return StateError(f"private directory contains a symlink: {display}")
    if info is not None and not stat.S_ISDIR(info.st_mode):
        return StateError(f"private directory ancestor is not a directory: {display}")
    return StateError(f"cannot secure private directory: {display}: {error}")


def _publish_exclusive_rename(source: str, destination: str, *, directory_fd: int | None = None) -> None:
    """Rename ``source`` onto ``destination``; an existing destination is never replaced."""
    if os.name == "nt":
        os.rename(source, destination)
        return
    library = ctypes.CDLL(None, use_errno=True)
    at_fdcwd = -2 if sys.platform == "darwin" else -100
    base = at_fdcwd if directory_fd is None else directory_fd
    if sys.platform == "darwin":
        function = getattr(library, "renameatx_np", None)
        exclusive = 0x00000004
    elif sys.platform.startswith("linux"):
        function = getattr(library, "renameat2", None)
        exclusive = 1
    else:
        function = None
    if function is None:
        raise OSError(errno.ENOTSUP, "atomic exclusive publication is unavailable", destination)
    function.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint)
    function.restype = ctypes.c_int
    if function(base, os.fsencode(source), base, os.fsencode(destination), exclusive) != 0:
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error), destination)


def _create_private_directory(name: str, *, parent_fd: int, display: Path) -> int:
    """Create ``name`` below ``parent_fd`` from a private staging directory and return the descriptor of that directory."""
    stage = f".{name}.new-{uuid.uuid4().hex}"
    try:
        os.mkdir(stage, mode=0o700, dir_fd=parent_fd)
    except OSError as exc:
        raise StateError(f"cannot create private directory: {display}: {exc}") from exc
    fd = None
    identity = None
    try:
        fd = os.open(stage, _DIRECTORY_FLAGS, dir_fd=parent_fd)
        created = os.fstat(fd)
        identity = (created.st_dev, created.st_ino, created.st_mode)
        if not stat.S_ISDIR(created.st_mode) or os.listdir(fd):
            raise StateError(f"new private directory is not a freshly created empty directory: {display}")
        staged = os.stat(stage, dir_fd=parent_fd, follow_symlinks=False)
        if (staged.st_dev, staged.st_ino) != identity[:2]:
            raise StateError(f"new private directory changed before it was published: {display}")
        try:
            _publish_exclusive_rename(stage, name, directory_fd=parent_fd)
        except FileExistsError as exc:
            raise StateError(
                f"private directory entry appeared before publication: {display}; another process may have created it just "
                f"before this command published its own. Run this command again; if it keeps failing, stop concurrent "
                f"changes and inspect {display} manually"
            ) from exc
        published = os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
        if (published.st_dev, published.st_ino) != identity[:2]:
            raise StateError(f"new private directory changed while it was published: {display}")
        result, fd = fd, None
        return result
    except OSError as exc:
        raise StateError(f"cannot secure private directory: {display}: {exc}") from exc
    finally:
        try:
            staged = os.stat(stage, dir_fd=parent_fd, follow_symlinks=False)
            if identity is not None and (staged.st_dev, staged.st_ino) == identity[:2]:
                os.rmdir(stage, dir_fd=parent_fd)
        except OSError:
            pass
        if fd is not None:
            os.close(fd)


def _secure_directory_fd(name: str, *, parent_fd: int | None, display: Path) -> int:
    try:
        fd = os.open(name, _DIRECTORY_FLAGS, dir_fd=parent_fd)
    except FileNotFoundError:
        fd = _create_private_directory(name, parent_fd=parent_fd, display=display)
    except OSError as exc:
        raise _directory_error(name, parent_fd=parent_fd, display=display, error=exc) from exc
    try:
        os.fchmod(fd, 0o700)
    except OSError as exc:
        os.close(fd)
        raise StateError(f"cannot secure private directory: {display}: {exc}") from exc
    return fd


@contextmanager
def _secured_directory_chain(canonical_root: Path, parts: tuple[str, ...]) -> Iterator[int]:
    with ExitStack() as stack:
        try:
            fd = os.open(canonical_root, _DIRECTORY_FLAGS)
        except OSError as exc:
            raise _directory_error(os.fspath(canonical_root), parent_fd=None, display=canonical_root, error=exc) from exc
        stack.callback(os.close, fd)
        for index, part in enumerate(parts, 1):
            fd = _secure_directory_fd(part, parent_fd=fd, display=canonical_root.joinpath(*parts[:index]))
            stack.callback(os.close, fd)
        yield fd


@contextmanager
def private_directory_fd(root: Path | str, *parts: str | Path) -> Iterator[int]:
    """Yield the open descriptor of ``parts`` below ``root``, each component opened without following symlinks."""
    if not DIR_FD_SUPPORTED:
        raise StateError("private directory descriptors are unavailable on this platform")
    with _secured_directory_chain(_canonical_root(root), _relative_parts(*parts)) as fd:
        yield fd


def ensure_private_directory(path: Path | str, *, root: Path | str) -> Path:
    """Create a contained directory tree with user-only permissions."""

    canonical_root = _canonical_root(root)
    destination, parts = _private_directory_parts(path, canonical_root)
    if DIR_FD_SUPPORTED:
        with _secured_directory_chain(canonical_root, parts):
            pass
        return destination
    cursor = canonical_root
    for part in parts:
        cursor /= part
        if cursor.is_symlink():
            raise StateError(f"private directory contains a symlink: {cursor}")
        if cursor.exists() and not cursor.is_dir():
            raise StateError(f"private directory ancestor is not a directory: {cursor}")
        try:
            cursor.mkdir(exist_ok=True, mode=0o700)
            cursor.chmod(0o700)
        except OSError as exc:
            raise StateError(f"cannot secure private directory: {cursor}: {exc}") from exc
    return destination


def _digest_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _canonical_json(value: Any) -> bytes:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")


def _inventory(directory: Path, *, omit_receipt: bool = False) -> list[dict[str, Any]]:
    if directory.is_symlink() or not directory.is_dir():
        raise StateError(f"migration source must be a non-symlink directory: {directory}")
    rows: list[dict[str, Any]] = []
    for path in sorted(directory.rglob("*"), key=lambda item: item.relative_to(directory).as_posix()):
        relative = path.relative_to(directory).as_posix()
        if omit_receipt and relative == MIGRATION_RECEIPT:
            continue
        if path.is_symlink():
            raise StateError(f"migration content cannot be a symlink: {path}")
        if path.is_dir():
            continue
        if not path.is_file():
            raise StateError(f"migration content must be a regular file: {path}")
        content = path.read_bytes()
        rows.append({"path": relative, "sha256": _digest_bytes(content), "size": len(content)})
    return rows


def _read_regular_file(parent_fd: int, name: str) -> bytes:
    descriptor = os.open(name, _FILE_READ_FLAGS, dir_fd=parent_fd)
    chunks: list[bytes] = []
    try:
        while True:
            chunk = os.read(descriptor, 1 << 16)
            if not chunk:
                return b"".join(chunks)
            chunks.append(chunk)
    finally:
        os.close(descriptor)


def _inventory_fd(fd: int, *, omit_receipt: bool = False, prefix: str = "") -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for name in sorted(os.listdir(fd)):
        relative = f"{prefix}{name}"
        if omit_receipt and relative == MIGRATION_RECEIPT:
            continue
        info = os.stat(name, dir_fd=fd, follow_symlinks=False)
        if stat.S_ISLNK(info.st_mode):
            raise StateError(f"migration content cannot be a symlink: {relative}")
        if stat.S_ISDIR(info.st_mode):
            nested = os.open(name, _DIRECTORY_FLAGS, dir_fd=fd)
            try:
                rows.extend(_inventory_fd(nested, omit_receipt=omit_receipt, prefix=f"{relative}/"))
            finally:
                os.close(nested)
            continue
        if not stat.S_ISREG(info.st_mode):
            raise StateError(f"migration content must be a regular file: {relative}")
        content = _read_regular_file(fd, name)
        rows.append({"path": relative, "sha256": _digest_bytes(content), "size": len(content)})
    rows.sort(key=lambda row: row["path"])
    return rows


def _copy_tree_fd_relative(
    source_fd: int, destination_fd: int, identities: dict[str, _CreatedIdentity], *,
    omit_receipt: bool = False, prefix: str = ""
) -> dict[str, _CreatedIdentity]:
    for name in sorted(os.listdir(source_fd)):
        relative = f"{prefix}{name}"
        if omit_receipt and relative == MIGRATION_RECEIPT:
            continue
        info = os.stat(name, dir_fd=source_fd, follow_symlinks=False)
        if stat.S_ISLNK(info.st_mode):
            raise StateError(f"migration content cannot be a symlink: {relative}")
        if stat.S_ISDIR(info.st_mode):
            try:
                os.mkdir(name, 0o700, dir_fd=destination_fd)
            except OSError as exc:
                if exc.errno not in _STAGING_RACE_ERRNOS:
                    raise StateError(f"cannot stage migration content {relative}: {exc}") from exc
                raise MigrationRace(
                    f"migration staging subdirectory was replaced before it was copied into: {relative}"
                ) from exc
            destination_child: int | None = None
            try:
                destination_child = os.open(name, _DIRECTORY_FLAGS, dir_fd=destination_fd)
                created = os.fstat(destination_child)
            except OSError as exc:
                if destination_child is not None:
                    os.close(destination_child)
                if destination_child is None and exc.errno in _STAGING_RACE_ERRNOS:
                    raise MigrationRace(
                        f"migration staging subdirectory was replaced before it was copied into: {relative}"
                    ) from exc
                raise StagingResidueError(
                    f"cannot stage migration content {relative}: {exc}; "
                    f"the subdirectory {relative} this migration created could not be confirmed "
                    f"and stays in the staging tree"
                ) from exc
            identities[relative] = _CreatedIdentity(destination_child, created.st_dev, created.st_ino)
            if os.listdir(destination_child):
                raise MigrationRace(
                    f"migration staging subdirectory was replaced before it was copied into: {relative}"
                )
            os.fchmod(destination_child, 0o700)
            source_child = os.open(name, _DIRECTORY_FLAGS, dir_fd=source_fd)
            try:
                _copy_tree_fd_relative(source_child, destination_child, identities, prefix=f"{relative}/")
            finally:
                os.close(source_child)
            published = os.stat(name, dir_fd=destination_fd, follow_symlinks=False)
            if (published.st_dev, published.st_ino) != (created.st_dev, created.st_ino):
                raise MigrationRace(f"migration staging subdirectory was replaced while it was copied into: {relative}")
            continue
        if not stat.S_ISREG(info.st_mode):
            raise StateError(f"migration content must be a regular file: {relative}")
        content = _read_regular_file(source_fd, name)
        try:
            descriptor = os.open(name, _FILE_WRITE_FLAGS, 0o600, dir_fd=destination_fd)
        except OSError as exc:
            if exc.errno not in _STAGING_RACE_ERRNOS:
                raise StateError(f"cannot stage migration content {relative}: {exc}") from exc
            raise MigrationRace(f"migration staging entry appeared before it was copied into: {relative}") from exc
        try:
            offset = 0
            while offset < len(content):
                offset += os.write(descriptor, content[offset:])
            os.fchmod(descriptor, 0o600)
            created = os.fstat(descriptor)
        except OSError as exc:
            abandoned = None
            try:
                abandoned = os.fstat(descriptor)
            except OSError:
                pass
            if abandoned is not None:
                try:
                    current = os.stat(name, dir_fd=destination_fd, follow_symlinks=False)
                except OSError:
                    current = None
                if current is not None and (current.st_dev, current.st_ino) == (abandoned.st_dev, abandoned.st_ino):
                    try:
                        os.unlink(name, dir_fd=destination_fd)
                    except OSError:
                        pass
            raise StateError(f"cannot stage migration content {relative}: {exc}") from exc
        finally:
            os.close(descriptor)
        identities[relative] = _CreatedIdentity(None, created.st_dev, created.st_ino)
    return identities


def _secure_tree_fd(fd: int, identities: dict[str, _CreatedIdentity], *, prefix: str = "") -> set[str]:
    seen: set[str] = set()
    for name in sorted(os.listdir(fd)):
        relative = f"{prefix}{name}"
        info = os.stat(name, dir_fd=fd, follow_symlinks=False)
        if stat.S_ISLNK(info.st_mode):
            raise StateError(f"migration content cannot be a symlink: {relative}")
        if stat.S_ISDIR(info.st_mode):
            descriptor = os.open(name, _DIRECTORY_FLAGS, dir_fd=fd)
            try:
                current = os.fstat(descriptor)
                recorded = identities.get(relative)
                if recorded is None or (current.st_dev, current.st_ino) != (recorded.device, recorded.inode):
                    raise MigrationRace(f"migration staging entry is not the one this migration created: {relative}")
                if stat.S_IMODE(current.st_mode) != 0o700:
                    raise StateError(f"migration staging entry has unexpected permissions: {relative}")
                seen.update(_secure_tree_fd(descriptor, identities, prefix=f"{relative}/"))
            finally:
                os.close(descriptor)
        elif stat.S_ISREG(info.st_mode):
            descriptor = os.open(name, _FILE_READ_FLAGS, dir_fd=fd)
            try:
                current = os.fstat(descriptor)
                recorded = identities.get(relative)
                if recorded is None or (current.st_dev, current.st_ino) != (recorded.device, recorded.inode):
                    raise MigrationRace(f"migration staging entry is not the one this migration created: {relative}")
                if stat.S_IMODE(current.st_mode) != 0o600:
                    raise StateError(f"migration staging entry has unexpected permissions: {relative}")
            finally:
                os.close(descriptor)
        else:
            raise StateError(f"migration content must be a regular file: {relative}")
        seen.add(relative)
    if prefix == "" and seen != set(identities):
        raise MigrationRace("migration staging entries changed while the tree was being secured")
    return seen


def _discard_created_tree(
    root_fd: int, identities: dict[str, _CreatedIdentity], *, prefix: str = "", display: Path
) -> None:
    """Delete a staging subtree through a held directory descriptor while every entry matches the identities this migration created."""
    for entry in sorted(os.listdir(root_fd)):
        relative = f"{prefix}{entry}"
        recorded = identities.get(relative)
        try:
            info = os.stat(entry, dir_fd=root_fd, follow_symlinks=False)
        except OSError as exc:
            raise MigrationRace(f"migration staging entry vanished while the staging tree was being discarded: {relative}") from exc
        if recorded is None or (info.st_dev, info.st_ino) != (recorded.device, recorded.inode):
            raise MigrationRace(
                f"migration staging tree holds entries this migration did not create; inspect {display} manually"
            )
        if stat.S_ISDIR(info.st_mode):
            owned = recorded.descriptor is None
            descriptor = recorded.descriptor if recorded.descriptor is not None else os.open(entry, _DIRECTORY_FLAGS, dir_fd=root_fd)
            try:
                held = os.fstat(descriptor)
                if (held.st_dev, held.st_ino) != (recorded.device, recorded.inode):
                    raise MigrationRace(f"migration staging directory changed while the staging tree was being discarded: {relative}")
                _discard_created_tree(descriptor, identities, prefix=f"{relative}/", display=display)
                try:
                    current = os.stat(entry, dir_fd=root_fd, follow_symlinks=False)
                except OSError as exc:
                    raise MigrationRace(f"migration staging entry vanished while the staging tree was being discarded: {relative}") from exc
                if (current.st_dev, current.st_ino) != (recorded.device, recorded.inode):
                    raise MigrationRace(f"migration staging directory changed while the staging tree was being discarded: {relative}")
                os.rmdir(entry, dir_fd=root_fd)
            finally:
                if owned:
                    os.close(descriptor)
        else:
            os.unlink(entry, dir_fd=root_fd)


def _discard_created_staging(
    stage: Path,
    identities: dict[str, _CreatedIdentity] | None,
    *,
    stage_identity: tuple[int, int] | None,
    parent_fd: int | None = None,
    name: str | None = None,
    stage_fd: int | None = None,
) -> None:
    """Withdraw the staging tree only while every entry is provably one this migration created.

    ``parent_fd``, ``name`` and ``stage_fd`` are the descriptor of the staging directory's parent, the staging
    directory's name below it and the descriptor of the staging directory itself. Without them, as on a platform without
    directory descriptors, nothing is withdrawn.
    """
    if stage_identity is None or parent_fd is None or stage_fd is None or name is None:
        return
    try:
        staged = os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
    except FileNotFoundError:
        return
    if (staged.st_dev, staged.st_ino) != stage_identity:
        return
    try:
        _discard_created_tree(stage_fd, identities or {}, display=stage)
    except OSError as exc:
        raise StateError(f"migration staging tree could not be discarded: {exc}; inspect {stage} manually") from exc
    try:
        current = os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
    except FileNotFoundError:
        return
    except OSError as exc:
        raise StateError(f"migration staging tree could not be re-verified: {exc}; inspect {stage} manually") from exc
    if (current.st_dev, current.st_ino) != stage_identity:
        raise MigrationRace(
            f"migration staging directory changed while the staging tree was being discarded; inspect {stage.parent} manually"
        )
    try:
        os.rmdir(name, dir_fd=parent_fd)
    except OSError as exc:
        if exc.errno == getattr(errno, "ENOTEMPTY", None):
            unclaimed: list[str] = []
            try:
                for leftover in sorted(os.listdir(stage_fd)):
                    info = os.stat(leftover, dir_fd=stage_fd, follow_symlinks=False)
                    recorded = identities.get(leftover) if identities else None
                    if recorded is None or (info.st_dev, info.st_ino) != (recorded.device, recorded.inode):
                        unclaimed.append(leftover)
            except OSError as inspection_failure:
                raise StateError(
                    f"migration staging tree could not be inspected: {inspection_failure}; inspect {stage} manually"
                ) from inspection_failure
            if unclaimed:
                raise MigrationRace(
                    f"migration staging tree holds entries this migration did not create; inspect {stage} manually"
                )
        raise StateError(f"migration staging directory could not be withdrawn: {exc}; inspect {stage} manually")


def _normalized_sources(values: Iterable[str | Path]) -> tuple[str, ...]:
    normalized: list[str] = []
    for value in values:
        path = Path(value)
        parts = _relative_parts(path)
        if not parts:
            raise StateError("compatibility source cannot be the authorized root")
        normalized.append(Path(*parts).as_posix())
    return tuple(sorted(set(normalized)))


def _plan_id(payload: dict[str, Any]) -> str:
    return _digest_bytes(_canonical_json(payload))


def plan_directory_migration(
    root: Path | str,
    *,
    namespace: str,
    source: str | Path,
    allowed_sources: Iterable[str | Path],
    target_parts: Iterable[str | Path] = (),
) -> dict[str, Any]:
    """Build a stable, read-only plan for one recognized compatibility source."""

    canonical_root = _canonical_root(root)
    namespace = _validate_namespace(namespace)
    allowed = _normalized_sources(allowed_sources)
    source_parts = _relative_parts(source)
    source_relative = Path(*source_parts).as_posix()
    if source_relative not in allowed:
        raise StateError(f"unrecognized compatibility source: {source_relative}")
    source_directory = _contained_path(canonical_root, source_parts)
    contents = _inventory(source_directory, omit_receipt=True)
    target_part_values = tuple(target_parts)
    target = state_path(canonical_root, namespace, *target_part_values)
    if target == source_directory:
        raise StateError("migration source and target must differ")

    conflicts: list[str] = []
    status = "planned"
    plan_binding = {
        "schemaVersion": SCHEMA_VERSION,
        "root": canonical_root.as_posix(),
        "namespace": namespace,
        "source": source_directory.as_posix(),
        "sourceRelative": source_relative,
        "target": target.as_posix(),
        "targetParts": [Path(value).as_posix() for value in target_part_values],
        "allowedSources": list(allowed),
        "contents": contents,
        "conflicts": conflicts,
        "sourcePreserved": True,
    }
    plan_id = _plan_id(plan_binding)

    if target.exists() or target.is_symlink():
        if target.is_symlink() or not target.is_dir():
            raise StateError(f"migration target must be a non-symlink directory: {target}")
        if _inventory(target, omit_receipt=True) != contents:
            conflicts.append("target content differs from the compatibility source")
        receipt_path = target / MIGRATION_RECEIPT
        if receipt_path.is_symlink() or not receipt_path.is_file():
            conflicts.append("target migration receipt is missing or unsafe")
        else:
            try:
                receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
            except (OSError, ValueError, json.JSONDecodeError):
                conflicts.append("target migration receipt is invalid")
            else:
                if not isinstance(receipt, dict):
                    conflicts.append("target migration receipt is invalid")
                elif receipt.get("planId") != plan_id:
                    conflicts.append("target migration receipt does not match the source plan")
        status = "conflict" if conflicts else "already-current"

    plan_binding["conflicts"] = conflicts
    if conflicts:
        plan_id = _plan_id(plan_binding)
    return {**plan_binding, "planId": plan_id, "status": status, "applied": False}


def _write_receipt(
    path: Path, payload: dict[str, Any], *, directory_fd: int | None = None
) -> tuple[int | None, tuple[int, int]]:
    temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    stage_name = temporary.name if directory_fd is not None else str(temporary)
    final_name = path.name if directory_fd is not None else str(path)
    identity = None
    descriptor: int | None = None
    opened: int | None = None
    published = False
    withdrawn = False
    try:
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
        opened = os.open(stage_name, flags, 0o600, dir_fd=directory_fd) if directory_fd is not None else os.open(stage_name, flags, 0o600)
        if os.name != "nt":
            os.fchmod(opened, 0o600)
        created = os.fstat(opened)
        identity = (created.st_dev, created.st_ino, created.st_mode)
        with os.fdopen(opened, "w", closefd=False, encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2, sort_keys=True)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        try:
            staged = os.stat(stage_name, dir_fd=directory_fd, follow_symlinks=False) if directory_fd is not None else temporary.lstat()
        except FileNotFoundError as exc:
            raise MigrationRace(f"migration receipt staging entry disappeared; inspect {path.parent} manually") from exc
        if (staged.st_dev, staged.st_ino, staged.st_mode) != identity:
            raise MigrationRace(f"migration receipt staging entry changed; inspect {path.parent} manually")
        try:
            if directory_fd is not None:
                os.link(stage_name, final_name, src_dir_fd=directory_fd, dst_dir_fd=directory_fd, follow_symlinks=False)
                published_entry = os.stat(final_name, dir_fd=directory_fd, follow_symlinks=False)
            else:
                if os.link in os.supports_follow_symlinks:
                    os.link(temporary, path, follow_symlinks=False)
                else:
                    os.link(temporary, path)
                published_entry = path.lstat()
        except FileExistsError as exc:
            raise MigrationRace(f"migration receipt appeared during publication; inspect {path.parent} manually") from exc
        except FileNotFoundError as exc:
            raise MigrationRace(f"migration receipt changed during publication; inspect {path.parent} manually") from exc
        except OSError as exc:
            raise StateError(f"cannot publish the migration receipt {path}: {exc}") from exc
        if (published_entry.st_dev, published_entry.st_ino, published_entry.st_mode) != identity:
            raise MigrationRace(f"migration receipt changed during publication; inspect {path.parent} manually")
        published = True
    finally:
        try:
            if directory_fd is None and opened is not None:
                closing, opened = opened, None
                os.close(closing)
            try:
                current = os.stat(stage_name, dir_fd=directory_fd, follow_symlinks=False) if directory_fd is not None else temporary.lstat()
            except FileNotFoundError:
                current = None
            if current is not None and identity is not None and (current.st_dev, current.st_ino, current.st_mode) == identity:
                try:
                    if directory_fd is not None:
                        os.unlink(stage_name, dir_fd=directory_fd)
                    else:
                        temporary.unlink()
                except FileNotFoundError:
                    pass
            withdrawn = True
        finally:
            if opened is not None:
                if published and directory_fd is not None and withdrawn:
                    descriptor = opened
                else:
                    os.close(opened)
    return (descriptor, (identity[0], identity[1]))


def _replan(plan: dict[str, Any]) -> dict[str, Any]:
    return plan_directory_migration(
        Path(plan["root"]),
        namespace=str(plan["namespace"]),
        source=str(plan["sourceRelative"]),
        allowed_sources=tuple(plan["allowedSources"]),
        target_parts=tuple(plan["targetParts"]),
    )


def apply_directory_migration(plan: dict[str, Any]) -> dict[str, Any]:
    """Apply an unchanged plan by staging and atomically publishing one directory."""

    if plan.get("schemaVersion") != SCHEMA_VERSION:
        raise StateError("unsupported runtime-state migration plan")
    if plan.get("status") == "conflict":
        raise StateError("runtime-state migration plan has conflicts")
    current = _replan(plan)
    if current["planId"] != plan.get("planId"):
        raise StateError("runtime-state migration plan changed; run dry-run again")
    if current["status"] == "already-current":
        return current
    if current["status"] != "planned":
        raise StateError(f"runtime-state migration is not applicable: {current['status']}")

    root = Path(current["root"])
    source = Path(current["source"])
    target = Path(current["target"])
    parent_fd: int | None = None
    stage_name: str | None = None
    stage_fd: int | None = None
    stage_identity = None
    identities: dict[str, _CreatedIdentity] | None = {}
    with ExitStack() as stack:
        if DIR_FD_SUPPORTED:
            parent_fd = stack.enter_context(private_directory_fd(root, *target.parent.relative_to(root).parts))
            stage_name = f".{current['namespace']}-migration-{uuid.uuid4().hex}"
            try:
                os.mkdir(stage_name, mode=0o700, dir_fd=parent_fd)
                stage_fd = os.open(stage_name, _DIRECTORY_FLAGS, dir_fd=parent_fd)
            except OSError as exc:
                raise StateError(f"cannot stage the migration directory: {exc}; inspect {target.parent} manually") from exc
            stack.callback(os.close, stage_fd)
            stage = target.parent / stage_name
        else:
            ensure_private_directory(target.parent, root=root)
            stage = Path(tempfile.mkdtemp(prefix=f".{current['namespace']}-migration-", dir=target.parent))
        try:
            snapshot = os.fstat(stage_fd) if stage_fd is not None else os.lstat(stage)
            staged_names = os.listdir(stage_fd) if stage_fd is not None else os.listdir(stage)
            if staged_names or not stat.S_ISDIR(snapshot.st_mode):
                raise StateError(f"migration staging directory was replaced before it was staged: {stage}")
            if os.name != "nt" and stat.S_IMODE(snapshot.st_mode) != 0o700:
                raise StateError(f"migration staging directory was replaced before it was staged: {stage}")
            stage_identity = (snapshot.st_dev, snapshot.st_ino)
            if stage_fd is not None:
                try:
                    source_fd = os.open(source, _DIRECTORY_FLAGS)
                except OSError as exc:
                    raise StateError(f"migration source must be a non-symlink directory: {source}") from exc
                try:
                    if _inventory_fd(source_fd, omit_receipt=True) != current["contents"]:
                        raise StateError("runtime-state migration source changed while copying; run dry-run again")
                    identities = {}
                    _copy_tree_fd_relative(source_fd, stage_fd, identities, omit_receipt=True)
                    if _inventory_fd(stage_fd) != current["contents"] or _inventory_fd(source_fd, omit_receipt=True) != current["contents"]:
                        raise StateError("runtime-state migration source changed while copying; run dry-run again")
                    _secure_tree_fd(stage_fd, identities)
                    secured = os.fstat(stage_fd)
                    if os.name != "nt" and stat.S_IMODE(secured.st_mode) != 0o700:
                        raise StateError(f"migration staging directory was relaxed while it was being secured: {stage}")
                finally:
                    os.close(source_fd)
            else:
                def ignore_root_receipt(directory: str, names: list[str]) -> set[str]:
                    if Path(directory) == source and MIGRATION_RECEIPT in names:
                        return {MIGRATION_RECEIPT}
                    return set()

                shutil.copytree(source, stage, dirs_exist_ok=True, symlinks=False, ignore=ignore_root_receipt)
                if _inventory(stage) != current["contents"] or _inventory(source, omit_receipt=True) != current["contents"]:
                    raise StateError("runtime-state migration source changed while copying; run dry-run again")
                for path in stage.rglob("*"):
                    path.chmod(0o700 if path.is_dir() else 0o600)
                stage.chmod(0o700)
            receipt = {
                key: current[key]
                for key in (
                    "schemaVersion",
                    "root",
                    "namespace",
                    "source",
                    "sourceRelative",
                    "target",
                    "targetParts",
                    "allowedSources",
                    "contents",
                    "sourcePreserved",
                    "planId",
                )
            }
            receipt.update({"status": "migrated", "applied": True})
            if stage_fd is not None:
                receipt_descriptor, receipt_identity = _write_receipt(stage / MIGRATION_RECEIPT, receipt, directory_fd=stage_fd)
                identities[MIGRATION_RECEIPT] = _CreatedIdentity(receipt_descriptor, receipt_identity[0], receipt_identity[1])
                recorded = os.stat(MIGRATION_RECEIPT, dir_fd=stage_fd, follow_symlinks=False)
                if (recorded.st_dev, recorded.st_ino) != receipt_identity:
                    raise MigrationRace(f"migration receipt was replaced after it was published; inspect {target.parent} manually")
            else:
                _write_receipt(stage / MIGRATION_RECEIPT, receipt)
            try:
                staged = (
                    os.stat(stage_name, dir_fd=parent_fd, follow_symlinks=False) if parent_fd is not None else os.lstat(stage)
                )
            except FileNotFoundError as exc:
                raise MigrationRace(f"migration staging directory changed before publication; inspect {target.parent} manually") from exc
            if (staged.st_dev, staged.st_ino) != stage_identity:
                raise MigrationRace(f"migration staging directory changed before publication; inspect {target.parent} manually")
            try:
                if parent_fd is None:
                    _publish_exclusive_rename(str(stage), str(target))
                else:
                    _publish_exclusive_rename(stage_name, target.name, directory_fd=parent_fd)
            except FileExistsError as exc:
                raise MigrationRace(f"migration target appeared during publication; inspect {target.parent} manually") from exc
            try:
                published = (
                    os.stat(target.name, dir_fd=parent_fd, follow_symlinks=False) if parent_fd is not None else os.lstat(target)
                )
            except OSError as exc:
                raise MigrationRace(f"migration target changed during publication; inspect {target.parent} manually") from exc
            if (published.st_dev, published.st_ino) != stage_identity:
                raise MigrationRace(f"migration target changed during publication; inspect {target.parent} manually")
        except MigrationRace:
            raise
        except StagingResidueError as residue:
            raise type(residue)(f"{residue}; inspect the staging tree under {stage.parent} manually") from residue.__cause__
        except Exception:
            _discard_created_staging(
                stage, identities, stage_identity=stage_identity, parent_fd=parent_fd, name=stage_name, stage_fd=stage_fd
            )
            raise
        finally:
            for entry in (identities or {}).values():
                if entry.descriptor is not None:
                    try:
                        os.close(entry.descriptor)
                    except OSError:
                        pass
    return {**current, "status": "migrated", "applied": True}


def verify_directory_migration(plan: dict[str, Any]) -> dict[str, Any]:
    """Verify the target, receipt, contents, and preserved source for one plan."""

    current = _replan(plan)
    if current["status"] != "already-current" or current["planId"] != plan.get("planId"):
        raise StateError("runtime-state migration verification failed")
    if not Path(current["source"]).is_dir():
        raise StateError("runtime-state migration source is no longer preserved")
    return {**current, "status": "verified"}
