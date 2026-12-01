"""Experimental Antigravity MCP App; no host transcripts are read."""
from __future__ import annotations

import json
from pathlib import Path
import re
import sys

import metrics

URI = "ui://azhou/antigravity.html"
MIME = "text/html;profile=mcp-app"
TOOL = "session_performance"
SESSION = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", re.I)
ROOT = Path(__file__).resolve().parent
MAX_REQUEST_BYTES = 1024 * 1024


def session_status(meta: object) -> dict[str, object]:
    if not isinstance(meta, dict):
        return {"state": "unbound"}
    current = meta.get("antigravity.google/conversation_id")
    root = meta.get("antigravity.google/root_conversation_id")
    if not isinstance(current, str) or not isinstance(root, str):
        return {"state": "unbound"}
    if not SESSION.fullmatch(current) or not SESSION.fullmatch(root) or current.lower() != root.lower():
        return {"state": "unbound"}
    return metrics.snapshot(current)


def dispatch(method: str, params: dict[str, object]) -> dict[str, object]:
    if method == "initialize":
        offered = params.get("protocolVersion")
        versions = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
        return {"protocolVersion": offered if offered in versions else versions[0],
                "capabilities": {"tools": {}, "resources": {}},
                "serverInfo": {"name": "azhou-agent-workbench", "version": "0.12.13"}}
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": [{"name": TOOL, "description": "Show available Antigravity session timing.",
                           "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
                           "annotations": {"readOnlyHint": True, "openWorldHint": False},
                           "_meta": {"ui": {"resourceUri": URI}, "com.google.antigravity/ui": {
                               "entrypoints": [{"type": "aux_pane", "title": "阿舟 Agent 工作台"}]}}}]}
    if method == "resources/list":
        return {"resources": [{"uri": URI, "name": "阿舟 Agent 工作台", "mimeType": MIME}]}
    if method == "resources/templates/list":
        return {"resourceTemplates": []}
    if method == "resources/read" and params.get("uri") == URI:
        return {"contents": [{"uri": URI, "mimeType": MIME, "text": (ROOT / "panel.html").read_text("utf-8")}]}
    if method == "tools/call" and params.get("name") == TOOL:
        if params.get("arguments") not in ({}, None):
            raise ValueError("No arguments accepted")
        status = session_status(params.get("_meta"))
        return {"structuredContent": status, "content": [{"type": "text", "text": json.dumps(status)}]}
    raise KeyError(method)


def main() -> None:
    while True:
        line = sys.stdin.buffer.readline(MAX_REQUEST_BYTES + 1)
        if not line:
            break
        if len(line) > MAX_REQUEST_BYTES:
            while line and not line.endswith(b"\n"):
                line = sys.stdin.buffer.readline(MAX_REQUEST_BYTES + 1)
            print(json.dumps({"jsonrpc": "2.0", "id": None,
                              "error": {"code": -32600, "message": "Request too large"}}), flush=True)
            continue
        rid = None
        try:
            message = json.loads(line)
            if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
                raise ValueError("Invalid request")
            if "id" not in message:
                continue
            rid = message["id"]
            params = message.get("params", {})
            if not isinstance(params, dict) or not isinstance(message.get("method"), str):
                raise ValueError("Invalid request")
            reply = {"result": dispatch(message["method"], params)}
        except KeyError:
            reply = {"error": {"code": -32601, "message": "Unknown method or resource"}}
        except (OSError, ValueError, TypeError, RecursionError):
            reply = {"error": {"code": -32602, "message": "Invalid request"}}
        print(json.dumps({"jsonrpc": "2.0", "id": rid, **reply}), flush=True)


if __name__ == "__main__":
    main()
