"""Regression tests for the public JSON-lines wayfinding entry point."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[2] / "skills/super-ink-scale/scripts/wayfinding.py"
DOMAIN = "docs/agents/domain.md"
TRIAGE = "docs/agents/triage.md"


class WayfindingTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.repo = Path(directory.name)
        self.git("init", "-q")
        (self.repo / "docs/agents").mkdir(parents=True)
        (self.repo / DOMAIN).write_text("Read CONTEXT.md.", encoding="utf-8")
        (self.repo / TRIAGE).write_text("Use ready-for-agent.", encoding="utf-8")
        (self.repo / "docs/agents/private.md").write_text("UNAPPROVED", encoding="utf-8")
        (self.repo / "docs/agents/.env").write_text("SECRET", encoding="utf-8")
        self.git("add", ".")
        self.commit()
        self.revision = self.git("rev-parse", "HEAD").strip()

    def git(self, *args, input=None):
        return subprocess.run(["git", "-C", str(self.repo), *args], input=input,
                              capture_output=True, check=True, text=True, encoding="utf-8").stdout

    def commit(self):
        self.git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                 "-c", "commit.gpgsign=false", "commit", "-qm", "Fixture")

    def run_gateway(self, requests, allow=(DOMAIN, TRIAGE), require=(DOMAIN,), repo=None):
        cmd = [sys.executable, str(SCRIPT), "--repo", str(repo or self.repo), "--revision", self.revision]
        for flag, paths in (("--allow", allow), ("--require", require)):
            for path in paths:
                cmd.extend([flag, path])
        line = lambda x: json.dumps(x) if not isinstance(x, str) else x
        result = subprocess.run(cmd, input="\n".join(map(line, requests)) + "\n",
                                capture_output=True, encoding="utf-8", text=True, timeout=10)
        return result, [json.loads(x) for x in result.stdout.splitlines()]

    def test_listing_returns_root_relative_directories_and_files(self):
        result, rows = self.run_gateway([
            {"action": "list", "prefix": "docs/"},
            {"action": "list", "prefix": "docs/agents/"},
            {"action": "finish", "sources": [DOMAIN]},
        ])
        self.assertEqual(["docs/agents/"], rows[0]["entries"])
        self.assertEqual([DOMAIN, TRIAGE], rows[1]["entries"])
        self.assertEqual("blocked", rows[2]["status"])
        self.assertEqual([DOMAIN], rows[2]["unopened"])
        self.assertNotEqual(0, result.returncode)

    def test_only_a_successful_read_in_this_session_can_satisfy_finish(self):
        result, rows = self.run_gateway([
            {"action": "read", "paths": ["docs/agents", "agents/domain.md", "docs/agents/private.md"]},
            {"action": "finish", "sources": [DOMAIN]},
            {"action": "read", "paths": [DOMAIN]},
            {"action": "finish", "sources": []},
            {"action": "finish", "sources": [DOMAIN, TRIAGE]},
            {"action": "finish", "sources": [DOMAIN]},
        ])
        self.assertNotIn("UNAPPROVED", result.stdout)
        self.assertEqual({}, rows[0]["files"])
        self.assertEqual([DOMAIN], rows[1]["unopened"])
        self.assertEqual([DOMAIN], rows[3]["uncited"])
        self.assertEqual([TRIAGE], rows[4]["unopened"])
        self.assertEqual({"status": "ready", "revision": self.revision, "sources": [DOMAIN]}, rows[5])
        self.assertEqual(0, result.returncode, result.stderr)
        fresh, rows = self.run_gateway([{"action": "finish", "sources": [DOMAIN]}])
        self.assertNotEqual(0, fresh.returncode)
        self.assertEqual([DOMAIN], rows[0]["unopened"])

    def test_explicit_root_document_can_be_listed_read_and_cited(self):
        entry = "CONTRIBUTING.md"
        (self.repo / entry).write_bytes(b"Start with verification.\n")
        self.git("add", entry)
        self.commit()
        self.revision = self.git("rev-parse", "HEAD").strip()
        result, rows = self.run_gateway([
            {"action": "list"},
            {"action": "read", "paths": [entry]},
            {"action": "finish", "sources": [entry]},
        ], allow=(entry, DOMAIN), require=(entry,))
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([entry, "docs/"], rows[0]["entries"])
        self.assertEqual({"blob": self.git("rev-parse", f"HEAD:{entry}").strip(),
                          "text": "Start with verification.\n"}, rows[1]["files"][entry])
        self.assertEqual({"status": "ready", "revision": self.revision, "sources": [entry]}, rows[2])

    def test_reads_pinned_commit_and_rejects_invalid_batch(self):
        (self.repo / DOMAIN).write_text("Uncommitted edit", encoding="utf-8")
        result, rows = self.run_gateway([
            {"action": "read", "paths": ["../domain.md", "docs/../docs/agents/domain.md", DOMAIN]},
            {"action": "finish", "sources": [DOMAIN]},
        ])
        self.assertEqual("error", rows[0]["status"])
        self.assertEqual([DOMAIN], rows[1]["unopened"])
        result, rows = self.run_gateway([
            "{garbled",
            {"action": "read", "paths": [DOMAIN]},
            {"action": "finish", "sources": [DOMAIN]},
        ])
        self.assertEqual("Read CONTEXT.md.", rows[1]["files"][DOMAIN]["text"])
        self.assertEqual(0, result.returncode)

    def test_nested_checkout_uses_repository_root_even_with_shadow_blob(self):
        shadow = self.repo / "docs" / DOMAIN
        shadow.parent.mkdir(parents=True)
        shadow.write_text("SHADOW", encoding="utf-8")
        self.git("add", ".")
        self.commit()
        self.revision = self.git("rev-parse", "HEAD").strip()
        result, rows = self.run_gateway([
            {"action": "list", "prefix": "docs/"},
            {"action": "read", "paths": [DOMAIN]},
            {"action": "finish", "sources": [DOMAIN]},
        ], allow=(DOMAIN,), repo=self.repo / "docs")
        self.assertEqual(["docs/agents/"], rows[0]["entries"])
        self.assertEqual("Read CONTEXT.md.", rows[1]["files"][DOMAIN]["text"])
        self.assertNotIn("SHADOW", result.stdout)
        self.assertEqual("ready", rows[2]["status"])
        self.assertEqual(0, result.returncode)

    def test_rejects_non_document_allowlist_symlink_and_large_file(self):
        bad = "docs/agents/.env"
        result, rows = self.run_gateway([], allow=(bad,), require=(bad,))
        self.assertNotEqual(0, result.returncode)
        self.assertEqual([], rows)
        oid = self.git("hash-object", "-w", "--stdin", input="../elsewhere").strip()
        self.git("update-index", "--add", "--cacheinfo", f"120000,{oid},docs/agents/link.md")
        (self.repo / DOMAIN).write_text("x" * (64 * 1024 + 1), encoding="utf-8")
        self.git("add", DOMAIN)
        self.commit()
        self.revision = self.git("rev-parse", "HEAD").strip()
        for name in (DOMAIN, "docs/agents/link.md"):
            with self.subTest(name=name):
                result, rows = self.run_gateway([], allow=(name,), require=(name,))
                self.assertNotEqual(0, result.returncode)
                self.assertEqual([], rows)
