#!/usr/bin/env python3
"""Permanent reverse-scan gate for retired Hub surfaces.

The decommission cut retired three objects by physical deletion:
``packages/agent-orchestration-kit/`` (the model router), the legacy
``packages/codex-startup-animation/`` source root, and agent-skin's ZCode
host layer (decision record HUB-RET-001). A clean cut is checked, not
asserted: this gate fails deterministically when a live reference to any
of the three objects re-enters the public repository surface, so a
resurrection cannot ride in silently with an unrelated change. The same
gate covers the Azhou Codex Pet and Hub PDF skill retirements.

Exactly two exemption classes exist (ticket #448, spec #442 hard bar):

1. Frozen identifiers — installed-state/protocol identity strings that
   installed Codex/DSH 0.9.0 migrations depend on keep their historical
   names, together with the one-line provenance comments at those sites.
   They are masked before the token search, so the same words anywhere
   else still fail.
2. Historical original text — evidence receipts, CHANGELOG history and
   the dated record trees (decisions, design, research, specs) are
   immutable records, and the retirement narrative published with the cut
   (README exit statement, historical provenance/support/notices rows) is
   frozen text. Record trees are exempt by prefix; frozen narrative
   fragments are exempt as exact path-scoped literals, so editing the
   wording forces a conscious exemption update instead of silent drift.
"""

from __future__ import annotations

from pathlib import Path
import re
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]

RETIRED_PACKAGE_ROOTS = (
    "packages/azhou-agent-inspector/examples/dsh/",
    "packages/agent-orchestration-kit/",
    "packages/codex-startup-animation/",
    "packages/agent-skin/",
    "skills/super-pdf/",
    "skills/super-grill-me/",
)

RETIRED_FILES = (
    "scripts/dsh_skill_discovery.py",
    "scripts/integration_startup_animation.py",
    "packages/agent-skin/Native/ZCodeSkinDriver.swift",
    "packages/agent-skin/Native/ZCodeSkinRuntime.swift",
    "packages/agent-skin/Native/ZCodeSkinDriverTests.swift",
    "packages/agent-skin/Native/ZCodeTransportTests.swift",
    "packages/agent-skin/extension/hosts/zcode.mjs",
    "packages/agent-skin/tools/test-zcode-native.py",
    "packages/agent-skin/tools/test-zcode-runtime.py",
    "packages/agent-skin/tools/test-zcode-transport.py",
    "packages/agent-skin/tools/zcode-adapter.unit.test.mjs",
    "packages/agent-skin/tools/native-zcode-expressions.unit.test.mjs",
    "packages/agent-skin/docs/offline-acceptance-runbook.md",
    "packages/agent-skin/docs/codex-pet.md",
    "packages/agent-skin/tools/manage-codex-pet.py",
    "packages/agent-skin/tools/import-codex-pet.py",
    "packages/agent-skin/tools/test-codex-pet.py",
    "packages/agent-skin/tools/test-import-codex-pet.py",
)

