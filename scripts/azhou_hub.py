#!/usr/bin/env python3
"""Harness-neutral setup, diagnostics, information, and verification for Azhou AI Hub."""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
from pathlib import Path
import posixpath
import re
import shlex
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import threading
import time
import tomllib
import uuid
from contextlib import ExitStack, nullcontext, suppress
from typing import Any, Iterable, NamedTuple

SCRIPT_DIRECTORY = Path(__file__).resolve().parent
if str(SCRIPT_DIRECTORY) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIRECTORY))
import azhou_runtime_state


ROOT = Path(__file__).resolve().parents[1]
MIN_PYTHON = (3, 11)
DOCTOR_VERIFY_TIMEOUT_SECONDS = 600
DOCTOR_VERIFY_TAIL_BYTES = 8192
TREEHOUSE_STATE_MAX_BYTES = 16 * 1024 * 1024
COMMANDS = ["doctor", "info", "setup", "verify", "version"]
INSTALL_COMPONENTS = ("hub-skills", "pstack", "agent-rules-books")
BOOK_SKILL_LIST = "skills/super-ask-azhou/references/book-skills.txt"
RECEIPT_SCHEMA = "azhou-ai-hub.install-receipt.v2"
LEGACY_RECEIPT_SCHEMA = "azhou-ai-hub.install-receipt.v1"
LINK_SUPPORTS_DIR_FD = (
    os.link in os.supports_dir_fd and os.open in os.supports_dir_fd and os.mkdir in os.supports_dir_fd
    and hasattr(os, "O_DIRECTORY") and hasattr(os, "O_NOFOLLOW")
)
IGNORED_PACKAGE_PARTS = {".git", ".omc", ".omx", ".venv", "__pycache__", "node_modules"}
HOST_CONFIG_SUFFIXES = {".json", ".toml"}
HOST_SKILL_PATH_PATTERN = re.compile(r"(?<![\w.-])skills/([A-Za-z0-9][A-Za-z0-9_.-]*)/")
RESIDUE_NAME = re.compile(r"^\.(.+)\.(?:stage-[0-9a-f]{32}|previous-[0-9a-f]{32}|[a-z0-9_]{8})$")
CHECKOUT_RECEIPT_NAME = re.compile(r"[^.].*\.json\Z")
KNOWN_RENAMES = {
    "ci-test-reliability": "super-ci-test-reliability",
    "prose-standard": "super-prose-standard",
    "repo-pedant": "super-repo-pedant",
    "lavish": "super-lavish",
    "llm-wiki": "super-llm-wiki",
    "arch-doc": "super-arch-doc",
    "archify": "super-archify",
    "asd-ste100": "super-asd-ste100",
    "ask-azhou": "super-ask-azhou",
    "autoresearch": "super-autoresearch",
    "azhou-doctor": "super-azhou-doctor",
    "azhou-info": "super-azhou-info",
    "azhou-setup": "super-azhou-setup",
    "azhou-verify": "super-azhou-verify",
    "eli5": "super-eli5",
    "excalidraw-diagram": "super-excalidraw-diagram",
    "gh-axi": "super-gh-axi",
    "session-insights": "super-session-insights",
}


class PackageError(RuntimeError):
    """Raised when a source package cannot be copied or compared safely."""


class CopyStageCleanupError(PackageError):
    """A failed copy left staging cleanup unconfirmed."""


class UninstallRecordReview(PackageError):
    """A published record needs a person to inspect its current ownership."""

    def __init__(self, message: str, recovery: dict[str, Any]) -> None:
        super().__init__(message)
        self.recovery = recovery


class ReceiptWriteError(PackageError):
    """A managed receipt could not be published; ``step`` names what clears the cause."""

    def __init__(self, reason: str, step: str, recovery: dict[str, Any] | None = None) -> None:
        super().__init__(reason)
        self.step = step
        self.recovery = recovery


def _setup_failure(target: Path, mode: str, error: str) -> dict[str, Any]:
    return {
        "schema_version": "azhou-ai-hub.setup.v1",
        "status": "fail",
        "mode": mode,
        "target": str(target),
        "applied": False,
        "error": error,
        "skills": [],
    }


def _canonical_json(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _receipt_digest(receipt: dict[str, Any]) -> str:
    payload = dict(receipt)
    payload.pop("integrity_digest", None)
    return hashlib.sha256(_canonical_json(payload)).hexdigest()


def _receipt_bytes(receipt: dict[str, Any]) -> bytes:
    payload = dict(receipt)
    payload["integrity_digest"] = _receipt_digest(payload)
    return _canonical_json(payload) + b"\n"


def _receipt_staging_error(action: str, exc: Exception) -> PackageError:
    return PackageError(f"cannot {action} the managed receipt: {exc}")


def _receipt_directory_in_place(path: Path, directory_fd: int, target: Path) -> bool:
    """True while ``path.parent`` still is the open directory, reached from ``target`` through real directories only."""
    directory = os.fstat(directory_fd)
    observed = _path_identity(path.parent)
    if observed is None or observed[:2] != (directory.st_dev, directory.st_ino):
        return False
    try:
        with azhou_runtime_state.private_directory_fd(target, ".azhou", "hub", "receipts") as reopened:
            reached = os.fstat(reopened)
    except azhou_runtime_state.StateError:
        return False
    return (reached.st_dev, reached.st_ino) == (directory.st_dev, directory.st_ino)


def _verify_receipt_directory(path: Path, directory_fd: int, target: Path) -> None:
    if not _receipt_directory_in_place(path, directory_fd, target):
        raise PackageError("receipt directory changed while the receipt was being written")


def _observe_entry(name: str, directory_fd: int | None = None) -> tuple[os.stat_result | None, OSError | None]:
    """Return the entry at ``name``, None when it is absent, and the error that hid it otherwise."""
    try:
        return os.stat(name, dir_fd=directory_fd, follow_symlinks=False), None
    except FileNotFoundError:
        return None, None
    except OSError as exc:
        return None, exc


def _receipt_entry(name: str, directory_fd: int) -> os.stat_result | None:
    entry, failure = _observe_entry(name, directory_fd)
    if failure is not None:
        raise failure
    return entry


def _read_receipt_entry(name: str, directory_fd: int) -> bytes | None:
    """Read one regular file below ``directory_fd`` without following symlinks, or None when it is not one."""
    try:
        with os.fdopen(os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory_fd), "rb") as handle:
            return handle.read() if stat.S_ISREG(os.fstat(handle.fileno()).st_mode) else None
    except OSError:
        return None


def _path_holds_content(path: Path, content: bytes) -> bool:
    identity = _path_identity(path)
    if identity is None or not stat.S_ISREG(identity[2]):
        return False
    try:
        return path.read_bytes() == content
    except OSError:
        return False


def _entry_step(path: Path, mode: int | None) -> str:
    if mode is not None and not stat.S_ISREG(mode):
        return _clear_entry_step(path, symlink=stat.S_ISLNK(mode))
    return "Run this command again"


def _remove_receipt_entry(name: str, directory_fd: int | None = None) -> bool:
    try:
        os.unlink(name, dir_fd=directory_fd)
    except OSError:
        return False
    return True


def _holds_identity(
    entry: os.stat_result | tuple[int, int, int] | None, identity: tuple[int, ...] | None
) -> bool:
    if entry is None or identity is None:
        return False
    observed = (entry.st_dev, entry.st_ino, entry.st_mode) if isinstance(entry, os.stat_result) else entry
    return observed[:len(identity)] == identity


def _clear_created_entry(name: str, identity: tuple[int, ...] | None, directory_fd: int | None = None) -> bool:
    """Remove the entry this command created at ``name``; True once that name provably no longer holds it."""
    entry, failure = _observe_entry(name, directory_fd)
    if entry is None:
        return failure is None
    if identity is None:
        return False
    if not _holds_identity(entry, identity):
        return True
    return _remove_receipt_entry(name, directory_fd) and _observe_entry(name, directory_fd) == (None, None)


def _link_receipt_exclusively(stage: str, path: Path, directory_fd: int) -> None:
    try:
        os.link(stage, path.name, src_dir_fd=directory_fd, dst_dir_fd=directory_fd, follow_symlinks=False)
    except FileExistsError as exc:
        entry = _receipt_entry(path.name, directory_fd)
        raise ReceiptWriteError(
            f"receipt path appeared while the receipt was being written: {_shell_words([str(path)])}",
            _entry_step(path, entry.st_mode if entry is not None else None),
        ) from exc
    except (OSError, NotImplementedError) as exc:
        raise ReceiptWriteError(
            f"the managed receipt cannot be published exclusively here: {exc}",
            "Resolve the cause, then run this command again",
        ) from exc


def _set_aside_receipt(path: Path, directory_fd: int, replaces: tuple[tuple[int, int, int], str]) -> str:
    """Move the receipt that was read aside under a private name and return that name; anything else is refused."""
    shown = _shell_words([str(path)])
    reason = f"the receipt at {shown} changed while the new one was being written"
    changed = ReceiptWriteError(reason, "Resolve the cause, then run this command again")
    entry = _receipt_entry(path.name, directory_fd)
    if entry is not None and not stat.S_ISREG(entry.st_mode):
        raise ReceiptWriteError(f"receipt path is not a regular file: {shown}", _clear_entry_step(path, symlink=stat.S_ISLNK(entry.st_mode)))
    try:
        current = json.loads(_read_receipt_entry(path.name, directory_fd) or b"")
    except ValueError:
        current = None
    if entry is None or (entry.st_dev, entry.st_ino, entry.st_mode) != replaces[0] or not isinstance(current, dict) or _receipt_digest(current) != replaces[1]:
        raise changed
    backup = f".{path.name}.previous-{uuid.uuid4().hex}"
    try:
        _publish_exclusively(path.name, backup, directory_fd=directory_fd)
    except FileNotFoundError as exc:
        raise changed from exc
    except OSError as exc:
        raise ReceiptWriteError(f"the managed receipt cannot be replaced safely here: {exc}", "Resolve the cause, then run this command again") from exc
    step = "Stop concurrent changes and inspect the receipts directory manually; do not automatically delete or retry"
    displaced, failure = _observe_entry(backup, directory_fd)
    if failure is None and _holds_identity(displaced, replaces[0]):
        return backup
    if _observe_entry(path.name, directory_fd) == (None, None):
        try:
            _publish_exclusively(backup, path.name, directory_fd=directory_fd)
        except OSError:
            pass
    displaced, failure = _observe_entry(backup, directory_fd)
    directory_identity, observed = _open_directory_observation(directory_fd)
    kept = _shell_words([str(Path(observed) / backup)]) if observed else f"{_shell_words([backup])} in that directory"
    if failure is not None:
        raise ReceiptWriteError(
            f"{reason}; the entry moved aside could not be checked afterwards ({failure}) and may still be as {kept}",
            step,
            _receipt_observation(
                path, directory_identity=directory_identity, observed_directory=observed, record_name=backup,
                record_state="unknown", record_identity=None, receipt_identity=replaces[0], cause=str(failure),
            ),
        )
    if displaced is None:
        raise changed
    raise ReceiptWriteError(
        f"{reason}; the entry found in its place could not be put back and is kept as {kept}",
        step,
        _receipt_observation(
            path, directory_identity=directory_identity, observed_directory=observed, record_name=backup,
            record_state="displaced", record_identity=displaced, receipt_identity=replaces[0], cause=reason,
        ),
    )


def _open_directory_observation(directory_fd: int) -> tuple[tuple[int, int, int], str | None]:
    directory = os.fstat(directory_fd)
    identity = (directory.st_dev, directory.st_ino, directory.st_mode)
    return identity, _directory_fd_path(directory_fd, identity)


def _receipt_observation(
    path: Path,
    *,
    directory_identity: tuple[int, int, int] | None,
    observed_directory: str | None,
    record_name: str,
    record_state: str,
    record_identity: os.stat_result | tuple[int, int, int] | None,
    receipt_identity: tuple[int, int, int] | None,
    staging_receipt: str | None = None,
    cause: str | None = None,
) -> dict[str, Any]:
    if isinstance(record_identity, os.stat_result):
        record_identity = (record_identity.st_dev, record_identity.st_ino, record_identity.st_mode)
    return {
        "receipt": str(path),
        "expected_directory": str(path.parent),
        "observed_directory": observed_directory,
        "directory_identity": _identity_payload(directory_identity),
        "record_name": record_name,
        "record_state": record_state,
        "record_identity": _identity_payload(record_identity),
        "receipt_identity": _identity_payload(receipt_identity),
        "staging_receipt": staging_receipt,
        "cause": cause,
        "next_action": (
            "Stop concurrent changes and inspect the receipts directory manually; paths and identities are observations and "
            "may have changed. Do not automatically delete or retry."
        ),
    }


def _stage_write_failure(
    path: Path, stage: Path, owned: tuple[int, int] | None, error: OSError, directory_fd: int | None = None
) -> PackageError:
    """Report a failure before anything was published; the staging file goes only when this command proves it owns it."""
    staging = None if _clear_created_entry(stage.name if directory_fd is not None else str(stage), owned, directory_fd) else str(stage)
    step = "Resolve the cause, then run this command again"
    if staging is None:
        return ReceiptWriteError(f"cannot write the managed receipt: {error}", step)
    if directory_fd is not None:
        directory_identity, observed = _open_directory_observation(directory_fd)
    else:
        directory_identity, observed = _path_identity(path.parent), str(path.parent)
    return ReceiptWriteError(
        f"cannot write the managed receipt: {error}; the staging file written by this command could not be confirmed removed "
        f"and may remain as {_shell_words([staging])}",
        step,
        _receipt_observation(
            path, directory_identity=directory_identity, observed_directory=observed, record_name=path.name,
            record_state="absent", record_identity=None, receipt_identity=None, staging_receipt=staging, cause=str(error),
        ),
    )


def _publication_failure(
    path: Path,
    directory_fd: int,
    descriptor: int,
    owned: tuple[int, int] | None,
    written: tuple[int, int, int] | None,
    content: bytes,
    stage: str,
    backup: str | None,
    published: bool,
    error: Exception,
    target: Path,
    previous: tuple[int, int, int] | None = None,
) -> PackageError:
    """Leave nothing of a failed publication behind, or name exactly what remains and where."""
    original = error if isinstance(error, ReceiptWriteError) else ReceiptWriteError(str(error), _failure_step(error))
    staging = None if _clear_created_entry(stage, owned, directory_fd) else str(path.parent / stage)
    if backup is None and not published and staging is None:
        return original
    receipt, directory = _shell_words([str(path)]), _shell_words([str(path.parent)])
    inspect = f"Stop concurrent changes and inspect {directory} manually; do not automatically delete or retry"
    inspect_moved = "Stop concurrent changes and inspect that directory manually; do not automatically delete or retry"
    entry, hidden = _observe_entry(path.name, directory_fd)
    removed = False
    if published and hidden is None and _holds_identity(entry, written) and _read_receipt_entry(path.name, directory_fd) == content:
        removed = _remove_receipt_entry(path.name, directory_fd)
        entry, hidden = _observe_entry(path.name, directory_fd)
    gone = hidden is None and entry is None
    kept = backup
    if backup is not None and gone and _holds_identity(_observe_entry(backup, directory_fd)[0], previous):
        try:
            _publish_exclusively(backup, path.name, directory_fd=directory_fd)
        except OSError:
            pass
        else:
            kept = None
    if not published and kept is None and staging is None:
        return original
    directory_identity, observed = _open_directory_observation(directory_fd)
    problem = None if _receipt_directory_in_place(path, directory_fd, target) else _receipt_path_problem(path, target)
    in_place = problem is None and _holds_identity(_path_identity(path.parent), directory_identity[:2])
    moved = f"the receipts directory was moved from {directory}"
    if observed and not in_place:
        moved += f" to {_shell_words([observed])}"
    restored = "" if backup is None else ", and the previous receipt is back in place"
    restored_here = "" if backup is None else " The previous receipt is back in place."
    links = os.fstat(descriptor).st_nlink
    state = (
        "absent" if not published else "unknown" if hidden is not None else "withdrawn" if gone and links == 0
        else "present" if _holds_identity(entry, written) else "moved"
    )
    leftover = "" if staging is None else f"; the staging file written by this command could not be confirmed removed and may remain as {_shell_words([staging])}"
    observation = _receipt_observation(
        path, directory_identity=directory_identity, observed_directory=None if in_place else observed, record_name=path.name,
        record_state=state, record_identity=written, receipt_identity=written, staging_receipt=staging, cause=str(error),
    )
    if kept is not None:
        observation["retained_receipt"] = kept
        if observed and not in_place:
            retained = _shell_words([str(Path(observed) / kept)])
        elif in_place:
            retained = _shell_words([str(path.parent / kept)])
        else:
            retained = f"{_shell_words([kept])} in that directory"
        if not published:
            where = f"{original}"
        elif in_place:
            where = f"the receipt published at {receipt} could not be verified"
        else:
            where = moved
        return ReceiptWriteError(
            f"{where}; the previous receipt could not be put back and is kept as {retained}{leftover}",
            inspect if in_place else inspect_moved,
            observation,
        )
    step = inspect if in_place else problem[1] if problem else inspect_moved
    if not published:
        return ReceiptWriteError(f"{original}{leftover}", step, {**observation, **(original.recovery or {}), "staging_receipt": staging})
    residue = observation if staging is not None else None
    if links == 0:
        if in_place:
            if removed:
                message = (
                    f"the receipts directory changed while the receipt was being written and the receipt published at "
                    f"{receipt} was removed again.{restored_here}"
                )
            else:
                message = (
                    f"the receipt published at {receipt} was replaced or moved before it could be verified; the receipt "
                    f"written by this command is no longer on disk.{restored_here}"
                )
            return ReceiptWriteError(f"{message}{leftover}", inspect, residue)
        if problem:
            return ReceiptWriteError(f"{problem[0]}; the receipt written into it was removed{restored}{leftover}", problem[1], residue)
        if observed:
            return ReceiptWriteError(
                f"{moved} while the receipt was being written; the receipt written into it was removed{restored}{leftover}",
                f"Stop concurrent changes, move {_shell_words([observed])} back to {directory} after confirming nothing depends "
                "on it, then run this command again",
                residue,
            )
        return ReceiptWriteError(
            f"{moved} while the receipt was being written; the receipt written into it was removed{restored}{leftover}",
            f"Stop concurrent changes and restore the receipts directory at {directory} manually, then run this command again",
            residue,
        )
    if hidden is not None:
        return ReceiptWriteError(
            f"the receipts directory changed while the receipt was being written, and whether the receipt published at "
            f"{receipt} is still there could not be determined ({hidden}); the receipt written by this command "
            f"(inode {written[1]}) may still be in {directory}{leftover}",
            inspect if in_place else inspect_moved,
            observation,
        )
    reason = "could not be removed" if _holds_identity(entry, written) else "was moved before it could be verified"
    if in_place:
        return ReceiptWriteError(
            f"the receipt published at {receipt} {reason}; the receipt written by this command (inode {written[1]}) may "
            f"still be in {directory}{leftover}",
            inspect,
            observation,
        )
    return ReceiptWriteError(
        f"{moved} while the receipt was being written, and the receipt written into it (inode {written[1]}) {reason}: it "
        f"may still be in that directory{leftover}",
        inspect_moved,
        observation,
    )


def _publish_receipt_through_directory(
    path: Path, directory_fd: int, content: bytes, *, target: Path, replaces: tuple[tuple[int, int, int], str] | None = None
) -> str | None:
    """Publish ``content`` at ``path`` below ``directory_fd``; a receipt only ever appears there through an exclusive link."""
    _verify_receipt_directory(path, directory_fd, target)
    stage = f".{path.name}.stage-{uuid.uuid4().hex}"
    try:
        descriptor = os.open(stage, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=directory_fd)
    except OSError as exc:
        raise _receipt_staging_error("stage", exc) from exc
    handle, published, backup = os.fdopen(descriptor, "wb"), False, None
    owned = written = None
    try:
        try:
            opened = os.fstat(descriptor)
            owned = (opened.st_dev, opened.st_ino)
            os.fchmod(descriptor, 0o600)
            staged = os.fstat(descriptor)
            written = (staged.st_dev, staged.st_ino, staged.st_mode)
            handle.write(content)
            handle.flush()
            os.fsync(descriptor)
        except OSError as exc:
            raise _stage_write_failure(path, path.parent / stage, owned, exc, directory_fd) from exc
        try:
            if not _holds_identity(_receipt_entry(stage, directory_fd), written) or _read_receipt_entry(stage, directory_fd) != content:
                raise ReceiptWriteError(
                    "receipt staging file changed while the receipt was being written",
                    "Stop concurrent changes and inspect the receipts directory manually; do not automatically delete or retry",
                )
            if replaces is not None:
                backup = _set_aside_receipt(path, directory_fd, replaces)
            _link_receipt_exclusively(stage, path, directory_fd)
            published = True
            _verify_receipt_directory(path, directory_fd, target)
            if not _holds_identity(_receipt_entry(path.name, directory_fd), written) or _read_receipt_entry(path.name, directory_fd) != content:
                raise PackageError("receipt changed while it was being written")
        except (OSError, PackageError) as exc:
            raise _publication_failure(
                path, directory_fd, descriptor, owned, written, content, stage, backup, published, exc, target,
                replaces[0] if replaces else None,
            ) from exc
    finally:
        with suppress(OSError):
            handle.close()
    left = [
        f"the {label} could not be confirmed removed and may remain as {_shell_words([str(path.parent / name)])}"
        for label, name, identity in (
            ("staging file written by this command", stage, owned),
            ("previous receipt", backup, replaces[0] if replaces else None),
        )
        if identity is not None and not _clear_created_entry(name, identity, directory_fd)
    ]
    return "; ".join(left) or None


def _link_through_path(source: Path, destination: Path) -> None:
    """Create ``destination`` as another name for ``source``; a ``destination`` that already exists makes it fail."""
    if os.link in os.supports_follow_symlinks:
        os.link(source, destination, follow_symlinks=False)
    else:
        os.link(source, destination)


