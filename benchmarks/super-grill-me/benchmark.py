"""Deterministic wiring benchmark for super-grill-me.

Fixtures prove verifier wiring only; they never substitute for human-in-the-loop
walkthrough or multi-round session evidence in README.md.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL_DIR = ROOT / "skills" / "super-grill-me"
README = Path(__file__).resolve().parent / "README.md"


def package_digest() -> str:
    digest = hashlib.sha256()
    for path in sorted(SKILL_DIR.rglob("*")):
        if path.is_file():
            rel = path.relative_to(SKILL_DIR).as_posix().encode("utf-8")
            digest.update(rel + b"\0" + path.read_bytes() + b"\0")
    return digest.hexdigest()


def check_package_surfaces() -> dict[str, str]:
    required = (
        "SKILL.md",
        "references/brand-layer.md",
        "references/provenance.md",
        "references/upstream-compatibility.md",
    )
    missing = [rel for rel in required if not (SKILL_DIR / rel).is_file()]
    if missing:
        return {"name": "package_surfaces", "status": "failed", "detail": f"missing files: {', '.join(missing)}"}
    skill_text = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    brand_text = (SKILL_DIR / "references" / "brand-layer.md").read_text(encoding="utf-8")
    if not re.search(r"^name:\s*super-grill-me\s*$", skill_text, re.MULTILINE):
        return {"name": "package_surfaces", "status": "failed", "detail": "SKILL.md missing canonical name: super-grill-me"}
    if "super-grill-me.receipt.v1" not in brand_text:
        return {"name": "package_surfaces", "status": "failed", "detail": "references/brand-layer.md missing super-grill-me.receipt.v1"}
    return {"name": "package_surfaces", "status": "passed", "detail": f"verified {len(required)} canonical surfaces and receipt schema"}


def validate_receipt(receipt: object) -> list[str]:
    if not isinstance(receipt, dict):
        return ["receipt must be an object"]
    if receipt.get("schema") != "super-grill-me.receipt.v1":
        return ["unexpected receipt schema"]
    status = receipt.get("status")
    if status == "complete":
        errors: list[str] = []
        if not isinstance(receipt.get("rounds"), int) or receipt["rounds"] < 1:
            errors.append("complete receipt requires rounds >= 1")
        if receipt.get("open_questions") != 0:
            errors.append("complete receipt requires open_questions == 0")
        if not receipt.get("confirmed_by"):
            errors.append("complete receipt requires confirmed_by")
        return errors
    if status == "hold":
        if not receipt.get("reason"):
            return ["hold receipt requires reason"]
        return []
    if status == "complete_with_holds":
        if not receipt.get("confirmed_by") or not receipt.get("holds"):
            return ["complete_with_holds requires confirmed_by and holds"]
        return []
    return [f"unsupported status: {status}"]


def check_receipt_contract_wiring() -> dict[str, str]:
    complete_fixture = {
        "schema": "super-grill-me.receipt.v1",
        "status": "complete",
        "rounds": 2,
        "open_questions": 0,
        "confirmed_by": "standalone confirmation",
    }
    hold_fixture = {
        "schema": "super-grill-me.receipt.v1",
        "status": "hold",
        "rounds": 0,
        "frontier": "unopened",
        "reason": "nothing-named",
    }
    bad_complete = {
        "schema": "super-grill-me.receipt.v1",
        "status": "complete",
        "rounds": 1,
        "open_questions": 2,
    }
    if validate_receipt(complete_fixture) or validate_receipt(hold_fixture):
        return {"name": "receipt_contract_wiring", "status": "failed", "detail": "valid receipt fixture rejected"}
    if not validate_receipt(bad_complete):
        return {"name": "receipt_contract_wiring", "status": "failed", "detail": "incomplete complete-receipt fixture was not rejected"}
    return {"name": "receipt_contract_wiring", "status": "passed", "detail": "complete/hold fixtures passed and open-question complete fixture failed closed"}


def check_walkthrough_contract() -> dict[str, str]:
    text = README.read_text(encoding="utf-8")
    required = (
        "## Manual walkthrough contract",
        "## Recorded walkthrough",
        "## Recorded multi-round session",
    )
    missing = [section for section in required if section not in text]
    if missing:
        return {"name": "walkthrough_contract", "status": "failed", "detail": f"README.md missing sections: {', '.join(missing)}"}
    return {"name": "walkthrough_contract", "status": "passed", "detail": "manual walkthrough and recorded session contracts retained"}


def cmd_check() -> int:
    checks = [
        check_package_surfaces(),
        check_receipt_contract_wiring(),
        check_walkthrough_contract(),
    ]
    errors = [f"{item['name']}: {item['detail']}" for item in checks if item["status"] == "failed"]
    payload = {
        "schema_version": 1,
        "skill": "super-grill-me",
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
