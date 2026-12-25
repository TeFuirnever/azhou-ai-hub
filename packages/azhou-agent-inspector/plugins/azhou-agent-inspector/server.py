"""Local stdio MCP App. Only numeric counters from the host-bound thread leave the reader."""
import base64
from fnmatch import fnmatchcase
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import sys

from workbench_performance import calculator

ROOT = Path(__file__).resolve().parent
VERSION = json.loads((ROOT / ".codex-plugin" / "plugin.json").read_text("utf8"))["version"]
URI = "ui://azhou/session.html"
MIME = "text/html;profile=mcp-app"
TOOL = "session_performance"
ID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", re.I)


def thread_id(meta):
    fields = meta.get("x-codex-turn-metadata", {})
    if isinstance(fields, str):
        try:
            fields = json.loads(fields)
        except ValueError:
            fields = {}
    values = [meta.get("threadId")]
    if isinstance(fields, dict):
        values += [fields.get("thread_id"), fields.get("session_id")]
    ids = {str(x).lower() for x in values if x}
    if len(ids) == 1 and ID.fullmatch(next(iter(ids))):
        return ids.pop()
    return None


def nonnegative(value):
    return value if type(value) is int and value >= 0 else None


def file_mode(path):
    try:
        return path.lstat().st_mode
    except FileNotFoundError:
        return 0


def matching_rollouts(root, pattern, suffix):
    if not stat.S_ISDIR(file_mode(root)) or root.resolve() != root.absolute():
        return
    directories = [root]
    while directories:
        try:
            with os.scandir(directories.pop()) as entries:
                for entry in entries:
                    if entry.is_dir(follow_symlinks=False):
                        directories.append(entry.path)
                    elif fnmatchcase(entry.name, pattern) and suffix.search(entry.name):
                        candidate = Path(entry.path)
                        if stat.S_ISREG(file_mode(candidate)) and candidate.resolve() == candidate.absolute():
                            yield candidate
        except FileNotFoundError:
            continue


def rollout_path(home, sid):
    roots = (home / "sessions", home / "archived_sessions")
    suffix = re.compile(rf"-{re.escape(sid)}(?:_{ID.pattern})?\.jsonl$", re.I)
    pattern = f"rollout-*-{sid}*.jsonl"
    try:
        paths = [candidate for root in roots for candidate in matching_rollouts(root, pattern, suffix)]
    except OSError:
        try:
            candidate = indexed_rollout(home, sid)
            if (candidate is not None and candidate.is_absolute()
                    and any(candidate.is_relative_to(root) for root in roots)
                    and fnmatchcase(candidate.name, pattern) and suffix.search(candidate.name)
                    and candidate.resolve(strict=True) == candidate and stat.S_ISREG(file_mode(candidate))):
                with candidate.open("rb") as events:
                    if matching_header(events, sid):
                        return candidate
        except (OSError, sqlite3.Error, ValueError, RecursionError):
            pass
        raise
    if len(paths) == 1:
        return paths[0]
    if paths:
        candidate = indexed_rollout(home, sid)
        if candidate in paths:
            return candidate
    return None


def indexed_rollout(home, sid):
    db = home / "state_5.sqlite"
    if stat.S_ISREG(file_mode(db)):
        connection = sqlite3.connect(db.as_uri() + "?mode=ro", uri=True, timeout=0.2)
        try:
            rows = connection.execute("SELECT rollout_path FROM threads WHERE id = ? LIMIT 2", (sid,)).fetchall()
        finally:
            connection.close()
        if len(rows) == 1 and isinstance(rows[0][0], str):
            return Path(rows[0][0])
    return None


def read_event(raw):
    event = json.loads(raw)
    if not isinstance(event, dict):
        raise ValueError("Invalid rollout event")
    return event


def matching_header(events, sid):
    first = read_event(events.readline())
    if first.get("type") != "session_meta":
        return False
    header = first.get("payload")
    if not isinstance(header, dict) or not isinstance(header.get("id"), str):
        raise ValueError("Invalid rollout header")
    return header["id"] == sid


def snapshot(home, sid):
    if sid is None:
        return {"state": "unbound"}
    path = rollout_path(home, sid)
    if path is None:
        return {"state": "unavailable"}
    with path.open("rb") as events, calculator() as performance:
        if not matching_header(events, sid):
            return {"state": "unavailable"}
        return summarize_turns(complete_events(events), performance)


def complete_events(events):
    for line in events:
        if not line.endswith(b"\n"):
            break
        yield read_event(line)


