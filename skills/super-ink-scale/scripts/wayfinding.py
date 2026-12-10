"""Navigate explicitly scoped documents in a pinned Git snapshot."""

import argparse
import json
import os
from pathlib import Path, PurePosixPath
import subprocess
import sys

from inventory import tree_blobs

MAX_BLOB_BYTES = 64 * 1024
DOCUMENT_SUFFIXES = frozenset({".md", ".mdx", ".mdc", ".rst"})


def document_name(name):
    path = PurePosixPath(name)
    return path.suffix.lower() in DOCUMENT_SUFFIXES or path.name.casefold() == ".cursorrules"


def git(repo, *args):
    env = {key: val for key, val in os.environ.items() if not key.upper().startswith("GIT_")}
    env.update(GIT_NO_REPLACE_OBJECTS="1", GIT_NO_LAZY_FETCH="1")
    return subprocess.run(
        ["git", "-c", "protocol.allow=never", "-C", str(repo), *args], check=True, capture_output=True, env=env,
    ).stdout


def path(value, *, directory=False):
    if directory and value == "":
        return value
    if not isinstance(value, str) or not value or any(ord(c) < 32 or c in "\\:" for c in value):
        raise ValueError("expected a repository-root-relative POSIX path")
    if directory and value.endswith("/"):
        value = value[:-1]
    if any(part in ("", ".", "..") for part in value.split("/")):
        raise ValueError("expected a repository-root-relative POSIX path")
    return value + "/" if directory else value


def paths(items, *, limit=None):
    if not isinstance(items, list) or (limit is not None and len(items) > limit):
        raise ValueError("invalid path list")
    return list(dict.fromkeys(path(item) for item in items))


class Wayfinding:
    def __init__(self, repo, ref, allow, require):
        self.repo = repo
        self.revision = git(repo, "rev-parse", "--verify", "--end-of-options", ref + "^{commit}").decode().strip()
        rows = tree_blobs(git(repo, "ls-tree", "--full-tree", "-rlz", self.revision))
        candidates = {
            row["path"]: row for row in rows
            if row["git_mode"] in ("100644", "100755") and row["bytes"] <= MAX_BLOB_BYTES
            and document_name(row["path"])
        }
        ordered = paths(allow)
        self.required = set(paths(require))
        if not self.required or not self.required <= set(ordered):
            raise ValueError("required paths must be a nonempty subset of the allowlist")
        if not set(ordered) <= candidates.keys():
            raise ValueError("allowlist includes a missing, non-document, symlink or oversized path")
        self.scope = {name: candidates[name] for name in ordered}
        self.opened = set()

    def exchange(self, request):
        if not isinstance(request, dict):
            raise ValueError("expected a request object")
        action = request.get("action")
        if action == "list":
            prefix = path(request.get("prefix", ""), directory=True)
            entries = set()
            for name in self.scope:
                if name.startswith(prefix):
                    part, separator, _ = name[len(prefix):].partition("/")
                    entries.add(prefix + part + separator)
            return {"status": "ok", "entries": sorted(entries)}
        if action == "read":
            files, unreadable = {}, []
            for name in paths(request.get("paths"), limit=8):
                row = self.scope.get(name)
                if row is None:
                    unreadable.append(name)
                    continue
                try:
                    blob = git(self.repo, "cat-file", "blob", row["blob"])
                    content = blob.decode("utf-8")
                except (UnicodeDecodeError, subprocess.CalledProcessError):
                    unreadable.append(name)
                    continue
                if len(blob) != row["bytes"] or "\0" in content:
                    unreadable.append(name)
                    continue
                files[name] = {"blob": row["blob"], "text": content}
            self.opened.update(files)
            return {"status": "ok", "files": files, "unreadable": unreadable}
        if action == "finish":
            cited = set(paths(request.get("sources")))
            unopened = sorted((self.required | cited) - self.opened)
            uncited = sorted(self.required - cited)
            if unopened or uncited:
                return {"status": "blocked", "unopened": unopened, "uncited": uncited}
            return {"status": "ready", "revision": self.revision, "sources": sorted(cited)}
        raise ValueError("expected list, read, or finish")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--revision", default="HEAD")
    parser.add_argument("--allow", required=True, action="append")
    parser.add_argument("--require", required=True, action="append")
    args = parser.parse_args()
    try:
        gateway = Wayfinding(args.repo, args.revision, args.allow, args.require)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))
    sys.stdin.reconfigure(encoding="utf-8")
    for line in sys.stdin:
        try:
            result = gateway.exchange(json.loads(line))
        except ValueError as exc:
            result = {"status": "error", "error": str(exc)}
        print(json.dumps(result), flush=True)
        if result["status"] == "ready":
            return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
