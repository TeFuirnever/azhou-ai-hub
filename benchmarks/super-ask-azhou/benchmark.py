"""Deterministic wiring benchmark for super-ask-azhou.

Fixtures prove verifier wiring only; they never evaluate real routing accuracy
or model judgment.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL_DIR = ROOT / "skills" / "super-ask-azhou"
SCRIPTS = SKILL_DIR / "scripts"


def package_digest() -> str:
    digest = hashlib.sha256()
    for path in sorted(SKILL_DIR.rglob("*")):
        if path.is_file():
            rel = path.relative_to(SKILL_DIR).as_posix().encode("utf-8")
            digest.update(rel + b"\0" + path.read_bytes() + b"\0")
    return digest.hexdigest()


def check_routing_index() -> dict[str, str]:
    result = subprocess.run(
        [sys.executable, str(SCRIPTS / "generate_routing_index.py"), "--check"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=15,
        check=False,
    )
    if result.returncode != 0:
        detail = (result.stderr or result.stdout).strip() or f"exit {result.returncode}"
        return {"name": "routing_index_check", "status": "failed", "detail": detail}
    return {"name": "routing_index_check", "status": "passed", "detail": result.stdout.strip() or "routing index is current"}


def cmd_check() -> int:
    checks = [check_routing_index()]
    errors = [f"{item['name']}: {item['detail']}" for item in checks if item["status"] == "failed"]
    payload = {
        "schema_version": 1,
        "skill": "super-ask-azhou",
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
