"""Deterministic wiring benchmark for super-imagegen.

Fixtures prove verifier wiring only; they never invoke a local image generator
or evaluate visual quality.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL_DIR = ROOT / "skills" / "super-imagegen"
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
    if receipt.get("schema") != "super-imagegen.receipt.v1":
        errors.append("missing or invalid schema")
    status = receipt.get("status")
    if status not in VALID_STATUSES:
        errors.append("invalid status")
    if status == "complete" and receipt.get("doctor_passed") is not True:
        errors.append("cannot claim complete without doctor_passed=true")
    return errors


def check_private_runtime_boundary_contract() -> dict[str, str]:
    required_files = (
        SKILL_DIR / "SKILL.md",
        SKILL_DIR / "references" / "setup.md",
        SKILL_DIR / "references" / "brand-layer.md",
        SKILL_DIR / "references" / "provenance.md",
    )
    missing = [str(p.relative_to(ROOT)) for p in required_files if not p.is_file()]
    if missing:
        return {"name": "private_runtime_boundary_contract", "status": "failed", "detail": f"missing: {missing}"}
    if (SKILL_DIR / "scripts").exists():
        return {
            "name": "private_runtime_boundary_contract",
            "status": "failed",
            "detail": "super-imagegen must not bundle generator scripts",
        }
    skill_text = required_files[0].read_text(encoding="utf-8")
    checks = {
        "doctor_gate": "--doctor --json" in skill_text,
        "no_fabricate": "never fabricate an image" in skill_text,
        "no_drop_ref": "never drop the reference" in skill_text,
        "export_0600": "0600" in skill_text,
        "receipt_schema": "super-imagegen.receipt.v1" in skill_text,
    }
    failed = [key for key, ok in checks.items() if not ok]
    if failed:
        return {
            "name": "private_runtime_boundary_contract",
            "status": "failed",
            "detail": f"missing boundary phrases: {failed}",
        }
    return {
        "name": "private_runtime_boundary_contract",
        "status": "passed",
        "detail": "orchestration-only boundary, doctor gate, reference hold, and 0600 export rule present",
    }


def check_receipt_and_hold_contract() -> dict[str, str]:
    skill_text = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    missing_terms = [term for term in VALID_STATUSES if term not in skill_text]
    if missing_terms:
        return {
            "name": "receipt_and_hold_contract",
            "status": "failed",
            "detail": f"missing status terms: {missing_terms}",
        }
    valid_hold = validate_receipt({"schema": "super-imagegen.receipt.v1", "status": "hold", "doctor_passed": False})
    invalid_complete = validate_receipt({"schema": "super-imagegen.receipt.v1", "status": "complete", "doctor_passed": False})
    if valid_hold or not invalid_complete:
        return {
            "name": "receipt_and_hold_contract",
            "status": "failed",
            "detail": "receipt validator did not enforce doctor_passed hold invariant",
        }
    return {
        "name": "receipt_and_hold_contract",
        "status": "passed",
        "detail": "four-state receipt contract present and rejected complete with failing doctor gate",
    }


def cmd_check() -> int:
    checks = [
        check_private_runtime_boundary_contract(),
        check_receipt_and_hold_contract(),
    ]
    errors = [f"{item['name']}: {item['detail']}" for item in checks if item["status"] == "failed"]
    payload = {
        "schema_version": 1,
        "skill": "super-imagegen",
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
