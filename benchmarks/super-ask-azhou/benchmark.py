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
import tempfile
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


def check_record_unrouted() -> dict[str, str]:
    probe = "synthetic unrouted miss probe phrase"
    script = SCRIPTS / "record_unrouted.py"
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        record = subprocess.run(
            [sys.executable, str(script), "--root", str(root), "--prompt", probe],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=15,
            check=False,
        )
        if record.returncode != 0:
            detail = (record.stderr or record.stdout).strip() or f"exit {record.returncode}"
            return {"name": "record_unrouted_roundtrip", "status": "failed", "detail": detail}
        summary = subprocess.run(
            [sys.executable, str(script), "--root", str(root), "--summary"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=15,
            check=False,
        )
        if summary.returncode != 0:
            detail = (summary.stderr or summary.stdout).strip() or f"exit {summary.returncode}"
            return {"name": "record_unrouted_roundtrip", "status": "failed", "detail": detail}
        if "1 distinct" not in summary.stdout or "1 total" not in summary.stdout:
            return {"name": "record_unrouted_roundtrip", "status": "failed", "detail": f"unexpected summary output: {summary.stdout.strip()}"}
        state_files = [path for path in (root / ".azhou").rglob("*") if path.is_file()]
        if not state_files:
            return {"name": "record_unrouted_roundtrip", "status": "failed", "detail": "no telemetry store created under .azhou"}
        for path in state_files:
            if probe in path.read_text(encoding="utf-8"):
                return {"name": "record_unrouted_roundtrip", "status": "failed", "detail": f"plaintext prompt leaked in {path.name}"}
    return {"name": "record_unrouted_roundtrip", "status": "passed", "detail": "recorded hashed miss and verified summary without plaintext leak"}


def cmd_check() -> int:
    checks = [
        check_routing_index(),
        check_record_unrouted(),
    ]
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
