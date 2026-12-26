import argparse
from contextlib import contextmanager
import fcntl
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import pty
import re
import select
import shutil
import struct
import subprocess
import tempfile
import termios
import threading
import time
import unicodedata


ROOT = Path(__file__).resolve().parents[1]
ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]|\x1b\][^\x07]*(?:\x07|\x1b\\)")


class MockProvider(BaseHTTPRequestHandler):
    requests = 0

    def log_message(self, *_args):
        pass

    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        assert self.path == "/v1/chat/completions"
        type(self).requests += 1
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()

        def chunk(choices, usage=None):
            payload = dict(id="fixture", object="chat.completion.chunk", created=1,
                           model="workbench-fixture", choices=choices)
            if usage is not None:
                payload["usage"] = usage
            self.wfile.write(("data: " + json.dumps(payload) + "\n\n").encode())

        chunk([dict(index=0, delta=dict(role="assistant", content="WORKBENCH_OK 你好"), finish_reason=None)])
        chunk([dict(index=0, delta={}, finish_reason="stop")])
        chunk([], dict(prompt_tokens=120, completion_tokens=7, total_tokens=127,
                       prompt_tokens_details=dict(cached_tokens=30)))
        self.wfile.write(b"data: [DONE]\n\n")


@contextmanager
def local_provider():
    with HTTPServer(("127.0.0.1", 0), MockProvider) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}/v1"
        finally:
            server.shutdown()
            thread.join()


def tui(argv, cwd, env, *, want_widget, columns=80, chinese=False):
    master, slave = pty.openpty()
    fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 32, columns, 0, 0))
    process = subprocess.Popen(argv, cwd=cwd, env=env, stdin=slave, stdout=slave, stderr=slave)
    os.close(slave)
    captured = bytearray()
    finish = None
    deadline = time.monotonic() + 10
    try:
        while time.monotonic() < (finish or deadline):
            if not select.select([master], [], [], 0.1)[0]:
                continue
            try:
                data = os.read(master, 65536)
            except OSError:
                break
            if not data:
                break
            captured.extend(data)
            if b"WORKBENCH_OK" in captured and finish is None:
                finish = time.monotonic() + 0.6
    finally:
        process.terminate()
        try:
            process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
        os.close(master)
    plain = ANSI.sub("", captured.decode(errors="replace"))
    assert "WORKBENCH_OK" in plain, plain[-1600:]
    assert "你好" in plain, plain[-1600:]
    heading = "Workbench  本轮 " if chinese else "Workbench  Turn "
    assert (heading in plain) == want_widget, plain[-1600:]
    if want_widget:
        rows = re.findall(
            re.escape(heading) + (r"\d+\.\d{2} 秒(?:, [\d.]+ tok/s)?(?:   缓存命中率（最近请求） \d+%)?" if chinese else r"\d+\.\d{2}s, [\d.]+ tok/s(?:   Cache hit rate \(last request\) \d+%)?"),
            plain,
        )
        assert rows and "workbench-fixture" in plain, plain[-1600:]
        if columns <= 35:
            elapsed = re.escape(heading) + (r"\d+\.\d{2} 秒" if chinese else r"\d+\.\d{2}s")
            for match in re.finditer(elapsed, plain):
                suffix = plain[match.end():]
                assert not suffix.startswith(",") or re.match(r", \d+(?:\.\d+)? tok/s", suffix), suffix[:40]
        for row in rows:
            assert sum(2 if unicodedata.east_asian_width(char) in "WF" else 1 for char in row) <= columns, row
            cache_label = "缓存命中率（最近请求）" if chinese else "Cache hit rate (last request)"
            if columns >= 80:
                assert row.endswith(cache_label + " 25%") and "tok/s" in row, row
            if columns <= 35:
                assert cache_label not in row, row
        print(f"Pi TUI {columns} columns: {rows[-1]}")


