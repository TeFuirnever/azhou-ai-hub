"""Exercise Doctor through a stand-in for the published DSH Web protocol."""

from __future__ import annotations

from contextlib import redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from scripts import azhou_hub


FAKE_HOST = """
import http.server
import json
import os
from pathlib import Path
import sys

assert sys.argv[1:] in (["--version"], ["--profile", "web", "--no-open", "--host", "127.0.0.1", "--port", "0"])
assert Path.cwd() == Path(os.environ["HOME"])
assert Path(os.environ["DSH_HOME"]).parent == Path.cwd()
assert Path(os.environ["DSH_AGENTS_HOME"]).parent == Path.cwd()
assert os.environ["DSH_TELEMETRY_DISABLED"] == "1"
assert "DEEPSEEK_API_KEY" not in os.environ
if sys.argv[1:] == ["--version"]:
    print("0.2.2-rc.5")
    sys.exit(0)
Path(__file__).with_name("web-launched").touch()

class Host(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/?token=fixture-launch-token":
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Set-Cookie", "fixture=session-owner")
        self.end_headers()

    def do_POST(self):
        if self.headers.get("Cookie") != "fixture=session-owner":
            self.send_error(401)
            return
        raw = self.rfile.read(int(self.headers["Content-Length"]))
        payload = json.loads(raw)
        assert payload["type"] == "client-request"
        assert self.path == "/api/" + payload["method"]
        request = payload["payload"]["args"]["request"]
        if self.path == "/api/session/create":
            assert set(request) == {"cwd"}
            self.server.project = Path(request["cwd"])
            value = {"sessionId": "blank-fixture-session"}
        elif self.path == "/api/skills/list":
            assert request == {"sessionId": "blank-fixture-session"}
            path = self.server.project / ".agents/skills/super-agent-cast/SKILL.md"
            value = {"skills": [{"name": "super-agent-cast", "path": str(path), "modelInvocable": False}] if path.is_file() else []}
        else:
            raise AssertionError("unexpected request, including a prompt or permission change")
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps({"type": "server-response", "rpcId": payload["rpcId"],
                                    "result": {"ok": True, "value": value}}).encode())

with http.server.HTTPServer(("127.0.0.1", 0), Host) as server:
    print(f"dsh web: http://127.0.0.1:{server.server_port}/?token=fixture-launch-token", flush=True)
    server.serve_forever()
"""


@unittest.skipUnless(os.name == "posix", "native Web process group probe")
class DshDoctorTest(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.base = Path(directory.name).resolve()
        self.project = self.base / "project"
        self.skill = self.project / ".agents/skills/super-agent-cast/SKILL.md"
        self.skill.parent.mkdir(parents=True)
        self.skill.write_text("synthetic", encoding="utf-8")

    def doctor(self, source: str = FAKE_HOST, *, trust: bool = True) -> tuple[int, dict, str]:
        host = self.base / "dsh"
        host.write_text(f"#!{sys.executable}\n{source}", encoding="utf-8")
        host.chmod(0o700)
        args = ["doctor", "--harness-project", "dsh", str(self.project), "--skill", "super-agent-cast", "--json"]
        if trust:
            args.append("--trust-harness-project")
        with patch.dict(os.environ, {"PATH": str(self.base) + os.pathsep + os.environ["PATH"],
                                     "DEEPSEEK_API_KEY": "fixture-must-not-inherit"}):
            output = StringIO()
            with redirect_stdout(output):
                result = azhou_hub.main(args)
        rendered = output.getvalue()
        self.assertNotIn("fixture-launch-token", rendered)
        return result, json.loads(rendered), rendered

    def test_doctor_reads_the_selected_blank_project_catalog(self) -> None:
        result, report, _ = self.doctor()
        self.assertEqual(0, result, report)
        self.assertEqual({"project": str(self.project), "catalog_read": True, "catalog_complete": False,
                          "entries": [{"name": "super-agent-cast", "path": str(self.skill),
                                       "scope": "project", "enabled": True}]},
                         report["dsh_discovery"])

    def test_no_project_opt_in_starts_no_web_runtime(self) -> None:
        result, report, rendered = self.doctor(trust=False)
        self.assertEqual(1, result)
        self.assertFalse(report["dsh_discovery"]["catalog_read"])
        self.assertIn("--trust-harness-project", rendered)
        self.assertFalse((self.base / "web-launched").exists())

    def test_unverified_cli_version_starts_no_web_runtime(self) -> None:
        result, report, rendered = self.doctor(FAKE_HOST.replace('print("0.2.2-rc.5")', 'print("0.3.0-rc.1")'))
        self.assertEqual(1, result)
        self.assertFalse(report["dsh_discovery"]["catalog_read"])
        self.assertIn("0.2.2-rc.5", rendered)
        self.assertFalse((self.base / "web-launched").exists())

    def test_wrong_rpc_id_does_not_establish_a_catalog(self) -> None:
        result, report, rendered = self.doctor(FAKE_HOST.replace('"rpcId": payload["rpcId"]', '"rpcId": "wrong-id"'))
        self.assertEqual(1, result)
        self.assertFalse(report["dsh_discovery"]["catalog_read"])
        self.assertIn("unrelated RPC", rendered)

    def test_launch_cannot_redirect_to_another_port(self) -> None:
        source = FAKE_HOST.replace('self.send_response(200)\n        self.send_header("Set-Cookie", "fixture=session-owner")',
                                   'self.send_response(302)\n        self.send_header("Location", "http://127.0.0.1:9/")')
        result, report, rendered = self.doctor(source)
        self.assertEqual(1, result)
        self.assertFalse(report["dsh_discovery"]["catalog_read"])
        self.assertIn("redirect beyond this local probe", rendered)

    def test_skill_outside_selected_project_is_not_claimed(self) -> None:
        source = FAKE_HOST.replace('"path": str(path)', '"path": "/outside/super-agent-cast/SKILL.md"')
        result, report, rendered = self.doctor(source)
        self.assertEqual(1, result)
        self.assertFalse(report["dsh_discovery"]["catalog_read"])
        self.assertIn("did not prove project scope", rendered)
