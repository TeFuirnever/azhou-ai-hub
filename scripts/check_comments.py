"""Inventory and ratchet comment tokens in Hub-maintained source."""

from __future__ import annotations

import argparse
from bisect import bisect_right
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from functools import lru_cache
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import tokenize

if __package__:
    from .check_repository import ROOT, VENDORED_SKILL_PACKAGES, VENDORED_SKILL_SUBTREES, public_files
else:
    from check_repository import ROOT, VENDORED_SKILL_PACKAGES, VENDORED_SKILL_SUBTREES, public_files

BASELINE = "scripts/comment-baseline.json"
LEXERS = {
    ".py": "python", ".pyi": "python", ".js": "javascript", ".mjs": "javascript",
    ".cjs": "javascript", ".jsx": "jsx", ".ts": "typescript", ".mts": "typescript",
    ".cts": "typescript", ".tsx": "tsx", ".sh": "bash", ".bash": "bash", ".zsh": "bash",
    ".ps1": "powershell", ".swift": "swift", ".css": "css", ".html": "html",
    ".njk": "html+jinja", ".yaml": "yaml", ".yml": "yaml", ".toml": "toml",
    ".plist": "xml", ".xml": "xml", ".svg": "xml", ".ini": "ini",
    ".rs": "rust", ".go": "go", ".java": "java", ".awk": "awk",
}
PROTECTED = ("packages/pstack-agent-harness/", "packages/cursor-toolkit/upstream/",
             *VENDORED_SKILL_PACKAGES, *VENDORED_SKILL_SUBTREES)
SHELL_BLOCK = re.compile(r"^(?P<indent> +)(?:- )?run: *[|>][1-9]?[+-]? *(?:#.*)?$", re.MULTILINE)
DIGEST = re.compile(r"[0-9a-f]{64}")


@dataclass(frozen=True)
class Comment:
    path: str
    line: int
    column: int
    end_line: int
    text: str

    @property
    def fingerprint(self) -> str:
        return sha256(self.text.encode("utf-8")).hexdigest()


def language(relative: str) -> str | None:
    path = PurePosixPath(relative)
    if any(relative == entry or (entry.endswith("/") and relative.startswith(entry)) for entry in PROTECTED):
        return None
    if "vendor" in path.parts or (path.parts[0] == "benchmarks" and "fixtures" in path.parts):
        return None
    if path.name == ".editorconfig":
        return "ini"
    return LEXERS.get(path.suffix.lower())


@lru_cache(maxsize=None)
def lexer(alias: str):
    from pygments.lexers import get_lexer_by_name

    return get_lexer_by_name(alias)


def lex_comment_spans(source: str, alias: str) -> list[tuple[int, str]]:
    from pygments.token import Comment as TokenComment

    spans: list[tuple[int, str]] = []
    for offset, token, text in lexer(alias).get_tokens_unprocessed(source):
        if token not in TokenComment or token in TokenComment.Preproc:
            continue
        if spans and spans[-1][0] + len(spans[-1][1]) == offset and not spans[-1][1].endswith("\n"):
            start, prior = spans[-1]
            spans[-1] = start, prior + text
        else:
            spans.append((offset, text))
    return spans


def workflow_comments(source: str) -> list[tuple[int, str]]:
    spans: list[tuple[int, str]] = []
    yaml_strings = {
        offset
        for offset, token, _ in lexer("yaml").get_tokens_unprocessed(source)
        if str(token) == "Token.Name.Tag"
    }
    for match in SHELL_BLOCK.finditer(source):
        if source.index("run:", match.start(), match.end()) not in yaml_strings:
            continue
        start = match.end() + 1
        stop = start
        minimum = len(match["indent"]) + (2 if match.group().lstrip().startswith("-") else 0)
        for line in source[start:].splitlines(keepends=True):
            if line.strip() and len(line) - len(line.lstrip(" ")) <= minimum:
                break
            stop += len(line)
        spans.extend((start + offset, text) for offset, text in lex_comment_spans(source[start:stop], "bash"))
    return spans


def scan_source(relative: str, source: str) -> tuple[list[Comment], int]:
    alias = language(relative)
    if alias is None:
        return [], 0
    starts = [0, *(match.end() for match in re.finditer("\n", source))]
    if alias == "python":
        spans = [
            (starts[token.start[0] - 1] + token.start[1], token.string)
            for token in tokenize.generate_tokens(StringIO(source).readline)
            if token.type == tokenize.COMMENT
        ]
    else:
        spans = lex_comment_spans(source, alias)
        if relative.startswith(".github/workflows/") and alias == "yaml":
            spans.extend(workflow_comments(source))
    comments: list[Comment] = []
    stripped = list(source)
    covered_lines: set[int] = set()
    for offset, raw in sorted(spans):
        if offset == 0 and raw.startswith("#!/"):
            continue
        value = raw.rstrip("\r\n")
        line = bisect_right(starts, offset)
        end_line = bisect_right(starts, offset + len(value) - 1)
        comments.append(Comment(relative, line, offset - starts[line - 1] + 1, end_line, value))
        covered_lines.update(range(line, end_line + 1))
        for index in range(offset, offset + len(value)):
            if stripped[index] not in "\r\n":
                stripped[index] = " "
    remaining = "".join(stripped).split("\n")
    return comments, sum(not remaining[index - 1].strip() for index in covered_lines)


