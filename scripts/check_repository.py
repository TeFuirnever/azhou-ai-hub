#!/usr/bin/env python3
"""Dependency-free policy checks for the public repository surface."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import tomllib
from urllib.parse import unquote, urlsplit


ROOT = Path(__file__).resolve().parents[1]
SHA_PIN = re.compile(r"^[0-9a-f]{40}$")
MARKDOWN_LINK = re.compile(
    r"!?\[[^\]]*\]\((?P<target><[^>]+>|[^)\s]+)(?:\s+[\"'][^)]*)?\)"
)
HTML_COMMENT_START = "<!--"
HTML_COMMENT_END = "-->"
INLINE_CODE_SPAN = re.compile(r"`([^`\n]+)`")
IMAGE_EMBED = re.compile(r"(?<!\\)((?:\\\\)*)!\[[^\]]*\]\([^)]*\)")
ESCAPED_BANG = "\\!"
QUOTE_MARKER_PATTERN = re.compile(r"(?:[ \t]*>[ \t]?)+")
FENCE_RUN_PATTERN = re.compile(r"[ \t]*(?P<fence>`{3,}|~{3,})(?P<info>.*)$")
FENCE_RUN_CLOSING = re.compile(r"[ \t]*(?P<fence>`{3,}|~{3,})[ \t]*$")
ACTION_USE = re.compile(r"^\s*-\s+uses:\s*(?P<action>[^#\s]+)", re.MULTILINE)
SECRET_PATTERNS = (
    ("aws-access-key", re.compile(rb"(?<![A-Z0-9])AKIA[0-9A-Z]{16}(?![A-Z0-9])")),
    ("github-classic-token", re.compile(rb"gh[pousr]_[A-Za-z0-9]{36,255}")),
    ("github-fine-grained-token", re.compile(rb"github_pat_[A-Za-z0-9_]{40,255}")),
    ("google-api-key", re.compile(rb"AIza[0-9A-Za-z_-]{35}")),
    ("private-key", re.compile(rb"-----BEGIN (?:EC |OPENSSH |RSA )?PRIVATE KEY-----")),
)
RUNTIME_DEFAULT_PATTERN = re.compile(
    r"\b(?:DEFAULT_[A-Z0-9_]*(?:STORE|STATE|ROOT|DIR|PATH)|default)\s*=\s*"
    r"[\"'](?P<path>\.[^\"']+)[\"']"
)

REQUIRED_PATHS = (
    ".github/CODEOWNERS",
    ".github/ISSUE_TEMPLATE/bug.yml",
    ".github/ISSUE_TEMPLATE/config.yml",
    ".github/ISSUE_TEMPLATE/skill-request.yml",
    ".github/PULL_REQUEST_TEMPLATE.md",
    ".github/dependabot.yml",
    ".github/release.yml",
    ".github/workflows/ci.yml",
    ".github/workflows/codeql.yml",
    ".github/workflows/dependency-review.yml",
    ".github/workflows/release.yml",
    ".github/workflows/scorecard.yml",
    "AGENTS.md",
    "CHANGELOG.md",
    "CODE_OF_CONDUCT.md",
    "CONTRIBUTING.md",
    "GOVERNANCE.md",
    "LICENSE",
    "README.md",
    "README.zh-CN.md",
    "SECURITY.md",
    "SUPPORT.md",
    "THIRD_PARTY_NOTICES.md",
    "treehouse.toml",
    "docs/worktree-policy.md",
    "docs/skill-standard.md",
    "docs/foundations.md",
    "scripts/azhou_hub.py",
    "skills/super-excalidraw-diagram/SKILL.md",
    "skills/super-repo-pedant/SKILL.md",
)

INSTALLABLE_SKILL_PATHS = {
    "skills/super-arch-doc/SKILL.md",
    "skills/super-archify/SKILL.md",
    "skills/super-asd-ste100/SKILL.md",
    "skills/super-ask-azhou/SKILL.md",
    "skills/super-azhou-doctor/SKILL.md",
    "skills/super-azhou-info/SKILL.md",
    "skills/super-azhou-setup/SKILL.md",
    "skills/super-azhou-verify/SKILL.md",
    "skills/super-brainstorming/SKILL.md",
    "skills/super-margin-sieve/SKILL.md",
    "skills/super-ink-scale/SKILL.md",
    "skills/super-diagram-design/SKILL.md",
    "skills/super-eli5/SKILL.md",
    "skills/super-excalidraw-diagram/SKILL.md",
    "skills/super-frontend-design/SKILL.md",
    "skills/super-gh-axi/SKILL.md",
    "skills/super-i-have-adhd/SKILL.md",
    "skills/super-imagegen/SKILL.md",
    "skills/super-lavish/SKILL.md",
    "skills/super-agent-cast/SKILL.md",
    "skills/super-sounding-line/SKILL.md",
    "skills/super-repo-pedant/SKILL.md",
    "skills/super-rederive/SKILL.md",
    "skills/super-session-insights/SKILL.md",
}
REPOSITORY_EXTENSION_SKILL_PATHS = set()
BOOK_SKILL_PATHS = {
    "packages/agent-rules-books/skills/a-philosophy-of-software-design/SKILL.md",
    "packages/agent-rules-books/skills/clean-architecture/SKILL.md",
    "packages/agent-rules-books/skills/clean-code/SKILL.md",
    "packages/agent-rules-books/skills/code-complete/SKILL.md",
    "packages/agent-rules-books/skills/designing-data-intensive-applications/SKILL.md",
    "packages/agent-rules-books/skills/domain-driven-design-distilled/SKILL.md",
    "packages/agent-rules-books/skills/domain-driven-design/SKILL.md",
    "packages/agent-rules-books/skills/implementing-domain-driven-design/SKILL.md",
    "packages/agent-rules-books/skills/patterns-of-enterprise-application-architecture/SKILL.md",
    "packages/agent-rules-books/skills/refactoring-guru/SKILL.md",
    "packages/agent-rules-books/skills/refactoring/SKILL.md",
    "packages/agent-rules-books/skills/release-it/SKILL.md",
    "packages/agent-rules-books/skills/the-pragmatic-programmer/SKILL.md",
    "packages/agent-rules-books/skills/working-effectively-with-legacy-code/SKILL.md",
}
BOOK_SKILL_LICENSE = "LICENSES/agent-rules-books-MIT.txt"
INVOCATION_CLASSES = (
    "user-invoked orchestrator",
    "model-invoked discipline",
    "both",
)
FOUNDATION_SKILL_NAMES = frozenset({
    "super-azhou-info",
    "super-azhou-doctor",
    "super-azhou-setup",
    "super-azhou-verify",
})
FOUNDATION_SHARED_EFFECT_ARTWORK = "assets/github/foundation-cli-effect.png"
FOUNDATION_SHARED_BENCHMARK = "benchmarks/foundation-cli"
SPECIAL_BENCHMARK_ENTRYPOINTS = {
    "super-excalidraw-diagram": "benchmarks/super-excalidraw-diagram/ordinary-model-floor/benchmark.py",
    "super-arch-doc": "benchmarks/super-arch-doc/run_case.py",
}
DEFERRED_EFFECT_ARTWORK_SKILLS: frozenset[str] = frozenset()
SKILL_FRONTMATTER_PATTERN = re.compile(r"^---\n(?P<frontmatter>.*?)\n---\n", re.DOTALL)
_YAML_KEY_PATTERN = re.compile(r"^[A-Za-z0-9_-]+$")


def _split_yaml_mapping_entry(line: str, *, location: str) -> tuple[str, str]:
    """Split a block mapping entry, requiring YAML separator whitespace.

    A colon is a mapping separator only when it is at end of line or followed
    by whitespace. ``name:super-ask-azhou`` is a plain scalar, not a mapping
    entry, and must fail closed.
    """
    separator = line.find(":")
    if separator == -1:
        raise SkillFrontmatterError(f"{location}: YAML frontmatter line is not a mapping entry: {line}")
    remainder = line[separator + 1 :]
    if remainder and not remainder[0].isspace():
        raise SkillFrontmatterError(
            f"{location}: YAML mapping separator must be followed by whitespace or end of line"
        )
    key = line[:separator].strip()
    return key, remainder.strip()

_YAML_BLOCK_HEADER = re.compile(r"^([|>])([+-]?)(\d*)$")
_YAML_DOUBLE_ESCAPES = {
    "\\": "\\",
    '"': '"',
    "/": "/",
    "n": "\n",
    "t": "\t",
    "r": "\r",
    "0": "\0",
    "a": "\a",
    "b": "\b",
    "e": "\x1b",
    "f": "\f",
    "v": "\v",
    " ": " ",
    "N": "\u0085",
    "_": "\u00a0",
    "L": "\u2028",
    "P": "\u2029",
}


def _trailing_after_quoted_scalar(raw: str, end: int, location: str) -> None:
    trailing = raw[end:].strip()
    if trailing and not trailing.startswith("#"):
        raise SkillFrontmatterError(f"{location}: unexpected characters after a quoted YAML scalar")


def _decode_double_quoted_scalar(raw: str, location: str) -> str:
    decoded: list[str] = []
    cursor = 1
    while cursor < len(raw):
        char = raw[cursor]
        if char == '"':
            _trailing_after_quoted_scalar(raw, cursor + 1, location)
            return "".join(decoded)
        if char != "\\":
            decoded.append(char)
            cursor += 1
            continue
        cursor += 1
        if cursor >= len(raw):
            raise SkillFrontmatterError(f"{location}: unterminated escape in double-quoted scalar")
        escape = raw[cursor]
        if escape in _YAML_DOUBLE_ESCAPES:
            decoded.append(_YAML_DOUBLE_ESCAPES[escape])
            cursor += 1
            continue
        if escape in {"x", "u", "U"}:
            width = {"x": 2, "u": 4, "U": 8}[escape]
            digits = raw[cursor + 1 : cursor + 1 + width]
            if len(digits) != width or any(part not in "0123456789abcdefABCDEF" for part in digits):
                raise SkillFrontmatterError(f"{location}: invalid Unicode escape in double-quoted scalar")
            decoded.append(chr(int(digits, 16)))
            cursor += 1 + width
            continue
        raise SkillFrontmatterError(f"{location}: unsupported escape \\{escape} in double-quoted scalar")
    raise SkillFrontmatterError(f"{location}: unterminated double-quoted YAML scalar")


def _decode_single_quoted_scalar(raw: str, location: str) -> str:
    decoded: list[str] = []
    cursor = 1
    while cursor < len(raw):
        char = raw[cursor]
        if char == "'":
            if cursor + 1 < len(raw) and raw[cursor + 1] == "'":
                decoded.append("'")
                cursor += 2
                continue
            _trailing_after_quoted_scalar(raw, cursor + 1, location)
            return "".join(decoded)
        decoded.append(char)
        cursor += 1
    raise SkillFrontmatterError(f"{location}: unterminated single-quoted YAML scalar")



class SkillFrontmatterError(ValueError):
    """Raised when a SKILL.md YAML frontmatter block is missing or invalid."""


def parse_skill_frontmatter(text: str) -> dict[str, object]:
    """Parse SKILL.md YAML frontmatter with a dependency-free strict subset parser.

    The gate accepts the shapes this repository ships: plain or quoted scalars,
    one-level nested mappings, and folded or literal block scalars. Unquoted
    scalars that contain ``: `` are rejected because strict YAML parsers and
    ``npx skills add`` treat them as nested mappings and skip the skill.
    """
    match = SKILL_FRONTMATTER_PATTERN.match(text)
    if match is None:
        raise SkillFrontmatterError("skill frontmatter is missing or unclosed")
    return _parse_simple_yaml_mapping(match.group("frontmatter"))


def _parse_simple_yaml_mapping(source: str) -> dict[str, object]:
    lines = source.splitlines()
    mapping: dict[str, object] = {}
    index = 0

    def peek_indent(offset: int) -> int | None:
        while offset < len(lines):
            candidate = lines[offset]
            if not candidate.strip() or candidate.lstrip().startswith("#"):
                offset += 1
                continue
            if "\t" in candidate[: len(candidate) - len(candidate.lstrip(" "))]:
                raise SkillFrontmatterError("YAML frontmatter cannot use tab indentation")
            return len(candidate) - len(candidate.lstrip(" "))
        return None

    def parse_block_scalar(header: str, content_indent: int, start: int) -> tuple[object, int]:
        kind, chomp, explicit = _YAML_BLOCK_HEADER.match(header).groups()
        collected: list[str] = []
        offset = start
        while offset < len(lines):
            line = lines[offset]
            if line.strip():
                if "\t" in line[: len(line) - len(line.lstrip(" "))]:
                    raise SkillFrontmatterError("YAML frontmatter cannot use tab indentation")
                indent = len(line) - len(line.lstrip(" "))
                if indent < content_indent:
                    break
                collected.append(line[content_indent:])
            else:
                collected.append("")
            offset += 1
        if kind == ">":
            folded: list[str] = []
            paragraph: list[str] = []
            for piece in collected:
                if piece == "":
                    if paragraph:
                        folded.append(" ".join(paragraph))
                        paragraph = []
                    folded.append("")
                else:
                    paragraph.append(piece)
            if paragraph:
                folded.append(" ".join(paragraph))
            value = "\n".join(folded)
        else:
            value = "\n".join(collected)
        if chomp == "-":
            value = value.rstrip("\n")
        elif chomp == "+":
            if collected and not value.endswith("\n"):
                value += "\n"
        else:
            value = value.rstrip("\n")
            if collected:
                value += "\n"
        return value, offset

    def parse_scalar(raw: str, *, location: str) -> object:
        raw = raw.strip()
        if raw.startswith("#"):
            return None
        if raw.startswith('"'):
            return _decode_double_quoted_scalar(raw, location)
        if raw.startswith("'"):
            return _decode_single_quoted_scalar(raw, location)
        if " #" in raw:
            raw = raw[: raw.index(" #")].rstrip()
        if raw in {"true", "True", "yes", "Yes", "on", "On"}:
            return True
        if raw in {"false", "False", "no", "No", "off", "Off"}:
            return False
        if raw in {"null", "Null", "NULL", "~", ""}:
            return None
        if raw.startswith(("[", "{")):
            try:
                return json.loads(raw)
            except json.JSONDecodeError as exc:
                raise SkillFrontmatterError(
                    f"{location}: flow collection is not valid JSON-compatible YAML: {exc}"
                ) from exc
        if raw.startswith((":", "&", "*", "!", "%", "@", "`", ",", "?", "|", ">")):
            raise SkillFrontmatterError(f"{location}: unquoted YAML scalar starts with an indicator; quote the value")
        if ": " in raw or raw.endswith(":"):
            raise SkillFrontmatterError(
                f"{location}: unquoted YAML scalar contains ': ', which strict parsers reject; quote the value"
            )
        if raw.startswith("- "):
            raise SkillFrontmatterError(f"{location}: YAML lists in skill frontmatter are not supported")
        return raw

    while index < len(lines):
        line = lines[index]
        if not line.strip() or line.lstrip().startswith("#"):
            index += 1
            continue
        if "\t" in line[: len(line) - len(line.lstrip(" "))]:
            raise SkillFrontmatterError("YAML frontmatter cannot use tab indentation")
        indent = len(line) - len(line.lstrip(" "))
        if indent != 0:
            raise SkillFrontmatterError(f"unexpected indented frontmatter line: {line.strip()}")
        stripped = line.strip()
        key, remainder = _split_yaml_mapping_entry(stripped, location="frontmatter")
        if not _YAML_KEY_PATTERN.fullmatch(key):
            raise SkillFrontmatterError(f"invalid YAML frontmatter key: {key}")
        if key in mapping:
            raise SkillFrontmatterError(f"duplicate YAML frontmatter key: {key}")
        remainder = remainder.strip()
        index += 1
        if _YAML_BLOCK_HEADER.fullmatch(remainder):
            next_indent = peek_indent(index)
            if next_indent is None or next_indent == 0:
                raise SkillFrontmatterError(f"{key}: block scalar is missing indented content")
            mapping[key], index = parse_block_scalar(remainder, next_indent, index)
            continue
        if remainder == "" or remainder.startswith("#"):
            next_indent = peek_indent(index)
            if next_indent is None or next_indent == 0:
                mapping[key] = None
                continue
            nested: dict[str, object] = {}
            while True:
                child_indent = peek_indent(index)
                if child_indent is None or child_indent < next_indent:
                    break
                if child_indent > next_indent:
                    raise SkillFrontmatterError(f"{key}: nested mappings deeper than one level are not supported")
                while index < len(lines) and (not lines[index].strip() or lines[index].lstrip().startswith("#")):
                    index += 1
                child_line = lines[index].strip()
                child_key, child_remainder = _split_yaml_mapping_entry(child_line, location=key)
                if not _YAML_KEY_PATTERN.fullmatch(child_key):
                    raise SkillFrontmatterError(f"{key}: invalid nested key: {child_key}")
                if child_key in nested:
                    raise SkillFrontmatterError(f"{key}: duplicate nested key: {child_key}")
                child_remainder = child_remainder.strip()
                index += 1
                if child_remainder == "" or child_remainder.startswith("#") or _YAML_BLOCK_HEADER.fullmatch(child_remainder):
                    raise SkillFrontmatterError(f"{key}.{child_key}: further nesting is not supported")
                nested[child_key] = parse_scalar(child_remainder, location=f"{key}.{child_key}")
            mapping[key] = nested
            continue
        mapping[key] = parse_scalar(remainder, location=key)
    return mapping


def _is_internal_skill_metadata(value: object) -> bool:
    if not isinstance(value, dict):
        return False
    marker = value.get("internal")
    return marker is True or marker in {"true", "1"}


def check_skill_frontmatter_yaml(files: list[Path], root: Path) -> list[str]:
    """Fail when any public SKILL.md frontmatter is not strict YAML."""
    errors: list[str] = []
    for path in files:
        if path.name != "SKILL.md":
            continue
        relative = path.relative_to(root).as_posix()
        if relative == "packages/agent-compatibility/upstream/skills/check-agent-compatibility/SKILL.md":
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            errors.append(f"cannot read skill frontmatter {relative}: {exc}")
            continue
        try:
            parse_skill_frontmatter(text)
        except SkillFrontmatterError as exc:
            errors.append(f"skill frontmatter is not valid YAML: {relative}: {exc}")
    return errors


def check_skill_frontmatter_name(root: Path) -> list[str]:
    """Require SKILL.md frontmatter name to exist and match its package directory."""
    errors: list[str] = []
    for relative in sorted(INSTALLABLE_SKILL_PATHS | REPOSITORY_EXTENSION_SKILL_PATHS):
        skill_path = root / relative
        if not skill_path.is_file():
            continue
        try:
            text = skill_path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        try:
            parsed = parse_skill_frontmatter(text)
        except SkillFrontmatterError:
            continue
        expected = PurePosixPath(relative).parent.name
        declared = parsed.get("name")
        if not isinstance(declared, str) or not declared.strip():
            errors.append(f"skill frontmatter name missing: {relative}")
        elif declared != expected:
            errors.append(f"skill frontmatter name mismatch: {relative}: {declared} != {expected}")
    return errors


def check_book_skill_packages(root: Path) -> list[str]:
    """Keep the book skills discoverable and retain their notice in each install."""
    source_notice = root / BOOK_SKILL_LICENSE
    if not source_notice.is_file():
        return [f"book skill source notice missing: {BOOK_SKILL_LICENSE}"]
    notice_bytes = source_notice.read_bytes()
    errors: list[str] = []
    for relative in sorted(BOOK_SKILL_PATHS):
        skill_path = root / relative
        if not skill_path.is_file():
            continue
        try:
            parsed = parse_skill_frontmatter(skill_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, SkillFrontmatterError):
            continue
        if _is_internal_skill_metadata(parsed.get("metadata")):
            errors.append(f"book skill must be publicly discoverable: {relative}")
        package_notice = skill_path.with_name("LICENSE")
        if not package_notice.is_file() or package_notice.read_bytes() != notice_bytes:
            errors.append(f"book skill must include its upstream notice: {package_notice.relative_to(root).as_posix()}")
    return errors



SKILL_BRAND_CONTRACTS = {
    "skills/super-ask-azhou/SKILL.md": {
        "display_name": "Ask Azhou",
        "motto": "说清你想做什么，我告诉你敲哪扇门。",
        "startup": "🦊 阿舟 · Ask Azhou 启动（mode=route, scope=<catalog>）",
    },
    "skills/super-azhou-doctor/SKILL.md": {
        "display_name": "Azhou Doctor",
        "motto": "先诊断，不越权修复。",
        "startup": "🦊 阿舟 · Azhou Doctor 启动（mode=doctor, scope=<checkout>）",
    },
    "skills/super-azhou-info/SKILL.md": {
        "display_name": "Azhou Info",
        "motto": "只报告仓库能证明的事实。",
        "startup": "🦊 阿舟 · Azhou Info 启动（mode=<info|version>, scope=<checkout>）",
    },
    "skills/super-azhou-setup/SKILL.md": {
        "display_name": "Azhou Setup",
        "motto": "先看计划，再按同一计划执行。",
        "startup": "🦊 阿舟 · Azhou Setup 启动（mode=<setup|check|update|repair|migrate|uninstall>, scope=<checkout>）",
    },
    "skills/super-azhou-verify/SKILL.md": {
        "display_name": "Azhou Verify",
        "motto": "完整 gate 跑完，结论才成立。",
        "startup": "🦊 阿舟 · Azhou Verify 启动（mode=verify, scope=<checkout>）",
    },
    "skills/super-diagram-design/SKILL.md": {
        "display_name": "Diagram Design",
        "motto": "五十种图，同一套编辑排版纪律。",
        "startup": "🦊 阿舟 · Diagram Design 启动（mode=<create|edit|import|verify>, scope=<diagram>）",
    },
    "skills/super-frontend-design/SKILL.md": {
        "display_name": "Frontend Design",
        "motto": "每个界面长出自己的身份，而不是模板的回声。",
        "startup": "🦊 阿舟 · Frontend Design 启动（mode=<new-ui|restyle>, scope=<brief-or-codebase>）",
    },
    "skills/super-eli5/SKILL.md": {
        "display_name": "Eli5",
        "motto": "把复杂讲给零基础的人，少字，多图。",
        "startup": "🦊 阿舟 · Eli5 启动（mode=explain, scope=<topic>）",
    },
    "skills/super-excalidraw-diagram/SKILL.md": {
        "display_name": "Excalidraw Diagram",
        "motto": "先让结构讲清关系，再让文字补充证据。",
        "startup": "🦊 阿舟 · Excalidraw Diagram 启动（mode=<create|edit|render|export>, deliverable=<format>, scope=<diagram>）",
        "brand_path": "skills/super-excalidraw-diagram/references/brand-layer.md",
    },
    "skills/super-lavish/SKILL.md": {
        "display_name": "Super Lavish",
        "motto": "把复杂结果变成可审阅的界面。",
        "startup": "🦊 阿舟 · Super Lavish 启动（mode=<artifact|review|export|share>, scope=<short scope>）",
        "brand_path": "skills/super-lavish/references/brand-layer.md",
    },
    "skills/super-repo-pedant/SKILL.md": {
        "display_name": "Super Repo Pedant",
        "motto": "代码是唯一现役答案，其他都要对齐。",
        "startup": "🦊 阿舟 · Super Repo Pedant 启动（mode=<mode>, scope=<repo>）",
        "brand_path": "skills/super-repo-pedant/references/brand-layer.md",
    },
    "skills/super-arch-doc/SKILL.md": {
        "display_name": "Arch Doc",
        "motto": "先读上游，再写契约，声称不越证据。",
        "startup": "🦊 阿舟 · Arch Doc 启动（mode=<draft|calibrate|review|sequence>, scope=<repo-or-document>）",
        "brand_path": "skills/super-arch-doc/references/brand-layer.md",
    },
    "skills/super-session-insights/SKILL.md": {
        "display_name": "Session Insights",
        "motto": "先有数字，再有故事。",
        "startup": "🦊 阿舟 · Session Insights 启动（mode=<report>, scope=<harness-or-project>）",
        "brand_path": "skills/super-session-insights/references/brand-layer.md",
    },
    "skills/super-asd-ste100/SKILL.md": {
        "display_name": "ASD-STE100",
        "motto": "一词一义，一句一事，agent 无从误读。",
        "startup": "🦊 阿舟 · ASD-STE100 启动（mode=<strict|flavored>, scope=<text-or-files>）",
    },
    "skills/super-archify/SKILL.md": {
        "display_name": "Archify",
        "motto": "一张图讲清一个系统，交给读者去探索。",
        "startup": "🦊 阿舟 · Archify 启动（mode=<diagram-type>, scope=<subject>）",
    },
    "skills/super-imagegen/SKILL.md": {
        "display_name": "Imagegen",
        "motto": "每一次生成，都带执行回执。",
        "startup": "🦊 阿舟 · Imagegen 启动（mode=<plain|candidate|export>, scope=<short scope>）",
        "brand_path": "skills/super-imagegen/references/brand-layer.md",
    },
    "skills/super-ink-scale/SKILL.md": {
        "display_name": "Super Ink Scale",
        "motto": "给每条指令称重，让证据决定去留。",
        "startup": "🦊 阿舟 · Super Ink Scale 启动（mode=<audit|apply>, scope=<repo-or-path>）",
        "brand_path": "skills/super-ink-scale/references/brand-layer.md",
    },
    "skills/super-margin-sieve/SKILL.md": {
        "display_name": "Super Margin Sieve",
        "motto": "删除噪音，保留决策。",
        "startup": "🦊 阿舟 · Super Margin Sieve 启动（mode=<audit|apply>, scope=<repo-or-path>）",
        "brand_path": "skills/super-margin-sieve/references/brand-layer.md",
    },
    "skills/super-agent-cast/SKILL.md": {
        "display_name": "Super Agent Cast",
        "motto": "多一个视角，少一个盲点。",
        "startup": "🦊 阿舟 · Super Agent Cast 启动（mode=<plan|critique|implement|review|ask>, scope=<task>）",
        "brand_path": "skills/super-agent-cast/references/brand-layer.md",
    },
    "skills/super-sounding-line/SKILL.md": {
        "display_name": "Super Sounding Line",
        "motto": "做深一件事，不做大一圈。",
        "startup": "🦊 阿舟 · Super Sounding Line 启动（mode=<rewrite>, scope=<task>）",
        "brand_path": "skills/super-sounding-line/references/brand-layer.md",
    },
    "skills/super-rederive/SKILL.md": {
        "display_name": "Rederive",
        "motto": "从问题出发，自己推导设计。",
        "startup": "🦊 阿舟 · Rederive 启动（mode=<learn|resume>, scope=<repo>）",
        "brand_path": "skills/super-rederive/references/brand-layer.md",
    },
    "skills/super-i-have-adhd/SKILL.md": {
        "display_name": "i-have-adhd",
        "motto": "第一行就是下一步动作。",
        "startup": "🦊 阿舟 · i-have-adhd 启动（mode=<start|resume|stop>, scope=<session>）",
        "brand_path": "skills/super-i-have-adhd/references/brand-layer.md",
    },
    "skills/super-gh-axi/SKILL.md": {
        "display_name": "Gh Axi",
        "motto": "GitHub 操作，真相永远在 CLI 里。",
        "startup": "🦊 阿舟 · Gh Axi 启动（mode=<inspect|operate|raw>, scope=<github-area>）",
        "brand_path": "skills/super-gh-axi/references/brand-layer.md",
    },
    "skills/super-brainstorming/SKILL.md": {
        "display_name": "Brainstorming",
        "motto": "先问为什么，再画怎么做，门没过不写码。",
        "startup": "🦊 阿舟 · Brainstorming 启动（mode=<start|resume>, scope=<topic>）",
        "brand_path": "skills/super-brainstorming/references/brand-layer.md",
    },
}

BASELINE_HASHES = {
    "benchmarks/super-repo-pedant/upstream/neat-freak/SKILL.snapshot.md": "2d5b6fbca41b76d8473a21c9c898ef9b6a1cab42fb5b9021fe6e162cad5d046e",
    "benchmarks/super-repo-pedant/upstream/neat-freak/references/agent-paths.md": "706fa70f516586fb1d985af377ce36ce18d3ae22f4afd53de7a2bb14573d1ae3",
    "benchmarks/super-repo-pedant/upstream/neat-freak/references/sync-matrix.md": "e1e7b0681723dc5027587c344c7521eb2f2061102a2fb90f6515fda478dedd4d",
    "benchmarks/super-repo-pedant/upstream/neat-freak/references/governance.md": "6ba61a314f921813c92abfa08128d4194f914cfb97f84d3ad25be4259959c787",
    "benchmarks/super-repo-pedant/upstream/neat-freak/references/verification.md": "39644c1b730e4574e91444ac6e60ee6a14630d6a80a5b455e8ef0c930c06b66f",
}


QUOTE_LAYER_PATTERN = re.compile(r"[ \t]*>[ \t]?")
LIST_ITEM_MARKER_PATTERN = re.compile(r"[ \t]{0,3}(?:[-*+]|\d{1,9}[.)])[ \t]{1,4}")


def _peel_quote_layers(line: str, depth: int) -> int | None:
    position = 0
    for _ in range(depth):
        match = QUOTE_LAYER_PATTERN.match(line, position)
        if match is None:
            return None
        position = match.end()
    return position


def _fence_open(peeled: str, quote_depth: int, container: int) -> tuple[str, int, int, int, int] | None:
    opening = FENCE_RUN_PATTERN.match(peeled, container)
    if opening is None:
        return None
    fence_marker = opening.group("fence")
    info = opening.group("info")
    if fence_marker[0] == "`" and "`" in info:
        return None
    indent = opening.start("fence") - container
    if indent > 3:
        return None
    return (fence_marker[0], len(fence_marker), container, indent, quote_depth)


def _code_span_spans(line: str) -> list[tuple[int, int]]:
    return [match.span() for match in INLINE_CODE_SPAN.finditer(line)]


def _find_outside_code_spans(line: str, needle: str, start: int, spans: list[tuple[int, int]]) -> int:
    position = start
    while True:
        found = line.find(needle, position)
        if found == -1:
            return -1
        for span_start, span_end in spans:
            if span_start <= found < span_end:
                position = span_end
                break
        else:
            return found


def _markdown_effective(body: str) -> str:
    kept: list[str] = []
    fence: tuple[str, int, int, int, int] | None = None
    block_comment = False
    inline_comment = False
    container = 0
    for raw_line in body.split("\n"):
        line = raw_line
        if fence is not None:
            marker, length, requirement, indent, depth = fence
            layers_end = _peel_quote_layers(line, depth)
            if layers_end is None:
                fence = None
            else:
                content = line[layers_end:]
                body_indent = len(content) - len(content.lstrip(" \t"))
                closing = FENCE_RUN_CLOSING.fullmatch(content)
                if (
                    closing is not None
                    and body_indent >= requirement
                    and closing.group("fence")[0] == marker
                    and len(closing.group("fence")) >= length
                    and body_indent - requirement <= indent + 3
                ):
                    fence = None
                    continue
                if content.strip() and body_indent < requirement:
                    fence = None
                else:
                    continue
        quote_match = QUOTE_MARKER_PATTERN.match(line)
        quote_width = quote_match.end() if quote_match else 0
        quote_depth = quote_match.group(0).count(">") if quote_match else 0
        peeled = line[quote_width:]
        if block_comment:
            if HTML_COMMENT_END not in peeled:
                continue
            block_comment = False
            continue
        stripped = peeled.lstrip(" \t")
        if not stripped:
            kept.append(line[:quote_width] + peeled)
            inline_comment = False
            continue
        indent = len(peeled) - len(stripped)
        if indent < container:
            container = 0
        if indent - container <= 3:
            while True:
                list_match = LIST_ITEM_MARKER_PATTERN.match(peeled, container)
                if list_match is None:
                    break
                container = list_match.end()
        opened = _fence_open(peeled, quote_depth, container)
        if opened is not None:
            fence = opened
            inline_comment = False
            continue
        if inline_comment:
            end = peeled.find(HTML_COMMENT_END)
            if end == -1:
                continue
            inline_comment = False
            peeled = peeled[end + len(HTML_COMMENT_END):]
            stripped = peeled.lstrip(" \t")
            if not stripped:
                kept.append(line[:quote_width] + peeled)
                continue
        elif indent - container <= 3 and stripped.startswith(HTML_COMMENT_START):
            if HTML_COMMENT_END in peeled:
                continue
            block_comment = True
            continue
        spans = _code_span_spans(peeled)
        start = _find_outside_code_spans(peeled, HTML_COMMENT_START, 0, spans)
        while start != -1:
            end = peeled.find(HTML_COMMENT_END, start + len(HTML_COMMENT_START))
            if end == -1:
                inline_comment = True
                peeled = peeled[:start]
                break
            peeled = peeled[:start] + peeled[end + len(HTML_COMMENT_END):]
            spans = _code_span_spans(peeled)
            start = _find_outside_code_spans(peeled, HTML_COMMENT_START, 0, spans)
        kept.append(line[:quote_width] + peeled)
    text = "\n".join(kept)
    text = INLINE_CODE_SPAN.sub("", text)
    text = IMAGE_EMBED.sub(r"\1", text)
    return text.replace(ESCAPED_BANG, "!")


def public_files(root: Path = ROOT) -> list[Path]:
    """Return tracked and not-ignored untracked files."""
    result = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=root,
        check=True,
        capture_output=True,
    )
    names = [item for item in result.stdout.decode().split("\0") if item]
    paths = [root / name for name in sorted(set(names))]
    return [path for path in paths if path.exists() or path.is_symlink()]


PR_TEMPLATE_EXPERIENCE_REVIEW = re.compile(
    r"(?im)^\s*-\s*\[experience review\]\((?P<target>[^)]+)\)"
)
EXPERIENCE_REVIEW_SECTION = "上线前体验复核"
EXPERIENCE_REVIEW_DOC = "docs/principles.md"
OFFICIAL_EXPERIENCE_REVIEW_URL_PATH = re.compile(
    r"^/TeFuirnever/azhou-ai-hub/(?:blob|tree)/.+?/docs/principles\.md$"
)


def _remove_dot_segments(path: str) -> str:
    output: list[str] = []
    remaining = path
    while remaining:
        if remaining.startswith("../"):
            remaining = remaining[3:]
        elif remaining.startswith("./"):
            remaining = remaining[2:]
        elif remaining.startswith("/./"):
            remaining = remaining[2:]
        elif remaining == "/.":
            remaining = "/"
        elif remaining.startswith("/../"):
            remaining = remaining[3:]
            if output:
                output.pop()
        elif remaining == "/..":
            remaining = "/"
            if output:
                output.pop()
        elif remaining in (".", ".."):
            remaining = ""
        else:
            cut = remaining.find("/", 1) if remaining.startswith("/") else remaining.find("/")
            if cut == -1:
                output.append(remaining)
                remaining = ""
            else:
                output.append(remaining[:cut])
                remaining = remaining[cut:]
    return "".join(output)


def _normalize_url_path(path: str) -> str:
    normalized = _remove_dot_segments(path)
    if path.startswith("/"):
        return normalized if normalized.startswith("/") else "/" + normalized
    if normalized.startswith("/"):
        normalized = normalized[1:]
    return normalized or "."


def _targets_experience_review_section(target: str) -> bool:
    parsed = urlsplit(target.strip().strip("<>"))
    if parsed.scheme or parsed.netloc:
        if parsed.scheme != "https" or parsed.netloc != "github.com":
            return False
        if not OFFICIAL_EXPERIENCE_REVIEW_URL_PATH.match(_normalize_url_path(unquote(parsed.path))):
            return False
        path = EXPERIENCE_REVIEW_DOC
    else:
        path = _normalize_url_path(unquote(parsed.path))
    return path == EXPERIENCE_REVIEW_DOC and unquote(parsed.fragment) == EXPERIENCE_REVIEW_SECTION


def check_required(root: Path) -> list[str]:
    required = (*REQUIRED_PATHS, *sorted(BOOK_SKILL_PATHS))
    errors = [f"required public file missing: {name}" for name in required if not (root / name).is_file()]
    template = root / ".github/PULL_REQUEST_TEMPLATE.md"
    if template.is_file():
        try:
            content = template.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            errors.append(f"cannot read pull request template: {exc}")
        else:
            targets = [
                match.group("target")
                for match in PR_TEMPLATE_EXPERIENCE_REVIEW.finditer(_markdown_effective(content))
            ]
            if not any(_targets_experience_review_section(target) for target in targets):
                errors.append(
                    "pull request template Experience review entry must link "
                    f"docs/principles.md#{EXPERIENCE_REVIEW_SECTION}: .github/PULL_REQUEST_TEMPLATE.md"
                )
    return errors


def check_treehouse_config(root: Path) -> list[str]:
    path = root / "treehouse.toml"
    if not path.is_file():
        return []
    try:
        config = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, tomllib.TOMLDecodeError) as exc:
        return [f"treehouse config is invalid TOML: {exc}"]

    errors: list[str] = []
    max_trees = config.get("max_trees")
    if isinstance(max_trees, bool) or not isinstance(max_trees, int) or not 1 <= max_trees <= 8:
        errors.append("treehouse max_trees must be an integer from 1 through 8")
    if config.get("vcs") != "git":
        errors.append("treehouse vcs must be git")
    if "hooks" in config:
        errors.append("treehouse repo config must not define hooks; use reviewed user-level hooks")
    if config.get("root") not in (None, ""):
        errors.append("treehouse repo config must not pin a machine-specific pool root")
    return errors


def check_integration_provenance_versions(root: Path) -> list[str]:
    """A provenance row must declare the same runtime version its package ships.

    Packages without a concrete manifest version (unreleased or absent) are not
    enforced: there is nothing machine-readable to compare against. The declared
    column once lagged a full release and only review caught it.
    """
    path = root / "docs/integration-provenance.md"
    if not path.is_file():
        return []
    rows = _markdown_table_rows(path.read_text(encoding="utf-8"))
    errors: list[str] = []
    for manifest_path in sorted((root / "packages").glob("*/hub-package.json")):
        try:
            version = json.loads(manifest_path.read_text(encoding="utf-8")).get("version")
        except (OSError, UnicodeError, json.JSONDecodeError):
            continue
        if not isinstance(version, str) or not version[:1].isdigit():
            continue
        slug = manifest_path.parent.name
        for row in rows:
            if any(f"packages/{slug}" in cell for cell in row) and f"`{version}`" not in row[-1]:
                errors.append(
                    "integration provenance declares a different runtime version than "
                    f"{manifest_path.relative_to(root).as_posix()} (shipped {version})"
                )
    return errors


VENDORED_ROOTS = (
    "packages/agent-compatibility/upstream/",
    "packages/cursor-toolkit/upstream/",
    "packages/pstack-agent-harness/pstack/",
    "packages/pstack-agent-harness/components/",
    "packages/pstack-agent-harness/harness/",
)

VENDORED_SKILL_PACKAGES = (
    "skills/super-diagram-design/",
)

VENDORED_SKILL_SUBTREES = (
    "skills/super-archify/modules/",
    "skills/super-archify/pr/",
    "skills/super-archify/story/",
    "skills/super-archify/renderers/shared/svg-bake.mjs",
    "skills/super-archify/scripts/render-examples.mjs",
)

SKILL_BUNDLE_ROOTS = VENDORED_ROOTS + (
    "packages/azhou-agent-inspector/plugins/antigravity/skills/",
    "packages/azhou-agent-inspector/plugins/azhou-agent-inspector/skills/",
    "packages/azhou-agent-inspector/plugins/zcode/skills/",
    "packages/pstack-agent-harness/hub-skills/",
)

OVERLAY_ROOT = "packages/pstack-agent-harness/hub-skills/"
OVERLAY_HOME = "packages/pstack-agent-harness/pstack/skills/"


def check_skill_discovery(files: list[Path], root: Path) -> list[str]:
    actual = {path.relative_to(root).as_posix() for path in files if path.name == "SKILL.md"
              and not path.relative_to(root).as_posix().startswith(SKILL_BUNDLE_ROOTS)}
    repository_extensions = {
        path for path in REPOSITORY_EXTENSION_SKILL_PATHS if (root / path).is_file()
    }
    expected = INSTALLABLE_SKILL_PATHS | repository_extensions | {
        path for path in BOOK_SKILL_PATHS if (root / path).is_file()
    }
    errors = [f"installable skill missing: {path}" for path in sorted(expected - actual)]
    errors.extend(f"unexpected installable skill: {path}" for path in sorted(actual - expected))
    return errors


ROUTER_SKILL_RELATIVE = "skills/super-ask-azhou/SKILL.md"


def check_router_coverage(root: Path) -> list[str]:
    """The super-ask-azhou routing map must name every canonical skill.

    Add or rename a canonical skill without updating the router and this
    check fails; removal is caught by discovery parity, not by this check — the structural fix for hand-maintained router currency.
    """
    router = root / ROUTER_SKILL_RELATIVE
    if not router.is_file():
        return [f"router skill missing: {ROUTER_SKILL_RELATIVE}"]
    try:
        text = router.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        return [f"cannot read router skill: {exc}"]
    expected_names = {
        Path(path).parent.name
        for path in INSTALLABLE_SKILL_PATHS | REPOSITORY_EXTENSION_SKILL_PATHS
    }
    return [
        f"router coverage missing: {name}"
        for name in sorted(expected_names)
        if name not in text
    ]


ROUTER_INDEX_SCRIPT_RELATIVE = "skills/super-ask-azhou/scripts/generate_routing_index.py"


def check_router_generated_index(root: Path) -> list[str]:
    """The router's generated catalog must match the canonical skills manifest.

    The catalog block in skills/super-ask-azhou/SKILL.md is produced by
    skills/super-ask-azhou/scripts/generate_routing_index.py from every
    skills/*/SKILL.md frontmatter description. Adding, renaming, or
    re-describing a canonical skill without regenerating the block is
    drift, and this check fails closed on it.
    """
    script = root / ROUTER_INDEX_SCRIPT_RELATIVE
    if not script.is_file():
        return [f"router index generator missing: {ROUTER_INDEX_SCRIPT_RELATIVE}"]
    try:
        result = subprocess.run(
            [sys.executable, str(script), "--root", str(root), "--check"],
            cwd=root,
            check=False,
            capture_output=True,
            timeout=120,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return [f"router generated index check failed to run: {exc}"]
    if result.returncode != 0:
        detail = result.stderr.decode("utf-8", "replace").strip().splitlines()
        message = detail[-1] if detail else f"exit {result.returncode}"
        return [f"router generated index drift: {message}"]
    return []
SUPPORT_MATRIX_RELATIVE = "docs/support-matrix.md"
SKILL_PLATFORM_VIEW_RELATIVE = "docs/skill-platform-view.md"
SUPPORT_MATRIX_MAIN_HEADER = (
    "Capability",
    "Codex",
    "Claude Code",
    "MiMo Code",
    "zcode",
    "DeepSeek Harness",
    "Pi",
    "Other harnesses (unsupported)",
)
SUPPORT_MATRIX_OS_HEADING = "## Operating system support"
PLATFORM_VIEW_MAIN_HEADER = (
    "Skill",
    "Codex",
    "Claude Code",
    "MiMo Code",
    "zcode",
    "DeepSeek Harness",
    "Pi",
    "Other harnesses (unsupported)",
    "Linux",
    "macOS",
    "Windows",
)
PLATFORM_VIEW_MAP_HEADER = ("Skill", "Governing support-matrix rows")
PLATFORM_VIEW_STATUS_VOCABULARY = frozenset(
    {"supported", "host-dependent", "not claimed", "unsupported"}
)
DSH_MATRIX_CAPABILITIES = frozenset({
    "Load canonical SKILL.md package",
    "Foundation info / version / doctor / setup / public verify CLI",
    "Live Skill discovery via Foundation Doctor",
    "Managed checkout repair / same-target migrate / uninstall",
})
HOST_SCOPED_PLATFORM_VIEW = ("Pi", "DeepSeek Harness")
PLATFORM_VIEW_FRAGMENT_SEPARATOR = "<br>"
PLATFORM_VIEW_SHARED_OS_ROWS = (
    "Repository gate scripts/verify.py",
    "Host lifecycle hooks, MCP transports and memory APIs",
)
PLATFORM_VIEW_SKILL_SCOPED_OS_ROWS: dict[str, frozenset[str]] = {}
TABLE_SEPARATOR_CELL = re.compile(r":?-{3,}:?")


def _normalize_claim(text: str) -> str:
    text = text.replace("<code>", "").replace("</code>", "").replace("`", "")
    return re.sub(r"\s+", " ", text).strip()


def _markdown_table_rows(text: str) -> list[list[str]]:
    rows: list[list[str]] = []
    for line in text.splitlines():
        stripped = line.strip()
        if not (stripped.startswith("|") and stripped.endswith("|")):
            continue
        cells = [cell.strip() for cell in stripped[1:-1].split("|")]
        if all(TABLE_SEPARATOR_CELL.fullmatch(cell) for cell in cells):
            continue
        rows.append(cells)
    return rows


def check_skill_platform_view(root: Path) -> list[str]:
    """Keep the derived per-skill platform view 1:1 with the support matrix.

    docs/skill-platform-view.md is a summary, never a second authority: it must
    cover exactly the canonical skill set one row per skill, and every cell
    fragment must be either a status token from the matrix vocabulary or a
    verbatim (whitespace-normalized) fragment of its governing support-matrix
    rows. Harness cells draw from the capability rows named in that skill's
    derivation-map entry; OS cells draw from the matrix OS-section rows, with
    skill-scoped rows restricted to the skill their title names. Anything else
    is an unaudited claim and fails here.
    """
    errors: list[str] = []
    matrix_path = root / SUPPORT_MATRIX_RELATIVE
    view_path = root / SKILL_PLATFORM_VIEW_RELATIVE
    if not matrix_path.is_file():
        return [f"support matrix missing: {SUPPORT_MATRIX_RELATIVE}"]
    if not view_path.is_file():
        return [f"skill platform view missing: {SKILL_PLATFORM_VIEW_RELATIVE}"]
    try:
        matrix_text = matrix_path.read_text(encoding="utf-8")
        view_text = view_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        return [f"cannot read skill platform view inputs: {exc}"]

    heading_index = matrix_text.find(SUPPORT_MATRIX_OS_HEADING)
    if heading_index < 0:
        return [f"support matrix OS section missing: {SUPPORT_MATRIX_OS_HEADING}"]
    capability_end = matrix_text.find("## Optional integrations")
    if capability_end < 0 or capability_end > heading_index:
        return ["support matrix optional integrations section missing or misplaced"]
    capability_rows = _markdown_table_rows(matrix_text[:capability_end])
    os_rows = _markdown_table_rows(matrix_text[heading_index:])
    if len(capability_rows) < 2 or len(os_rows) < 2:
        return ["support matrix tables are missing expected data rows"]
    if tuple(capability_rows[0]) != SUPPORT_MATRIX_MAIN_HEADER:
        errors.append(f"support matrix header invalid: {capability_rows[0]}")
    for row in capability_rows[1:]:
        if len(row) != len(SUPPORT_MATRIX_MAIN_HEADER):
            errors.append(f"support matrix row width invalid: {row[0] if row else '<empty>'}")
        else:
            dsh_claim = row[SUPPORT_MATRIX_MAIN_HEADER.index("DeepSeek Harness")]
            unsupported = any(row[SUPPORT_MATRIX_MAIN_HEADER.index(host)] != "unsupported" for host in (
                "MiMo Code", "Other harnesses (unsupported)"
            ))
            invalid_dsh = dsh_claim != "unsupported" and (
                _normalize_claim(row[0]) not in DSH_MATRIX_CAPABILITIES
                or "DSH Web 0.2.2-rc.5 on macOS" not in dsh_claim
            )
            if unsupported or invalid_dsh:
                errors.append(f"unsupported harness claim in support matrix: {row[0]}")
    capability_by_title = {
        _normalize_claim(row[0]): _normalize_claim(" | ".join(row))
        for row in capability_rows[1:]
        if len(row) >= 2
    }
    scoped_capability_by_title = {
        host: {
            _normalize_claim(row[0]): _normalize_claim(row[SUPPORT_MATRIX_MAIN_HEADER.index(host)])
            for row in capability_rows[1:]
            if len(row) == len(SUPPORT_MATRIX_MAIN_HEADER)
        }
        for host in HOST_SCOPED_PLATFORM_VIEW
    }
    os_row_text: dict[str, str] = {}
    for row in os_rows[1:]:
        if len(row) < 2:
            continue
        os_row_text[_normalize_claim(row[0])] = _normalize_claim(" | ".join(row))
    known_os_titles = set(PLATFORM_VIEW_SHARED_OS_ROWS) | set(PLATFORM_VIEW_SKILL_SCOPED_OS_ROWS)
    for title in os_row_text:
        if title not in known_os_titles:
            errors.append(f"skill platform view os row not mapped: {title}")

    tables = _markdown_table_rows(view_text)
    grouped: list[list[list[str]]] = []
    for row in tables:
        if not grouped or len(grouped[-1][0]) != len(row):
            grouped.append([row])
            continue
        grouped[-1].append(row)
    main_tables = [table for table in grouped if len(table[0]) == len(PLATFORM_VIEW_MAIN_HEADER)]
    map_tables = [table for table in grouped if len(table[0]) == len(PLATFORM_VIEW_MAP_HEADER)]
    if len(main_tables) != 1 or len(map_tables) != 1:
        errors.append(
            "skill platform view table structure invalid: expected exactly one "
            f"{len(PLATFORM_VIEW_MAIN_HEADER)}-column summary table and one "
            f"{len(PLATFORM_VIEW_MAP_HEADER)}-column derivation-map table"
        )
        return errors
    main_table, map_table = main_tables[0], map_tables[0]
    if tuple(main_table[0]) != PLATFORM_VIEW_MAIN_HEADER:
        errors.append(f"skill platform view header invalid: {main_table[0]}")
    if tuple(map_table[0]) != PLATFORM_VIEW_MAP_HEADER:
        errors.append(f"skill platform view map header invalid: {map_table[0]}")

    canonical_skills = {
        PurePosixPath(relative).parent.name
        for relative in INSTALLABLE_SKILL_PATHS | REPOSITORY_EXTENSION_SKILL_PATHS
    }

    view_rows: dict[str, list[str]] = {}
    for cells in main_table[1:]:
        if len(cells) != len(PLATFORM_VIEW_MAIN_HEADER) or not cells[0]:
            errors.append(f"skill platform view row malformed: {cells}")
            continue
        if cells[0] in view_rows:
            errors.append(f"skill platform view row duplicated: {cells[0]}")
        view_rows[cells[0]] = cells
    for name in sorted(canonical_skills - set(view_rows)):
        errors.append(f"skill platform view row missing: {name}")
    for name in sorted(set(view_rows) - canonical_skills):
        errors.append(f"skill platform view row unexpected: {name}")
    for name, cells in view_rows.items():
        if len(cells) == len(PLATFORM_VIEW_MAIN_HEADER) and any(
            cells[PLATFORM_VIEW_MAIN_HEADER.index(host)] != "unsupported"
            for host in ("MiMo Code", "Other harnesses (unsupported)")
        ):
            errors.append(f"unsupported harness claim in skill platform view: {name}")

    map_rows: dict[str, list[str]] = {}
    for cells in map_table[1:]:
        if len(cells) != len(PLATFORM_VIEW_MAP_HEADER) or not cells[0]:
            errors.append(f"skill platform view map row malformed: {cells}")
            continue
        map_rows[cells[0]] = cells
    for name in sorted(canonical_skills - set(map_rows)):
        errors.append(f"skill platform view map row missing: {name}")
    for name in sorted(set(map_rows) - canonical_skills):
        errors.append(f"skill platform view map row unexpected: {name}")

    for name in sorted(set(view_rows) & set(map_rows) & canonical_skills):
        governing_titles: list[str] = []
        for fragment in map_rows[name][1].split(PLATFORM_VIEW_FRAGMENT_SEPARATOR):
            fragment = _normalize_claim(fragment)
            if not fragment:
                continue
            if fragment not in capability_by_title:
                errors.append(
                    f"skill platform view map row not found in support matrix: {name}: {fragment}"
                )
            else:
                governing_titles.append(fragment)
        allowed_capability_text = " ".join(capability_by_title[title] for title in governing_titles)

        scoped_allowed_text = {
            host: " ".join(claims.get(title, "") for title in governing_titles)
            for host, claims in scoped_capability_by_title.items()
        }

        os_allowed = [
            os_row_text[title]
            for title in PLATFORM_VIEW_SHARED_OS_ROWS
            if title in os_row_text
        ]
        for title, scoped in PLATFORM_VIEW_SKILL_SCOPED_OS_ROWS.items():
            if name in scoped and title in os_row_text:
                os_allowed.append(os_row_text[title])
        os_allowed_text = " ".join(os_allowed)

        for column, cell in enumerate(view_rows[name][1:], start=1):
            is_os_column = column > len(PLATFORM_VIEW_MAIN_HEADER) - 4
            allowed_text = os_allowed_text if is_os_column else allowed_capability_text
            host = PLATFORM_VIEW_MAIN_HEADER[column]
            if host in scoped_allowed_text:
                allowed_text = scoped_allowed_text[host]
            for fragment in cell.split(PLATFORM_VIEW_FRAGMENT_SEPARATOR):
                fragment = _normalize_claim(fragment)
                if not fragment:
                    continue
                generic_scoped_support = host in scoped_allowed_text and fragment.lower() == "supported"
                if fragment.lower() in PLATFORM_VIEW_STATUS_VOCABULARY and not generic_scoped_support:
                    continue
                if generic_scoped_support or fragment not in allowed_text:
                    errors.append(
                        "skill platform view claim not derived from its governing rows: "
                        f"{name}: {fragment} (column: {PLATFORM_VIEW_MAIN_HEADER[column]})"
                    )
    return errors

def check_invocation_axis(root: Path) -> list[str]:
    """Require the invocation class for every canonical skill.

    Every package declares the class in SKILL.md frontmatter. Values
    outside the docs/skill-standard.md enum fail closed.
    """
    errors: list[str] = []
    for relative in sorted(INSTALLABLE_SKILL_PATHS | REPOSITORY_EXTENSION_SKILL_PATHS):
        skill_path = root / relative
        if not skill_path.is_file():
            continue
        try:
            text = skill_path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            errors.append(f"cannot read skill frontmatter {relative}: {exc}")
            continue
        try:
            parsed = parse_skill_frontmatter(text)
        except SkillFrontmatterError:
            continue
        declared = parsed.get("invocation")
        if declared is None:
            errors.append(f"skill invocation declaration missing: {relative}")
        elif declared not in INVOCATION_CLASSES:
            errors.append(f"skill invocation enum invalid: {relative}: {declared}")
    return errors


SETUP_RUNTIME_FLOOR_PATTERN = re.compile(
    r"(?i)(?:\b(?:python|node(?:\.js)?|git|chromium|chrome|treehouse|gh-axi|lavish-axi|bun|npm)\b"
    r"[^\n]{0,40}\d+(?:\.\d+)*|\d+\.\d+\+?|最低版本|no external runtime dependency|"
    r"no external dependency|no runtime dependency|instruction-only|standard library only|标准库|\bnone\b)"
)
SETUP_VERIFY_PATTERN = re.compile(
    r"(?i)(?:--version|--check|--help|command -v|doctor|smoke|verif(?:y|ication)|检测命令|验证)"
)
NON_PYTHON_SCRIPT_SUFFIXES = frozenset({".mjs", ".cjs", ".js", ".sh"})
INSTRUCTION_ONLY_SETUP_PACKAGES = frozenset({"super-agent-cast", "super-margin-sieve", "super-frontend-design", "super-i-have-adhd", "super-sounding-line"})
EXTERNAL_SETUP_PACKAGES = frozenset({
    "super-arch-doc", "super-archify", "super-azhou-doctor", "super-azhou-info",
    "super-azhou-setup", "super-azhou-verify", "super-brainstorming", "super-diagram-design",
    "super-excalidraw-diagram", "super-gh-axi", "super-imagegen", "super-ink-scale", "super-lavish",
    "super-rederive", "super-repo-pedant",
})
SETUP_EXTERNAL_FLOOR = re.compile(
    r"(?i)\b(?:python|node(?:\.js)?|git|chromium|chrome|treehouse|gh-axi|lavish-axi|bun|npm)"
    r"[^\n]{0,80}\d+(?:\.\d+)*"
)
SETUP_VERIFY_EXECUTABLES = frozenset({"python", "python3", "node", "git", "npx", "npm", "treehouse"})
SETUP_VERIFY_OPTIONS = frozenset({"-v", "-V", "-h", "--version", "--check", "--help"})
SETUP_VERIFY_SUBCOMMANDS = frozenset({"doctor", "verify", "check", "info", "version", "setup"})
SETUP_COMMAND_SPAN = re.compile(r"`([^`\n]+)`")


SCRIPT_OPERAND = re.compile(r"""[./"'$(<>*~]""")


SHELL_OPERATOR_TABLE = {
    3: (";;&", "<<-", "<<<"),
    2: (";;", ";&", "||", "&&", "|&", ">>", "<<", "<>", ">|", "<&", ">&"),
    1: (";", "|", "&", "(", ")", "<", ">"),
}
SHELL_REDIRECTION_OPERATORS = frozenset({"<", ">", "<<", "<<-", "<<<", ">>", "<>", ">|", "<&", ">&"})
SHELL_ASSIGNMENT_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def _shell_lex(command: str) -> list[tuple[str, str, int | None]]:
    tokens: list[tuple[str, str, int | None]] = []
    index = 0
    size = len(command)
    while index < size:
        char = command[index]
        if char in " \t\n":
            index += 1
            continue
        if char == "#":
            break
        operator = next(
            (chunk for length in (3, 2, 1) if (chunk := command[index:index + length]) in SHELL_OPERATOR_TABLE[length]),
            None,
        )
        if operator is not None:
            tokens.append(("operator", operator, None))
            index += len(operator)
            continue
        if char in "0123456789":
            probe = index
            while probe < size and command[probe] in "0123456789":
                probe += 1
            if probe < size and command[probe] in "<>":
                tokens.append(("io_number", command[index:probe], None))
                index = probe
                continue
        word: list[str] = []
        saw_quoting = False
        assign_at: int | None = None
        while index < size:
            char = command[index]
            if char in " \t\n" or char in ";|&()<>":
                break
            if char == "\\":
                saw_quoting = True
                if index + 1 < size:
                    word.append(command[index + 1])
                    index += 2
                else:
                    index += 1
                continue
            if char == "'":
                saw_quoting = True
                close = command.find("'", index + 1)
                if close == -1:
                    segment = command[index + 1:]
                    word.extend(segment)
                    index = size
                    continue
                word.extend(command[index + 1:close])
                index = close + 1
                continue
            if char == '"':
                saw_quoting = True
                index += 1
                while index < size:
                    inner = command[index]
                    if inner == "\\" and index + 1 < size and command[index + 1] in "\"\\$`":
                        word.append(command[index + 1])
                        index += 2
                    elif inner == '"':
                        index += 1
                        break
                    else:
                        word.append(inner)
                        index += 1
                    continue
                continue
            if char == "=" and not saw_quoting and assign_at is None:
                if SHELL_ASSIGNMENT_NAME.fullmatch("".join(word)):
                    assign_at = len(word)
            word.append(char)
            index += 1
        tokens.append(("word", "".join(word), assign_at))
    return tokens


def _shell_tokens(command: str) -> list[list[str]]:
    argvs: list[list[str]] = []
    argv: list[str] = []
    prefix_open = True
    skip_redirect_target = False
    for kind, text, assign_at in _shell_lex(command):
        if skip_redirect_target:
            skip_redirect_target = False
            continue
        if kind == "operator":
            if text in SHELL_REDIRECTION_OPERATORS:
                skip_redirect_target = True
                continue
            if argv:
                argvs.append(argv)
                argv = []
            prefix_open = True
            continue
        if kind == "io_number":
            continue
        if prefix_open and assign_at is not None:
            continue
        argv.append(text)
        prefix_open = False
    if argv:
        argvs.append(argv)
    return argvs


def _requests_verification(arguments: list[str]) -> bool:
    subcommand_slot_open = True
    options_terminated = False
    for token in arguments:
        if options_terminated:
            continue
        if token == "--":
            options_terminated = True
            continue
        if token.startswith("-"):
            if token in SETUP_VERIFY_OPTIONS:
                return True
            continue
        if subcommand_slot_open:
            if token in SETUP_VERIFY_SUBCOMMANDS:
                return True
            if not SCRIPT_OPERAND.search(token):
                subcommand_slot_open = False
    return False


def _declares_verification_command(text: str) -> bool:
    candidates = [line.strip() for line in text.splitlines()]
    candidates.extend(match.group(1) for match in SETUP_COMMAND_SPAN.finditer(text))
    for candidate in candidates:
        for argv in _shell_tokens(candidate):
            if argv[0] == "command" and argv[1:2] == ["-v"] and len(argv) > 2:
                return True
            if argv[0] in SETUP_VERIFY_EXECUTABLES and _requests_verification(argv[1:]):
                return True
    return False


HISTORY_CONTRACTS = {
    "super-arch-doc": (
        r"提取观察", r"原始对话[^\n]+不入 Git", r"\| 案例 \| 机制 \| 状态 \|", r"不直接改 live 文件",
    ),
    "super-excalidraw-diagram": (
        r"可比较运行至少记录", r"原始对话[^\n]+留在 Git 外", r"观察分类为一个机制",
    ),
    "super-repo-pedant": (
        r"collect comparable runs", r"keep raw conversations[^\n]+out of Git",
        r"convert only reviewed evidence into typed", r"ordinary mechanisms need two independent failing sessions",
    ),
    "super-session-insights": (
        r"explicitly supply a previous structured reflection", r"never opens a path named by the result",
        r"if the old report is missing, record the user's correction", r"requires its own authorization[^\n]+promotion contract",
    ),
}
PROMOTION_CONTRACT_PACKAGES = frozenset({"super-excalidraw-diagram"})
PROMOTION_PLACEHOLDER_PATTERN = re.compile(
    r"(?i)待补|待定|稍后|tbd|todo|to be (?:determined|done|written|filled)|placeholder"
)
PROMOTION_LEAD_IN_PATTERN = re.compile(r"(?m)^形成候选前必须[^\n]*$")
MARKDOWN_EMPHASIS_PATTERN = re.compile(r"[`*_~]+")
EXCALIDRAW_CONTRACT_LINK_PATTERN = re.compile(r"\[[^\]]*\]\(evolution-contract\.md\)")
EXCALIDRAW_CONTRACT_TARGET = "evolution-contract.md"


def _excalidraw_promotion_satisfied(body: str, references_dir: Path) -> bool:
    rendered = MARKDOWN_EMPHASIS_PATTERN.sub("", body)
    for lead in PROMOTION_LEAD_IN_PATTERN.finditer(rendered):
        item_match = re.match(r"(?:[ \t]*\n)*[ \t]*1\.\s+([^\n]*)", rendered[lead.end():])
        if item_match is None:
            continue
        item = MARKDOWN_EMPHASIS_PATTERN.sub("", item_match.group(1)).strip()
        if len(item) >= 8 and PROMOTION_PLACEHOLDER_PATTERN.search(item) is None:
            return True
    if (
        EXCALIDRAW_CONTRACT_LINK_PATTERN.search(body)
        and (references_dir / EXCALIDRAW_CONTRACT_TARGET).is_file()
    ):
        return True
    return False
CLAUSE_SPLIT_PATTERN = re.compile(r"(?:[;；。]|\.(?=\s|$))")
NON_INVOKING_PROHIBITION_PATTERN = re.compile(
    r"(?i)(?:\b(?:do\s+not|don't|never|must\s+not|should\s+not|shouldn't|cannot|can't|avoid|"
    r"forbid(?:s)?|prohibit(?:s)?|refuse(?:s)?\s+to)\s+(?:(?:directly|ever)\s+)?"
    r"(?:invoke|invoking|call|calling|run|running|chain(?:ing)?(?:\s+into)?|trigger|triggering|"
    r"delegate(?:ing)?(?:\s+to)?|use|using|load|loading|activate|activating|hand\s+off\s+to)"
    r"(?:\s+(?:or|nor)\s+(?:invoke|invoking|call|calling|run|running|chain(?:ing)?(?:\s+into)?|"
    r"trigger|triggering|delegate(?:ing)?(?:\s+to)?|use|using))?\b|"
    r"(?:不得|不要|不可|不应|禁止|不|切勿|避免|拒绝)\s*(?:直接)?(?:调用|触发|链入|委派|运行|执行|启用|转交))"
)
TAIL_TOKEN_PATTERN = re.compile(
    r"\s+|[`'\"「」《》,，、/]|[A-Za-z0-9_-]+|[^\s`'\"「」《》,，、/A-Za-z0-9_-]+"
)
EXEMPT_TAIL_FILLERS = frozenset(
    {"the", "a", "an", "any", "other", "another", "sibling", "skill", "orchestrator", "技能", "编排器"}
)
EXEMPT_TAIL_CONNECTORS = frozenset({",", "，", "、", "/", "or", "nor", "and", "或", "和", "以及"})
EXEMPT_TAIL_WRAPPERS = frozenset({"`", "'", '"', "「", "」", "《", "》"})
TARGET_IDENTIFIER_PATTERN = re.compile(r"^[A-Za-z0-9_-]+$")
NON_INVOKING_PREFIX_BOUNDARY_PATTERN = re.compile(
    r"(?i)(?:\b(?:belongs?\s+to|owned\s+by|outside\s+(?:this|its|the)\s+scope)\b|(?:属于|归属))"
)
STANDALONE_SUBJECT_PREFIX_PATTERN = re.compile(r"^[\s\-*+>•`'\"/「」《》]*$")
NON_INVOKING_SUFFIX_BOUNDARY_PATTERN = re.compile(
    r"(?i)^[\s`'\"」》]*(?:\b(?:stays?\s+outside|is\s+out\s+of\s+scope)\b|(?:超出本技能范围|不在本技能范围内))"
)
PROHIBITION_SUBJECT_PREFIX_PATTERN = re.compile(
    r"(?i)^[\s\-*+>•`'\"/「」《》]*(?:(?:this\s+(?:skill|workflow|discipline|guide)|"
    r"the\s+(?:skill|workflow)|it|you|agents?|models?|本技能|此技能|该技能|当前技能)"
    r"(?:\s+(?:must|should|shall|may|can|will))?\s*)?$"
)
CONDITIONAL_EXCEPTION_SUFFIX_PATTERN = re.compile(
    r"(?i)(?:\b(?:unless|except(?:\s+when|\s+if)?|until|before|without|otherwise)\b|"
    r"(?:除非|否则|就无法|就不能|才能|才行|才可|方可|之前|再继续))"
)
BOUNDARY_PREFIX_DISQUALIFIER_PATTERN = re.compile(
    r"(?i)(?:\b(?:do\s+not|don't|does\s+not|doesn't|did\s+not|didn't|never|not|no|"
    r"cannot|can't|must\s+not|mustn't|should\s+not|shouldn't|without|if|unless|whether)\b|"
    r"(?:不要|不得|不可|不应|不能|非|不|不是|并非|如果|若|除非))"
)


def _is_exempt_target_tail(tail: str) -> bool:
    """Return True when tail only lists exempt target identifiers and connectors."""
    tokens = [
        tok
        for tok in TAIL_TOKEN_PATTERN.findall(tail)
        if not tok.isspace() and tok not in EXEMPT_TAIL_WRAPPERS
    ]
    index = 0
    count = len(tokens)
    while index < count and tokens[index].lower() in EXEMPT_TAIL_FILLERS:
        index += 1
    while index < count:
        if not TARGET_IDENTIFIER_PATTERN.fullmatch(tokens[index]):
            return False
        index += 1
        saw_connector = False
        while index < count and tokens[index].lower() in EXEMPT_TAIL_CONNECTORS:
            saw_connector = True
            index += 1
        if not saw_connector:
            return False
        while index < count and tokens[index].lower() in EXEMPT_TAIL_FILLERS:
            index += 1
    return True


def _is_non_invoking_orchestrator_mention(clause: str, match_start: int, match_end: int) -> bool:
    """Return True when an orchestrator mention is purely prohibitive or a scope boundary."""
    prefix = clause[:match_start]
    suffix = clause[match_end:]
    prohibitions = list(NON_INVOKING_PROHIBITION_PATTERN.finditer(prefix))
    if prohibitions:
        match = prohibitions[-1]
        if (
            PROHIBITION_SUBJECT_PREFIX_PATTERN.fullmatch(prefix[:match.start()])
            and _is_exempt_target_tail(prefix[match.end():])
            and not CONDITIONAL_EXCEPTION_SUFFIX_PATTERN.search(suffix)
        ):
            return True
    boundaries = list(NON_INVOKING_PREFIX_BOUNDARY_PATTERN.finditer(prefix))
    if boundaries:
        match = boundaries[-1]
        if (
            not BOUNDARY_PREFIX_DISQUALIFIER_PATTERN.search(prefix[:match.start()])
            and _is_exempt_target_tail(prefix[match.end():])
            and not CONDITIONAL_EXCEPTION_SUFFIX_PATTERN.search(suffix)
        ):
            return True
    if (
        STANDALONE_SUBJECT_PREFIX_PATTERN.fullmatch(prefix)
        and NON_INVOKING_SUFFIX_BOUNDARY_PATTERN.match(suffix)
        and not CONDITIONAL_EXCEPTION_SUFFIX_PATTERN.search(suffix)
    ):
        return True
    return False


def check_invocation_composition_law(root: Path) -> list[str]:
    """Enforce the skill-standard invocation composition rules across SKILL.md bodies."""
    errors: list[str] = []
    invocations: dict[str, str] = {}
    bodies: dict[str, tuple[str, str]] = {}
    for relative in sorted(INSTALLABLE_SKILL_PATHS | REPOSITORY_EXTENSION_SKILL_PATHS):
        skill_path = root / relative
        if not skill_path.is_file():
            continue
        try:
            text = skill_path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        try:
            parsed = parse_skill_frontmatter(text)
        except SkillFrontmatterError:
            continue
        declared = parsed.get("invocation")
        if not isinstance(declared, str) or declared not in INVOCATION_CLASSES:
            continue
        name = PurePosixPath(relative).parent.name
        invocations[name] = declared
        match = SKILL_FRONTMATTER_PATTERN.match(text)
        body = text[match.end():] if match is not None else text
        bodies[name] = (relative, body)

    orchestrators = sorted(
        name for name, cls in invocations.items() if cls == "user-invoked orchestrator"
    )
    if not orchestrators:
        return errors
    orchestrator_pattern = re.compile(
        r"(?<![A-Za-z0-9_-])("
        + "|".join(re.escape(name) for name in orchestrators)
        + r")(?![A-Za-z0-9_-])"
    )
    for name, (relative, body) in bodies.items():
        cls = invocations[name]
        if name == "super-ask-azhou" or cls not in {"user-invoked orchestrator", "model-invoked discipline"}:
            continue
        referenced: set[str] = set()
        for line in body.splitlines():
            for clause in CLAUSE_SPLIT_PATTERN.split(line):
                for hit in orchestrator_pattern.finditer(clause):
                    target_name = hit.group(1)
                    if target_name == name:
                        continue
                    if _is_non_invoking_orchestrator_mention(clause, hit.start(), hit.end()):
                        continue
                    referenced.add(target_name)
        for target_name in sorted(referenced):
            errors.append(
                f"invocation composition violation ({cls} -> user-invoked orchestrator): {relative}: {target_name}"
            )
    return errors


def check_skill_setup_contract(root: Path) -> list[str]:
    """Require non-Python runtime scripts to declare setup.md and validate setup/evolution floors."""
    errors: list[str] = []
    for relative in sorted(INSTALLABLE_SKILL_PATHS | REPOSITORY_EXTENSION_SKILL_PATHS):
        pkg_dir = root / PurePosixPath(relative).parent
        if not pkg_dir.is_dir():
            continue
        scripts_dir = pkg_dir / "scripts"
        has_non_python_script = scripts_dir.is_dir() and any(
            candidate.is_file() and candidate.suffix.lower() in NON_PYTHON_SCRIPT_SUFFIXES
            for candidate in scripts_dir.rglob("*")
        )
        setup_path = pkg_dir / "references" / "setup.md"
        package = pkg_dir.name
        if package in EXTERNAL_SETUP_PACKAGES | INSTRUCTION_ONLY_SETUP_PACKAGES and not setup_path.is_file():
            errors.append(f"skill requires references/setup.md: {relative}")
        if setup_path.is_file() and package not in EXTERNAL_SETUP_PACKAGES | INSTRUCTION_ONLY_SETUP_PACKAGES:
            errors.append(f"skill setup classification missing: {relative}")
        if has_non_python_script and not setup_path.is_file():
            errors.append(
                f"skill with non-Python runtime scripts requires references/setup.md: {relative}"
            )
        if setup_path.is_file():
            try:
                setup_text = setup_path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError) as exc:
                errors.append(f"cannot read skill setup reference {relative}: {exc}")
            else:
                setup_rel = setup_path.relative_to(root).as_posix()
                if not setup_text.strip():
                    errors.append(f"skill setup reference is empty: {setup_rel}")
                else:
                    if not SETUP_RUNTIME_FLOOR_PATTERN.search(setup_text):
                        errors.append(
                            f"skill setup reference missing runtime floor or dependency statement: {setup_rel}"
                        )
                    if not SETUP_VERIFY_PATTERN.search(setup_text):
                        errors.append(
                            f"skill setup reference missing verification or smoke check guidance: {setup_rel}"
                        )
                    if package in EXTERNAL_SETUP_PACKAGES:
                        if not SETUP_EXTERNAL_FLOOR.search(setup_text):
                            errors.append(f"skill setup reference missing an external runtime version: {setup_rel}")
                        if not _declares_verification_command(setup_text):
                            errors.append(f"skill setup reference missing a verification command: {setup_rel}")
                    if package in INSTRUCTION_ONLY_SETUP_PACKAGES:
                        if not re.search(r"(?i)verification equals loading", setup_text):
                            errors.append(f"instruction-only setup missing loading verification: {setup_rel}")
                        if not re.search(r"(?i)instruction-only", setup_text) or not re.search(
                            r"(?i)(?:no|zero)[^\n.]{0,40}runtime dependency", setup_text
                        ):
                            errors.append(f"instruction-only setup missing dependency boundary: {setup_rel}")
        history_path = pkg_dir / "references" / "history-evolution.md"
        if package in HISTORY_CONTRACTS and not history_path.is_file():
            errors.append(f"skill requires references/history-evolution.md: {relative}")
        if history_path.is_file() and package not in HISTORY_CONTRACTS:
            errors.append(f"skill history-evolution contract is not registered: {relative}")
        if history_path.is_file():
            try:
                history_text = history_path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError) as exc:
                errors.append(f"cannot read history-evolution reference {relative}: {exc}")
            else:
                if not history_text.strip():
                    errors.append(
                        f"skill history-evolution reference is empty: {history_path.relative_to(root).as_posix()}"
                    )
                history_body = _markdown_effective(history_text)
                for label, pattern in zip(("evidence", "privacy", "failure", "promotion"), HISTORY_CONTRACTS.get(package, ())):
                    if not re.search(pattern, history_body, re.IGNORECASE | re.DOTALL):
                        errors.append(f"skill history-evolution missing {label} boundary: {history_path.relative_to(root).as_posix()}")
                if package in PROMOTION_CONTRACT_PACKAGES and not _excalidraw_promotion_satisfied(
                    history_body, history_path.parent
                ):
                    errors.append(f"skill history-evolution missing promotion boundary: {history_path.relative_to(root).as_posix()}")
    return errors


FIDELITY_CLASSES = ("original", "faithful", "adapted")
FIDELITY_DECLARATION_PATTERN = re.compile(r"^Classification: `(?P<value>[^`]+)`", re.MULTILINE)

RENAMED_AWAY_SKILLS = {
    "repo-pedant": "super-repo-pedant",
    "lavish": "super-lavish",
    "llm-wiki": "super-llm-wiki",
    "arch-doc": "super-arch-doc",
    "archify": "super-archify",
    "asd-ste100": "super-asd-ste100",
    "ask-azhou": "super-ask-azhou",
    "azhou-doctor": "super-azhou-doctor",
    "azhou-info": "super-azhou-info",
    "azhou-setup": "super-azhou-setup",
    "azhou-verify": "super-azhou-verify",
    "diagram-design": "super-diagram-design",
    "eli5": "super-eli5",
    "excalidraw-diagram": "super-excalidraw-diagram",
    "gh-axi": "super-gh-axi",
    "session-insights": "super-session-insights",
    "brainstorming": "super-brainstorming",
}

RESIDUE_COMPATIBILITY_TRIGGER_PATHS = {
    relative for relative in INSTALLABLE_SKILL_PATHS | REPOSITORY_EXTENSION_SKILL_PATHS
}
RESIDUE_MIGRATION_SOURCE_PATHS = {
    ".gitignore",
    "scripts/azhou_hub.py",
    "scripts/check_repository.py",
    "docs/skill-standard.md",
    "skills/super-repo-pedant/scripts/migrate_state.py",
}
RESIDUE_PROVENANCE_PATH_PATTERNS = (
    re.compile(r"^skills/[^/]+/references/(provenance|upstream-compatibility|neat-freak-compatibility)\.md$"),
    re.compile(r"^skills/[^/]+/THIRD_PARTY_LICENSES\.md$"),
    re.compile(r"^skills/super-brainstorming/visual-companion\.md$"),
    re.compile(r"^THIRD_PARTY_NOTICES\.md$"),
    re.compile(r"^tests/archify-vendor-manifest\.json$"),
)
RESIDUE_COMPATIBILITY_COVERAGE_PATTERNS = (
    re.compile(r"^skills/[^/]+/scripts/[^/]+\.py$"),
    re.compile(r"^skills/[^/]+/assets/"),
    re.compile(r"^skills/[^/]+/references/[^/]+\.md$"),
    re.compile(r"^tests/[^/]+\.py$"),
    re.compile(r"^benchmarks/[^/]+/(trigger-cases\.json|results\.tsv|README\.md)$"),
    re.compile(r"^benchmarks/[^/]+/(cases|protocol|history|fixtures|results)/"),
)
RESIDUE_HISTORY_PREFIXES = (
    "docs/research/",
    "docs/specs/",
    "evidence/",
)
RESIDUE_HISTORY_FILES = {
    "AGENTS.md",
    "CHANGELOG.md",
    "done-archive.md",
    "note-archive.md",
}


def _residue_allowed(relative: str) -> bool:
    if relative in RESIDUE_COMPATIBILITY_TRIGGER_PATHS | RESIDUE_MIGRATION_SOURCE_PATHS | RESIDUE_HISTORY_FILES:
        return True
    if relative.startswith(RESIDUE_HISTORY_PREFIXES + VENDORED_SKILL_SUBTREES):
        return True
    return any(
        pattern.search(relative)
        for pattern in RESIDUE_PROVENANCE_PATH_PATTERNS + RESIDUE_COMPATIBILITY_COVERAGE_PATTERNS
    )


def check_fidelity_axis(root: Path) -> list[str]:
    """Require the super- brand prefix and a recorded fidelity classification.

    Skill-standard §2.3: every canonical package carries the `super-` brand
    prefix. Fidelity no longer selects the package name. Packages are
    discovered from ``<root>/skills/*/SKILL.md``. Each skill declares its own
    `Classification: `<value>`` line in references/provenance.md. A skill
    without a declared classification fails closed.
    """
    errors: list[str] = []
    discovered = {
        path.relative_to(root).as_posix()
        for path in (root / "skills").glob("*/SKILL.md")
        if path.is_file()
    }
    for relative in sorted(discovered):
        package = PurePosixPath(relative).parent.name
        if not package.startswith("super-"):
            errors.append(f"canonical package missing super- brand prefix: {relative}")
            continue
        provenance = root / PurePosixPath(relative).parent / "references" / "provenance.md"
        try:
            text = provenance.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            text = ""
        match = FIDELITY_DECLARATION_PATTERN.search(text)
        if match is None:
            errors.append(f"skill fidelity classification missing: {relative}")
            continue
        declared = match.group("value")
        if declared not in FIDELITY_CLASSES:
            errors.append(f"skill fidelity classification enum invalid: {relative}: {declared}")
    return errors


def check_azhou_description_brand(root: Path) -> list[str]:
    """Require the uniform Azhou brand keyword in every skill description.

    Incidental substrings such as a package name or product name are not a
    brand marker. Each description must open with `Azhou skill.`.
    """
    errors: list[str] = []
    discovered = {
        path.relative_to(root).as_posix()
        for path in (root / "skills").glob("*/SKILL.md")
        if path.is_file()
    }
    for relative in sorted(discovered):
        try:
            text = (root / relative).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            errors.append(f"cannot read skill frontmatter {relative}")
            continue
        try:
            parsed = parse_skill_frontmatter(text)
        except SkillFrontmatterError:
            continue
        description = parsed.get("description")
        if not isinstance(description, str):
            errors.append(f"skill description missing: {relative}")
            continue
        if not description.startswith("Azhou skill."):
            errors.append(f"skill description missing Azhou brand keyword: {relative}")
    return errors


RESIDUE_EXEMPT_LITERALS = {
    "skills/super-archify/bin/preview.mjs": ("const cliPath = path.join(here, 'archify.mjs');",),
    "skills/super-archify/scripts/update-contract.mjs": ("export const SKILL_ID = 'archify';",),
    "skills/super-archify/skill-release.json": ('"skillId": "archify"',),
    "skills/super-archify/bin/archify.mjs": (
        "Use: archify patch explainer ",
        "archify code-analysis commands: prepare, serve, check, task, verify-change, drift, verify-drift, import-review.",
    ),
}


def check_rename_residue(files: list[Path], root: Path) -> list[str]:
    """Fail when a renamed-away canonical name leaks outside allowed surfaces."""
    errors: list[str] = []
    for path in files:
        relative = path.relative_to(root).as_posix()
        if _residue_allowed(relative):
            continue
        try:
            data = path.read_bytes()
        except OSError:
            continue
        if b"\0" in data[:8192]:
            continue
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            continue
        candidate_text = text
        for literal in RESIDUE_EXEMPT_LITERALS.get(relative, ()):
            candidate_text = candidate_text.replace(literal, "")
        for old_name, new_name in sorted(RENAMED_AWAY_SKILLS.items()):
            token = re.compile(rf"(?<![\w./-]){re.escape(old_name)}(?![\w-])")
            if token.search(candidate_text):
                errors.append(f"rename residue outside allowed surfaces: {relative}: {old_name} -> {new_name}")
    return errors


def check_skill_brand_contract(root: Path) -> list[str]:
    """Enforce the shared display identity in every SKILL.md without homogenizing domain stages."""
    expected = INSTALLABLE_SKILL_PATHS | REPOSITORY_EXTENSION_SKILL_PATHS
    contracted = set(SKILL_BRAND_CONTRACTS)
    errors = [f"skill brand contract missing: {path}" for path in sorted(expected - contracted)]
    errors.extend(f"unexpected skill brand contract: {path}" for path in sorted(contracted - expected))

    for relative, contract in sorted(SKILL_BRAND_CONTRACTS.items()):
        skill_path = root / relative
        if not skill_path.is_file():
            continue
        try:
            skill = skill_path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            errors.append(f"cannot read skill brand surface {relative}: {exc}")
            continue

        combined = skill
        brand_relative = contract.get("brand_path")
        unexpected_brand = skill_path.parent / "references" / "brand-layer.md"
        if not brand_relative and (unexpected_brand.exists() or "references/brand-layer.md" in skill):
            errors.append(f"skill brand layer is not registered: {relative}")
        if brand_relative:
            if not re.search(r"\[[^\]]*\]\(references/brand-layer\.md\)", _markdown_effective(skill)):
                errors.append(f"skill brand layer is not linked from: {relative}")
            brand_path = root / brand_relative
            if not brand_path.is_file():
                errors.append(f"skill brand layer missing: {brand_relative}")
                continue
            try:
                brand = brand_path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError) as exc:
                errors.append(f"cannot read skill brand layer {brand_relative}: {exc}")
                continue
            combined += "\n" + brand
            if contract["startup"] not in brand:
                errors.append(f"skill brand startup drift: {brand_relative}")

        display_name = contract["display_name"]
        if f"🦊 阿舟 · {display_name}" not in skill:
            errors.append(f"skill brand identity missing: {relative}")
        if contract["motto"] not in skill:
            errors.append(f"skill brand motto missing: {relative}")
        if contract["startup"] not in combined:
            errors.append(f"skill brand startup drift: {relative}")

        for marker, label in (
            ("✅ 验证通过", "success marker"),
            ("❌ 验证失败", "failure marker"),
            ("🔒 阿舟暂停这一项", "hold marker"),
        ):
            if marker not in combined:
                errors.append(f"skill brand {label} missing: {relative}")
        if "Emoji" not in combined:
            errors.append(f"skill brand emoji boundary missing: {relative}")
        if not any(marker in combined for marker in ("原始证据", "raw evidence")):
            errors.append(f"skill brand raw-evidence boundary missing: {relative}")
        if not any(marker in combined for marker in ("host 不支持 Unicode", "Host 不支持 Unicode", "A host without Unicode")):
            errors.append(f"skill brand Unicode fallback missing: {relative}")
    return errors


MEMORY_CREDIT_FORMAT = "🧠 From <store> memory（<source>）— <content>"
CHAT_PRESENTATION_MARKER = "聊天展示层（S1）"


def peel_chat_presentation(line: str) -> str:
    """Strip the S1 chat skin so the protocol core remains.

    Removes a leading blockquote marker and paired bold markers. An unpaired
    ``**`` leaves the line unchanged so callers can treat it as not peelable.
    """
    text = line.rstrip("\n")
    if text.startswith("> "):
        text = text[2:]
    elif text.startswith(">"):
        text = text[1:]
    if text.count("**") % 2:
        return line.rstrip("\n")
    return text.replace("**", "")


MEMORY_CREDIT_SURFACES = (
    "docs/skill-standard.md",
    "skills/super-repo-pedant/references/brand-layer.md",
)
LEGACY_BROADCAST_PATTERN = re.compile(
    r"(启动|验证通过|验证失败|范围锁定|知识范围锁定|清单完成|影响确认|同步完成|"
    r"采集完成|聚合完成|报告完成|阿舟提醒|阿舟记忆检查)｜"
)
LEGACY_BROADCAST_SCOPES = (
    "skills/",
    "scripts/",
    "tests/",
    "docs/demos/",
    "benchmarks/super-repo-pedant/protocol/",
)
LEGACY_BROADCAST_EXEMPT_PATHS = (
    "scripts/check_repository.py",
)


def check_memory_credit_contract(root: Path) -> list[str]:
    """The memory-attribution protocol stays present on every surface that defines it."""
    errors: list[str] = []
    for relative in MEMORY_CREDIT_SURFACES:
        path = root / relative
        if not path.is_file():
            errors.append(f"memory credit surface missing: {relative}")
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            errors.append(f"cannot read memory credit surface {relative}: {exc}")
            continue
        if MEMORY_CREDIT_FORMAT not in text:
            errors.append(f"memory credit format missing: {relative}")
        if CHAT_PRESENTATION_MARKER in text:
            peelable = False
            for line in text.splitlines():
                if not (line.startswith("> ") and "🧠" in line):
                    continue
                peeled = peel_chat_presentation(line)
                if (
                    peeled.startswith("🧠 From ")
                    and " memory（" in peeled
                    and "—" in peeled
                ):
                    peelable = True
                    break
            if not peelable:
                errors.append(f"chat presentation credit peel missing: {relative}")
    return errors


def check_chat_presentation_examples(root: Path) -> list[str]:
    """S1 examples in the standard must peel back to protocol cores."""
    path = root / "docs/skill-standard.md"
    if not path.is_file():
        return ["chat presentation surface missing: docs/skill-standard.md"]
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        return [f"cannot read chat presentation surface: {exc}"]
    if CHAT_PRESENTATION_MARKER not in text:
        return ["chat presentation marker missing: docs/skill-standard.md"]
    errors: list[str] = []
    samples = [
        (
            "> 🦊 **阿舟 · Azhou Info 启动**（mode=info, scope=checkout）",
            "🦊 阿舟 · Azhou Info 启动（mode=info, scope=checkout）",
        ),
        (
            "> 🧭 **范围锁定**（authority=user invocation, projects=1）",
            "🧭 范围锁定（authority=user invocation, projects=1）",
        ),
        (
            "> ✅ **验证通过**（checks=inventory,tests）",
            "✅ 验证通过（checks=inventory,tests）",
        ),
        (
            "> 🟡 **阿舟提醒** — 需要跑 super-repo-pedant 收尾吗？",
            "🟡 阿舟提醒 — 需要跑 super-repo-pedant 收尾吗？",
        ),
        (
            "> 🧠 **From 阿舟 memory**（execution-protocol）— validator pins stage order",
            "🧠 From 阿舟 memory（execution-protocol）— validator pins stage order",
        ),
    ]
    for decorated, core in samples:
        if decorated not in text:
            errors.append(f"chat presentation sample missing: {decorated}")
        if peel_chat_presentation(decorated) != core:
            errors.append(f"chat presentation peel mismatch: {decorated}")
    return errors


def check_legacy_broadcast_delimiter(files: list[Path], root: Path) -> list[str]:
    """The deprecated pipe delimiter must not reappear in live broadcast surfaces."""
    errors: list[str] = []
    for path in files:
        try:
            relative = path.relative_to(root).as_posix()
        except ValueError:
            continue
        if not relative.startswith(LEGACY_BROADCAST_SCOPES):
            continue
        if relative in LEGACY_BROADCAST_EXEMPT_PATHS:
            continue
        if path.suffix not in {".md", ".py", ".json"}:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        for lineno, line in enumerate(text.splitlines(), 1):
            if LEGACY_BROADCAST_PATTERN.search(line):
                errors.append(f"legacy broadcast delimiter: {relative}:{lineno}")
    return errors


def check_json(files: list[Path], root: Path) -> list[str]:
    errors: list[str] = []
    for path in files:
        if path.suffix != ".json":
            continue
        try:
            json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            errors.append(f"invalid JSON {path.relative_to(root)}: {exc}")
    return errors


def relative_markdown_targets(text: str) -> list[str]:
    targets: list[str] = []
    for match in MARKDOWN_LINK.finditer(_markdown_effective(text)):
        raw = match.group("target").strip("<>")
        parsed = urlsplit(raw)
        if parsed.scheme or raw.startswith("#"):
            continue
        targets.append(unquote(parsed.path))
    return targets


def assembled_exists(root: Path, resolved: Path) -> bool:
    """True when the link lands somewhere the shipped tree would have it.

    The build merges hub-skills/ onto the vendored skills tree, so a target may
    live in either and still resolve for a reader of the built plugin.
    """
    if resolved.exists():
        return True
    try:
        rest = resolved.relative_to((root / OVERLAY_HOME).resolve())
    except ValueError:
        return False
    return (root / OVERLAY_ROOT / rest).exists()


RETIRED_PACKAGE_ROOTS = (
    "packages/agent-orchestration-kit/",
    "packages/codex-startup-animation/",
)


def _historical_citation(relative: str, resolved: Path, root_resolved: Path) -> bool:
    if not relative.startswith("evidence/"):
        return False
    try:
        target = resolved.relative_to(root_resolved).as_posix()
    except ValueError:
        return False
    return any(target.startswith(prefix) for prefix in RETIRED_PACKAGE_ROOTS)


def check_markdown_links(files: list[Path], root: Path) -> list[str]:
    errors: list[str] = []
    root_resolved = root.resolve()
    for path in files:
        if path.suffix.lower() != ".md":
            continue
        relative = path.relative_to(root).as_posix()
        if relative.startswith(VENDORED_ROOTS + VENDORED_SKILL_SUBTREES):
            continue
        if relative.startswith(OVERLAY_ROOT):
            base = root / OVERLAY_HOME / relative[len(OVERLAY_ROOT):]
            link_parent = base.parent
        else:
            link_parent = path.parent
        try:
            targets = relative_markdown_targets(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError) as exc:
            errors.append(f"cannot read Markdown {path.relative_to(root)}: {exc}")
            continue
        for target in targets:
            if not target:
                continue
            if target.startswith("/"):
                errors.append(f"absolute local link in {path.relative_to(root)}: {target}")
                continue
            resolved = (link_parent / target).resolve()
            try:
                resolved.relative_to(root_resolved)
            except ValueError:
                errors.append(f"link escapes repository in {path.relative_to(root)}: {target}")
                continue
            if not assembled_exists(root, resolved):
                if _historical_citation(relative, resolved, root_resolved):
                    continue
                errors.append(f"broken local link in {path.relative_to(root)}: {target}")
    return errors


REFERENCE_DOC_DIRECTORIES = ("docs/",)
REFERENCE_DOC_EXCLUDED_DIRECTORIES = (
    "docs/research/",
    "docs/specs/",
    "docs/demos/",
)
SKILL_REFERENCES_SEGMENT = "/references/"
REFERENCE_SCRIPT_EXCLUDED_SEGMENTS = (
    "/.venv/",
    "/node_modules/",
    "/references/upstream/",
)
REFERENCE_SCRIPT_SPAN = re.compile(
    r"scripts/[\w][\w./-]*\.(?:py|sh|bash|zsh|js|mjs|cjs|ts)"
)


def _reference_script_surface(relative: str) -> bool:
    if not relative.endswith(".md"):
        return False
    if relative.startswith(VENDORED_SKILL_PACKAGES):
        return False
    if any(segment in f"/{relative}" for segment in REFERENCE_SCRIPT_EXCLUDED_SEGMENTS):
        return False
    if relative.startswith(REFERENCE_DOC_DIRECTORIES):
        return not relative.startswith(REFERENCE_DOC_EXCLUDED_DIRECTORIES)
    return relative.startswith("skills/") and SKILL_REFERENCES_SEGMENT in f"/{relative}"


def check_reference_script_paths(files: list[Path], root: Path) -> list[str]:
    """Reference docs may only cite script paths that exist in the repository.

    docs/ pages and skills/<skill>/references/ pages cite executable entry
    points as bare repo-root code spans (`scripts/verify.py`). When a script
    moves or is renamed, those citations silently rot: the super-arch-doc entry
    pointing at a never-existing root verifier and the super-excalidraw-diagram
    script drift were both this mechanism, with no gate covering it. The rule
    stays mechanical to avoid false positives: only a code span whose entire
    content is a `scripts/...` path with an executable suffix is checked, and
    it must resolve at the repository root or - for skill reference pages,
    where a skill cites its own packaged scripts - inside the citing skill's
    directory. Placeholders like `<skill-dir>/scripts/...`, bare `scripts/`
    directory mentions, command spans, and upstream source paths stay out of
    scope.
    """
    errors: list[str] = []
    for path in files:
        relative = path.relative_to(root).as_posix()
        if not _reference_script_surface(relative):
            continue
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeError) as exc:
            errors.append(f"cannot read reference surface {relative}: {exc}")
            continue
        skill_root = None
        if relative.startswith("skills/"):
            skill_root = root / PurePosixPath(*PurePosixPath(relative).parts[:2])
        for line_number, line in enumerate(lines, 1):
            for match in INLINE_CODE_SPAN.finditer(line):
                candidate = match.group(1).strip()
                if ".." in candidate or not REFERENCE_SCRIPT_SPAN.fullmatch(candidate):
                    continue
                if (root / candidate).is_file():
                    continue
                if skill_root is not None and (skill_root / candidate).is_file():
                    continue
                errors.append(
                    f"reference script path missing: {relative}:{line_number}: {candidate}"
                )
    return errors


COMMAND_SURFACE_FILES = ("README.md", "README.zh-CN.md")
COMMAND_SURFACE_DIRECTORIES = ("docs/", "skills/")
COMMAND_SURFACE_EXCLUDED_DIRECTORIES = (
    "docs/research/",
    "docs/specs/",
    "docs/demos/",
)
PYTHON3_TOKEN = re.compile(r"\bpython3\b")


def check_command_surface(files: list[Path], root: Path) -> list[str]:
    """Documentation command surface must not point users at a POSIX-only interpreter."""
    errors: list[str] = []
    for path in files:
        relative = path.relative_to(root).as_posix()
        in_scope = relative in COMMAND_SURFACE_FILES or (
            relative.startswith(COMMAND_SURFACE_DIRECTORIES)
            and not relative.startswith(COMMAND_SURFACE_EXCLUDED_DIRECTORIES)
            and not relative.startswith(VENDORED_SKILL_PACKAGES + VENDORED_SKILL_SUBTREES)
            and "/references/upstream/" not in f"/{relative}"
        )
        if path.suffix.lower() != ".md" or not in_scope:
            continue
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeError) as exc:
            errors.append(f"cannot read command surface {relative}: {exc}")
            continue
        for line_number, line in enumerate(lines, 1):
            if PYTHON3_TOKEN.search(line):
                errors.append(f"POSIX-only interpreter 'python3' in {relative}:{line_number}; use 'python'")
    return errors


def check_action_pins(files: list[Path], root: Path) -> list[str]:
    errors: list[str] = []
    workflow_root = root / ".github" / "workflows"
    for path in files:
        if path.parent != workflow_root or path.suffix not in {".yml", ".yaml"}:
            continue
        text = path.read_text(encoding="utf-8")
        for match in ACTION_USE.finditer(text):
            action = match.group("action")
            if action.startswith("./"):
                continue
            if action.startswith("docker://"):
                if "@sha256:" not in action:
                    errors.append(f"container action is not digest-pinned in {path.relative_to(root)}: {action}")
                continue
            if "@" not in action or not SHA_PIN.fullmatch(action.rsplit("@", 1)[1]):
                errors.append(f"action is not commit-SHA pinned in {path.relative_to(root)}: {action}")
    return errors


def check_public_boundaries(files: list[Path], root: Path) -> list[str]:
    errors: list[str] = []
    for path in files:
        rel = path.relative_to(root).as_posix()
        lowered = rel.lower()
        if lowered.endswith("agents/openai.yaml"):
            errors.append(f"vendor-specific package metadata is forbidden: {rel}")
        if "/history/raw/" in f"/{lowered}" or "/history/local/" in f"/{lowered}":
            errors.append(f"private history surface is public: {rel}")
        try:
            size = path.stat().st_size
        except OSError as exc:
            errors.append(f"cannot stat {rel}: {exc}")
            continue
        if size >= 100_000_000:
            errors.append(f"file exceeds GitHub's 100 MB limit: {rel} ({size} bytes)")
    return errors


PUBLISHED_AZHOU_ASSETS = frozenset(
    "assets/azhou/" + name
    for name in ("LICENSE", "NOTICE.md", "working.png", "wallpaper-scene-q-v3.png",
                 "entry-avatar.png", "app-icon/source.png")
)


def check_private_startup_artwork(root: Path) -> list[str]:
    """Check the index even when a staged file is absent from the worktree."""
    result = subprocess.run(
        [
            "git", "ls-files", "-z", "--cached", "--",
            ":(icase)assets/azhou/",
        ],
        cwd=root,
        check=True,
        capture_output=True,
    )
    paths = sorted(set(result.stdout.decode("utf-8", errors="backslashreplace").split("\0")) - {""})
    return [f"private startup artwork is public: {path}" for path in paths
            if path not in PUBLISHED_AZHOU_ASSETS]


def check_skill_effect_artwork(root: Path) -> list[str]:
    """Require effect artwork for every canonical skill outside the explicit exemption set."""
    errors: list[str] = []
    shared_path = root / FOUNDATION_SHARED_EFFECT_ARTWORK
    if not shared_path.is_file():
        errors.append(f"foundation shared effect artwork missing: {FOUNDATION_SHARED_EFFECT_ARTWORK}")
    canonical_names = {
        PurePosixPath(rel).parent.name
        for rel in INSTALLABLE_SKILL_PATHS | REPOSITORY_EXTENSION_SKILL_PATHS
    }
    for name in sorted(DEFERRED_EFFECT_ARTWORK_SKILLS - canonical_names):
        errors.append(f"deferred effect artwork allowlist names unknown skill: {name}")
    for name in sorted(DEFERRED_EFFECT_ARTWORK_SKILLS & FOUNDATION_SKILL_NAMES):
        errors.append(f"deferred effect artwork allowlist includes Foundation skill: {name}")
    for name in sorted(canonical_names):
        if name in FOUNDATION_SKILL_NAMES:
            continue
        expected = root / "assets" / "skills" / f"{name}-effect.png"
        if name in DEFERRED_EFFECT_ARTWORK_SKILLS:
            if expected.is_file():
                errors.append(f"deferred skill effect artwork now exists; remove from allowlist: {name}")
            continue
        if not expected.is_file():
            errors.append(f"skill effect artwork missing: assets/skills/{name}-effect.png")
    return errors


def check_skill_benchmark_coverage(root: Path) -> list[str]:
    """Require an executable wiring benchmark suite and CI/verify registration for every canonical skill."""
    errors: list[str] = []
    canonical_names = {
        PurePosixPath(rel).parent.name
        for rel in INSTALLABLE_SKILL_PATHS | REPOSITORY_EXTENSION_SKILL_PATHS
    }
    entrypoints: set[str] = set()

    shared_dir = root / FOUNDATION_SHARED_BENCHMARK
    shared_entry = f"{FOUNDATION_SHARED_BENCHMARK}/benchmark.py"
    entrypoints.add(shared_entry)
    for rel in (
        f"{FOUNDATION_SHARED_BENCHMARK}/benchmark.py",
        f"{FOUNDATION_SHARED_BENCHMARK}/manifest.json",
        f"{FOUNDATION_SHARED_BENCHMARK}/README.md",
    ):
        if not (root / rel).is_file():
            errors.append(f"foundation shared benchmark file missing: {rel}")
    manifest_path = shared_dir / "manifest.json"
    if manifest_path.is_file():
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            errors.append(f"unreadable foundation shared benchmark manifest: {exc}")
        else:
            declared = set(manifest.get("skills", []))
            missing_foundation = sorted(FOUNDATION_SKILL_NAMES - declared)
            if missing_foundation:
                errors.append(
                    "foundation shared benchmark manifest omits Foundation skills: "
                    + ", ".join(missing_foundation)
                )

    for name in sorted(canonical_names):
        if name in FOUNDATION_SKILL_NAMES:
            continue
        entry = SPECIAL_BENCHMARK_ENTRYPOINTS.get(name, f"benchmarks/{name}/benchmark.py")
        entrypoints.add(entry)
        if not (root / entry).is_file():
            errors.append(f"skill benchmark entrypoint missing: {entry}")
        if entry == f"benchmarks/{name}/benchmark.py":
            for companion in (f"benchmarks/{name}/manifest.json", f"benchmarks/{name}/README.md"):
                if not (root / companion).is_file():
                    errors.append(f"skill benchmark metadata missing: {companion}")

    verify_path = root / "scripts" / "verify.py"
    if not verify_path.is_file():
        errors.append("scripts/verify.py missing for benchmark registration check")
    else:
        if __name__ == "__main__":
            from verify import benchmark_commands
        else:
            from scripts.verify import benchmark_commands
        registered = [argv[1] for _, argv in benchmark_commands(sys.executable)]
        for entry in sorted(entrypoints - set(registered)):
            errors.append(f"benchmark entrypoint not registered in scripts/verify.py: {entry}")
        for entry in sorted(set(registered) - entrypoints):
            errors.append(f"unexpected benchmark entrypoint registered in scripts/verify.py: {entry}")
        if len(registered) != len(set(registered)):
            errors.append("duplicate benchmark entrypoints registered in scripts/verify.py")

    ci_path = root / ".github" / "workflows" / "ci.yml"
    if not ci_path.is_file():
        errors.append(".github/workflows/ci.yml missing for benchmark registration check")
    else:
        ci_text = ci_path.read_text(encoding="utf-8")
        if "  benchmarks:\n" not in ci_text or "\n  policy:\n" not in ci_text:
            errors.append(".github/workflows/ci.yml missing benchmarks job block")
        else:
            _, tail = ci_text.split("  benchmarks:\n", 1)
            benchmark_job, _ = tail.split("\n  policy:\n", 1)
            if benchmark_job.splitlines().count("      - run: python scripts/verify.py --benchmarks-only") != 1:
                errors.append("ci.yml benchmarks job must run the registered verifier benchmark suites once")

    return errors


def check_runtime_state_contract(files: list[Path], root: Path) -> list[str]:
    errors: list[str] = []
    ignore = root / ".gitignore"
    try:
        ignored = ignore.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        errors.append(f"cannot read .gitignore for runtime-state policy: {exc}")
    else:
        if ".azhou/" not in ignored:
            errors.append("repository .gitignore must contain .azhou/")

    for path in files:
        relative = path.relative_to(root).as_posix()
        if path.suffix != ".py" or not relative.startswith(("scripts/", "skills/")):
            continue
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeError) as exc:
            errors.append(f"cannot inspect runtime-state defaults in {relative}: {exc}")
            continue
        for line_number, line in enumerate(lines, 1):
            for match in RUNTIME_DEFAULT_PATTERN.finditer(line):
                value = match.group("path")
                if value == ".azhou" or value.startswith(".azhou/"):
                    continue
                errors.append(
                    "Azhou runtime state must use .azhou/<skill-name>/ or .azhou/hub/: "
                    f"{relative}:{line_number} defaults to {value}"
                )
    return errors


def check_secret_patterns(files: list[Path], root: Path) -> list[str]:
    """Reject high-confidence credential shapes without printing their values."""
    errors: list[str] = []
    for path in files:
        rel = path.relative_to(root).as_posix()
        try:
            data = path.read_bytes()
        except OSError as exc:
            errors.append(f"cannot scan {rel}: {exc}")
            continue
        if b"\0" in data[:8192]:
            continue
        for label, pattern in SECRET_PATTERNS:
            for match in pattern.finditer(data):
                line = data.count(b"\n", 0, match.start()) + 1
                errors.append(f"secret-like value ({label}) in {rel}:{line}")
    return errors


def check_provenance(root: Path) -> list[str]:
    errors: list[str] = []
    for rel, expected in BASELINE_HASHES.items():
        path = root / rel
        if not path.is_file():
            errors.append(f"neat-freak provenance snapshot missing: {rel}")
            continue
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        if actual != expected:
            errors.append(f"neat-freak provenance snapshot changed: {rel}")

    bundle = root / "skills/super-excalidraw-diagram/references/vendor/excalidraw-all.esm.js"
    if bundle.is_file() and b"Bundled license information" not in bundle.read_bytes():
        errors.append("vendored Excalidraw bundle lost its bundled-license block")
    return errors


def run_checks(root: Path = ROOT) -> list[str]:
    files = public_files(root)
    errors: list[str] = []
    errors.extend(check_required(root))
    errors.extend(check_treehouse_config(root))
    errors.extend(check_integration_provenance_versions(root))
    errors.extend(check_skill_discovery(files, root))
    errors.extend(check_skill_brand_contract(root))
    errors.extend(check_memory_credit_contract(root))
    errors.extend(check_chat_presentation_examples(root))
    errors.extend(check_legacy_broadcast_delimiter(files, root))
    errors.extend(check_router_coverage(root))
    errors.extend(check_router_generated_index(root))
    errors.extend(check_skill_platform_view(root))
    errors.extend(check_invocation_axis(root))
    errors.extend(check_invocation_composition_law(root))
    errors.extend(check_skill_setup_contract(root))
    errors.extend(check_fidelity_axis(root))
    errors.extend(check_skill_frontmatter_yaml(files, root))
    errors.extend(check_skill_frontmatter_name(root))
    errors.extend(check_book_skill_packages(root))
    errors.extend(check_azhou_description_brand(root))
    errors.extend(check_rename_residue(files, root))
    errors.extend(check_json(files, root))
    errors.extend(check_markdown_links(files, root))
    errors.extend(check_reference_script_paths(files, root))
    errors.extend(check_command_surface(files, root))
    errors.extend(check_action_pins(files, root))
    errors.extend(check_public_boundaries(files, root))
    errors.extend(check_private_startup_artwork(root))
    errors.extend(check_skill_effect_artwork(root))
    errors.extend(check_skill_benchmark_coverage(root))
    errors.extend(check_runtime_state_contract(files, root))
    errors.extend(check_secret_patterns(files, root))
    errors.extend(check_provenance(root))
    return errors


def main() -> int:
    errors = run_checks()
    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        print(f"repository policy failed: {len(errors)} error(s)", file=sys.stderr)
        return 1
    print(f"repository policy passed: {len(public_files())} public files checked")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
