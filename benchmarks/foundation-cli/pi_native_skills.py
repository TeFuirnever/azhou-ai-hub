"""Prove project installation, discovery, and explicit Skill expansion in native Pi.

Run from a clean Hub checkout with the repository Python and Pi 1.11.0:
  python -B benchmarks/foundation-cli/pi_native_skills.py --pi /path/to/pi

The anonymous fixture provider is loopback-only. The test does not give a model
tools, send data off the machine, or certify that a model follows the Skill.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import threading

ROOT = Path(__file__).resolve().parents[2]
ACK = "PI_SKILL_ACK"
PINNED_PI = "1.11.0"


def run(command, *, cwd, env, input_text=None):
    return subprocess.run(
        command, cwd=cwd, env=env, text=True, encoding="utf-8",
        capture_output=True, timeout=25, input=input_text,
    )


def checked(result):
    if result.returncode:
        raise RuntimeError(f"command failed ({result.returncode}): {result.stderr.strip()}")
    return result.stdout


def fingerprints(path):
    paths = sorted(path.rglob("*"))
    if any(file.is_symlink() for file in paths):
        raise RuntimeError("Skill package unexpectedly contains a symbolic link")
    return {
        str(file.relative_to(path)): (
            file.lstat().st_mode & 0o111, sha256(file.read_bytes()).hexdigest()
        )
        for file in paths if file.is_file()
    }


class Fixture(BaseHTTPRequestHandler):
    def log_message(self, *_args):
        pass

    def do_POST(self):
        if self.path != "/v1/chat/completions":
            self.send_error(404)
            return
        payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.requests.append(payload)
        chunk = {
            "id": "hub-pi-test", "object": "chat.completion.chunk", "created": 1,
            "model": "fixture", "choices": [{
                "index": 0, "delta": {"role": "assistant", "content": ACK},
                "finish_reason": "stop",
            }],
        }
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        self.wfile.write(f"data: {json.dumps(chunk)}\n\ndata: [DONE]\n\n".encode())


def install(name, target, *, cwd, env):
    setup = [
        sys.executable, "-B", str(ROOT / "scripts/azhou_hub.py"), "setup",
        "--target", str(target), "--mode", "copy", "--managed", "--skill", name, "--json",
    ]
    plan = json.loads(checked(run(setup, cwd=cwd, env=env)))
    result = json.loads(checked(run(
        [*setup, "--apply", "--plan-id", plan["planId"]], cwd=cwd, env=env
    )))
    if result["status"] != "pass" or not Path(result["receipt"]).is_file():
        raise RuntimeError(f"{name}: no managed installation receipt")
    expected = fingerprints(ROOT / "skills" / name)
    observed = fingerprints(target / name)
    if observed != expected:
        raise RuntimeError(f"{name}: installed paths, bytes, or executable mode differ")
    return len(expected)


def probe_installed_packages(target, *, cwd, env):
    linter = target / "super-asd-ste100/scripts/ste-lint.py"
    sample = cwd / "ste-negative.md"
    sample.write_text("This seamless tool works; use it.\n", encoding="utf-8")
    lint = run([sys.executable, "-B", str(linter), "--json", str(sample)], cwd=cwd, env=env)
    rules = {row["rule"] for row in json.loads(lint.stdout)["violations"]}
    if lint.returncode != 1 or not {"semicolon", "marketing-adjective"} <= rules:
        raise RuntimeError("installed ASD-STE100 failed the negative control")

    mark = target / "super-makers-mark/scripts/mark.py"
    preview = [sys.executable, "-B", str(mark), "preview", "--declared-origin", "pi"]
    if "AI assistance: Pi" not in checked(run(preview, cwd=cwd, env=env)):
        raise RuntimeError("installed Maker's Mark lost declared Pi provenance")
    rejected = run(
        [sys.executable, "-B", str(mark), "add", "--declared-origin", "pi"],
        cwd=cwd, env=env, input_text="# unchanged\n",
    )
    if rejected.returncode != 2 or rejected.stdout:
        raise RuntimeError("installed Maker's Mark modified unreviewed input")


def message_text(payload):
    if payload.get("tools"):
        raise RuntimeError("unexpected tools in loopback request")
    content = next(row["content"] for row in reversed(payload["messages"])
                   if row["role"] == "user")
    if isinstance(content, str):
        return content
    return "\n".join(part["text"] for part in content if part.get("type") == "text")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pi", type=Path, required=True)
    args = parser.parse_args()
    pi = str(args.pi.resolve(strict=True))
    names = sorted(path.parent.name for path in ROOT.glob("skills/*/SKILL.md"))
    if not names:
        raise RuntimeError("no canonical Skill packages found")
    with tempfile.TemporaryDirectory(prefix="hub-pi-native-") as temporary:
        home = Path(temporary).resolve()
        project = home / "project"
        profile = home / "profile"
        project.mkdir()
        profile.mkdir()
        target = project / ".agents" / "skills"
        env = {
            "HOME": str(home), "PATH": str(args.pi.absolute().parent) + os.pathsep + os.defpath,
            "PI_OFFLINE": "1", "PYTHONDONTWRITEBYTECODE": "1",
        }
        node = shutil.which("node")
        if node:
            env["PATH"] = str(Path(node).resolve().parent) + os.pathsep + env["PATH"]
        version = checked(run([pi, "--version"], cwd=project, env=env)).strip()
        if version != PINNED_PI:
            raise RuntimeError(f"expected Pi {PINNED_PI}, found {version}")
        files = {name: install(name, target, cwd=project, env=env) for name in names}
        print(f"Installed and byte-checked {len(files)} managed packages ({sum(files.values())} files).", flush=True)
        probe_installed_packages(target, cwd=project, env=env)
        print("Installed package probes: ASD-STE100 lint negative and Maker\u0027s Mark preview/write hold passed.", flush=True)
        with ThreadingHTTPServer(("127.0.0.1", 0), Fixture) as server:
            server.requests = []
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                config = {"providers": {"pi-loopback": {
                    "baseUrl": f"http://127.0.0.1:{server.server_port}/v1",
                    "api": "openai-completions", "apiKey": "fixture-not-a-secret",
                    "models": [{"id": "fixture"}],
                }}}
                (profile / "models.json").write_text(json.dumps(config), encoding="utf-8")
                base = [
                    pi, "--agent-dir", str(profile), "--offline", "--no-session",
                    "--no-tools", "--no-extensions", "--no-mcp", "--no-context-files",
                    "--provider", "pi-loopback", "--model", "fixture",
                ]
                for approved in (False, True):
                    trust = "--approve" if approved else "--no-approve"
                    catalog_command = [*base, trust, "--mode", "rpc"]
                    catalog_input = json.dumps({"id": "catalog", "type": "get_commands"}) + "\n"
                    catalog = checked(subprocess.run(
                        catalog_command, cwd=project, env=env, input=catalog_input,
                        text=True, encoding="utf-8", capture_output=True, timeout=25,
                    ))
                    rows = [json.loads(line) for line in catalog.splitlines() if line.startswith("{")]
                    commands = next(row["data"]["commands"] for row in rows
                                    if row.get("id") == "catalog" and row.get("success"))
                    found = {row["name"].removeprefix("skill:"): row["sourceInfo"]
                             for row in commands if row.get("source") == "skill"}
                    if set(found) != (set(names) if approved else set()):
                        raise RuntimeError(f"unexpected project catalog with {trust}: {sorted(found)}")
                    for name, info in found.items():
                        if info["scope"] != "project" or Path(info["path"]) != target / name / "SKILL.md":
                            raise RuntimeError(f"{name}: not the installed project path")
                for name in names:
                    nonce = f"PI_NATIVE_VERIFY_{name}"
                    request_count = len(server.requests)
                    output = checked(run(
                        [*base, "--approve", "--print", f"/skill:{name} {nonce}"],
                        cwd=project, env=env,
                    ))
                    if output.strip() != ACK or len(server.requests) != request_count + 1:
                        raise RuntimeError(f"{name}: missing fixture acknowledgement or request")
                    prompt = message_text(server.requests[-1])
                    location = target / name / "SKILL.md"
                    expected_text = re.split(r"(?m)^---\s*$", location.read_text(encoding="utf-8"), maxsplit=2)[-1].strip()
                    opening = f'<skill name="{name}" location="{location}">'
                    inside, separator, argument = prompt.partition("</skill>")
                    if (not inside.startswith(opening) or not inside.rstrip().endswith(expected_text)
                            or not separator or argument.strip() != nonce):
                        raise RuntimeError(f"{name}: native expansion did not match installed body and arguments")
                probe = f"/skill:{names[0]} PI_UNTRUSTED_NEGATIVE"
                request_count = len(server.requests)
                run([*base, "--no-approve", "--print", probe], cwd=project, env=env)
                denied_requests = server.requests[request_count:]
                if len(denied_requests) > 1 or any(message_text(row).strip() != probe for row in denied_requests):
                    raise RuntimeError("Pi changed or expanded an untrusted project Skill request")
            finally:
                server.shutdown()
                thread.join()
    print(f"Pi {version}: {len(names)} exact expansions, exact project catalog, untrusted negative passed.")


if __name__ == "__main__":
    main()
