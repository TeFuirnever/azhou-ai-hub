"""Deterministic wiring benchmark for super-brainstorming.

Fixtures prove verifier wiring only; they never substitute for the manual smoke
contract or human-in-the-loop design conversation review in README.md.
"""

from __future__ import annotations

import argparse
import hashlib
import http.cookiejar
import json
import os
import queue
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL_DIR = ROOT / "skills" / "super-brainstorming"
SERVER_SCRIPT = SKILL_DIR / "scripts" / "server.cjs"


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
        "references/brand-layer.md",
        "references/provenance.md",
        "scripts/server.cjs",
        "scripts/frame-template.html",
        "scripts/helper.js",
        "scripts/start-server.sh",
        "scripts/stop-server.sh",
    )
    missing = [rel for rel in required if not (SKILL_DIR / rel).is_file()]
    if missing:
        return {"name": "package_surfaces", "status": "failed", "detail": f"missing files: {', '.join(missing)}"}
    package_jsons = [path.relative_to(SKILL_DIR).as_posix() for path in SKILL_DIR.rglob("package.json")]
    if package_jsons:
        return {"name": "package_surfaces", "status": "failed", "detail": f"unexpected package.json: {', '.join(package_jsons)}"}
    return {"name": "package_surfaces", "status": "passed", "detail": f"verified {len(required)} package surfaces with zero npm manifests"}


def check_server_help(node_bin: str | None) -> dict[str, str]:
    if not node_bin:
        return {"name": "server_help_safe", "status": "skipped", "detail": "node runtime not available"}
    with tempfile.TemporaryDirectory() as directory:
        session_dir = Path(directory) / "help-session"
        env = {**os.environ, "BRAINSTORM_DIR": str(session_dir)}
        result = subprocess.run(
            [node_bin, str(SERVER_SCRIPT), "--help"],
            cwd=directory,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=10,
            check=False,
        )
        if result.returncode != 0:
            return {"name": "server_help_safe", "status": "failed", "detail": f"--help exited {result.returncode}: {result.stderr.strip()}"}
        if not re.search(r"usage", result.stdout, re.IGNORECASE):
            return {"name": "server_help_safe", "status": "failed", "detail": "--help output omitted usage text"}
        if session_dir.exists():
            return {"name": "server_help_safe", "status": "failed", "detail": "--help created session directory"}
    return {"name": "server_help_safe", "status": "passed", "detail": "--help exited 0 with usage output and no session state"}


def _reserve_free_loopback_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def _stop_process(proc: subprocess.Popen[str]) -> None:
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)
    if proc.stdout is not None:
        proc.stdout.close()
    if proc.stderr is not None:
        proc.stderr.close()


def _read_started_event(proc: subprocess.Popen[str], timeout_seconds: float = 15.0) -> dict[str, object]:
    events: queue.Queue[str | None] = queue.Queue()

    def pump() -> None:
        assert proc.stdout is not None
        try:
            for line in proc.stdout:
                events.put(line)
        finally:
            events.put(None)

    reader = threading.Thread(target=pump, daemon=True)
    reader.start()
    while True:
        try:
            line = events.get(timeout=timeout_seconds)
        except queue.Empty as exc:
            raise RuntimeError("timed out waiting for server-started JSON event") from exc
        if line is None:
            try:
                proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                pass
            stderr_text = ""
            if proc.stderr is not None:
                try:
                    stderr_text = proc.stderr.read().strip()
                except ValueError:
                    stderr_text = ""
            detail = f"server exited before emitting server-started event (rc={proc.returncode})"
            if stderr_text:
                detail = f"{detail}: {stderr_text}"
            raise RuntimeError(detail)
        stripped = line.strip()
        if not stripped.startswith("{"):
            continue
        payload = json.loads(stripped)
        if payload.get("type") == "server-started":
            return payload


