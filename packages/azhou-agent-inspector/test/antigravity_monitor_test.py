from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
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
    def test_timing_hook_is_enabled_for_new_installations(self):
        default_events = {event for hook in HOOKS.values() if hook["enabled"]
                          for event in hook if event != "enabled"}
        self.assertEqual({"PreInvocation", "Stop"}, default_events)
        usage = HOOKS["azhou-workbench-token-usage"]
        self.assertIs(usage["enabled"], False)
        self.assertEqual({"PostInvocation"}, set(usage) - {"enabled"})


@unittest.skipUnless(os.name == "posix" and metrics.fcntl is not None, "requires POSIX state locking")
class AntigravityTimingTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.home = Path(self.temporary.name).resolve()
        self.workspace = self.home / "project"
        self.workspace.mkdir()

    def event(self, name, session=SESSION, **fields):
        return {"hookEventName": name, "conversationId": session,
                "cwd": str(self.workspace), "workspacePaths": [str(self.workspace)], **fields}

    def start(self, session=SESSION):
        metrics.record(self.event("PreInvocation", session, invocationNum=0), home=self.home)

    def stop(self, session=SESSION, **fields):
        event = {"fullyIdle": True, "continuationActive": False, "terminationReason": "NO_TOOL_CALL"}
        event.update(fields)
        metrics.record(self.event("Stop", session, **event), home=self.home)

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
        self.assertEqual({"state", "durationMs", "workspace"}, set(state))
        self.assertRegex(state["workspace"], r"^[a-f0-9]{64}$")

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
        with mock.patch.object(metrics.usage, "invocation_usage", side_effect=lambda p, s: read_usage(p, s, home=self.home)):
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
        self.assertGreater(result["outputTokensPerSecond"], 0)
        state = next((self.home / ".cache").rglob("*.json")).read_text()
        self.assertNotIn("private synthetic text", state)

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

    def test_cancel_and_clock_discontinuity_do_not_report_completed_timing(self):
        self.start()
        self.stop(terminationReason="USER_CANCELED")
        self.assertEqual({"state": "interrupted"}, metrics.snapshot(SESSION, home=self.home))
        with mock.patch.object(metrics.time, "time_ns", side_effect=[10_000_000_000, 60_000_000_000]), \
             mock.patch.object(metrics.time, "monotonic_ns", side_effect=[20_000_000_000, 21_000_000_000]):
            self.start()
            self.stop()
        self.assertEqual({"state": "unavailable"}, metrics.snapshot(SESSION, home=self.home))

    def test_symlinked_state_root_is_not_followed(self):
        outside = self.home / "outside"
        outside.mkdir()
        (self.home / ".cache").symlink_to(outside, target_is_directory=True)
        self.start()
        self.assertEqual([], list(outside.iterdir()))
        self.assertEqual({"state": "unavailable"}, metrics.snapshot(SESSION, home=self.home))

    @unittest.skipUnless(hasattr(os, "mkfifo"), "requires POSIX FIFO")
    def test_nonregular_state_file_is_not_opened_as_a_blocking_stream(self):
        self.start()
        path = next((self.home / ".cache").rglob("*.json"))
        path.unlink()
        os.mkfifo(path, 0o600)
        self.assertEqual({"state": "unavailable"}, metrics.snapshot(SESSION, home=self.home))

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
            self.assertEqual({"state": "unbound"}, server.refresh_status(token))
        with mock.patch.object(server, "MAX_TOKENS", 2), mock.patch.object(server.time, "monotonic", return_value=200):
            oldest = server.issue_refresh_token(SESSION)
            server.issue_refresh_token(SESSION)
            server.issue_refresh_token(OTHER)
            self.assertEqual({"state": "unbound"}, server.refresh_status(oldest))
        tools = server.dispatch("tools/list", {})["tools"]
        refresh = next(item for item in tools if item["name"] == "refresh_session")
        self.assertEqual(["app"], refresh["_meta"]["ui"]["visibility"])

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

    def test_hook_and_mcp_use_only_bounded_numeric_state(self):
        env = dict(os.environ, HOME=str(self.home), PYTHONDONTWRITEBYTECODE="1")
        event = self.event("PreInvocation", invocationNum=0, lastUserInput="private synthetic prompt")

        def invoke(hook, payload):
            _, *command = shlex.split(hook[payload["hookEventName"]][0]["command"])
            return subprocess.run([sys.executable, *command], cwd=PLUGIN, input=json.dumps(payload),
                                  text=True, encoding="utf-8", capture_output=True, env=env, check=True)

        timing = HOOKS["azhou-workbench-timing"]
        run = invoke(timing, event)
        self.assertEqual({}, json.loads(run.stdout))
        self.assertNotIn("private synthetic prompt", run.stdout + run.stderr)
        request = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {
            "name": "session_performance", "arguments": {}, "_meta": {
                "antigravity.google/conversation_id": SESSION,
                "antigravity.google/root_conversation_id": SESSION}}}
        result = subprocess.run([sys.executable, str(PLUGIN / "server.py")], input=json.dumps(request) + "\n",
                                text=True, encoding="utf-8", capture_output=True, env=env, check=True)
        self.assertEqual({"state": "running"}, json.loads(result.stdout)["result"]["structuredContent"])
        stopped = self.event("Stop", fullyIdle=True, continuationActive=False, terminationReason="NO_TOOL_CALL")
        run = invoke(timing, stopped)
        self.assertEqual({"decision": "allow"}, json.loads(run.stdout))
        result = subprocess.run([sys.executable, str(PLUGIN / "server.py")], input=json.dumps(request) + "\n",
                                text=True, encoding="utf-8", capture_output=True, env=env, check=True)
        self.assertEqual({"state", "durationMs"}, set(json.loads(result.stdout)["result"]["structuredContent"]))
        log = self.home / ".gemini" / "antigravity" / "brain" / SESSION / ".system_generated" / "logs" / "transcript.jsonl"
        log.parent.mkdir(parents=True)
        log.write_text(json.dumps({"step_index": 0, "type": "PLANNER_RESPONSE", "source": "MODEL", "status": "DONE",
                                   "input_tokens": 10, "output_tokens": 5, "cache_read_tokens": 2,
                                   "content": "private synthetic prompt"}) + "\n")
        invoke(timing, event)
        invoke(HOOKS["azhou-workbench-token-usage"],
               self.event("PostInvocation", invocationNum=0, initialNumSteps=0, transcriptPath=str(log)))
        invoke(timing, stopped)
        result = subprocess.run([sys.executable, str(PLUGIN / "server.py")], input=json.dumps(request) + "\n",
                                text=True, encoding="utf-8", capture_output=True, env=env, check=True)
        sample = json.loads(result.stdout)["result"]["structuredContent"]
        self.assertEqual((10, 5, 2), (sample["inputTokens"], sample["outputTokens"], sample["cacheReadTokens"]))
        self.assertNotIn("private synthetic prompt", result.stdout)
        for path in (self.home / ".cache").rglob("*.json"):
            self.assertNotIn("private synthetic prompt", path.read_text())


if __name__ == "__main__":
    unittest.main()
