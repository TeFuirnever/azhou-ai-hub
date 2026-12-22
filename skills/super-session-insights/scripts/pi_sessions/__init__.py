"""Normalize explicit Pi v3 linear JSONL stores without retaining transcript content."""

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import stat

MAX_HEADER_BYTES = 16 * 1024
MAX_FILE_BYTES = 16 * 1024 * 1024
MAX_FILES = 1000
STATE_ENTRIES = {
    "thinking_level_change", "model_change", "usage", "compaction",
    "custom", "custom_message", "context_edit", "label", "session_info",
}
NON_DIALOGUE = {"toolResult", "bashExecution", "custom", "compactionSummary"}
BUILTIN_TOOLS = {"read", "bash", "edit", "write", "grep", "find", "ls"}
STOP_REASONS = {"pending", "stop", "length", "toolUse", "error", "aborted", "deferred"}


class PiStoreHold(ValueError):
    """A Pi store is missing needed evidence; report no partial statistics."""


def project_key(cwd):
    return "project-" + hashlib.sha256(cwd.encode("utf-8")).hexdigest()[:16]


def pi_session_files(root: Path, project=None):
    directory = root / "sessions"
    if root.is_symlink() or directory.is_symlink():
        raise PiStoreHold("linked Pi store")
    if not directory.is_dir():
        return None
    paths = []
    if project is not None:
        encoded = project[1:] if project.startswith(("/", "\\")) else project
        encoded = encoded.translate(str.maketrans({"/": "-", "\\": "-", ":": "-"}))
        chosen = directory / f"--{encoded}--"
        candidates = [chosen] if chosen.exists() or chosen.is_symlink() else []
    else:
        try:
            candidates = sorted(directory.iterdir())
        except OSError as exc:
            raise PiStoreHold("unreadable Pi store") from exc
    try:
        for folder in candidates:
            if not (folder.name.startswith("--") and folder.name.endswith("--")):
                if folder.suffix == ".jsonl" or folder.is_dir():
                    raise PiStoreHold("unrecognized Pi project store layout")
                continue
            if folder.is_symlink() or not folder.is_dir():
                raise PiStoreHold("linked or invalid Pi project directory")
            for path in sorted(folder.iterdir()):
                if path.suffix != ".jsonl":
                    continue
                if len(paths) >= MAX_FILES:
                    raise PiStoreHold("Pi store exceeds bounded file count")
                if path.is_symlink() or not path.is_file():
                    raise PiStoreHold("linked or invalid Pi session file")
                paths.append(path)
    except OSError as exc:
        raise PiStoreHold("unreadable Pi store") from exc
    return paths


def parse_time(value):
    if not isinstance(value, str):
        raise PiStoreHold("invalid Pi timestamp")
    try:
        timestamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if timestamp.tzinfo is None:
            raise ValueError
        return timestamp.astimezone(timezone.utc).isoformat()
    except (ValueError, OverflowError) as exc:
        raise PiStoreHold("invalid Pi timestamp") from exc


def read_selected_file(path, project, *, header_only=False):
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
        with os.fdopen(fd, "rb", buffering=0) as stream:
            status = os.fstat(stream.fileno())
            if not stat.S_ISREG(status.st_mode):
                raise PiStoreHold("Pi session is not a bounded regular file")
            first = b""
            if project is not None:
                first = stream.readline(MAX_HEADER_BYTES + 1)
                if not first or len(first) > MAX_HEADER_BYTES:
                    raise PiStoreHold("missing or oversized Pi header")
                try:
                    header = json.loads(first.decode("utf-8"), object_pairs_hook=unique_object)
                    _, cwd = parse_header(header)
                    cwd.encode("utf-8")
                except (ValueError, RecursionError) as exc:
                    raise PiStoreHold("malformed or ambiguous Pi header") from exc
                if cwd != project:
                    return None
            if header_only:
                return first
            if status.st_size > MAX_FILE_BYTES:
                raise PiStoreHold("Pi session exceeds bounded file size")
            data = first + stream.read(MAX_FILE_BYTES + 1 - len(first))
        if len(data) > MAX_FILE_BYTES:
            raise PiStoreHold("Pi session exceeds bounded file size")
        return data
    except OSError as exc:
        raise PiStoreHold("unreadable Pi session") from exc


def count_project_sessions(files, project):
    return sum(read_selected_file(path, project, header_only=True) is not None for path in files)


def unique_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise PiStoreHold("duplicate Pi JSON field")
    return result


