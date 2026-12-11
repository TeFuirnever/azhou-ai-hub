"""Package integrity tests for skills/super-brainstorming.

The package adapts obra/superpowers tag v7.0.2 (commit 22f0b463...):
verbatim files are pinned against the upstream pin, local anchor-span
digests are pinned, and full local digests cover every byte of
the five delta files, whose upstream SHA-256 anchors are recorded in
provenance.
"""

from __future__ import annotations

import base64
import hashlib
import importlib.util
import io
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from scripts.check_repository import (
    INSTALLABLE_SKILL_PATHS,
    RENAMED_AWAY_SKILLS,
    SKILL_BRAND_CONTRACTS,
)


ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "skills" / "super-brainstorming"

UPSTREAM_COMMIT = "22f0b463e7a5e579904dd6211a520321035526f7"

UPSTREAM_SHA256 = {
    "SKILL.md": "2c9ca71f94886f9ca9f4aef055f7cafb3e1a9bdf3aeebf8f4cb547c69405d207",
    "builder-check-prompt.md": "36d51a4723d6f0a3ce5811a0ea3b3a8424f07533947e1355f5d8cb8cce40c55e",
    "visual-companion.md": "6ffcb038b53254bd31debaa15e12dcd4ff24bd63d690e0b644ac6396701cf2e2",
    "scripts/server.cjs": "763abf96510e0b892a1141397b31aa82ef900cf87ed34dde94bc8782baf4a7ca",
    "scripts/start-server.sh": "314dd68dc00e8dd94c7491aca8a5f004c7fddffc161e2b07482f29f48d13659a",
    "scripts/stop-server.sh": "0b5ccbbd57f62d3ed88993f7940b5ee0e5c0fc9b21c550c623da4f6292e47daf",
    "scripts/frame-template.html": "6a8a4e58bd6a44b904e2e3c57de774481d909204597e1498de53f1b2fecc4c4e",
    "scripts/helper.js": "43c6d69954a46ec34a2a262bcc62a9a7e83e839c739f199cb72646d397c686e3",
}
UPSTREAM_LICENSE_SHA256 = "a37e0e9697144819e1d965176ac4ae5bc3fa02d11e7812036bbcadf6dafe2400"

VERBATIM_FILES = (
    "builder-check-prompt.md",
    "scripts/start-server.sh",
    "scripts/helper.js",
)

DELTA_FILE_SHA256 = {
    "SKILL.md": "0b04e7aa0d6783ba81b655571d2059f014db5e4ea87065217ac6944f078bced0",
    "visual-companion.md": "0d00eeb35af93d8d822f2cde5088992ca442f1df87fcb6080f31142c66ff461c",
    "scripts/server.cjs": "4f30ce22eaa897343fa02d3888f4306860c2c99cc0ae02da55996216db34dc1e",
    "scripts/stop-server.sh": "a9eece9a2abfd790aab39ff7dd4de9b09bb9ca99acafe734b077e3bef81f3fab",
    "scripts/frame-template.html": "e75dcce1c6e0c68f3554573d34e236ba787eb1f5f0f109f6dca034d0dfa66601",
}

EXPECTED_FILES = frozenset(
    {
        "SKILL.md",
        "LICENSE",
        "builder-check-prompt.md",
        "visual-companion.md",
        "references/provenance.md",
        "references/setup.md",
        "references/brand-layer.md",
        "references/upstream-compatibility.md",
        "scripts/server.cjs",
        "scripts/start-server.sh",
        "scripts/stop-server.sh",
        "scripts/frame-template.html",
        "scripts/helper.js",
    }
)

