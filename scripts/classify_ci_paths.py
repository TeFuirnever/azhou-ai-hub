"""Identify documentation-only changes for the Windows CI fast lane."""
import sys


ROOT_DOCS = {
    b"README.md", b"README.zh-CN.md", b"CHANGELOG.md", b"CODE_OF_CONDUCT.md",
    b"CONTRIBUTING.md", b"GLOSSARY.md", b"GOVERNANCE.md", b"SECURITY.md",
    b"SUPPORT.md", b"TRADEMARKS.md",
}
AGENT_ENTRYPOINTS = {b"AGENTS.md", b"CLAUDE.md", b"SKILL.md"}


def is_documentation(path: bytes) -> bool:
    if path in ROOT_DOCS:
        return True
    parts = path.split(b"/")
    return (
        len(parts) > 1
        and parts[0] in {b"docs", b"evidence"}
        and not any(part in {b"", b".", b".."} for part in parts)
        and parts[-1].endswith(b".md")
        and parts[-1] not in AGENT_ENTRYPOINTS
    )


if __name__ == "__main__":
    changed = sys.stdin.buffer.read()
    docs_only = changed.endswith(b"\0") and all(
        is_documentation(path) for path in changed[:-1].split(b"\0")
    )
    print("true" if docs_only else "false")
