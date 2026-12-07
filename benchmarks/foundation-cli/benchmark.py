"""Deterministic shared wiring benchmark for the four Foundation CLI skills.

Fixtures prove verifier wiring only; they never evaluate real model routing
or host installation outcomes.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILLS = (
    "super-azhou-info",
    "super-azhou-doctor",
    "super-azhou-setup",
    "super-azhou-verify",
)
HUB_CLI = ROOT / "scripts" / "azhou_hub.py"
GATE_VALIDATOR = ROOT / "skills" / "super-azhou-verify" / "scripts" / "check-gate-report.py"
TEST_FILES = (
    "tests/test_azhou_hub.py",
    "tests/test_azhou_hub_install_cli.py",
    "tests/test_azhou_hub_lifecycle_cli.py",
    "tests/test_azhou_hub_windows_uninstall.py",
    "tests/test_azhou_verify_gate_report.py",
)


def single_package_digest(skill_name: str) -> str:
    skill_dir = ROOT / "skills" / skill_name
    digest = hashlib.sha256()
    for path in sorted(skill_dir.rglob("*")):
        if path.is_file() and "__pycache__" not in path.parts:
            rel = path.relative_to(skill_dir).as_posix().encode("utf-8")
            digest.update(rel + b"\0" + path.read_bytes() + b"\0")
    return digest.hexdigest()


def package_digests() -> dict[str, str]:
    return {name: single_package_digest(name) for name in SKILLS}


def combined_digest(digests: dict[str, str]) -> str:
    h = hashlib.sha256()
    for name in sorted(digests):
        h.update(f"{name}:{digests[name]}\n".encode("utf-8"))
    return h.hexdigest()


def check_foundation_packages_contract() -> dict[str, str]:
    missing: list[str] = []
    unwired: list[str] = []
    for name in SKILLS:
        skill_md = ROOT / "skills" / name / "SKILL.md"
        if not skill_md.is_file():
            missing.append(f"skills/{name}/SKILL.md")
            continue
        text = skill_md.read_text(encoding="utf-8")
        if "scripts/azhou_hub.py" not in text and "scripts/verify.py" not in text:
            unwired.append(name)
    if not GATE_VALIDATOR.is_file():
        missing.append("skills/super-azhou-verify/scripts/check-gate-report.py")
    if missing or unwired:
        return {
            "name": "foundation_packages_contract",
            "status": "failed",
            "detail": f"missing={missing} unwired={unwired}",
        }
    return {
        "name": "foundation_packages_contract",
        "status": "passed",
        "detail": "all 4 Foundation adapters reference Foundation CLI and validator helper exists",
    }


def check_azhou_hub_cli_help_and_version() -> dict[str, str]:
    help_res = subprocess.run(
        [sys.executable, str(HUB_CLI), "--help"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=15,
        check=False,
    )
    if help_res.returncode != 0 or "usage" not in (help_res.stdout + help_res.stderr).lower():
        return {
            "name": "azhou_hub_cli_help_and_version",
            "status": "failed",
            "detail": f"--help failed: exit {help_res.returncode}",
        }

    version_res = subprocess.run(
        [sys.executable, str(HUB_CLI), "version", "--json"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=15,
        check=False,
    )
    if version_res.returncode != 0:
        return {
            "name": "azhou_hub_cli_help_and_version",
            "status": "failed",
            "detail": f"version --json failed: {version_res.stderr.strip()}",
        }
    version_data = json.loads(version_res.stdout)
    if version_data.get("schema_version") != "azhou-ai-hub.version.v1":
        return {
            "name": "azhou_hub_cli_help_and_version",
            "status": "failed",
            "detail": f"unexpected version schema: {version_data.get('schema_version')!r}",
        }

    info_res = subprocess.run(
        [sys.executable, str(HUB_CLI), "info", "--json"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=15,
        check=False,
    )
    if info_res.returncode != 0:
        return {
            "name": "azhou_hub_cli_help_and_version",
            "status": "failed",
            "detail": f"info --json failed: {info_res.stderr.strip()}",
        }
    info_data = json.loads(info_res.stdout)
    if info_data.get("schema_version") != "azhou-ai-hub.info.v1" or not set(SKILLS).issubset(
        set(info_data.get("installable_skills", []))
    ):
        return {
            "name": "azhou_hub_cli_help_and_version",
            "status": "failed",
            "detail": "info --json did not report expected schema_version or Foundation skills",
        }
    return {
        "name": "azhou_hub_cli_help_and_version",
        "status": "passed",
        "detail": "azhou_hub.py --help, version --json, and info --json verified read-only",
    }


def check_azhou_verify_gate_report_wiring() -> dict[str, str]:
    green = subprocess.run(
        [sys.executable, str(GATE_VALIDATOR), "--exit-code", "0"],
        input="NOTE: 2 test(s) skipped\nverification passed\n",
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=15,
        check=False,
    )
    if green.returncode != 0 or "verdict: green" not in green.stdout or "skipped:" not in green.stdout:
        return {
            "name": "azhou_verify_gate_report_wiring",
            "status": "failed",
            "detail": f"green capture rejected: exit={green.returncode} out={green.stdout!r}",
        }

    contradiction = subprocess.run(
        [sys.executable, str(GATE_VALIDATOR), "--exit-code", "0"],
        input="FAILED: unit tests (exit 1)\nverification passed\n",
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=15,
        check=False,
    )
    if contradiction.returncode != 1 or "verdict: red" not in contradiction.stdout:
        return {
            "name": "azhou_verify_gate_report_wiring",
            "status": "failed",
            "detail": f"contradiction capture not rejected: exit={contradiction.returncode}",
        }
    return {
        "name": "azhou_verify_gate_report_wiring",
        "status": "passed",
        "detail": "check-gate-report.py preserved skip lines and rejected contradictory verdict",
    }


def check_foundation_test_suite_wiring() -> dict[str, str]:
    missing = [rel for rel in TEST_FILES if not (ROOT / rel).is_file() or (ROOT / rel).stat().st_size == 0]
    if missing:
        return {
            "name": "foundation_test_suite_wiring",
            "status": "failed",
            "detail": f"missing or empty Foundation test files: {missing}",
        }
    return {
        "name": "foundation_test_suite_wiring",
        "status": "passed",
        "detail": f"all {len(TEST_FILES)} Foundation CLI regression suites present",
    }


def cmd_check() -> int:
    digests = package_digests()
    checks = [
        check_foundation_packages_contract(),
        check_azhou_hub_cli_help_and_version(),
        check_azhou_verify_gate_report_wiring(),
        check_foundation_test_suite_wiring(),
    ]
    errors = [f"{item['name']}: {item['detail']}" for item in checks if item["status"] == "failed"]
    payload = {
        "schema_version": 1,
        "suite": "foundation-cli",
        "skills": list(SKILLS),
        "note": "fixtures prove verifier wiring only",
        "package_digest": combined_digest(digests),
        "package_digests": digests,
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
