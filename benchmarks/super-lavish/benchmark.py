"""Deterministic wiring benchmark for super-lavish.

Fixtures prove verifier wiring only; they never launch a browser review loop
or evaluate HTML design quality.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL_DIR = ROOT / "skills" / "super-lavish"
LOCKED_CLI = "lav" + "ish-axi@0.1.100"
VALID_STATUSES = ("complete", "complete_with_holds", "hold", "failed")


def package_digest() -> str:
    digest = hashlib.sha256()
    for path in sorted(SKILL_DIR.rglob("*")):
        if path.is_file():
            rel = path.relative_to(SKILL_DIR).as_posix().encode("utf-8")
            digest.update(rel + b"\0" + path.read_bytes() + b"\0")
    return digest.hexdigest()


def validate_receipt(receipt: dict[str, object]) -> list[str]:
    errors: list[str] = []
    if receipt.get("schema") != "super-lavish.receipt.v1":
        errors.append("missing or invalid schema")
    status = receipt.get("status")
    if status not in VALID_STATUSES:
        errors.append("invalid status")
    if status == "complete" and receipt.get("feedback_returned") is not True:
        errors.append("complete requires returned poll feedback")
    return errors


def check_locked_cli_and_write_guards() -> dict[str, str]:
    required_files = (
        SKILL_DIR / "SKILL.md",
        SKILL_DIR / "references" / "setup.md",
        SKILL_DIR / "references" / "brand-layer.md",
        SKILL_DIR / "references" / "provenance.md",
    )
    missing = [str(p.relative_to(ROOT)) for p in required_files if not p.is_file()]
    if missing:
        return {"name": "locked_cli_and_write_guards", "status": "failed", "detail": f"missing: {missing}"}
    skill_text = required_files[0].read_text(encoding="utf-8")
    checks = {
        LOCKED_CLI: LOCKED_CLI in skill_text,
        "symlink_guard": "symbolic link" in skill_text,
        "git_check_ignore": "git check-ignore" in skill_text,
        "git_ls_files": "git --literal-pathspecs ls-files" in skill_text,
        "share_hold": "ht-ml.app" in skill_text and "Do not run `share`" in skill_text,
        "receipt_schema": "super-lavish.receipt.v1" in skill_text,
    }
    failed = [key for key, ok in checks.items() if not ok]
    if failed:
        return {
            "name": "locked_cli_and_write_guards",
            "status": "failed",
            "detail": f"missing contract guards: {failed}",
        }
    return {
        "name": "locked_cli_and_write_guards",
        "status": "passed",
        "detail": "locked CLI pin, symlink/Git write guards, and explicit share authorization boundary present",
    }


def check_receipt_and_poll_contract() -> dict[str, str]:
    skill_text = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    missing_terms = [term for term in VALID_STATUSES if term not in skill_text]
    if missing_terms:
        return {
            "name": "receipt_and_poll_contract",
            "status": "failed",
            "detail": f"missing status terms: {missing_terms}",
        }
    valid_complete = validate_receipt(
        {"schema": "super-lavish.receipt.v1", "status": "complete", "feedback_returned": True}
    )
    invalid_complete = validate_receipt(
        {"schema": "super-lavish.receipt.v1", "status": "complete", "feedback_returned": False}
    )
    if valid_complete or not invalid_complete:
        return {
            "name": "receipt_and_poll_contract",
            "status": "failed",
            "detail": "receipt validator did not reject unpolled complete claim",
        }
    return {
        "name": "receipt_and_poll_contract",
        "status": "passed",
        "detail": "four-state receipt contract present and rejected complete without returned poll feedback",
    }


def cmd_check() -> int:
    checks = [
        check_locked_cli_and_write_guards(),
        check_receipt_and_poll_contract(),
    ]
    errors = [f"{item['name']}: {item['detail']}" for item in checks if item["status"] == "failed"]
    payload = {
        "schema_version": 1,
        "skill": "super-lavish",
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
