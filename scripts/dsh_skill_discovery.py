"""Read the native DSH Web catalog in a disposable, authenticated local runtime."""

from __future__ import annotations

from contextlib import contextmanager, suppress
from http.client import HTTPException
from http.cookiejar import CookieJar
import json
import os
from pathlib import Path
import re
from shutil import which
import signal
import subprocess
import tempfile
import time
from urllib.parse import parse_qs, urlsplit
from urllib.request import (
    HTTPCookieProcessor, HTTPRedirectHandler, ProxyHandler, Request, build_opener,
)
from uuid import uuid4

if __package__:
    from .harness_skill_discovery import DiscoveryError, SkillEntry
else:
    from harness_skill_discovery import DiscoveryError, SkillEntry


SUPPORTED_VERSION = "0.2.2-rc.5"
STARTUP_TIMEOUT = 15
RPC_TIMEOUT = 5
REPLY_LIMIT = 2 * 1024 * 1024
STARTUP_LIMIT = 128 * 1024
LAUNCH_LINE = re.compile(rb"^dsh web: (http://127\.0\.0\.1:[0-9]+/[^\s]*)\r?\n", re.MULTILINE)


def _launch_url(process: subprocess.Popen, output: int) -> str:
    deadline = time.monotonic() + STARTUP_TIMEOUT
    while time.monotonic() < deadline:
        log = os.pread(output, STARTUP_LIMIT + 1, 0)
        if len(log) > STARTUP_LIMIT:
            raise DiscoveryError("DeepSeek Harness Web exceeded the startup output limit.")
        if match := LAUNCH_LINE.search(log):
            return match[1].decode("ascii")
        if process.poll() is not None:
            raise DiscoveryError("DeepSeek Harness Web exited before starting its catalog. Check the CLI and Node versions.")
        time.sleep(0.05)
    raise DiscoveryError("DeepSeek Harness Web did not start in time.")


class _SameLoopback(HTTPRedirectHandler):
    def __init__(self, port: int) -> None:
        self.port = port

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urlsplit(newurl)
        if (target.scheme, target.hostname, target.port, target.username) != ("http", "127.0.0.1", self.port, None):
            raise DiscoveryError("DeepSeek Harness Web tried to redirect beyond this local probe.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _rpc(opener, origin: str, method: str, request: dict) -> dict:
    rpc_id = str(uuid4())
    data = json.dumps({
        "type": "client-request", "rpcId": rpc_id, "method": method,
        "payload": {"args": {"request": request}},
    }).encode()
    request_message = Request(
        origin + "/api/" + method, data,
        {"Content-Type": "application/json", "Origin": origin}, method="POST",
    )
    with opener.open(request_message, timeout=RPC_TIMEOUT) as response:
        raw = response.read(REPLY_LIMIT + 1)
    if len(raw) > REPLY_LIMIT:
        raise DiscoveryError("DeepSeek Harness Web exceeded the catalog response limit.")
    envelope = json.loads(raw)
    if not isinstance(envelope, dict) or envelope.get("type") != "server-response" or envelope.get("rpcId") != rpc_id:
        raise DiscoveryError("DeepSeek Harness Web returned an unrelated RPC response.")
    result = envelope.get("result")
    if not isinstance(result, dict) or result.get("ok") is not True or not isinstance(result.get("value"), dict):
        raise DiscoveryError(f"DeepSeek Harness Web did not complete {method}.")
    return result["value"]


@contextmanager
def _owned_process(executable: str, arguments: list[str], home: Path):
    env = {
        "HOME": str(home), "PATH": os.environ.get("PATH", os.defpath), "TMPDIR": str(home),
        "DSH_HOME": str(home / "dsh"), "DSH_AGENTS_HOME": str(home / "agents"),
        "DSH_TELEMETRY_DISABLED": "1",
    }
    with tempfile.TemporaryFile(dir=home) as output:
        process = subprocess.Popen(
            [executable, *arguments], cwd=home, env=env, start_new_session=True,
            stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.STDOUT,
        )
        try:
            yield process, output.fileno()
        finally:
            with suppress(ProcessLookupError):
                os.killpg(process.pid, signal.SIGKILL)
            try:
                process.wait(timeout=1)
            except subprocess.TimeoutExpired as exc:
                raise DiscoveryError("Could not confirm that the DeepSeek Harness catalog process stopped.") from exc


def _catalog(executable: str, project: Path, home: Path) -> list:
    with _owned_process(executable, ["--version"], home) as (process, output):
        try:
            exit_code = process.wait(timeout=RPC_TIMEOUT)
        except subprocess.TimeoutExpired as exc:
            raise DiscoveryError("DeepSeek Harness CLI did not report a version in time.") from exc
        if exit_code != 0 or os.pread(output, 64, 0).strip() != SUPPORTED_VERSION.encode():
            raise DiscoveryError(f"This catalog probe requires the verified DeepSeek Harness CLI {SUPPORTED_VERSION}.")
    arguments = ["--profile", "web", "--no-open", "--host", "127.0.0.1", "--port", "0"]
    with _owned_process(executable, arguments, home) as (process, output):
        launch_url = _launch_url(process, output)
        parsed = urlsplit(launch_url)
        tokens = parse_qs(parsed.query).get("token", [])
        if not parsed.port or parsed.path != "/" or parsed.fragment or len(tokens) != 1:
            raise DiscoveryError("DeepSeek Harness Web did not provide its local launch authorization.")
        origin = f"http://127.0.0.1:{parsed.port}"
        opener = build_opener(ProxyHandler({}), _SameLoopback(parsed.port), HTTPCookieProcessor(CookieJar()))
        with opener.open(launch_url, timeout=RPC_TIMEOUT):
            pass
        session = _rpc(opener, origin, "session/create", {"cwd": str(project)})
        session_id = session.get("sessionId")
        if not isinstance(session_id, str) or not session_id:
            raise DiscoveryError("DeepSeek Harness Web did not establish a blank project session.")
        rows = _rpc(opener, origin, "skills/list", {"sessionId": session_id}).get("skills")
        if not isinstance(rows, list):
            raise DiscoveryError("DeepSeek Harness Web did not return a Skill catalog.")
        return rows


def read_skills(project: Path, names: set[str]) -> tuple[list[SkillEntry], bool]:
    if os.name != "posix":
        raise DiscoveryError("This DeepSeek Harness catalog probe requires a POSIX subprocess. It is verified on macOS.")
    executable = which("dsh")
    if executable is None:
        raise DiscoveryError("DeepSeek Harness CLI is unavailable. Make the official dsh executable available in this terminal.")
    try:
        with tempfile.TemporaryDirectory(prefix="azhou-dsh-catalog-") as directory:
            rows = _catalog(os.path.abspath(executable), project, Path(directory).resolve())
    except (OSError, ValueError, HTTPException) as exc:
        raise DiscoveryError("Could not read the authenticated DeepSeek Harness Web Skill catalog.") from exc

    entries: list[SkillEntry] = []
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("name"), str):
            raise DiscoveryError("DeepSeek Harness returned an invalid catalog entry.")
        name = row["name"]
        if name not in names:
            continue
        path = row.get("path")
        expected = {project / layout / "skills" / name / "SKILL.md" for layout in (".agents", ".dsh")}
        if not isinstance(path, str) or Path(path) not in expected:
            raise DiscoveryError("DeepSeek Harness did not prove project scope for a selected Skill.")
        entries.append(SkillEntry(name=name, path=path, scope="project", enabled=True))
    return entries, False
