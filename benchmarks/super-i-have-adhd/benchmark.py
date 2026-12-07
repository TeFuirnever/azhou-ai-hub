"""Deterministic wiring benchmark for super-i-have-adhd.

Fixtures prove verifier wiring only; they never measure human comprehension or
live model instruction adherence.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL_DIR = ROOT / "skills" / "super-i-have-adhd"
FROZEN_RULE_HEADINGS = (
    "Lead with the next action",
    "Number multi-step tasks",
    "End with one concrete next action",
    "Suppress tangents",
    "Restate state every turn",
    "Give specific time estimates",
    "Make completed work visible",
)
TIME_ESTIMATE_PATTERN = re.compile(r"\b\d+\s*(?:min|minute|minutes|hour|hours|second|seconds|m|h)\b", re.I)


def package_digest() -> str:
    digest = hashlib.sha256()
    for path in sorted(SKILL_DIR.rglob("*")):
        if path.is_file():
            rel = path.relative_to(SKILL_DIR).as_posix().encode("utf-8")
            digest.update(rel + b"\0" + path.read_bytes() + b"\0")
    return digest.hexdigest()


def verify_shaped_sample(text: str) -> list[str]:
    lines = [line.strip() for line in text.strip().splitlines() if line.strip()]
    errors: list[str] = []
    if not lines:
        return ["empty output"]
    if lines[0].lower().startswith(("let's think", "let us think", "here is some context")):
        errors.append("first line is context preamble rather than concrete action")
    if not any(line.startswith("1. ") for line in lines):
        errors.append("missing numbered steps")
    if not TIME_ESTIMATE_PATTERN.search(text):
        errors.append("missing concrete time estimate")
    if not lines[-1].startswith("Next:"):
        errors.append("final line does not end with Next: action")
    return errors


def check_frozen_upstream_and_control_actions() -> dict[str, str]:
    required_files = (
        SKILL_DIR / "SKILL.md",
        SKILL_DIR / "references" / "brand-layer.md",
        SKILL_DIR / "references" / "provenance.md",
    )
    missing = [str(p.relative_to(ROOT)) for p in required_files if not p.is_file()]
    if missing:
        return {"name": "frozen_upstream_and_control_actions", "status": "failed", "detail": f"missing: {missing}"}
    if (SKILL_DIR / "scripts").exists():
        return {
            "name": "frozen_upstream_and_control_actions",
            "status": "failed",
            "detail": "super-i-have-adhd is instruction-only and must not ship runtime scripts",
        }
    skill_text = required_files[0].read_text(encoding="utf-8")
    missing_rules = [heading for heading in FROZEN_RULE_HEADINGS if heading not in skill_text]
    missing_exits = [phrase for phrase in ("stop adhd mode", "normal mode", "关闭分步模式") if phrase not in skill_text]
    if missing_rules or missing_exits:
        return {
            "name": "frozen_upstream_and_control_actions",
            "status": "failed",
            "detail": f"missing rules={missing_rules} exits={missing_exits}",
        }
    return {
        "name": "frozen_upstream_and_control_actions",
        "status": "passed",
        "detail": "all 7 frozen upstream rules and Chinese/English exit controls verified",
    }


def check_output_shaping_verifier_wiring() -> dict[str, str]:
    compliant = "\n".join(
        [
            "Edit src/auth.ts:42 to check token expiry before decoding.",
            "Step 2 of 3 done; about 10 minutes left.",
            "1. Open src/auth.ts",
            "2. Replace lines 42 to 50",
            "Next: run python scripts/verify.py",
        ]
    )
    non_compliant = "Let's think about this. Maybe take a look sometime later when ready."
    if verify_shaped_sample(compliant) or len(verify_shaped_sample(non_compliant)) < 3:
        return {
            "name": "output_shaping_verifier_wiring",
            "status": "failed",
            "detail": "shaping verifier failed to separate compliant and non-compliant samples",
        }
    return {
        "name": "output_shaping_verifier_wiring",
        "status": "passed",
        "detail": "shaping verifier accepted compliant fixture and rejected preamble-only fixture",
    }


def cmd_check() -> int:
    checks = [
        check_frozen_upstream_and_control_actions(),
        check_output_shaping_verifier_wiring(),
    ]
    errors = [f"{item['name']}: {item['detail']}" for item in checks if item["status"] == "failed"]
    payload = {
        "schema_version": 1,
        "skill": "super-i-have-adhd",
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