SEGMENTS = {
    "SKILL.md": (
        ("## Red Flags", None, "014a99130262e31b5aeb5cbc60cf2d531ceaf70eed98e51969fe8ebdda4b4470"),
        ("## The Conversation", "## Play It Back", "460a430f91b9e47563c645e0628bb50ee381d62e3723026379a63b612c8b546c"),
    ),
    "visual-companion.md": (
        ("**Launching the server by platform:**", None, "295ba52fcba12be372f776fa2f0209f13ef190256fc95276a43515f9587baaa5"),
    ),
    "scripts/server.cjs": (
        ("function brandMarkup() {", None, "0ac5059cc4f98323d6c030cc806d7bb42fdc95057a651f3d64077b823529ebf3"),
    ),
    "scripts/frame-template.html": (
        ("<!DOCTYPE", "<style>", "ac79f21fff31d746f97bc28d783ace6a86c59ea08b6b42c8d550204c7aeffa68"),
    ),
}


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def segment_digest(text: str, start: str, end: str | None) -> str:
    begin = 0 if start is None else text.index(start)
    stop = len(text) if end is None else text.index(end)
    return sha256_text(text[begin:stop])


class SuperBrainstormingPackageTest(unittest.TestCase):
    def test_verbatim_files_match_upstream_pin(self) -> None:
        for relative in VERBATIM_FILES:
            with self.subTest(file=relative):
                local = (PACKAGE / relative).read_bytes()
                self.assertEqual(
                    hashlib.sha256(local).hexdigest(),
                    UPSTREAM_SHA256[relative],
                    f"{relative} drifted from the upstream pin {UPSTREAM_COMMIT[:12]}",
                )

    def test_license_matches_upstream_root_license(self) -> None:
        local = (PACKAGE / "LICENSE").read_bytes()
        self.assertEqual(hashlib.sha256(local).hexdigest(), UPSTREAM_LICENSE_SHA256)
        mirrored = (ROOT / "LICENSES" / "Obra-Superpowers-MIT.txt").read_bytes()
        self.assertEqual(mirrored, local)

    def test_package_file_set_is_exhaustive(self) -> None:
        present = {
            path.relative_to(PACKAGE).as_posix()
            for path in PACKAGE.rglob("*")
            if path.is_file()
        }
        self.assertEqual(present, set(EXPECTED_FILES))

    def test_provenance_records_upstream_drift_anchors(self) -> None:
        provenance = (PACKAGE / "references" / "provenance.md").read_text(encoding="utf-8")
        for relative, digest in UPSTREAM_SHA256.items():
            with self.subTest(file=relative):
                self.assertIn(digest, provenance)
        self.assertIn(UPSTREAM_LICENSE_SHA256, provenance)
        self.assertIn(UPSTREAM_COMMIT, provenance)

    def test_anchor_span_digests_are_pinned(self) -> None:
        for relative, segments in SEGMENTS.items():
            text = (PACKAGE / relative).read_text(encoding="utf-8")
            for start, end, digest in segments:
                with self.subTest(file=relative, start=start):
                    self.assertEqual(segment_digest(text, start, end), digest)

    def test_delta_files_match_full_local_digests(self) -> None:
        for relative, digest in DELTA_FILE_SHA256.items():
            with self.subTest(file=relative):
                local = (PACKAGE / relative).read_bytes()
                self.assertEqual(
                    hashlib.sha256(local).hexdigest(),
                    digest,
                    f"{relative} drifted from its pinned local bytes",
                )

    def test_skill_md_keeps_deltas_and_foundation(self) -> None:
        text = (PACKAGE / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("Azhou skill. Renamed from brainstorming (the old name still triggers this skill).", text)
        self.assertIn("🦊 阿舟 · Brainstorming", text)
        self.assertNotIn("superpowers:writing-plans", text)
        self.assertNotIn("docs/superpowers/specs/", text)
        self.assertIn("Classification: `adapted`", (PACKAGE / "references" / "provenance.md").read_text(encoding="utf-8"))

    def test_brand_contract_registered(self) -> None:
        key = "skills/super-brainstorming/SKILL.md"
        self.assertIn(key, INSTALLABLE_SKILL_PATHS)
        self.assertIn(key, SKILL_BRAND_CONTRACTS)
        contract = SKILL_BRAND_CONTRACTS[key]
        self.assertEqual(contract["display_name"], "Brainstorming")
        self.assertIn("brand_path", contract)
        self.assertEqual(RENAMED_AWAY_SKILLS.get("brainstorming"), "super-brainstorming")

    def test_startup_line_consistent_between_contract_files(self) -> None:
        contract = SKILL_BRAND_CONTRACTS["skills/super-brainstorming/SKILL.md"]
        startup = contract["startup"]
        self.assertIn(startup, (PACKAGE / "SKILL.md").read_text(encoding="utf-8"))
        self.assertIn(startup, (PACKAGE / "references" / "brand-layer.md").read_text(encoding="utf-8"))

    def test_first_question_anchor_is_available_in_the_entry(self) -> None:
        anchor = "🧭 探询开始（stage=questions, focus=<area>）"
        entry = (PACKAGE / "SKILL.md").read_text(encoding="utf-8")
        layer = (PACKAGE / "references" / "brand-layer.md").read_text(encoding="utf-8")
        self.assertIn(f"| design conversation opened | `{anchor}` |", layer)
        self.assertEqual(entry.count(anchor), 1)

    def test_showcase_scene_is_metadata_sanitized(self) -> None:
        import struct

        scene = ROOT / "assets" / "skills" / "super-brainstorming-effect.png"
        data = scene.read_bytes()
        self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
        self.assertEqual(
            hashlib.sha256(data).hexdigest(),
            "7a6885b4bdb3f12b4a7b56ab885f6e366a9a4428fb630121927dee14c36da412",
        )
        chunks = []
        offset = 8
        while offset < len(data):
            (length,) = struct.unpack(">I", data[offset : offset + 4])
            chunks.append(data[offset + 4 : offset + 8].decode("ascii"))
            offset += 12 + length
        self.assertEqual(set(chunks), {"IHDR", "IDAT", "IEND"})
        self.assertEqual(chunks[0], "IHDR")
        self.assertEqual(chunks[-1], "IEND")


@unittest.skipIf(os.name == "nt", "POSIX shell scripts")
@unittest.skipUnless(shutil.which("bash"), "bash is not available")
class StopServerCleanupGuardTest(unittest.TestCase):
    STOP_SCRIPT = PACKAGE / "scripts" / "stop-server.sh"

    def _spawn_session_server(self, session_dir: Path, server_id: str) -> int:
        state_dir = session_dir / "state"
        state_dir.mkdir(parents=True, exist_ok=True)
        (state_dir / "server-instance-id").write_text(server_id + "\n", encoding="utf-8")
        launcher = (
            "import subprocess, sys; "
            "proc = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)', sys.argv[1]], "
            "stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True); "
            "print(proc.pid)"
        )
        pid = int(
            subprocess.check_output(
                [sys.executable, "-c", launcher, f"--brainstorm-server-id={server_id}"],
                text=True,
                encoding="utf-8",
            ).strip()
        )
        self.addCleanup(self._terminate_pid, pid)
        (state_dir / "server.pid").write_text(f"{pid}\n", encoding="utf-8")
        return pid

    @staticmethod
    def _terminate_pid(pid: int) -> None:
        try:
            os.kill(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass

    def _run_stop(self, session_arg: str) -> dict[str, object]:
        result = subprocess.run(
            ["bash", str(self.STOP_SCRIPT), session_arg],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )
        return json.loads(result.stdout.strip())

    def test_traversal_path_is_not_deleted(self) -> None:
        outside = Path(tempfile.mkdtemp(prefix="bs-outside-", dir="/var/tmp"))
        self.addCleanup(lambda: shutil.rmtree(outside, ignore_errors=True))
        sentinel = outside / "keep.txt"
        sentinel.write_text("keep\n", encoding="utf-8")
        self._spawn_session_server(outside, "a" * 32)
        traversal = f"/tmp/../var/tmp/{outside.name}"
        payload = self._run_stop(traversal)
        self.assertEqual("stopped", payload.get("status"))
        self.assertTrue(sentinel.is_file())

    def test_symlink_under_tmp_is_not_deleted(self) -> None:
        outside = Path(tempfile.mkdtemp(prefix="bs-outside-", dir="/var/tmp"))
        self.addCleanup(lambda: shutil.rmtree(outside, ignore_errors=True))
        sentinel = outside / "keep.txt"
        sentinel.write_text("keep\n", encoding="utf-8")
        link_path = Path(f"/tmp/brainstorm-symlink-{os.getpid()}-{id(self)}")
        if link_path.exists() or link_path.is_symlink():
            link_path.unlink()
        link_path.symlink_to(outside)
        self.addCleanup(lambda: link_path.unlink() if link_path.is_symlink() else None)
        self._spawn_session_server(outside, "b" * 32)
        payload = self._run_stop(str(link_path))
        self.assertEqual("stopped", payload.get("status"))
        self.assertTrue(sentinel.is_file())

    def test_project_backed_session_under_tmp_is_not_deleted(self) -> None:
        proj_root = Path(tempfile.mkdtemp(prefix="bs-proj-", dir="/tmp"))
        self.addCleanup(lambda: shutil.rmtree(proj_root, ignore_errors=True))
        session_dir = proj_root / ".superpowers" / "brainstorm" / "123"
        self._spawn_session_server(session_dir, "c" * 32)
        mockup = session_dir / "mockup.html"
        mockup.write_text("<h1>keep</h1>", encoding="utf-8")
        payload = self._run_stop(str(session_dir))
        self.assertEqual("stopped", payload.get("status"))
        self.assertTrue(mockup.is_file())

    def test_ephemeral_brainstorm_dir_under_tmp_is_deleted(self) -> None:
        session_dir = Path(tempfile.mkdtemp(prefix="brainstorm-test-", dir="/tmp"))
        self.addCleanup(lambda: shutil.rmtree(session_dir, ignore_errors=True))
        self._spawn_session_server(session_dir, "d" * 32)
        payload = self._run_stop(str(session_dir))
        self.assertEqual("stopped", payload.get("status"))
        self.assertFalse(session_dir.exists())


@unittest.skipUnless(shutil.which("node"), "Node.js is required for server.cjs behavior tests")
class ServerWebSocketBehaviorTest(unittest.TestCase):
    SERVER_JS = PACKAGE / "scripts" / "server.cjs"

    @staticmethod
    def _masked_text_frame(payload: bytes) -> bytes:
        mask = b"\x37\xfa\x21\x3d"
        header = bytearray([0x81])
        length = len(payload)
        if length < 126:
            header.append(0x80 | length)
        elif length < 65536:
            header.extend([0x80 | 126, (length >> 8) & 0xFF, length & 0xFF])
        else:
            raise AssertionError("test frame helper supports < 64 KiB")
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        return bytes(header) + mask + masked

    def test_exported_websocket_framing_round_trip_and_mask_validation(self) -> None:
        script = f"""
const assert = require('node:assert/strict');
const mod = require({json.dumps(str(self.SERVER_JS))});
assert.equal(
  mod.computeAcceptKey('dGhlIHNhbXBsZSBub25jZQ=='),
  's3pPLMBiTxaQ9kYGzzhZRbK+xOo='
);
const unmasked = mod.encodeFrame(mod.OPCODES.TEXT, Buffer.from('hi'));
assert.throws(() => mod.decodeFrame(unmasked), /masked/);
const payload = Buffer.from('{{"choice":"opt-a"}}');
const mask = Buffer.from([1, 2, 3, 4]);
const maskedPayload = Buffer.from(payload.map((b, i) => b ^ mask[i % 4]));
const frame = Buffer.concat([Buffer.from([0x81, 0x80 | payload.length]), mask, maskedPayload]);
const decoded = mod.decodeFrame(frame);
assert.equal(decoded.opcode, mod.OPCODES.TEXT);
assert.equal(decoded.payload.toString(), payload.toString());
const oversized = Buffer.alloc(12);
oversized[0] = 0x81;
oversized[1] = 0x80 | 127;
oversized.writeBigUInt64BE(BigInt(mod.MAX_FRAME_PAYLOAD_BYTES + 1), 2);
assert.throws(() => mod.decodeFrame(oversized), /maximum allowed size/);
"""
        res = subprocess.run(
            ["node", "-e", script],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        self.assertEqual(0, res.returncode, res.stderr + res.stdout)

    def test_live_http_auth_websocket_upgrade_and_event_recording(self) -> None:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]

        token = "f" * 64
        with tempfile.TemporaryDirectory() as directory:
            session_dir = Path(directory)
            env = {
                **os.environ,
                "BRAINSTORM_DIR": str(session_dir),
                "BRAINSTORM_HOST": "127.0.0.1",
                "BRAINSTORM_URL_HOST": "127.0.0.1",
                "BRAINSTORM_PORT": str(port),
                "BRAINSTORM_TOKEN": token,
                "BRAINSTORM_OPEN_CMD": "true",
                "BRAINSTORM_IDLE_TIMEOUT_MS": "30000",
                "BRAINSTORM_LIFECYCLE_CHECK_MS": "5000",
            }
            proc = subprocess.Popen(
                ["node", str(self.SERVER_JS)],
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
            )
            try:
                assert proc.stdout is not None
                started = None
                deadline = time.monotonic() + 10.0
                while time.monotonic() < deadline:
                    line = proc.stdout.readline()
                    if not line:
                        if proc.poll() is not None:
                            break
                        time.sleep(0.05)
                        continue
                    try:
                        parsed = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if parsed.get("type") == "server-started":
                        started = parsed
                        break
                self.assertIsNotNone(started, f"server did not start (rc={proc.poll()})")
                actual_port = int(started["port"])

                with socket.create_connection(("127.0.0.1", actual_port), timeout=5) as sock:
                    sock.sendall(
                        f"GET / HTTP/1.1\r\nHost: 127.0.0.1:{actual_port}\r\nConnection: close\r\n\r\n".encode("ascii")
                    )
                    unauth = sock.recv(4096).decode("utf-8", errors="replace")
                self.assertIn("403", unauth.splitlines()[0])

                with socket.create_connection(("127.0.0.1", actual_port), timeout=5) as sock:
                    sock.sendall(
                        f"GET /?key={token} HTTP/1.1\r\nHost: 127.0.0.1:{actual_port}\r\nConnection: close\r\n\r\n".encode("ascii")
                    )
                    authed = sock.recv(4096).decode("utf-8", errors="replace")
                self.assertIn("200", authed.splitlines()[0])
                self.assertIn(f"brainstorm-key-{actual_port}={token}", authed)

                client_key = base64.b64encode(b"0123456789abcdef").decode("ascii")
                expected_accept = base64.b64encode(
                    hashlib.sha1((client_key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode("ascii")).digest()
                ).decode("ascii")
                with socket.create_connection(("127.0.0.1", actual_port), timeout=5) as ws:
                    ws.sendall(
                        (
                            f"GET /?key={token} HTTP/1.1\r\n"
                            f"Host: 127.0.0.1:{actual_port}\r\n"
                            "Upgrade: websocket\r\n"
                            "Connection: Upgrade\r\n"
                            f"Sec-WebSocket-Key: {client_key}\r\n"
                            "Sec-WebSocket-Version: 13\r\n\r\n"
                        ).encode("ascii")
                    )
                    handshake = b""
                    while b"\r\n\r\n" not in handshake:
                        chunk = ws.recv(4096)
                        if not chunk:
                            break
                        handshake += chunk
                    handshake_text = handshake.decode("utf-8", errors="replace")
                    self.assertIn("101 Switching Protocols", handshake_text.splitlines()[0])
                    self.assertIn(f"Sec-WebSocket-Accept: {expected_accept}", handshake_text)

                    click = {"type": "click", "choice": "choice-b"}
                    explicit = {"type": "choice", "value": "choice-a", "text": "Option A"}
                    unrelated = {"type": "note", "value": "not-a-selection"}
                    final_click = {"type": "click", "choice": "choice-c"}
                    for event in (click, explicit, unrelated, final_click):
                        ws.sendall(self._masked_text_frame(json.dumps(event).encode("utf-8")))

                    events_file = session_dir / "state" / "events"
                    wait_deadline = time.monotonic() + 3.0
                    recorded = []
                    while time.monotonic() < wait_deadline:
                        if events_file.is_file():
                            lines = events_file.read_text(encoding="utf-8").splitlines(keepends=True)
                            recorded = [json.loads(line) for line in lines if line.endswith("\n")]
                            if recorded and recorded[-1] == final_click:
                                break
                        time.sleep(0.05)
                    self.assertEqual([click, {**explicit, "choice": "choice-a"}, final_click], recorded)
            finally:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
                if proc.stdout is not None:
                    proc.stdout.close()
                if proc.stderr is not None:
                    proc.stderr.close()


def _load_brainstorming_benchmark():
    path = ROOT / "benchmarks" / "super-brainstorming" / "benchmark.py"
    spec = importlib.util.spec_from_file_location("super_brainstorming_benchmark", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class BrainstormingBenchmarkSmokeTest(unittest.TestCase):
    def test_reserve_free_loopback_port_returns_valid_ephemeral_port(self) -> None:
        bench = _load_brainstorming_benchmark()
        port = bench._reserve_free_loopback_port()
        self.assertIsInstance(port, int)
        self.assertTrue(1 <= port <= 65535)

    def test_read_started_event_reports_return_code_and_stderr_on_early_exit(self) -> None:
        bench = _load_brainstorming_benchmark()
        proc = mock.Mock()
        proc.stdout = io.StringIO("")
        proc.stderr = io.StringIO("Server failed to bind: listen EACCES: permission denied 127.0.0.1:52000\n")
        proc.returncode = 1
        proc.wait.return_value = 1

        with self.assertRaises(RuntimeError) as ctx:
            bench._read_started_event(proc, timeout_seconds=1.0)

        message = str(ctx.exception)
        self.assertIn("rc=1", message)
        self.assertIn("EACCES", message)

    def test_check_node_server_smoke_sets_probed_port_and_retries_bind_error(self) -> None:
        bench = _load_brainstorming_benchmark()
        seen_ports: list[str] = []
        original_popen = subprocess.Popen

        class FailingProc:
            def __init__(self) -> None:
                self.stdout = io.StringIO("")
                self.stderr = io.StringIO("Server failed to bind: listen EACCES: permission denied 127.0.0.1:50000\n")
                self.returncode = 1

            def poll(self) -> int:
                return self.returncode

            def wait(self, timeout: float | None = None) -> int:
                return self.returncode

            def terminate(self) -> None:
                return None

            def kill(self) -> None:
                return None

        def fake_popen(cmd, *args, **kwargs):
            seen_ports.append(kwargs["env"]["BRAINSTORM_PORT"])
            if len(seen_ports) == 1:
                return FailingProc()
            return original_popen(cmd, *args, **kwargs)

        node_bin = shutil.which("node")
        if not node_bin:
            self.skipTest("Node.js is required for server.cjs behavior tests")

        with mock.patch.object(bench.subprocess, "Popen", side_effect=fake_popen):
            result = bench.check_node_server_smoke(node_bin)

        self.assertEqual("passed", result["status"], result)
        self.assertEqual(2, len(seen_ports))
        self.assertTrue(all(port.isdigit() and 1 <= int(port) <= 65535 for port in seen_ports))


if __name__ == "__main__":
    unittest.main()
