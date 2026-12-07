"""Deterministic wiring benchmark for super-diagram-design.

Fixtures prove verifier wiring only; they never evaluate visual aesthetics or
model-generated layout quality.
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
SKILL_DIR = ROOT / "skills" / "super-diagram-design"
SCRIPTS = SKILL_DIR / "scripts"
SAMPLE_HTML = SKILL_DIR / "assets" / "example-flowchart.html"


def package_digest() -> str:
    digest = hashlib.sha256()
    for path in sorted(SKILL_DIR.rglob("*")):
        if path.is_file():
            rel = path.relative_to(SKILL_DIR).as_posix().encode("utf-8")
            digest.update(rel + b"\0" + path.read_bytes() + b"\0")
    return digest.hexdigest()


def check_self_check_wiring() -> dict[str, str]:
    script = SCRIPTS / "self_check.py"
    good = subprocess.run(
        [sys.executable, str(script), str(SAMPLE_HTML)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=20,
        check=False,
    )
    if good.returncode != 0:
        detail = (good.stderr or good.stdout).strip() or f"exit {good.returncode}"
        return {"name": "self_check_wiring", "status": "failed", "detail": f"sample HTML failed self_check: {detail}"}
    with tempfile.TemporaryDirectory() as directory:
        bad_html = Path(directory) / "bad.html"
        bad_html.write_text(
            '<!DOCTYPE html><html><body><svg role="img" aria-label="bad" viewBox="0 0 100 100"><title>bad</title><desc>bad</desc></svg><img src="https://example.com/x.png" alt="remote"></body></html>',
            encoding="utf-8",
        )
        bad = subprocess.run(
            [sys.executable, str(script), "--offline", str(bad_html)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=20,
            check=False,
        )
        if bad.returncode == 0:
            return {"name": "self_check_wiring", "status": "failed", "detail": "remote image fixture was not rejected by self_check"}
    return {"name": "self_check_wiring", "status": "passed", "detail": "example HTML passed self_check.py and remote-image fixture failed closed"}


def check_verify_geometry_wiring() -> dict[str, str]:
    result = subprocess.run(
        [sys.executable, str(SCRIPTS / "verify_geometry.py"), str(SAMPLE_HTML)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=20,
        check=False,
    )
    if result.returncode != 0:
        detail = (result.stderr or result.stdout).strip() or f"exit {result.returncode}"
        return {"name": "verify_geometry_wiring", "status": "failed", "detail": detail}
    return {"name": "verify_geometry_wiring", "status": "passed", "detail": "example HTML passed verify_geometry.py"}


def check_mermaid_extract_wiring() -> dict[str, str]:
    with tempfile.TemporaryDirectory() as directory:
        mmd = Path(directory) / "flow.mmd"
        mmd.write_text("flowchart LR\n  A[Client] --> B[Service]\n", encoding="utf-8")
        result = subprocess.run(
            [sys.executable, str(SCRIPTS / "mermaid_extract.py"), "--json", str(mmd)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=20,
            check=False,
        )
        if result.returncode != 0:
            detail = (result.stderr or result.stdout).strip() or f"exit {result.returncode}"
            return {"name": "mermaid_extract_wiring", "status": "failed", "detail": detail}
        payload = json.loads(result.stdout)
        if payload.get("diagrams_total") != 1 or not payload.get("diagrams"):
            return {"name": "mermaid_extract_wiring", "status": "failed", "detail": f"unexpected mermaid IR: {payload}"}
    return {"name": "mermaid_extract_wiring", "status": "passed", "detail": "mermaid_extract.py parsed synthetic flowchart IR"}


def check_export_svg_wiring() -> dict[str, str]:
    with tempfile.TemporaryDirectory() as directory:
        svg_out = Path(directory) / "out.svg"
        result = subprocess.run(
            [sys.executable, str(SCRIPTS / "export_svg.py"), str(SAMPLE_HTML), str(svg_out)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=20,
            check=False,
        )
        if result.returncode != 0 or not svg_out.is_file():
            detail = (result.stderr or result.stdout).strip() or f"exit {result.returncode}"
            return {"name": "export_svg_wiring", "status": "failed", "detail": detail}
        text = svg_out.read_text(encoding="utf-8")
        if "<svg" not in text or "</svg>" not in text:
            return {"name": "export_svg_wiring", "status": "failed", "detail": "exported SVG missing root element"}
    return {"name": "export_svg_wiring", "status": "passed", "detail": "export_svg.py wrote valid standalone SVG from example HTML"}


def cmd_check() -> int:
    checks = [
        check_self_check_wiring(),
        check_verify_geometry_wiring(),
        check_mermaid_extract_wiring(),
        check_export_svg_wiring(),
    ]
    errors = [f"{item['name']}: {item['detail']}" for item in checks if item["status"] == "failed"]
    payload = {
        "schema_version": 1,
        "skill": "super-diagram-design",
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
