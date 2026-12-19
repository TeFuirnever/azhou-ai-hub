import base64
from contextlib import closing
import importlib.util
import json
import os
import sqlite3
import sys
from pathlib import Path
import tempfile
import unittest
from unittest import mock
from uuid import uuid4

spec = importlib.util.spec_from_file_location("monitor", Path(__file__).resolve().parents[1] / "plugins/azhou-agent-inspector/server.py")
monitor = importlib.util.module_from_spec(spec)
sys.path.insert(0, str(Path(spec.origin).parent))
try:
    spec.loader.exec_module(monitor)
finally:
    sys.path.pop(0)


class PanelTests(unittest.TestCase):
    def test_denied_rollout_discovery_is_a_retryable_read_error(self):
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder).resolve()
            sid = str(uuid4())
            call = {"name": monitor.TOOL, "_meta": {"threadId": sid}}
            records = [
                {"type": "session_meta", "payload": {"id": sid}},
                {"type": "event_msg", "payload": {"type": "task_started", "turn_id": "t"}},
                {"type": "event_msg", "payload": {"type": "task_complete", "turn_id": "t", "duration_ms": 2000}},
            ]
            scandir = os.scandir
            for relative in ("sessions/2026/12/02", "archived_sessions"):
                with self.subTest(relative=relative):
                    directory = home / relative
                    directory.mkdir(parents=True, exist_ok=True)
                    path = directory / f"rollout-fixture-{sid}.jsonl"
                    path.write_text("".join(json.dumps(row) + "\n" for row in records), encoding="utf8")
                    initial = monitor.dispatch("tools/call", call, home)["structuredContent"]
                    self.assertEqual(2000, initial["durationMs"])

                    def denied(target):
                        if Path(target) == directory:
                            raise PermissionError(13, "Permission denied", target)
                        return scandir(target)

                    with mock.patch.object(os, "scandir", side_effect=denied):
                        failed = monitor.dispatch("tools/call", call, home)
                    self.assertTrue(failed["isError"])
                    self.assertEqual({"state": "read-error"}, failed["structuredContent"])
                    self.assertEqual(initial, monitor.dispatch("tools/call", call, home)["structuredContent"])
                    path.unlink()
            self.assertEqual({"state": "unavailable"}, monitor.dispatch("tools/call", call, home)["structuredContent"])

    def test_bound_index_resolves_rollout_despite_unrelated_denial(self):
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder).resolve()
            sessions = home / "sessions"
            denied_directory = sessions / "unrelated"
            denied_directory.mkdir(parents=True)
            sid = str(uuid4())
            path = sessions / f"rollout-indexed-{sid}.jsonl"
            records = [
                {"type": "session_meta", "payload": {"id": sid}},
                {"type": "event_msg", "payload": {"type": "task_started", "turn_id": "t"}},
                {"type": "event_msg", "payload": {"type": "task_complete", "turn_id": "t", "duration_ms": 2000}},
            ]
            path.write_text("".join(json.dumps(row) + "\n" for row in records), encoding="utf8")
            outside = home / path.name
            outside.write_bytes(path.read_bytes())
            link = sessions / f"rollout-linked-{sid}.jsonl"
            link.symlink_to(outside)
            damaged = sessions / f"rollout-damaged-{sid}.jsonl"
            damaged.write_text("{", encoding="utf8")
            mismatch = sessions / f"rollout-mismatch-{sid}.jsonl"
            mismatch.write_text(json.dumps({"type": "session_meta", "payload": {"id": str(uuid4())}}), encoding="utf8")
            wrong_name = sessions / "other.jsonl"
            wrong_name.write_bytes(path.read_bytes())
            scandir = os.scandir

            def denied(target):
                if Path(target) == denied_directory:
                    raise PermissionError(13, "Permission denied", target)
                return scandir(target)

            def read():
                return monitor.dispatch("tools/call", {"name": monitor.TOOL, "_meta": {"threadId": sid}}, home)

            with closing(sqlite3.connect(home / "state_5.sqlite")) as db:
                db.execute("CREATE TABLE threads (id TEXT, rollout_path TEXT)")
                db.execute("INSERT INTO threads VALUES (?, ?)", (sid, str(path)))
                db.commit()
                with mock.patch.object(os, "scandir", side_effect=denied):
                    resolved = read()["structuredContent"]
                    self.assertEqual("complete", resolved["state"])
                    self.assertEqual(2000, resolved["durationMs"])
                    for candidates in ([], [path, path], [outside], [link], [wrong_name], [damaged], [mismatch]):
                        with self.subTest(candidates=candidates):
                            db.execute("DELETE FROM threads")
                            db.executemany("INSERT INTO threads VALUES (?, ?)", [(sid, str(candidate)) for candidate in candidates])
                            db.commit()
                            failed = read()
                            self.assertTrue(failed["isError"])
                            self.assertEqual({"state": "read-error"}, failed["structuredContent"])

    def test_snapshot_reuses_calculator_across_rollout_events(self):
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder).resolve()
            (home / "sessions").mkdir()
            sid = str(uuid4())
            rollout = home / "sessions" / f"rollout-fixture-{sid}.jsonl"

            def event(payload):
                return {"type": "event_msg", "payload": payload}

            records = [{"type": "session_meta", "payload": {"id": sid}},
                       event({"type": "task_started", "turn_id": "turn"})]
            records.extend(event({"type": "token_count", "info": {
                "total_token_usage": {"total_tokens": index},
                "last_token_usage": {"total_tokens": 256},
                "model_context_window": 1024,
            }}) for index in range(1, 65))
            records.extend([
                {"type": "token_usage_record", "payload": {"turn_id": "turn", "turn_token_usage": {
                    "output_tokens": 30, "input_tokens": 100, "cached_input_tokens": 25,
                }}},
                event({"type": "task_complete", "turn_id": "turn", "duration_ms": 2000}),
            ])
            rollout.write_text("".join(json.dumps(row) + "\n" for row in records), encoding="utf-8")
            with mock.patch.object(sqlite3, "connect", wraps=sqlite3.connect) as connect:
                result = monitor.snapshot(home, sid)
                connect.assert_called_once_with(":memory:")
            self.assertEqual("complete", result["state"])
            self.assertEqual(25, result["contextUsagePercent"])
            self.assertEqual(25, result["cacheHitPercent"])
            self.assertEqual(15, result["effectiveTps"])

    def test_two_interleaved_calls_do_not_cross_threads(self):
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder).resolve()
            directory = home / "sessions/2026/11/24"
            directory.mkdir(parents=True)
            def fixture(output):
                sid = str(uuid4())
                events = [
                    ("session_meta", {"id": sid}),
                    ("event_msg", {"type":"task_started", "turn_id":"t"}),
                    ("token_usage_record", {"response_id":"r", "turn_id":"t","turn_token_usage":{"output_tokens":output}}),
                    ("event_msg", {"type":"task_complete","turn_id":"t","duration_ms":2000,"time_to_first_token_ms":200}),
                ]
                path = directory / f"rollout-sample-{sid}.jsonl"
                path.write_text("".join(json.dumps({"type":k,"payload":v})+"\n" for k,v in events))
                return sid
            a,b=fixture(6),fixture(20)
            def read(meta):
                return monitor.dispatch("tools/call", {"name":monitor.TOOL,"_meta":meta}, home)["structuredContent"]
            for sid, expected in [(a,3),(b,10),(a,3)]:
                self.assertEqual(expected,read({"threadId":sid})["effectiveTps"])
            self.assertEqual("unbound",read({"openai/session":a})["state"])
            self.assertEqual("unbound",read({"threadId":a,"x-codex-turn-metadata":{"thread_id":b}})["state"])
            self.assertEqual("unavailable",read({"threadId":str(uuid4())})["state"])

    def test_tagged_counts_from_another_turn_do_not_change_current_context(self):
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder).resolve()
            directory = home / "sessions"
            directory.mkdir()
            sid = str(uuid4())
            rollout = directory / f"rollout-fixture-{sid}.jsonl"

            def event(kind, **payload):
                return {"type": kind, "payload": payload}

            def count(turn, cumulative, used):
                return event("event_msg", type="token_count", turn_id=turn, info={
                    "total_token_usage": {"total_tokens": cumulative},
                    "last_token_usage": {"total_tokens": used},
                    "model_context_window": 100,
                })

            records = [
                event("session_meta", id=sid),
                event("event_msg", type="task_started", turn_id="a"),
                event("event_msg", type="task_complete", turn_id="a", duration_ms=100),
                event("event_msg", type="task_started", turn_id="b"),
                count("b", 200, 20),
                count("a", 300, 70),
                count("b", 300, 30),
                count("a", 400, 90),
                count(None, 400, 90),
                event("token_usage_record", turn_id="b", turn_token_usage={"output_tokens": 10}),
                event("event_msg", type="task_complete", turn_id="b", duration_ms=2000),
            ]
            call = {"name": monitor.TOOL, "_meta": {"threadId": sid}}
            cases = [
                ("duplicate without turn id", [], 30),
                ("distinct count without turn id", [count(None, 500, 40)], 40),
                ("same counter with current turn id", [count("b", 400, 90)], 90),
                ("same cumulative with new current reading", [count("b", 300, 45)], 45),
                ("same cumulative with new untagged reading", [count(None, 300, 50)], 50),
            ]
            for name, extra, expected in cases:
                with self.subTest(name=name):
                    playback = records[:-2] + extra + records[-2:]
                    rollout.write_text("".join(json.dumps(row) + "\n" for row in playback), encoding="utf-8")
                    result = monitor.dispatch("tools/call", call, home)["structuredContent"]
                    self.assertEqual("complete", result["state"])
                    self.assertEqual(5, result["effectiveTps"])
                    self.assertEqual(expected, result["contextUsagePercent"])


    def test_legacy_replay_preserves_same_id_retries_and_metric_backfill(self):
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder).resolve()
            directory = home / "sessions"
            directory.mkdir()
            sid = str(uuid4())
            rollout = directory / f"rollout-fixture-{sid}.jsonl"

            def emit(kind, **payload):
                with rollout.open("a", encoding="utf-8", newline="\n") as writer:
                    writer.write(json.dumps({"type": kind, "payload": payload}) + "\n")

            def turn(event, **fields):
                emit("event_msg", type=event, turn_id="a", **fields)

            def read():
                call = {"name": monitor.TOOL, "_meta": {"threadId": sid}}
                return monitor.dispatch("tools/call", call, home)["structuredContent"]

            emit("session_meta", id=sid)
            turn("task_started")
            turn("turn_aborted")
            self.assertEqual("interrupted", read()["state"])
            turn("task_started")
            turn("task_complete", duration_ms=2000)
            self.assertIsNone(read()["effectiveTps"])
            emit("token_usage_record", turn_id="a", turn_token_usage={"output_tokens": 10})
            turn("task_complete", duration_ms=2000)
            self.assertEqual(5, read()["effectiveTps"])

    def test_duplicate_rollouts_require_host_index_and_matching_header(self):
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder).resolve()
            sessions = home / "sessions"
            sessions.mkdir()
            sid = str(uuid4())
            old = sessions / f"rollout-sample-{sid}.jsonl"
            active = sessions / f"rollout-sample-{sid}_{uuid4()}.jsonl"
            old.touch()
            active.touch()
            self.assertIsNone(monitor.rollout_path(home, sid))
            with closing(sqlite3.connect(home / "state_5.sqlite")) as db, db:
                db.execute("CREATE TABLE threads (id TEXT, rollout_path TEXT)")
                db.execute("INSERT INTO threads VALUES (?, ?)", (sid, str(active)))
            self.assertEqual(active, monitor.rollout_path(home, sid))
            lstat = Path.lstat

            def denied(target):
                if target == home / "state_5.sqlite":
                    raise PermissionError(13, "Permission denied", target)
                return lstat(target)

            with mock.patch.object(Path, "lstat", denied):
                failed = monitor.dispatch("tools/call", {"name": monitor.TOOL, "_meta": {"threadId": sid}}, home)
                self.assertTrue(failed["isError"])
            with closing(sqlite3.connect(home / "state_5.sqlite")) as db, db:
                db.execute("BEGIN EXCLUSIVE")
                unavailable = monitor.dispatch("tools/call", {"name": monitor.TOOL, "_meta": {"threadId": sid}}, home)
                self.assertIs(unavailable["isError"], True)
                self.assertEqual("read-error", unavailable["structuredContent"]["state"])
            active.write_text(json.dumps({"type": "session_meta", "payload": {"id": str(uuid4())}}) + "\n")
            self.assertEqual("unavailable", monitor.snapshot(home, sid)["state"])

    def test_interrupted_turn_keeps_previous_counters_and_ignores_partial_append(self):
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder).resolve()
            sessions = home / "sessions"
            sessions.mkdir()
            sid = str(uuid4())
            path = sessions / f"rollout-sample-{sid}.jsonl"
            events = [
                ("session_meta", {"id": sid}),
                ("event_msg", {"type": "task_started", "turn_id": "first"}),
                ("event_msg", {"type": "token_count", "info": {
                    "total_token_usage": {"total_tokens": 800},
                    "last_token_usage": {"total_tokens": 60}, "model_context_window": 100,
                }}),
                ("token_usage_record", {"turn_id": "first", "response_id": "same",
                                        "turn_token_usage": {"output_tokens": 10}}),
                ("token_usage_record", {"turn_id": "first", "response_id": "same",
                                        "turn_token_usage": {"output_tokens": 60, "input_tokens": 80,
                                                             "cached_input_tokens": 20}}),
                ("event_msg", {"type": "task_complete", "turn_id": "first", "duration_ms": 2000,
                               "time_to_first_token_ms": 400}),
                ("event_msg", {"type": "task_started", "turn_id": "second"}),
            ]
            path.write_text("".join(json.dumps({"type": kind, "payload": payload}) + "\n"
                                    for kind, payload in events), encoding="utf8")
            running = monitor.snapshot(home, sid)
            self.assertEqual("running", running["state"])
            self.assertEqual({"state": "complete", "effectiveTps": 30.0, "ttftMs": 400,
                              "durationMs": 2000, "responses": 1, "outputTokens": 60,
                              "inputTokens": 80, "cacheReadTokens": 20,
                              "cacheHitPercent": 25.0, "contextUsagePercent": 60.0}, running["lastCompleted"])
            with path.open("a", encoding="utf8") as stream:
                stream.write(json.dumps({"type": "event_msg", "payload": {
                    "type": "turn_aborted", "turn_id": "second"}}) + "\n")
                stream.write('{"type": "partial')
            interrupted = monitor.snapshot(home, sid)
            self.assertEqual("interrupted", interrupted["state"])
            self.assertEqual(running["lastCompleted"], interrupted["lastCompleted"])
            repeated = events[2][1]
            second = [*events, ("event_msg", repeated),
                      ("token_usage_record", {"turn_id": "second", "turn_token_usage": {"output_tokens": 1}}),
                      ("event_msg", {"type": "task_complete", "turn_id": "second", "duration_ms": 1000})]
            path.write_text("".join(json.dumps({"type": kind, "payload": payload}) + "\n"
                                    for kind, payload in second), encoding="utf8")
            self.assertNotIn("contextUsagePercent", monitor.snapshot(home, sid))

    def test_inspector_surfaces_report_the_same_release(self):
        package = monitor.ROOT.parents[1]
        manifests = [
            package / "hub-package.json",
            package / "plugins/antigravity/plugin.json",
            package / "plugins/zcode/.zcode-plugin/plugin.json",
            monitor.ROOT / ".codex-plugin/plugin.json",
        ]
        versions = [json.loads(path.read_text("utf8"))["version"] for path in manifests]
        marketplace = json.loads((package / "marketplace.json").read_text("utf8"))
        versions += [entry["version"] for entry in marketplace["plugins"] if entry["name"] == "azhou-agent-inspector"]
        self.assertEqual(5, len(versions))
        self.assertEqual(1, len(set(versions)), versions)
        version = versions[0]
        hello = monitor.dispatch("initialize", {}, None)
        self.assertEqual(version, hello["serverInfo"]["version"])

    def test_display_brand_does_not_change_native_install_identity(self):
        package = monitor.ROOT.parents[1]
        def read(relative):
            return json.loads((package / relative).read_text("utf8"))

        hub = read("hub-package.json")
        codex = read("plugins/azhou-agent-inspector/.codex-plugin/plugin.json")
        zcode = read("plugins/zcode/.zcode-plugin/plugin.json")
        antigravity = read("plugins/antigravity/plugin.json")
        self.assertEqual("Super Workbench", hub["display_name"])
        self.assertEqual("Super Workbench", codex["interface"]["displayName"])
        self.assertEqual("Super Workbench", antigravity["displayName"])
        self.assertEqual("azhou-agent-inspector", codex["name"])
        self.assertEqual("azhou-agent-inspector", zcode["name"])
        self.assertEqual("azhou-agent-workbench", antigravity["name"])
        for view in zcode["extension"]["contributes"]["views"]:
            self.assertEqual({"Super Workbench"}, set(view["title"].values()))

    def test_resource_is_registered_and_self_contained(self):
        listed = monitor.dispatch("tools/list",{},None)["tools"][0]
        self.assertEqual([{"type":"thread"}],listed["_meta"]["openai/ui"]["entrypoints"])
        html = monitor.dispatch("resources/read",{"uri":monitor.URI},None)["contents"][0]["text"]
        for filename in ("azhou.webp", "wallpaper.webp"):
            data = base64.b64encode((monitor.ROOT / filename).read_bytes()).decode("ascii")
            self.assertIn(f"data:image/webp;base64,{data}", html)
        self.assertNotIn("__ART__", html)
        self.assertNotIn("__WALLPAPER__", html)

    def test_thread_binding_accepts_consistent_metadata_and_rejects_ambiguous_ids(self):
        sid, other = str(uuid4()), str(uuid4())
        self.assertEqual(monitor.thread_id({
            "threadId": sid.upper(),
            "x-codex-turn-metadata": json.dumps({"thread_id": sid, "session_id": sid}),
        }), sid)
        for meta in [
            {"openai/session": sid},
            {"threadId": "../" + sid},
            {"threadId": sid + "/extra"},
            {"threadId": sid, "x-codex-turn-metadata": {"session_id": other}},
            {"x-codex-turn-metadata": "{invalid"},
        ]:
            with self.subTest(meta=meta):
                self.assertIsNone(monitor.thread_id(meta))

    def test_foreign_turn_events_cannot_replace_bound_turn_counters(self):
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder).resolve()
            (home / "sessions").mkdir()
            sid = str(uuid4())
            events = [
                ("session_meta", {"id": sid}),
                ("event_msg", {"type": "task_started", "turn_id": "selected"}),
                ("token_usage_record", {"turn_id": "selected", "response_id": "selected-response",
                                       "turn_token_usage": {"output_tokens": 10}}),
                ("token_usage_record", {"turn_id": "other", "response_id": "foreign-private-response",
                                       "turn_token_usage": {"output_tokens": 9000}}),
                ("event_msg", {"type": "task_complete", "turn_id": "other", "duration_ms": 1}),
                ("event_msg", {"type": "turn_aborted", "turn_id": "other"}),
                ("event_msg", {"type": "task_complete", "turn_id": "selected", "duration_ms": 2000}),
            ]
            path = home / "sessions" / f"rollout-fixture-{sid}.jsonl"
            path.write_text("".join(json.dumps({"type": kind, "payload": payload}) + "\n"
                                    for kind, payload in events), encoding="utf8")
            result = monitor.dispatch("tools/call", {"name": monitor.TOOL, "_meta": {"threadId": sid}}, home)
            self.assertEqual(result["structuredContent"], {
                "state": "complete", "cacheHitPercent": None, "durationMs": 2000,
                "ttftMs": None, "outputTokens": 10, "responses": 1, "effectiveTps": 5.0,
            })
            self.assertEqual(json.loads(result["content"][0]["text"]), result["structuredContent"])
            self.assertNotIn("foreign-private-response", json.dumps(result))
            self.assertNotIn(sid, json.dumps(result))

    def test_invalid_counters_remain_unknown_instead_of_fabricating_metrics(self):
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder).resolve()
            (home / "sessions").mkdir()
            sid = str(uuid4())
            path = home / "sessions" / f"rollout-fixture-{sid}.jsonl"
            for value in [-1, True, 1.5, "12", None]:
                with self.subTest(value=value):
                    events = [
                        ("session_meta", {"id": sid}),
                        ("event_msg", {"type": "task_started", "turn_id": "t"}),
                        ("token_usage_record", {"turn_id": "t", "turn_token_usage": {
                            "output_tokens": value, "input_tokens": value, "cached_input_tokens": value,
                        }}),
                        ("event_msg", {"type": "task_complete", "turn_id": "t",
                                       "duration_ms": value, "time_to_first_token_ms": value}),
                    ]
                    path.write_text("".join(json.dumps({"type": kind, "payload": payload}) + "\n"
                                            for kind, payload in events), encoding="utf8")
                    result = monitor.snapshot(home, sid)
                    self.assertEqual(result["state"], "complete")
                    for name in ["durationMs", "ttftMs", "outputTokens", "cacheHitPercent", "effectiveTps"]:
                        self.assertIsNone(result[name], name)

    def test_zero_usage_is_valid_but_zero_duration_and_overcounted_cache_have_no_rate(self):
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder).resolve()
            (home / "sessions").mkdir()
            sid = str(uuid4())
            path = home / "sessions" / f"rollout-fixture-{sid}.jsonl"
            for output, duration, input_tokens, cached, speed, hit in [
                (0, 1000, 10, 0, 0.0, 0.0),
                (10, 0, 0, 0, None, None),
                (10, 2000, 10, 11, 5.0, None),
            ]:
                with self.subTest(output=output, duration=duration, cached=cached):
                    events = [
                        ("session_meta", {"id": sid}),
                        ("event_msg", {"type": "task_started", "turn_id": "t"}),
                        ("token_usage_record", {"turn_id": "t", "turn_token_usage": {
                            "output_tokens": output, "input_tokens": input_tokens, "cached_input_tokens": cached,
                        }}),
                        ("event_msg", {"type": "task_complete", "turn_id": "t", "duration_ms": duration}),
                    ]
                    path.write_text("".join(json.dumps({"type": kind, "payload": payload}) + "\n"
                                            for kind, payload in events), encoding="utf8")
                    result = monitor.snapshot(home, sid)
                    self.assertEqual(result["outputTokens"], output)
                    self.assertEqual(result["durationMs"], duration)
                    self.assertEqual(result["effectiveTps"], speed)
                    self.assertEqual(result["cacheHitPercent"], hit)

    def test_malformed_rollout_reports_read_error_and_a_repaired_file_recovers(self):
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder).resolve()
            (home / "sessions").mkdir()
            sid = str(uuid4())
            path = home / "sessions" / f"rollout-fixture-{sid}.jsonl"
            meta = {"name": monitor.TOOL, "_meta": {"threadId": sid}}
            path.write_text('{"broken":\n', encoding="utf8")
            failed = monitor.dispatch("tools/call", meta, home)
            self.assertTrue(failed["isError"])
            self.assertEqual(failed["structuredContent"], {"state": "read-error"})
            header = json.dumps({"type": "session_meta", "payload": {"id": sid}}) + "\n"
            path.write_text(header + '{"partial":', encoding="utf8")
            self.assertEqual(monitor.dispatch("tools/call", meta, home)["structuredContent"], {"state": "empty"})
            for record in ['{"broken":\n', '[]\n']:
                with self.subTest(record=record):
                    path.write_text(header + record, encoding="utf8")
                    failed = monitor.dispatch("tools/call", meta, home)
                    self.assertTrue(failed["isError"])
                    self.assertEqual(failed["structuredContent"], {"state": "read-error"})
            path.write_text(header, encoding="utf8")
            self.assertEqual(monitor.dispatch("tools/call", meta, home)["structuredContent"], {"state": "empty"})

    def test_codex_plugin_ships_azhou_workbench_skill(self):
        plugin = Path(__file__).resolve().parents[1] / "plugins" / "azhou-agent-inspector"
        manifest = json.loads((plugin / ".codex-plugin" / "plugin.json").read_text("utf8"))
        self.assertEqual("./skills/", manifest.get("skills"))
        skill = (plugin / "skills" / "azhou-workbench" / "SKILL.md").read_text("utf8")
        lines = skill.splitlines()
        self.assertEqual("---", lines[0])
        end = lines.index("---", 1)
        frontmatter = "\n".join(lines[1:end])
        self.assertRegex(frontmatter, r"(?m)^name:\s*azhou-workbench\s*$")
        self.assertRegex(frontmatter, r"(?m)^description:\s*\S+")
        body = "\n".join(lines[end + 1:])
        self.assertIn("session_performance", body)
