"""List tracked candidate text metadata without reading file contents."""

import argparse
import json
from pathlib import Path, PurePosixPath
import subprocess


def role(name):
    path = PurePosixPath(name)
    parts = tuple(part.casefold() for part in path.parts)
    leaf = parts[-1]
    if leaf in ("agents.md", "claude.md", "gemini.md", ".cursorrules"):
        return "instruction-entry"
    if leaf == "skill.md":
        return "skill-entry"
    if (".cursor" in parts and "rules" in parts and path.suffix.lower() in (".md", ".mdc")) or (
        ".github" in parts and (leaf == "copilot-instructions.md" or leaf.endswith(".instructions.md"))
    ) or (path.suffix.lower() in (".md", ".mdc") and any(
        part in (".claude", ".codex", ".zcode", ".windsurf") for part in parts[:-1]
    )):
        return "host-rule-candidate"
    if path.suffix.lower() in (".md", ".mdx", ".mdc", ".rst") and (
        any(part in ("skills", "docs", "spec", "specs", "architecture", "adr", "adrs")
            for part in parts[:-1])
        or leaf.startswith(("spec", "architecture", "adr-", "design", "rfc"))
    ):
        return "review-candidate"
    return None


def tree_blobs(tree):
    for record in tree.split(b"\0"):
        if not record:
            continue
        header, name = record.split(b"\t", 1)
        mode, kind, object_id, size = header.decode("ascii").split()
        if kind == "blob":
            yield {
                "path": name.decode("utf-8", "surrogateescape"), "bytes": int(size),
                "git_mode": mode, "blob": object_id,
            }


def inventory(tree):
    result = []
    for row in tree_blobs(tree):
        purpose = role(row["path"])
        if purpose:
            result.append({**row, "role": "hold-symlink" if row["git_mode"] == "120000" else purpose})
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--revision", default="HEAD")
    args = parser.parse_args()

    def git(*options):
        return subprocess.run(
            ["git", "-C", str(args.repo), *options], check=True, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        ).stdout

    try:
        revision = git("rev-parse", "--verify", "--end-of-options", args.revision + "^{commit}").decode().strip()
        rows = inventory(git("ls-tree", "-rlz", revision))
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))
    print(json.dumps({"revision": revision, "candidates": rows}, indent=2))


if __name__ == "__main__":
    main()
