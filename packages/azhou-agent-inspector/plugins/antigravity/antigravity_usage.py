"""Read bounded usage metadata from the current host-supplied transcript."""
from __future__ import annotations

import json
import os
from pathlib import Path
import stat

MAX_TRANSCRIPT_BYTES = 8 * 1024 * 1024
MAX_TOKENS = 100_000_000


def invocation_usage(payload: dict, session: str, *, home: Path | None = None) -> dict[str, int] | None:
    """Return one completed model invocation, or nothing when attribution is uncertain."""
    path, first = payload.get("transcriptPath"), payload.get("initialNumSteps")
    if not isinstance(path, str) or type(first) is not int or first < 0:
        return None
    home = home or Path.home()
    candidate = Path(path).expanduser()
    try:
        relative = candidate.relative_to(home)
    except ValueError:
        return None
    parts = relative.parts
    if (len(parts) != 7 or parts[0] != ".gemini" or parts[1] not in {"antigravity", "antigravity-cli"}
            or parts[2] != "brain" or parts[3].lower() != session
            or parts[4:6] != (".system_generated", "logs")
            or parts[6] not in {"transcript.jsonl", "transcript_full.jsonl"}):
        return None
    if not all(hasattr(os, name) for name in ("O_DIRECTORY", "O_NOFOLLOW", "geteuid")):
        return None
    directory = descriptor = None
    try:
        directory = os.open(home, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        info = os.fstat(directory)
        if info.st_uid != os.geteuid() or info.st_mode & 0o022:
            return None
        for part in parts[:-1]:
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=directory)
            os.close(directory)
            directory = child
            info = os.fstat(directory)
            if info.st_uid != os.geteuid() or info.st_mode & 0o022:
                return None
        descriptor = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_NONBLOCK", 0), dir_fd=directory)
        before = os.fstat(descriptor)
        if (not stat.S_ISREG(before.st_mode) or before.st_uid != os.geteuid() or before.st_nlink != 1
                or before.st_mode & 0o022 or before.st_size > MAX_TRANSCRIPT_BYTES):
            return None
        raw = bytearray()
        while len(raw) <= MAX_TRANSCRIPT_BYTES:
            chunk = os.read(descriptor, min(65536, MAX_TRANSCRIPT_BYTES + 1 - len(raw)))
            if not chunk:
                break
            raw.extend(chunk)
        after = os.fstat(descriptor)
        if (len(raw) > MAX_TRANSCRIPT_BYTES or not raw.endswith(b"\n")
                or (before.st_ino, before.st_size, before.st_mtime_ns) != (after.st_ino, after.st_size, after.st_mtime_ns)):
            return None
        matches = []
        for index, line in enumerate(raw.splitlines()):
            row = json.loads(line)
            if not isinstance(row, dict) or type(row.get("step_index")) is not int or row["step_index"] != index:
                return None
            if index >= first and row.get("type") == "PLANNER_RESPONSE":
                if row.get("source") != "MODEL" or row.get("status") != "DONE":
                    return None
                counts = {k: row.get(k) for k in ("input_tokens", "output_tokens", "cache_read_tokens")}
                if any(type(v) is not int or not 0 <= v <= MAX_TOKENS for v in counts.values()):
                    return None
                matches.append(counts)
        return matches[0] if len(matches) == 1 else None
    except (OSError, ValueError, TypeError, UnicodeError, RecursionError):
        return None
    finally:
        if descriptor is not None:
            os.close(descriptor)
        if directory is not None:
            os.close(directory)
