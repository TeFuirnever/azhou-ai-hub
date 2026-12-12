"""Experimental Antigravity MCP App with session-scoped numeric metrics."""
from __future__ import annotations

import base64
import json
from pathlib import Path
import re
import secrets
import sys
import time

import metrics

URI = "ui://azhou/antigravity.html"
MIME = "text/html;profile=mcp-app"
TOOL = "session_performance"
SESSION = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", re.I)
ROOT = Path(__file__).resolve().parent
VERSION = json.loads((ROOT / "plugin.json").read_text(encoding="utf-8"))["version"]
MAX_REQUEST_BYTES = 1024 * 1024
TOKEN_TTL = 600
MAX_TOKENS = 128
TOKEN = re.compile(r"[A-Za-z0-9_-]{43}\Z")
refresh_tokens: dict[str, tuple[str, float]] = {}


def session_identity(meta: object) -> str | None:
    if not isinstance(meta, dict):
        return None
    current = meta.get("antigravity.google/conversation_id")
    root = meta.get("antigravity.google/root_conversation_id")
    if not isinstance(current, str) or not isinstance(root, str):
        return None
    if not SESSION.fullmatch(current) or not SESSION.fullmatch(root) or current.lower() != root.lower():
        return None
    return current.lower()


def session_status(meta: object) -> dict[str, object]:
    session = session_identity(meta)
    return metrics.snapshot(session) if session else {"state": "unbound"}


def issue_refresh_token(session: str) -> str:
    now = time.monotonic()
    for token, (_, expires) in list(refresh_tokens.items()):
        if expires <= now:
            del refresh_tokens[token]
    while len(refresh_tokens) >= MAX_TOKENS:
        del refresh_tokens[next(iter(refresh_tokens))]
    token = secrets.token_urlsafe(32)
    refresh_tokens[token] = (session, now + TOKEN_TTL)
    return token


def refresh_status(token: object) -> dict[str, object]:
    if not isinstance(token, str) or not TOKEN.fullmatch(token):
        return {"state": "unbound"}
    entry = refresh_tokens.get(token)
    if entry is None:
        return {"state": "expired"}
    session, expires = entry
    if expires <= time.monotonic():
        del refresh_tokens[token]
        return {"state": "expired"}
    return metrics.snapshot(session)


def tool_result(read, argument):
    try:
        status = read(argument)
    except OSError:
        status = {"state": "read-error"}
    result = {"structuredContent": status, "content": [{"type": "text", "text": json.dumps(status)}]}
    if status.get("state") in {"read-error", "expired"}:
        result["isError"] = True
    return result


def dispatch(method: str, params: dict[str, object]) -> dict[str, object]:
    if method == "initialize":
        offered = params.get("protocolVersion")
        versions = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
        return {"protocolVersion": offered if offered in versions else versions[0],
                "capabilities": {"tools": {}, "resources": {}},
                "serverInfo": {"name": "azhou-agent-workbench", "version": VERSION}}
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": [{"name": TOOL, "description": "Show available Antigravity timing and Token metrics.",
                           "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
                           "annotations": {"readOnlyHint": True, "openWorldHint": False},
                           "_meta": {"ui": {"resourceUri": URI}, "com.google.antigravity/ui": {
                               "entrypoints": [{"type": "aux_pane", "title": "Super Workbench"}]}}},
                          {"name": "refresh_session", "description": "Refresh the session bound to this panel.",
                           "inputSchema": {"type": "object", "properties": {"token": {"type": "string"}},
                                           "required": ["token"], "additionalProperties": False},
                           "annotations": {"readOnlyHint": True, "openWorldHint": False},
                           "_meta": {"ui": {"visibility": ["app"]}}}]}
    if method == "resources/list":
        return {"resources": [{"uri": URI, "name": "Super Workbench", "mimeType": MIME}]}
    if method == "resources/templates/list":
        return {"resourceTemplates": []}
    if method == "resources/read" and params.get("uri") == URI:
        html = (ROOT / "panel.html").read_text("utf-8").replace("__PLUGIN_VERSION__", json.dumps(VERSION))
        for placeholder, filename in (("__ART__", "azhou.webp"), ("__WALLPAPER__", "wallpaper.webp")):
            encoded = base64.b64encode((ROOT / filename).read_bytes()).decode("ascii")
            html = html.replace(placeholder, encoded)
        return {"contents": [{"uri": URI, "mimeType": MIME, "text": html}]}
    if method == "tools/call" and params.get("name") == TOOL:
        if params.get("arguments") not in ({}, None):
            raise ValueError("No arguments accepted")
        result = tool_result(session_status, params.get("_meta"))
        session = session_identity(params.get("_meta"))
        if session:
            result["_meta"] = {"azhou/refresh_token": issue_refresh_token(session)}
        return result
    if method == "tools/call" and params.get("name") == "refresh_session":
        arguments = params.get("arguments")
        if not isinstance(arguments, dict) or set(arguments) != {"token"}:
            raise ValueError("A refresh token is required")
        return tool_result(refresh_status, arguments["token"])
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
