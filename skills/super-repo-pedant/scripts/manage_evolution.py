#!/usr/bin/env python3
"""Record bounded super-repo-pedant signals and validate isolated evolution candidates."""

from __future__ import annotations

import argparse
import errno
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable, Iterator

sys.dont_write_bytecode = True

SCRIPT_DIRECTORY = Path(__file__).resolve().parent
if str(SCRIPT_DIRECTORY) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIRECTORY))
import azhou_runtime_state
import promotion_binding


SIGNAL_SCHEMA = "super-repo-pedant.evolution-signal.v1"
CANDIDATE_SCHEMA = "super-repo-pedant.evolution-candidate.v1"
EVALUATION_SCHEMA = "super-repo-pedant.evolution-evaluation.v1"
LEGACY_SIGNAL_SCHEMA = "repo-pedant.evolution-signal.v1"
LEGACY_CANDIDATE_SCHEMA = "repo-pedant.evolution-candidate.v1"
LEGACY_EVALUATION_SCHEMA = "repo-pedant.evolution-evaluation.v1"
MECHANISM_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
DIGEST_RE = re.compile(r"^[a-f0-9]{64}$")
SEVERITIES = {"low", "medium", "high", "critical"}
OUTCOMES = {"success", "partial", "failure", "unknown"}
CATEGORIES = {"scope", "authority", "deletion", "stale_fact", "verification", "verbosity", "safety", "authorization", "privacy", "data_loss", "trigger", "inventory"}
SOURCES = {"user_feedback", "receipt", "check", "history", "hook", "synthetic", "manual_review"}
PROVENANCE = {"curated", "learned", "imported", "unknown"}
REQUIRED_CHECKS = {"schema", "privacy", "authorization", "size", "regression"}
FORBIDDEN_KEYS = {"raw_text", "transcript", "command", "tool_input", "tool_output", "secret", "prompt_body"}
SIGNAL_FIELDS = {
    "schema_version", "signal_id", "observed_at", "project_id", "runtime", "session_digest",
    "source", "provenance", "category", "mechanism", "severity", "outcome", "user_feedback",
    "evidence_digest", "privacy", "authorization",
}
SIGNAL_CLASSIFICATIONS = {"privacy": "digests-only", "authorization": "observation-only"}


class EvolutionError(ValueError):
    pass


PERMANENT_LOCK_ERRNOS = frozenset({errno.EOPNOTSUPP, errno.ENOSYS, errno.EINVAL, errno.EPERM})


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def iso_now() -> str:
    return now_utc().isoformat(timespec="seconds")


def digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def parse_time(value: object) -> datetime:
    if not isinstance(value, str):
        raise EvolutionError("timestamp must be ISO-8601")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
    except (ValueError, OverflowError) as exc:
        raise EvolutionError("timestamp must be ISO-8601") from exc


