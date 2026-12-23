#!/usr/bin/env python3
"""Actual Pi Messages-compatibility adapter against a disposable loopback only."""
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from pi_native_smoke import probe

MODEL = "fixture/GLM-5.3-Flash"
ROUTE = "cast-loopback/" + MODEL
REPLY = "Synthetic GLM compatibility reply."
HANDOFF = "handoff, not completed delegation"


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
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        events = [
            ("message_start", {"message": {"id": "fixture", "type": "message", "role": "assistant",
             "model": self.server.response_model, "content": [], "stop_reason": None, "stop_sequence": None,
             "usage": {"input_tokens": 1, "output_tokens": 0}}}),
            ("content_block_start", {"index": 0, "content_block": {"type": "text", "text": ""}}),
            ("content_block_delta", {"index": 0, "delta": {"type": "text_delta", "text": REPLY}}),
            ("content_block_stop", {"index": 0}),
            ("message_delta", {"delta": {"stop_reason": "end_turn", "stop_sequence": None},
             "usage": {"output_tokens": 1}}),
            ("message_stop", {}),
        ]
        for kind, data in events:
            self.wfile.write(("event: " + kind + "\ndata: " + json.dumps({"type": kind, **data}) + "\n\n").encode())
            self.wfile.flush()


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
            provider.shutdown()
            trap.shutdown()
    print("PASS: actual Pi GLM Messages-compatibility loopback; retired/current/unknown/virtual denied, alias and redirect fail closed")


if __name__ == "__main__":
    main()
