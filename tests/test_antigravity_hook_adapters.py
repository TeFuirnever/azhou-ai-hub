from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
PEDANT = ROOT / "skills/super-repo-pedant/scripts/antigravity_hook.py"
PSTACK = ROOT / "packages/pstack-agent-harness/hub-runtime/antigravity/session-start.mjs"
SESSION = "12345678-1234-1234-1234-123456789abc"


@unittest.skipUnless(os.name == "posix" and hasattr(os, "O_NOFOLLOW"), "requires safe POSIX descriptors")
class AntigravityCloseoutHookTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.workspace = Path(self.temp.name).resolve()
        self.state = self.workspace / ".azhou/super-repo-pedant/closeout-state.json"
        self.state.parent.mkdir(parents=True)
        self.state.write_text(json.dumps({"schema_version": "super-repo-pedant.closeout-state.v1",
            "repo_root": str(self.workspace), "session_id": SESSION, "status": "active", "progress": 1,
            "unrecorded_progress": False, "receipt_digest": None}))

    def event(self, **overrides):
        event = {"hookEventName": "PreInvocation", "invocationNum": 0, "conversationId": SESSION,
                 "cwd": str(self.workspace), "workspacePaths": [str(self.workspace)],
                 "lastUserInput": "synthetic private text"}
        event.update(overrides)
        return event

    def call(self, event):
        return subprocess.run([sys.executable, str(PEDANT), "event"], input=json.dumps(event),
                              text=True, encoding="utf-8", capture_output=True, check=True)

    def test_one_reminder_per_matching_conversation(self):
        first = self.call(self.event())
        second = self.call(self.event())
        self.assertIn("injectSteps", json.loads(first.stdout))
        self.assertEqual({}, json.loads(second.stdout))
        self.assertNotIn("synthetic private text", first.stdout + first.stderr)

    def test_mismatched_and_ambiguous_events_leave_no_marker(self):
        for event in (self.event(conversationId="22345678-1234-1234-1234-123456789abc"),
                      self.event(workspacePaths=[str(self.workspace), str(self.workspace)]),
                      self.event(invocationNum=False), self.event(hookEventName="Stop")):
            with self.subTest(event=event):
                self.assertEqual({}, json.loads(self.call(event).stdout))
        self.assertFalse((self.state.parent / "hooks").exists())

    def test_concurrent_matching_calls_produce_at_most_one_reminder(self):
        raw = json.dumps(self.event())
        procs = [subprocess.Popen([sys.executable, str(PEDANT), "event"], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8") for _ in range(2)]
        for process in procs:
            process.stdin.write(raw)
            process.stdin.close()
            process.stdin = None
        outputs = [json.loads(process.communicate(timeout=10)[0]) for process in procs]
        self.assertEqual(1, sum("injectSteps" in value for value in outputs))


@unittest.skipUnless(shutil.which("node"), "Node is unavailable")
class AntigravityPstackHookTest(unittest.TestCase):
    def test_start_is_fixed_nonblocking_and_requires_single_workspace(self):
        with tempfile.TemporaryDirectory() as directory:
            workspace = str(Path(directory).resolve())
            event = {"hookEventName": "SessionStart", "conversationId": SESSION, "cwd": workspace,
                     "workspacePaths": [workspace], "lastUserInput": "synthetic private text"}
            def run(payload):
                result = subprocess.run(["node", str(PSTACK)], input=json.dumps(payload), text=True, encoding="utf-8",
                                        capture_output=True, check=True)
                self.assertNotIn("synthetic private text", result.stdout + result.stderr)
                return json.loads(result.stdout)
            self.assertIn("injectSteps", run(event))
            self.assertEqual({}, run({**event, "workspacePaths": [workspace, workspace]}))
            self.assertEqual({}, run({**event, "hookEventName": "Stop"}))


if __name__ == "__main__":
    unittest.main()
