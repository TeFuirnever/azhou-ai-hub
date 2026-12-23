#!/usr/bin/env python3
"""Actual Pi Messages-compatibility adapter against a disposable loopback only."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from pi_native_smoke import PACKAGE, probe

MODEL = "fixture/GLM-5.3-Flash"
ROUTE = "cast-loopback/" + MODEL
REPLY = "Synthetic GLM compatibility reply."
ARTIFACT = "Verified synthetic artifact.\n"
HANDOFF = "handoff, not completed delegation"
PRIVATE_CANARY = "PROVIDER_RAW_FAILURE_NEVER_EMIT"


class Provider(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_POST(self):
        payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.requests.append((self.path, payload))
        if self.server.redirect:
            self.send_response(307)
            self.send_header("Location", self.server.redirect)
            self.end_headers()
            return
        try:
            approved = json.loads(payload["messages"][-1]["content"])
        except (ValueError, TypeError):
            approved = {}
        if not isinstance(approved, dict) or "verifiedReads" not in approved:
            approved = {}
        mode = self.server.failure if approved.get("verifiedReads") else None
        if mode == "http":
            self.send_response(503)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"error": {"type": "overloaded_error", "message": PRIVATE_CANARY}}).encode())
            return
        if mode == "cancel":
            self.server.release_cancel.wait(timeout=25)
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        calls = []
        remaining = [name for name in approved.get("approvedNames", []) if name not in
                     {item["name"] for item in approved.get("verifiedReads", [])}]
        if remaining:
            calls = [("read_snapshot", {"name": remaining[0]})]
        elif mode == "repeated":
            calls = [("read_snapshot", {"name": "fixture.txt"})]
        elif mode == "multiple":
            calls = [("read_snapshot", {"name": "fixture.txt"}), ("read_snapshot", {"name": "private.txt"})]
        elif mode == "invalid":
            calls = [("read_snapshot", {"name": "../private.txt"})]
        elif approved.get("approvedOutputs") and not approved["verifiedWrites"]:
            calls = [("write_artifact", {"name": "result.txt", "text": ARTIFACT})]
        events = [
            ("message_start", {"message": {"id": "fixture", "type": "message", "role": "assistant",
             "model": "other-model" if mode == "alias" else self.server.response_model,
             "content": [], "stop_reason": None, "stop_sequence": None,
             "usage": {"input_tokens": 1, "output_tokens": 0}}}),
        ]
        if calls:
            for index, call in enumerate(calls):
                block = {"type":"tool_use", "id":"fixture-tool-"+call[0]+str(len(approved.get("verifiedReads", [])))+str(index), "name":call[0], "input":{}}
                delta = {"type":"input_json_delta", "partial_json":json.dumps(call[1])}
                events.extend([("content_block_start", {"index": index, "content_block": block}),
                               ("content_block_delta", {"index": index, "delta": delta}),
                               ("content_block_stop", {"index": index})])
        elif mode != "empty":
            events.extend([("content_block_start", {"index": 0, "content_block": {"type":"text", "text":""}}),
                           ("content_block_delta", {"index": 0, "delta": {"type":"text_delta", "text":"4" if approved.get("brief") == "Read each approved snapshot and report the sum." else REPLY}}),
                           ("content_block_stop", {"index": 0})])
        events.extend([("message_delta", {"delta": {"stop_reason": "tool_use" if calls else "end_turn", "stop_sequence": None},
             "usage": {"output_tokens": 1}}), ("message_stop", {})])
        for kind, data in events:
            self.wfile.write(("event: " + kind + "\ndata: " + json.dumps({"type": kind, **data}) + "\n\n").encode())
            self.wfile.flush()


def run_native_roles(pi, project, profile, provider, trap):
    runtime = Path(pi).resolve(strict=True)
    sandbox = Path(os.environ["AZHOU_TEST_NATIVE_SANDBOX"]).resolve(strict=True)
    pin = subprocess.check_output(
        ["node", "--input-type=module", "-e", "import {nativeRuntimeDigest} from "
         + json.dumps((PACKAGE / "native-runtime-pin.ts").as_uri())
         + "; console.log(await nativeRuntimeDigest(process.argv[1]));", str(runtime)],
        text=True, encoding="utf-8", timeout=30,
    ).strip()
    launch = ["--azhou-cast-native-pi", str(runtime), "--azhou-cast-native-pi-sha256", pin,
              "--azhou-cast-native-sandbox", str(sandbox), "--azhou-cast-native-sandbox-sha256",
              hashlib.sha256(sandbox.read_bytes()).hexdigest()]
    (project / ".pi").mkdir(exist_ok=True)
    sheet = project / ".pi" / "azhou-cast-roles.json"
    sheet.write_text(json.dumps({"schema":"azhou-cast.roles.v1","roles":[
        {"id":"native-reviewer","transport":"native","route":ROUTE,"effort":"off"},
        {"id":"native-builder","transport":"native-build","route":ROUTE,"effort":"off"},
    ]}), encoding="utf-8")
    sheet.chmod(0o600)
    approved = {"brief":"Approved native compatibility fixture.", "sources":[{"name":"fixture.txt","text":"APPROVED_SOURCE"}]}
    for role, command, count, expected in [
        ("native-reviewer", "/azhou-cast-native", 2, "isolated native unverified review"),
        ("native-builder", "/azhou-cast-build", 3, "artifact preview (not applied)"),
    ]:
        build = role == "native-builder"
        request = {**approved, "outputs":["result.txt"]} if build else approved
        before = len(provider.requests)
        notices = probe(pi, project, profile, "--approve", None, expected, direct=True,
                        role_selector=role+"="+ROUTE, launch_flags=launch, message=command+" "+json.dumps(request))
        calls = provider.requests[before:]
        assert len(calls) == count
        assert all(path == "/compat/v1/messages?beta=true" and payload["model"] == MODEL and not payload.get("fallbacks")
                   for path,payload in calls), calls
        assert [[tool["name"] for tool in payload.get("tools", [])] for _, payload in calls] == (
            [["read_snapshot","write_artifact"]]*3 if build else [["read_snapshot"], []])
        inputs = [json.loads(payload["messages"][-1]["content"]) for _,payload in calls]
        assert inputs[0]["verifiedReads"] == [] and all(item["verifiedReads"] == approved["sources"] for item in inputs[1:])
        assert "COMPAT_PROJECT_CANARY_NEVER_SEND" not in json.dumps(calls)
        if build:
            assert inputs[-1]["verifiedWrites"] == [{"name":"result.txt","text":ARTIFACT}]
            previews = [json.loads(notice.split("\n",1)[1]) for notice in notices if notice.startswith("Super Agent Cast · artifact preview (not applied)\n")]
            assert len(previews) == 1 and previews[0]["artifacts"] == [{"name":"result.txt","text":ARTIFACT,"sha256":hashlib.sha256(ARTIFACT.encode()).hexdigest()}]
            assert not (project / "result.txt").exists()
        provider.response_model = "other-model"
        before = len(provider.requests)
        notices = probe(pi, project, profile, "--approve", None, HANDOFF, direct=True,
                        role_selector=role+"="+ROUTE, launch_flags=launch, message=command+" "+json.dumps(request))
        assert len(provider.requests) == before + 1 and not any("artifact preview" in notice for notice in notices)
        provider.response_model = MODEL
        provider.redirect = f"http://127.0.0.1:{trap.server_port}/messages"
        before = len(provider.requests)
        notices = probe(pi, project, profile, "--approve", None, HANDOFF, direct=True,
                        role_selector=role+"="+ROUTE, launch_flags=launch, message=command+" "+json.dumps(request))
        assert len(provider.requests) == before + 1 and not trap.requests and not any("artifact preview" in notice for notice in notices)
        provider.redirect = None
    native_tmp = project.parent / "native-failure-tmp"
    native_tmp.mkdir()
    for names in [("fixture.txt",), ("fixture.txt", "second.txt")]:
        task = {"brief":"Read each approved snapshot and report the sum.",
                "sources":[{"name":name,"text":"2 + 2" if len(names)==1 else "2"} for name in names]}
        before = len(provider.requests)
        notices = probe(pi, project, profile, "--approve", None, "isolated native unverified review\n4",
                        direct=True, role_selector="native-reviewer="+ROUTE, launch_flags=launch,
                        message="/azhou-cast-native "+json.dumps(task), native_tmp=native_tmp)
        calls = provider.requests[before:]
        assert len(calls) == len(names)+1
        assert [[tool["name"] for tool in payload.get("tools", [])] for _,payload in calls] == [
            ["read_snapshot"] for _ in names]+[[]]
        for _,payload in calls:
            system = payload.get("system","")
            prompt = system if isinstance(system,str) else "".join(part.get("text","") for part in system)
            assert "Use read_snapshot exactly once for each named source not yet present in verifiedReads." in prompt
            assert "When all named sources are verified, return bounded findings directly without tools." in prompt
        inputs = [json.loads(payload["messages"][-1]["content"]) for _,payload in calls]
        assert all(item["verifiedReads"] == task["sources"][:index] for index,item in enumerate(inputs))
        assert all(item["approvedNames"] == list(names) for item in inputs)
        assert all(path == "/compat/v1/messages?beta=true" and payload["model"] == MODEL
                   and not payload.get("fallbacks") for path,payload in calls)
        assert "COMPAT_PROJECT_CANARY_NEVER_SEND" not in json.dumps(calls)
        assert not list(native_tmp.glob("azhou-native-review-*"))
    for mode, code in [("alias","reported_model_mismatch"), ("repeated","invalid_tool"),
                       ("multiple","invalid_tool"), ("invalid","invalid_tool"),
                       ("empty","invalid_response"), ("http","provider_error"),
                       ("cancel","cancelled")]:
        provider.failure = mode
        before = len(provider.requests)
        provider.release_cancel.clear()
        try:
            notices = probe(pi, project, profile, "--approve", None, HANDOFF, direct=True,
                            role_selector="native-reviewer="+ROUTE, launch_flags=launch,
                            message="/azhou-cast-native "+json.dumps(approved), native_tmp=native_tmp,
                            cancel_when=(lambda: len(provider.requests) == before + 2) if mode == "cancel" else None)
        finally:
            provider.release_cancel.set()
            provider.failure = None
        calls = provider.requests[before:]
        assert len(calls) == 2, (mode, len(calls))
        assert all(path == "/compat/v1/messages?beta=true" and payload["model"] == MODEL
                   and not payload.get("fallbacks") for path, payload in calls), mode
        assert [[tool["name"] for tool in payload.get("tools", [])] for _, payload in calls] == [["read_snapshot"], []], mode
        inputs = [json.loads(payload["messages"][-1]["content"]) for _,payload in calls]
        assert inputs[0]["verifiedReads"] == [] and inputs[1]["verifiedReads"] == approved["sources"], mode
        assert "COMPAT_PROJECT_CANARY_NEVER_SEND" not in json.dumps(calls), mode
        assert not trap.requests and not list(native_tmp.glob("azhou-native-review-*")), mode
        terminal = [notice for notice in notices if HANDOFF in notice]
        assert len(terminal) == 1 and code in terminal[0], (mode, terminal)
        assert PRIVATE_CANARY not in json.dumps(notices), mode
        assert not any("isolated native unverified review" in n or "artifact preview" in n for n in notices), mode
    print("PASS: native failure receipts after verified read: alias, repeated/multiple/invalid tool, empty stop, HTTP and real RPC cancellation")
    print("PASS: native GLM-compatible Reviewer and Builder real Pi RPC; 2/3 exact requests, verified artifact, alias/redirect denied")


def main():
    pi = os.path.abspath(sys.argv[1])
    with tempfile.TemporaryDirectory(prefix="pi-glm-compat-") as path:
        root = Path(path)
        project, profile = root / "project", root / "profile"
        project.mkdir()
        profile.mkdir()
        (profile / "settings.json").write_text('{"quietStartup":true}', encoding="utf-8")
        (project / "AGENTS.md").write_text("COMPAT_PROJECT_CANARY_NEVER_SEND", encoding="utf-8")
        with ThreadingHTTPServer(("127.0.0.1", 0), Provider) as provider, \
                ThreadingHTTPServer(("127.0.0.1", 0), Provider) as trap:
            for server in (provider, trap):
                server.requests = []
                server.redirect = None
                server.response_model = MODEL
                server.failure = None
                server.release_cancel = threading.Event()
                threading.Thread(target=server.serve_forever, daemon=True).start()
            config = {"baseUrl": f"http://127.0.0.1:{provider.server_port}/compat",
                      "api": "anthropic-messages", "apiKey": "synthetic-fixture",
                      "models": [{"id": model} for model in
                                 ("primary-fixture", MODEL, "other-model", "claude-fixture")]}
            configure = {"providers": {"cast-loopback": config, "anthropic-fixture": config}}
            (profile / "models.json").write_text(json.dumps(configure), encoding="utf-8")
            for selector in ("cast-loopback/unlisted", "cast-loopback/primary-fixture",
                             "cast-loopback/other-model", "cast-loopback/claude-fixture",
                             "anthropic-fixture/" + MODEL, "unknown-fixture/" + MODEL):
                probe(pi, project, profile, "--approve", selector, HANDOFF, direct=True)
            probe(pi, project, profile, "--no-approve", ROUTE, "not trusted", direct=True)
            router_log = root / "virtual-invoked"
            virtual = root / "virtual.ts"
            virtual.write_text(
                'import {writeFileSync} from "node:fs";\n'
                'export default pi=>pi.registerVirtualModel({provider:"compat-virtual",id:"GLM-5.3-Flash",name:"fixture",'
                'route(_request,ctx){writeFileSync(' + json.dumps(str(router_log)) + ',"called");'
                'return {model:ctx.modelRegistry.find("cast-loopback","primary-fixture"),thinkingLevel:"off"};}});',
                encoding="utf-8")
            probe(pi, project, profile, "--approve", "compat-virtual/GLM-5.3-Flash", HANDOFF,
                  direct=True, extra_extension=virtual)
            assert not router_log.exists() and not provider.requests and not trap.requests
            probe(pi, project, profile, "--approve", ROUTE, REPLY, direct=True)
            assert len(provider.requests) == 1
            request_path, payload = provider.requests[0]
            assert request_path == "/compat/v1/messages?beta=true", request_path
            assert payload["model"] == MODEL and not payload.get("fallbacks") and not payload.get("tools")
            assert "COMPAT_PROJECT_CANARY_NEVER_SEND" not in json.dumps(payload)
            assert "Approved brief: verify two plus two." in json.dumps(payload)
            provider.response_model = "other-model"
            probe(pi, project, profile, "--approve", ROUTE, HANDOFF, direct=True)
            assert len(provider.requests) == 2
            provider.response_model = MODEL
            provider.redirect = f"http://127.0.0.1:{trap.server_port}/messages"
            probe(pi, project, profile, "--approve", ROUTE, HANDOFF, direct=True)
            assert len(provider.requests) == 3 and not trap.requests, (provider.requests, trap.requests)
            provider.redirect = None
            if sys.platform == "darwin" and os.environ.get("AZHOU_TEST_NATIVE_SANDBOX"):
                run_native_roles(pi, project, profile, provider, trap)
            provider.shutdown()
            trap.shutdown()
    print("PASS: actual Pi GLM Messages-compatibility loopback; retired/current/unknown/virtual denied, alias and redirect fail closed")


if __name__ == "__main__":
    main()