def scan_repository(root: Path) -> tuple[list[Comment], dict[str, int], int]:
    comments: list[Comment] = []
    lines: dict[str, int] = {}
    checked = 0
    for path in public_files(root):
        relative = path.relative_to(root).as_posix()
        if language(relative) is None:
            continue
        if path.is_symlink():
            raise ValueError(f"cannot lint symlinked source: {relative}")
        try:
            if language(relative) == "python":
                with tokenize.open(path) as handle:
                    source = handle.read()
            else:
                source = path.read_text(encoding="utf-8-sig")
            found, count = scan_source(relative, source)
        except (OSError, SyntaxError, UnicodeError, tokenize.TokenError) as exc:
            raise ValueError(f"cannot scan {relative}: {exc}") from exc
        comments.extend(found)
        if found:
            lines[relative] = count
        checked += 1
    return comments, lines, checked


def counts(comments: list[Comment]) -> dict[str, Counter[str]]:
    result: dict[str, Counter[str]] = defaultdict(Counter)
    for comment in comments:
        result[comment.path][comment.fingerprint] += 1
    return dict(result)


def parse_baseline(text: str) -> dict[str, Counter[str]]:
    raw = json.loads(text)
    if not isinstance(raw, dict):
        raise ValueError("comment baseline must contain a path-to-digests mapping")
    result = {}
    for path, entries in raw.items():
        if (language(path) is None or not isinstance(entries, list) or not entries
                or any(not isinstance(value, str) or not DIGEST.fullmatch(value) for value in entries)):
            raise ValueError(f"invalid comment baseline entry: {path}")
        result[path] = Counter(entries)
    return result


def violations(comments: list[Comment], baseline: dict[str, Counter[str]]) -> list[str]:
    left = {path: entries.copy() for path, entries in baseline.items()}
    errors: list[str] = []
    for comment in comments:
        entries = left.get(comment.path)
        fingerprint = comment.fingerprint
        if entries is not None and entries[fingerprint]:
            entries[fingerprint] -= 1
        else:
            errors.append(f"{comment.path}:{comment.line}:{comment.column}: comment outside the ratchet")
    for path, entries in left.items():
        errors.extend(f"{path}: remove unused comment baseline entry {digest}" for digest in entries.elements())
    return errors


def disallow_expansion(current: dict[str, Counter[str]], previous: dict[str, Counter[str]]) -> list[str]:
    return [
        f"{path}: comment baseline grew by {growth.total()} occurrence(s)"
        for path, entries in current.items()
        if (growth := entries - previous.get(path, Counter()))
    ]


def ancestor_baseline(root: Path, ref: str) -> dict[str, Counter[str]] | None:
    commit = subprocess.check_output(["git", "rev-parse", "--verify", "--end-of-options", ref + "^{commit}"],
                                     cwd=root, text=True, encoding="utf-8").strip()
    files = subprocess.check_output(["git", "ls-tree", "--name-only", commit, "--", BASELINE], cwd=root)
    if not files:
        return None
    data = subprocess.check_output(["git", "show", f"{commit}:{BASELINE}"], cwd=root, text=True, encoding="utf-8")
    return parse_baseline(data)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    reports = parser.add_mutually_exclusive_group()
    reports.add_argument("--inventory", action="store_true", help="Print a JSON inventory with original source locations")
    reports.add_argument("--baseline-candidate", action="store_true", help="Print a proposed baseline for review")
    parser.add_argument("--base", help="Reject baseline growth relative to this Git commit")
    args = parser.parse_args()
    try:
        comments, lines, checked = scan_repository(ROOT)
        if args.inventory:
            payload = {"files_scanned": checked, "standalone_lines": lines,
                       "comments": [asdict(comment) for comment in comments]}
        elif args.baseline_candidate:
            payload = {path: sorted(entries.elements()) for path, entries in sorted(counts(comments).items())}
        else:
            baseline = parse_baseline((ROOT / BASELINE).read_text(encoding="utf-8"))
            errors = violations(comments, baseline)
            if args.base and (previous := ancestor_baseline(ROOT, args.base)) is not None:
                errors.extend(disallow_expansion(baseline, previous))
            if errors:
                print("\n".join(errors), file=sys.stderr)
                return 1
            print(f"comment ratchet passed: {checked} source files, {len(comments)} grandfathered comments")
            return 0
        print(json.dumps(payload, indent=2))
        return 0
    except ModuleNotFoundError as exc:
        if exc.name != "pygments":
            raise
        print("Install the comment lexer with: python -m pip install -r .github/requirements/comment-lint.txt", file=sys.stderr)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        print(f"comment ratchet: {exc}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
