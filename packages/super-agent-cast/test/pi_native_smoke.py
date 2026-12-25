#!/usr/bin/env python3
"""Native Pi 1.11 Agent Cast RPC smoke. No external providers or existing settings."""
import json
import hashlib
import os
from pathlib import Path
import select
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PACKAGE = Path(__file__).resolve().parents[1] / "plugins" / "pi"
EXTENSION = PACKAGE / "index.ts"
REQUESTS = []
MODEL = "review-fixture"
REPLY = "Local fixture reviewer found one unchecked assumption."
BUILT = "Synthetic artifact: two plus two is four.\n"
BUILD_REPLY = "Local fixture builder wrote the approved artifact."


class Provider(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_POST(self):
        payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        REQUESTS.append(payload)
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        try:
            approved = json.loads(payload["messages"][-1]["content"])
        except (ValueError, TypeError):
            approved = {}
        if not isinstance(approved, dict) or "verifiedReads" not in approved:
            approved = {}
        if payload.get("tools") and approved.get("role") == "native-explainer":
            remaining = [name for name in approved["approvedNames"] if name not in
                         [receipt["name"] for receipt in approved["verifiedReads"]]]
            names = remaining if approved["brief"] == "Batch read fixture." else remaining[:1]
            calls = [{"index": index, "id": "native-explain-read-" + str(len(approved["verifiedReads"]) + index),
                      "type": "function", "function": {"name": "read_snapshot",
                      "arguments": json.dumps({"name": name})}} for index, name in enumerate(names)]
            events = [({"role": "assistant", "tool_calls": calls}, None), ({}, "tool_calls")]
        elif payload.get("tools") and not approved.get("verifiedReads"):
            events = [
                ({"role":"assistant","tool_calls":[{"index":0,"id":"native-read-1","type":"function",
                  "function":{"name":"read_snapshot","arguments":json.dumps({"name":"fixture.txt"})}}]}, None),
                ({}, "tool_calls"),
            ]
        elif approved.get("approvedOutputs") and len(approved.get("verifiedWrites", [])) < len(approved["approvedOutputs"]) and approved.get("brief") != "Stop before writing the artifact.":
            index = len(approved.get("verifiedWrites", []))
            name = approved["approvedOutputs"][index]
            text = "\\" * 16_000 if approved.get("brief") == "Maximum aggregate preview." else BUILT
            events = [
                ({"role":"assistant","tool_calls":[{"index":0,"id":f"native-write-{index+1}","type":"function",
                  "function":{"name":"write_artifact","arguments":json.dumps({"name":name,"text":text})}}]}, None),
                ({}, "tool_calls"),
            ]
        elif approved.get("role") == "native-explainer":
            line = 1 if approved.get("brief") == "Incorrect citation fixture." else 2
            explanation = {"explanation": "The source subtracts two from stock.",
                           "citations": [{"name": "fixture.txt", "line": line, "quote": "stock-=2"}]}
            if approved.get("brief") == "Multi-source fixture.":
                explanation["citations"] += [{"name": receipt["name"], "line": 1, "quote": receipt["text"].splitlines()[0]}
                                             for receipt in approved["verifiedReads"] if receipt["name"] != "fixture.txt"]
            events = [({"role": "assistant", "content": json.dumps(explanation)}, None), ({}, "stop")]
        else:
            events = [({"role": "assistant", "content": BUILD_REPLY if approved.get("approvedOutputs") else REPLY}, None), ({}, "stop")]
        for delta, finish in events:
            event = {
                "id": "cast-smoke", "object": "chat.completion.chunk", "created": 1,
                "model": MODEL, "choices": [{"index": 0, "delta": delta, "finish_reason": finish}],
            }
            self.wfile.write(("data: " + json.dumps(event) + "\n\n").encode())
        self.wfile.write(b"data: [DONE]\n\n")


def probe(pi, root, profile, trust, selector, expected, *, direct=False, extra_extension=None, role_selector=None,
          launch_flags=(), cancel_when=None, native_tmp=None, locale_env=None, message="/azhou-cast Approved brief: verify two plus two."):
    env = {"HOME": str(profile), "PATH": os.environ["PATH"], "PI_OFFLINE": "1", "TERM": "dumb", **(locale_env if locale_env is not None else {"LC_ALL": "C"})}
    if native_tmp is not None:
        env["TMPDIR"] = str(native_tmp)
    flags = ["--azhou-cast-reviewer", selector] if selector else []
    if role_selector is not None:
        flags.extend(["--azhou-cast-role", role_selector])
    flags.extend(launch_flags)
    explicit = ["--no-extensions", "--extension", str(EXTENSION)] if direct else []
    if extra_extension is not None:
        explicit.extend(["--extension", str(extra_extension)])
    args = [pi, "--agent-dir", str(profile), "--mode", "rpc", "--offline", "--no-session",
            "--no-tools", "--no-mcp", *explicit, "--provider", "cast-loopback", "--model", "primary-fixture",
            trust, *flags]
    proc = subprocess.Popen(args, cwd=root, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL)
    try:
        proc.stdin.write(json.dumps({
            "id": "cast", "type": "prompt", "message": message,
        }).encode() + b"\n")
        proc.stdin.flush()
        end = time.monotonic() + (100 if message.startswith(("/azhou-cast-native ", "/azhou-cast-build ", "/azhou-cast-explain ")) else 12)
        buffer = b""
        seen_command = seen_result = False
        cancelled = cancel_when is None
        cancel_sent = False
        notices = []
        while time.monotonic() < end and not (seen_command and seen_result and cancelled):
            if seen_command and cancel_when is not None and not cancel_sent and cancel_when():
                proc.stdin.write(b'{"id":"cancel","type":"prompt","message":"/azhou-cast-cancel"}\n')
                proc.stdin.flush()
                cancel_sent = True
            if not select.select([proc.stdout], [], [], 0.1 if cancel_when is not None else 1)[0]:
                continue
            chunk = os.read(proc.stdout.fileno(), 8192)
            assert chunk, f"Pi exited early with {proc.poll()}"
            buffer += chunk
            while b"\n" in buffer:
                line, buffer = buffer.split(b"\n", 1)
                event = json.loads(line)
                if event.get("id") == "cast":
                    assert event.get("success"), event
                    assert event["data"]["disposition"] == "handled", event
                    seen_command = True
                if event.get("id") == "cancel":
                    assert cancel_sent and event.get("success") and event["data"]["disposition"] == "handled", event
                    cancelled = True
                if event.get("method") == "notify":
                    notices.append(event.get("message", ""))
                    if expected in event.get("message", ""):
                        seen_result = True
                assert event["type"] not in ("tool_execution_start", "agent_start"), event
        assert seen_command and seen_result and cancelled, (trust, selector, seen_command, seen_result, notices, [r.get("model") for r in REQUESTS])
        if native_tmp is not None:
            cleanup_deadline = time.monotonic() + 10
            while time.monotonic() < cleanup_deadline and list(native_tmp.glob("azhou-native-review-*")):
                time.sleep(0.1)
            assert not list(native_tmp.glob("azhou-native-review-*")), "native child cleanup not verified"
        return notices
    finally:
        proc.terminate()
        proc.wait(timeout=5)


def discover(pi, project, profile, env, trust):
    args = [pi, "--agent-dir", str(profile), "--mode", "rpc", "--offline", "--no-session",
            "--no-tools", "--no-mcp", trust]
    proc = subprocess.Popen(args, cwd=project, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL)
    try:
        proc.stdin.write(b'{"id":"commands","type":"get_commands"}\n')
        proc.stdin.flush()
        assert select.select([proc.stdout], [], [], 12)[0], "RPC discovery timed out"
        response = json.loads(proc.stdout.readline())
        assert response.get("id") == "commands" and response.get("success"), response
        return [c for c in response["data"]["commands"] if c["name"] in ("azhou-cast", "azhou-cast-build", "azhou-cast-cancel", "azhou-cast-check", "azhou-cast-explain", "azhou-cast-native")]
    finally:
        proc.terminate()
        proc.wait(timeout=5)


def main():
    pi = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else "pi"
    with tempfile.TemporaryDirectory(prefix="pi-cast-smoke-") as path:
        root = Path(path)
        project = root / "project"
        profile = root / "profile"
        project.mkdir()
        profile.mkdir()
        user_settings = profile / "settings.json"
        user_settings.write_text('{"quietStartup":true}\n', encoding="utf-8")
        immutable_settings = user_settings.read_bytes()
        env = {"HOME": str(profile), "PATH": os.environ["PATH"], "PI_OFFLINE": "1", "TERM": "dumb", "LC_ALL": "C"}
        prefix = [pi, "--agent-dir", str(profile)]

        def native(*args):
            done = subprocess.run([*prefix, *args], cwd=project, env=env, text=True, encoding="utf-8",
                                  capture_output=True, timeout=15)
            assert done.returncode == 0, done.stderr
            assert user_settings.read_bytes() == immutable_settings
            return done.stdout

        assert not discover(pi, project, profile, env, "--approve")
        for _ in range(2):
            native("install", str(PACKAGE), "--local", "--approve")
        settings_path = project / ".pi" / "settings.json"
        entries = json.loads(settings_path.read_text(encoding="utf-8"))["packages"]
        assert [(settings_path.parent / item).resolve() for item in entries] == [PACKAGE]
        assert str(PACKAGE) in native("list", "--approve")
        registered = discover(pi, project, profile, env, "--approve")
        assert sorted(c["name"] for c in registered) == ["azhou-cast", "azhou-cast-build", "azhou-cast-cancel", "azhou-cast-check", "azhou-cast-explain", "azhou-cast-native"], registered
        assert all(c["source"] == "extension" for c in registered)
        localized = discover(pi, project, profile, {**env, "LC_ALL": "zh_CN.UTF-8"}, "--approve")
        assert {c["name"] for c in localized} == {c["name"] for c in registered}, localized
        assert all(any("\u3400" <= ch <= "\u9fff" for ch in c["description"]) for c in localized), localized
        assert not discover(pi, project, profile, env, "--no-approve")
        subprocess.run(["git", "init", "-q", str(project)], check=True)
        (project / "AGENTS.md").write_text("PROJECT_FILE_CANARY_NEVER_SEND", encoding="utf-8")
        with ThreadingHTTPServer(("127.0.0.1", 0), Provider) as provider:
            threading.Thread(target=provider.serve_forever, daemon=True).start()
            (profile / "models.json").write_text(json.dumps({
                "providers": {"cast-loopback": {
                    "baseUrl": f"http://127.0.0.1:{provider.server_port}/v1",
                    "api": "openai-completions", "apiKey": "local-fixture",
                    "models": [{"id": "primary-fixture"}, {"id": MODEL}],
                }, "cast-no-auth": {
                    "baseUrl": f"http://127.0.0.1:{provider.server_port}/v1",
                    "api": "openai-completions",
                    "models": [{"id": MODEL}],
                }}
            }), encoding="utf-8")
            route = "cast-loopback/" + MODEL
            locale_probes = (
                ({"LC_ALL": "zh_CN.UTF-8", "LANG": "en_US.UTF-8"}, "未配置路由"),
                ({"LC_MESSAGES": "zh_CN.UTF-8", "LANG": "en_US.UTF-8"}, "未配置路由"),
                ({"LC_ALL": "C.UTF-8", "LANG": "zh_CN.UTF-8"}, "Route not configured"),
                ({"LC_ALL": "POSIX", "LANG": "zh_CN.UTF-8"}, "Route not configured"),
            )
            for locale_env, expected in locale_probes:
                probe(pi, project, profile, "--approve", None, expected, locale_env=locale_env, message="/azhou-cast-check")
            assert not REQUESTS, REQUESTS
            print("PASS: six native command descriptions localized; four locale preflight checks, zero requests.")
            probe(pi, project, profile, "--no-approve", route, "not trusted", direct=True)
            probe(pi, project, profile, "--approve", None, "No allowed named reviewer")
            probe(pi, project, profile, "--approve", "cast-loopback/unlisted", "exact reviewer is unavailable")
            probe(pi, project, profile, "--approve", "other-provider/" + MODEL, "exact reviewer is unavailable")
            probe(pi, project, profile, "--approve", "cast-loopback/primary-fixture", "exact reviewer is unavailable")
            assert REQUESTS == [], REQUESTS
            router_log = root / "virtual-router-invoked.json"
            virtual_extension = root / "virtual-test.ts"
            virtual_extension.write_text(
                'import { writeFileSync } from "node:fs";\n'
                'export default (pi) => pi.registerVirtualModel({\n'
                '  provider: "cast-virtual", id: "review-selector", name: "Synthetic reviewer router",\n'
                '  route(request, ctx) {\n'
                f'    writeFileSync({json.dumps(str(router_log))}, JSON.stringify(request.messages));\n'
                '    return {model: ctx.modelRegistry.find("cast-loopback", "primary-fixture"), thinkingLevel: "off"};\n'
                '  }\n'
                '});\n',
                encoding="utf-8",
            )
            probe(pi, project, profile, "--approve", "cast-virtual/review-selector",
                  "handoff, not completed delegation", direct=True, extra_extension=virtual_extension)
            assert not router_log.exists() and not REQUESTS, (
                "virtual route reached router or provider before rejection", router_log.exists(),
                [request.get("model") for request in REQUESTS])
            if hasattr(os, "getuid"):
                before_role_settings = settings_path.read_bytes()
                role_path = project / ".pi" / "azhou-cast-roles.json"
                role = {"id": "reviewer", "transport": "text", "route": route, "effort": "off"}
                role_selector = "reviewer=" + route
                def write_role(value):
                    role_path.write_text(json.dumps({"schema": "azhou-cast.roles.v1", "roles": [value]}), encoding="utf-8")
                    role_path.chmod(0o600)
                write_role(role)
                probe(pi, project, profile, "--approve", None, "No allowed named reviewer")
                probe(pi, project, profile, "--approve", route, "No allowed named reviewer", role_selector=role_selector)
                probe(pi, project, profile, "--approve", None, "No allowed named reviewer", role_selector="unknown=" + route)
                probe(pi, project, profile, "--no-approve", None, "not trusted", direct=True, role_selector=role_selector)
                for value in [{**role, "route": "cast-loopback/primary-fixture"},
                              {**role, "transport": "native"},
                              {**role, "effort": "high"}]:
                    write_role(value)
                    probe(pi, project, profile, "--approve", None, "No allowed named reviewer", role_selector=role_selector)
                assert not REQUESTS, REQUESTS
                write_role(role)
                request_count = len(REQUESTS)
                preflight = "/azhou-cast-check"
                def check_route(selector, expected, *, trust="--approve", direct=False, message=preflight):
                    protected = (role_path, settings_path, user_settings, profile / "models.json")
                    before = [path.read_bytes() for path in protected]
                    probe(pi, project, profile, trust, None, expected, role_selector=selector, direct=direct, message=message)
                    assert [path.read_bytes() for path in protected] == before
                    assert len(REQUESTS) == request_count == 0, REQUESTS
                check_route(role_selector, "Route eligible")
                check_route(role_selector, "takes no arguments", message=preflight+" unused")
                check_route(role_selector, "Route not configured", trust="--no-approve", direct=True)
                check_route("reviewer=auto", "Route not configured")
                for unavailable in ("cast-loopback/unlisted", "cast-loopback/primary-fixture", "cast-no-auth/"+MODEL):
                    write_role({**role, "route":unavailable})
                    check_route("reviewer="+unavailable, "Route unavailable")
                auth_probe = subprocess.run(
                    [*prefix, "auth", "check", "--provider", "cast-no-auth", "--model", MODEL,
                     "--json", "--no-refresh", "--offline"], cwd=project, env=env, capture_output=True,
                    text=True, encoding="utf-8", timeout=15)
                auth_state = json.loads(auth_probe.stdout)
                assert auth_state["status"] == "not_ready" and auth_state["reason"] == "credentials_not_configured", auth_state
                write_role(role)
                assert settings_path.read_bytes() == before_role_settings and user_settings.read_bytes() == immutable_settings
                assert len(REQUESTS) == request_count == 0, REQUESTS
                print("PASS: explicit model route preflight; seven offline command checks including known, unknown and no-auth models, zero requests and unchanged settings.")
                probe(pi, project, profile, "--approve", None, REPLY, role_selector=role_selector)
                assert len(REQUESTS) == 1, REQUESTS
                assert REQUESTS[0]["model"] == MODEL
                assert not REQUESTS[0].get("tools")
                assert "PROJECT_FILE_CANARY_NEVER_SEND" not in json.dumps(REQUESTS[0])
                assert [message["role"] for message in REQUESTS[0]["messages"]] == ["system", "user"]
                assert REQUESTS[0]["messages"][1]["content"] == "Approved brief: verify two plus two."
                assert settings_path.read_bytes() == before_role_settings
                REQUESTS.clear()
                if sys.platform == "darwin" and os.environ.get("AZHOU_TEST_NATIVE_SANDBOX"):
                    native_role = {**role, "id":"native-reviewer", "transport":"native"}
                    write_role(native_role)
                    selector = "native-reviewer=" + route
                    pi_real = Path(pi).resolve(strict=True)
                    sandbox = Path(os.environ["AZHOU_TEST_NATIVE_SANDBOX"]).resolve(strict=True)
                    def digest(path):
                        return hashlib.sha256(path.read_bytes()).hexdigest()
                    pin_module = (PACKAGE / "native-runtime-pin.ts").as_uri()
                    pi_tree_sha256 = subprocess.check_output(
                        ["node", "--input-type=module", "-e", "import {nativeRuntimeDigest} from " + json.dumps(pin_module)
                         + "; console.log(await nativeRuntimeDigest(process.argv[1]));", str(pi_real)],
                        env=env, text=True, encoding="utf-8", timeout=30,
                    ).strip()
                    launch = ["--azhou-cast-native-pi", str(pi_real), "--azhou-cast-native-pi-sha256", pi_tree_sha256,
                              "--azhou-cast-native-sandbox", str(sandbox), "--azhou-cast-native-sandbox-sha256", digest(sandbox)]
                    approved = {"brief":"Approved native fixture brief.", "sources":[{"name":"fixture.txt","text":"NATIVE_SOURCE_CANARY"}]}
                    message = "/azhou-cast-native " + json.dumps(approved)
                    probe(pi, project, profile, "--approve", None, "No allowed named reviewer", role_selector=selector,
                          launch_flags=launch)
                    probe(pi, project, profile, "--approve", None, "Provide explicit reviewed native launcher", role_selector=selector,
                          message=message)
                    probe(pi, project, profile, "--approve", None, "snapshots violate", role_selector=selector, launch_flags=launch,
                          message="/azhou-cast-native " + json.dumps({**approved, "sources":[{"name":"../secret","text":"denied"}]}))
                    probe(pi, project, profile, "--no-approve", None, "not trusted", direct=True,
                          role_selector=selector, launch_flags=launch, message=message)
                    for invalid in ["{", json.dumps({**approved, "path":"unapproved.txt"})]:
                        probe(pi, project, profile, "--approve", None, "reviewed inline JSON", role_selector=selector,
                              launch_flags=launch, message="/azhou-cast-native " + invalid)
                    wrong = launch[:-1] + ["0"*64]
                    probe(pi, project, profile, "--approve", None, "handoff, not completed delegation", role_selector=selector,
                          launch_flags=wrong, message=message)
                    assert not REQUESTS, REQUESTS
                    probe(pi, project, profile, "--approve", None, "isolated native unverified review", role_selector=selector,
                          launch_flags=launch, message=message)
                    assert len(REQUESTS) == 2, REQUESTS
                    inputs = [json.loads(request["messages"][-1]["content"]) for request in REQUESTS]
                    assert all(request["model"] == MODEL for request in REQUESTS)
                    assert [[tool["function"]["name"] for tool in request.get("tools", [])] for request in REQUESTS] == [["read_snapshot"], []]
                    assert inputs[0]["brief"] == inputs[1]["brief"] == approved["brief"]
                    assert inputs[0]["approvedNames"] == inputs[1]["approvedNames"] == ["fixture.txt"]
                    assert inputs[0]["verifiedReads"] == []
                    assert inputs[1]["verifiedReads"] == approved["sources"]
                    assert "PROJECT_FILE_CANARY_NEVER_SEND" not in json.dumps(REQUESTS)
                    print("PASS: explicit native role command, seven denied invocations sent zero requests; two exact approved snapshot loopback calls.")
                    REQUESTS.clear()
                    explainer_role = {**role, "id":"native-explainer", "transport":"native-explain"}
                    explain_selector = "native-explainer=" + route
                    explain = {"brief":"How does this fixture work?", "sources":[{"name":"fixture.txt","text":"stock=5\r\nstock-=2\r\n"}]}
                    explain_message = "/azhou-cast-explain " + json.dumps(explain)
                    probe(pi, project, profile, "--approve", None, "No allowed named explainer", role_selector=selector,
                          launch_flags=launch, message=explain_message)
                    write_role(explainer_role)
                    check_route(explain_selector, "Route eligible")
                    probe(pi, project, profile, "--approve", None, "No allowed named reviewer", role_selector=explain_selector,
                          launch_flags=launch, message=message)
                    probe(pi, project, profile, "--no-approve", None, "not trusted", direct=True,
                          role_selector=explain_selector, launch_flags=launch, message=explain_message)
                    assert not REQUESTS, REQUESTS
                    native_tmp = root / "native-tmp"
                    native_tmp.mkdir()
                    notices = probe(pi, project, profile, "--approve", None, "isolated native unverified explanation",
                                    role_selector=explain_selector, launch_flags=launch, message=explain_message, native_tmp=native_tmp)
                    output = "\n".join(notices)
                    assert "The source subtracts two from stock." in output and 'fixture.txt:2 "stock-=2"' in output
                    assert "Design rationale: not established" in output
                    assert len(REQUESTS) == 2
                    assert all("senior engineer" in request["messages"][0]["content"] for request in REQUESTS)
                    assert [[tool["function"]["name"] for tool in request.get("tools", [])] for request in REQUESTS] == [["read_snapshot"], []]
                    assert json.loads(REQUESTS[0]["messages"][-1]["content"])["verifiedReads"] == []
                    assert json.loads(REQUESTS[1]["messages"][-1]["content"])["verifiedReads"] == explain["sources"]
                    assert "PROJECT_FILE_CANARY_NEVER_SEND" not in json.dumps(REQUESTS)
                    REQUESTS.clear()
                    notices = probe(pi, project, profile, "--approve", None, "invalid_response", role_selector=explain_selector,
                                    launch_flags=launch, message="/azhou-cast-explain " + json.dumps({**explain, "brief":"Incorrect citation fixture."}),
                                    native_tmp=native_tmp)
                    assert len(REQUESTS) == 2 and not any("unverified explanation" in notice for notice in notices)
                    assert (project / "AGENTS.md").read_text(encoding="utf-8") == "PROJECT_FILE_CANARY_NEVER_SEND"
                    assert settings_path.read_bytes() == before_role_settings
                    print("PASS: explicit native explainer command, exact snapshot citation accepted, forged citation rejected, four synthetic requests.")
                    REQUESTS.clear()
                    multiple = {**explain, "brief":"Multi-source fixture.", "sources":explain["sources"] + [
                        {"name":"other.txt","text":"other evidence"}, {"name":"third.txt","text":"third evidence"}]}
                    notices = probe(pi, project, profile, "--approve", None, "isolated native unverified explanation",
                                    role_selector=explain_selector, launch_flags=launch,
                                    message="/azhou-cast-explain " + json.dumps(multiple), native_tmp=native_tmp)
                    assert len(REQUESTS) == 4
                    assert "other.txt:1" in "\n".join(notices) and "third.txt:1" in "\n".join(notices)
                    for index, request in enumerate(REQUESTS):
                        assert [tool["function"]["name"] for tool in request.get("tools", [])] == (["read_snapshot"] if index < 3 else [])
                        assert json.loads(request["messages"][-1]["content"])["verifiedReads"] == multiple["sources"][:index]
                        assert "exactly one read_snapshot call per response" in request["messages"][0]["content"]
                    REQUESTS.clear()
                    notices = probe(pi, project, profile, "--approve", None, "invalid_tool_count",
                                    role_selector=explain_selector, launch_flags=launch,
                                    message="/azhou-cast-explain " + json.dumps({**multiple,"brief":"Batch read fixture."}), native_tmp=native_tmp)
                    assert len(REQUESTS) == 1 and not any("unverified explanation" in notice for notice in notices)
                    assert not any("native-explain-read-" in notice or "other.txt" in notice for notice in notices)
                    assert (project / "AGENTS.md").read_text(encoding="utf-8") == "PROJECT_FILE_CANARY_NEVER_SEND"
                    assert settings_path.read_bytes() == before_role_settings
                    print("PASS: three-source explainer uses four requests; batched call rejected after one, no raw tool details.")
                    REQUESTS.clear()
                    builder_role = {**role, "id":"native-builder", "transport":"native-build"}
                    write_role(builder_role)
                    build_selector = "native-builder=" + route
                    build = {**approved, "brief":"Build a synthetic result.", "outputs":["result.txt"]}
                    build_message = "/azhou-cast-build " + json.dumps(build)
                    probe(pi, project, profile, "--approve", None, "No allowed named reviewer", role_selector=build_selector,
                          launch_flags=launch, message=message)
                    write_role(native_role)
                    probe(pi, project, profile, "--approve", None, "No allowed named builder", role_selector=selector,
                          launch_flags=launch, message=build_message)
                    write_role(builder_role)
                    probe(pi, project, profile, "--approve", None, "Provide explicit reviewed native launcher", role_selector=build_selector,
                          message=build_message)
                    probe(pi, project, profile, "--no-approve", None, "not trusted", direct=True, role_selector=build_selector,
                          launch_flags=launch, message=build_message)
                    probe(pi, project, profile, "--approve", None, "native builder limits", role_selector=build_selector,
                          launch_flags=launch, message="/azhou-cast-build " + json.dumps({**build,"outputs":["../result.txt"]}))
                    probe(pi, project, profile, "--approve", None, "reviewed inline JSON", role_selector=build_selector,
                          launch_flags=launch, message="/azhou-cast-build " + json.dumps({**build,"outputPath":str(project)}))
                    probe(pi, project, profile, "--approve", None, "handoff, not completed delegation", role_selector=build_selector,
                          launch_flags=wrong, message=build_message)
                    assert not REQUESTS, REQUESTS
                    notices = probe(pi, project, profile, "--approve", None, "artifact preview (not applied)", role_selector=build_selector,
                                    launch_flags=launch, message=build_message)
                    previews = [notice.split("\n",1)[1] for notice in notices if notice.startswith("Super Agent Cast · artifact preview (not applied)\n")]
                    assert len(previews) == 1, notices
                    receipt = json.loads(previews[0])
                    assert receipt["receiverId"] and receipt["requestId"] and receipt["generation"] >= 1
                    assert receipt["roleId"] == "native-builder" and receipt["route"] == route
                    assert receipt["artifacts"] == [{"name":"result.txt","text":BUILT,"sha256":hashlib.sha256(BUILT.encode()).hexdigest()}], receipt
                    assert len(REQUESTS) == 3, REQUESTS
                    build_inputs = [json.loads(request["messages"][-1]["content"]) for request in REQUESTS]
                    assert all(request["model"] == MODEL for request in REQUESTS)
                    assert all({tool["function"]["name"] for tool in request.get("tools", [])} == {"read_snapshot","write_artifact"} for request in REQUESTS)
                    assert all(item["brief"] == build["brief"] and item["approvedNames"] == ["fixture.txt"] and item["approvedOutputs"] == ["result.txt"] for item in build_inputs)
                    assert build_inputs[0]["verifiedReads"] == [] and build_inputs[1]["verifiedReads"] == build["sources"] and build_inputs[2]["verifiedReads"] == build["sources"]
                    assert build_inputs[0]["verifiedWrites"] == build_inputs[1]["verifiedWrites"] == [] and build_inputs[2]["verifiedWrites"] == [{"name":"result.txt","text":BUILT}]
                    assert "PROJECT_FILE_CANARY_NEVER_SEND" not in json.dumps(REQUESTS)
                    assert not (project / "result.txt").exists()
                    assert (project / "AGENTS.md").read_text(encoding="utf-8") == "PROJECT_FILE_CANARY_NEVER_SEND"
                    REQUESTS.clear()
                    notices = probe(pi, project, profile, "--approve", None, "handoff, not completed delegation", role_selector=build_selector,
                                    launch_flags=launch, message="/azhou-cast-build " + json.dumps({**build,"brief":"Stop before writing the artifact."}))
                    assert len(REQUESTS) == 2 and not any("artifact preview" in notice for notice in notices)
                    REQUESTS.clear()
                    max_names = ["part-one.txt", "part-two.txt", "part-three.txt"]
                    notices = probe(pi, project, profile, "--approve", None, "artifact preview (not applied)", role_selector=build_selector,
                                    launch_flags=launch, message="/azhou-cast-build " + json.dumps({**build,"brief":"Maximum aggregate preview.","outputs":max_names}))
                    previews = [notice.split("\n", 1)[1] for notice in notices if notice.startswith("Super Agent Cast · artifact preview (not applied)\n")]
                    assert len(previews) == 1
                    maximum = "\\" * 16_000
                    assert json.loads(previews[0])["artifacts"] == [{"name":name,"text":maximum,"sha256":hashlib.sha256(maximum.encode()).hexdigest()} for name in max_names]
                    assert len(REQUESTS) == 5 and len(previews[0].encode()) >= 96_000
                    assert not any((project / name).exists() for name in max_names)
                    print("PASS: explicit native builder command, seven rejections zero requests, actual three-request bounded artifact preview; early completion rejected; exact 48,000-byte escaped RPC artifact preview.")
                    REQUESTS.clear()
                role_path.unlink()
            probe(pi, project, profile, "--approve", route, REPLY)
            assert len(REQUESTS) == 1
            request = REQUESTS[0]
            assert request["model"] == MODEL
            assert not request.get("tools")
            assert "PROJECT_FILE_CANARY_NEVER_SEND" not in json.dumps(request)
            assert [x["role"] for x in request["messages"]] == ["system", "user"]
            assert request["messages"][1]["content"] == "Approved brief: verify two plus two."
            provider.shutdown()
        native("remove", str(PACKAGE), "--local", "--approve")
        assert str(PACKAGE) not in native("list", "--approve")
        assert not discover(pi, project, profile, env, "--approve")
        assert (PACKAGE / "index.ts").is_file()
        assert user_settings.read_bytes() == immutable_settings
    print("PASS: Pi native install/reinstall/trust/RPC/remove: unique commands, one exact tool-free request, six baseline blocked cases, plus project role opt-in with seven blocked selections on POSIX.")


if __name__ == "__main__":
    main()
