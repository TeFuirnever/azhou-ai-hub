"""Private, session-scoped timing and usage for the experimental Antigravity panel."""
from __future__ import annotations

import ctypes
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import stat
import sys
import time

import antigravity_usage as usage
from workbench_performance import performance

try:
    import fcntl
except ImportError:
    fcntl = None

SESSION = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", re.I)
BOOT_MARKER = re.compile(r"[0-9a-f]{64}")
MAX_STATE = 4096
MAX_DURATION_NS = 24 * 60 * 60 * 1_000_000_000
LOCK_WAIT_SECONDS = 1.0
USAGE_FIELDS = ("input_tokens", "output_tokens", "cache_read_tokens")


def _boot_marker():
    try:
        if sys.platform == "darwin":
            sysctl = ctypes.CDLL(None).sysctlbyname
            sysctl.argtypes = (ctypes.c_char_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_size_t),
                               ctypes.c_void_p, ctypes.c_size_t)
            data = ctypes.create_string_buffer(38)
            size = ctypes.c_size_t(len(data))
            if sysctl(b"kern.bootsessionuuid", data, ctypes.byref(size), None, 0) != 0 or size.value > len(data):
                return None
            raw = data.value
        elif sys.platform.startswith("linux"):
            with open("/proc/sys/kernel/random/boot_id", "rb") as source:
                raw = source.read(38).removesuffix(b"\n")
        else:
            return None
        value = raw.decode("ascii").lower()
        if SESSION.fullmatch(value) and value != "00000000-0000-0000-0000-000000000000":
            return hashlib.sha256(b"azhou-workbench/antigravity/boot/v1\0" + value.encode("ascii")).hexdigest()
    except (AttributeError, OSError, ValueError):
        pass
    return None


def _state_home() -> Path:
    override = os.environ.get("AZHOU_WORKBENCH_HOME")
    if override is None:
        return Path.home()
    home = Path(override)
    if not home.is_absolute() or home.is_symlink() or not home.is_dir():
        raise ValueError("state home must be an existing absolute non-symlink directory")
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
        raise NotImplementedError("safe state unavailable")
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    current = os.open(home, flags)
    try:
        home_info = os.fstat(current)
        if home_info.st_uid != os.geteuid() or home_info.st_mode & 0o022:
            raise ValueError("unsafe home directory")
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
                    raise ValueError("unsafe state directory")
                if name == "antigravity" and info.st_mode & 0o077:
                    raise ValueError("state directory is not private")
            except BaseException:
                os.close(child)
                raise
            os.close(current)
            current = child
        return current
    except BaseException:
        os.close(current)
        raise


def _lock(descriptor: int, *, write: bool) -> None:
    deadline = time.monotonic() + LOCK_WAIT_SECONDS
    operation = fcntl.LOCK_EX if write else fcntl.LOCK_SH
    while True:
        try:
            fcntl.flock(descriptor, operation | fcntl.LOCK_NB)
            return
        except BlockingIOError:
            remaining = deadline - time.monotonic()
            if not write or remaining <= 0:
                raise
            time.sleep(min(0.01, remaining))


def _file(home: Path, session: str, *, write: bool, create: bool = False) -> tuple[int, int]:
    directory = _open_directory(home, create=create)
    descriptor = None
    try:
        name = hashlib.sha256(session.encode("ascii")).hexdigest() + ".json"
        flags = (os.O_RDWR if write else os.O_RDONLY) | os.O_NOFOLLOW | getattr(os, "O_NONBLOCK", 0)
        if create:
            flags |= os.O_CREAT
        while True:
            descriptor = os.open(name, flags, 0o600, dir_fd=directory)
            info = os.fstat(descriptor)
            if not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid() or info.st_nlink != 1 or info.st_mode & 0o077:
                raise ValueError("unsafe state file")
            _lock(descriptor, write=write)
            try:
                current = os.stat(name, dir_fd=directory, follow_symlinks=False)
            except FileNotFoundError:
                os.close(descriptor)
                descriptor = None
                if not create:
                    raise
                continue
            if (current.st_dev, current.st_ino) != (info.st_dev, info.st_ino):
                os.close(descriptor)
                descriptor = None
                continue
            return directory, descriptor
    except BaseException:
        if descriptor is not None:
            os.close(descriptor)
        os.close(directory)
        raise


