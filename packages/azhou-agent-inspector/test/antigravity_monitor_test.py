from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import importlib.util
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
from threading import Event
import unittest
from unittest import mock

PLUGIN = Path(__file__).resolve().parents[1] / "plugins" / "antigravity"
sys.path.insert(0, str(PLUGIN))
metrics_spec = importlib.util.spec_from_file_location("azhou_antigravity_metrics", PLUGIN / "metrics.py")
metrics = importlib.util.module_from_spec(metrics_spec)
metrics_spec.loader.exec_module(metrics)
sys.path.pop(0)
spec = importlib.util.spec_from_file_location("antigravity_server", PLUGIN / "server.py")
server = importlib.util.module_from_spec(spec)
old_metrics = sys.modules.get("metrics")
sys.modules["metrics"] = metrics
try:
    spec.loader.exec_module(server)
finally:
    if old_metrics is None:
        del sys.modules["metrics"]
    else:
        sys.modules["metrics"] = old_metrics

SESSION = "12345678-1234-1234-1234-123456789abc"
OTHER = "22345678-1234-1234-1234-123456789abc"
HOOKS = json.loads((PLUGIN / "hooks.json").read_text())


class AntigravityPluginDefaultsTest(unittest.TestCase):
    def test_server_initialization_reports_native_release(self):
        manifest = json.loads((PLUGIN / "plugin.json").read_text("utf8"))
        self.assertEqual(manifest["version"], server.dispatch("initialize", {})["serverInfo"]["version"])

    def test_packaged_server_preserves_the_saved_panel_route_and_tool_name_budget(self):
        manifest = json.loads((PLUGIN / "plugin.json").read_text("utf8"))
        servers = json.loads((PLUGIN / "mcp_config.json").read_text("utf8"))["mcpServers"]
        self.assertEqual({"workbench"}, set(servers), "v3 saved panels resolve the exact server ID")
        config = servers["workbench"]
        self.assertEqual("python3", config["command"])
        entry = [arg.replace("${PLUGIN_ROOT}", str(PLUGIN)) for arg in config["args"]]
        requests = [{"jsonrpc": "2.0", "id": i, "method": method}
                    for i, method in enumerate(("tools/list", "resources/list"))]
        result = subprocess.run(
            [sys.executable, "-B", *entry],
            input="".join(json.dumps(request) + chr(10) for request in requests),
            text=True, encoding="utf-8", capture_output=True, check=True, timeout=10,
        )
        tool_response, resource_response = map(json.loads, result.stdout.splitlines())
        tools = {tool["name"]: tool for tool in tool_response["result"]["tools"]}
        registered_server = f"{manifest['name']}_{next(iter(servers))}"
        prefix = f"mcp_{registered_server}_"
        self.assertEqual(36, len(prefix))
        for name in tools:
            self.assertLessEqual(len(prefix + name), 64, f"Antigravity cannot load {prefix + name}")
        self.assertEqual({"session_performance", "refresh_session"}, set(tools))
        panel_tool = tools["session_performance"]
        self.assertEqual(("azhou-agent-workbench_workbench", "session_performance"),
                         (registered_server, panel_tool["name"]))
        self.assertEqual("ui://azhou/antigravity.html", panel_tool["_meta"]["ui"]["resourceUri"])
        self.assertIn("aux_pane", {item["type"] for item in
                                  panel_tool["_meta"]["com.google.antigravity/ui"]["entrypoints"]})
        self.assertIn("ui://azhou/antigravity.html",
                      {item["uri"] for item in resource_response["result"]["resources"]})
        skill = (PLUGIN / "skills" / "azhou-workbench" / "SKILL.md").read_text("utf8")
        self.assertIn("`azhou-agent-workbench_workbench` MCP tool `session_performance`", skill)

    def test_timing_hook_is_enabled_for_new_installations(self):
        default_events = {event for hook in HOOKS.values() if hook["enabled"]
                          for event in hook if event != "enabled"}
        self.assertEqual({"PreInvocation", "Stop"}, default_events)
        usage = HOOKS["azhou-workbench-token-usage"]
        self.assertIs(usage["enabled"], False)
        self.assertEqual({"PostInvocation"}, set(usage) - {"enabled"})

    def test_plugin_ships_azhou_workbench_slash_skill(self):
        skill = (PLUGIN / "skills" / "azhou-workbench" / "SKILL.md").read_text("utf8")
        lines = skill.splitlines()
        self.assertEqual("---", lines[0])
        end = lines.index("---", 1)
        frontmatter = "\n".join(lines[1:end])
        self.assertRegex(frontmatter, r"(?m)^name:\s*azhou-workbench\s*$")
        self.assertRegex(frontmatter, r"(?m)^description:\s*\S+")
        body = "\n".join(lines[end + 1:])
        self.assertIn("session_performance", body)


