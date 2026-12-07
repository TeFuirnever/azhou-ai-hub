"""Deterministic wiring benchmark for super-frontend-design.

Fixtures prove verifier wiring only; they never establish visual quality or
substitute for the exploratory real-task evaluation contract in README.md.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL_DIR = ROOT / "skills" / "super-frontend-design"
README = Path(__file__).resolve().parent / "README.md"

REQUIRED_JUDGE_FIELDS = (
    "date",
    "brief_digest",
    "package_digest",
    "tells",
    "quality_floor",
    "summary",
)
EXPECTED_TELLS = (
    "warm-cream-terracotta",
    "near-black-acid",
    "broadsheet-hairline",
    "saas-card-kit",
    "template-chrome",
)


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
        "references/provenance.md",
        "references/upstream-compatibility.md",
    )
    missing = [rel for rel in required if not (SKILL_DIR / rel).is_file()]
    if missing:
        return {"name": "package_surfaces", "status": "failed", "detail": f"missing files: {', '.join(missing)}"}
    skill_text = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    if not re.search(r"^name:\s*super-frontend-design\s*$", skill_text, re.MULTILINE):
        return {"name": "package_surfaces", "status": "failed", "detail": "SKILL.md missing canonical name: super-frontend-design"}
    return {"name": "package_surfaces", "status": "passed", "detail": f"verified {len(required)} canonical surfaces"}


def check_rubric_contract() -> dict[str, str]:
    text = README.read_text(encoding="utf-8")
    required_markers = (
        "Status: **exploratory**",
        "Brief template:",
        "Token-plan artifact:",
        "Runtime package digest:",
        "## Rubric",
        "## Judge record format",
    )
    missing = [marker for marker in required_markers if marker not in text]
    if missing:
        return {"name": "rubric_contract", "status": "failed", "detail": f"README.md missing sections: {', '.join(missing)}"}
    return {"name": "rubric_contract", "status": "passed", "detail": "evaluation contract freezes brief, token plan, digest, 5-tell rubric, and exploratory status"}


def validate_judge_record(record: object) -> list[str]:
    if not isinstance(record, dict):
        return ["judge record must be an object"]
    errors = [f"missing field: {field}" for field in REQUIRED_JUDGE_FIELDS if not record.get(field)]
    tells = record.get("tells")
    if not isinstance(tells, dict):
        errors.append("tells must be an object")
    else:
        for tell in EXPECTED_TELLS:
            entry = tells.get(tell)
            if not isinstance(entry, dict) or entry.get("verdict") not in ("present", "absent") or not entry.get("evidence"):
                errors.append(f"invalid tell verdict for {tell}")
    floor = record.get("quality_floor")
    if not isinstance(floor, dict) or not floor.get("bold_move") or not floor.get("brief_review_delta"):
        errors.append("quality_floor must record bold_move and brief_review_delta")
    return errors


def check_judge_record_wiring(digest: str) -> dict[str, str]:
    valid_record = {
        "date": "2026-12-07",
        "brief_digest": "a" * 64,
        "package_digest": digest,
        "tells": {
            tell: {"verdict": "absent", "evidence": "synthetic fixture check"}
            for tell in EXPECTED_TELLS
        },
        "quality_floor": {
            "bold_move": "asymmetric typographic lead",
            "brief_review_delta": "tightened spacing scale",
            "responsive_mobile": True,
            "keyboard_focus": True,
            "reduced_motion": True,
        },
        "summary": "Synthetic wiring fixture.",
    }
    positive_errors = validate_judge_record(valid_record)
    if positive_errors:
        return {"name": "judge_record_wiring", "status": "failed", "detail": f"valid fixture rejected: {positive_errors}"}
    broken_record = {**valid_record, "package_digest": "", "tells": {"warm-cream-terracotta": {"verdict": "unknown"}}}
    negative_errors = validate_judge_record(broken_record)
    if not negative_errors:
        return {"name": "judge_record_wiring", "status": "failed", "detail": "broken fixture was not rejected"}
    return {"name": "judge_record_wiring", "status": "passed", "detail": "positive judge fixture passed and incomplete fixture failed closed"}


def cmd_check() -> int:
    digest = package_digest()
    checks = [
        check_package_surfaces(),
        check_rubric_contract(),
        check_judge_record_wiring(digest),
    ]
    errors = [f"{item['name']}: {item['detail']}" for item in checks if item["status"] == "failed"]
    payload = {
        "schema_version": 1,
        "skill": "super-frontend-design",
        "note": "fixtures prove verifier wiring only",
        "package_digest": digest,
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