RETIRED_REFERENCE_TOKENS = (
    ("DSH", re.compile(
        r"""(?:--harness-project(?:\s+|=)["']?dsh\b|\bdsh\s+--profile(?:\s+|=)["']?(?:web|desktop)\b"""
        r"|\.dsh[/\\]|@deepseek-ai/dsh\b|\bdsh_skill_discovery\b|#deepseek-harness-web-project-skill-discovery\b"
        r"|(?:examples/|\]\((?:\./)?)dsh/README\.md\b|native Skill catalog \([^)]*\bdsh\b"
        r"|(?:DeepSeek Harness|DSH)(?: (?:Web|Desktop|CLI))?(?: v?\d+(?:\.\d+)*(?:-rc\.\d+)?)? is supported\b)",
        re.IGNORECASE,
    )),
    ("super-grill-me", re.compile(r"(?<![\w-])super[- _]grill[- _]me(?![\w-])", re.IGNORECASE)),
    ("super-pdf", re.compile(r"(?<![\w-])super[- _]pdf(?![\w-])", re.IGNORECASE)),
    ("Codex Pet tooling", re.compile(r"(?<![\w-])(?:manage|import|test|test-import)-codex-pet(?![\w-])")),
    ("Codex Pet theme path", re.compile(r"(?<![\w-])pet/theme\.json(?![\w-])")),
    ("agent-orchestration-kit", re.compile(r"(?<![\w-])agent-orchestration-kit(?![\w-])")),
    ("integration_model_router", re.compile(r"(?<![\w/])integration_model_router(?!\w)")),
    ("pstack_coexistence", re.compile(r"(?<!\w)pstack_coexistence(?!\w)")),
    ("codex-startup-animation", re.compile(r"(?<![\w-])codex-startup-animation(?![\w-])")),
    ("ZCodeSkin", re.compile(r"ZCodeSkin")),
    ("ZCodeRuntime", re.compile(r"ZCodeRuntime")),
    ("ZCodeTransport", re.compile(r"ZCodeTransport")),
    ("hosts/zcode.mjs", re.compile(r"hosts/zcode\.mjs")),
    ("azhou-zcode-startup", re.compile(r"(?<![\w-])azhou-zcode-startup(?![\w-])")),
    ("zcode-adapter", re.compile(r"(?<![\w-])zcode-adapter")),
    ("test-zcode-", re.compile(r"(?<![\w-])test-zcode-")),
    ("native-zcode-", re.compile(r"(?<![\w-])native-zcode-")),
    ("offline-acceptance-runbook", re.compile(r"(?<![\w-])offline-acceptance-runbook")),
    ("Orchestration Kit", re.compile(r"Orchestrat(?:or|ion)\s+Kit(?![\w-])")),
    ("model-router", re.compile(r"(?<![\w-])model-rout(?:er|ing)(?![\w-])", re.IGNORECASE)),
)

MARKDOWN_ONLY_REFERENCE_TOKENS = (
    ("Kit", re.compile(r"(?<![\w-])(?<!Team )(?<!Super Engineering )Kit(?![\w-])")),
)

FROZEN_IDENTITY_STRINGS = (
    "azhou.codex-startup-animation",
    "codex-startup-animation/native-pet-v1",
    "panding999/codex-startup-animation",
    "TeFuirnever/codex-startup-animation",
)

FROZEN_SITE_FRAGMENTS = {
    "packages/agent-skin/Native/InstallRegistryCore.swift": (
        "inherited from codex-startup-animation",
    ),
    "packages/agent-skin/Native/Wallpaper.swift": (
        "inherited from codex-startup-animation",
    ),
    "packages/agent-skin/extension/renderer.mjs": (
        "inherited from codex-startup-animation",
    ),
    "packages/agent-skin/tools/install-macos.py": (
        "inherited from codex-startup-animation",
    ),
    "packages/agent-skin/tools/verify-artifacts.py": (
        "inherited from codex-startup-animation",
    ),
}

HISTORY_PATH_PREFIXES = (
    "evidence/",
    "packages/agent-skin/evidence/",
    "docs/decisions/",
    "docs/design/",
    "docs/research/",
    "docs/specs/",
)
HISTORY_FILES = (
    "CHANGELOG.md",
)

