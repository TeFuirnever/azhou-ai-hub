import json
import os
from pathlib import Path
import subprocess
import sys
import unittest


PACKAGE = Path(__file__).resolve().parents[1] / "packages" / "azhou-agent-inspector"
SCRIPT = PACKAGE / "examples" / "claude-statusline.py"
FIXTURES = PACKAGE / "test" / "fixtures" / "claude"


class ClaudeStatusLineTest(unittest.TestCase):
    def assert_line(self, data, expected=b""):
        result = subprocess.run(
            [sys.executable, "-I", "-B", str(SCRIPT)], input=data,
            capture_output=True, timeout=5,
        )
        expected = expected.replace(b"\n", os.linesep.encode("ascii"))
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, expected, b""))

    def test_latest_request(self):
        self.assert_line((FIXTURES / "positive.json").read_bytes(), b"Cache hit rate (latest request): 66.7%\n")
        self.assert_line((FIXTURES / "zero.json").read_bytes(), b"Cache hit rate (latest request): 0%\n")

    def test_requires_all_three_observations(self):
        payload = json.loads((FIXTURES / "positive.json").read_bytes())
        usage = payload["context_window"]["current_usage"]
        for field in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"):
            original = usage.pop(field)
            self.assert_line(json.dumps(payload).encode())
            for invalid in (None, True, -1, 1.5, "10", 2**53):
                with self.subTest(field=field, value=invalid):
                    usage[field] = invalid
                    self.assert_line(json.dumps(payload).encode())
            usage[field] = original
        for field in usage:
            usage[field] = 0
        self.assert_line(json.dumps(payload).encode())
        usage.update(input_tokens=10000, cache_read_input_tokens=1)
        self.assert_line(json.dumps(payload).encode(), b"Cache hit rate (latest request): <0.1%\n")

    def test_silent_on_unavailable_or_invalid_input(self):
        for data in (b"", b"\xff", b"{", b"[]", b'{"prompt_cache":{"hit_ratio":1}}',
                     b'{"context_window":null}', b'{"context_window":{"current_usage":null}}',
                     b"[" * 2000 + b"]" * 2000):
            self.assert_line(data)
        data = (FIXTURES / "positive.json").read_bytes()
        self.assert_line(data.replace(b'"input_tokens": 30', b'"input_tokens": 30, "input_tokens": 10'))
        self.assert_line(data.replace(b'"output_tokens": 50', b'"output_tokens": NaN'))
        self.assert_line(data.ljust(65536), b"Cache hit rate (latest request): 66.7%\n")
        self.assert_line(data.ljust(65537))