def parse_header(header):
    if (not isinstance(header, dict) or header.get("type") != "session"
            or type(header.get("version")) is not int or header["version"] != 3):
        raise PiStoreHold("unverified Pi session schema (expected v3)")
    raw_id, cwd = header.get("id"), header.get("cwd")
    if not isinstance(raw_id, str) or not raw_id or not isinstance(cwd, str) or not cwd:
        raise PiStoreHold("missing Pi session identity or project")
    parse_time(header.get("timestamp"))
    return raw_id, cwd


def parse_session(data):
    try:
        records = [json.loads(line, object_pairs_hook=unique_object) for line in data.decode("utf-8").split("\n") if line.strip(" \t\r")]
    except (ValueError, RecursionError) as exc:
        raise PiStoreHold("malformed Pi JSONL") from exc
    if not records or any(not isinstance(row, dict) for row in records):
        raise PiStoreHold("missing Pi session header or invalid entry")
    header = records[0]
    raw_id, cwd = parse_header(header)
    if header.get("parentSession") is not None:
        raise PiStoreHold("forked Pi session")
    session = {
        "session_id": "pi-" + hashlib.sha256(raw_id.encode("utf-8")).hexdigest()[:16],
        "project": project_key(cwd), "turns": 0, "user_messages": 0,
        "assistant_messages": 0, "interruptions": 0, "errors": 0, "tool_calls": {},
        "message_timestamps": [], "first_prompt": None, "first_prompt_sha256": None,
    }
    seen = set()
    last = None
    aborted_turn = False
    for row in records[1:]:
        kind, identity = row.get("type"), row.get("id")
        if (not isinstance(identity, str) or not identity or identity in seen
                or "parentId" not in row or row["parentId"] != last):
            raise PiStoreHold("branched, duplicate or incomplete Pi entry chain")
        seen.add(identity)
        last = identity
        moment = parse_time(row.get("timestamp"))
        if kind in STATE_ENTRIES:
            continue
        if kind != "message" or not isinstance(row.get("message"), dict):
            raise PiStoreHold("unverified Pi session entry")
        message = row["message"]
        role = message.get("role")
        if role in NON_DIALOGUE:
            continue
        if role == "user":
            aborted_turn = False
            session["turns"] += 1
            session["user_messages"] += 1
        elif role == "assistant":
            reason, content = message.get("stopReason"), message.get("content")
            if reason not in STOP_REASONS or not isinstance(content, list):
                raise PiStoreHold("unverified Pi assistant message")
            if reason in {"pending", "deferred"}:
                raise PiStoreHold("incomplete Pi assistant message")
            session["assistant_messages"] += 1
            if reason == "aborted" and session["turns"] and not aborted_turn:
                session["interruptions"] += 1
                aborted_turn = True
            session["errors"] += int(reason == "error")
            for block in content:
                if not isinstance(block, dict) or block.get("type") not in {"text", "thinking", "toolCall"}:
                    raise PiStoreHold("unverified Pi assistant content type")
                if block["type"] == "toolCall":
                    name = block.get("name")
                    if not isinstance(name, str) or not name:
                        raise PiStoreHold("invalid Pi tool name")
                    label = name if name in BUILTIN_TOOLS else "other"
                    counts = session["tool_calls"]
                    counts[label] = counts.get(label, 0) + 1
        else:
            raise PiStoreHold("unverified Pi message role")
        session["message_timestamps"].append(moment)
    timestamps = session["message_timestamps"]
    session["start"] = min(timestamps, default=None)
    session["end"] = max(timestamps, default=None)
    return raw_id, cwd, session


def scan_pi_store(files, project):
    admitted = []
    seen = set()
    digest = hashlib.sha256()
    file_count = 0
    for path in files:
        data = read_selected_file(path, project)
        if data is None:
            continue
        file_count += 1
        try:
            raw_id, cwd, session = parse_session(data)
        except (TypeError, UnicodeError) as exc:
            raise PiStoreHold("invalid Pi field shape") from exc
        if raw_id in seen:
            raise PiStoreHold("duplicate Pi session identity")
        seen.add(raw_id)
        digest.update(hashlib.sha256(data).digest())
        if project is not None and project != cwd:
            raise PiStoreHold("Pi project identity changed during read")
        if session["start"] is not None:
            admitted.append(session)
    return admitted, {
        "files_scanned": file_count, "file_count": file_count, "malformed_lines": 0,
        "skipped_subagent_sessions": None, "composite_sha256": digest.hexdigest(),
    }