FROZEN_NARRATIVE_FRAGMENTS = {
    "README.md": (
        "Legacy `codex-startup-animation` package",
        "the legacy `codex-startup-animation` source",
        "**Agent Orchestration Kit (model router)**",
        "the model-router Hub entry",
        "the Kit's own uninstaller",
    ),
    "README.zh-CN.md": (
        "旧 `codex-startup-animation` 包",
        "旧 `codex-startup-animation` 源目录",
        "**Agent Orchestration Kit（model router）**",
        "model-router Hub 入口",
        "装过 model-router 的用户",
    ),
    "GLOSSARY.md": (
        "ZCode/Kit/旧包痕迹",
    ),
    "THIRD_PARTY_NOTICES.md": (
        "Agent Orchestration Kit (retired; historical row)",
    ),
    "docs/architecture.md": (
        "The legacy `codex-startup-animation` source",
    ),
    "docs/integration-provenance.md": (
        "`packages/codex-startup-animation/`",
        "Agent Orchestration Kit, a local continuation of",
        "The Agent Orchestration Kit model-router entry is retired",
        "Agent Orchestration Kit selected code/profile (retired)",
    ),
    "docs/integrations.md": (
        "`packages/codex-startup-animation/`",
    ),
    "docs/support-matrix.md": (
        "then-canonical `codex-startup-animation` source root",
        "since-deleted `codex-startup-animation` root",
        "the since-retired Agent Orchestration Kit",
        "Agent Orchestration Kit `azhou-balanced` (retired 2026-11-12",
        "its `model-router` Hub entry",
        "the Kit's own path",
        "the retired Agent Orchestration Kit (",
    ),
    "packages/agent-skin/README.md": (
        "`packages/codex-startup-animation/`",
    ),
    "packages/agent-skin/UPSTREAM.md": (
        "`packages/codex-startup-animation/`",
    ),
    "packages/agent-skin/MIGRATION-INVENTORY.md": (
        "`packages/codex-startup-animation/`",
        "`tools/manage-codex-pet.py`",
        "`tools/test-codex-pet.py`",
        "`pet/theme.json`",
    ),
}

GATE_DEFINITION_PATHS = (
    "scripts/check_repository.py",
    "scripts/check_retired_surfaces.py",
    "tests/test_check_repository.py",
    "tests/test_check_retired_surfaces.py",
)


def _public_files(root: Path = ROOT) -> list[Path]:
    """Return tracked and not-ignored untracked files (check_repository parity)."""
    result = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=root,
        check=True,
        capture_output=True,
    )
    names = [item for item in result.stdout.decode().split("\0") if item]
    paths = [root / name for name in sorted(set(names))]
    return [path for path in paths if path.exists() or path.is_symlink()]


def _exempt(relative: str) -> bool:
    return (
        relative in HISTORY_FILES
        or relative in GATE_DEFINITION_PATHS
        or relative.startswith(HISTORY_PATH_PREFIXES)
    )


def check_retired_surface_references(files: list[Path], root: Path) -> list[str]:
    """Fail when a retired path or live reference returns."""
    errors: list[str] = []
    for path in files:
        relative = path.relative_to(root).as_posix()
        if relative.startswith(RETIRED_PACKAGE_ROOTS) or relative in RETIRED_FILES:
            errors.append(f"retired surface resurrected: {relative}")
            continue
        if _exempt(relative):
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
        masks = (
            FROZEN_IDENTITY_STRINGS
            + FROZEN_SITE_FRAGMENTS.get(relative, ())
            + FROZEN_NARRATIVE_FRAGMENTS.get(relative, ())
        )
        tokens = RETIRED_REFERENCE_TOKENS
        if relative.endswith(".md"):
            tokens = tokens + MARKDOWN_ONLY_REFERENCE_TOKENS
        for line_number, line in enumerate(text.splitlines(), 1):
            masked = line
            for literal in masks:
                masked = masked.replace(literal, "")
            for label, pattern in tokens:
                if pattern.search(masked):
                    errors.append(
                        f"retired-surface reference: {relative}:{line_number}: {label}"
                    )
    return errors


def run_checks(root: Path = ROOT) -> list[str]:
    return check_retired_surface_references(_public_files(root), root)


def main() -> int:
    errors = run_checks()
    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        print(f"retired-surface reverse scan failed: {len(errors)} error(s)", file=sys.stderr)
        return 1
    print(f"retired-surface reverse scan passed: {len(_public_files())} public files checked")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