def _write_atomic(directory: int, name: str, encoded: bytes) -> None:
    tmp_name = f".{name}.{os.getpid()}.{secrets.token_hex(8)}.tmp"
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
    tmp_fd = os.open(tmp_name, flags, 0o600, dir_fd=directory)
    try:
        remaining = encoded
        while remaining:
            written = os.write(tmp_fd, remaining)
            if not written:
                raise OSError("state write failed")
            remaining = remaining[written:]
        os.fsync(tmp_fd)
        os.close(tmp_fd)
        tmp_fd = -1
        os.replace(tmp_name, name, src_dir_fd=directory, dst_dir_fd=directory)
    except BaseException:
        if tmp_fd >= 0:
            try:
                os.close(tmp_fd)
            except OSError:
                pass
        try:
            os.unlink(tmp_name, dir_fd=directory)
        except OSError:
            pass
        raise


def _read(descriptor: int, *, allow_empty: bool = False) -> dict[str, object]:
    os.lseek(descriptor, 0, os.SEEK_SET)
    raw = os.read(descriptor, MAX_STATE + 1)
    if not raw and allow_empty:
        return {}
    if len(raw) > MAX_STATE:
        raise OSError("oversized state")
    try:
        value = json.loads(raw)
    except (ValueError, RecursionError) as error:
        raise OSError("invalid state") from error
    if not isinstance(value, dict) or value.get("state") not in (
            "running", "complete", "ambiguous", "interrupted", "unavailable"):
        raise OSError("invalid state")
    return value


def _completed(value: object) -> dict[str, object] | None:
    if not isinstance(value, dict) or value.get("state") != "complete":
        return None
    duration = value.get("durationMs")
    if type(duration) is not int or not 0 <= duration <= MAX_DURATION_NS // 1_000_000:
        return None
    result = {"state": "complete", "durationMs": duration}
    counts = ("inputTokens", "outputTokens", "cacheReadTokens")
    rate = value.get("outputTokensPerSecond")
    if (all(type(value.get(k)) is int and 0 <= value[k] <= usage.MAX_TOKENS for k in counts)
            and type(rate) in (int, float) and 0 <= rate <= usage.MAX_TOKENS):
        result.update({k: value[k] for k in (*counts, "outputTokensPerSecond")})
        result["effectiveTps"] = performance(output=value["outputTokens"], turn_ms=duration)["effectiveTps"]
    return result


def _usage_window(previous, invocation, now):
    started = previous.get("invocation_started_ns")
    data = previous.get("usage", {"completed": 0, "model_ns": 0,
                                  "input_tokens": 0, "output_tokens": 0, "cache_read_tokens": 0})
    if (previous.get("invocation") != invocation or type(started) is not int
            or not 0 <= now - started <= MAX_DURATION_NS or not isinstance(data, dict)
            or data.get("completed") != invocation
            or type(data.get("model_ns")) is not int or not 0 <= data["model_ns"] <= MAX_DURATION_NS
            or any(type(data.get(k)) is not int or not 0 <= data[k] <= usage.MAX_TOKENS for k in USAGE_FIELDS)):
        return None
    return data


