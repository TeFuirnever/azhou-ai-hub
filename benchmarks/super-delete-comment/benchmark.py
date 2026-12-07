"""Deterministic wiring benchmark for super-delete-comment.

Fixtures prove verifier wiring only; they never evaluate model classification
or real codebase cleanup decisions.
"""

from __future__ import annotations

import argparse
import ast
from collections import Counter
import hashlib
import io
import json
from pathlib import Path
import tokenize

ROOT = Path(__file__).resolve().parents[2]
SKILL_DIR = ROOT / "skills" / "super-delete-comment"
RATCHET_TEST = ROOT / "tests" / "test_comment_ratchet.py"


def package_digest() -> str:
    digest = hashlib.sha256()
    for path in sorted(SKILL_DIR.rglob("*")):
        if path.is_file():
            rel = path.relative_to(SKILL_DIR).as_posix().encode("utf-8")
            digest.update(rel + b"\0" + path.read_bytes() + b"\0")
    return digest.hexdigest()


def comment_token_digests(source: str) -> list[str]:
    digests: list[str] = []
    tokens = tokenize.generate_tokens(io.StringIO(source).readline)
    for token_type, token_string, start, _, _ in tokens:
        if token_type != tokenize.COMMENT:
            continue
        if start == (1, 0) and token_string.startswith(chr(35) + "!"):
            continue
        digests.append(hashlib.sha256(token_string.strip().encode("utf-8")).hexdigest())
    return digests


def check_package_and_contract_wiring() -> dict[str, str]:
    required = (
        SKILL_DIR / "SKILL.md",
        SKILL_DIR / "references" / "brand-layer.md",
        SKILL_DIR / "references" / "provenance.md",
        SKILL_DIR / "references" / "ratchet.md",
        SKILL_DIR / "references" / "setup.md",
        RATCHET_TEST,
    )
    missing = [str(p.relative_to(ROOT)) for p in required if not p.is_file()]
    if missing:
        return {"name": "package_and_contract_wiring", "status": "failed", "detail": f"missing: {missing}"}
    skill_text = required[0].read_text(encoding="utf-8")
    brand_text = required[1].read_text(encoding="utf-8")
    test_text = RATCHET_TEST.read_text(encoding="utf-8")
    missing_terms = [
        term for term in ("Redundant", "Excuse", "Stale", "Decision record") if term not in skill_text
    ]
    if missing_terms:
        return {
            "name": "package_and_contract_wiring",
            "status": "failed",
            "detail": f"missing categories in SKILL.md: {missing_terms}",
        }
    if "super-delete-comment.receipt.v1" not in brand_text:
        return {
            "name": "package_and_contract_wiring",
            "status": "failed",
            "detail": "missing receipt schema in references/brand-layer.md",
        }
    if "test_delete_comment_batch_preserves_ast_and_ratchets_exact_tokens" not in test_text:
        return {
            "name": "package_and_contract_wiring",
            "status": "failed",
            "detail": "missing batch regression test in tests/test_comment_ratchet.py",
        }
    return {
        "name": "package_and_contract_wiring",
        "status": "passed",
        "detail": "package references, 4 comment categories, receipt schema, and ratchet regression test wired",
    }


def check_ast_and_line_accounting_wiring() -> dict[str, str]:
    mark = chr(35)
    before = "\n".join(
        [
            f"{mark}!/usr/bin/env python3",
            f"{mark} Return the normalized status.",
            "def status(raw):",
            f"    marker = '{mark} data, not a comment'",
            f"    {mark} Preserve empty-status contract.",
            "    if not raw:",
            f"        return marker  {mark} Remove after V1.",
            f"    {mark} Held debt: pending upstream fix.",
            "    return raw.strip()",
            "",
        ]
    )
    after = "\n".join(
        [
            f"{mark}!/usr/bin/env python3",
            "def status(raw):",
            f"    marker = '{mark} data, not a comment'",
            "    if not raw:",
            "        return marker",
            f"    {mark} Held debt: pending upstream fix.",
            "    return raw.strip()",
            "",
        ]
    )
    if ast.dump(ast.parse(before)) != ast.dump(ast.parse(after)):
        return {
            "name": "ast_and_line_accounting_wiring",
            "status": "failed",
            "detail": "AST changed after removing prose comments",
        }
    before_digests = comment_token_digests(before)
    after_digests = comment_token_digests(after)
    if len(before_digests) != 4 or len(after_digests) != 1:
        return {
            "name": "ast_and_line_accounting_wiring",
            "status": "failed",
            "detail": f"unexpected comment counts: {len(before_digests)} -> {len(after_digests)}",
        }
    lines_saved = len(before.splitlines()) - len(after.splitlines())
    if lines_saved != 2:
        return {
            "name": "ast_and_line_accounting_wiring",
            "status": "failed",
            "detail": f"expected 2 physical lines saved, got {lines_saved}",
        }
    baseline = Counter(after_digests)
    substituted = Counter(
        comment_token_digests(
            after.replace("Held debt: pending upstream fix.", "Replaced comment text.")
        )
    )
    if Counter(after_digests) != baseline or not (substituted - baseline):
        return {
            "name": "ast_and_line_accounting_wiring",
            "status": "failed",
            "detail": "token-digest baseline did not catch same-count substitution",
        }
    return {
        "name": "ast_and_line_accounting_wiring",
        "status": "passed",
        "detail": "AST preserved, 4->1 tokens and 2 physical lines verified, same-count substitution rejected",
    }


def cmd_check() -> int:
    checks = [
        check_package_and_contract_wiring(),
        check_ast_and_line_accounting_wiring(),
    ]
    errors = [f"{item['name']}: {item['detail']}" for item in checks if item["status"] == "failed"]
    payload = {
        "schema_version": 1,
        "skill": "super-delete-comment",
        "note": "fixtures prove verifier wiring only",
        "package_digest": package_digest(),
        "checks": checks,
        "valid": not errors,
        "errors": errors,
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0 if not errors else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("check", help="run deterministic verifier-wiring checks")
    args = parser.parse_args(argv)
    if args.command == "check":
        return cmd_check()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