@unittest.skipUnless(os.name == "posix" and metrics.fcntl is not None, "requires POSIX state locking")
class AntigravityTimingTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.home = Path(self.temporary.name).resolve()
        self.workspace = self.home / "project"
        self.workspace.mkdir()
        marker = mock.patch.object(metrics, "_boot_marker", return_value="a" * 64)
        self.boot_marker = marker.start()
        self.addCleanup(marker.stop)

    def event(self, name, session=SESSION, **fields):
        return {"hookEventName": name, "conversationId": session,
                "cwd": str(self.workspace), "workspacePaths": [str(self.workspace)], **fields}

    def start(self, session=SESSION):
        metrics.record(self.event("PreInvocation", session, invocationNum=0), home=self.home)

    def stop(self, session=SESSION, **fields):
        event = {"fullyIdle": True, "continuationActive": False, "terminationReason": "NO_TOOL_CALL"}
        event.update(fields)
        metrics.record(self.event("Stop", session, **event), home=self.home)

    def test_enabling_during_invocation_leaves_unmatched_session_unavailable(self):
        launch = {"name": server.TOOL, "arguments": {}, "_meta": {
            "antigravity.google/conversation_id": SESSION,
            "antigravity.google/root_conversation_id": SESSION,
        }}
        with mock.patch.dict(os.environ, AZHOU_WORKBENCH_HOME=str(self.home)):
            self.stop()
            initial = server.dispatch("tools/call", launch)
            self.assertNotIn("isError", initial)
            self.assertEqual({"state": "unavailable"}, initial["structuredContent"])
            token = initial["_meta"]["azhou/refresh_token"]
            self.addCleanup(server.refresh_tokens.pop, token, None)
            refresh = {"name": "refresh_session", "arguments": {"token": token}}
            self.start("00000000-0000-4000-8000-000000000004")
            existing = set((self.home / ".cache").rglob("*.json"))
            self.assertEqual(1, len(existing))
            metrics.record(self.event("PreInvocation", invocationNum=1), home=self.home)
            metrics.record(self.event("PostInvocation", invocationNum=0), home=self.home, observe_usage=True)
            self.stop()
            self.assertEqual(existing, set((self.home / ".cache").rglob("*.json")))
            pending = server.dispatch("tools/call", refresh)
            self.assertNotIn("isError", pending)
            self.assertEqual({"state": "unavailable"}, pending["structuredContent"])
            self.start()
            self.stop()
            self.assertEqual("complete", server.dispatch("tools/call", refresh)["structuredContent"]["state"])

    def test_timing_is_scoped_to_session_and_reports_only_duration(self):
        with mock.patch.object(metrics.time, "time_ns", side_effect=[10_000_000_000, 11_500_000_000]), \
             mock.patch.object(metrics.time, "monotonic_ns", side_effect=[20_000_000_000, 21_500_000_000]):
            self.start()
            self.stop()
        self.assertEqual({"state": "complete", "durationMs": 1500}, metrics.snapshot(SESSION, home=self.home))
        self.assertEqual({"state": "unavailable"}, metrics.snapshot(OTHER, home=self.home))
        files = list((self.home / ".cache").rglob("*.json"))
        self.assertEqual(1, len(files))
        self.assertNotIn(SESSION, str(files[0]))
        state = json.loads(files[0].read_text())
        self.assertEqual({"state", "durationMs", "workspace", "boot", "finished_mono_ns"}, set(state))
        self.assertRegex(state["workspace"], r"^[a-f0-9]{64}$")
        self.assertEqual(21_500_000_000, state["finished_mono_ns"])

    def test_last_completed_sample_stays_in_its_session_and_workspace(self):
        self.start()
        self.stop()
        previous = metrics.snapshot(SESSION, home=self.home)
        self.assertEqual("complete", previous["state"])
        self.start()
        self.assertEqual({"state": "running", "lastCompleted": previous},
                         metrics.snapshot(SESSION, home=self.home))
        self.assertEqual({"state": "unavailable"}, metrics.snapshot(OTHER, home=self.home))
        self.stop(terminationReason="USER_CANCELED")
        self.assertEqual({"state": "interrupted", "lastCompleted": previous},
                         metrics.snapshot(SESSION, home=self.home))
        self.workspace = self.home / "other"
        self.workspace.mkdir()
        self.start()
        self.assertEqual({"state": "running"}, metrics.snapshot(SESSION, home=self.home))

    def test_usage_and_rate_follow_the_current_turn_and_model_invocations(self):
        log = self.home / ".gemini" / "antigravity-cli" / "brain" / SESSION / ".system_generated" / "logs" / "transcript_full.jsonl"
        log.parent.mkdir(parents=True)
        rows = [{"step_index": 0, "type": "USER_INPUT", "content": "private synthetic text"}]

        def write_rows():
            log.write_text("".join(json.dumps(row) + "\n" for row in rows))

        read_usage = metrics.usage.invocation_usage
        with mock.patch.object(metrics.usage, "invocation_usage", side_effect=lambda p, s: read_usage(p, s, home=self.home)), \
             mock.patch.object(metrics.time, "time_ns",
                               side_effect=[10_000_000_000, 11_000_000_000, 14_000_000_000, 15_000_000_000, 15_000_000_000]), \
             mock.patch.object(metrics.time, "monotonic_ns",
                               side_effect=[20_000_000_000, 21_000_000_000, 24_000_000_000, 25_000_000_000, 25_000_000_000]):
            self.start()
            rows.append({"step_index": 1, "type": "PLANNER_RESPONSE", "source": "MODEL", "status": "DONE",
                         "input_tokens": 100, "output_tokens": 20, "cache_read_tokens": 5})
            write_rows()
            metrics.record(self.event("PostInvocation", invocationNum=0, initialNumSteps=1,
                                      transcriptPath=str(log)), home=self.home, observe_usage=True)
            rows.append({"step_index": 2, "type": "GENERIC"})
            metrics.record(self.event("PreInvocation", invocationNum=1), home=self.home)
            rows.append({"step_index": 3, "type": "PLANNER_RESPONSE", "source": "MODEL", "status": "DONE",
                         "input_tokens": 30, "output_tokens": 10, "cache_read_tokens": 7})
            write_rows()
            metrics.record(self.event("PostInvocation", invocationNum=1, initialNumSteps=3,
                                      transcriptPath=str(log)), home=self.home, observe_usage=True)
            self.stop()
        result = metrics.snapshot(SESSION, home=self.home)
        self.assertEqual((130, 30, 12), (result["inputTokens"], result["outputTokens"], result["cacheReadTokens"]))
        self.assertEqual(5000, result["durationMs"])
        self.assertEqual(15, result["outputTokensPerSecond"])
        self.assertEqual(6, result["effectiveTps"])
        self.assertEqual(8.5, result.get("cacheHitPercent"))
        self.start()
        self.assertEqual(8.5, metrics.snapshot(SESSION, home=self.home)["lastCompleted"].get("cacheHitPercent"))
        state = next((self.home / ".cache").rglob("*.json")).read_text()
        self.assertNotIn("private synthetic text", state)

    def test_workbench_cache_rate_distinguishes_warm_zero_and_missing_usage(self):
        for uncached, cached, expected in (
            (2643, 94396, 97.3),
            (97449, 0, 0),
            (0, 10, 100),
            (99999, 1, 0.001),
            (0, 0, None),
            (10, None, None),
        ):
            with self.subTest(uncached=uncached, cached=cached):
                counts = {"input_tokens": uncached, "output_tokens": 5}
                if cached is not None:
                    counts["cache_read_tokens"] = cached
                self.start()
                with mock.patch.object(metrics.usage, "invocation_usage", return_value=counts if cached is not None else None):
                    metrics.record(self.event("PostInvocation", invocationNum=0), home=self.home, observe_usage=True)
                self.stop()
                result = metrics.snapshot(SESSION, home=self.home)
                if expected is None:
                    self.assertNotIn("cacheHitPercent", result)
                else:
                    self.assertAlmostEqual(expected, result["cacheHitPercent"])

    def test_usage_rejects_wrong_session_truncation_and_symlinks(self):
        log = self.home / ".gemini" / "antigravity" / "brain" / SESSION / ".system_generated" / "logs" / "transcript.jsonl"
        log.parent.mkdir(parents=True)
        row = {"step_index": 0, "type": "PLANNER_RESPONSE", "source": "MODEL", "status": "DONE",
               "input_tokens": 10, "output_tokens": 5, "cache_read_tokens": 0}
        log.write_text(json.dumps(row) + "\n")
        payload = {"transcriptPath": str(log), "initialNumSteps": 0}
        self.assertEqual(5, metrics.usage.invocation_usage(payload, SESSION, home=self.home)["output_tokens"])
        self.assertIsNone(metrics.usage.invocation_usage(payload, OTHER, home=self.home))
        log.write_text(json.dumps(row))
        self.assertIsNone(metrics.usage.invocation_usage(payload, SESSION, home=self.home))
        log.unlink()
        outside = self.home / "outside.jsonl"
        outside.write_text(json.dumps(row) + "\n")
        log.symlink_to(outside)
        self.assertIsNone(metrics.usage.invocation_usage(payload, SESSION, home=self.home))

    def test_usage_rejects_ambiguous_or_incomplete_model_records(self):
        log = self.home / ".gemini" / "antigravity" / "brain" / SESSION / ".system_generated" / "logs" / "transcript.jsonl"
        log.parent.mkdir(parents=True)
        row = {"step_index": 0, "type": "PLANNER_RESPONSE", "source": "MODEL", "status": "DONE",
               "input_tokens": 10, "output_tokens": 5, "cache_read_tokens": 0}
        payload = {"transcriptPath": str(log), "initialNumSteps": 0}
        log.write_text(json.dumps(row) + "\n" + json.dumps({**row, "step_index": 1}) + "\n")
        self.assertIsNone(metrics.usage.invocation_usage(payload, SESSION, home=self.home))
        log.write_text(json.dumps({**row, "status": "RUNNING"}) + "\n")
        self.assertIsNone(metrics.usage.invocation_usage(payload, SESSION, home=self.home))
        log.write_text(json.dumps({**row, "step_index": 1}) + "\n")
        self.assertIsNone(metrics.usage.invocation_usage(payload, SESSION, home=self.home))

    def test_missing_post_invocation_keeps_timing_without_inventing_usage(self):
        counts = {"input_tokens": 10, "output_tokens": 5, "cache_read_tokens": 0}
        with mock.patch.object(metrics.usage, "invocation_usage", return_value=counts) as read:
            self.start()
            metrics.record(self.event("PostInvocation", invocationNum=0), home=self.home)
            read.assert_not_called()
            metrics.record(self.event("PostInvocation", invocationNum=0), home=self.home, observe_usage=True)
            metrics.record(self.event("PreInvocation", invocationNum=1), home=self.home)
            self.stop()
        read.assert_called_once()
        self.assertEqual({"state", "durationMs"}, set(metrics.snapshot(SESSION, home=self.home)))

    def test_duplicate_post_invocation_never_reuses_usage(self):
        counts = {"input_tokens": 10, "output_tokens": 5, "cache_read_tokens": 0}
        with mock.patch.object(metrics.usage, "invocation_usage", return_value=counts):
            self.start()
            event = self.event("PostInvocation", invocationNum=0)
            metrics.record(event, home=self.home, observe_usage=True)
            metrics.record(event, home=self.home, observe_usage=True)
            self.stop()
        self.assertEqual({"state", "durationMs"}, set(metrics.snapshot(SESSION, home=self.home)))

    def test_ambiguous_overlapping_events_never_make_a_duration(self):
        self.start()
        self.start()
        self.stop()
        self.assertEqual({"state": "unavailable"}, metrics.snapshot(SESSION, home=self.home))

    def test_wrong_workspace_and_nonidle_stop_do_not_complete(self):
        self.start()
        self.stop(fullyIdle=False)
        other = self.home / "other"
        other.mkdir()
        event = self.event("Stop", fullyIdle=True, continuationActive=False, terminationReason="NO_TOOL_CALL")
        event.update(cwd=str(other), workspacePaths=[str(other)])
        metrics.record(event, home=self.home)
        self.assertEqual({"state": "running"}, metrics.snapshot(SESSION, home=self.home))

    def test_cancel_does_not_report_completed_timing(self):
        self.start()
        self.stop(terminationReason="USER_CANCELED")
        self.assertEqual({"state": "interrupted"}, metrics.snapshot(SESSION, home=self.home))

    def test_new_boot_can_replace_running_and_ambiguous_state(self):
        for old_state in ("running", "ambiguous"):
            with self.subTest(old_state=old_state):
                self.boot_marker.return_value = "a" * 64
                with mock.patch.object(metrics.time, "time_ns", return_value=30_000_000_000_000), \
                     mock.patch.object(metrics.time, "monotonic_ns", return_value=14_400_000_000_000):
                    self.start()
                    if old_state != "running":
                        self.start()
                self.boot_marker.return_value = "b" * 64
                with mock.patch.object(metrics.time, "time_ns", side_effect=[31_000_000_000_000, 31_001_500_000_000]), \
                     mock.patch.object(metrics.time, "monotonic_ns", side_effect=[2_000_000_000, 3_500_000_000]):
                    self.start()
                    self.stop()
                self.assertEqual("complete", metrics.snapshot(SESSION, home=self.home)["state"])
                self.assertEqual(1500, metrics.snapshot(SESSION, home=self.home)["durationMs"])
                self.boot_marker.return_value = "c" * 64
                self.assertEqual({"state": "complete", "durationMs": 1500}, metrics.snapshot(SESSION, home=self.home))

    def test_same_boot_elapsed_ignores_clock_steps_but_rejects_overlap(self):
        second = 1_000_000_000
        for jump in (-60, 60):
            with self.subTest(jump=jump):
                with mock.patch.object(metrics.time, "time_ns",
                                       side_effect=[100 * second, (101 + jump) * second, (102 + jump) * second]), \
                     mock.patch.object(metrics.time, "monotonic_ns",
                                       side_effect=[10 * second, 11 * second, 12 * second]):
                    self.start()
                    self.start()
                    with mock.patch.object(metrics.time, "time_ns", return_value=101 * second), \
                         mock.patch.object(metrics.time, "monotonic_ns", return_value=11 * second):
                        self.assertEqual({"state": "unavailable"}, metrics.snapshot(SESSION, home=self.home))
                    self.stop()
                self.assertEqual({"state": "unavailable"}, metrics.snapshot(SESSION, home=self.home))
                with mock.patch.object(metrics.time, "time_ns", side_effect=[103 * second, (105 + jump) * second]), \
                     mock.patch.object(metrics.time, "monotonic_ns", side_effect=[13 * second, 15 * second]):
                    self.start()
                    self.stop()
                self.assertEqual({"state": "complete", "durationMs": 2000}, metrics.snapshot(SESSION, home=self.home))
                path = next((self.home / ".cache").rglob("*.json"))
                path.unlink()

    def test_reboot_and_expired_timing_keep_the_verified_prior_turn(self):
        self.start()
        self.stop()
        prior = metrics.snapshot(SESSION, home=self.home)
        self.start()
        self.boot_marker.return_value = "b" * 64
        unavailable = {"state": "unavailable", "lastCompleted": prior}
        self.assertEqual(unavailable, metrics.snapshot(SESSION, home=self.home))
        self.start()
        self.assertEqual({"state": "running", "lastCompleted": prior}, metrics.snapshot(SESSION, home=self.home))
        with mock.patch.object(metrics.time, "monotonic_ns",
                               return_value=metrics.time.monotonic_ns() + metrics.MAX_DURATION_NS + 1):
            self.assertEqual(unavailable, metrics.snapshot(SESSION, home=self.home))
            self.stop()
        self.assertEqual(unavailable, metrics.snapshot(SESSION, home=self.home))

    def test_missing_boot_identity_and_legacy_records_fail_closed(self):
        self.start()
        path = next((self.home / ".cache").rglob("*.json"))
        legacy = json.loads(path.read_text())
        del legacy["boot"]
        path.write_text(json.dumps(legacy))
        self.start()
        self.stop()
        self.assertEqual({"state": "unavailable"}, metrics.snapshot(SESSION, home=self.home))

        self.start()
        self.boot_marker.return_value = None
        self.assertEqual({"state": "unavailable"}, metrics.snapshot(SESSION, home=self.home))
        with mock.patch.object(metrics.usage, "invocation_usage") as observe:
            metrics.record(self.event("PostInvocation", invocationNum=0), home=self.home, observe_usage=True)
            observe.assert_not_called()
        self.stop()
        self.boot_marker.return_value = "a" * 64
        self.stop()
        self.assertEqual({"state": "unavailable"}, metrics.snapshot(SESSION, home=self.home))
        self.start()
        self.stop()
        self.assertEqual("complete", metrics.snapshot(SESSION, home=self.home)["state"])

    def test_idle_stop_retires_unmeasurable_turn_and_fences_delayed_opening(self):
        second = 1_000_000_000
        for missing_at_start in (True, False):
            with self.subTest(missing_at_start=missing_at_start):
                self.boot_marker.return_value = None if missing_at_start else "a" * 64
                with mock.patch.object(metrics.time, "monotonic_ns", return_value=10 * second):
                    self.start()
                self.boot_marker.return_value = "a" * 64 if missing_at_start else None
                if not missing_at_start:
                    with mock.patch.object(metrics.time, "monotonic_ns", return_value=9 * second):
                        self.stop()
                    self.boot_marker.return_value = "a" * 64
                    with mock.patch.object(metrics.time, "monotonic_ns", return_value=11 * second):
                        self.assertEqual({"state": "running"}, metrics.snapshot(SESSION, home=self.home))
                    self.boot_marker.return_value = None
                with mock.patch.object(metrics.time, "monotonic_ns", return_value=12 * second):
                    self.stop()
                self.assertEqual({"state": "unavailable"}, metrics.snapshot(SESSION, home=self.home))
                self.boot_marker.return_value = "a" * 64
                with mock.patch.object(metrics.time, "monotonic_ns", return_value=11 * second):
                    self.start()
                    self.assertEqual({"state": "unavailable"}, metrics.snapshot(SESSION, home=self.home))
                with mock.patch.object(metrics.time, "monotonic_ns", side_effect=[13 * second, 15 * second]):
                    self.start()
                    self.stop()
                self.assertEqual({"state": "complete", "durationMs": 2000}, metrics.snapshot(SESSION, home=self.home))
                next((self.home / ".cache").rglob("*.json")).unlink()

    def test_delayed_markerless_opening_preserves_completed_turn(self):
        second = 1_000_000_000
        with mock.patch.object(metrics.time, "monotonic_ns", side_effect=[10 * second, 12 * second]):
            self.start()
            self.stop()
        self.boot_marker.return_value = None
        with mock.patch.object(metrics.time, "monotonic_ns", return_value=11 * second):
            self.start()
        self.assertEqual({"state": "complete", "durationMs": 2000}, metrics.snapshot(SESSION, home=self.home))
        self.boot_marker.return_value = "a" * 64
        with mock.patch.object(metrics.time, "monotonic_ns", side_effect=[13 * second, 16 * second]):
            self.start()
            self.stop()
        self.assertEqual({"state": "complete", "durationMs": 3000}, metrics.snapshot(SESSION, home=self.home))

    def test_markerless_opening_does_not_let_a_delayed_stop_retire_it(self):
        second = 1_000_000_000
        with mock.patch.object(metrics.time, "monotonic_ns", return_value=10 * second):
            self.start()
        self.boot_marker.return_value = None
        with mock.patch.object(metrics.time, "monotonic_ns", return_value=13 * second):
            self.start()
        self.boot_marker.return_value = "a" * 64
        with mock.patch.object(metrics.time, "monotonic_ns", side_effect=[12 * second, 14 * second]):
            self.stop()
            self.stop()
        with mock.patch.object(metrics.time, "monotonic_ns", side_effect=[13_500_000_000, 14 * second]):
            self.start()
            self.assertEqual({"state": "unavailable"}, metrics.snapshot(SESSION, home=self.home))
        with mock.patch.object(metrics.time, "monotonic_ns", side_effect=[15 * second, 17 * second]):
            self.start()
            self.stop()
        self.assertEqual({"state": "complete", "durationMs": 2000}, metrics.snapshot(SESSION, home=self.home))

    def test_transient_missing_marker_does_not_erase_active_timing(self):
        second = 1_000_000_000
        with mock.patch.object(metrics.time, "monotonic_ns", side_effect=[10 * second, 11 * second, 12 * second]):
            self.start()
            self.boot_marker.return_value = None
            with mock.patch.object(metrics.usage, "invocation_usage") as observe:
                metrics.record(self.event("PostInvocation", invocationNum=0), home=self.home, observe_usage=True)
                observe.assert_not_called()
            self.boot_marker.return_value = "a" * 64
            self.stop()
        self.assertEqual({"state": "complete", "durationMs": 2000}, metrics.snapshot(SESSION, home=self.home))

    def test_idle_stop_retires_legacy_ambiguous_state_without_inheriting_metrics(self):
        self.start()
        path = next((self.home / ".cache").rglob("*.json"))
        legacy = {"state": "ambiguous", "lastCompleted": {"state": "complete", "durationMs": 123}}
        path.write_text(json.dumps(legacy))
        self.stop(fullyIdle=False)
        self.assertEqual(legacy, json.loads(path.read_text()))
        self.assertEqual({"state": "unavailable"}, metrics.snapshot(SESSION, home=self.home))
        self.stop()
        self.assertEqual({"state": "unavailable"}, metrics.snapshot(SESSION, home=self.home))
        self.start()
        self.stop()
        self.assertEqual("complete", metrics.snapshot(SESSION, home=self.home)["state"])

    def test_symlinked_state_root_is_not_followed(self):
        outside = self.home / "outside"
        outside.mkdir()
        (self.home / ".cache").symlink_to(outside, target_is_directory=True)
        self.start()
        self.assertEqual([], list(outside.iterdir()))
        with self.assertRaises(OSError):
            metrics.snapshot(SESSION, home=self.home)

    @unittest.skipUnless(hasattr(os, "mkfifo"), "requires POSIX FIFO")
    def test_nonregular_state_file_is_not_opened_as_a_blocking_stream(self):
        self.start()
        path = next((self.home / ".cache").rglob("*.json"))
        path.unlink()
        os.mkfifo(path, 0o600)
        with self.assertRaises(OSError):
            metrics.snapshot(SESSION, home=self.home)

    def test_host_identity_is_required_and_subagent_binding_is_rejected(self):
        self.assertEqual({"state": "unbound"}, server.session_status({}))
        self.assertEqual({"state": "unbound"}, server.session_status({
            "antigravity.google/conversation_id": SESSION,
            "antigravity.google/root_conversation_id": OTHER,
        }))
        with mock.patch.object(metrics, "snapshot", return_value={"state": "complete", "durationMs": 123}) as read:
            result = server.session_status({"antigravity.google/conversation_id": SESSION,
                                            "antigravity.google/root_conversation_id": SESSION})
        self.assertEqual({"state": "complete", "durationMs": 123}, result)
        read.assert_called_once_with(SESSION)

    def test_refresh_tokens_are_bounded_expiring_and_session_scoped(self):
        server.refresh_tokens.clear()
        self.addCleanup(server.refresh_tokens.clear)
        meta = {"antigravity.google/conversation_id": SESSION,
                "antigravity.google/root_conversation_id": SESSION}
        other_meta = {"antigravity.google/conversation_id": OTHER,
                      "antigravity.google/root_conversation_id": OTHER}
        with mock.patch.object(server.time, "monotonic", return_value=100), \
             mock.patch.object(metrics, "snapshot", side_effect=lambda session: {"session": session}):
            first = server.dispatch("tools/call", {"name": "session_performance", "arguments": {}, "_meta": meta})
            second = server.dispatch("tools/call", {"name": "session_performance", "arguments": {}, "_meta": other_meta})
            token = first["_meta"]["azhou/refresh_token"]
            other_token = second["_meta"]["azhou/refresh_token"]
            self.assertNotEqual(token, other_token)
            self.assertNotIn(SESSION, token)
            self.assertEqual({"session": SESSION}, server.refresh_status(token))
            self.assertEqual({"session": OTHER}, server.refresh_status(other_token))
            self.assertEqual({"state": "unbound"}, server.refresh_status("invalid"))
            unbound = server.dispatch("tools/call", {"name": "session_performance", "arguments": {}, "_meta": {}})
            self.assertNotIn("_meta", unbound)
        with mock.patch.object(server.time, "monotonic", return_value=100 + server.TOKEN_TTL):
            self.assertEqual({"state": "expired"}, server.refresh_status(token))
        with mock.patch.object(server, "MAX_TOKENS", 2), mock.patch.object(server.time, "monotonic", return_value=200):
            oldest = server.issue_refresh_token(SESSION)
            server.issue_refresh_token(SESSION)
            server.issue_refresh_token(OTHER)
            self.assertEqual({"state": "expired"}, server.refresh_status(oldest))
        tools = server.dispatch("tools/list", {})["tools"]
        refresh = next(item for item in tools if item["name"] == "refresh_session")
        self.assertEqual(["app"], refresh["_meta"]["ui"]["visibility"])

    def test_expired_refresh_credential_is_distinguished_from_an_unbound_panel(self):
        server.refresh_tokens.clear()
        self.addCleanup(server.refresh_tokens.clear)
        launch = {"name": server.TOOL, "arguments": {}, "_meta": {
            "antigravity.google/conversation_id": SESSION,
            "antigravity.google/root_conversation_id": SESSION,
        }}
        def refresh(token):
            return {"name": "refresh_session", "arguments": {"token": token}}
        with mock.patch.object(metrics, "_state_home", return_value=self.home):
            self.start()
            self.stop()
            token = server.dispatch("tools/call", launch)["_meta"]["azhou/refresh_token"]
            self.assertEqual("complete", server.dispatch("tools/call", refresh(token))["structuredContent"]["state"])
            with mock.patch.object(server.time, "monotonic",
                                   return_value=server.time.monotonic() + server.TOKEN_TTL + 1):
                expired = server.dispatch("tools/call", refresh(token))
            self.assertEqual({"state": "expired"}, expired["structuredContent"])
            self.assertEqual([{"type": "text", "text": '{"state": "expired"}'}], expired["content"])
            self.assertIs(expired["isError"], True)
            self.assertNotIn(token, server.refresh_tokens)
            self.assertEqual({"state": "expired"}, server.dispatch("tools/call", refresh(token))["structuredContent"])
            rebound = server.dispatch("tools/call", launch)["_meta"]["azhou/refresh_token"]
            self.assertEqual("complete", server.dispatch("tools/call", refresh(rebound))["structuredContent"]["state"])
            server.refresh_tokens.clear()
            self.assertEqual({"state": "expired"}, server.dispatch("tools/call", refresh(rebound))["structuredContent"])
            for call in (refresh("malformed"), {"name": server.TOOL, "arguments": {}, "_meta": {}}):
                unbound = server.dispatch("tools/call", call)
                self.assertEqual({"state": "unbound"}, unbound["structuredContent"])
                self.assertNotIn("isError", unbound)
            again = server.dispatch("tools/call", launch)
            self.assertEqual("complete", again["structuredContent"]["state"])
            self.assertNotIn(rebound, (token, again["_meta"]["azhou/refresh_token"]))

    def test_locked_state_reports_a_retryable_tool_failure(self):
        self.start()
        self.stop()
        server.refresh_tokens.clear()
        self.addCleanup(server.refresh_tokens.clear)
        meta = {"antigravity.google/conversation_id": SESSION,
                "antigravity.google/root_conversation_id": SESSION}
        initial = {"name": "session_performance", "_meta": meta}
        with mock.patch.object(metrics, "_state_home", return_value=self.home):
            directory, descriptor = metrics._file(self.home, SESSION, write=True)
            try:
                pending = server.dispatch("tools/call", initial)
                self.assertIs(pending["isError"], True)
                refresh = {"name": "refresh_session",
                           "arguments": {"token": pending["_meta"]["azhou/refresh_token"]}}
                self.assertIs(server.dispatch("tools/call", refresh)["isError"], True)
            finally:
                os.close(descriptor)
                os.close(directory)
            recovered = server.dispatch("tools/call", refresh)
            self.assertEqual("complete", recovered["structuredContent"]["state"])
            self.assertNotIn("isError", recovered)

    def test_stop_waits_for_a_concurrent_panel_read(self):
        self.start()
        directory, descriptor = metrics._file(self.home, SESSION, write=False)
        contended = Event()
        flock = metrics.fcntl.flock

        def observe_lock(fd, operation):
            try:
                flock(fd, operation)
            except BlockingIOError:
                contended.set()
                raise

        with ThreadPoolExecutor(max_workers=1) as writer, mock.patch.object(metrics.fcntl, "flock", observe_lock):
            stopped = writer.submit(self.stop)
            try:
                self.assertTrue(contended.wait(1), "Stop did not reach the lock held by the panel")
            finally:
                os.close(descriptor)
                os.close(directory)
            stopped.result(timeout=2)
        self.assertEqual("complete", metrics.snapshot(SESSION, home=self.home)["state"])

    def test_open_and_refresh_accept_legacy_empty_state_but_reject_corruption(self):
        directory, descriptor = metrics._file(self.home, SESSION, write=True, create=True)
        os.close(descriptor)
        os.close(directory)
        state = next((self.home / ".cache").rglob("*.json"))
        launch = {"name": server.TOOL, "arguments": {}, "_meta": {
            "antigravity.google/conversation_id": SESSION,
            "antigravity.google/root_conversation_id": SESSION,
        }}
        with mock.patch.object(metrics, "_state_home", return_value=self.home):
            empty = server.dispatch("tools/call", launch)
            self.assertNotIn("isError", empty)
            self.assertEqual({"state": "unavailable"}, empty["structuredContent"])
            token = empty["_meta"]["azhou/refresh_token"]
            self.addCleanup(server.refresh_tokens.pop, token, None)
            refresh = {"name": "refresh_session", "arguments": {"token": token}}
            refreshed = server.dispatch("tools/call", refresh)
            self.assertNotIn("isError", refreshed)
            self.assertEqual({"state": "unavailable"}, refreshed["structuredContent"])
            self.start()
            self.stop()
            initial = server.dispatch("tools/call", refresh)["structuredContent"]
            self.assertEqual("complete", initial["state"])
            intact = state.read_bytes()
            for malformed in (b" \n", b'{"state":', b"[]", b'{"state":"complete"}'):
                with self.subTest(malformed=malformed):
                    state.write_bytes(malformed)
                    for call in (launch, refresh):
                        failed = server.dispatch("tools/call", call)
                        self.assertTrue(failed["isError"])
                        self.assertEqual({"state": "read-error"}, failed["structuredContent"])
            state.write_bytes(intact)
            self.assertEqual(initial, server.dispatch("tools/call", refresh)["structuredContent"])

    def test_unsafe_state_fails_initial_read_and_refresh_until_repaired(self):
        self.start()
        self.stop()
        state = next((self.home / ".cache").rglob("*.json"))
        launch = {"name": server.TOOL, "arguments": {}, "_meta": {
            "antigravity.google/conversation_id": SESSION,
            "antigravity.google/root_conversation_id": SESSION,
        }}
        missing_root = self.home / "missing"
        with mock.patch.dict(os.environ, AZHOU_WORKBENCH_HOME=str(self.home)):
            initial = server.dispatch("tools/call", launch)
            expected = initial["structuredContent"]
            self.assertEqual("complete", expected["state"])
            refresh = {"name": "refresh_session", "arguments": {"token": initial["_meta"]["azhou/refresh_token"]}}

            for path, mode in ((state.parent, 0o750), (state, 0o640), (self.home, 0o770)):
                with self.subTest(path=path.name):
                    original = path.stat().st_mode & 0o777
                    path.chmod(mode)
                    try:
                        for call in (launch, refresh):
                            result = server.dispatch("tools/call", call)
                            self.assertIs(result["isError"], True)
                            self.assertEqual({"state": "read-error"}, result["structuredContent"])
                    finally:
                        path.chmod(original)
                    self.assertEqual(expected, server.dispatch("tools/call", refresh)["structuredContent"])

            with mock.patch.dict(os.environ, AZHOU_WORKBENCH_HOME=str(missing_root)):
                self.assertIs(server.dispatch("tools/call", refresh)["isError"], True)

            state.unlink()
            absent = server.dispatch("tools/call", refresh)
            self.assertNotIn("isError", absent)
            self.assertEqual({"state": "unavailable"}, absent["structuredContent"])

    def test_events_captured_before_a_new_turn_cannot_change_it(self):
        events = (
            self.event("PreInvocation", invocationNum=0),
            self.event("PreInvocation", invocationNum=1),
            self.event("PostInvocation", invocationNum=0),
            self.event("Stop", fullyIdle=True, continuationActive=False, terminationReason="NO_TOOL_CALL"),
        )
        open_state = metrics._file
        counts = {"input_tokens": 10, "output_tokens": 5, "cache_read_tokens": 0}
        for event in events:
            with self.subTest(event=event["hookEventName"], invocation=event.get("invocationNum")):
                self.start()

                def after_wait(home, session, *, write, create=False):
                    with mock.patch.object(metrics, "_file", open_state):
                        self.stop()
                        self.start()
                    return open_state(home, session, write=write, create=create)

                with mock.patch.object(metrics, "_file", side_effect=after_wait), \
                     mock.patch.object(metrics.usage, "invocation_usage") as usage_read:
                    metrics.record(event, home=self.home, observe_usage=event["hookEventName"] == "PostInvocation")
                    usage_read.assert_not_called()
                self.assertEqual("running", metrics.snapshot(SESSION, home=self.home)["state"])
                with mock.patch.object(metrics.usage, "invocation_usage", return_value=counts):
                    metrics.record(self.event("PostInvocation", invocationNum=0), home=self.home, observe_usage=True)
                self.stop()
                self.assertEqual(5, metrics.snapshot(SESSION, home=self.home)["outputTokens"])

    def test_delayed_opening_does_not_replace_terminal_timing(self):
        open_state = metrics._file
        second = 1_000_000_000
        for expected, reason, ended in (
            ({"state": "complete", "durationMs": 1000}, "NO_TOOL_CALL", 12 * second),
            ({"state": "interrupted"}, "USER_CANCELLED", 12 * second),
            ({"state": "unavailable"}, "NO_TOOL_CALL", 12 * second + metrics.MAX_DURATION_NS),
        ):
            with self.subTest(state=expected["state"]):
                def after_wait(home, session, *, write, create=False):
                    with mock.patch.object(metrics, "_file", open_state):
                        self.start()
                        self.stop(terminationReason=reason)
                    return open_state(home, session, write=write, create=create)

                with mock.patch.object(metrics.time, "monotonic_ns", side_effect=[
                    10 * second, 11 * second, ended, ended + second, ended + 3 * second,
                ]):
                    with mock.patch.object(metrics, "_file", side_effect=after_wait):
                        self.start()
                    self.assertEqual(expected, metrics.snapshot(SESSION, home=self.home))
                    self.start()
                    self.stop()
                self.assertEqual({"state": "complete", "durationMs": 2000}, metrics.snapshot(SESSION, home=self.home))
                next((self.home / ".cache").rglob("*.json")).unlink()

    def test_transcript_read_does_not_lock_panel_or_write_into_next_turn(self):
        self.start()
        log = self.home / ".gemini" / "antigravity" / "brain" / SESSION / ".system_generated" / "logs" / "transcript.jsonl"
        log.parent.mkdir(parents=True)
        log.write_text(json.dumps({"step_index": 0, "type": "PLANNER_RESPONSE", "source": "MODEL", "status": "DONE",
                                   "input_tokens": 10, "output_tokens": 5, "cache_read_tokens": 0}) + "\n")
        post = self.event("PostInvocation", invocationNum=0, initialNumSteps=0, transcriptPath=str(log))
        observe = metrics.usage.invocation_usage

        def finish_during_read(payload, session):
            self.assertEqual("running", metrics.snapshot(SESSION, home=self.home)["state"])
            counts = observe(payload, session, home=self.home)
            self.assertEqual(5, counts["output_tokens"])
            self.stop()
            finished = metrics.snapshot(SESSION, home=self.home)
            self.assertEqual("complete", finished["state"])
            self.start()
            self.assertEqual({"state": "running", "lastCompleted": finished},
                             metrics.snapshot(SESSION, home=self.home))
            return counts

        with mock.patch.object(metrics.usage, "invocation_usage", side_effect=finish_during_read) as read:
            metrics.record(post, home=self.home, observe_usage=True)
            read.assert_called_once_with(post, SESSION)
        self.assertEqual("running", metrics.snapshot(SESSION, home=self.home)["state"])
        self.stop()
        self.assertEqual({"state", "durationMs"}, set(metrics.snapshot(SESSION, home=self.home)))

    def test_hook_and_mcp_use_only_bounded_numeric_state(self):
        env = dict(os.environ, HOME=str(self.home), AZHOU_WORKBENCH_HOME=str(self.home), PYTHONDONTWRITEBYTECODE="1")
        log = self.home / ".gemini" / "antigravity" / "brain" / SESSION / ".system_generated" / "logs" / "transcript.jsonl"
        log.parent.mkdir(parents=True)
        log.write_text(json.dumps({"step_index": 0, "type": "PLANNER_RESPONSE", "source": "MODEL", "status": "DONE",
                                   "input_tokens": 10, "output_tokens": 5, "cache_read_tokens": 2,
                                   "content": "private synthetic prompt"}) + "\n")
        fields = {"transcriptPath": str(log), "initialNumSteps": 0, "invocationNum": 0,
                  "lastUserInput": "private synthetic prompt"}
        event = self.event("PreInvocation", **fields)
        post = self.event("PostInvocation", **fields)
        stopped = self.event("Stop", fullyIdle=True, continuationActive=False, terminationReason="NO_TOOL_CALL", **fields)
        launcher = """
import os, runpy, sys

def observe(event, args):
    if event == "open" and isinstance(args[0], (str, bytes)) and os.path.basename(os.fsdecode(args[0])) == "transcript.jsonl":
        print("opened fixture transcript", file=sys.stderr)

sys.addaudithook(observe)
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
"""

        def invoke(hook, payload):
            _, *command = shlex.split(hook[payload["hookEventName"]][0]["command"])
            return subprocess.run([sys.executable, "-c", launcher, *command], cwd=PLUGIN, input=json.dumps(payload),
                                  text=True, encoding="utf-8", capture_output=True, env=env, check=True)

        def run_defaults(payload):
            runs = [invoke(hook, payload) for hook in HOOKS.values()
                    if hook["enabled"] and payload["hookEventName"] in hook]
            for run in runs:
                self.assertNotIn("opened fixture transcript", run.stderr)
                self.assertNotIn("private synthetic prompt", run.stdout + run.stderr)
            return [json.loads(run.stdout) for run in runs]

        self.assertEqual([{}], run_defaults(event))
        self.assertEqual([], run_defaults(post))
        request = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {
            "name": "session_performance", "arguments": {}, "_meta": {
                "antigravity.google/conversation_id": SESSION,
                "antigravity.google/root_conversation_id": SESSION}}}
        result = subprocess.run([sys.executable, str(PLUGIN / "server.py")], input=json.dumps(request) + "\n",
                                text=True, encoding="utf-8", capture_output=True, env=env, check=True)
        self.assertEqual({"state": "running"}, json.loads(result.stdout)["result"]["structuredContent"])
        self.assertEqual([{"decision": "allow"}], run_defaults(stopped))
        result = subprocess.run([sys.executable, str(PLUGIN / "server.py")], input=json.dumps(request) + "\n",
                                text=True, encoding="utf-8", capture_output=True, env=env, check=True)
        self.assertEqual({"state", "durationMs"}, set(json.loads(result.stdout)["result"]["structuredContent"]))
        run_defaults(event)
        usage_run = invoke(HOOKS["azhou-workbench-token-usage"], post)
        self.assertEqual(1, usage_run.stderr.count("opened fixture transcript"))
        self.assertNotIn("private synthetic prompt", usage_run.stdout + usage_run.stderr)
        run_defaults(stopped)
        result = subprocess.run([sys.executable, str(PLUGIN / "server.py")], input=json.dumps(request) + "\n",
                                text=True, encoding="utf-8", capture_output=True, env=env, check=True)
        sample = json.loads(result.stdout)["result"]["structuredContent"]
        self.assertEqual((10, 5, 2), (sample["inputTokens"], sample["outputTokens"], sample["cacheReadTokens"]))
        self.assertNotIn("private synthetic prompt", result.stdout)
        for path in (self.home / ".cache").rglob("*.json"):
            self.assertNotIn("private synthetic prompt", path.read_text())

    def test_corrupted_state_recovers_on_new_pre_invocation_zero(self):
        self.start()
        self.stop()
        state = next((self.home / ".cache").rglob("*.json"))
        state.write_bytes(b'{"state":"com')
        with self.assertRaises(OSError):
            metrics.snapshot(SESSION, home=self.home)
        self.stop()
        self.assertEqual(b'{"state":"com', state.read_bytes())
        self.start()
        self.assertEqual("running", metrics.snapshot(SESSION, home=self.home)["state"])
        self.stop()
        self.assertEqual("complete", metrics.snapshot(SESSION, home=self.home)["state"])

    def test_atomic_write_preserves_prior_state_when_write_fails(self):
        self.start()
        self.stop()
        state = next((self.home / ".cache").rglob("*.json"))
        intact = state.read_bytes()
        real_write = metrics.os.write

        def fail_mid_write(fd, data):
            real_write(fd, data[:4])
            raise OSError("disk full")

        with mock.patch.object(metrics.os, "write", side_effect=fail_mid_write):
            self.start()
        self.assertEqual(intact, state.read_bytes())
        leftovers = [p for p in state.parent.iterdir() if p.name.endswith(".tmp")]
        self.assertEqual([], leftovers)


if __name__ == "__main__":
    unittest.main()
