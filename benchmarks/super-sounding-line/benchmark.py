"""Verify the Sounding Line package and bounded evaluation contract wiring."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / "skills" / "super-sounding-line"
CASES = Path(__file__).with_name("README.md")
STEPS = ("Expert move.", "Primary material.", "Method and tools.", "Independent proof.", "## Rewrite")


def ordered_contract(text: str) -> bool:
    offsets = [text.find(step) for step in STEPS]
    return all(offset >= 0 for offset in offsets) and offsets == sorted(set(offsets))


def check() -> int:
    files = ("SKILL.md", "references/brand-layer.md", "references/provenance.md", "references/setup.md")
    missing = [name for name in files if not (SKILL / name).is_file()]
    digest = hashlib.sha256()
    for name in sorted(set(files) - set(missing)):
        digest.update(name.encode() + b"\0" + (SKILL / name).read_bytes() + b"\0")
    text = (SKILL / files[0]).read_text(encoding="utf-8") if not missing else ""
    brand = (SKILL / files[1]).read_text(encoding="utf-8") if not missing else ""
    contract = (
        not missing
        and "\nname: super-sounding-line\n" in text
        and "\ninvocation: user-invoked orchestrator\n" in text
        and "super-sounding-line.receipt.v1" in brand
        and ordered_contract(text)
        and not ordered_contract(text.replace("Independent proof.", "", 1))
        and "Do not execute the underlying task" in text
    )
    cases = CASES.read_text(encoding="utf-8") if CASES.is_file() else ""
    evidence = all(term in cases for term in (
        "Debugging", "Editorial research", "Missing task", "with and without the Skill", "hide which output"
    ))
    checks = [
        {"name": name, "status": "passed" if ok else "failed", "detail": detail}
        for name, ok, detail in (
            ("contract_wiring", contract, "ordered four-step contract, rewrite-only guard and missing-proof negative control"),
            ("case_wiring", evidence, "two scoped tasks, a missing-input case and a blinded baseline protocol"),
        )
    ]
    errors = [item["name"] for item in checks if item["status"] == "failed"]
    print(json.dumps({
        "schema_version": 1, "skill": "super-sounding-line",
        "note": "fixtures prove verifier wiring only", "package_digest": digest.hexdigest(),
        "valid": not errors, "checks": checks, "errors": errors,
    }, indent=2))
    return int(bool(errors))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_subparsers(dest="command", required=True).add_parser("check")
    parser.parse_args()
    return check()


if __name__ == "__main__":
    raise SystemExit(main())