def _observe_usage(descriptor, directory, name, payload, session, previous, invocation, now):
    if _usage_window(previous, invocation, now) is None:
        previous.pop("invocation", None)
        return previous
    fcntl.flock(descriptor, fcntl.LOCK_UN)
    observed = usage.invocation_usage(payload, session)
    _lock(descriptor, write=True)
    held = os.fstat(descriptor)
    live = os.stat(name, dir_fd=directory, follow_symlinks=False)
    if (live.st_dev, live.st_ino) != (held.st_dev, held.st_ino):
        return None
    current = _read(descriptor)
    identity = ("state", "workspace", "boot", "started_mono_ns", "invocation", "invocation_started_ns")
    if any(current.get(key) != previous.get(key) for key in identity):
        return None
    data = _usage_window(current, invocation, now)
    if observed is None or data is None:
        current.pop("invocation", None)
    else:
        current["usage"] = {"completed": invocation + 1,
                            "model_ns": data["model_ns"] + now - current["invocation_started_ns"],
                            **{key: data[key] + observed[key] for key in USAGE_FIELDS}}
    return current


def _transition(previous, event, invocation, workspace_hash, now, boot, termination_reason, observe):
    opening = event == "PreInvocation" and invocation == 0
    active = previous.get("state") in {"running", "ambiguous"}
    previous_boot = previous.get("boot")
    known_previous_boot = isinstance(previous_boot, str) and BOOT_MARKER.fullmatch(previous_boot)
    same_boot = known_previous_boot and previous_boot == boot
    same_workspace = previous.get("workspace") == workspace_hash
    if active and boot is not None and known_previous_boot and not same_boot:
        if not opening:
            return
        active = False
    finished = previous.get("finished_mono_ns")
    has_terminal_fence = known_previous_boot and type(finished) is int
    if has_terminal_fence and (same_boot or boot is None) and now <= finished:
        return
    started = previous.get("started_mono_ns")
    ordered = active and same_boot and type(started) is int
    invocation_start = previous.get("invocation_started_ns")
    if active and known_previous_boot and (same_boot or boot is None) and any(
            type(value) is int and now < value for value in (started, invocation_start)):
        return
    if opening:
        result = {"state": "ambiguous", "workspace": workspace_hash}
        if boot is not None:
            result.update(boot=boot, started_mono_ns=now)
            if not active:
                result.update(state="running", invocation=0, invocation_started_ns=now)
        elif known_previous_boot:
            if has_terminal_fence:
                result.update(boot=previous_boot, finished_mono_ns=finished)
            if same_workspace and (active or has_terminal_fence):
                result.update(boot=previous_boot, started_mono_ns=now)
    elif not active or not (same_workspace or (
            event == "Stop" and previous.get("state") == "ambiguous" and previous.get("workspace") is None)):
        return
    elif event in {"PreInvocation", "PostInvocation"}:
        if not ordered or previous.get("state") != "running":
            return
        result = previous
        if event == "PreInvocation":
            if result.get("invocation") == invocation - 1:
                result["invocation"] = invocation
                result["invocation_started_ns"] = now
            else:
                result.pop("invocation", None)
        else:
            result = observe(previous, invocation, now)
            if result is None:
                return
            previous = result
    else:
        elapsed = now - started if ordered else None
        if not same_workspace or elapsed is None or previous.get("state") == "ambiguous":
            result = {"state": "unavailable", "workspace": workspace_hash}
        elif termination_reason != "NO_TOOL_CALL":
            result = {"state": "interrupted", "workspace": workspace_hash}
        elif elapsed > MAX_DURATION_NS:
            result = {"state": "unavailable", "workspace": workspace_hash}
        else:
            result = {"state": "complete", "workspace": workspace_hash,
                      "durationMs": round(elapsed / 1_000_000)}
            data = previous.get("usage")
            invocation = previous.get("invocation")
            if (type(invocation) is int and invocation >= 0 and isinstance(data, dict)
                    and data.get("completed") == invocation + 1 and type(data.get("model_ns")) is int
                    and 0 < data["model_ns"] <= MAX_DURATION_NS
                    and all(type(data.get(k)) is int and 0 <= data[k] <= usage.MAX_TOKENS
                            for k in USAGE_FIELDS)):
                result.update({"inputTokens": data["input_tokens"], "outputTokens": data["output_tokens"],
                               "cacheReadTokens": data["cache_read_tokens"],
                               "outputTokensPerSecond": performance(
                                   output=data["output_tokens"], model_ns=data["model_ns"]
                               )["outputTokensPerSecond"]})
        if boot is not None:
            result.update(boot=boot, finished_mono_ns=now)
        elif same_workspace and known_previous_boot:
            fence = max(now, finished) if type(finished) is int else now
            result.update(boot=previous_boot, finished_mono_ns=fence)
    if (result is not previous and result["state"] != "complete"
            and same_workspace):
        prior = _completed(previous if previous.get("state") == "complete" else previous.get("lastCompleted"))
        if prior is not None:
            result["lastCompleted"] = prior
    return result