def summarize_turns(events, performance):
    current = None
    totals = {}
    responses = set()
    last_completed = None
    cumulative_tokens = turn_context = None
    result = {"state": "empty"}
    for item in events:
        p = item.get("payload")
        if not isinstance(p, dict):
            continue
        kind, event, turn = item.get("type"), p.get("type"), p.get("turn_id")
        if kind == "event_msg" and event == "token_count":
            info = p.get("info")
            if not isinstance(info, dict):
                continue
            total, last = info.get("total_token_usage"), info.get("last_token_usage")
            if not isinstance(total, dict) or not isinstance(last, dict):
                continue
            cumulative = nonnegative(total.get("total_tokens"))
            if cumulative is None or cumulative == cumulative_tokens:
                continue
            cumulative_tokens = cumulative
            if result["state"] == "running":
                used = nonnegative(last.get("total_tokens"))
                window = nonnegative(info.get("model_context_window"))
                turn_context = performance(context_used=used, context_window=window)["contextUsagePercent"]
            continue
        if not isinstance(turn, str) or not turn:
            continue
        if kind == "event_msg" and event == "task_started":
            current, totals, responses = turn, {}, set()
            turn_context = None
            result = {"state": "running"}
        elif turn == current:
            if kind == "token_usage_record":
                if isinstance(p.get("turn_token_usage"), dict):
                    totals = p["turn_token_usage"]
                if p.get("response_id"):
                    responses.add(p["response_id"])
            elif kind == "event_msg" and event == "task_complete":
                duration = nonnegative(p.get("duration_ms"))
                output = nonnegative(totals.get("output_tokens"))
                input_tokens = nonnegative(totals.get("input_tokens"))
                cached = nonnegative(totals.get("cached_input_tokens"))
                readings = performance(output=output, turn_ms=duration, input=input_tokens, cached=cached)
                result = {"state": "complete", "cacheHitPercent": readings["cacheHitPercent"], "durationMs": duration,
                          "ttftMs": nonnegative(p.get("time_to_first_token_ms")),
                          "outputTokens": output, "responses": len(responses) or None,
                          "effectiveTps": readings["effectiveTps"]}
                if input_tokens is not None:
                    result["inputTokens"] = input_tokens
                if cached is not None:
                    result["cacheReadTokens"] = cached
                if totals and turn_context is not None:
                    result["contextUsagePercent"] = turn_context
                last_completed = result
            elif kind == "event_msg" and event == "turn_aborted":
                result = {"state": "interrupted"}
    if last_completed and result is not last_completed:
        result["lastCompleted"] = last_completed
    return result


def launcher_copy(params):
    meta = params.get("_meta")
    explicit = meta.get("openai/locale") if isinstance(meta, dict) else None
    for candidate in (explicit, os.environ.get("LC_ALL"), os.environ.get("LC_MESSAGES"), os.environ.get("LANG")):
        if not isinstance(candidate, str):
            continue
        tag = candidate.strip().split(".", 1)[0].replace("_", "-")
        if tag.lower() in {"c", "posix"}:
            break
        if not re.fullmatch(r"[A-Za-z]{2,8}(?:-[A-Za-z0-9]{1,8})*", tag):
            continue
        if tag.split("-", 1)[0].lower() == "zh":
            return "会话性能", "读取当前会话的耗时与用量。"
        break
    return "Session performance", "Read timing and usage for this conversation."


def dispatch(method, params, home):
    if method == "initialize":
        offered = params.get("protocolVersion")
        supported = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
        return {"protocolVersion": offered if offered in supported else supported[0],
                "capabilities": {"tools": {}, "resources": {}},
                "serverInfo": {"name": "azhou-agent-inspector", "version": VERSION}}
    if method == "ping":
        return {}
    if method == "tools/list":
        title, description = launcher_copy(params)
        return {"tools": [{"name": TOOL, "title": title, "description": description,
                           "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
                           "annotations": {"readOnlyHint": True, "openWorldHint": False},
                           "_meta": {"ui": {"resourceUri": URI}, "openai/outputTemplate": URI,
                                     "openai/ui": {"entrypoints": [{"type": "thread"}]}}}]}
    if method == "resources/list":
        title, _ = launcher_copy(params)
        return {"resources": [{"uri": URI, "name": "Session performance", "title": title, "mimeType": MIME}]}
    if method == "resources/templates/list":
        return {"resourceTemplates": []}
    if method == "resources/read" and params.get("uri") == URI:
        html = (ROOT / "panel.html").read_text("utf8").replace("__PLUGIN_VERSION__", json.dumps(VERSION))
        for placeholder, filename in (("__ART__", "azhou.webp"), ("__WALLPAPER__", "wallpaper.webp")):
            encoded = base64.b64encode((ROOT / filename).read_bytes()).decode("ascii")
            html = html.replace(placeholder, encoded)
        return {"contents": [{"uri": URI, "mimeType": MIME, "text": html}]}
    if method == "tools/call" and params.get("name") == TOOL:
        if params.get("arguments"):
            raise ValueError("No arguments accepted")
        try:
            data = snapshot(home, thread_id(params.get("_meta", {})))
        except (OSError, sqlite3.Error, ValueError, RecursionError):
            data = {"state": "read-error"}
        result = {"structuredContent": data, "content": [{"type": "text", "text": json.dumps(data)}]}
        if data["state"] == "read-error":
            result["isError"] = True
        return result
    raise KeyError(method)


def main():
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser().resolve()
    for line in sys.stdin:
        rid = None
        try:
            msg = json.loads(line)
            if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0":
                raise ValueError()
            if "id" not in msg:
                continue
            rid = msg["id"]
            result = dispatch(msg["method"], msg.get("params", {}), home)
            reply = {"result": result}
        except KeyError:
            reply = {"error": {"code": -32601, "message": "Unknown method or resource"}}
        except (TypeError, ValueError, AttributeError):
            reply = {"error": {"code": -32602, "message": "Invalid request"}}
        print(json.dumps({"jsonrpc": "2.0", "id": rid, **reply}), flush=True)


if __name__ == "__main__":
    main()
