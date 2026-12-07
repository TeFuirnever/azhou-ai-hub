"""Deterministic wiring benchmark for super-rederive.

Fixtures prove verifier wiring only; they never evaluate real codebase lesson
quality or model reasoning.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL_DIR = ROOT / "skills" / "super-rederive"
SCRIPTS = SKILL_DIR / "scripts"
EXPECTED_HISTORY_SHA256 = "12025e3d8eb3f6d3e1c9ba38dfc348f2022dcef59dd793ee5880a5fceb1e8b8d"


def package_digest() -> str:
    digest = hashlib.sha256()
    for path in sorted(SKILL_DIR.rglob("*")):
        if path.is_file():
            rel = path.relative_to(SKILL_DIR).as_posix().encode("utf-8")
            digest.update(rel + b"\0" + path.read_bytes() + b"\0")
    return digest.hexdigest()


def check_structure_analysis() -> dict[str, str]:
    with tempfile.TemporaryDirectory() as directory:
        proj = Path(directory) / "proj"
        proj.mkdir()
        (proj / "core.py").write_text("VALUE = 1\n", encoding="utf-8")
        (proj / "app.py").write_text("import core\nprint(core.VALUE)\n", encoding="utf-8")
        result = subprocess.run(
            [sys.executable, str(SCRIPTS / "structure.py"), str(proj)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=15,
            check=False,
        )
        if result.returncode != 0:
            detail = (result.stderr or result.stdout).strip() or f"exit {result.returncode}"
            return {"name": "structure_analysis_wiring", "status": "failed", "detail": detail}
        if "## Code size" not in result.stdout or "source files: 2" not in result.stdout:
            return {"name": "structure_analysis_wiring", "status": "failed", "detail": f"unexpected structure output: {result.stdout[:200]}"}
    return {"name": "structure_analysis_wiring", "status": "passed", "detail": "structure.py analyzed synthetic 2-file project"}


def check_runtime_state_parity() -> dict[str, str]:
    root_copy = ROOT / "scripts" / "azhou_runtime_state.py"
    skill_copy = SCRIPTS / "azhou_runtime_state.py"
    if not skill_copy.is_file() or root_copy.read_bytes() != skill_copy.read_bytes():
        return {"name": "runtime_state_parity", "status": "failed", "detail": "packaged azhou_runtime_state.py differs from scripts/azhou_runtime_state.py"}
    return {"name": "runtime_state_parity", "status": "passed", "detail": "packaged azhou_runtime_state.py is byte-identical to root"}


def check_history_reference() -> dict[str, str]:
    history = SCRIPTS / "history.sh"
    if not history.is_file():
        return {"name": "history_reference_script", "status": "failed", "detail": "scripts/history.sh missing"}
    actual = hashlib.sha256(history.read_bytes()).hexdigest()
    if actual != EXPECTED_HISTORY_SHA256:
        return {"name": "history_reference_script", "status": "failed", "detail": f"history.sh digest drift: {actual}"}
    if os.name == "nt":
        return {"name": "history_reference_script", "status": "skipped", "detail": "POSIX-only sh -n check skipped on Windows"}
    sh_bin = shutil.which("sh")
    if not sh_bin:
        return {"name": "history_reference_script", "status": "skipped", "detail": "sh binary not available"}
    result = subprocess.run(
        [sh_bin, "-n", str(history)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=10,
        check=False,
    )
    if result.returncode != 0:
        return {"name": "history_reference_script", "status": "failed", "detail": f"sh -n failed: {result.stderr.strip()}"}
    return {"name": "history_reference_script", "status": "passed", "detail": "history.sh SHA-256 matched and POSIX shell syntax passed"}


def cmd_check() -> int:
    checks = [
        check_structure_analysis(),
        check_runtime_state_parity(),
        check_history_reference(),
    ]
    errors = [f"{item['name']}: {item['detail']}" for item in checks if item["status"] == "failed"]
    payload = {
        "schema_version": 1,
        "skill": "super-rederive",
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