def _set_aside_receipt_through_path(path: Path, replaces: tuple[tuple[int, int, int], str]) -> Path:
    """Path-based counterpart of ``_set_aside_receipt`` for platforms without directory descriptors."""
    shown = _shell_words([str(path)])
    reason = f"the receipt at {shown} changed while the new one was being written"
    changed = ReceiptWriteError(reason, "Resolve the cause, then run this command again")
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
        current = _path_identity(path)
        unchanged = (
            current is not None and stat.S_ISREG(current[2]) and current == replaces[0]
            and isinstance(loaded, dict) and _receipt_digest(loaded) == replaces[1]
        )
    except (OSError, ValueError):
        unchanged = False
    if not unchanged:
        raise changed
    backup = path.with_name(f".{path.name}.previous-{uuid.uuid4().hex}")
    try:
        _publish_exclusively(path, backup)
    except FileNotFoundError as exc:
        raise changed from exc
    except OSError as exc:
        raise ReceiptWriteError(f"the managed receipt cannot be replaced safely here: {exc}", "Resolve the cause, then run this command again") from exc
    step = "Stop concurrent changes and inspect the receipts directory manually; do not automatically delete or retry"
    displaced, failure = _observe_entry(str(backup))
    if failure is None and _holds_identity(displaced, replaces[0]):
        return backup
    if _observe_entry(str(path)) == (None, None):
        try:
            _publish_exclusively(backup, path)
        except OSError:
            pass
    displaced, failure = _observe_entry(str(backup))
    observation = {
        "directory_identity": _path_identity(path.parent),
        "observed_directory": str(path.parent),
        "record_name": backup.name,
        "receipt_identity": replaces[0],
    }
    if failure is not None:
        raise ReceiptWriteError(
            f"{reason}; the entry moved aside could not be checked afterwards ({failure}) and may still be as {_shell_words([str(backup)])}",
            step,
            _receipt_observation(path, **observation, record_state="unknown", record_identity=None, cause=str(failure)),
        )
    if displaced is None:
        raise changed
    raise ReceiptWriteError(
        f"{reason}; the entry found in its place could not be put back and is kept as {_shell_words([str(backup)])}",
        step,
        _receipt_observation(path, **observation, record_state="displaced", record_identity=displaced, cause=reason),
    )


def _path_publication_failure(
    path: Path,
    owned: tuple[int, int] | None,
    written: tuple[int, int, int] | None,
    content: bytes,
    stage: Path,
    backup: Path | None,
    published: bool,
    error: Exception,
    previous: tuple[int, int, int] | None,
    target: Path,
) -> PackageError:
    """Path-based counterpart of ``_publication_failure``: withdraw only what this command provably wrote."""
    original = error if isinstance(error, ReceiptWriteError) else ReceiptWriteError(str(error), _failure_step(error))
    staging = None if _clear_created_entry(str(stage), owned) else str(stage)
    if backup is None and not published and staging is None:
        return original
    receipt, directory = _shell_words([str(path)]), _shell_words([str(path.parent)])
    inspect = f"Stop concurrent changes and inspect {directory} manually; do not automatically delete or retry"
    entry, hidden = _observe_entry(str(path))
    removed = False
    if published and hidden is None and _holds_identity(entry, written) and _path_holds_content(path, content):
        removed = _remove_receipt_entry(str(path))
        entry, hidden = _observe_entry(str(path))
    gone = hidden is None and entry is None
    kept = backup
    if backup is not None and gone and _holds_identity(_observe_entry(str(backup))[0], previous):
        try:
            _publish_exclusively(backup, path)
        except OSError:
            pass
        else:
            kept = None
    if not published and kept is None and staging is None:
        return original
    problem = _receipt_path_problem(path, target)
    leftover = "" if staging is None else f"; the staging file written by this command could not be confirmed removed and may remain as {_shell_words([staging])}"
    observation = _receipt_observation(
        path, directory_identity=_path_identity(path.parent), observed_directory=None if problem else str(path.parent),
        record_name=path.name,
        record_state=(
            "absent" if not published else "unknown" if hidden is not None else "withdrawn" if gone and removed
            else "present" if _holds_identity(entry, written) else "moved"
        ),
        record_identity=entry, receipt_identity=written, staging_receipt=staging, cause=str(error),
    )
    if kept is not None:
        observation["retained_receipt"] = kept.name
        where = f"{original}" if not published else f"the receipt published at {receipt} could not be verified"
        return ReceiptWriteError(
            f"{where}; the previous receipt could not be put back and is kept as {_shell_words([str(kept)])}{leftover}", inspect, observation
        )
    if not published:
        return ReceiptWriteError(f"{original}{leftover}", inspect, {**observation, **(original.recovery or {}), "staging_receipt": staging})
    if gone:
        restored = " The previous receipt is back in place." if backup is not None else ""
        if not removed:
            return ReceiptWriteError(
                f"the receipt published at {receipt} was moved before it could be verified; the receipt written by this "
                f"command (inode {written[1]}) may still be in {directory}{leftover}{restored}",
                problem[1] if problem else inspect,
                observation,
            )
        if problem:
            message = f"{problem[0]}; the receipt written by this command was removed{', and the previous receipt is back in place' if backup is not None else ''}"
            step = problem[1]
        else:
            message = f"the receipt published at {receipt} could not be verified and the receipt written by this command was removed.{restored}"
            step = inspect
        return ReceiptWriteError(f"{message}{leftover}", step, observation if staging is not None else None)
    if hidden is not None:
        return ReceiptWriteError(
            f"the receipt published at {receipt} could not be checked afterwards ({hidden}); the receipt written by this "
            f"command may still be in {directory}{leftover}",
            inspect,
            observation,
        )
    reason = "could not be removed" if _holds_identity(entry, written) else "was moved before it could be verified"
    return ReceiptWriteError(
        f"the receipt published at {receipt} {reason}; the receipt written by this command may still be in {directory}{leftover}",
        inspect,
        observation,
    )


def _publish_receipt_through_path(
    path: Path, content: bytes, *, target: Path, replaces: tuple[tuple[int, int, int], str] | None = None
) -> str | None:
    """Publish ``content`` at ``path`` without directory descriptors; the receipt only ever appears there through an exclusive link."""
    shown = _shell_words([str(path)])
    if replaces is None:
        current = _path_identity(path)
        if current is not None:
            raise ReceiptWriteError(f"receipt path appeared while the receipt was being written: {shown}", _entry_step(path, current[2]))
    descriptor, stage_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    stage, handle, published, backup = Path(stage_name), os.fdopen(descriptor, "wb"), False, None
    owned = written = None
    try:
        opened = os.fstat(descriptor)
        owned = (opened.st_dev, opened.st_ino)
        if hasattr(os, "fchmod"):
            os.fchmod(descriptor, 0o600)
        staged = os.fstat(descriptor)
        written = (staged.st_dev, staged.st_ino, staged.st_mode)
        handle.write(content)
        handle.flush()
        os.fsync(descriptor)
    except OSError as exc:
        with suppress(OSError):
            handle.close()
        raise _stage_write_failure(path, stage, owned, exc) from exc
    finally:
        with suppress(OSError):
            handle.close()
    try:
        if not _holds_identity(_path_identity(stage), written) or not _path_holds_content(stage, content):
            raise ReceiptWriteError(
                "receipt staging file changed while the receipt was being written", "Resolve the cause, then run this command again"
            )
        if replaces is not None:
            backup = _set_aside_receipt_through_path(path, replaces)
        try:
            _link_through_path(stage, path)
        except FileExistsError as exc:
            entry = _path_identity(path)
            raise ReceiptWriteError(
                f"receipt path appeared while the receipt was being written: {shown}", _entry_step(path, entry[2] if entry else None)
            ) from exc
        except (OSError, NotImplementedError) as exc:
            raise ReceiptWriteError(
                f"the managed receipt cannot be published exclusively here: {exc}", "Resolve the cause, then run this command again"
            ) from exc
        published = True
        problem = _receipt_path_problem(path, target)
        if problem:
            raise ReceiptWriteError(*problem)
        if not _holds_identity(_path_identity(path), written) or not _path_holds_content(path, content):
            raise PackageError("receipt changed while it was being written")
    except (OSError, PackageError) as exc:
        raise _path_publication_failure(
            path, owned, written, content, stage, backup, published, exc, replaces[0] if replaces else None, target
        ) from exc
    left = [
        f"the {label} could not be confirmed removed and may remain as {_shell_words([str(entry)])}"
        for label, entry, identity in (
            ("staging file written by this command", stage, owned),
            ("previous receipt", backup, replaces[0] if replaces else None),
        )
        if entry is not None and identity is not None and not _clear_created_entry(str(entry), identity)
    ]
    return "; ".join(left) or None


def _publish_receipt_behind_path_guard(
    path: Path, leaf: Path, target: Path, content: bytes, replaces: tuple[tuple[int, int, int], str] | None
) -> str | None:
    from azhou_windows_path_guard import PathGuard

    with PathGuard() as guard:
        guard.hold(target, directory=True)
        cursor = target
        for part in leaf.parent.relative_to(target).parts:
            cursor /= part
            try:
                cursor.mkdir(mode=0o700)
                fresh = True
            except FileExistsError:
                fresh = False
            guard.hold(cursor, directory=True, purpose="mutate")
            if fresh and any(cursor.iterdir()):
                shown = _shell_words([str(cursor)])
                raise ReceiptWriteError(
                    f"a receipt directory component created by this command is not empty: {shown}",
                    f"Stop concurrent changes and inspect {shown} manually; do not automatically delete or retry",
                )
            guard.private_mode(cursor)
        problem = _receipt_path_problem(path, target)
        if problem:
            raise ReceiptWriteError(*problem)
        return _publish_receipt_through_path(leaf, content, target=target, replaces=replaces)


def _write_receipt(
    path: Path, receipt: dict[str, Any], *, replaces: tuple[tuple[int, int, int], str] | None = None
) -> str | None:
    """Publish ``receipt`` at ``path``; the return value names what a verified publication could not clean up."""
    path = Path(os.path.abspath(path.expanduser()))
    target_raw = receipt.get("target")
    if not isinstance(target_raw, str) or not target_raw:
        raise PackageError("managed receipt cannot be written without the receipt's explicit target")
    target = Path(target_raw).expanduser().resolve()
    problem = _receipt_path_problem(path, target)
    if problem:
        raise ReceiptWriteError(*problem)
    content = _receipt_bytes(receipt)
    shown = target / ".azhou" / "hub" / "receipts"
    leaf = shown / path.name
    try:
        if azhou_runtime_state.DIR_FD_SUPPORTED:
            with azhou_runtime_state.private_directory_fd(target, ".azhou", "hub", "receipts") as directory_fd:
                return _publish_receipt_through_directory(leaf, directory_fd, content, target=target, replaces=replaces)
        elif os.name == "nt":
            return _publish_receipt_behind_path_guard(path, leaf, target, content, replaces)
        else:
            raise PackageError("safe receipt publication is unavailable on this platform")
    except azhou_runtime_state.StateError as exc:
        problem = _receipt_path_problem(path, target)
        raise ReceiptWriteError(str(exc), problem[1] if problem else _receipt_chain_step(shown)) from exc
    except PackageError as exc:
        if isinstance(exc, ReceiptWriteError):
            raise
        problem = _receipt_path_problem(path, target)
        raise ReceiptWriteError(str(exc), problem[1] if problem else _failure_step(exc)) from exc


def _unconfirmed_publication(error: BaseException) -> dict[str, Any] | None:
    return error.recovery if isinstance(error, ReceiptWriteError) and error.recovery else None


def _receipt_may_remain(recovery: dict[str, Any] | None) -> bool:
    """True when a recovery observation says something this command wrote may still be on disk."""
    return bool(recovery) and (recovery.get("record_state") in ("present", "moved", "unknown") or recovery.get("staging_receipt") is not None)


