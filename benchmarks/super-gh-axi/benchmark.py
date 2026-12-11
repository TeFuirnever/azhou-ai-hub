"""Deterministic wiring benchmark for super-gh-axi.

Fixtures prove verifier wiring only; they never hit GitHub or evaluate model
command accuracy.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL_DIR = ROOT / "skills" / "super-gh-axi"
LOCKED_CLI = "gh" + "-axi@0.1.53"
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
    if receipt.get("schema") != "super-gh-axi.receipt.v1":
        errors.append("missing or invalid schema")
    if receipt.get("status") not in VALID_STATUSES:
        errors.append("invalid status")
    return errors


def check_locked_baseline_and_boundaries() -> dict[str, str]:
    required_files = (
        SKILL_DIR / "SKILL.md",
        SKILL_DIR / "references" / "setup.md",
        SKILL_DIR / "references" / "brand-layer.md",
        SKILL_DIR / "references" / "provenance.md",
    )
    missing = [str(p.relative_to(ROOT)) for p in required_files if not p.is_file()]
    if missing:
        return {"name": "locked_baseline_and_boundaries", "status": "failed", "detail": f"missing: {missing}"}
    skill_text = required_files[0].read_text(encoding="utf-8")
    checks = {
        LOCKED_CLI: LOCKED_CLI in skill_text,
        "super-gh-axi.receipt.v1": "super-gh-axi.receipt.v1" in skill_text,
        "never_update": "update" in skill_text and "float the locked baseline" in skill_text,
        "no_token_echo": "credentials, tokens, or secret values" in skill_text,
    }
    failed = [key for key, ok in checks.items() if not ok]
    if failed:
        return {
            "name": "locked_baseline_and_boundaries",
            "status": "failed",
            "detail": f"missing boundary phrases: {failed}",
        }
    return {
        "name": "locked_baseline_and_boundaries",
        "status": "passed",
        "detail": "locked CLI pin, no-auto-update rule, and token-redaction boundaries present",
    }


def check_receipt_status_vocabulary() -> dict[str, str]:
    skill_text = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    brand_text = (SKILL_DIR / "references" / "brand-layer.md").read_text(encoding="utf-8")
    missing_terms = [
        term for term in VALID_STATUSES if term not in skill_text or term not in brand_text
    ]
    if missing_terms:
        return {
            "name": "receipt_status_vocabulary",
            "status": "failed",
            "detail": f"missing status terms: {missing_terms}",
        }
    valid_errors = validate_receipt({"schema": "super-gh-axi.receipt.v1", "status": "hold"})
    invalid_status = validate_receipt({"schema": "super-gh-axi.receipt.v1", "status": "pending"})
    missing_schema = validate_receipt({"status": "complete"})
    if valid_errors or not invalid_status or not missing_schema:
        return {
            "name": "receipt_status_vocabulary",
            "status": "failed",
            "detail": "receipt validator did not accept valid fixture and reject invalid fixtures",
        }
    return {
        "name": "receipt_status_vocabulary",
        "status": "passed",
        "detail": "four-state receipt vocabulary present and fixture validator rejected invalid statuses",
    }


def cmd_check() -> int:
    checks = [
        check_locked_baseline_and_boundaries(),
        check_receipt_status_vocabulary(),
    ]
    errors = [f"{item['name']}: {item['detail']}" for item in checks if item["status"] == "failed"]
    payload = {
        "schema_version": 1,
        "skill": "super-gh-axi",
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
