"""Deterministic wiring benchmark for super-archify.

Fixtures prove verifier wiring only; they never measure diagram layout quality
or visual aesthetics.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL_DIR = ROOT / "skills" / "super-archify"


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
        "scripts/check-render-output.mjs",
        "renderers/workflow/render-workflow.mjs",
        "examples/agent-tool-call.workflow.json",
        "assets/template.html",
    )
    missing = [rel for rel in required if not (SKILL_DIR / rel).is_file()]
    if missing:
        return {"name": "package_surfaces", "status": "failed", "detail": f"missing files: {', '.join(missing)}"}
    return {"name": "package_surfaces", "status": "passed", "detail": f"verified {len(required)} package surfaces"}


def check_render_output_wiring(node_bin: str | None) -> dict[str, str]:
    if not node_bin:
        return {"name": "check_render_output_wiring", "status": "skipped", "detail": "node runtime not available"}
    renderer = SKILL_DIR / "renderers" / "workflow" / "render-workflow.mjs"
    sample_ir = SKILL_DIR / "examples" / "agent-tool-call.workflow.json"
    checker = SKILL_DIR / "scripts" / "check-render-output.mjs"
    with tempfile.TemporaryDirectory() as directory:
        rendered = Path(directory) / "rendered.html"
        render_res = subprocess.run(
            [node_bin, str(renderer), str(sample_ir), str(rendered)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
            check=False,
        )
        if render_res.returncode != 0 or not rendered.is_file():
            detail = (render_res.stderr or render_res.stdout).strip() or f"exit {render_res.returncode}"
            return {"name": "check_render_output_wiring", "status": "failed", "detail": f"renderer failed: {detail}"}
        good_res = subprocess.run(
            [node_bin, str(checker), str(rendered)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
            check=False,
        )
        if good_res.returncode != 0:
            return {"name": "check_render_output_wiring", "status": "failed", "detail": f"checker rejected rendered fixture: {good_res.stdout or good_res.stderr}"}
        good_payload = json.loads(good_res.stdout)
        if not good_payload.get("ok"):
            return {"name": "check_render_output_wiring", "status": "failed", "detail": "checker JSON ok was not true"}

        broken = Path(directory) / "broken.html"
        broken.write_text("<html><body>broken</body></html>\n", encoding="utf-8")
        bad_res = subprocess.run(
            [node_bin, str(checker), str(broken)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
            check=False,
        )
        if bad_res.returncode == 0:
            return {"name": "check_render_output_wiring", "status": "failed", "detail": "checker accepted broken HTML fixture"}
        bad_payload = json.loads(bad_res.stdout)
        if bad_payload.get("ok") is not False:
            return {"name": "check_render_output_wiring", "status": "failed", "detail": "broken fixture JSON ok was not false"}
    return {"name": "check_render_output_wiring", "status": "passed", "detail": "rendered workflow fixture passed check-render-output.mjs and broken HTML failed closed"}


def cmd_check() -> int:
    node_bin = shutil.which("node")
    checks = [
        check_package_surfaces(),
        check_render_output_wiring(node_bin),
    ]
    errors = [f"{item['name']}: {item['detail']}" for item in checks if item["status"] == "failed"]
    payload = {
        "schema_version": 1,
        "skill": "super-archify",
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
