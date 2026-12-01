"""Private, host-event timing state for the experimental Antigravity panel."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import stat
import time

try:
    import fcntl
except ImportError:
    fcntl = None

SESSION = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", re.I)
MAX_STATE = 4096
MAX_DURATION_NS = 24 * 60 * 60 * 1_000_000_000
MAX_CLOCK_DRIFT_NS = 5 * 1_000_000_000


def _state_home() -> Path:
    override = os.environ.get("AZHOU_WORKBENCH_HOME")
    if override is None:
        return Path.home()
    home = Path(override)
    if not home.is_absolute() or home.is_symlink() or not home.is_dir():
        raise OSError("state home must be an existing absolute non-symlink directory")
    return home


def event_identity(payload: object) -> tuple[str, str] | None:
    if not isinstance(payload, dict):
        return None
    session, cwd, workspaces = payload.get("conversationId"), payload.get("cwd"), payload.get("workspacePaths")
    if not isinstance(session, str) or not SESSION.fullmatch(session):
        return None
    if not isinstance(workspaces, list) or len(workspaces) != 1 or not isinstance(workspaces[0], str):
        return None
    if not isinstance(cwd, str) or not Path(cwd).is_absolute() or not Path(workspaces[0]).is_absolute():
        return None
    try:
        workspace = Path(workspaces[0]).resolve(strict=True)
        if not workspace.is_dir() or Path(cwd).resolve(strict=True) != workspace:
            return None
    except (OSError, ValueError, RuntimeError):
        return None
    return session.lower(), hashlib.sha256(str(workspace).encode("utf-8")).hexdigest()


def _open_directory(home: Path, *, create: bool) -> int:
    if fcntl is None or not all(hasattr(os, name) for name in ("O_DIRECTORY", "O_NOFOLLOW", "geteuid")):
        raise OSError("safe state unavailable")
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    current = os.open(home, flags)
    try:
        home_info = os.fstat(current)
        if home_info.st_uid != os.geteuid() or home_info.st_mode & 0o022:
            raise OSError("unsafe home directory")
        for name in (".cache", "azhou-agent-workbench", "antigravity"):
            if create:
                try:
                    os.mkdir(name, 0o700, dir_fd=current)
                except FileExistsError:
                    pass
            child = os.open(name, flags, dir_fd=current)
            try:
                info = os.fstat(child)
                if info.st_uid != os.geteuid() or info.st_mode & 0o022:
                    raise OSError("unsafe state directory")
                if name == "antigravity" and info.st_mode & 0o077:
                    raise OSError("state directory is not private")
            except BaseException:
                os.close(child)
                raise
            os.close(current)
            current = child
        return current
    except BaseException:
        os.close(current)
        raise


def _file(home: Path, session: str, *, write: bool) -> tuple[int, int]:
    directory = _open_directory(home, create=write)
    descriptor = None
    try:
        name = hashlib.sha256(session.encode("ascii")).hexdigest() + ".json"
        flags = (os.O_RDWR | os.O_CREAT if write else os.O_RDONLY) | os.O_NOFOLLOW | getattr(os, "O_NONBLOCK", 0)
        descriptor = os.open(name, flags, 0o600, dir_fd=directory)
        info = os.fstat(descriptor)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid() or info.st_nlink != 1 or info.st_mode & 0o077:
            raise OSError("unsafe state file")
        fcntl.flock(descriptor, (fcntl.LOCK_EX if write else fcntl.LOCK_SH) | fcntl.LOCK_NB)
        return directory, descriptor
    except BaseException:
        if descriptor is not None:
            os.close(descriptor)
        os.close(directory)
        raise


def _read(descriptor: int) -> dict[str, object]:
    os.lseek(descriptor, 0, os.SEEK_SET)
    raw = os.read(descriptor, MAX_STATE + 1)
    if not raw:
        return {}
    if len(raw) > MAX_STATE:
        raise ValueError("oversized state")
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError("invalid state")
    return value


def record(payload: object, *, home: Path | None = None) -> None:
    identity = event_identity(payload)
    if identity is None:
        return
    session, workspace_hash = identity
    event = payload.get("hookEventName")
    invocation = payload.get("invocationNum")
    if event == "PreInvocation" and (type(invocation) is not int or invocation != 0):
        return
    if event == "Stop" and (payload.get("fullyIdle") is not True or payload.get("continuationActive") is not False):
        return
    if event not in {"PreInvocation", "Stop"}:
        return
    directory = descriptor = None
    try:
        directory, descriptor = _file(home or _state_home(), session, write=True)
        previous = _read(descriptor)
        if event == "PreInvocation":
            if previous.get("state") in {"running", "ambiguous"}:
                result = {"state": "ambiguous"}
            else:
                result = {"state": "running", "workspace": workspace_hash,
                          "started_wall_ns": time.time_ns(), "started_mono_ns": time.monotonic_ns()}
        else:
            if previous.get("state") == "ambiguous":
                result = {"state": "unavailable"}
            elif previous.get("state") != "running" or previous.get("workspace") != workspace_hash:
                return
            elif payload.get("terminationReason") != "NO_TOOL_CALL":
                result = {"state": "interrupted"}
            else:
                wall, mono = previous.get("started_wall_ns"), previous.get("started_mono_ns")
                if type(wall) is not int or type(mono) is not int:
                    result = {"state": "unavailable"}
                else:
                    elapsed = time.monotonic_ns() - mono
                    wall_elapsed = time.time_ns() - wall
                    if elapsed < 0 or elapsed > MAX_DURATION_NS or abs(elapsed - wall_elapsed) > MAX_CLOCK_DRIFT_NS:
                        result = {"state": "unavailable"}
                    else:
                        result = {"state": "complete", "durationMs": round(elapsed / 1_000_000)}
        encoded = json.dumps(result, separators=(",", ":")).encode("utf-8")
        os.lseek(descriptor, 0, os.SEEK_SET)
        os.ftruncate(descriptor, 0)
        while encoded:
            written = os.write(descriptor, encoded)
            if not written:
                raise OSError("state write failed")
            encoded = encoded[written:]
    except (OSError, ValueError, TypeError, NotImplementedError, RecursionError):
        return
    finally:
        if descriptor is not None:
            os.close(descriptor)
        if directory is not None:
            os.close(directory)


def snapshot(session: str, *, home: Path | None = None) -> dict[str, object]:
    if not isinstance(session, str) or not SESSION.fullmatch(session):
        return {"state": "unbound"}
    directory = descriptor = None
    try:
        directory, descriptor = _file(home or _state_home(), session.lower(), write=False)
        value = _read(descriptor)
        if value.get("state") == "complete" and type(value.get("durationMs")) is int and 0 <= value["durationMs"] <= MAX_DURATION_NS // 1_000_000:
            return {"state": "complete", "durationMs": value["durationMs"]}
        if value.get("state") == "interrupted":
            return {"state": "interrupted"}
        if value.get("state") == "running":
            wall, mono = value.get("started_wall_ns"), value.get("started_mono_ns")
            if type(wall) is int and type(mono) is int:
                elapsed = time.monotonic_ns() - mono
                if 0 <= elapsed <= MAX_DURATION_NS and abs(elapsed - (time.time_ns() - wall)) <= MAX_CLOCK_DRIFT_NS:
                    return {"state": "running"}
    except (OSError, ValueError, TypeError, NotImplementedError, RecursionError):
        pass
    finally:
        if descriptor is not None:
            os.close(descriptor)
        if directory is not None:
            os.close(directory)
    return {"state": "unavailable"}