def _load_receipt(path: Path) -> tuple[dict[str, Any] | None, str | None]:
    try:
        payload = json.loads(path.expanduser().read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return None, f"cannot read receipt: {exc}"
    if not isinstance(payload, dict) or payload.get("schema") not in (LEGACY_RECEIPT_SCHEMA, RECEIPT_SCHEMA):
        return None, "receipt_invalid: unsupported receipt schema"
    if payload.get("integrity_digest") != _receipt_digest(payload):
        return None, "receipt_invalid: integrity digest mismatch"
    for key in ("target", "mode", "skills", "source_root"):
        if key not in payload:
            return None, f"receipt_invalid: missing {key}"
    if any(not isinstance(payload.get(key), str) or not payload.get(key) for key in ("target", "mode", "source_root")):
        return None, "receipt_invalid: malformed path or mode field"
    if payload["mode"] not in {"link", "copy"} or not isinstance(payload["skills"], list) or len(payload["skills"]) != 1:
        return None, "receipt_invalid: malformed fields"
    item = payload["skills"][0]
    if not isinstance(item, dict) or any(not isinstance(item.get(key), str) or not item.get(key) for key in ("name", "source", "source_root", "source_digest", "destination", "installed_digest")):
        return None, "receipt_invalid: malformed skill item"
    if payload.get("lifecycle_state", "active") not in ("active", "uninstalled"):
        return None, "receipt_invalid: unsupported lifecycle state"
    if payload.get("lifecycle_state") == "uninstalled" and payload["schema"] != RECEIPT_SCHEMA:
        return None, "receipt_invalid: legacy receipt cannot record an uninstall"
    if payload["schema"] == RECEIPT_SCHEMA:
        if _receipt_identity(item.get("installed_identity")) is None:
            return None, "receipt_invalid: malformed installed identity"
    elif item.get("installed_identity") != payload["mode"]:
        return None, "receipt_invalid: malformed legacy installed identity"
    if payload["schema"] == RECEIPT_SCHEMA and payload.get("lifecycle_state") != "uninstalled" and not _receipt_path_error(path, Path(payload["target"])):
        try:
            marker = _uninstall_marker(path, payload)
            if marker.parent.is_symlink():
                raise PackageError("uninstall records directory is a symlink")
            if marker.exists() or marker.is_symlink():
                if marker.is_symlink() or _path_identity(marker) != _path_identity(path):
                    raise PackageError("uninstall record does not match receipt")
                payload["lifecycle_state"] = "uninstalled"
            else:
                marker_directory = None
                try:
                    marker_directory = marker.parent.lstat()
                except FileNotFoundError:
                    pass
                if marker_directory is not None and not stat.S_ISDIR(marker_directory.st_mode):
                    raise PackageError("uninstall records path is not a directory")
                if marker_directory is None:
                    return payload, None
                identity = _path_identity(path)
                if identity is None or identity[1] == 0:
                    raise PackageError("cannot verify receipt identity")
                for candidate in marker.parent.iterdir():
                    candidate_stat = candidate.lstat()
                    if (candidate_stat.st_dev, candidate_stat.st_ino, candidate_stat.st_mode) == identity:
                        payload["lifecycle_state"] = "uninstalled"
                        payload["_uninstall_record_ambiguous"] = True
                        return payload, "receipt_invalid: receipt identity matches a differently named uninstall record; stop and inspect both records before retrying"
        except (OSError, ValueError, PackageError, azhou_runtime_state.StateError) as exc:
            payload["_uninstall_record_unverifiable"] = True
            return payload, f"receipt_invalid: cannot check uninstall record: {exc}"
    return payload, None


def _uninstall_marker(path: Path, receipt: dict[str, Any]) -> Path:
    identity = _path_identity(path)
    recorded = _receipt_identity(receipt["skills"][0].get("installed_identity"))
    if identity is None or recorded is None:
        raise PackageError("receipt identity cannot be proven")
    identity = (recorded[0], identity[1], identity[2])
    name = hashlib.sha256(_canonical_json([path.name, identity, receipt["integrity_digest"]])).hexdigest()
    try:
        return azhou_runtime_state.state_path(Path(receipt["target"]), "hub", "uninstalled", name)
    except azhou_runtime_state.StateError as exc:
        raise PackageError(str(exc)) from exc


def _directory_fd_path(fd: int, identity: tuple[int, int, int]) -> str | None:
    """Return a verified path observation, never an authority for mutation."""
    try:
        if sys.platform == "darwin":
            import fcntl

            raw = fcntl.fcntl(fd, fcntl.F_GETPATH, bytes(1024))
            name = os.fsdecode(raw.split(b"\0", 1)[0])
        elif sys.platform.startswith("linux"):
            name = os.readlink(f"/proc/self/fd/{fd}")
        else:
            return None
        candidate = Path(name)
        return str(candidate) if candidate.is_absolute() and _path_identity(candidate) == identity else None
    except (OSError, ValueError, AttributeError):
        return None


def _uninstall_record_observation(fd: int, marker: Path, receipt: Path, identity: tuple[int, int, int]) -> dict[str, Any]:
    directory = os.fstat(fd)
    directory_identity = (directory.st_dev, directory.st_ino, directory.st_mode)
    try:
        entry = os.stat(marker.name, dir_fd=fd, follow_symlinks=False)
        entry_identity = (entry.st_dev, entry.st_ino, entry.st_mode)
        state = "present"
    except FileNotFoundError:
        entry_identity, state = None, "missing"
    except (OSError, NotImplementedError, TypeError):
        entry_identity, state = None, "unknown"
    return _uninstall_recovery(
        marker, receipt, identity, directory_identity,
        _directory_fd_path(fd, directory_identity), state, entry_identity,
    )


def _windows_uninstall_record_observation(
    marker: Path, receipt: Path, identity: tuple[int, int, int],
    directory_identity: tuple[int, int, int] | None,
) -> dict[str, Any]:
    observed_directory = None
    entry_identity = None
    state = "unknown"
    if directory_identity is not None and _path_identity(marker.parent) == directory_identity:
        observed_directory = str(marker.parent)
        try:
            entry = marker.lstat()
            entry_identity = (entry.st_dev, entry.st_ino, entry.st_mode)
            state = "present"
        except FileNotFoundError:
            state = "missing"
        except OSError:
            pass
    return _uninstall_recovery(
        marker, receipt, identity, directory_identity, observed_directory, state, entry_identity,
    )


def _uninstall_recovery(
    marker: Path, receipt: Path, identity: tuple[int, int, int],
    directory_identity: tuple[int, int, int] | None,
    observed_directory: str | None, state: str, entry_identity: tuple[int, int, int] | None,
) -> dict[str, Any]:
    return {
        "receipt": str(receipt),
        "expected_directory": str(marker.parent),
        "observed_directory": observed_directory,
        "directory_identity": _identity_payload(directory_identity),
        "record_name": marker.name,
        "record_state": state,
        "record_identity": _identity_payload(entry_identity),
        "receipt_identity": _identity_payload(identity),
        "next_action": "Stop concurrent changes and inspect the receipt and record manually; paths and identities are observations and may have changed. Do not automatically delete or retry.",
    }


def _verify_uninstall_record(path: Path, receipt: dict[str, Any], target: Path, identity: tuple[int, int, int], target_identity: tuple[int, int, int], marker: Path) -> None:
    if _receipt_path_error(path, target) or _path_identity(target) != target_identity or path.is_symlink() or _path_identity(path) != identity or _path_identity(marker) != identity:
        raise PackageError("receipt changed while uninstall was running")
    current, error = _load_receipt(path)
    if error or current is None or current.get("integrity_digest") != receipt.get("integrity_digest") or current.get("lifecycle_state") != "uninstalled":
        raise PackageError("receipt changed while uninstall was running")


def _mark_receipt_uninstalled(path: Path, receipt: dict[str, Any], target: Path, identity: tuple[int, int, int], target_identity: tuple[int, int, int]) -> None:
    path = path.expanduser().absolute()
    if _receipt_path_error(path, target) or path.is_symlink() or _path_identity(path) != identity:
        raise PackageError("receipt changed while uninstall was running")
    current, error = _load_receipt(path)
    if error or current is None or current.get("integrity_digest") != receipt.get("integrity_digest"):
        raise PackageError("receipt changed while uninstall was running")
    marker = _uninstall_marker(path, receipt)
    observation = None
    try:
        if LINK_SUPPORTS_DIR_FD:
            flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
            with ExitStack() as stack:
                def open_directory(name: str | Path, *, parent: int | None = None) -> int:
                    fd = os.open(name, flags, dir_fd=parent)
                    stack.callback(os.close, fd)
                    return fd
                root_fd = open_directory(target)
                root_stat = os.fstat(root_fd)
                if (root_stat.st_dev, root_stat.st_ino, root_stat.st_mode) != target_identity:
                    raise PackageError("target changed while uninstall was running")
                azhou_fd = open_directory(".azhou", parent=root_fd)
                hub_fd = open_directory("hub", parent=azhou_fd)
                src_fd = open_directory("receipts", parent=hub_fd)
                try:
                    os.mkdir("uninstalled", mode=0o700, dir_fd=hub_fd)
                except FileExistsError:
                    pass
                dst_fd = open_directory("uninstalled", parent=hub_fd)
                src_stat, dst_stat = os.fstat(src_fd), os.fstat(dst_fd)
                src_identity = (src_stat.st_dev, src_stat.st_ino, src_stat.st_mode)
                dst_identity = (dst_stat.st_dev, dst_stat.st_ino, dst_stat.st_mode)
                if dst_stat.st_mode & 0o077:
                    raise PackageError("uninstall records directory is not private")
                if _path_identity(path.parent) != src_identity or _path_identity(marker.parent) != dst_identity:
                    raise PackageError("receipt directory changed while uninstall was running")
                try:
                    os.link(path.name, marker.name, src_dir_fd=src_fd, dst_dir_fd=dst_fd, follow_symlinks=False)
                    _verify_uninstall_record(path, receipt, target, identity, target_identity, marker)
                except (OSError, ValueError, PackageError) as exc:
                    raise UninstallRecordReview(str(exc), _uninstall_record_observation(dst_fd, marker, path, identity)) from exc
                observation = _uninstall_record_observation(dst_fd, marker, path, identity)
        elif os.name == "nt":
            from azhou_windows_path_guard import PathGuard

            with PathGuard() as guard:
                guard.hold(path.parent, directory=True)
                if _receipt_path_error(path, target) or _path_identity(path) != identity or _path_identity(target) != target_identity:
                    raise PackageError("receipt changed while uninstall was running")
                azhou_runtime_state.ensure_private_directory(marker.parent, root=target)
                guard.hold(marker.parent, directory=True)
                guard.hold(path, directory=False)
                current, error = _load_receipt(path)
                if error or current is None or _path_identity(path) != identity or current.get("integrity_digest") != receipt.get("integrity_digest"):
                    raise PackageError("receipt changed while uninstall was running")
                directory_identity = _path_identity(marker.parent)
                try:
                    os.link(path, marker, follow_symlinks=False)
                    _verify_uninstall_record(path, receipt, target, identity, target_identity, marker)
                except (OSError, ValueError, PackageError) as exc:
                    recovery = _windows_uninstall_record_observation(marker, path, identity, directory_identity)
                    raise UninstallRecordReview(str(exc), recovery) from exc
                observation = _windows_uninstall_record_observation(marker, path, identity, directory_identity)
        else:
            raise PackageError("safe uninstall recording is unavailable on this platform")
    except azhou_runtime_state.StateError as exc:
        raise PackageError(str(exc)) from exc
    try:
        _verify_uninstall_record(path, receipt, target, identity, target_identity, marker)
    except (OSError, ValueError, PackageError) as exc:
        if observation is not None:
            raise UninstallRecordReview(str(exc), observation) from exc
        raise


def _clear_entry_step(entry: Path, *, symlink: bool) -> str:
    shown = _shell_words([str(entry)])
    action = f"Remove the symlink {shown}" if symlink else f"Move {shown} elsewhere"
    return f"{action} after confirming nothing depends on it, then run this command again"


def _receipt_chain_step(receipts: Path) -> str:
    return (
        f"Check {_shell_words([str(receipts)])} and every directory above it up to the target: remove any symlink and "
        "move any non-directory elsewhere after confirming nothing depends on it, then run this command again"
    )


def _failure_step(error: BaseException) -> str:
    if isinstance(error, ReceiptWriteError):
        return error.step
    if isinstance(error, CopyStageCleanupError):
        return "Stop concurrent changes and inspect the staging path manually; do not automatically delete or retry."
    return "Resolve the cause, then run this command again"


def _receipt_path_problem(path: Path, target: Path) -> tuple[str, str] | None:
    """Name why a receipt location is unsafe and the one step that clears it."""
    if RESIDUE_NAME.fullmatch(path.name):
        return (
            f"{path.name} is a name Hub commands keep for their own staging and backup files",
            "Choose another receipt name and run this command again",
        )
    state_root = target.expanduser() / ".azhou" / "hub"
    try:
        target = target.expanduser().resolve()
        state_root = azhou_runtime_state.state_path(target, "hub")
        allowed = azhou_runtime_state.state_path(target, "hub", "receipts")
        raw = path.expanduser()
        for component in (raw, allowed, state_root):
            if component.is_symlink():
                return f"receipt path contains a symlink: {_shell_words([str(component)])}", _clear_entry_step(component, symlink=True)
        for component, label in ((state_root, "target/.azhou/hub"), (allowed, "target/.azhou/hub/receipts")):
            if component.exists() and not component.is_dir():
                return f"{label} exists and is not a directory: {_shell_words([str(component)])}", _clear_entry_step(component, symlink=False)
        if raw.resolve(strict=False).parent != allowed.resolve(strict=False):
            return (
                "receipt path must be directly inside target/.azhou/hub/receipts",
                f"Run this command again with --receipt {_shell_words([str(allowed / raw.name)])}",
            )
    except PermissionError as exc:
        return (
            str(exc),
            "Stop concurrent changes and restore read and search access to "
            f"{_shell_words([str(state_root / 'receipts')])} and every directory above it up to the target, then run this "
            "command again",
        )
    except (OSError, ValueError, azhou_runtime_state.StateError) as exc:
        return str(exc), _receipt_chain_step(state_root / "receipts")
    return None


def _receipt_path_error(path: Path, target: Path) -> str | None:
    problem = _receipt_path_problem(path, target)
    if problem is None:
        return None
    return f"{problem[0]}. Nothing on disk was changed. {problem[1]}"


def _mutation_lock(target: Path):
    target = target.expanduser().resolve()
    try:
        lock = azhou_runtime_state.state_path(target, "hub", "mutation.lock")
    except azhou_runtime_state.StateError as exc:
        raise PackageError(str(exc)) from exc
    class Lock:
        def __enter__(self):
            try:
                target.mkdir(parents=True, exist_ok=True)
                azhou_runtime_state.ensure_private_directory(lock.parent, root=target)
                lock.mkdir()
            except (OSError, azhou_runtime_state.StateError) as exc:
                raise PackageError(f"mutation lock unavailable: {exc}") from exc
            return self
        def __exit__(self, *_args):
            try:
                lock.rmdir()
            except OSError:
                pass
    return Lock()


def migrate_receipt_namespace(
    *,
    target: Path,
    root: Path,
    apply: bool,
    plan_id: str | None,
) -> dict[str, Any]:
    target = target.expanduser().resolve()
    try:
        source = azhou_runtime_state.relative_path(target, ".azhou-ai-hub/receipts")
        if not source.exists():
            return {
                "status": "nothing-to-migrate",
                "applied": False,
                "message": "nothing to migrate",
                "source": source.as_posix(),
            }
        for receipt_path in sorted(source.iterdir(), key=lambda path: path.name):
            if receipt_path.is_symlink() or not receipt_path.is_file() or receipt_path.suffix != ".json":
                raise PackageError(f"legacy receipt source contains an unsupported entry: {receipt_path.name}")
            receipt, error = _load_receipt(receipt_path)
            if error or receipt is None:
                raise PackageError(error or f"cannot validate legacy receipt: {receipt_path.name}")
            if Path(receipt["target"]).resolve() != target:
                raise PackageError(f"legacy receipt target mismatch: {receipt_path.name}")
            if Path(receipt["source_root"]).resolve() != (root / "skills").resolve():
                raise PackageError(f"legacy receipt source mismatch: {receipt_path.name}")
            state, details = _receipt_item_state(receipt["skills"][0], receipt["mode"], target, root, receipt=receipt, receipt_path=receipt_path)
            if state != "current":
                raise PackageError(f"legacy receipt identity cannot be verified: {details}")
        plan = azhou_runtime_state.plan_directory_migration(
            target,
            namespace="hub",
            source=".azhou-ai-hub/receipts",
            allowed_sources=(".azhou-ai-hub/receipts",),
            target_parts=("receipts",),
        )
        if not apply:
            return plan
        if not plan_id:
            raise PackageError("--apply requires the reviewed --plan-id")
        if plan_id != plan["planId"]:
            raise PackageError("receipt migration plan changed; run dry-run again")
        result = azhou_runtime_state.apply_directory_migration(plan)
        azhou_runtime_state.verify_directory_migration(result)
        return result
    except azhou_runtime_state.StateError as exc:
        raise PackageError(str(exc)) from exc
    except OSError as exc:
        raise PackageError(f"cannot apply the receipt namespace migration: {exc}") from exc


def _interrupted_receipt_details(receipts: Path, name: str, private: list[Path]) -> str:
    """Name the private files that hold the only copies of the receipt missing at ``name``."""
    final = _shell_words([str(receipts / name)])
    listed = ", ".join(_shell_words([str(path)]) for path in private)
    roles = []
    if any(".previous-" in path.name for path in private):
        roles.append("a .previous- file holds the receipt as it was before that command")
    if any(".previous-" not in path.name for path in private):
        roles.append("a staging file holds what that command wrote instead")
    them = "them" if len(private) > 1 else "it"
    restore = "restore it" if len(private) == 1 else "restore the right one"
    return (
        f"the receipt {final} is missing while an interrupted Hub command left {listed} behind, where "
        f"{' and '.join(roles)}. Nothing on disk was changed. Do not move or delete {them}: inspect {them} and {restore} as "
        f"{final} first, then run this command again"
    )


def _unreadable_receipts_details(shown: str, exc: OSError) -> str:
    return (
        f"the receipts below {shown} cannot be read ({exc}), so whether one of them records an uninstall cannot be "
        "determined. Nothing on disk was changed. Stop concurrent changes and restore read and search access to "
        f"{shown} and every directory above it up to the target, then run this command again"
    )


def _receipt_entries(target: Path) -> tuple[list[tuple[Path, str | None]], list[Path], str | None, bool]:
    """List the receipt files below target/.azhou/hub/receipts.

    The third item explains why whether they record an uninstall cannot be determined, with the step that clears it; the
    last item is True when no receipts directory exists below the target.
    """
    shown = _shell_words([str(target.expanduser().resolve() / ".azhou" / "hub" / "receipts")])
    try:
        receipts = azhou_runtime_state.state_path(target, "hub", "receipts")
    except azhou_runtime_state.StateError as exc:
        return [], [], (
            f"whether a receipt below {shown} records an uninstall cannot be determined: {exc}. Nothing on disk was changed. "
            f"{_receipt_chain_step(target.expanduser().resolve() / '.azhou' / 'hub' / 'receipts')}"
        ), False
    except OSError as exc:
        return [], [], _unreadable_receipts_details(shown, exc), False
    try:
        names = sorted(os.listdir(receipts))
    except FileNotFoundError:
        return [], [], None, True
    except NotADirectoryError:
        if not os.path.lexists(receipts):
            return [], [], None, True
        return [], [], (
            f"target/.azhou/hub/receipts exists and is not a directory: {_shell_words([str(receipts)])}. Nothing on disk "
            f"was changed. {_clear_entry_step(receipts, symlink=False)}"
        ), False
    except OSError as exc:
        return [], [], _unreadable_receipts_details(shown, exc), False
    readable: list[tuple[Path, str | None]] = []
    unsupported: list[Path] = []
    residue: list[Path] = []
    for name in names:
        path = receipts / name
        try:
            info = path.lstat()
        except OSError as exc:
            readable.append((path, f"cannot read receipt: {exc}"))
            continue
        if not stat.S_ISREG(info.st_mode):
            unsupported.append(path)
        elif RESIDUE_NAME.fullmatch(name):
            residue.append(path)
        else:
            readable.append((path, None))
    private: dict[str, list[Path]] = {}
    for path in residue:
        private.setdefault(RESIDUE_NAME.fullmatch(path.name)[1], []).append(path)
    interrupted = [
        _interrupted_receipt_details(receipts, name, paths)
        for name, paths in private.items()
        if name not in names and any(".previous-" in path.name for path in paths)
    ]
    if interrupted:
        return [], [], "; ".join(interrupted), False
    if unsupported:
        listed = ", ".join(_shell_words([str(path)]) for path in unsupported)
        singular = len(unsupported) == 1
        return [], [], (
            f".azhou/hub/receipts contains {'an unsupported entry' if singular else 'unsupported entries'}: {listed}. "
            "Only regular receipt files may stay here. Nothing on disk was changed. Move "
            f"{'it' if singular else 'them'} out of {_shell_words([str(receipts)])} (not into a subdirectory of it), "
            "then run this command again"
        ), False
    return readable, residue, None, False


def _inspect_hub_receipts(root: Path, target: Path) -> tuple[str, str, dict[str, dict[str, Any]]]:
    managed_receipts: dict[str, dict[str, Any]] = {}
    readable, residue, problem, absent = _receipt_entries(target)
    if problem:
        return "fail", problem, managed_receipts
    if absent:
        return "pass", "no checkout-managed receipts in .azhou/hub/receipts", managed_receipts
    receipts = target.expanduser().resolve() / ".azhou" / "hub" / "receipts"
    failures: list[str] = []
    ignored: list[Path] = []
    scanned = 0
    for path, _unreadable in readable:
        receipt, error = _load_receipt(path)
        if path.name == azhou_runtime_state.MIGRATION_RECEIPT and (error or "").startswith("receipt_invalid"):
            continue
        if error and not error.startswith("receipt_invalid") and not CHECKOUT_RECEIPT_NAME.fullmatch(path.name):
            ignored.append(path)
            continue
        scanned += 1
        if error or receipt is None:
            failures.append(f"{path.name}: {error or 'receipt invalid'}")
            continue
        if Path(receipt["target"]).resolve() != target:
            failures.append(f"{path.name}: target mismatch")
            continue
        if Path(receipt["source_root"]).resolve() != (root / "skills").resolve():
            failures.append(f"{path.name}: canonical source mismatch")
            continue
        item = receipt["skills"][0]
        state, details = _receipt_item_state(item, receipt["mode"], target, root, receipt=receipt, receipt_path=path)
        managed_receipts[item["name"]] = {"receipt": receipt, "state": state, "details": details}
        if receipt.get("lifecycle_state") == "uninstalled":
            if state != "missing":
                failures.append(
                    f"{path.name}: {_uninstalled_conflict_details(path, receipt, target, root, then='run this command again')}"
                )
        elif state == "missing":
            failures.append(f"{path.name}: {_missing_artifact_details(path, target, root)}")
        elif state != "current":
            failures.append(f"{path.name}: {details}")
    if failures:
        return "fail", "; ".join(failures), managed_receipts
    verified = f"{scanned} checkout-managed receipt(s) verified in .azhou/hub/receipts"
    leftovers = [*residue, *ignored]
    if not leftovers:
        return "pass", verified, managed_receipts
    notes = []
    if residue:
        notes.append(
            "an interrupted Hub command left "
            + ", ".join(_shell_words([str(path)]) for path in residue) + " behind"
        )
    if ignored:
        singular = len(ignored) == 1
        notes.append(
            ", ".join(_shell_words([str(path)]) for path in ignored)
            + (" is not a receipt and was ignored" if singular else " are not receipts and were ignored")
        )
    singular = len(leftovers) == 1
    return "warn", (
        f"{verified}; {' and '.join(notes)}. Nothing on disk was changed. Confirm no Hub command "
        f"is still writing receipts here, then move {'it' if singular else 'them'} out of {_shell_words([str(receipts)])} "
        "(not into a subdirectory of it), then run this command again"
    ), managed_receipts


def _new_receipt(root: Path, target: Path, mode: str, rows: list[dict[str, str]]) -> dict[str, Any]:
    return {
        "schema": RECEIPT_SCHEMA,
        "operation_id": str(uuid.uuid4()),
        "timestamp": int(time.time()),
        "repo_commit": revision_info(root)["commit"],
        "source_root": str((root / "skills").resolve()),
        "target_requested": str(target),
        "target": str(target.resolve()),
        "mode": mode,
        "skills": [
            {
                "name": row["name"],
                "source": row["source"],
                "source_root": str((root / "skills").resolve()),
                "source_digest": row.get("source_digest", ""),
                "destination": row["destination"],
                "installed_identity": _identity_payload(_path_identity(Path(row["destination"]))),
                "installed_digest": row.get("installed_digest", row.get("source_digest", "")),
            }
            for row in rows
            if row.get("source")
        ],
    }


def canonical_skills(root: Path = ROOT) -> list[str]:
    """Return canonical skill names from the repository package surface."""
    skills_root = root / "skills"
    if not skills_root.is_dir():
        return []
    return sorted(path.parent.name for path in skills_root.glob("*/SKILL.md") if path.is_file())


def _git_command(root: Path, *arguments: str) -> str | None:
    try:
        result = subprocess.run(
            ["git", *arguments],
            cwd=root,
            check=False,
            capture_output=True,
            text=True, encoding="utf-8",
        )
    except OSError:
        return None
    if result.returncode:
        return None
    return result.stdout.strip()


def revision_info(root: Path = ROOT) -> dict[str, Any]:
    status = _git_command(root, "status", "--porcelain")
    return {
        "commit": _git_command(root, "rev-parse", "HEAD") or "unknown",
        "branch": _git_command(root, "branch", "--show-current") or "unknown",
        "dirty": None if status is None else bool(status),
    }


def _python_version_details() -> str:
    version = ".".join(str(part) for part in sys.version_info[:3])
    return f"{version}; requires {'.'.join(str(part) for part in MIN_PYTHON)}+"


def info_payload(root: Path = ROOT) -> dict[str, Any]:
    return {
        "schema_version": "azhou-ai-hub.info.v1",
        "project": "azhou-ai-hub",
        "repository": str(root.resolve()),
        "revision": revision_info(root),
        "python": {
            "executable": sys.executable,
            "version": ".".join(str(part) for part in sys.version_info[:3]),
            "minimum": ".".join(str(part) for part in MIN_PYTHON),
        },
        "installable_skills": canonical_skills(root),
        "optional_integrations": ["pstack", "azhou-agent-inspector", "agent-compatibility", "cursor-toolkit"],
        "integration_entry": "python scripts/azhou_hub.py integrations list --json",
        "primary_commands": COMMANDS,
        "commands": COMMANDS,
        "verification_command": "python3 scripts/verify.py",
        "support_matrix": "docs/support-matrix.md",
        "runtime_state": {
            "root": ".azhou",
            "namespaces": ["super-ask-azhou", "hub", "super-repo-pedant"],
            "compatibility_sources": [
                ".azhou-ai-hub/receipts",
                ".azhou/repo-pedant",
                ".repo-pedant",
            ],
        },
    }


def version_payload(root: Path = ROOT) -> dict[str, Any]:
    revision = revision_info(root)
    return {
        "schema_version": "azhou-ai-hub.version.v1",
        "commit": revision["commit"],
        "branch": revision["branch"],
        "dirty": revision["dirty"],
        "release_version": None,
        "version_authority": "git revision; no installed release metadata is claimed",
    }


def _is_package_path(path: Path, root: Path) -> bool:
    try:
        relative = path.relative_to(root)
    except ValueError:
        return False
    return not any(part in IGNORED_PACKAGE_PARTS for part in relative.parts) and path.name != ".DS_Store"


def _package_files(source: Path) -> list[Path]:
    files: list[Path] = []
    for path in source.rglob("*"):
        if not _is_package_path(path, source):
            continue
        if path.is_symlink():
            raise PackageError(f"package contains unsupported symlink: {path.relative_to(source)}")
        if path.is_file():
            files.append(path)
    return sorted(files, key=lambda path: path.relative_to(source).as_posix())


def _package_digest(source: Path, *, executable_aware: bool) -> str:
    digest = hashlib.sha256()
    for path in _package_files(source):
        relative = path.relative_to(source).as_posix()
        digest.update(relative.encode("utf-8"))
        digest.update(b"\0")
        if executable_aware:
            digest.update(b"executable" if path.stat().st_mode & 0o111 else b"regular")
            digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def package_digest(source: Path) -> str:
    return _package_digest(source, executable_aware=True)


def _legacy_package_digest(source: Path) -> str:
    """Reproduce the v1 receipt digest for an explicit one-way upgrade."""
    return _package_digest(source, executable_aware=False)


def _same_resolved_path(left: Path, right: Path) -> bool:
    try:
        return left.resolve() == right.resolve()
    except OSError:
        return False


def _target_root_error(target: Path) -> str | None:
    cursor = target
    while not cursor.exists() and cursor != cursor.parent:
        cursor = cursor.parent
    if cursor.exists() and not cursor.is_dir():
        if cursor == target:
            return "target root exists and is not a directory"
        return f"target ancestor is not a directory: {cursor}"
    return None


def canonical_source(root: Path, name: str) -> Path:
    return _skill_source(root / "skills", name)


def _skill_source(directory: Path, name: str) -> Path:
    if not name or Path(name).name != name or name in {".", ".."}:
        raise PackageError(f"invalid canonical skill name: {name!r}")
    skills_root = directory.resolve()
    source = (skills_root / name).resolve()
    try:
        source.relative_to(skills_root)
    except ValueError as exc:
        raise PackageError(f"skill source escapes canonical root: {name!r}") from exc
    return source


def _links_identical_package(source: Path, resolved: Path) -> bool:
    """True when a destination symlink already points at canonical package content identical to the source."""
    if _same_resolved_path(source, resolved):
        return True
    try:
        if not (resolved / "SKILL.md").is_file():
            return False
        return package_digest(resolved) == package_digest(source)
    except (OSError, PackageError):
        return False


def _foreign_destination_details(what: str, *, symlink: bool = False) -> str:
    if symlink:
        removal = "remove that symlink after confirming nothing depends on it"
    else:
        removal = "check it for local edits and move it out of the target"
    return f"{what}. This CLI never overwrites it. Nothing on disk was changed. To install here, {removal}, then run this command again"


def inspect_installation(source: Path, destination: Path, mode: str) -> tuple[str, str]:
    if not (source / "SKILL.md").is_file():
        return "conflict", "canonical source package is missing SKILL.md"
    if destination.is_symlink():
        if mode == "link" and _same_resolved_path(source, destination):
            return "current", "canonical symlink already installed"
        resolved = destination.resolve()
        if _links_identical_package(source, resolved):
            return "conflict-same-source", f"destination symlink already links an identical canonical package at {resolved}"
        return "conflict", _foreign_destination_details(f"destination symlink resolves to {resolved}", symlink=True)
    if not destination.exists():
        return "planned", f"will {mode} canonical package"
    if not destination.is_dir():
        return "conflict", _foreign_destination_details("destination exists and is not a directory")
    if mode == "copy":
        try:
            if package_digest(source) == package_digest(destination):
                return "current", "installed copy matches canonical package digest"
        except (OSError, PackageError) as exc:
            return "conflict", f"cannot compare package digest: {exc}"
    return "conflict", _foreign_destination_details(
        "destination exists with different or unowned content, such as a copy installed from an earlier checkout or edited locally"
    )


def _path_identity(path: Path) -> tuple[int, int, int] | None:
    try:
        stat = path.lstat()
    except OSError:
        return None
    return stat.st_dev, stat.st_ino, stat.st_mode


def _identity_payload(identity: tuple[int, int, int] | None) -> dict[str, int] | None:
    if identity is None:
        return None
    return {"device": identity[0], "inode": identity[1], "mode": identity[2]}


def _receipt_identity(value: object) -> tuple[int, int, int] | None:
    if not isinstance(value, dict):
        return None
    fields = value.get("device"), value.get("inode"), value.get("mode")
    if any(not isinstance(field, int) or isinstance(field, bool) for field in fields):
        return None
    device, inode, mode = fields
    if device < 0 or inode <= 0 or mode <= 0:
        return None
    return device, inode, mode


def _identity_matches_beyond_device(observed: tuple[int, int, int] | None, recorded: tuple[int, int, int]) -> bool:
    return observed is not None and observed[1] == recorded[1] and observed[2] == recorded[2]


def _remove_exact_installation(
    source: Path,
    destination: Path,
    mode: str,
    expected_identity: tuple[int, int, int] | None = None,
) -> bool:
    """Remove only an artifact that still exactly matches the canonical source."""
    try:
        if expected_identity is not None and not _identity_matches_beyond_device(_path_identity(destination), expected_identity):
            return False
        status, _ = inspect_installation(source, destination, mode)
        if status != "current":
            return False
        if expected_identity is not None and not _identity_matches_beyond_device(_path_identity(destination), expected_identity):
            return False
        if destination.is_symlink() or destination.is_file():
            destination.unlink()
        else:
            shutil.rmtree(destination)
    except (OSError, PackageError):
        return False
    return True


def _remove_created_installation(
    destination: Path,
    mode: str,
    expected_identity: tuple[int, int, int],
    expected_digest: str,
) -> bool:
    """Remove only the artifact proven to have been created by this operation."""
    try:
        if _path_identity(destination) != expected_identity:
            return False
        if mode == "link":
            if not destination.is_symlink() or os.readlink(destination) != expected_digest:
                return False
        elif not destination.is_dir() or package_digest(destination) != expected_digest:
            return False
        if destination.is_symlink() or destination.is_file():
            destination.unlink()
        else:
            shutil.rmtree(destination)
    except (OSError, PackageError):
        return False
    return True


def _publish_exclusively(source: Path | str, destination: Path | str, *, directory_fd: int | None = None) -> None:
    """Rename ``source`` onto ``destination``, which must not exist yet; nothing is ever replaced."""
    azhou_runtime_state._publish_exclusive_rename(os.fspath(source), os.fspath(destination), directory_fd=directory_fd)


def _copy_package(source: Path, destination: Path) -> None:
    stage = None
    operation = f"create staging directory under {destination.parent}"
    try:
        destination.parent.mkdir(parents=True, exist_ok=True)
        stage = Path(tempfile.mkdtemp(prefix=f".{destination.name}.stage-", dir=destination.parent))
        operation = f"read package files from {source}"
        for path in _package_files(source):
            relative = path.relative_to(source)
            target = stage / relative
            operation = f"create staging subdirectory {target.parent}"
            target.parent.mkdir(parents=True, exist_ok=True)
            operation = f"copy into staging file {target} from {path}"
            shutil.copy2(path, target, follow_symlinks=False)
        operation = f"publish staged skill from {stage} to {destination}"
        try:
            _publish_exclusively(stage, destination)
        except OSError as exc:
            winerror = getattr(exc, "winerror", None)
            if winerror not in (5, 32, 33):
                raise
            raise PackageError(
                f"cannot {operation} (WinError {winerror}): {exc}. No overwrite or automatic retry was attempted. "
                "If rollback is clean, confirm no unexpected destination, staging directory, or receipt remains, stop "
                "concurrent changes, and start with a fresh dry run. If the error persists, check write access and ask "
                "your system administrator to inspect file locks; do not bypass security controls."
            ) from exc
    except Exception as exc:
        cleanup = ""
        if stage is not None:
            shutil.rmtree(stage, ignore_errors=True)
            cleanup = f" Staging cleanup could not be confirmed at {stage}. Do not reapply until it is inspected."
            try:
                stage.lstat()
            except FileNotFoundError:
                cleanup = ""
            except OSError:
                pass
        if isinstance(exc, OSError):
            error_type = CopyStageCleanupError if cleanup else PackageError
            raise error_type(f"cannot {operation}: {exc}{cleanup}") from exc
        if cleanup and isinstance(exc, PackageError):
            raise CopyStageCleanupError(f"{exc}{cleanup}") from exc
        raise


def setup_skills(
    *,
    root: Path,
    target: Path,
    skills: Iterable[str],
    mode: str,
    dry_run: bool,
    receipt_path: Path | None = None,
    plan_id: str | None = None,
    book_skills: frozenset[str] = frozenset(),
) -> dict[str, Any]:
    if mode not in {"copy", "link"}:
        raise ValueError(f"unsupported setup mode: {mode}")
    if book_skills and receipt_path is not None:
        raise PackageError("managed setup receipts are available for canonical Hub Skills")

    target = target.expanduser().resolve()
    if receipt_path is not None:
        if receipt_path.name.casefold() == azhou_runtime_state.MIGRATION_RECEIPT.casefold():
            return _setup_failure(
                target, mode,
                f"{receipt_path.name} is reserved for migration metadata. Nothing on disk was changed. "
                "Choose another receipt name and run this command again",
            )
        receipt_error = _receipt_path_error(receipt_path, target)
        if receipt_error:
            return _setup_failure(target, mode, receipt_error)
    target_error = _target_root_error(target)
    if target_error:
        return _setup_failure(target, mode, target_error)
    rows: list[dict[str, str]] = []
    for name in sorted(set(skills)):
        try:
            source = (
                _skill_source(root / "packages" / "agent-rules-books" / "skills", name)
                if name in book_skills else canonical_source(root, name)
            )
        except PackageError as exc:
            rows.append(
                {
                    "name": name,
                    "status": "conflict",
                    "details": str(exc),
                    "source": "",
                    "destination": str(target / name),
                }
            )
            continue
        destination = target / name
        status, details = inspect_installation(source, destination, mode)
        rows.append(
            {
                "name": name,
                "status": status,
                "details": details,
                "source": str(source),
                "destination": str(destination),
                "source_digest": package_digest(source) if source.exists() else "",
            }
        )

    receipt_current = False
    if receipt_path is None:
        blockers = _default_receipt_blockers(root, target, rows)
        for row in rows:
            if row["name"] in blockers:
                row["status"], row["details"] = "conflict", blockers[row["name"]]
    else:
        receipt_exists = receipt_path.expanduser().exists()
        current_rows = [row for row in rows if row["status"] == "current"]
        planned_rows = [row for row in rows if row["status"] == "planned"]
        existing_receipt, receipt_error = _load_receipt(receipt_path) if receipt_exists else (None, None)
        if current_rows and not receipt_exists:
            for row in current_rows:
                row["status"] = "conflict"
                row["details"] = "managed setup cannot adopt an existing installation without its receipt"
        elif planned_rows and receipt_exists:
            for row in planned_rows:
                row["status"] = "conflict"
                row["details"] = (
                    _unconfirmed_uninstall_details(receipt_path, existing_receipt, receipt_error)
                    or receipt_error
                    or _existing_receipt_details(existing_receipt, receipt_path, target, root, row["name"])
                    or "managed receipt already exists; use repair or uninstall"
                )
        elif current_rows and receipt_exists:
            if not _receipt_describes(receipt_error, existing_receipt, target, root, mode, current_rows[0]["name"]):
                for row in current_rows:
                    row["status"] = "conflict"
                    row["details"] = (
                        _unconfirmed_uninstall_details(receipt_path, existing_receipt, receipt_error)
                        or receipt_error
                        or "managed receipt does not match the current installation"
                    )
            else:
                state, details = _receipt_item_state(
                    existing_receipt["skills"][0], mode, target, root,
                    receipt=existing_receipt, receipt_path=receipt_path, after_archive="run this command again",
                )
                if state != "current":
                    for row in current_rows:
                        row["status"] = "conflict"
                        row["details"] = details
                else:
                    receipt_current = True
        elif rows and receipt_exists and _receipt_describes(receipt_error, existing_receipt, target, root, mode, rows[0]["name"]):
            state, details, own = _owned_installation_state(existing_receipt, receipt_path, target, root)
            if state == "conflict":
                for row in rows:
                    if row["status"] == "conflict":
                        row["details"] = details if own else f"{row['details']}; {details}"
        own_name = receipt_path.expanduser().name
        for row in planned_rows:
            if row["status"] != "planned":
                continue
            reasons = [
                unconfirmed or (
                    _ambiguous_uninstall_details(path) if receipt.get("_uninstall_record_ambiguous")
                    else _uninstalled_receipt_details(path) if receipt.get("lifecycle_state") == "uninstalled"
                    else _absent_installation_details(receipt, path, target, root)
                )
                for path, receipt, unconfirmed in _receipts_describing(target, root, row["name"])
                if unconfirmed or path.name != own_name
            ]
            if reasons:
                row["status"], row["details"] = "conflict", "; ".join(reasons)

    plan = {
        "schema": "azhou-ai-hub.setup-plan.v1",
        "mode": mode,
        "target": str(target),
        "managed": receipt_path is not None,
        "receipt": str(receipt_path.expanduser().resolve()) if receipt_path is not None else None,
        "skills": [
            {
                "name": row["name"],
                "status": row["status"],
                "source": row["source"],
                "destination": row["destination"],
                "source_digest": row.get("source_digest", ""),
            }
            for row in rows
        ],
    }
    computed_plan_id = hashlib.sha256(_canonical_json(plan)).hexdigest()
    if not dry_run and plan_id is None:
        return _setup_failure(target, mode, "setup apply requires the reviewed --plan-id") | {"planId": computed_plan_id}
    if not dry_run and plan_id is not None and plan_id != computed_plan_id:
        return _setup_failure(target, mode, "setup plan changed; run dry-run again") | {"planId": computed_plan_id}

    real_conflict = any(row["status"] == "conflict" for row in rows)
    same_source_conflict = any(row["status"] == "conflict-same-source" for row in rows)
    if real_conflict or (same_source_conflict and not dry_run):
        payload = {
            "schema_version": "azhou-ai-hub.setup.v1",
            "status": "fail",
            "mode": mode,
            "target": str(target),
            "applied": False,
            "skills": rows,
        }
        payload["planId"] = computed_plan_id
        return payload

    if same_source_conflict:
        return {
            "schema_version": "azhou-ai-hub.setup.v1",
            "status": "dry_run_same_source",
            "mode": mode,
            "target": str(target),
            "applied": False,
            "skills": rows,
            "planId": computed_plan_id,
        }

    if dry_run:
        return {
            "schema_version": "azhou-ai-hub.setup.v1",
            "status": "dry_run",
            "mode": mode,
            "target": str(target),
            "applied": False,
            "skills": rows,
            "planId": computed_plan_id,
            **({"planned_receipt": plan["receipt"]} if receipt_path is not None and not receipt_current else {}),
        }

    if receipt_current:
        return {
            "schema_version": "azhou-ai-hub.setup.v1",
            "status": "pass",
            "mode": mode,
            "target": str(target),
            "applied": False,
            "receipt": str(receipt_path.expanduser().resolve()),
            "skills": rows,
            "planId": computed_plan_id,
        }

    try:
        target.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        return _setup_failure(target, mode, f"cannot create target root: {exc}") | {"planId": computed_plan_id}
    created: list[tuple[Path, tuple[int, int, int], str]] = []
    rollback_failed = False

    def roll_back(reason: str) -> bool:
        failed = False
        for created_path, identity, proof in reversed(created):
            row = next(item for item in rows if Path(item["destination"]) == created_path)
            if _remove_created_installation(created_path, mode, identity, proof):
                if row["status"] == "installed":
                    row["status"], row["details"] = (
                        "rolled_back",
                        f"canonical package {mode} installed, then removed when the setup was rolled back: {reason}",
                    )
                else:
                    row["details"] += " The partly installed artifact was removed too."
            else:
                failed = True
                left = " Its installed artifact was left in place."
                if row["status"] == "installed":
                    row["status"] = "left_in_place"
                    left = ""
                    row["details"] = (
                        f"canonical package {mode} installed; left in place because it changed or could not be removed: {reason}"
                    )
                row["details"] += left + " Stop concurrent changes and inspect it manually; do not automatically delete or retry."
        return failed

    for row in rows:
        if row["status"] != "planned":
            continue
        source = Path(row["source"])
        destination = Path(row["destination"])
        published_without_proof = False
        try:
            if mode == "link":
                destination.symlink_to(source, target_is_directory=True)
            else:
                _copy_package(source, destination)
            published_without_proof = True
            identity = _path_identity(destination)
            if identity is None:
                raise PackageError("installed artifact identity cannot be proven")
            proof = os.readlink(destination) if mode == "link" else package_digest(destination)
            created.append((destination, identity, proof))
            published_without_proof = False
            if mode == "copy" and proof != row["source_digest"]:
                raise PackageError("installed copy does not match the reviewed source digest")
            if package_digest(source) != row["source_digest"]:
                raise PackageError("canonical source changed during setup")
        except (OSError, PackageError) as exc:
            row["status"] = "error"
            details = str(exc)
            if mode == "link" and getattr(exc, "winerror", None) == 1314:
                details = (
                    "Windows denied symbolic link creation (WinError 1314). "
                    "Preview setup again with --mode copy and apply its new plan ID for a standalone snapshot. "
                    "To keep links, enable Developer Mode or use a terminal with symlink creation privilege."
                )
            if published_without_proof:
                details += (
                    f" Ownership of the published artifact at {destination} could not be proven. "
                    "Stop concurrent changes and inspect it manually; do not automatically delete or retry."
                )
            row["details"] = details
            rollback_failed = roll_back(details) or published_without_proof or isinstance(exc, CopyStageCleanupError)
            break
        row["status"] = "installed"
        row["details"] = f"canonical package {mode} installed"

    if not any(row["status"] == "error" for row in rows):
        for row in rows:
            if row["status"] != "installed":
                continue
            source = Path(row["source"])
            destination = Path(row["destination"])
            proof = next(((identity, proof) for path, identity, proof in created if path == destination), None)
            try:
                if proof is None or package_digest(source) != row["source_digest"]:
                    raise PackageError("canonical source changed during final setup verification")
                if mode == "copy":
                    if package_digest(destination) != row["source_digest"] or proof[1] != row["source_digest"]:
                        raise PackageError("installed copy changed during final setup verification")
                elif _path_identity(destination) != proof[0] or not destination.is_symlink() or os.readlink(destination) != proof[1]:
                    raise PackageError("installed link changed during final setup verification")
            except (OSError, PackageError) as exc:
                row["status"] = "error"
                row["details"] = str(exc)
                rollback_failed = roll_back(str(exc))
                break

    failed = any(row["status"] in {"conflict", "error"} for row in rows)
    payload = {
        "schema_version": "azhou-ai-hub.setup.v1",
        "status": "fail" if failed else "pass",
        "mode": mode,
        "target": str(target),
        "applied": True,
        "skills": rows,
    }
    if failed:
        payload["status"] = "partial" if rollback_failed else "rolled_back"
        payload["applied"] = False
        payload["planId"] = computed_plan_id
        return payload
    if receipt_path is not None:
        receipt_failure = "managed receipt finalization failed"
        try:
            receipt = _new_receipt(root, target, mode, rows)
            for item in receipt["skills"]:
                if package_digest(Path(item["source"])) != item["source_digest"]:
                    raise PackageError("canonical source changed before receipt finalization")
                state, details = _receipt_item_state(item, mode, target, root)
                if state != "current":
                    raise PackageError(f"installed artifact verification failed: {details}")
                item["installed_digest"] = item["source_digest"] if mode == "link" else package_digest(Path(item["destination"]))
            receipt_failure = f"cannot publish managed receipt at {plan['receipt']}"
            leftover = _write_receipt(receipt_path, receipt)
            payload["receipt"] = plan["receipt"]
            if leftover:
                payload["warning"] = leftover
        except (OSError, PackageError) as exc:
            rollback_failed = roll_back(f"{receipt_failure}: {exc}")
            recovery = _unconfirmed_publication(exc)
            payload["status"] = "partial" if rollback_failed or recovery else "rolled_back"
            payload["applied"] = False
            failure = f"{receipt_failure}: {exc}. "
            if rollback_failed and recovery:
                failure += (
                    "Some installed skills could not be removed and are left in place, as their rows say, and a receipt "
                    "written by this command may remain too. Stop concurrent changes and inspect them manually; do not "
                    "automatically delete or retry"
                )
            elif rollback_failed:
                failure += (
                    "Some installed skills could not be removed and are left in place, as their rows say. "
                    "Stop concurrent changes and inspect them manually; do not automatically delete or retry"
                )
            elif recovery:
                failure += f"The skills in this plan were installed and then removed. {_failure_step(exc)}"
            else:
                failure += (
                    "The skills in this plan were installed and then removed; nothing from this setup remains on disk. "
                    f"{_failure_step(exc)}"
                )
            payload["error"] = failure
            if recovery:
                payload["recovery"], payload["next_action"] = recovery, _failure_step(exc)
    payload["planId"] = computed_plan_id
    return payload


class CodexPstackInstall:
    @staticmethod
    def plan(args: argparse.Namespace, *, workspace: Path, root: Path) -> dict[str, Any]:
        import integration_pstack

        executable = args.codex_bin or shutil.which("codex")
        if not executable:
            raise PackageError("pstack requires Codex CLI; pass its executable with --codex-bin")
        home = args.codex_home or workspace / ".azhou" / "hub" / "targets" / "pstack"
        plan = integration_pstack.make_plan(
            source=None, workspace=workspace, codex_home=home, codex_bin=Path(executable),
            coexistence=True, hub_root=root,
        )
        print(f"pstack Codex home: {plan['codex_home']}")
        print(f"pstack source: {plan['source']['source']}")
        print(f"Codex executable: {plan['codex_bin']}")
        print("pstack will be available on demand with SessionStart auto-routing off.")
        return plan

    @staticmethod
    def apply(plan: dict[str, Any], *, workspace: Path, root: Path) -> None:
        import integration_pstack

        result = integration_pstack.apply_plan(plan, plan_id=plan["plan_id"], hub_root=root)
        if result["status"] != "installation-verified":
            raise PackageError(f"pstack verification returned {result['status']}")
        launch = ["env", f"CODEX_HOME={plan['codex_home']}", plan["codex_bin"], "-C", str(workspace)]
        print(f"Open a Codex session with pstack using:\n  {shlex.join(launch)}")


class InstallHost(NamedTuple):
    label: str
    session_kind: str
    skill_directory: Path
    pstack: CodexPstackInstall | None = None
    experimental: bool = False

    def validate_options(self, args: argparse.Namespace, selected: set[str]) -> None:
        if self.pstack is None and ("pstack" in selected or args.codex_bin or args.codex_home):
            raise PackageError(
                f"{self.label} does not support pstack or Codex-only options; "
                "select only hub-skills and/or agent-rules-books and omit Codex-only options"
            )


PROJECT_SKILL_DIRECTORY = Path(".agents") / "skills"
INSTALL_HOSTS = {
    "codex": InstallHost("Codex", "chat", PROJECT_SKILL_DIRECTORY, pstack=CodexPstackInstall()),
    "antigravity-desktop": InstallHost(
        "Antigravity Desktop", "conversation", PROJECT_SKILL_DIRECTORY, experimental=True,
    ),
}


def install_components(args: argparse.Namespace, *, root: Path) -> int:
    """Review component plans, then apply them to one project."""
    import integration_common

    selected = set(INSTALL_COMPONENTS if args.all else args.component)
    skill_plan = None
    pstack_plan = None
    copies_needed = False
    completed_skills = False

    def check_skill_target() -> None:
        if target.parent.is_symlink() or target.is_symlink():
            raise PackageError(f"project skill directory uses a symlink: {target}")

    try:
        host = INSTALL_HOSTS.get(args.host)
        if host is None:
            raise PackageError(f"unsupported install host: {args.host!r}")
        host.validate_options(args, selected)
        if host.experimental:
            print(f"Target host: {host.label} (experimental)")
        workspace = args.workspace.expanduser().resolve()
        target = workspace / host.skill_directory
        if not workspace.is_dir():
            raise PackageError(f"workspace must be an existing project directory: {workspace}")
        names = set(canonical_skills(root)) if "hub-skills" in selected else set()
        if "hub-skills" in selected and not names:
            raise PackageError("the Hub Skills catalog is empty")
        books = frozenset()
        if "agent-rules-books" in selected:
            books = frozenset((root / BOOK_SKILL_LIST).read_text(encoding="utf-8").splitlines())
            if not books or books & set(canonical_skills(root)):
                raise PackageError("book catalog is empty or overlaps the canonical skill catalog")
        if names or books:
            check_skill_target()
            skill_args = {
                "root": root, "target": target, "skills": names | books,
                "mode": "copy", "book_skills": books,
            }
            skill_plan = setup_skills(**skill_args, dry_run=True)
            print(f"Project skill directory: {target}")
            for row in skill_plan["skills"]:
                print(f"  {row['name']}: {row['status']}. {row['details']}")
            if skill_plan["status"] != "dry_run":
                raise PackageError(
                    skill_plan.get("error")
                    or "one or more skills have conflicts, so no skill was installed; resolve each conflicting skill "
                    "row, then run this command again"
                )
            copies_needed = any(row["status"] == "planned" for row in skill_plan["skills"])
        pstack = host.pstack if "pstack" in selected else None
        if pstack is not None:
            pstack_plan = pstack.plan(args, workspace=workspace, root=root)
        if args.dry_run:
            print("No files changed.")
            return 0
        if not copies_needed and pstack_plan is None:
            print("The selected skills are already installed. No files changed.")
            return 0
        try:
            choice = input("Apply this installation plan? [y/N] ")
        except EOFError:
            choice = ""
        if choice.strip().lower() not in {"y", "yes"}:
            print("Installation canceled. No files changed.")
            return 1

        if copies_needed:
            check_skill_target()
            with _mutation_lock(target):
                installed = setup_skills(**skill_args, dry_run=False, plan_id=skill_plan["planId"])
            if installed["status"] != "pass":
                _print_setup(installed)
                return 1
            completed_skills = True
        if pstack is not None and pstack_plan is not None:
            pstack.apply(pstack_plan, workspace=workspace, root=root)
        print("Selected components are installed.")
        if completed_skills and pstack_plan is None:
            print(f"Open a new {host.label} {host.session_kind} in the project to use the installed skills.")
        return 0
    except (PackageError, integration_common.IntegrationError, OSError, UnicodeError) as exc:
        sys.stdout.flush()
        print(f"Install blocked: {exc}", file=sys.stderr)
        if completed_skills:
            print("Project skills were installed. Resolve the pstack error and rerun the same selection.", file=sys.stderr)
        return 1


def _check(name: str, status: str, details: str) -> dict[str, str]:
    return {"name": name, "status": status, "details": details}


def _source_drift_details(
    receipt: dict[str, Any] | None,
    root: Path,
    source: Path,
    *,
    receipt_path: Path | None = None,
    after_archive: str | None = "run managed setup",
) -> str:
    """Explain a stale managed installation; ``after_archive`` names the command for after the receipt is archived."""
    details = "source digest or path no longer matches receipt: this checkout no longer has the package bytes the skill was installed from"
    removal = "run uninstall from that checkout"
    archive = "archive the receipt outside the active receipts directory"
    if receipt is not None and receipt_path is not None:
        path = receipt_path.expanduser().resolve()
        removal = (
            f"run {_hub_command(root, 'uninstall', '--receipt', str(path), '--target', receipt['target'])} "
            "to review the removal and repeat it with --apply"
        )
        archive = f"move {_shell_words([str(path)])} out of {_shell_words([str(path.parent)])}"
    installed_from = (receipt or {}).get("repo_commit")
    recorded = isinstance(installed_from, str) and bool(installed_from) and installed_from != "unknown"
    current = _git_command(root, "rev-parse", "HEAD") if recorded else None
    observed = ""
    back = ""
    if not recorded:
        first = f"recover the source that matches the receipt at {_shell_words([str(source)])}"
    elif current and current != installed_from:
        observed = f"; the receipt was written at commit {installed_from} and this checkout is at {current}"
        first = f"check out {installed_from}"
        back = f"check out {current} again and "
    elif current:
        observed = (
            f"; the receipt was written at commit {installed_from}, the revision this checkout is already at, "
            "so the package bytes changed without a new commit"
        )
        first = "restore the package bytes the receipt recorded"
    else:
        observed = f"; the receipt was written at commit {installed_from}"
        first = f"check out {installed_from}"
    install_again = f". To install again, {back}{after_archive}" if after_archive else ""
    return (
        f"{details}{observed}. Nothing on disk was changed. To remove this installation, {first}, {removal}, "
        f"then {archive}{install_again}"
    )


def _installed_object_state(
    item: dict[str, Any],
    mode: str,
    raw: Path,
    source: Path,
    *,
    legacy_receipt: bool = False,
) -> tuple[str, str]:
    if not raw.exists() and not raw.is_symlink():
        return "missing", "managed artifact is absent"
    installed_identity = _receipt_identity(item.get("installed_identity"))
    if installed_identity is None and not legacy_receipt:
        return "conflict", "receipt lacks installed object identity; run repair --apply to upgrade it"
    if installed_identity is not None and not _identity_matches_beyond_device(_path_identity(raw), installed_identity):
        return "conflict", "managed artifact identity differs from receipt"
    if mode == "link":
        return ("current", "exact managed symlink") if raw.is_symlink() and _same_resolved_path(source, raw) else ("conflict", "destination is not the exact managed symlink")
    if raw.is_symlink() or not raw.is_dir():
        return "conflict", "managed copy is not a directory"
    digest_package = _legacy_package_digest if legacy_receipt else package_digest
    try:
        matches = digest_package(raw) == item.get("installed_digest", item.get("source_digest"))
    except (OSError, PackageError) as exc:
        return "conflict", f"cannot compare package digest: {exc}"
    return ("current", "managed copy matches receipt") if matches else ("conflict", "managed copy digest differs")


def _receipt_item_state(
    item: dict[str, Any],
    mode: str,
    target: Path,
    root: Path,
    *,
    legacy_receipt: bool = False,
    receipt: dict[str, Any] | None = None,
    receipt_path: Path | None = None,
    after_archive: str | None = "run managed setup",
) -> tuple[str, str]:
    try:
        name = item["name"]
        if name not in canonical_skills(root):
            return "conflict", "receipt skill is not canonical"
        source = canonical_source(root, name)
        destination = (target / name).absolute()
        expected = (target / name).absolute()
        if Path(item.get("source", "")).expanduser().resolve() != source or Path(item.get("destination", "")).expanduser().absolute() != expected:
            return "conflict", "receipt source or destination does not match canonical identity"
    except (KeyError, OSError, ValueError) as exc:
        return "conflict", f"receipt_invalid: {exc}"
    digest_package = _legacy_package_digest if legacy_receipt else package_digest
    try:
        matches_source = source.is_dir() and digest_package(source) == item.get("source_digest")
    except (OSError, PackageError) as exc:
        return "conflict", f"cannot compare package digest: {exc}"
    if not matches_source:
        return "conflict", _source_drift_details(
            receipt, root, source, receipt_path=receipt_path, after_archive=after_archive
        )
    return _installed_object_state(item, mode, Path(item["destination"]), source, legacy_receipt=legacy_receipt)


def _receipt_describes(
    receipt_error: str | None,
    receipt: dict[str, Any] | None,
    target: Path,
    root: Path,
    mode: str | None,
    name: str,
) -> bool:
    return bool(
        not receipt_error
        and receipt is not None
        and Path(receipt["target"]).resolve() == target
        and Path(receipt["source_root"]).resolve() == (root / "skills").resolve()
        and (mode is None or receipt["mode"] == mode)
        and receipt["skills"][0]["name"] == name
    )


def _ambiguous_uninstall_details(receipt_path: Path) -> str:
    shown = _shell_words([str(receipt_path)])
    return (f"the receipt at {shown} matches a differently named uninstall record. Nothing on disk was changed. "
            "Stop concurrent changes and inspect both records manually; do not automatically move or retry")


def _unreadable_receipt_details(receipt_path: Path, error: str) -> str:
    path = receipt_path.expanduser().resolve()
    shown, directory = _shell_words([str(path)]), _shell_words([str(path.parent)])
    return (
        f"whether the receipt at {shown} was uninstalled cannot be determined ({error}). Nothing on disk was changed. "
        f"Stop concurrent changes and inspect {directory}, then make {shown} readable as a receipt or move it out of "
        f"{directory} and run this command again"
    )


def _unverifiable_uninstall_details(receipt_path: Path, cause: str) -> str:
    path = receipt_path.expanduser().resolve()
    shown, directory = _shell_words([str(path)]), _shell_words([str(path.parent)])
    return (f"whether the receipt at {shown} was uninstalled cannot be determined ({cause}). Nothing on disk was changed. "
            f"Stop concurrent changes and inspect the uninstall records beside {directory}, then run this command again")


def _unconfirmed_uninstall_details(receipt_path: Path, receipt: dict[str, Any] | None, error: str | None) -> str | None:
    """Explain why whether the receipt at ``receipt_path`` records an uninstall is unknown; None when it is known."""
    if receipt is None:
        return None if not error or error.startswith("receipt_invalid") else _unreadable_receipt_details(receipt_path, error)
    if not receipt.get("_uninstall_record_unverifiable"):
        return None
    return _unverifiable_uninstall_details(receipt_path, (error or "").removeprefix("receipt_invalid: "))


def _uninstalled_receipt_details(
    receipt_path: Path, *, clearing: bool = False, then: str | None = "run this command again"
) -> str:
    path = receipt_path.expanduser().resolve()
    shown, directory = _shell_words([str(path)]), _shell_words([str(path.parent)])
    record = f"{shown} records a completed uninstall of this skill"
    if clearing:
        step = f"Move {shown} out of {directory} to clear it"
    else:
        record = (
            "archive the uninstalled receipt before reinstalling: "
            f"{record}, and no Hub command can repair, switch or remove an installation placed beside it"
        )
        step = f"Move {shown} out of {directory}"
    return f"{record}. Nothing on disk was changed. {step}{f', then {then}' if then else ''}"


def _uninstalled_conflict_details(
    receipt_path: Path, receipt: dict[str, Any], target: Path, root: Path, *, then: str | None = None
) -> str:
    item = receipt["skills"][0]
    destination = Path(item["destination"])
    state, details = _installed_object_state(item, receipt["mode"], destination, canonical_source(root, item["name"]))
    if state == "missing":
        return _uninstalled_receipt_details(receipt_path, clearing=True, then=then)
    path = receipt_path.expanduser().resolve()
    return (
        f"{_shell_words([str(path)])} records a completed uninstall, yet the target still holds "
        f"{_shell_words([str(destination)])} ({details}). Nothing on disk was changed. No Hub command removes content "
        f"beside an uninstalled receipt: check {_shell_words([str(destination)])} for local edits and move it out of the "
        f"target; before reinstalling, also move {_shell_words([str(path)])} out of {_shell_words([str(path.parent)])}"
    )


def _missing_artifact_details(receipt_path: Path, target: Path, root: Path) -> str:
    path = receipt_path.expanduser().resolve()
    preview = _hub_command(root, "repair", "--receipt", str(path), "--target", str(target))
    return (
        f"a managed receipt at {_shell_words([str(path)])} records this skill but its files are absent from the target. "
        f"Nothing on disk was changed. Run {preview} to review the repair, then repeat it with --apply to restore "
        "the managed installation"
    )


def _absent_installation_details(receipt: dict[str, Any], receipt_path: Path, target: Path, root: Path) -> str:
    """Explain an active receipt whose artifact is absent: the repair preview, or the route when the source moved on."""
    state, details = _receipt_item_state(
        receipt["skills"][0], receipt["mode"], target, root,
        receipt=receipt, receipt_path=receipt_path, after_archive="run this command again",
    )
    return _missing_artifact_details(receipt_path, target, root) if state == "missing" else details


def _existing_receipt_details(
    receipt: dict[str, Any] | None,
    receipt_path: Path,
    target: Path,
    root: Path,
    name: str,
) -> str | None:
    if receipt is None:
        return None
    if receipt.get("lifecycle_state") == "uninstalled":
        return _uninstalled_receipt_details(receipt_path)
    if Path(receipt["target"]).resolve() == target and receipt["skills"][0]["name"] == name:
        return _absent_installation_details(receipt, receipt_path, target, root)
    return None


def _owned_installation_state(
    receipt: dict[str, Any], receipt_path: Path, target: Path, root: Path
) -> tuple[str, str, bool]:
    """Return the receipt's state, its explanation and whether the destination still is the receipt's own installation."""
    item = receipt["skills"][0]
    state, details = _receipt_item_state(
        item, receipt["mode"], target, root, receipt=receipt, receipt_path=receipt_path, after_archive="run this command again"
    )
    owned = _installed_object_state(item, receipt["mode"], Path(item["destination"]), canonical_source(root, item["name"]))[0] == "current"
    return state, details, owned


def _stale_managed_installation_details(receipt: dict[str, Any], receipt_path: Path, target: Path, root: Path) -> str | None:
    """Explain a stale managed installation, or None when the receipt is current or does not own the content."""
    state, details, owned = _owned_installation_state(receipt, receipt_path, target, root)
    return details if state == "conflict" and owned else None


def _managed_destination_details(receipt: dict[str, Any], receipt_path: Path, target: Path, root: Path) -> str | None:
    """Explain a conflicting destination a receipt owns, or None when the content is not its installation."""
    state, details, owned = _owned_installation_state(receipt, receipt_path, target, root)
    if state == "conflict":
        return details if owned else None
    if state != "current":
        return None
    path = receipt_path.expanduser().resolve()
    removal = _hub_command(root, "uninstall", "--receipt", str(path), "--target", str(target))
    return (
        f"destination holds the managed {receipt['mode']} installation that {_shell_words([str(path)])} records. "
        f"Nothing on disk was changed. To install here unmanaged, run {removal} to review the removal, repeat it with "
        f"--apply, move {_shell_words([str(path)])} out of {_shell_words([str(path.parent)])}, then run this command again"
    )


def _receipts_describing(target: Path, root: Path, name: str) -> list[tuple[Path, dict[str, Any] | None, str | None]]:
    """List the receipts below target/.azhou/hub/receipts that record ``name`` installed into ``target``.

    Each comes with the explanation to show when whether it records an uninstall is unknown; the receipts directory
    itself stands in for every receipt when it cannot be listed.
    """
    entries, _residue, problem, _absent = _receipt_entries(target)
    if problem:
        return [(target / ".azhou" / "hub" / "receipts", None, problem)]
    found: list[tuple[Path, dict[str, Any] | None, str | None]] = []
    for path, unreadable in entries:
        receipt, error = (None, unreadable) if unreadable else _load_receipt(path)
        unconfirmed = _unconfirmed_uninstall_details(path, receipt, error)
        if unconfirmed is not None and receipt is None and not CHECKOUT_RECEIPT_NAME.fullmatch(path.name):
            continue
        for_target = bool(
            receipt is not None and Path(receipt["target"]).resolve() == target and receipt["skills"][0]["name"] == name
        )
        if (unconfirmed is not None and (receipt is None or for_target)) or (
            for_target and receipt.get("lifecycle_state") == "uninstalled" and (not error or receipt.get("_uninstall_record_ambiguous"))
        ) or _receipt_describes(error, receipt, target, root, None, name):
            found.append((path, receipt, unconfirmed))
    return found


def _default_receipt_blockers(root: Path, target: Path, rows: list[dict[str, str]]) -> dict[str, str]:
    blockers: dict[str, str] = {}
    for row in rows:
        if row["status"] not in {"planned", "conflict", "conflict-same-source", "current"}:
            continue
        reasons: list[str] = []
        for path, receipt, unconfirmed in _receipts_describing(target, root, row["name"]):
            if unconfirmed:
                reasons.append(unconfirmed)
            elif receipt.get("_uninstall_record_ambiguous"):
                reasons.append(_ambiguous_uninstall_details(path))
            elif receipt.get("lifecycle_state") == "uninstalled":
                reasons.append(_uninstalled_receipt_details(path))
            elif row["status"] == "planned":
                reasons.append(_absent_installation_details(receipt, path, target, root))
            elif row["status"] in {"conflict-same-source", "current"}:
                reasons.extend(filter(None, [_stale_managed_installation_details(receipt, path, target, root)]))
            else:
                reasons.extend(filter(None, [_managed_destination_details(receipt, path, target, root)]))
        if reasons:
            blockers[row["name"]] = "; ".join(reasons)
    return blockers


def _lifecycle_report(status: str, rows: list[dict[str, Any]], **extra: Any) -> dict[str, Any]:
    payload = {"schema_version": "azhou-ai-hub.lifecycle.v1", "status": status, "applied": status in {"pass", "partial"}, "skills": rows}
    payload.update(extra)
    return payload


def _receipt_to_replace(receipt_path: Path, receipt: dict[str, Any]) -> tuple[tuple[int, int, int], str]:
    identity = _path_identity(receipt_path.expanduser())
    if identity is None or receipt_path.expanduser().is_symlink():
        raise PackageError("receipt identity cannot be proven")
    return identity, receipt["integrity_digest"]


def repair_receipt(*, receipt_path: Path, target: Path, root: Path, apply: bool) -> dict[str, Any]:
    path_error = _receipt_path_error(receipt_path, target)
    if path_error:
        return _lifecycle_report("fail", [], error=path_error)
    receipt, error = _load_receipt(receipt_path)
    if error:
        return _lifecycle_report("fail", [], error=error)
    try:
        replaces = _receipt_to_replace(receipt_path, receipt)
    except PackageError as exc:
        return _lifecycle_report("fail", [], error=str(exc))
    if receipt.get("lifecycle_state") == "uninstalled":
        return _lifecycle_report("fail", [], error=_uninstalled_receipt_details(receipt_path, then="run managed setup to reinstall"))
    target = target.expanduser().resolve()
    if Path(receipt["target"]).resolve() != target:
        return _lifecycle_report("fail", [], error="receipt_invalid: target mismatch")
    if Path(receipt["source_root"]).resolve() != (root / "skills").resolve():
        return _lifecycle_report("fail", [], error="receipt_invalid: source root mismatch")
    legacy_receipt = receipt["schema"] == LEGACY_RECEIPT_SCHEMA
    rows = []
    for item in receipt["skills"]:
        state, details = _receipt_item_state(
            item,
            receipt["mode"],
            target,
            root,
            legacy_receipt=legacy_receipt,
            receipt=receipt,
            receipt_path=receipt_path,
        )
        if legacy_receipt and state == "current":
            state, details = "upgrade_planned", "will record the current exact artifact identity in a v2 receipt"
        elif state == "missing":
            state = "planned"
        rows.append({"name": item.get("name", ""), "status": state, "details": details, "destination": str(target / item.get("name", ""))})
    if any(row["status"] == "conflict" for row in rows):
        return _lifecycle_report("fail", rows)
    if not apply:
        return _lifecycle_report("dry_run", rows)
    leftover = None
    for row, item in zip(rows, receipt["skills"]):
        if row["status"] == "upgrade_planned":
            try:
                source = canonical_source(root, item["name"])
                destination = Path(row["destination"])
                identity = _path_identity(destination)
                if identity is None:
                    raise PackageError("managed artifact identity cannot be proven")
                item["source_digest"] = package_digest(source)
                item["installed_digest"] = (
                    item["source_digest"]
                    if receipt["mode"] == "link"
                    else package_digest(destination)
                )
                item["installed_identity"] = _identity_payload(identity)
                receipt["schema"] = RECEIPT_SCHEMA
                state, details = _receipt_item_state(item, receipt["mode"], target, root)
                if state != "current":
                    raise PackageError(f"receipt upgrade verification failed: {details}")
                leftover = _write_receipt(receipt_path, receipt, replaces=replaces)
            except (OSError, PackageError) as exc:
                row["status"], row["details"] = "fail", str(exc)
                recovery = _unconfirmed_publication(exc)
                disk = (
                    "A receipt written by this command may remain. " if _receipt_may_remain(recovery)
                    else "Nothing was written by this command. " if recovery
                    else "Nothing on disk was changed. "
                )
                return _lifecycle_report(
                    "partial" if recovery else "fail", rows,
                    error=f"receipt upgrade failed: {exc}. {disk}{_failure_step(exc)}",
                    **({"recovery": recovery, "next_action": _failure_step(exc)} if recovery else {}),
                )
            row["status"] = "upgraded"
            continue
        if row["status"] != "planned":
            continue
        source, destination = canonical_source(root, item["name"]), target / item["name"]
        identity = None
        try:
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.symlink_to(source, target_is_directory=True) if receipt["mode"] == "link" else _copy_package(source, destination)
            identity = _path_identity(destination)
            if identity is None:
                raise PackageError("repaired artifact identity cannot be proven")
            item["installed_identity"] = _identity_payload(identity)
            item["source_digest"] = package_digest(source)
            item["installed_digest"] = item["source_digest"] if receipt["mode"] == "link" else package_digest(destination)
            receipt["schema"] = RECEIPT_SCHEMA
            state, details = _receipt_item_state(item, receipt["mode"], target, root)
            if state != "current":
                raise PackageError(f"repair verification failed: {details}")
            leftover = _write_receipt(receipt_path, receipt, replaces=replaces)
            row["status"], row["details"] = "repaired", "managed artifact restored from its receipt"
        except (OSError, PackageError) as exc:
            restored = _remove_exact_installation(
                source,
                destination,
                receipt["mode"],
                identity,
            )
            row["status"], row["details"] = "fail", str(exc)
            recovery = _unconfirmed_publication(exc)
            failure = f"repair failed verification: {exc}"
            if restored:
                remains = "" if _receipt_may_remain(recovery) else "; nothing from this command remains on disk"
                failure += f". The rebuilt files were removed{remains}. {_failure_step(exc)}"
            return _lifecycle_report(
                "rolled_back" if restored and not recovery else "partial", rows, error=failure,
                **({"recovery": recovery, "next_action": _failure_step(exc)} if recovery else {}),
            )
    return _lifecycle_report("pass", rows, **({"warning": leftover} if leftover else {}))


def uninstall_receipt(*, receipt_path: Path, target: Path, root: Path, apply: bool) -> dict[str, Any]:
    path_error = _receipt_path_error(receipt_path, target)
    if path_error:
        return _lifecycle_report("fail", [], error=path_error)
    receipt, error = _load_receipt(receipt_path)
    if error:
        return _lifecycle_report("fail", [], error=error)
    receipt_identity = _path_identity(receipt_path.expanduser())
    if receipt_identity is None or receipt_path.expanduser().is_symlink():
        return _lifecycle_report("fail", [], error="receipt identity cannot be proven")
    target = target.expanduser().resolve()
    target_identity = _path_identity(target)
    if target_identity is None or not stat.S_ISDIR(target_identity[2]):
        return _lifecycle_report("fail", [], error="target identity cannot be proven")
    if Path(receipt["target"]).resolve() != target:
        return _lifecycle_report("fail", [], error="receipt_invalid: target mismatch")
    if Path(receipt["source_root"]).resolve() != (root / "skills").resolve():
        return _lifecycle_report("fail", [], error="receipt_invalid: source root mismatch")
    rows = []
    identities: dict[str, tuple[int, int, int]] = {}
    for item in receipt["skills"]:
        state, details = _receipt_item_state(
            item, receipt["mode"], target, root, receipt=receipt, receipt_path=receipt_path, after_archive=None
        )
        if receipt.get("lifecycle_state") == "uninstalled" and state != "missing":
            state, details = "conflict", _uninstalled_conflict_details(receipt_path, receipt, target, root)
        if state == "current":
            identity = _receipt_identity(item.get("installed_identity"))
            if identity is None:
                state, details = "conflict", "managed artifact identity cannot be proven"
            else:
                identities[item["name"]] = identity
        rows.append({"name": item.get("name", ""), "status": "already_absent" if state == "missing" else state, "details": details, "destination": str(target / item.get("name", ""))})
    if any(row["status"] == "conflict" for row in rows):
        return _lifecycle_report("fail", rows)
    record_needed = receipt["schema"] == RECEIPT_SCHEMA and receipt.get("lifecycle_state") != "uninstalled"
    if not apply:
        if all(row["status"] == "already_absent" for row in rows):
            details = (
                "The skill files are already absent. Run with --apply to record the uninstall."
                if record_needed else "The skill files are already absent. No action needed."
            )
            return _lifecycle_report("dry_run", rows, details=details)
        return _lifecycle_report("dry_run", rows)
    if record_needed and not LINK_SUPPORTS_DIR_FD and os.name != "nt":
        return _lifecycle_report("fail", rows, error="safe uninstall recording is unavailable on this platform")
    for row in rows:
        if row["status"] == "current":
            item = Path(row["destination"])
            source = canonical_source(root, row["name"])
            try:
                if not _remove_exact_installation(source, item, receipt["mode"], identities[row["name"]]):
                    raise PackageError("managed artifact identity changed before uninstall")
                row["status"] = "removed"
            except (OSError, PackageError) as exc:
                row["status"], row["details"] = "fail", str(exc)
                return _lifecycle_report("partial", rows, error="uninstall failed")
    if record_needed:
        try:
            state, details = _receipt_item_state(receipt["skills"][0], receipt["mode"], target, root)
            if state != "missing":
                raise PackageError(f"uninstall could not confirm absence: {details}")
            _mark_receipt_uninstalled(receipt_path, receipt, target, receipt_identity, target_identity)
        except UninstallRecordReview as exc:
            return _lifecycle_report("partial", rows, error=f"uninstall receipt update failed: {exc}", recovery=exc.recovery)
        except (OSError, ValueError, PackageError) as exc:
            return _lifecycle_report(
                "partial", rows, error=f"uninstall receipt update failed: {exc}",
                next_action="Stop concurrent changes and inspect the receipt and target manually; do not automatically delete or retry.",
            )
    return _lifecycle_report("pass", rows)


def migrate_receipt(*, receipt_path: Path, target: Path, root: Path, mode: str, apply: bool) -> dict[str, Any]:
    path_error = _receipt_path_error(receipt_path, target)
    if path_error:
        return _lifecycle_report("fail", [], error=path_error)
    receipt, error = _load_receipt(receipt_path)
    if error:
        return _lifecycle_report("fail", [], error=error)
    try:
        replaces = _receipt_to_replace(receipt_path, receipt)
    except PackageError as exc:
        return _lifecycle_report("fail", [], error=str(exc))
    if receipt.get("lifecycle_state") == "uninstalled":
        return _lifecycle_report("fail", [], error=_uninstalled_receipt_details(receipt_path, then="run managed setup to reinstall"))
    target = target.expanduser().resolve()
    if Path(receipt["target"]).resolve() != target:
        return _lifecycle_report("fail", [], error="receipt_invalid: target mismatch")
    if Path(receipt["source_root"]).resolve() != (root / "skills").resolve():
        return _lifecycle_report("fail", [], error="receipt_invalid: source root mismatch")
    if receipt["mode"] == mode:
        rows = []
        for item in receipt["skills"]:
            state, details = _receipt_item_state(item, receipt["mode"], target, root, receipt=receipt, receipt_path=receipt_path)
            rows.append({"name": item["name"], "status": state, "details": details})
        if any(row["status"] != "current" for row in rows):
            return _lifecycle_report("fail", rows, error="installation is not exact and current")
        return _lifecycle_report("dry_run" if not apply else "pass", rows, details="already in requested mode")
    if len(receipt["skills"]) != 1:
        return _lifecycle_report("fail", [], error="migrate supports exactly one skill")
    old_target = Path(receipt["target"]).resolve()
    old_rows = []
    for item in receipt["skills"]:
        state, details = _receipt_item_state(
            item, receipt["mode"], old_target, root, receipt=receipt, receipt_path=receipt_path
        )
        old_rows.append({"name": item["name"], "status": state, "details": details})
    if any(row["status"] != "current" for row in old_rows):
        return _lifecycle_report("fail", old_rows, error="old installation is not exact and current")
    new_items = []
    for item in receipt["skills"]:
        destination = target / item["name"]
        state, details = inspect_installation(Path(item["source"]), destination, mode)
        if destination.is_symlink() or destination.is_dir():
            state, details = "planned", "will replace exact managed artifact"
        if state not in {"planned", "current"}:
            return _lifecycle_report("fail", [{"name": item["name"], "status": state, "details": details}])
        new_items.append({"name": item["name"], "source": item["source"], "source_digest": item["source_digest"], "destination": str(destination), "status": state})
    if not apply:
        return _lifecycle_report("dry_run", new_items)
    created: list[tuple[Path, tuple[int, int, int]]] = []
    backups: list[tuple[Path, Path, tuple[int, int, int]]] = []
    installed_identities: dict[Path, tuple[int, int, int]] = {}
    leftover = None
    try:
        target.mkdir(parents=True, exist_ok=True)
        for item in new_items:
            destination = Path(item["destination"])
            stage = destination.parent / f".{destination.name}.migrate-{uuid.uuid4().hex}"
            stage.symlink_to(item["source"], target_is_directory=True) if mode == "link" else _copy_package(Path(item["source"]), stage)
            stage_identity = _path_identity(stage)
            if stage_identity is None:
                raise PackageError("staged artifact identity cannot be proven")
            created.append((stage, stage_identity))
            if mode == "link" and not _same_resolved_path(Path(item["source"]), stage):
                raise PackageError("new symlink verification failed")
            if mode == "copy" and package_digest(stage) != item["source_digest"]:
                raise PackageError("new copy verification failed")
            backup = destination.parent / f".{destination.name}.backup-{uuid.uuid4().hex}"
            old_identity = _path_identity(destination)
            if old_identity is None:
                raise PackageError("old artifact identity cannot be proven")
            _publish_exclusively(destination, backup)
            backups.append((backup, destination, old_identity))
            _publish_exclusively(stage, destination)
            installed_identities[destination] = stage_identity
            current, current_details = _receipt_item_state(
                {
                    **item,
                    "source": item["source"],
                    "destination": str(destination),
                    "name": item["name"],
                    "source_digest": item["source_digest"],
                    "installed_identity": _identity_payload(stage_identity),
                    "installed_digest": item["source_digest"],
                },
                mode,
                target,
                root,
            )
            if current != "current":
                raise PackageError(f"new installation verification failed: {current_details}")
        updated = dict(receipt)
        updated["mode"] = mode
        updated["skills"] = []
        for item in receipt["skills"]:
            destination = target / item["name"]
            installed_identity = installed_identities.get(destination)
            if installed_identity is None:
                raise PackageError("new installed artifact identity cannot be proven")
            updated["skills"].append(
                {
                    **item,
                    "installed_identity": _identity_payload(installed_identity),
                    "installed_digest": item["source_digest"],
                }
            )
        leftover = _write_receipt(receipt_path, updated, replaces=replaces)
    except Exception as exc:
        for item, identity in reversed(created):
            if item.exists() or item.is_symlink():
                _remove_exact_installation(Path(new_items[0]["source"]), item, mode, identity)
        restored = True
        for backup, destination, _ in reversed(backups):
            source = Path(new_items[0]["source"])
            if destination.exists() or destination.is_symlink():
                identity = installed_identities.get(destination)
                if identity is None or not _remove_exact_installation(source, destination, mode, identity):
                    restored = False
                    continue
            try:
                _publish_exclusively(backup, destination)
            except OSError:
                restored = False
        recovery = {} if restored else {
            "next_action": "Stop concurrent changes and inspect the destination and retained backup before recovery.",
            "backups": [str(backup) for backup, _, _ in backups if backup.exists() or backup.is_symlink()],
        }
        unconfirmed = _unconfirmed_publication(exc)
        if unconfirmed is not None:
            recovery = {
                **recovery,
                "recovery": unconfirmed,
                "next_action": " ".join(
                    [_failure_step(exc), *([recovery["next_action"]] if not restored else [])]
                ),
            }
        failure = f"migration failed: {exc}"
        if restored:
            remains = ", but a receipt written by this command may remain" if _receipt_may_remain(unconfirmed) else ""
            failure += f". The mode switch was undone and the previous installation is back in place{remains}. {_failure_step(exc)}"
        return _lifecycle_report(
            "rolled_back" if restored and unconfirmed is None and not isinstance(exc, CopyStageCleanupError) else "partial",
            new_items, error=failure, receipt=str(receipt_path), **recovery,
        )
    cleanup_errors = []
    old_source = canonical_source(root, receipt["skills"][0]["name"])
    for backup, _, old_identity in backups:
        if not _remove_exact_installation(old_source, backup, receipt["mode"], old_identity):
            cleanup_errors.append(f"backup identity changed: {backup}")
    if cleanup_errors:
        return _lifecycle_report(
            "partial",
            new_items,
            error="migration committed but backup cleanup failed: " + "; ".join(cleanup_errors),
            receipt=str(receipt_path),
            **({"warning": leftover} if leftover else {}),
        )
    return _lifecycle_report("pass", new_items, receipt=str(receipt_path), **({"warning": leftover} if leftover else {}))


def _doctor_host_migration(root: Path, host_root: Path) -> tuple[str, str]:
    """Read-only probe for host installs left behind by a canonical rename.

    Scans the explicit host root's skills directory and its depth-1
    ``*.json``/``*.toml`` config files, compares every observed skill name
    against the canonical list, and reports findings without mutating any
    host file. A missing reference can fail; an old name is not proof that
    an installed entry belongs to Hub.
    """
    canonical = set(canonical_skills(root))
    findings: list[str] = []
    notes: list[str] = []

    skills_dir = host_root / "skills"
    scanned_skills = False
    if not skills_dir.exists():
        notes.append(f"host skills directory not found: {skills_dir}; --host-root expects the directory containing skills/, not skills/ itself")
    elif not skills_dir.is_dir():
        notes.append(f"host skills path is not a directory: {skills_dir}")
    else:
        scanned_skills = True
        for entry in sorted(skills_dir.iterdir(), key=lambda item: item.name):
            name = entry.name
            if name.startswith(".") or name in IGNORED_PACKAGE_PARTS or name in canonical:
                continue
            if entry.is_symlink():
                try:
                    resolved: str | None = str(entry.resolve())
                except OSError:
                    resolved = None
                kind = f"symlink -> {resolved or 'unresolvable'}"
            elif entry.is_dir():
                kind = "directory copy"
            else:
                kind = "file"
            if name in KNOWN_RENAMES:
                notes.append(f"old-name match: {name} ({kind}; ownership not verified)")
            else:
                notes.append(f"foreign skill: {name} ({kind})")

    scanned_configs = 0
    ambiguous_reference = False
    for config in sorted(host_root.iterdir(), key=lambda item: item.name):
        if config.name == ".skill-lock.json":
            continue
        if config.suffix not in HOST_CONFIG_SUFFIXES or config.is_symlink() or not config.is_file():
            continue
        try:
            text = config.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            notes.append(f"cannot read host config: {config.name}")
            continue
        try:
            config_data = json.loads(text) if config.suffix == ".json" else tomllib.loads(text)
        except (ValueError, RecursionError):
            notes.append(f"cannot parse host config: {config.name}")
            continue
        scanned_configs += 1
        for value in _host_config_strings(config_data):
            command_text = value.replace("\\", "/") if os.name == "nt" else value
            for match in HOST_SKILL_PATH_PATTERN.finditer(command_text):
                name = match.group(1)
                if name in canonical:
                    continue
                referenced, ambiguous = _referenced_skill_directory(command_text, match)
                if ambiguous:
                    ambiguous_reference = True
                    notes.append(f"ambiguous skill directory reference: {config.name}: {match.group(0)}; target not verified")
                    continue
                directory = referenced if referenced is not None else skills_dir / name
                if directory.is_dir():
                    notes.append(f"non-canonical skill reference with an existing target: {config.name}: {match.group(0)}")
                else:
                    findings.append(f"missing skill directory reference: {config.name}: {directory}")
    if findings:
        return "fail", "; ".join(findings + notes)
    if not scanned_skills and scanned_configs == 0:
        return "warn", "nothing scanned: " + "; ".join(notes)
    if ambiguous_reference:
        return "warn", "; ".join(notes)
    details = f"no missing non-canonical skill directories referenced under {host_root}"
    if notes:
        details += "; " + "; ".join(notes)
    return "pass", details


def _host_config_strings(data: Any) -> Iterable[str]:
    pending = [data]
    while pending:
        value = pending.pop()
        if isinstance(value, dict):
            pending.extend(reversed(value.values()))
        elif isinstance(value, list):
            pending.extend(reversed(value))
        elif isinstance(value, str):
            yield value


def _referenced_skill_directory(text: str, match: re.Match) -> tuple[Path | None, bool]:
    """Return an absolute directory, and whether the reference was ambiguous."""
    before = text[:match.start()]
    quoted = re.search(r'''(?:^|[\s=(,;|&])["']([^"']*)$''', before)
    if quoted:
        prefix = quoted.group(1)
        if re.search(r"\s(?:[A-Za-z]:/|/)", prefix):
            return None, True
        if re.match(r"(?:[A-Za-z]:/|/)", prefix):
            return Path(prefix + match.group(0)), False
        return None, prefix not in ("", "./")
    unquoted = re.search(r'''(?:^|[\s"'=(,;|&])((?:[A-Za-z]:/|/)[^\s"';|&)}]*)$''', before)
    return (Path(unquoted.group(1) + match.group(0)) if unquoted else None), False

def _doctor_verify(root: Path) -> tuple[str, str]:
    command = [sys.executable, "-u", "scripts/verify.py"]
    posix = os.name == "posix"
    deadline = time.monotonic() + DOCTOR_VERIFY_TIMEOUT_SECONDS
    process = subprocess.Popen(
        command, cwd=root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        bufsize=0, start_new_session=posix,
    )
    stream = process.stdout
    assert stream is not None
    tail = b""
    read_error = None
    stop = threading.Event()

    def drain_output() -> None:
        nonlocal tail, read_error
        try:
            with stream:
                while not stop.is_set():
                    chunk = stream.read(DOCTOR_VERIFY_TAIL_BYTES)
                    if not chunk:
                        break
                    tail = (tail + chunk)[-DOCTOR_VERIFY_TAIL_BYTES:]
        except OSError as exc:
            read_error = exc

    reader = threading.Thread(target=drain_output, daemon=True)
    finished = False
    details = "verification interrupted"
    try:
        reader.start()
        remaining = max(0, deadline - time.monotonic())
        returncode = process.wait(timeout=remaining)
        reader.join(timeout=max(0, deadline - time.monotonic()))
        if reader.is_alive():
            raise subprocess.TimeoutExpired(command, DOCTOR_VERIFY_TIMEOUT_SECONDS)
        finished = True
        if read_error is not None:
            return "fail", f"could not read verification output: {read_error}"
        status = "pass" if returncode == 0 else "fail"
        details = f"exit {returncode}"
    except subprocess.TimeoutExpired:
        status = "fail"
        details = f"timed out after {DOCTOR_VERIFY_TIMEOUT_SECONDS}s"
        if not posix:
            details += "; descendant process state unverified"
    finally:
        if not finished:
            stop.set()
            try:
                if posix:
                    os.killpg(process.pid, signal.SIGKILL)
                else:
                    process.kill()
            except ProcessLookupError:
                pass
            except OSError as exc:
                details += f"; could not stop verification: {exc}"
            try:
                process.wait(timeout=1)
            except subprocess.TimeoutExpired:
                details = f"{details}; verifier termination unconfirmed"

    lines = tail.decode("utf-8", errors="replace").strip().splitlines()
    if lines:
        details += f"; last output: {lines[-1]}"
    return status, details


def _doctor_harness_skills(
    host: str, project: Path, selected: list[str], *, legacy_codex: bool, trusted: bool
) -> tuple[list[dict[str, str]], dict[str, Any]]:
    from harness_skill_discovery import DiscoveryError, catalog_adapter

    requested = {"project": str(project), "catalog_read": False, "catalog_complete": False, "entries": []}
    try:
        adapter = catalog_adapter(host)
        if adapter.needs_trust and not trusted:
            raise DiscoveryError(f"{adapter.label} discovery requires --trust-harness-project for this run.")
        label = adapter.label
        project_flag = "--codex-project" if legacy_codex else "--harness-project"
        if not project.is_absolute() or not project.is_dir():
            raise DiscoveryError(f"{project_flag} must point to an existing absolute project directory.")
        project = project.resolve(strict=True)
        entries, complete = adapter.reader()(project, set(selected))
    except (DiscoveryError, OSError) as exc:
        return [_check(f"{host}_discovery", "fail", str(exc))], requested

    checks = []
    for name in selected:
        matches = [entry for entry in entries if entry["name"] == name]
        enabled = [entry for entry in matches if entry["enabled"]]
        if not matches and not complete:
            status, detail = "fail", f"{label} did not establish a complete catalog. Discovery of this Skill could not be verified."
        elif not matches:
            status, detail = "fail", f"{label} did not find the Skill. Check the project and installation scope."
        elif not enabled:
            status, detail = "fail", f"{label} found the Skill but it is disabled. Enable the intended copy in {label}."
        elif len(enabled) > 1:
            status, detail = "warn", f"{label} found multiple enabled copies. Confirm which copy you intend to use."
        else:
            status, detail = "pass", f"{label} found an enabled copy. Try an explicit Skill invocation in this project."
        if matches:
            locations = ", ".join(
                f'{entry["path"]} ({entry["scope"]}, {"enabled" if entry["enabled"] else "disabled"})'
                for entry in matches
            )
            detail = f"{detail} {locations}"
        checks.append(_check(f"{host}:{name}", status, detail))
    return checks, {"project": str(project), "catalog_read": True, "catalog_complete": complete, "entries": entries}


def _stable_read_regular_file(path: Path, *, limit: int) -> tuple[bytes, tuple[int, ...]]:
    """Read an existing regular file without following a final symlink."""
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode) or before.st_size > limit:
        raise RuntimeError(f"not a bounded regular file: {path}")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
    fd = os.open(path, flags)
    try:
        opened = os.fstat(fd)
        if not stat.S_ISREG(opened.st_mode):
            raise RuntimeError(f"not a regular file: {path}")
        with os.fdopen(fd, "rb") as stream:
            fd = -1
            data = stream.read(limit + 1)
            after = os.fstat(stream.fileno())
    finally:
        if fd >= 0:
            os.close(fd)
    current = path.lstat()

    def identity(info: os.stat_result) -> tuple[int, ...]:
        return (info.st_dev, info.st_ino, info.st_mode, info.st_size, info.st_mtime_ns, info.st_ctime_ns)

    if len(data) > limit or not (identity(before) == identity(opened) == identity(after) == identity(current)):
        raise RuntimeError(f"file changed while reading: {path}")
    return data, identity(current)


