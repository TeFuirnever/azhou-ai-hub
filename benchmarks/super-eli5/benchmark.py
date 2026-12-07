"""Deterministic wiring benchmark for super-eli5.

Fixtures prove verifier wiring only; they never evaluate explanatory clarity
or visual quality for zero-background readers.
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
SKILL_DIR = ROOT / "skills" / "super-eli5"
CHECKER = SKILL_DIR / "scripts" / "check_audience.py"


def package_digest() -> str:
    digest = hashlib.sha256()
    for path in sorted(SKILL_DIR.rglob("*")):
        if path.is_file():
            rel = path.relative_to(SKILL_DIR).as_posix().encode("utf-8")
            digest.update(rel + b"\0" + path.read_bytes() + b"\0")
    return digest.hexdigest()


def check_audience_wiring() -> list[dict[str, str]]:
    results: list[dict[str, str]] = []
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        ok_html = root / "ok.html"
        ok_html.write_text(
            '<html><head><meta name="eli5-audience" content="zero-background"></head>'
            "<body><h1>Picture</h1><p>One small sketch shows how messages travel.</p></body></html>",
            encoding="utf-8",
        )
        good = subprocess.run(
            [sys.executable, str(CHECKER), str(ok_html)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=15,
            check=False,
        )
        if good.returncode != 0:
            results.append({"name": "audience_compliant", "status": "failed", "detail": f"compliant fixture exited {good.returncode}: {good.stdout or good.stderr}"})
        else:
            payload = json.loads(good.stdout)
            if not payload.get("pass"):
                results.append({"name": "audience_compliant", "status": "failed", "detail": "compliant fixture JSON pass was false"})
            else:
                results.append({"name": "audience_compliant", "status": "passed", "detail": "compliant HTML passed check_audience.py with exit 0"})

        bad_html = root / "bad.html"
        bad_html.write_text("<html><body><p>" + ("word " * 30) + "</p></body></html>", encoding="utf-8")
        bad = subprocess.run(
            [sys.executable, str(CHECKER), str(bad_html)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=15,
            check=False,
        )
        if bad.returncode != 1:
            results.append({"name": "audience_noncompliant", "status": "failed", "detail": f"expected exit 1, got {bad.returncode}"})
        else:
            payload = json.loads(bad.stdout)
            if payload.get("pass") is not False:
                results.append({"name": "audience_noncompliant", "status": "failed", "detail": "noncompliant fixture JSON pass was not false"})
            else:
                results.append({"name": "audience_noncompliant", "status": "passed", "detail": "noncompliant HTML failed closed with exit 1"})

        missing = subprocess.run(
            [sys.executable, str(CHECKER), str(root / "missing.html")],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=15,
            check=False,
        )
        if missing.returncode != 2:
            results.append({"name": "audience_unreadable", "status": "failed", "detail": f"expected exit 2 for missing file, got {missing.returncode}"})
        else:
            results.append({"name": "audience_unreadable", "status": "passed", "detail": "missing file failed closed with exit 2"})
    return results


def cmd_check() -> int:
    checks = check_audience_wiring()
    errors = [f"{item['name']}: {item['detail']}" for item in checks if item["status"] == "failed"]
    payload = {
        "schema_version": 1,
        "skill": "super-eli5",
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