def record(payload: object, *, home: Path | None = None, observe_usage: bool = False) -> None:
    identity = event_identity(payload)
    if identity is None:
        return
    session, workspace_hash = identity
    event = payload.get("hookEventName")
    if event not in (("PostInvocation",) if observe_usage else ("PreInvocation", "Stop")):
        return
    invocation = payload.get("invocationNum")
    if event in {"PreInvocation", "PostInvocation"} and (type(invocation) is not int or invocation < 0):
        return
    if event == "Stop" and (payload.get("fullyIdle") is not True or payload.get("continuationActive") is not False):
        return
    now = time.monotonic_ns()
    boot = _boot_marker()
    opening = event == "PreInvocation" and invocation == 0
    name = hashlib.sha256(session.encode("ascii")).hexdigest() + ".json"
    directory = descriptor = None
    try:
        directory, descriptor = _file(home or _state_home(), session, write=True, create=opening)
        try:
            previous = _read(descriptor, allow_empty=opening)
        except OSError:
            if not opening:
                raise
            previous = {}
        def observe(state, number, sampled_at):
            return _observe_usage(descriptor, directory, name, payload, session, state, number, sampled_at)

        result = _transition(previous, event, invocation, workspace_hash, now, boot,
                             payload.get("terminationReason"), observe)
        if result is None:
            return
        encoded = json.dumps(result, separators=(",", ":")).encode("utf-8")
        _write_atomic(directory, name, encoded)
    except (OSError, ValueError, TypeError, NotImplementedError, RecursionError):
        return
    finally:
        if descriptor is not None:
            os.close(descriptor)
        if directory is not None:
            os.close(directory)


def _with_cache_rate(sample: dict[str, object]) -> dict[str, object]:
    if "cacheReadTokens" in sample:
        cached = sample["cacheReadTokens"]
        rate = performance(input=sample["inputTokens"] + cached, cached=cached)["cacheHitPercent"]
        if rate is not None:
            sample["cacheHitPercent"] = rate
    return sample


def snapshot(session: str, *, home: Path | None = None) -> dict[str, object]:
    if not isinstance(session, str) or not SESSION.fullmatch(session):
        return {"state": "unbound"}
    directory = descriptor = None
    try:
        directory, descriptor = _file(home or _state_home(), session.lower(), write=False)
        value = _read(descriptor, allow_empty=True)
        state = value.get("state", "unavailable")
        if state == "complete":
            completed = _completed(value)
            if completed is None:
                raise OSError("invalid completed state")
            return _with_cache_rate(completed)
        prior = _completed(value.get("lastCompleted")) if value.get("workspace") is not None else None
        if state == "running":
            mono = value.get("started_mono_ns")
            if type(mono) is not int and prior is None:
                raise OSError("invalid running state")
            boot = _boot_marker()
            if (boot is None or value.get("boot") != boot or type(mono) is not int
                    or not 0 <= time.monotonic_ns() - mono <= MAX_DURATION_NS):
                state = "unavailable"
        result = {"state": "unavailable" if state == "ambiguous" else state}
        if prior is not None:
            result["lastCompleted"] = _with_cache_rate(prior)
        return result
    except FileNotFoundError:
        return {"state": "unavailable"}
    except (ValueError, TypeError, NotImplementedError, RecursionError) as error:
        raise OSError("could not read timing state") from error
    finally:
        if descriptor is not None:
            os.close(descriptor)
        if directory is not None:
            os.close(directory)