def _treehouse_lease_snapshot(root: Path, boundary: Path) -> tuple[str, str]:
    """Check a recorded lease without asking Treehouse to heal shared state."""
    current = root.resolve(strict=True)
    pool_boundary = boundary.expanduser().resolve(strict=True)
    if not current.is_dir() or not pool_boundary.is_dir():
        raise RuntimeError("checkout and Treehouse boundary must be directories")
    try:
        current.relative_to(pool_boundary)
    except ValueError as exc:
        raise RuntimeError("current repository is outside the explicit Treehouse pool root") from exc

    candidates: list[Path] = []
    for parent in (current, *current.parents):
        state = parent / "treehouse-state.json"
        try:
            state.lstat()
        except FileNotFoundError:
            pass
        else:
            candidates.append(state)
        if parent == pool_boundary:
            break
    if len(candidates) != 1:
        raise RuntimeError("expected exactly one Treehouse state file within the explicit boundary")
    state_path = candidates[0]
    state_data, state_identity = _stable_read_regular_file(state_path, limit=TREEHOUSE_STATE_MAX_BYTES)

    def unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate JSON key in Treehouse state")
            result[key] = value
        return result

    def invalid_number(value: str) -> None:
        raise ValueError(f"invalid JSON number: {value}")

    payload = json.loads(state_data, object_pairs_hook=unique_object, parse_constant=invalid_number)
    if not isinstance(payload, dict) or not isinstance(payload.get("worktrees"), list):
        raise RuntimeError("Treehouse state has invalid top-level shape")
    version = payload.get("version", 0)
    if type(version) is not int or not 0 <= version <= 4:
        raise RuntimeError("unsupported Treehouse state version")
    rows = payload["worktrees"]
    if any(not isinstance(row, dict) or not isinstance(row.get("path"), str) or not Path(row["path"]).is_absolute() for row in rows):
        raise RuntimeError("Treehouse state contains an invalid worktree path")
    matches = [row for row in rows if Path(row["path"]).resolve() == current]
    if len(matches) != 1:
        raise RuntimeError("current repository does not have exactly one recorded Treehouse entry")
    row = matches[0]
    if (
        row.get("leased") is not True
        or not isinstance(row.get("lease_id"), str) or not row["lease_id"].strip()
        or not isinstance(row.get("lease_holder"), str) or not row["lease_holder"].strip()
        or row["lease_holder"] in (
            "recovered: state file was corrupt or truncated; verify before reuse",
            "quarantined: acquisition state incomplete",
        )
        or row.get("destroying", False) is not False
        or not isinstance(row.get("recovery_error", ""), str)
        or not isinstance(row.get("recovery_reason", ""), str)
        or row.get("recovery_error") or row.get("recovery_reason")
    ):
        raise RuntimeError("current repository has no usable recorded lease identity")

    key_path = state_path.parent / "treehouse-state.key"
    key_evidence: tuple[bytes, tuple[int, ...]] | None = None
    try:
        key_evidence = _stable_read_regular_file(key_path, limit=32)
    except FileNotFoundError:
        if version != 0:
            raise RuntimeError("Treehouse state key is missing") from None
    if key_evidence is not None and len(key_evidence[0]) != 32:
        raise RuntimeError("Treehouse state key is invalid")
    raw_seeded = row.get("seeded_paths")
    if raw_seeded is not None and not isinstance(raw_seeded, list):
        raise RuntimeError("Treehouse seed inventory is invalid")
    seeded = raw_seeded or []
    backend = row.get("seed_backend", "")
    auth_id = row.get("seed_auth_identity", "")
    if (type(row.get("seed_inventory_known", False)) is not bool
        or not isinstance(row.get("seed_inventory_digest", ""), str)
        or not isinstance(backend, str) or not isinstance(auth_id, str)):
        raise RuntimeError("Treehouse seed inventory metadata is invalid")
    if version == 0:
        if row.get("seed_inventory_known") or seeded or row.get("seed_inventory_digest") or backend or auth_id:
            raise RuntimeError("legacy Treehouse state has unexpected seed metadata")
    elif version != 4:
        raise RuntimeError("Treehouse state version requires recovery before lease diagnostics")
    else:
        if (
            not isinstance(row.get("name"), str)
            or row.get("seed_inventory_known") is not True
            or not isinstance(seeded, list)
            or any(not isinstance(p, str) or not p or posixpath.isabs(p) or posixpath.normpath(p) != p
                   or "\\" in p or "\x00" in p or p.split("/", 1)[0].lower() in {".git", ".jj"} for p in seeded)
            or (not seeded and (backend != "" or auth_id != ""))
            or (seeded and (backend != "git" or auth_id != ""))
            or not isinstance(row.get("seed_inventory_digest"), str)
            or re.fullmatch(r"[0-9a-f]{64}", row["seed_inventory_digest"]) is None
        ):
            raise RuntimeError("Treehouse seed inventory is invalid")
        canonical = json.dumps({
            "name": row["name"], "path": os.path.normpath(row["path"]), "seeded_paths": seeded,
            "seed_backend": backend, "seed_auth_identity": auth_id,
        }, ensure_ascii=False, separators=(",", ":"))
        for char, escape in (("<", "\\u003c"), (">", "\\u003e"), ("&", "\\u0026"), ("\u2028", "\\u2028"), ("\u2029", "\\u2029")):
            canonical = canonical.replace(char, escape)
        digest = hmac.new(key_evidence[0], canonical.encode("utf-8"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(digest, row["seed_inventory_digest"]):
            raise RuntimeError("Treehouse seed inventory authentication failed")

    marker = current / ".git"
    marker_data, marker_identity = _stable_read_regular_file(marker, limit=8192)
    marker_text = marker_data.decode("utf-8").strip()
    if not marker_text.startswith("gitdir: ") or "\n" in marker_text:
        raise RuntimeError("current repository is not a registered Git worktree")
    raw_gitdir = Path(marker_text[len("gitdir: "):])
    gitdir = (raw_gitdir if raw_gitdir.is_absolute() else current / raw_gitdir).resolve(strict=True)
    if gitdir.parent.name != "worktrees":
        raise RuntimeError("Git worktree administrative path is invalid")
    backlink_path = gitdir / "gitdir"
    backlink_data, backlink_identity = _stable_read_regular_file(backlink_path, limit=8192)
    backlink = Path(backlink_data.decode("utf-8").strip())
    if not backlink.is_absolute() or backlink.resolve() != marker:
        raise RuntimeError("Git worktree registration points to a different checkout")
    common_path = gitdir / "commondir"
    common_data, common_identity = _stable_read_regular_file(common_path, limit=8192)
    common = Path(common_data.decode("utf-8").strip())
    if (common if common.is_absolute() else gitdir / common).resolve(strict=True) != gitdir.parent.parent:
        raise RuntimeError("Git worktree common directory is invalid")

    evidence = [
        (state_path, state_data, state_identity),
        (marker, marker_data, marker_identity),
        (backlink_path, backlink_data, backlink_identity),
        (common_path, common_data, common_identity),
    ]
    if key_evidence is not None:
        evidence.append((key_path, *key_evidence))
    elif key_path.exists() or key_path.is_symlink():
        raise RuntimeError("Treehouse state key appeared during inspection")
    for path, data, identity in evidence:
        actual, actual_identity = _stable_read_regular_file(path, limit=TREEHOUSE_STATE_MAX_BYTES if path == state_path else 8192)
        if actual != data or actual_identity != identity:
            raise RuntimeError(f"Treehouse lease evidence changed during inspection: {path}")
    return "pass", f"recorded lease {row['lease_id']}; holder {row['lease_holder']}; state snapshot only, not a writer lock"


def run_doctor(
    *,
    root: Path,
    target: Path | None,
    skills: Iterable[str],
    run_verification: bool,
    treehouse_root: Path | None = None,
    host_root: Path | None = None,
    codex_project: Path | None = None,
    harness_project: tuple[str, Path] | None = None,
    trust_harness_project: bool = False,
) -> dict[str, Any]:
    checks: list[dict[str, str]] = []
    required = [root / "README.md", root / "docs/skill-standard.md", root / "scripts/verify.py"]
    missing = [str(path.relative_to(root)) for path in required if not path.is_file()]
    checks.append(
        _check(
            "repository_shape",
            "fail" if missing else "pass",
            "missing: " + ", ".join(missing) if missing else "required repository entry points are present",
        )
    )

    python_ok = sys.version_info >= MIN_PYTHON
    checks.append(_check("python", "pass" if python_ok else "fail", _python_version_details()))
    if not (root / ".git").exists():
        checks.append(_check("git_metadata", "warn", "Git metadata unavailable; revision cannot be proven"))
    else:
        head = _git_command(root, "rev-parse", "HEAD")
        checks.append(
            _check(
                "git_metadata",
                "pass" if head else "fail",
                f"HEAD {head}" if head else "Git metadata exists but HEAD cannot be read",
            )
        )

    selected = sorted(set(skills))
    for name in selected:
        try:
            source = canonical_source(root, name) / "SKILL.md"
        except PackageError as exc:
            checks.append(_check(f"package:{name}", "fail", str(exc)))
            continue
        checks.append(
            _check(
                f"package:{name}",
                "pass" if source.is_file() else "fail",
                "canonical SKILL.md present" if source.is_file() else "canonical SKILL.md missing",
            )
        )

    if target is None:
        checks.append(_check("installation_target", "skip", "no --target supplied"))
    else:
        resolved_target = target.expanduser().resolve()
        target_error = _target_root_error(resolved_target)
        if target_error:
            checks.append(_check("installation_target", "fail", target_error))
        else:
            receipt_status, receipt_details, managed_receipts = _inspect_hub_receipts(root, resolved_target)
            for name in selected:
                try:
                    source = canonical_source(root, name)
                except PackageError:
                    continue
                destination = resolved_target / name
                if destination.is_symlink():
                    status = "pass" if _same_resolved_path(source, destination) else "fail"
                    details = "canonical symlink" if status == "pass" else f"symlink resolves to {destination.resolve()}"
                elif not destination.exists():
                    status, details = "warn", "not installed at target"
                elif destination.is_dir():
                    try:
                        matches = package_digest(source) == package_digest(destination)
                    except (OSError, PackageError) as exc:
                        status, details = "fail", f"cannot compare package digest: {exc}"
                    else:
                        status = "pass" if matches else "fail"
                        details = (
                            "installed copy matches canonical package digest"
                            if matches
                            else "target contains different or unowned content"
                        )
                else:
                    status, details = "fail", "target contains different or unowned content"
                managed = managed_receipts.get(name)
                if status != "warn" and managed is not None and managed["state"] == "conflict":
                    receipt = managed["receipt"]
                    try:
                        moved_on = (
                            receipt.get("lifecycle_state") != "uninstalled"
                            and package_digest(source) != receipt["skills"][0].get("source_digest")
                            and _installed_object_state(receipt["skills"][0], receipt["mode"], destination, source)[0] == "current"
                        )
                    except (OSError, PackageError):
                        moved_on = False
                    if moved_on and (status == "fail" or receipt["mode"] == "link"):
                        status = "pass"
                        details = (
                            f"managed {receipt['mode']} matches its receipt; the checkout has moved on since install "
                            "(see target:hub-receipts)"
                        )
                if status == "pass" and managed is None:
                    details += (
                        "; installation owner was not verified. Before updating or removing this copy, "
                        "confirm the original installation method and scope."
                    )
                checks.append(_check(f"target:{name}", status, details))
            checks.append(_check("target:hub-receipts", receipt_status, receipt_details))

    if host_root is None:
        checks.append(_check("host_migration", "skip", "no --host-root supplied"))
    else:
        resolved_host_root = host_root.expanduser().resolve()
        if not resolved_host_root.is_dir():
            checks.append(_check("host_migration", "fail", f"host root is not a directory: {resolved_host_root}"))
        else:
            migration_status, migration_details = _doctor_host_migration(root, resolved_host_root)
            checks.append(_check("host_migration", migration_status, migration_details))

    if run_verification:
        try:
            status, details = _doctor_verify(root)
            checks.append(_check("repository_verification", status, details))
        except OSError as exc:
            checks.append(_check("repository_verification", "fail", str(exc)))
    else:
        checks.append(_check("repository_verification", "skip", "use --verify to run the complete gate"))

    if treehouse_root is not None:
        try:
            current = root.resolve(strict=True)
            pool_root = treehouse_root.expanduser().resolve(strict=True)
            try:
                current.relative_to(pool_root)
            except ValueError as exc:
                raise RuntimeError("current repository is outside the explicit Treehouse pool root") from exc
            version = subprocess.run(
                ["treehouse", "--version"],
                cwd=root,
                capture_output=True,
                text=True, encoding="utf-8",
                timeout=5,
                check=False,
            )
            status = (version.stdout or version.stderr).strip()
            match = re.search(r"(\d+)\.(\d+)\.(\d+)", status)
            if version.returncode or not match or tuple(map(int, match.groups())) < (2, 3, 0):
                raise RuntimeError("treehouse executable missing or version below 2.3.0")
            status, details = _treehouse_lease_snapshot(current, pool_root)
            checks.append(_check("treehouse", status, f"version {match.group(0)}; {details}"))
        except (OSError, subprocess.TimeoutExpired, TimeoutError, ValueError, RuntimeError, AttributeError) as exc:
            checks.append(_check("treehouse", "fail", str(exc)))

    discovery = {}
    probe = ("codex", codex_project) if codex_project is not None else harness_project
    if probe is not None:
        host, project = probe
        discovery_checks, data = _doctor_harness_skills(
            host, project, selected, legacy_codex=codex_project is not None, trusted=trust_harness_project,
        )
        checks.extend(discovery_checks)
        discovery[f"{host}_discovery"] = data

    has_failure = any(check["status"] == "fail" for check in checks)
    has_warning = any(check["status"] == "warn" for check in checks)
    return {
        "schema_version": "azhou-ai-hub.doctor.v1",
        "valid": not has_failure,
        "status": "unhealthy" if has_failure else "degraded" if has_warning else "healthy",
        "checks": checks,
        **discovery,
    }


def _print_info(payload: dict[str, Any]) -> None:
    revision = payload["revision"]
    print("Azhou AI Hub")
    print(f"Repository: {payload['repository']}")
    print(f"Revision: {revision['commit']} ({revision['branch']}, dirty={revision['dirty']})")
    print(f"Skills: {', '.join(payload['installable_skills'])}")
    print(f"Verify: {payload['verification_command']}")


def _print_version(payload: dict[str, Any]) -> None:
    print(f"Commit: {payload['commit']}")
    print(f"Branch: {payload['branch']}")
    print(f"Dirty: {payload['dirty']}")
    print("Release version: unavailable (no installed release metadata)")


def _print_doctor(payload: dict[str, Any]) -> None:
    print(f"Azhou AI Hub doctor: {payload['status']}")
    for check in payload["checks"]:
        print(f"[{check['status'].upper()}] {check['name']}: {check['details']}")


def _shell_words(parts: list[str]) -> str:
    if os.name == "nt":
        return " ".join(
            "'" + re.sub(r"['‘’‚‛]", lambda quote: quote[0] * 2, part) + "'" for part in parts
        )
    return shlex.join(parts)


def _shell_command(command: list[str]) -> str:
    return "& " + _shell_words(command) if os.name == "nt" else _shell_words(command)


def _hub_command(root: Path, *arguments: str) -> str:
    script = Path(os.path.abspath(root / "scripts" / "azhou_hub.py"))
    return _shell_command([sys.executable, str(script), *arguments])


def _setup_apply_command(root: Path, args: argparse.Namespace, plan_id: str) -> str:
    command = [sys.executable, str(root / "scripts/azhou_hub.py"), "setup",
               "--target", str(args.target), "--mode", args.mode]
    for skill in args.skill or []:
        command.extend(("--skill", skill))
    if args.managed:
        command.extend(("--managed", "--receipt", str(args.receipt)))
    command.extend(("--apply", "--plan-id", plan_id))
    return _shell_command(command)


def _print_setup(payload: dict[str, Any], apply_command: str | None = None) -> None:
    print(f"Azhou AI Hub setup: {payload['status']} ({payload['mode']} -> {payload['target']})")
    if payload.get("planId"):
        print(f"Plan ID: {payload['planId']}")
    if payload.get("planned_receipt"):
        print(f"Receipt to write on apply: {payload['planned_receipt']}")
    if payload.get("error"):
        print(f"[FAIL] target: {payload['error']}")
    if payload.get("warning"):
        print(f"[WARN] {payload['warning']}")
    for row in payload["skills"]:
        print(f"[{row['status'].upper()}] {row['name']}: {row['details']}")
    if payload["status"] == "dry_run":
        print("No files changed.")
        if any(row["status"] == "planned" for row in payload["skills"]):
            if apply_command:
                shell = " in PowerShell" if os.name == "nt" else ""
                print(f"Review the planned paths, then run this command{shell} to install:")
                print(f"  {apply_command}")
        else:
            print("The selected skills are already installed. No action needed.")
    elif payload["status"] == "dry_run_same_source":
        print("No files changed. The destination already links an identical canonical package from another checkout; resolve the duplicate checkout or choose a different target before applying.")


def _print_lifecycle(command: str, payload: dict[str, Any], target: Path) -> None:
    status = payload["status"]
    if status == "nothing-to-migrate":
        print(payload.get("message") or "nothing to migrate")
        return

    print(status)
    if payload.get("error"):
        print("".join(ch for ch in str(payload["error"]) if ord(ch) >= 32 or ch in "\n\t"))
    if payload.get("details"):
        print(payload["details"])
    if payload.get("warning"):
        print(f"[WARN] {payload['warning']}")
    for row in payload.get("skills", []):
        destination = row.get("destination") or str(target.expanduser().resolve() / row["name"])
        path = json.dumps(destination, ensure_ascii=False)
        label = row["status"].upper()
        if status == "dry_run" and command == "uninstall" and row["status"] == "current":
            label = "WILL REMOVE"
        details = row.get("details")
        suffix = f": {json.dumps(details, ensure_ascii=False)}" if details else ""
        print(f"[{label}] {row['name']} at {path}{suffix}")

    if status == "dry_run":
        print("No files changed.")
        if command == "repair" and all(row["status"] == "current" for row in payload["skills"]):
            print("No repairs are needed.")
        elif not payload.get("details"):
            if command in {"migrate", "uninstall"}:
                print("Apply checks the current files again. If they change after this preview, run the preview again.")
            print("Review the paths above before running again with --apply.")
    if status in {"planned", "migrated", "already-current", "conflict"}:
        print(f"From: {json.dumps(payload['source'], ensure_ascii=False)}")
        print(f"To: {json.dumps(payload['target'], ensure_ascii=False)}")
    for conflict in payload.get("conflicts", []):
        print(f"[CONFLICT] {conflict}")
    if status == "planned":
        print(f"No files changed. Review the paths above, then run again with --apply --plan-id {payload['planId']}.")

    recovery = payload.get("recovery")
    if recovery:
        print(f"Receipt: {json.dumps(recovery['receipt'], ensure_ascii=False)}")
        print(f"Expected directory: {json.dumps(recovery['expected_directory'], ensure_ascii=False)}")
        print(f"Observed record directory (may have changed): {json.dumps(recovery['observed_directory'], ensure_ascii=False)}")
        print(f"Record name: {recovery['record_name']}; state: {recovery['record_state']}")
        print(f"Directory identity: {recovery['directory_identity']}")
        print(f"Record identity: {recovery['record_identity']}; receipt identity: {recovery['receipt_identity']}")
        if recovery.get("staging_receipt"):
            print(f"Staging file kept: {json.dumps(recovery['staging_receipt'], ensure_ascii=False)}")
        if recovery.get("cause"):
            print(f"Cause: {recovery['cause']}")
    for backup in payload.get("backups", []):
        print(f"Retained backup: {json.dumps(backup, ensure_ascii=False)}")
    if status == "partial":
        print(
            payload.get("next_action") or (recovery or payload).get("next_action")
            or "Stop concurrent changes and inspect the receipt and target manually; do not automatically delete or retry."
        )


def run_verifier(root: Path, python: str, *, print_summary: bool = False) -> int:
    command = [python, str(root / "scripts/verify.py"), "--python", python]
    if print_summary:
        command.append("--print-summary")
    try:
        result = subprocess.run(
            command,
            cwd=root,
            check=False,
        )
    except OSError as exc:
        print(f"verification failed to start: {exc}", file=sys.stderr)
        return 1
    return result.returncode


class ScopeError(RuntimeError):
    """A revision or working-tree scope could not be determined safely."""


def change_scope(project: Path, base: str, head: str) -> dict[str, Any]:
    """Report committed and current-worktree path sets without changing Git state."""
    project = project.resolve(strict=True)
    environment = os.environ.copy()
    for name in tuple(environment):
        if name.startswith("GIT_"):
            environment.pop(name, None)
    environment.update(GIT_OPTIONAL_LOCKS="0", GIT_TERMINAL_PROMPT="0", LC_ALL="C")
    isolated_environment: dict[str, str] | None = None

    def git(*arguments: str, input_bytes: bytes | None = None, isolated: bool = False,
            allowed_codes: tuple[int, ...] = (0,)) -> bytes:
        try:
            result = subprocess.run(
                ["git", "-c", "core.fsmonitor=false", "-c", "core.warnAmbiguousRefs=true", *arguments],
                cwd=project, env=isolated_environment if isolated else environment,
                input=input_bytes, capture_output=True, timeout=30, check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise ScopeError(f"Git unavailable: {exc}") from exc
        diagnostic = result.stderr.decode("utf-8", errors="replace").strip()
        if result.returncode not in allowed_codes:
            raise ScopeError(f"Git failed ({result.returncode}): {diagnostic}")
        if "ambiguous" in diagnostic.lower():
            raise ScopeError(f"ambiguous revision: {diagnostic}")
        return result.stdout

    def commit(ref: str) -> str:
        try:
            value = git("rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}").decode("ascii").strip()
        except UnicodeDecodeError as exc:
            raise ScopeError("Git returned a non-ASCII commit identifier") from exc
        if not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", value):
            raise ScopeError("Git returned an invalid commit identifier")
        return value

    def paths(*arguments: str, isolated: bool = False) -> list[str]:
        raw = git(*arguments, isolated=isolated)
        if raw and not raw.endswith(b"\0"):
            raise ScopeError("Git returned an incomplete path list")
        try:
            return sorted(set(item.decode("utf-8") for item in raw.split(b"\0") if item))
        except UnicodeDecodeError as exc:
            raise ScopeError("Git returned a path that is not valid UTF-8") from exc

    def reject_replacement_refs() -> None:
        if git("for-each-ref", "--format=%(refname)", "refs/replace/").strip():
            raise ScopeError("Git replacement refs are not supported")

    reject_replacement_refs()
    actual_root = Path(os.fsdecode(git("rev-parse", "--show-toplevel").rstrip(b"\n"))).resolve()
    if actual_root != project:
        raise ScopeError("project must be the Git worktree root")
    base_sha, head_sha, worktree_head = commit(base), commit(head), commit("HEAD")
    tracked = git("ls-files", "--cached", "-z", "--")
    attributes_raw = git("check-attr", "-z", "--stdin", "filter", input_bytes=tracked) if tracked else b""
    all_attributes = git("check-attr", "-z", "--stdin", "--all", input_bytes=tracked) if tracked else b""
    if tracked:
        attributes = attributes_raw.split(b"\0")
        if attributes[-1:] != [b""] or (len(attributes) - 1) % 3:
            raise ScopeError("Git returned an incomplete filter-attribute list")
        for index in range(0, len(attributes) - 1, 3):
            if attributes[index + 2] not in {b"unspecified", b"unset"}:
                raise ScopeError("tracked files have Git clean filters; safe scope is unavailable")
    index_entries = git("ls-files", "--stage", "-z", "--")
    staged_entries = index_entries.split(b"\0")
    if any(entry.startswith(b"160000 ") for entry in staged_entries):
        raise ScopeError("submodule worktree scope is not supported")
    try:
        merge_bases = git("merge-base", "--all", base_sha, head_sha).decode("ascii").splitlines()
    except UnicodeDecodeError as exc:
        raise ScopeError("Git returned an invalid merge base") from exc
    if len(merge_bases) != 1:
        raise ScopeError(f"expected one merge base, found {len(merge_bases)}")
    diff = ("diff", "--no-ext-diff", "--no-textconv", "--no-renames",
            "--ignore-submodules=none", "--name-only", "-z")
    if paths(*diff, "--cached", worktree_head, "--") != paths(
        *diff, "--cached", "--ita-visible-in-index", worktree_head, "--"
    ):
        raise ScopeError("intent-to-add index entries are not supported")
    def fingerprint(relative: str) -> dict[str, Any]:
        candidate = project / relative
        if Path(relative).is_absolute() or ".." in Path(relative).parts:
            raise ScopeError("Git returned a path outside the worktree")
        cursor = project
        for part in Path(relative).parts[:-1]:
            cursor /= part
            if cursor.is_symlink():
                raise ScopeError(f"worktree path has a symlink ancestor: {relative}")
        try:
            before = candidate.lstat()
        except FileNotFoundError:
            return {"path": relative, "kind": "missing"}
        identity = lambda item: (item.st_dev, item.st_ino, item.st_mode, item.st_size,
                                 item.st_mtime_ns, item.st_ctime_ns)
        if stat.S_ISLNK(before.st_mode):
            content_digest = hashlib.sha256(os.fsencode(os.readlink(candidate))).hexdigest()
            kind = "symlink"
        elif stat.S_ISREG(before.st_mode):
            flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
            descriptor = os.open(candidate, flags)
            with os.fdopen(descriptor, "rb") as stream:
                if identity(os.fstat(stream.fileno())) != identity(before):
                    raise ScopeError(f"worktree file changed during inspection: {relative}")
                content_digest = hashlib.file_digest(stream, "sha256").hexdigest()
                if identity(os.fstat(stream.fileno())) != identity(before):
                    raise ScopeError(f"worktree file changed during inspection: {relative}")
            kind = "file"
        else:
            raise ScopeError(f"unsupported worktree object: {relative}")
        if identity(candidate.lstat()) != identity(before):
            raise ScopeError(f"worktree file changed during inspection: {relative}")
        return {"path": relative, "kind": kind, "mode": stat.S_IMODE(before.st_mode),
                "sha256": content_digest}

    def snapshot() -> dict[str, Any]:
        flags = git("ls-files", "-v", "-z", "--")
        for entry in flags.split(b"\0"):
            if entry and (entry[:1].islower() or entry[:1] == b"S"):
                raise ScopeError("assume-unchanged or skip-worktree index flags hide worktree changes")
        index = git("ls-files", "--stage", "-z", "--")
        for entry in index.split(b"\0"):
            if not entry:
                continue
            header, separator, _ = entry.partition(b"\t")
            fields = header.split(b" ")
            if not separator or len(fields) != 3 or fields[2] != b"0":
                raise ScopeError("unmerged or malformed Git index is not supported")
            if fields[0] == b"160000":
                raise ScopeError("submodule worktree scope is not supported")
        result_paths = {
            "committed": paths(*diff, merge_bases[0], head_sha, "--", isolated=True),
            "staged": paths(*diff, "--cached", worktree_head, "--", isolated=True),
            "unstaged": paths(*diff, "--", isolated=True),
            "untracked": paths("ls-files", "--others", "--exclude-standard", "-z", "--"),
        }
        affected = sorted(set(result_paths["staged"] + result_paths["unstaged"] + result_paths["untracked"]))
        return {"paths": result_paths, "index_entries_sha256": hashlib.sha256(index).hexdigest(),
                "worktree": [fingerprint(name) for name in affected]}

    config_data = git(
        "config", "--null", "--get-regexp",
        r"^core\.(filemode|autocrlf|eol|safecrlf|ignorecase|symlinks|attributesfile)$",
        allowed_codes=(0, 1),
    )
    supported_values = {
        "core.filemode": {"true", "false"},
        "core.ignorecase": {"true", "false"},
        "core.symlinks": {"true", "false"},
        "core.autocrlf": {"true", "false", "input"},
        "core.safecrlf": {"true", "false", "warn"},
        "core.eol": {"lf", "crlf", "native"},
    }
    core_settings: dict[str, str] = {}
    for record in config_data.split(b"\0"):
        if not record:
            continue
        key_bytes, separator, value_bytes = record.partition(b"\n")
        try:
            key, value = key_bytes.decode("ascii"), value_bytes.decode("ascii").lower()
        except UnicodeDecodeError as exc:
            raise ScopeError("unsupported Git core configuration") from exc
        if not separator or key not in supported_values or value not in supported_values[key]:
            raise ScopeError(f"unsupported Git configuration for safe scope: {key}")
        core_settings[key.removeprefix("core.")] = value

    def git_path(*args: str) -> Path:
        return Path(os.fsdecode(git("rev-parse", "--path-format=absolute", *args)).rstrip("\n"))

    if git("rev-parse", "--shared-index-path").strip():
        raise ScopeError("split Git index is not supported")
    original_index = git_path("--git-path", "index")
    common_dir = git_path("--git-common-dir")
    original_attributes = git_path("--git-path", "info/attributes")
    if original_attributes.is_symlink():
        raise ScopeError("Git info attributes cannot be a symlink")
    attribute_bytes = original_attributes.read_bytes() if original_attributes.exists() else None
    index_bytes = original_index.read_bytes()
    object_format = git("rev-parse", "--show-object-format").decode("ascii").strip()
    if object_format not in {"sha1", "sha256"}:
        raise ScopeError("unsupported Git object format")
    temp_setting = next((os.environ[name] for name in ("TMPDIR", "TEMP", "TMP") if os.environ.get(name)), None)
    if temp_setting is None:
        if os.name == "nt":
            raise ScopeError("set TMPDIR, TEMP or TMP to a dedicated temporary directory")
        temp_setting = "/tmp"
    temporary_root = Path(temp_setting).resolve(strict=True)
    worktree_records = git("worktree", "list", "--porcelain", "-z").split(b"\0")
    worktree_roots = [Path(os.fsdecode(row[len(b"worktree "):])).resolve()
                      for row in worktree_records if row.startswith(b"worktree ")]
    if (temporary_root.is_relative_to(common_dir)
            or any(temporary_root.is_relative_to(worktree) for worktree in worktree_roots)
            or any((ancestor / ".git").exists() or
                   ((ancestor / "HEAD").is_file() and (ancestor / "objects").is_dir())
                   for ancestor in (temporary_root, *temporary_root.parents))):
        raise ScopeError("temporary directory must be outside all worktrees and the Git common directory")
    with tempfile.TemporaryDirectory(prefix="azhou-scope-", dir=temporary_root) as temporary:
        scratch = Path(temporary)
        isolated_git = scratch / "git"
        (isolated_git / "objects").mkdir(parents=True)
        (isolated_git / "refs").mkdir()
        (isolated_git / "info").mkdir()
        (isolated_git / "HEAD").write_text(worktree_head + "\n", encoding="ascii")
        settings = ["[core]", f"repositoryformatversion = {1 if object_format == 'sha256' else 0}",
                    "bare = false"]
        settings.extend(f"{key} = {value}" for key, value in core_settings.items())
        if object_format == "sha256":
            settings.extend(["[extensions]", "objectformat = sha256"])
        (isolated_git / "config").write_text("\n".join(settings) + "\n", encoding="ascii")
        if attribute_bytes is not None:
            (isolated_git / "info" / "attributes").write_bytes(attribute_bytes)
        isolated_index = scratch / "index"
        isolated_index.write_bytes(index_bytes)
        isolated_environment = {
            **environment,
            "GIT_DIR": str(isolated_git),
            "GIT_WORK_TREE": str(project),
            "GIT_INDEX_FILE": str(isolated_index),
            "GIT_OBJECT_DIRECTORY": str(common_dir / "objects"),
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_SYSTEM": os.devnull,
            "GIT_CONFIG_NOSYSTEM": "1",
        }
        git("update-index", "-z", "--index-info", input_bytes=index_entries, isolated=True)
        first = snapshot()
        second = snapshot()
        current_attributes = git("check-attr", "-z", "--stdin", "filter", input_bytes=tracked) if tracked else b""
        current_info = original_attributes.read_bytes() if original_attributes.exists() else None
        current_all_attributes = git("check-attr", "-z", "--stdin", "--all", input_bytes=tracked) if tracked else b""
        current_config = git("config", "--null", "--get-regexp",
                             r"^core\.(filemode|autocrlf|eol|safecrlf|ignorecase|symlinks|attributesfile)$",
                             allowed_codes=(0, 1))
        reject_replacement_refs()
        if (first != second or commit("HEAD") != worktree_head or original_index.read_bytes() != index_bytes
                or current_attributes != attributes_raw or current_info != attribute_bytes
                or current_all_attributes != all_attributes or current_config != config_data):
            raise ScopeError("worktree, index or attributes changed during scope inspection")
        return {
            "schema_version": "azhou-ai-hub.change-scope.v1",
            "project": str(project),
            "input": {"base": base, "head": head},
            "resolved": {"base": base_sha, "head": head_sha, "merge_base": merge_bases[0],
                         "worktree_head": worktree_head},
            "paths": first["paths"],
            "identity": {"index_entries_sha256": first["index_entries_sha256"],
                         "index_file_sha256": hashlib.sha256(index_bytes).hexdigest(),
                         "effective_attributes_sha256": hashlib.sha256(all_attributes).hexdigest(),
                         "info_attributes_sha256": hashlib.sha256(attribute_bytes).hexdigest() if attribute_bytes is not None else None,
                         "core_settings": core_settings, "worktree": first["worktree"]},
        }


def build_parser(root: Path = ROOT) -> argparse.ArgumentParser:
    skill_names = canonical_skills(root)
    parser = argparse.ArgumentParser(
        prog="azhou-ai-hub",
        description="Harness-neutral foundations for Azhou AI Hub",
    )
    subcommands = parser.add_subparsers(dest="command", required=True)

    info = subcommands.add_parser("info", help="Show repository, runtime, and skill information")
    info.add_argument("--json", action="store_true", help="Emit stable JSON")

    version = subcommands.add_parser("version", help="Show proven repository revision information")
    version.add_argument("--json", action="store_true", help="Emit stable JSON")

    doctor = subcommands.add_parser("doctor", help="Run read-only repository and installation diagnostics")
    doctor.add_argument("--target", type=Path, help="Optional harness skill root to inspect")
    doctor.add_argument("--skill", action="append", choices=skill_names, help="Limit checks to one skill; repeatable")
    project_probe = doctor.add_mutually_exclusive_group()
    project_probe.add_argument("--codex-project", type=Path, help="Explicit Codex project directory for live Skill discovery")
    project_probe.add_argument("--harness-project", action="append", nargs=2, metavar=("HARNESS", "ABSOLUTE_PROJECT"),
                               help="Query a native Skill catalog (codex or pi)")
    doctor.add_argument("--trust-harness-project", action="store_true",
                        help="Allow Pi to read this trusted project's catalog for this run only")
    doctor.add_argument("--verify", action="store_true", help="Run the complete repository verification gate")
    doctor.add_argument("--treehouse-root", type=Path, help="Explicit Treehouse pool root for read-only lease diagnostics")
    doctor.add_argument("--host-root", type=Path, help="Host harness root (parent of skills/) for read-only migration diagnostics")
    doctor.add_argument("--json", action="store_true", help="Emit stable JSON")

    setup = subcommands.add_parser("setup", help="Plan or apply an explicit skill installation")
    setup.add_argument("--target", type=Path, required=True, help="Explicit harness skill root")
    setup.add_argument("--skill", action="append", choices=skill_names, help="Select a skill; repeat only without --managed")
    setup.add_argument(
        "--mode", choices=["link", "copy"], default="copy" if sys.platform == "win32" else "link",
        help="Install a live link or standalone copy (default: %(default)s)",
    )
    setup.add_argument("--apply", action="store_true", help="Apply the plan; default is read-only dry-run")
    setup.add_argument("--plan-id", help="Reviewed planId emitted by setup dry-run (required with --apply)")
    setup.add_argument("--receipt", type=Path, help="Override the managed receipt path (default: TARGET/.azhou/hub/receipts/SKILL.json)")
    setup.add_argument(
        "--managed", action="store_true",
        help="Create a receipt on apply for exactly one --skill per plan. "
             "For unmanaged copies of the full catalog, use install --component hub-skills.",
    )
    setup.add_argument("--json", action="store_true", help="Print the setup result as JSON")

    install = subcommands.add_parser("install", help="Preview and confirm installing project components")
    selection = install.add_mutually_exclusive_group(required=True)
    selection.add_argument("--all", action="store_true", help="Select Hub Skills, pstack, and Agent Rules Books (Codex only)")
    selection.add_argument("--component", nargs="+", choices=INSTALL_COMPONENTS, help="Select one or more components")
    install.add_argument("--host", choices=tuple(INSTALL_HOSTS), default="codex", help="Target host (default: codex; Antigravity Desktop is experimental and excludes pstack)")
    install.add_argument("--workspace", type=Path, default=Path.cwd(), help="Target project (defaults to the current directory)")
    install.add_argument("--codex-bin", type=Path, help="Absolute Codex executable path for pstack (defaults to codex on PATH)")
    install.add_argument("--codex-home", type=Path, help="Absolute path to a dedicated Codex home for pstack")
    install.add_argument("--dry-run", action="store_true", help="Show the plan without making any changes")

    for command, help_text in (("repair", "Restore missing artifacts from a managed receipt"), ("uninstall", "Remove artifacts from a managed receipt")):
        lifecycle = subcommands.add_parser(command, help=help_text)
        lifecycle.add_argument("--receipt", type=Path, required=True)
        lifecycle.add_argument("--target", type=Path, required=True)
        lifecycle.add_argument("--apply", action="store_true", help="Apply to the reviewed target; default shows a read-only preview")
        lifecycle.add_argument("--json", action="store_true", help="Emit the plan or result as JSON")

    migrate = subcommands.add_parser("migrate", help="Switch one managed skill between link and copy")
    migrate.add_argument("--receipt", type=Path, required=True)
    migrate.add_argument("--target", type=Path, required=True)
    migrate.add_argument("--mode", choices=["link", "copy"], required=True)
    migrate.add_argument("--apply", action="store_true", help="Apply to the reviewed target; default shows a read-only preview")
    migrate.add_argument("--json", action="store_true", help="Emit the plan or result as JSON")

    receipt_migration = subcommands.add_parser(
        "migrate-receipts",
        help="Move validated managed receipts into the Azhou hub namespace",
    )
    receipt_migration.add_argument("--target", type=Path, required=True)
    receipt_migration.add_argument("--apply", action="store_true")
    receipt_migration.add_argument("--plan-id")
    receipt_migration.add_argument("--json", action="store_true")

    integrations = subcommands.add_parser("integrations", help="Discover or explicitly select one of two optional integrations", add_help=False)
    integrations.add_argument("integration_args", nargs=argparse.REMAINDER)

    scope = subcommands.add_parser("scope", help="Report explicit committed and worktree change paths")
    scope.add_argument("--project", type=Path, default=root, help="Git worktree root (default: this checkout)")
    scope.add_argument("--base", required=True, help="Explicit base commit or unambiguous ref")
    scope.add_argument("--head", required=True, help="Explicit candidate commit or unambiguous ref")

    verify = subcommands.add_parser("verify", help="Run the authoritative repository verification gate")
    verify.add_argument("--python", default=sys.executable, help="Python interpreter for all Python gates")
    verify.add_argument("--print-summary", action="store_true", help="Print the verifier JSON summary before its verdict")
    return parser


def main(argv: list[str] | None = None, *, root: Path = ROOT) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "integrations":
        try:
            from . import azhou_integrations
        except ImportError:
            import azhou_integrations
        return azhou_integrations.main(argv[1:], hub_root=root)
    parser = build_parser(root)
    args = parser.parse_args(argv)
    if args.command == "install":
        return install_components(args, root=root)
    skills = args.skill if getattr(args, "skill", None) else canonical_skills(root)

    if args.command == "scope":
        try:
            payload = change_scope(args.project, args.base, args.head)
        except (ScopeError, OSError, RuntimeError) as exc:
            print(f"scope: {exc}", file=sys.stderr)
            return 1
        print(json.dumps(payload, ensure_ascii=True, indent=2))
        return 0

    if args.command == "info":
        payload = info_payload(root)
        if args.json:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            _print_info(payload)
        return 0

    if args.command == "version":
        payload = version_payload(root)
        if args.json:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            _print_version(payload)
        return 0

    if args.command == "doctor":
        if args.harness_project and len(args.harness_project) != 1:
            parser.error("--harness-project may be specified at most once")
        if args.trust_harness_project and not args.harness_project:
            parser.error("--trust-harness-project requires --harness-project")
        native_project = args.harness_project[0] if args.harness_project else None
        payload = run_doctor(
            root=root,
            target=args.target,
            skills=skills,
            run_verification=args.verify,
            treehouse_root=args.treehouse_root,
            host_root=args.host_root,
            codex_project=args.codex_project,
            harness_project=(native_project[0], Path(native_project[1])) if native_project else None,
            trust_harness_project=args.trust_harness_project,
        )
        if args.json:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            _print_doctor(payload)
        return 0 if payload["valid"] else 1

    if args.command in {"repair", "migrate", "migrate-receipts", "uninstall"} and not args.target.is_absolute():
        payload = _lifecycle_report("fail", [], error="--target must be an absolute path")
        if args.json:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            _print_lifecycle(args.command, payload, args.target)
        return 1

    if args.command == "setup":
        if not args.target.is_absolute():
            payload = _setup_failure(args.target.expanduser().resolve(), args.mode, "--target must be an absolute path")
            if args.json:
                print(json.dumps(payload, ensure_ascii=False, indent=2))
            else:
                _print_setup(payload)
            return 1
        if args.receipt and not args.managed:
            payload = _setup_failure(args.target.expanduser().resolve(), args.mode, "--receipt requires explicit --managed")
            if args.json:
                print(json.dumps(payload, ensure_ascii=False, indent=2))
            else:
                _print_setup(payload)
            return 1
        if args.managed and len(skills) != 1:
            payload = _setup_failure(
                args.target.expanduser().resolve(), args.mode,
                "--managed supports exactly one skill; preview and apply a separate plan for each --skill",
            )
            if args.json:
                print(json.dumps(payload, ensure_ascii=False, indent=2))
            else:
                _print_setup(payload)
            return 1
        if args.managed:
            if args.receipt is None:
                args.receipt = args.target / ".azhou" / "hub" / "receipts" / f"{skills[0]}.json"
            receipt_error = _receipt_path_error(args.receipt, args.target)
            if receipt_error:
                payload = _setup_failure(args.target.expanduser().resolve(), args.mode, receipt_error)
                if args.json:
                    print(json.dumps(payload, ensure_ascii=False, indent=2))
                else:
                    _print_setup(payload)
                return 1
        target_error = _target_root_error(args.target.expanduser().resolve())
        if target_error:
            payload = _setup_failure(args.target.expanduser().resolve(), args.mode, target_error)
            if args.json:
                print(json.dumps(payload, ensure_ascii=False, indent=2))
            else:
                _print_setup(payload)
            return 1
        if args.apply and not args.plan_id:
            payload = _setup_failure(args.target.expanduser().resolve(), args.mode, "--apply requires the reviewed --plan-id")
            if args.json:
                print(json.dumps(payload, ensure_ascii=False, indent=2))
            else:
                _print_setup(payload)
            return 1
        try:
            context = _mutation_lock(args.target) if args.apply else nullcontext()
            with context:
                payload = setup_skills(root=root, target=args.target, skills=skills, mode=args.mode, dry_run=not args.apply, receipt_path=args.receipt, plan_id=args.plan_id)
        except PackageError as exc:
            payload = _setup_failure(args.target.expanduser().resolve(), args.mode, str(exc))
        if args.json:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            apply_command = None
            if payload["status"] == "dry_run" and any(row["status"] == "planned" for row in payload["skills"]):
                apply_command = _setup_apply_command(root, args, payload["planId"])
            _print_setup(payload, apply_command)
        if payload["status"] == "dry_run_same_source":
            return 3
        return 0 if payload["status"] in {"pass", "dry_run"} else 1

    if args.command in {"repair", "uninstall"}:
        receipt = args.receipt.expanduser()
        target = args.target.expanduser().resolve()
        receipt_error = _receipt_path_error(receipt, target)
        loaded, error = _load_receipt(receipt) if receipt_error is None else (None, receipt_error)
        if error or loaded is None or Path(loaded["target"]).resolve() != target:
            payload = _lifecycle_report("fail", [], error=error or "receipt_invalid: target mismatch")
        else:
            fn = repair_receipt if args.command == "repair" else uninstall_receipt
            try:
                context = _mutation_lock(target) if args.apply else nullcontext()
                with context:
                    payload = fn(receipt_path=receipt, target=target, root=root, apply=args.apply)
            except PackageError as exc:
                payload = _lifecycle_report("fail", [], error=str(exc))
        if args.json:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            _print_lifecycle(args.command, payload, args.target)
        return 0 if payload["status"] in {"pass", "dry_run"} else 1

    if args.command == "migrate":
        receipt_error = _receipt_path_error(args.receipt, args.target)
        if receipt_error:
            payload = _lifecycle_report("fail", [], error=receipt_error)
        else:
            try:
                context = _mutation_lock(args.target) if args.apply else nullcontext()
                with context:
                    payload = migrate_receipt(receipt_path=args.receipt, target=args.target, root=root, mode=args.mode, apply=args.apply)
            except PackageError as exc:
                payload = _lifecycle_report("fail", [], error=str(exc))
        if args.json:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            _print_lifecycle(args.command, payload, args.target)
        return 0 if payload["status"] in {"pass", "dry_run"} else 1

    if args.command == "migrate-receipts":
        try:
            context = _mutation_lock(args.target) if args.apply else nullcontext()
            with context:
                payload = migrate_receipt_namespace(
                    target=args.target,
                    root=root,
                    apply=args.apply,
                    plan_id=args.plan_id,
                )
        except PackageError as exc:
            payload = {"status": "fail", "applied": False, "error": str(exc)}
        if args.json:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            _print_lifecycle(args.command, payload, args.target)
        return 0 if payload["status"] in {"planned", "migrated", "already-current", "nothing-to-migrate"} else 1

    if args.command == "verify":
        return run_verifier(root, args.python, print_summary=args.print_summary)

    raise AssertionError(f"unhandled command: {args.command}")


if __name__ == "__main__":
    raise SystemExit(main())
