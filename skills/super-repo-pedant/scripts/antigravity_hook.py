#!/usr/bin/env python3
"""Render and handle an opt-in Antigravity closeout reminder."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import stat
import sys

import closeout_hook

SESSION_ID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", re.I)
STATE_PATH = ".azhou/super-repo-pedant/closeout-state.json"


def claim_reminder(workspace: Path, session: str) -> bool:
    """Claim one reminder per workspace and conversation without following links."""
    if not all(hasattr(os, name) for name in ("O_DIRECTORY", "O_NOFOLLOW", "geteuid")):
        return False
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    descriptors: list[int] = []
    try:
        current = os.open(workspace, flags)
        descriptors.append(current)
        for name in (".azhou", "super-repo-pedant", "hooks", "antigravity"):
            if name in {"hooks", "antigravity"}:
                try:
                    os.mkdir(name, 0o700, dir_fd=current)
                except FileExistsError:
                    pass
            current = os.open(name, flags, dir_fd=current)
            descriptors.append(current)
            ancestor = os.fstat(current)
            if ancestor.st_uid != os.geteuid() or ancestor.st_mode & 0o022:
                return False
        directory = os.fstat(current)
        if not stat.S_ISDIR(directory.st_mode) or directory.st_uid != os.geteuid() or directory.st_mode & 0o077:
            return False
        key = hashlib.sha256(f"{workspace}\0{session.lower()}".encode("utf-8")).hexdigest()
        marker = os.open(key, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=current)
        os.close(marker)
        return True
    except (OSError, NotImplementedError, TypeError):
        return False
    finally:
        for descriptor in reversed(descriptors):
            try:
                os.close(descriptor)
            except OSError:
                pass


def reminder(payload: dict[str, object]) -> dict[str, object]:
    """Return a fixed reminder only for an explicitly matching session and workspace."""
    if os.environ.get("REPO_PEDANT_DISABLED") == "1":
        return {}
    invocation = payload.get("invocationNum")
    if payload.get("hookEventName") != "PreInvocation" or type(invocation) is not int or invocation != 0:
        return {}
    session = payload.get("conversationId")
    paths = payload.get("workspacePaths")
    cwd = payload.get("cwd")
    if not isinstance(session, str) or not SESSION_ID.fullmatch(session):
        return {}
    if not isinstance(paths, list) or len(paths) != 1 or not isinstance(paths[0], str):
        return {}
    if not isinstance(cwd, str) or not Path(cwd).is_absolute() or not Path(paths[0]).is_absolute():
        return {}
    try:
        workspace = Path(paths[0]).resolve(strict=True)
        if not workspace.is_dir() or Path(cwd).resolve(strict=True) != workspace:
            return {}
        state, errors = closeout_hook.load_closeout_state(workspace, STATE_PATH)
    except (OSError, ValueError, RuntimeError):
        return {}
    if errors or state is None or state.get("status") in {"complete", "held"}:
        return {}
    state_session = state.get("session_id")
    if not isinstance(state_session, str) or state_session.lower() != session.lower():
        return {}
    if not claim_reminder(workspace, session):
        return {}
    return {"injectSteps": [{"systemMessage": {"systemMessage": closeout_hook.REMINDER}}]}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("event", "render-hooks"))
    args = parser.parse_args()
    if args.action == "render-hooks":
        command = f"{shlex.quote(sys.executable)} {shlex.quote(str(Path(__file__).resolve()))} event"
        fragment = {"azhou-closeout": {"enabled": False, "PreInvocation": [
            {"type": "command", "command": command, "timeout": 10}
        ]}}
        print(json.dumps(fragment, ensure_ascii=False, indent=2))
        return 0
    payload, truncated = closeout_hook.load_input(65536)
    print(json.dumps({} if truncated else reminder(payload), ensure_ascii=False, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
