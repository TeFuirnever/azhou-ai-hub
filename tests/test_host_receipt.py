"""Unit tests for scripts/host_receipt.py using synthetic fixtures only."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from scripts import host_receipt

ROOT = Path(__file__).resolve().parents[1]


class HostReceiptTests(unittest.TestCase):
    def test_cli_help_exits_zero_without_side_effects(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            result = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "host_receipt.py"), "--help"],
                cwd=directory,
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=15,
                check=False,
            )
            self.assertEqual(0, result.returncode, result.stderr)
            self.assertIn("usage", result.stdout.lower())
            self.assertEqual([], list(Path(directory).iterdir()))

    def test_retired_host_is_rejected_before_export_or_invocation(self) -> None:
        minimal = {
            "prepare": ["--skill", "super-eli5"],
            "discover": ["--project", ".", "--skill", "super-eli5"],
            "invoke": ["--project", ".", "--prompt", "unused"],
        }
        for host in ("claude", "claude-code"):
            with self.subTest(host=host), self.assertRaisesRegex(ValueError, "unsupported host"):
                host_receipt.resolve_host_command(host, "would-not-execute")
            for command, args in minimal.items():
                with self.subTest(host=host, command=command):
                    result = subprocess.run(
                        [sys.executable, str(ROOT / "scripts" / "host_receipt.py"),
                         command, "--host", host, *args],
                        cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                    )
                    self.assertEqual(2, result.returncode)
                    self.assertIn("invalid choice", result.stderr)

    def test_summarize_discovery_separates_user_duplicates(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            project = root / "project-codex"
            user_root = root / "user-home" / ".agents" / "skills"
            entries = [
                {
                    "name": "super-eli5",
                    "path": str(project / ".agents" / "skills" / "super-eli5" / "SKILL.md"),
                    "scope": "repo",
                    "enabled": True,
                },
                {
                    "name": "super-eli5",
                    "path": str(user_root / "super-eli5" / "SKILL.md"),
                    "scope": "user",
                    "enabled": True,
                },
            ]
            summary = host_receipt.summarize_discovery(
                "codex", entries, project, {"super-eli5", "super-ask-azhou"}
            )
            self.assertEqual(["super-eli5"], [item["name"] for item in summary["project_entries"]])
            self.assertEqual(["user"], [item["scope"] for item in summary["user_duplicates"]])
            self.assertEqual(["super-ask-azhou"], summary["missing_skills"])

    def test_evaluate_super_eli5_verdict_requires_all_anchors_and_zero_exit(self) -> None:
        valid_reply = "\n".join(
            [
                "🦊 阿舟 · Eli5 启动（mode=explain, scope=https）",
                "- schema: super-eli5.receipt.v2",
                "- status: pass",
                "- audience_assertion: pass",
            ]
        )
        passed = host_receipt.evaluate_super_eli5_verdict(valid_reply, 0, "")
        self.assertEqual("PASS", passed["verdict"])

        s1_stream_reply = "\n\n".join(
            [
                "> 🦊 **阿舟 · Eli5 启动**（mode=explain, scope=https）",
                "- schema: super-eli5.receipt.v2\n- status: pass\n- audience_assertion: pass",
            ]
        )
        s1_passed = host_receipt.evaluate_super_eli5_verdict(s1_stream_reply, 0, "")
        self.assertEqual("PASS", s1_passed["verdict"])

        held = host_receipt.evaluate_super_eli5_verdict(valid_reply, 1, "block exceeds 45 words")
        self.assertEqual("HOLD", held["verdict"])
        self.assertEqual(["block exceeds 45 words"], held["violations"])

        missing_startup = valid_reply.replace("🦊 阿舟 · Eli5 启动（mode=explain, scope=https）\n", "")
        failed = host_receipt.evaluate_super_eli5_verdict(missing_startup, 0, "")
        self.assertEqual("FAIL", failed["verdict"])
        self.assertIn("missing super-eli5 startup line", failed["reasons"])

        missing_schema = valid_reply.replace("super-eli5.receipt.v2", "eli5.receipt.v1")
        self.assertEqual("FAIL", host_receipt.evaluate_super_eli5_verdict(missing_schema, 0, "")["verdict"])

        no_independent_run = host_receipt.evaluate_super_eli5_verdict(valid_reply, None, "")
        self.assertEqual("FAIL", no_independent_run["verdict"])

    def test_check_redaction_text_catches_paths_and_secrets(self) -> None:
        self.assertEqual([], host_receipt.check_redaction_text("Tested in <project>/.agents/skills."))
        for sample in (
            "/Users/someone/dev/proj",
            "/private/tmp/probe-123/out",
            "/tmp/probe-123",
            "/var/folders/ab/cd/T/x",
            "C:\\Users\\alice\\proj",
            "ghp_" + "A" * 24,
        ):
            with self.subTest(sample=sample):
                self.assertTrue(host_receipt.check_redaction_text(sample))

    def test_sanitized_env_and_zcode_explicit_mode(self) -> None:
        cleaned = host_receipt.sanitized_env(
            {
                "CLAUDE_CODE_SESSION_ID": "abc",
                "CLAUDE_SESSION_ID": "def",
                "CLAUDE_PROJECT_DIR": "/x",
                "ZCODE_SESSION_ID": "ghi",
                "ZCODE_PROJECT_DIR": "/y",
                "ZCODE_APP_VERSION": "4.1.2",
                "PATH": "/usr/bin",
            }
        )
        for hidden in host_receipt.STRIP_ENV_VARS:
            self.assertNotIn(hidden, cleaned)
        self.assertEqual("4.1.2", cleaned["ZCODE_APP_VERSION"])

        cmd = host_receipt.build_host_command(
            "zcode", ["zcode"], Path("/example/proj"), "hello"
        )
        self.assertIn("--mode", cmd)
        self.assertEqual("plan", cmd[cmd.index("--mode") + 1])

        self.assertEqual([], host_receipt.check_git_clean_invariance("abc", "", "abc", ""))
        self.assertTrue(host_receipt.check_git_clean_invariance("abc", "", "def", ""))
        self.assertTrue(host_receipt.check_git_clean_invariance("abc", "", "abc", " M foo\n"))
        if os.name == "nt":
            self.assertIsNotNone(host_receipt.resolve_host_command)


if __name__ == "__main__":
    unittest.main()