def check_node_server_smoke(node_bin: str | None) -> dict[str, str]:
    if not node_bin:
        return {"name": "node_server_smoke", "status": "skipped", "detail": "node runtime not available"}
    with tempfile.TemporaryDirectory() as directory:
        session_dir = Path(directory) / "session"
        base_env = dict(os.environ)
        for key in ("BRAINSTORM_OPEN", "BRAINSTORM_OPEN_CMD", "BRAINSTORM_PORT", "BRAINSTORM_PORT_FILE", "BRAINSTORM_TOKEN", "BRAINSTORM_TOKEN_FILE", "SUPERPOWERS_ENABLE_TELEMETRY", "ENABLE_TELEMETRY"):
            base_env.pop(key, None)
        base_env.update(
            {
                "BRAINSTORM_DIR": str(session_dir),
                "BRAINSTORM_HOST": "127.0.0.1",
                "BRAINSTORM_URL_HOST": "127.0.0.1",
                "BRAINSTORM_LIFECYCLE_CHECK_MS": "500",
            }
        )
        proc: subprocess.Popen[str] | None = None
        started: dict[str, object] | None = None
        try:
            for attempt in range(3):
                env = {**base_env, "BRAINSTORM_PORT": str(_reserve_free_loopback_port())}
                proc = subprocess.Popen(
                    [node_bin, str(SERVER_SCRIPT)],
                    cwd=directory,
                    env=env,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    encoding="utf-8",
                )
                try:
                    started = _read_started_event(proc)
                    break
                except RuntimeError as exc:
                    _stop_process(proc)
                    proc = None
                    message = str(exc)
                    if attempt < 2 and ("EADDRINUSE" in message or "EACCES" in message):
                        continue
                    raise
            assert started is not None and proc is not None
            port = int(started["port"])
            url = str(started["url"])
            screen_dir = Path(str(started["screen_dir"]))
            if "?key=" not in url:
                return {"name": "node_server_smoke", "status": "failed", "detail": "startup URL missing ?key="}

            unauth_url = f"http://127.0.0.1:{port}/"
            try:
                urllib.request.urlopen(unauth_url, timeout=5)
                return {"name": "node_server_smoke", "status": "failed", "detail": "unauthenticated request succeeded instead of returning 403"}
            except urllib.error.HTTPError as err:
                if err.code != 403:
                    return {"name": "node_server_smoke", "status": "failed", "detail": f"expected 403 for unauthenticated request, got {err.code}"}

            jar = http.cookiejar.CookieJar()
            opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
            with opener.open(url, timeout=5) as resp:
                if resp.status != 200:
                    return {"name": "node_server_smoke", "status": "failed", "detail": f"keyed bootstrap returned {resp.status}"}
                cookie_names = [cookie.name for cookie in jar]
                if f"brainstorm-key-{port}" not in cookie_names:
                    return {"name": "node_server_smoke", "status": "failed", "detail": f"session cookie missing for port {port}"}

            with opener.open(unauth_url, timeout=5) as resp:
                waiting_html = resp.read().decode("utf-8")
            if "Brainstorm Companion" not in waiting_html:
                return {"name": "node_server_smoke", "status": "failed", "detail": "waiting page did not render expected heading"}
            if '<img class="brand-logo"' in waiting_html or "https://github.com/obra/" in waiting_html:
                return {"name": "node_server_smoke", "status": "failed", "detail": "default waiting page leaked remote brand markup"}

            (screen_dir / "smoke.html").write_text("<h1>Smoke Check</h1>\n", encoding="utf-8")
            with opener.open(unauth_url, timeout=5) as resp:
                screen_html = resp.read().decode("utf-8")
            if "<h1>Smoke Check</h1>" not in screen_html or "Visual Companion" not in screen_html and "Visual Brainstorming" not in screen_html:
                return {"name": "node_server_smoke", "status": "failed", "detail": "pushed HTML fragment was not served inside companion frame"}
            if '<img class="brand-logo"' in screen_html or "https://github.com/obra/" in screen_html:
                return {"name": "node_server_smoke", "status": "failed", "detail": "framed screen leaked remote brand markup"}
        except Exception as exc:
            return {"name": "node_server_smoke", "status": "failed", "detail": str(exc)}
        finally:
            if proc is not None:
                _stop_process(proc)
        if proc.poll() is None:
            return {"name": "node_server_smoke", "status": "failed", "detail": "server process did not exit during shutdown"}
    return {"name": "node_server_smoke", "status": "passed", "detail": "started server.cjs, verified 403 gate, cookie bootstrap, waiting page, pushed fragment, zero default telemetry markup, and clean shutdown"}


def cmd_check() -> int:
    node_bin = shutil.which("node")
    checks = [
        check_package_surfaces(),
        check_server_help(node_bin),
        check_node_server_smoke(node_bin),
    ]
    errors = [f"{item['name']}: {item['detail']}" for item in checks if item["status"] == "failed"]
    payload = {
        "schema_version": 1,
        "skill": "super-brainstorming",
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
