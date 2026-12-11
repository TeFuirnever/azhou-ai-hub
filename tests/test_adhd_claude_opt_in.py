import json
import os
from pathlib import Path
import shlex
import subprocess
import unittest


ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "docs/demos/claude-adhd-session-start.json"


class ClaudeAdhdOptInTest(unittest.TestCase):
    def test_example_runs_only_on_startup_and_emits_context_only(self):
        settings = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        self.assertEqual(set(settings), {"hooks"})
        self.assertEqual(set(settings["hooks"]), {"SessionStart"})
        group, = settings["hooks"]["SessionStart"]
        self.assertEqual(group["matcher"], "startup")
        hook, = group["hooks"]
        self.assertEqual(hook["type"], "command")
        command = shlex.split(hook["command"])
        self.assertEqual(command[:2], ["printf", "%s\\n"])
        self.assertEqual(len(command), 3)
        payload = json.loads(command[2])
        self.assertEqual(set(payload), {"hookSpecificOutput"})
        event = payload["hookSpecificOutput"]
        self.assertEqual(set(event), {"hookEventName", "additionalContext"})
        self.assertEqual(event["hookEventName"], "SessionStart")
        self.assertIn("super-i-have-adhd", event["additionalContext"])
        self.assertIn("stop adhd mode", event["additionalContext"])
        self.assertLess(len(event["additionalContext"]), 500)
        if os.name == "nt":
            return
        result = subprocess.run(
            command,
            input='{"hook_event_name":"SessionStart","source":"startup"}',
            text=True, encoding="utf-8", capture_output=True, timeout=3,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), payload)