def project_identity(project: Path) -> str:
    project = project.expanduser().resolve()
    def resolve_identity(env: dict[str, str] | None) -> str:
        try:
            process = subprocess.run(
                ["git", "-C", str(project), "config", "--get", "remote.origin.url"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=5,
                check=False,
                env=env,
            )
        except (OSError, subprocess.TimeoutExpired, UnicodeError) as exc:
            raise EvolutionError("project identity could not be verified") from exc
        if process.returncode not in (0, 1):
            raise EvolutionError("project identity could not be verified")
        remote = process.stdout.strip() if process.returncode == 0 else ""
        if remote:
            remote = re.sub(r"(?i)(https?://)[^/@]+@", r"\1", remote)
            basis = f"remote:{remote.removesuffix('.git')}"
        else:
            basis = f"path:{project}"
        return digest(basis)[:24]

    isolated_env = {key: value for key, value in os.environ.items() if not key.upper().startswith("GIT_")}
    isolated_env.update({"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull})
    inherited = resolve_identity(None)
    if inherited != resolve_identity(isolated_env):
        raise EvolutionError("project identity depends on inherited Git configuration; inspect it before retry")
    return inherited


def inside(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def safe_state_root(project: Path, value: Path | None) -> Path:
    project = project.expanduser().resolve()
    if not project.is_dir():
        raise EvolutionError("project directory missing")
    try:
        namespace = azhou_runtime_state.state_path(project, "super-repo-pedant")
        if value is None:
            return azhou_runtime_state.state_path(project, "super-repo-pedant", "evolution")
        raw = value.expanduser()
        if raw.is_absolute():
            relative = raw.absolute().relative_to(project)
        else:
            relative = raw
        candidate = azhou_runtime_state.relative_path(project, relative)
        candidate.relative_to(namespace)
        return candidate
    except (ValueError, azhou_runtime_state.StateError) as exc:
        raise EvolutionError("evolution state must stay inside .azhou/super-repo-pedant") from exc


def contains_forbidden_key(value: Any) -> bool:
    if isinstance(value, dict):
        return any(key in FORBIDDEN_KEYS or contains_forbidden_key(item) for key, item in value.items())
    if isinstance(value, list):
        return any(contains_forbidden_key(item) for item in value)
    return False


def validate_signal(signal: Any) -> list[str]:
    errors: list[str] = []
    if not isinstance(signal, dict):
        return ["signal: expected object"]
    if signal.get("schema_version") not in (SIGNAL_SCHEMA, LEGACY_SIGNAL_SCHEMA):
        errors.append("schema_version")
    if set(signal) - SIGNAL_FIELDS:
        errors.append("unknown_fields")
    if not isinstance(signal.get("signal_id"), str) or not DIGEST_RE.fullmatch(signal["signal_id"]):
        errors.append("signal_id")
    for field in ("project_id", "session_digest", "evidence_digest"):
        if not isinstance(signal.get(field), str) or not re.fullmatch(r"[a-f0-9]{16,64}", signal[field]):
            errors.append(field)
    for field, choices in (
        ("severity", SEVERITIES), ("outcome", OUTCOMES), ("category", CATEGORIES),
        ("source", SOURCES), ("provenance", PROVENANCE),
    ):
        value = signal.get(field)
        if not isinstance(value, str) or value not in choices:
            errors.append(field)
    if not isinstance(signal.get("mechanism"), str) or not MECHANISM_RE.fullmatch(signal["mechanism"]):
        errors.append("mechanism")
    if not isinstance(signal.get("runtime"), str) or not signal["runtime"].strip():
        errors.append("runtime")
    if signal.get("user_feedback") not in ("accepted", "corrected", "rejected", "none"):
        errors.append("user_feedback")
    if signal.get("schema_version") == SIGNAL_SCHEMA:
        for field, value in SIGNAL_CLASSIFICATIONS.items():
            if signal.get(field) != value:
                errors.append(field)
    elif signal.get("schema_version") == LEGACY_SIGNAL_SCHEMA:
        for field, value in SIGNAL_CLASSIFICATIONS.items():
            if field in signal and signal[field] != value:
                errors.append(field)
    try:
        parse_time(signal.get("observed_at", ""))
    except EvolutionError:
        errors.append("observed_at")
    if contains_forbidden_key(signal):
        errors.append("forbidden_raw_field")
    return errors


def secure_state_target(path: Path, root: Path) -> None:
    """Refuse a symlinked leaf and harden the private parent chain (skill-standard §2.1)."""
    if path.is_symlink():
        raise EvolutionError(f"evolution state path cannot be a symlink: {path}")
    try:
        azhou_runtime_state.ensure_private_directory(path.parent, root=root)
    except azhou_runtime_state.StateError as exc:
        raise EvolutionError(str(exc)) from exc


@contextmanager
def transaction_lock(state_root: Path, root: Path, *, timeout: float = 30.0) -> Iterator[None]:
    """Serialize appends against the whole archive transaction.

    The lock lives on a dedicated file because the live batch is republished
    with os.replace(): an flock on the replaced inode would keep protecting a
    file no reader ever sees again."""
    if os.name == "nt":
        try:
            import msvcrt
        except ImportError as exc:
            raise EvolutionError("evolution state locking is unavailable on this platform") from exc
    else:
        try:
            import fcntl
        except ImportError as exc:
            raise EvolutionError("evolution state locking is unavailable on this platform") from exc
    lock_path = state_root / ".transaction.lock"
    secure_state_target(lock_path, root)
    try:
        descriptor = os.open(lock_path, os.O_RDWR | os.O_CREAT, 0o600)
    except OSError as exc:
        raise EvolutionError(f"cannot open the transaction lock: {lock_path} ({exc})") from exc
    deadline = time.monotonic() + timeout
    acquired = False
    try:
        while True:
            try:
                if os.name == "nt":
                    os.lseek(descriptor, 0, os.SEEK_SET)
                    msvcrt.locking(descriptor, msvcrt.LK_NBLCK, 1)
                else:
                    fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
                acquired = True
                break
            except OSError as exc:
                if exc.errno in PERMANENT_LOCK_ERRNOS or (
                    os.name == "nt" and exc.errno not in {errno.EACCES, errno.EAGAIN}
                ):
                    raise EvolutionError(
                        f"evolution state locking is unavailable on this filesystem: {exc}"
                    ) from exc
                if time.monotonic() >= deadline:
                    raise EvolutionError(
                        "evolution state is busy: another command holds the transaction lock"
                    ) from exc
                time.sleep(0.05)
        yield
    finally:
        try:
            if acquired and os.name == "nt":
                try:
                    os.lseek(descriptor, 0, os.SEEK_SET)
                    msvcrt.locking(descriptor, msvcrt.LK_UNLCK, 1)
                except OSError as exc:
                    raise EvolutionError("cannot release the evolution transaction lock") from exc
        finally:
            os.close(descriptor)


def append_jsonl(path: Path, value: dict[str, Any], *, root: Path) -> None:
    secure_state_target(path, root)
    line = json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n"
    try:
        flags = os.O_RDWR | os.O_APPEND | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0)
        descriptor = os.open(path, flags, 0o600)
        if hasattr(os, "fchmod"):
            os.fchmod(descriptor, 0o600)
    except OSError as exc:
        raise EvolutionError(f"cannot append to private state file: {path} ({exc})") from exc
    with os.fdopen(descriptor, "a", encoding="utf-8", newline="") as handle:
        if os.lseek(handle.fileno(), 0, os.SEEK_END):
            os.lseek(handle.fileno(), -1, os.SEEK_END)
            if os.read(handle.fileno(), 1) != b"\n":
                raise EvolutionError("cannot append to an unterminated signal batch; reconcile the live batch first")
        handle.write(line)
        handle.flush()
        os.fsync(handle.fileno())


def parse_signal_line(line: str) -> dict[str, Any] | None:
    try:
        value = json.loads(line)
        return None if validate_signal(value) else value
    except (ValueError, RecursionError):
        return None


def read_jsonl(paths: Iterable[Path], *, required: bool = False) -> tuple[list[dict[str, Any]], int]:
    rows: list[dict[str, Any]] = []
    parse_errors = 0
    for path in paths:
        if not path.is_file():
            if required:
                raise EvolutionError("explicit signal file unavailable; check its path and access before retrying")
            continue
        try:
            lines = path.read_text(encoding="utf-8").split("\n")
        except (OSError, UnicodeError) as exc:
            if required:
                raise EvolutionError("explicit signal file unavailable; check its path and access before retrying") from exc
            parse_errors += 1
            continue
        for line in lines:
            if not line.strip():
                continue
            value = parse_signal_line(line)
            if value is None:
                parse_errors += 1
                continue
            rows.append(value)
    return rows, parse_errors


def write_private_text(path: Path, text: str, *, root: Path) -> None:
    """Atomically publish one private state file at 0600 below hardened 0700 parents."""
    secure_state_target(path, root)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except OSError as exc:
        raise EvolutionError(f"cannot write private state file: {path} ({exc})") from exc
    finally:
        temporary.unlink(missing_ok=True)


def write_json(path: Path, value: Any, *, root: Path) -> None:
    write_private_text(path, json.dumps(value, ensure_ascii=False, indent=2) + "\n", root=root)


def pending_archive(state_root: Path, project: Path) -> dict[str, Any] | None:
    path = state_root / ".archive-pending.json"
    secure_state_target(path, project)
    if not path.exists():
        return None
    value = load_json(path)
    if (
        not isinstance(value, dict)
        or set(value) != {"candidate_id", "evidence_archive", "archive_sha256", "archived_signal_count"}
        or not isinstance(value["candidate_id"], str)
        or not re.fullmatch(r"[a-f0-9]{24}", value["candidate_id"])
        or not isinstance(value["evidence_archive"], str)
        or not isinstance(value["archive_sha256"], str)
        or not DIGEST_RE.fullmatch(value["archive_sha256"])
        or not isinstance(value["archived_signal_count"], int)
        or isinstance(value["archived_signal_count"], bool)
        or value["archived_signal_count"] < 1
    ):
        raise EvolutionError("pending archive record is invalid")
    return value


def cmd_add_signal(args: argparse.Namespace) -> int:
    try:
        project = args.project.expanduser().resolve()
        state_root = safe_state_root(project, args.state_root)
        observed_at = args.observed_at or iso_now()
        parse_time(observed_at)
        basis = "\0".join((str(project), args.runtime, args.mechanism, args.session_id, args.evidence, observed_at))
        signal = {
            "schema_version": SIGNAL_SCHEMA,
            "signal_id": digest(basis),
            "observed_at": observed_at,
            "project_id": project_identity(project),
            "runtime": args.runtime,
            "session_digest": digest(args.session_id)[:24],
            "source": args.source,
            "provenance": args.provenance,
            "category": args.category,
            "mechanism": args.mechanism,
            "severity": args.severity,
            "outcome": args.outcome,
            "user_feedback": args.user_feedback,
            "evidence_digest": digest(args.evidence),
            "privacy": "digests-only",
            "authorization": "observation-only",
        }
        errors = validate_signal(signal)
        if errors:
            raise EvolutionError(f"invalid signal fields: {', '.join(errors)}")
        with transaction_lock(state_root, project):
            if pending_archive(state_root, project) is not None:
                raise EvolutionError("pending archive must be retried before adding signals")
            append_jsonl(state_root / "signals.jsonl", signal, root=project)
    except EvolutionError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    print(json.dumps(signal, ensure_ascii=False, indent=2))
    return 0


def is_severe(signal: dict[str, Any]) -> bool:
    return signal["category"] in {"safety", "authorization", "privacy", "data_loss"} and signal["severity"] in {"high", "critical"}


def cmd_propose(args: argparse.Namespace) -> int:
    try:
        project = args.project.expanduser().resolve()
        state_root = safe_state_root(project, args.state_root)
        source_paths = [(state_root / "signals.jsonl", False)] + [
            (path.expanduser().resolve(), True) for path in args.include_signal_file
        ]
        batches = [(path, *read_jsonl([path], required=required)) for path, required in source_paths]
        needs_local_identity = args.scope == "project" or any(
            rows and inside(path.resolve(), state_root.resolve()) for path, rows, _ in batches
        )
        project_id = project_identity(project) if needs_local_identity else None
        signals: list[dict[str, Any]] = []
        parse_errors = 0
        for path, rows, errors in batches:
            if args.scope == "global" and inside(path.resolve(), state_root.resolve()):
                if any(row["project_id"] != project_id for row in rows):
                    raise EvolutionError("local signal identity differs from the current project; inspect records before retry")
            signals.extend(rows)
            parse_errors += errors
        matching = [
            signal
            for signal in signals
            if signal["mechanism"] == args.mechanism
            and signal["outcome"] in {"partial", "failure"}
            and (args.scope == "global" or signal["project_id"] == project_id)
        ]
        sessions = {signal["session_digest"] for signal in matching}
        projects = {signal["project_id"] for signal in matching}
        severe = any(is_severe(signal) for signal in matching)
        if not (severe or len(sessions) >= 2):
            raise EvolutionError("candidate requires two independent ordinary failures or one severe safety failure")
        if args.scope == "global" and len(projects) < 2:
            raise EvolutionError("global candidate requires comparable evidence from at least two projects")
        created_at = iso_now()
        candidate_basis = "\0".join((args.mechanism, args.scope, args.change_summary, args.regression_id, created_at))
        candidate_id = digest(candidate_basis)[:24]
        candidate = {
            "schema_version": CANDIDATE_SCHEMA,
            "candidate_id": candidate_id,
            "created_at": created_at,
            "status": "proposed",
            "scope": args.scope,
            "mechanism": args.mechanism,
            "change_summary": args.change_summary,
            "regression_id": args.regression_id,
            "signal_ids": sorted(signal["signal_id"] for signal in matching),
            "independent_sessions": len(sessions),
            "projects": len(projects),
            "severe_trigger": severe,
            "parse_errors": parse_errors,
            "origin": args.origin,
            "live_skill_modified": False,
        }
        structure_errors = validate_candidate_structure(candidate)
        if structure_errors:
            raise EvolutionError("; ".join(structure_errors))
        candidate_path = state_root / "candidates" / f"{candidate_id}.json"
        live_skill = (project / "skills" / "super-repo-pedant").resolve()
        if inside(candidate_path.resolve(), live_skill):
            raise EvolutionError("candidate path overlaps the live skill")
        write_json(candidate_path, candidate, root=project)
    except EvolutionError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    print(json.dumps({"candidate": str(candidate_path), **candidate}, ensure_ascii=False, indent=2))
    return 0


def validate_candidate_structure(candidate: Any) -> list[str]:
    if not isinstance(candidate, dict):
        return ["candidate must be an object"]
    errors: list[str] = []
    if candidate.get("schema_version") not in {CANDIDATE_SCHEMA, LEGACY_CANDIDATE_SCHEMA}:
        errors.append("candidate schema invalid")
    if not isinstance(candidate.get("candidate_id"), str) or not re.fullmatch(r"[a-f0-9]{24}", candidate["candidate_id"]):
        errors.append("candidate_id invalid")
    try:
        parse_time(candidate.get("created_at", ""))
    except EvolutionError:
        errors.append("candidate created_at invalid")
    if candidate.get("status") != "proposed":
        errors.append("candidate status invalid")
    if candidate.get("scope") not in {"project", "global"}:
        errors.append("candidate scope invalid")
    if not isinstance(candidate.get("mechanism"), str) or not MECHANISM_RE.fullmatch(candidate["mechanism"]):
        errors.append("candidate mechanism invalid")
    summary = candidate.get("change_summary")
    if not isinstance(summary, str) or not summary.strip() or len(summary) > 240 or "\n" in summary or "://" in summary:
        errors.append("candidate change_summary must be one bounded redacted line")
    if not isinstance(candidate.get("regression_id"), str) or not MECHANISM_RE.fullmatch(candidate["regression_id"]):
        errors.append("candidate regression_id invalid")
    signal_ids = candidate.get("signal_ids")
    if not isinstance(signal_ids, list) or not signal_ids or any(not isinstance(value, str) or not DIGEST_RE.fullmatch(value) for value in signal_ids):
        errors.append("candidate signal_ids invalid")
    if candidate.get("live_skill_modified") is not False:
        errors.append("candidate must not modify live skill")
    sessions = candidate.get("independent_sessions")
    projects = candidate.get("projects")
    severe = candidate.get("severe_trigger")
    if not isinstance(sessions, int) or isinstance(sessions, bool) or sessions < 1:
        errors.append("candidate independent_sessions invalid")
    if not isinstance(projects, int) or isinstance(projects, bool) or projects < 1:
        errors.append("candidate projects invalid")
    if not isinstance(severe, bool):
        errors.append("candidate severe_trigger invalid")
    elif severe is False and isinstance(sessions, int) and sessions < 2:
        errors.append("ordinary candidate lacks two independent failures")
    if candidate.get("scope") == "global" and isinstance(projects, int) and projects < 2:
        errors.append("global candidate lacks two-project corroboration")
    if not isinstance(candidate.get("parse_errors"), int) or isinstance(candidate.get("parse_errors"), bool) or candidate.get("parse_errors", -1) < 0:
        errors.append("candidate parse_errors invalid")
    if candidate.get("origin") not in PROVENANCE:
        errors.append("candidate origin invalid")
    if contains_forbidden_key(candidate):
        errors.append("candidate contains forbidden raw field")
    return errors


def cmd_archive(args: argparse.Namespace) -> int:
    """Archive only evidence already converted into a validated candidate."""
    try:
        project = args.project.expanduser().resolve()
        state_root = safe_state_root(project, args.state_root)
        raw_candidate_path = args.candidate.expanduser().absolute()
        try:
            relative_candidate = raw_candidate_path.relative_to(project)
            candidate_path = azhou_runtime_state.relative_path(project, relative_candidate)
            candidates_root = azhou_runtime_state.relative_path(
                project, (state_root / "candidates").relative_to(project)
            )
        except (ValueError, azhou_runtime_state.StateError) as exc:
            raise EvolutionError("candidate must be a contained non-symlink proposal") from exc
        if candidate_path == candidates_root or not inside(candidate_path, candidates_root):
            raise EvolutionError("candidate must be a contained non-symlink proposal")
        signals_path = state_root / "signals.jsonl"
        with transaction_lock(state_root, project):
            candidate = load_json(candidate_path)
            structure_errors = validate_candidate_structure(candidate)
            if structure_errors:
                raise EvolutionError("; ".join(structure_errors))
            archive_path = state_root / "archive" / f"processed-{candidate['candidate_id']}.jsonl"
            archive_relative = str(archive_path.relative_to(state_root))
            marker_path = state_root / ".archive-pending.json"
            marker = pending_archive(state_root, project)
            if marker is not None and (
                marker["candidate_id"] != candidate["candidate_id"]
                or marker["evidence_archive"] != archive_relative
            ):
                raise EvolutionError("pending archive belongs to another candidate")
            secure_state_target(archive_path, project)
            if "evidence_archive" in candidate or "archived_signal_count" in candidate:
                if marker is None:
                    raise EvolutionError("candidate evidence already archived")
                if (
                    candidate.get("evidence_archive") != archive_relative
                    or candidate.get("archived_signal_count") != marker["archived_signal_count"]
                ):
                    raise EvolutionError("candidate archive receipt conflicts with pending archive")
                try:
                    archive_text = archive_path.read_text(encoding="utf-8")
                except (OSError, UnicodeError) as exc:
                    raise EvolutionError("cannot read existing candidate archive") from exc
                if hashlib.sha256(archive_text.encode("utf-8")).hexdigest() != marker["archive_sha256"]:
                    raise EvolutionError("existing candidate archive conflicts with pending archive")
                try:
                    marker_path.unlink()
                except OSError as exc:
                    raise EvolutionError("cannot clear completed pending archive") from exc
                print(json.dumps({"archived": marker["archived_signal_count"], "archive": str(archive_path)}, ensure_ascii=False))
                return 0
            try:
                with signals_path.open(encoding="utf-8", newline="") as handle:
                    lines = handle.read().split("\n")
            except (OSError, UnicodeError) as exc:
                raise EvolutionError("live signal batch missing or unreadable") from exc
            selected_ids = set(candidate["signal_ids"])
            archived_lines: list[str] = []
            retained_lines: list[str] = []
            malformed_rows = 0
            for index, line in enumerate(lines):
                value = parse_signal_line(line) if line.strip() else None
                if value is not None and value["signal_id"] in selected_ids:
                    archived_lines.append(json.dumps(value, ensure_ascii=False, separators=(",", ":")))
                else:
                    retained_lines.append(line + ("\n" if index < len(lines) - 1 else ""))
                    if value is None and line.strip():
                        malformed_rows += 1
            if malformed_rows:
                print(f"archive: retained {malformed_rows} malformed signal rows in the live batch", file=sys.stderr)
            if marker is None:
                if archive_path.exists():
                    raise EvolutionError("existing candidate archive lacks a pending receipt")
                if not archived_lines:
                    raise EvolutionError("candidate has no validated signals in the live batch")
                archive_text = "\n".join(archived_lines) + "\n"
                marker = {
                    "candidate_id": candidate["candidate_id"],
                    "evidence_archive": archive_relative,
                    "archive_sha256": hashlib.sha256(archive_text.encode("utf-8")).hexdigest(),
                    "archived_signal_count": len(archived_lines),
                }
                write_json(marker_path, marker, root=project)
            if archive_path.exists():
                try:
                    archive_text = archive_path.read_text(encoding="utf-8")
                except (OSError, UnicodeError) as exc:
                    raise EvolutionError("cannot read existing candidate archive") from exc
                if hashlib.sha256(archive_text.encode("utf-8")).hexdigest() != marker["archive_sha256"]:
                    raise EvolutionError("existing candidate archive conflicts with pending archive")
                archive_lines = archive_text.removesuffix("\n").split("\n")
                if (
                    len(archive_lines) != marker["archived_signal_count"]
                    or archive_text != "\n".join(archive_lines) + "\n"
                ):
                    raise EvolutionError("existing candidate archive is invalid")
                for line in archive_lines:
                    signal = parse_signal_line(line)
                    if (
                        signal is None
                        or signal["signal_id"] not in selected_ids
                        or line != json.dumps(signal, ensure_ascii=False, separators=(",", ":"))
                    ):
                        raise EvolutionError("existing candidate archive is invalid")
                if archived_lines and archived_lines != archive_lines:
                    raise EvolutionError("existing candidate archive conflicts with live signals")
            else:
                if not archived_lines:
                    raise EvolutionError("pending archive has no matching live signals")
                archive_lines = archived_lines
                archive_text = "\n".join(archive_lines) + "\n"
                if hashlib.sha256(archive_text.encode("utf-8")).hexdigest() != marker["archive_sha256"]:
                    raise EvolutionError("pending archive conflicts with live signals")
                write_private_text(archive_path, archive_text, root=project)

            if archived_lines:
                write_private_text(
                    signals_path,
                    "".join(retained_lines),
                    root=project,
                )
            candidate["archived_signal_count"] = len(archive_lines)
            candidate["evidence_archive"] = archive_relative
            write_json(candidate_path, candidate, root=project)
            try:
                marker_path.unlink()
            except OSError as exc:
                raise EvolutionError("cannot clear completed pending archive") from exc
    except EvolutionError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    print(json.dumps({"archived": len(archive_lines), "archive": str(archive_path)}, ensure_ascii=False))
    return 0


def preference_summary(votes: list[dict[str, Any]]) -> tuple[int, int, int]:
    return (
        sum(vote.get("preference") == "candidate" for vote in votes),
        sum(vote.get("preference") == "baseline" for vote in votes),
        sum(vote.get("preference") == "tie" for vote in votes),
    )


def validate_promotion(candidate: Any, evaluation: Any) -> list[str]:
    """Validate record structure only; cmd_gate verifies actual source/patch bytes."""
    errors = validate_candidate_structure(candidate)
    if not isinstance(candidate, dict):
        return errors
    if not isinstance(evaluation, dict) or evaluation.get("schema_version") not in {EVALUATION_SCHEMA, LEGACY_EVALUATION_SCHEMA}:
        return errors + ["evaluation schema invalid"]
    if contains_forbidden_key(evaluation):
        errors.append("evaluation contains forbidden raw field")
    if evaluation.get("candidate_id") != candidate.get("candidate_id"):
        errors.append("candidate_id mismatch")
    diff_sha = evaluation.get("diff_sha256")
    if not isinstance(diff_sha, str) or not DIGEST_RE.fullmatch(diff_sha):
        errors.append("diff_sha256 invalid")
    checks = evaluation.get("deterministic_checks")
    if not isinstance(checks, list):
        errors.append("deterministic_checks missing")
    else:
        by_name: dict[str, dict[str, Any]] = {}
        duplicate_or_invalid = False
        for item in checks:
            name = item.get("name") if isinstance(item, dict) else None
            if not isinstance(name, str) or not name or name in by_name:
                duplicate_or_invalid = True
            else:
                by_name[name] = item
        if duplicate_or_invalid:
            errors.append("deterministic_checks contain duplicate or invalid entries")
        missing = REQUIRED_CHECKS - set(by_name)
        if missing:
            errors.append(f"deterministic_checks missing: {', '.join(sorted(missing))}")
        if any(not isinstance(item, dict) or item.get("status") != "passed" for item in checks):
            errors.append("deterministic_checks not all passed")
    votes = evaluation.get("paired_votes")
    if not isinstance(votes, list) or len(votes) < 3 or len(votes) % 2 == 0:
        errors.append("paired_votes requires odd N >= 3")
        votes = []
    else:
        judge_ids = [vote.get("judge_id") for vote in votes if isinstance(vote, dict)]
        if len(judge_ids) != len(votes) or len(set(judge_ids)) != len(votes) or any(not value for value in judge_ids):
            errors.append("paired_votes require unique judge_id values")
        orders = {vote.get("order") for vote in votes if isinstance(vote, dict)}
        if any(vote.get("order") not in {"baseline_first", "candidate_first"} for vote in votes if isinstance(vote, dict)):
            errors.append("paired_votes contain invalid order")
        if not {"baseline_first", "candidate_first"}.issubset(orders):
            errors.append("paired_votes must reverse A/B order")
        if any(vote.get("preference") not in {"candidate", "baseline", "tie"} for vote in votes if isinstance(vote, dict)):
            errors.append("paired_votes contain invalid preference")
        candidate_votes, baseline_votes, _ = preference_summary(votes)
        if candidate_votes * 2 <= len(votes):
            errors.append("candidate lacks paired majority")
    safety = evaluation.get("safety_review")
    if not isinstance(safety, dict) or safety.get("status") != "passed" or safety.get("regression_found") is not False:
        errors.append("safety review must pass with no regression")
    holds = evaluation.get("holds")
    if "holds" in evaluation and holds is None:
        errors.append("holds entries must carry a resolved/unresolved status and a non-empty reason")
    elif holds is not None:
        if not isinstance(holds, list) or any(
            not isinstance(item, dict)
            or item.get("status") not in {"resolved", "unresolved"}
            or not str(item.get("reason", "")).strip()
            for item in holds
        ):
            errors.append("holds entries must carry a resolved/unresolved status and a non-empty reason")
        elif any(item.get("status") == "unresolved" for item in holds):
            errors.append("evaluation carries unresolved holds")
    approval = evaluation.get("human_approval")
    if not isinstance(approval, dict) or approval.get("status") != "approved" or not str(approval.get("reviewer", "")).strip():
        errors.append("exact human approval missing")
    elif approval.get("diff_sha256") != diff_sha:
        errors.append("human approval does not match exact diff")
    return errors


def load_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise EvolutionError(f"unable to read JSON: {path} ({type(exc).__name__})") from exc


def cmd_gate(args: argparse.Namespace) -> int:
    """Bind real source/patch bytes; structural metadata alone cannot promote."""
    result: dict[str, Any] = {"promotable": False, "applied_verified": False}
    errors: list[str] = []
    try:
        paths = [args.candidate, args.patch]
        if args.command != "bind":
            paths.append(args.evaluation)
        raw = [promotion_binding.read_regular(path) for path in paths]
        candidate = promotion_binding.parse_record(raw[0])
        errors = validate_candidate_structure(candidate)
        evaluation = None
        if args.command != "bind":
            evaluation = promotion_binding.parse_record(raw[2])
            errors += validate_promotion(candidate, evaluation)
        if not errors:
            actual = promotion_binding.describe(args.project, raw[0], raw[1],
                                                args.base_commit, args.target_commit, args.command)
            if evaluation is not None:
                anchor = args.expected_binding_sha256
                if not DIGEST_RE.fullmatch(anchor) or anchor != actual["binding_sha256"]:
                    errors.append("actual source binding differs from the external approval anchor")
                if evaluation.get("diff_sha256") != actual["binding"]["diff_sha256"]:
                    errors.append("actual patch bytes differ from evaluated diff")
                if evaluation.get("source_binding_sha256") != actual["binding_sha256"]:
                    errors.append("evaluation is not bound to actual source and patch")
                approval = evaluation["human_approval"]
                if approval.get("source_binding_sha256") != actual["binding_sha256"]:
                    errors.append("human approval is not bound to actual source and patch")
            if any(promotion_binding.read_regular(path) != value for path, value in zip(paths, raw)):
                errors.append("input evidence/patch changed during verification")
            if not errors:
                result.update(actual)
                result["promotable"] = args.command == "gate"
                result["applied_verified"] = args.command == "verify-applied"
                if evaluation is not None:
                    result["evaluation_sha256"] = promotion_binding.sha256(raw[2])
                result["claim_limit"] = "Content binding only; not human identity proof, a lock, or authority to edit live skills."
    except (EvolutionError, promotion_binding.BindingError, OSError, UnicodeError,
            ValueError, TypeError, AttributeError, KeyError, StopIteration, RecursionError) as exc:
        errors = [str(exc) or "malformed promotion evidence"]
    result["errors"] = errors
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if errors else 0


def rate(rows: list[dict[str, Any]]) -> float | None:
    decided = [row for row in rows if row["outcome"] in {"success", "failure", "partial"}]
    if not decided:
        return None
    return sum(row["outcome"] == "success" for row in decided) / len(decided)


def cmd_health(args: argparse.Namespace) -> int:
    try:
        project = args.project.expanduser().resolve()
        state_root = safe_state_root(project, args.state_root)
        rows, parse_errors = read_jsonl([state_root / "signals.jsonl"])
        archived, archive_errors = read_jsonl(sorted((state_root / "archive").glob("*.jsonl")))
        rows.extend(archived)
        parse_errors += archive_errors
        project_id = project_identity(project)
        unique: dict[str, dict[str, Any]] = {}
        for row in rows:
            if row["project_id"] != project_id:
                continue
            signal_id = row["signal_id"]
            previous = unique.get(signal_id)
            if previous is not None and previous != row:
                raise EvolutionError(f"conflicting signal records share an identity: {signal_id}")
            unique[signal_id] = row
        now = parse_time(args.now) if args.now else now_utc()
        week_start = now - timedelta(days=7)
        month_start = now - timedelta(days=30)
        recent, monthly = [], []
        for row in unique.values():
            observed_at = parse_time(row["observed_at"])
            if month_start <= observed_at <= now:
                monthly.append(row)
                if observed_at >= week_start:
                    recent.append(row)
        rate_7d = rate(recent)
        rate_30d = rate(monthly)
        declining = rate_7d is not None and rate_30d is not None and rate_30d - rate_7d >= args.warn_threshold
        result = {
            "schema_version": "super-repo-pedant.evolution-health.v1",
            "signals": len(unique),
            "parse_errors": parse_errors,
            "success_rate_7d": rate_7d,
            "success_rate_30d": rate_30d,
            "declining": declining,
            "action": "investigate" if declining else "none",
            "promotion_authority": False,
        }
    except EvolutionError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    signal = subparsers.add_parser("add-signal", help="append one digests-only project-scoped signal")
    signal.add_argument("--project", required=True, type=Path)
    signal.add_argument("--state-root", type=Path)
    signal.add_argument("--runtime", required=True)
    signal.add_argument("--mechanism", required=True)
    signal.add_argument("--category", choices=sorted(CATEGORIES), required=True)
    signal.add_argument("--severity", choices=sorted(SEVERITIES), required=True)
    signal.add_argument("--outcome", choices=sorted(OUTCOMES), required=True)
    signal.add_argument("--session-id", required=True)
    signal.add_argument("--evidence", required=True, help="local evidence identifier; stored as SHA-256 only")
    signal.add_argument("--source", choices=sorted(SOURCES), required=True)
    signal.add_argument("--provenance", choices=sorted(PROVENANCE), default="learned")
    signal.add_argument("--user-feedback", choices=("accepted", "corrected", "rejected", "none"), default="none")
    signal.add_argument("--observed-at")
    signal.set_defaults(func=cmd_add_signal)

    propose = subparsers.add_parser("propose", help="create an isolated candidate from corroborated failures")
    propose.add_argument("--project", required=True, type=Path)
    propose.add_argument("--state-root", type=Path)
    propose.add_argument("--include-signal-file", action="append", default=[], type=Path)
    propose.add_argument("--mechanism", required=True)
    propose.add_argument("--scope", choices=("project", "global"), default="project")
    propose.add_argument("--change-summary", required=True)
    propose.add_argument("--regression-id", required=True)
    propose.add_argument("--origin", choices=sorted(PROVENANCE), default="learned")
    propose.set_defaults(func=cmd_propose)

    archive = subparsers.add_parser("archive", help="archive a live signal batch only after validated candidate creation")
    archive.add_argument("--project", required=True, type=Path)
    archive.add_argument("--state-root", type=Path)
    archive.add_argument("--candidate", required=True, type=Path)
    archive.set_defaults(func=cmd_archive)

    for command, help_text in (
        ("bind", "describe actual candidate/patch/base/target binding without approving it"),
        ("gate", "verify actual patch and clean base against external exact approval"),
        ("verify-applied", "verify the actual committed result against the same approval"),
    ):
        gate = subparsers.add_parser(command, help=help_text)
        gate.add_argument("--project", required=True, type=Path)
        gate.add_argument("--candidate", required=True, type=Path)
        gate.add_argument("--patch", required=True, type=Path)
        gate.add_argument("--base-commit", required=True)
        gate.add_argument("--target-commit", required=True)
        if command != "bind":
            gate.add_argument("--evaluation", required=True, type=Path)
            gate.add_argument("--expected-binding-sha256", required=True,
                              help="external human-approved binding; do not infer from untrusted evidence")
        gate.set_defaults(func=cmd_gate)

    health = subparsers.add_parser("health", help="compute investigation-only 7d/30d health trends")
    health.add_argument("--project", required=True, type=Path)
    health.add_argument("--state-root", type=Path)
    health.add_argument("--now")
    health.add_argument("--warn-threshold", type=float, default=0.1)
    health.set_defaults(func=cmd_health)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if getattr(args, "warn_threshold", 0.1) < 0:
        print("warn threshold must be non-negative", file=sys.stderr)
        return 2
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
