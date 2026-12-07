"""Deterministic wiring benchmark for super-asd-ste100.

Fixtures prove verifier wiring only; they never evaluate prose quality or
substitute for ASD dictionary review.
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
SKILL_DIR = ROOT / "skills" / "super-asd-ste100"
LINTER = SKILL_DIR / "scripts" / "ste-lint.py"


def package_digest() -> str:
    digest = hashlib.sha256()
    for path in sorted(SKILL_DIR.rglob("*")):
        if path.is_file():
            rel = path.relative_to(SKILL_DIR).as_posix().encode("utf-8")
            digest.update(rel + b"\0" + path.read_bytes() + b"\0")
    return digest.hexdigest()


def check_selftest() -> dict[str, str]:
    result = subprocess.run(
        [sys.executable, str(LINTER), "--selftest"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=15,
        check=False,
    )
    if result.returncode != 0:
        detail = (result.stderr or result.stdout).strip() or f"exit {result.returncode}"
        return {"name": "ste_lint_selftest", "status": "failed", "detail": detail}
    return {"name": "ste_lint_selftest", "status": "passed", "detail": result.stdout.strip() or "selftest passed"}


def check_lint_wiring() -> dict[str, str]:
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        clean = root / "clean.md"
        clean.write_text("The script reads the input file and prints one result.\n", encoding="utf-8")
        good = subprocess.run(
            [sys.executable, str(LINTER), "--json", str(clean)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=15,
            check=False,
        )
        if good.returncode != 0:
            return {"name": "ste_lint_wiring", "status": "failed", "detail": f"clean fixture exited {good.returncode}: {good.stdout or good.stderr}"}

        bad = root / "bad.md"
        bad.write_text("This seamless tool works; use it.\n", encoding="utf-8")
        viol = subprocess.run(
            [sys.executable, str(LINTER), "--json", str(bad)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=15,
            check=False,
        )
        if viol.returncode != 1:
            return {"name": "ste_lint_wiring", "status": "failed", "detail": f"expected exit 1 for hard violations, got {viol.returncode}"}
        payload = json.loads(viol.stdout)
        rules = {item.get("rule") for item in payload.get("violations", [])}
        if not {"semicolon", "marketing-adjective"}.issubset(rules):
            return {"name": "ste_lint_wiring", "status": "failed", "detail": f"expected semicolon and marketing-adjective rules, got {sorted(rules)}"}
    return {"name": "ste_lint_wiring", "status": "passed", "detail": "clean fixture passed and synthetic violations failed with expected rule IDs"}


def cmd_check() -> int:
    checks = [
        check_selftest(),
        check_lint_wiring(),
    ]
    errors = [f"{item['name']}: {item['detail']}" for item in checks if item["status"] == "failed"]
    payload = {
        "schema_version": 1,
        "skill": "super-asd-ste100",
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