def verify(pi):
    with tempfile.TemporaryDirectory(prefix="azhou-pi-native-") as scratch, local_provider() as endpoint:
        fixture = Path(scratch).resolve()
        project, home, profile = (fixture / name for name in ("project", "home", "profile"))
        for path in (project, home, profile, project / ".pi"):
            path.mkdir()
        package = fixture / "current"
        candidate = fixture / "candidate"
        for path in (package, candidate):
            shutil.copytree(ROOT / "plugins" / "pi", path)
        next_manifest = candidate / "package.json"
        metadata = json.loads(next_manifest.read_text(encoding="utf-8"))
        major, minor, patch = map(int, metadata["version"].split("."))
        metadata["version"] = f"{major}.{minor}.{patch + 1}"
        next_manifest.write_text(json.dumps(metadata), encoding="utf-8")
        unrelated = fixture / "unrelated"
        unrelated.mkdir()
        (unrelated / "package.json").write_text('{"name":"unrelated-fixture","pi":{"extensions":[]}}',
                                                 encoding="utf-8")
        subprocess.run(["git", "init", "-q", str(project)], check=True, env={"PATH": os.environ["PATH"]})
        user = profile / "settings.json"
        user.write_text('{"quietStartup":true}\n', encoding="utf-8")
        settings_file = project / ".pi/settings.json"
        settings_file.write_text(json.dumps({"packages": [str(unrelated)], "quietStartup": True}),
                                 encoding="utf-8")
        (profile / "models.json").write_text(json.dumps({"providers": {"workbench-local": {
            "baseUrl": endpoint, "api": "openai-completions", "apiKey": "loopback-fixture-only",
            "models": [{"id": "workbench-fixture"}],
        }}}), encoding="utf-8")
        env = {"HOME": str(home), "PATH": os.environ["PATH"], "TERM": "xterm-256color",
               "CI": "1", "PI_OFFLINE": "1", "NO_COLOR": "1", "LC_ALL": "en_US.UTF-8"}
        prefix = [str(pi), "--agent-dir", str(profile)]

        def run(*args):
            before = user.read_bytes()
            result = subprocess.run([*prefix, *args], cwd=project, env=env, text=True,
                                    capture_output=True, encoding="utf-8", timeout=20)
            assert result.returncode == 0, result.stderr
            assert user.read_bytes() == before
            return result.stdout

        def verify_registration(expected):
            actual = json.loads(settings_file.read_text(encoding="utf-8"))
            registered = actual.pop("packages")
            assert actual == {"quietStartup": True}, actual
            sources = [(settings_file.parent / path).resolve() for path in registered]
            assert sources == [unrelated, *expected], sources
            listing = run("list", "--approve")
            lines = listing.splitlines()
            for path in expected:
                assert lines.count(f"    {path}") == 1, listing
            assert "Project packages:" in lines and f"    {unrelated}" in lines, listing
            for path in (package, candidate):
                if path not in expected:
                    assert f"    {path}" not in lines, listing
            assert "packages" not in json.loads(user.read_text(encoding="utf-8"))

        def session(trusted, want_widget, columns=80, chinese=False):
            requests = MockProvider.requests
            tui([*prefix, "--approve" if trusted else "--no-approve", "--no-session", "--no-tools",
                 "--provider", "workbench-local", "--model", "workbench-fixture", "Reply with the fixture marker."],
                project, {**env, "LC_ALL": "zh_CN.UTF-8"} if chinese else env, want_widget=want_widget, columns=columns, chinese=chinese)
            assert MockProvider.requests == requests + 1

        verify_registration([])
        run("install", str(package), "--local", "--approve")
        run("install", str(package), "--local", "--approve")
        verify_registration([package])
        session(False, False)
        session(True, True)
        session(True, True, columns=130)
        session(True, True, columns=46)
        session(True, True, columns=80, chinese=True)
        session(True, True, columns=35, chinese=True)
        run("remove", str(package), "--local", "--approve")
        run("install", str(candidate), "--local", "--approve")
        verify_registration([candidate])
        session(True, True)
        run("remove", str(candidate), "--local", "--approve")
        run("install", str(package), "--local", "--approve")
        verify_registration([package])
        session(True, True)
        run("remove", str(package), "--local", "--approve")
        verify_registration([])
        session(True, False)
        assert package.is_dir() and candidate.is_dir() and unrelated.is_dir()
        assert not list((home / ".pi").glob("**/*"))
        print("Pi native: install/idempotence, trust gate, cache 25%, upgrade, rollback and remove passed")


def main():
    parser = argparse.ArgumentParser(description="Verify Pi's native project package with a loopback provider")
    parser.add_argument("--pi", type=Path, required=True)
    args = parser.parse_args()
    verify(args.pi.resolve(strict=True))


if __name__ == "__main__":
    main()
