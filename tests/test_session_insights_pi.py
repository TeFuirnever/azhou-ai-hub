"""Synthetic Pi v3 adapter regressions: no user sessions or provider calls."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "skills/super-session-insights/scripts/session_insights.py"
if os.name == "nt":
    CWD = r"C:\synthetic\private\project-alpha"
    OTHER_CWD = r"C:\synthetic\private-project\alpha"
    MISSING_CWD = r"C:\another"
    PROJECT_DIR = "--C--synthetic-private-project-alpha--"
else:
    CWD = "/synthetic/private/project-alpha"
    OTHER_CWD = "/synthetic/private-project/alpha"
    MISSING_CWD = "/another"
    PROJECT_DIR = "--synthetic-private-project-alpha--"
STAMP = "2026-12-22T00:10:00Z"
SECRET = "sk-synthetic-do-not-copy-1234567"


def header(**updates):
    return {"type": "session", "version": 3, "id": "private-session",
            "timestamp": STAMP, "cwd": CWD, **updates}


def entry(identifier, parent, kind, **fields):
    return {"type": kind, "id": identifier, "parentId": parent,
            "timestamp": STAMP, **fields}


def user(identifier, parent):
    return entry(identifier, parent, "message", message={
        "role": "user", "content": [{"type": "text", "text": SECRET}],
    })


def assistant(identifier, parent, stop="stop", content=None):
    return entry(identifier, parent, "message", message={
        "role": "assistant", "stopReason": stop, "content": content or [],
    })


class PiSessionInsightsTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.workspace = Path(temporary.name).resolve()
        self.store = self.workspace / "agent"
        self.project = self.store / "sessions" / PROJECT_DIR
        self.project.mkdir(parents=True)

    def write(self, *records, name="private-file.jsonl"):
        path = self.project / name
        path.write_text("".join(json.dumps(record) + "\n" for record in records),
                        encoding="utf-8")
        return path

    def invoke(self, action, *extra, explicit=True):
        root = ["--store-root", str(self.store)] if explicit else []
        result = subprocess.run(
            [sys.executable, "-B", str(SCRIPT), action, "--harness", "pi", *root, *extra],
            cwd=self.workspace, text=True, encoding="utf-8", capture_output=True, timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        for forbidden in (SECRET, CWD, json.dumps(CWD)[1:-1], "private-session", "private-file", str(self.workspace)):
            self.assertNotIn(forbidden, result.stdout + result.stderr)
        return json.loads(result.stdout)

    def test_project_lookup_matches_pi_windows_drive_and_unc_encoding(self):
        reader_spec = importlib.util.spec_from_file_location(
            "session_fixture_reader", SCRIPT.parent / "pi_sessions" / "__init__.py",
        )
        reader = importlib.util.module_from_spec(reader_spec)
        reader_spec.loader.exec_module(reader)
        cases = (
            (r"D:\synthetic\project", "--D--synthetic-project--"),
            (r"\\test-server\fixture-share\project", "---test-server-fixture-share-project--"),
        )
        for cwd, dirname in cases:
            with self.subTest(cwd=cwd):
                folder = self.project.parent / dirname
                folder.mkdir()
                record = folder / "windows-fixture.jsonl"
                record.write_text(json.dumps(header(cwd=cwd)) + "\n", encoding="utf-8")
                self.assertEqual(reader.pi_session_files(self.store, cwd), [record])

    def test_linear_explicit_store_flows_through_shared_pipeline(self):
        session = self.write(
            header(), user("1", None),
            assistant("2", "1", "toolUse", [{"type": "toolCall", "name": "read", "arguments": {"secret": SECRET}}]),
            entry("3", "2", "message", message={"role": "toolResult", "content": SECRET}),
            entry("4", "3", "custom_message", content=SECRET),
            assistant("5", "4", "stop"), user("6", "5"), assistant("7", "6", "aborted"),
            assistant("8", "7", "aborted"), user("9", "8"), assistant("10", "9", "error"),
            entry("11", "10", "usage", usage={"input": 999999, "private": SECRET}),
            assistant("12", "11", "stop", [{"type": "toolCall", "name": SECRET}]),
        )
        before = session.read_bytes()
        self.assertEqual(self.invoke("detect")["harnesses"]["pi"]["session_files"], 1)
        self.assertEqual(len(self.invoke("discover")["sessions"]), 1)
        metadata = self.invoke("metadata")["sessions"][0]
        self.assertIsNone(metadata["first_prompt"])
        self.assertTrue(metadata["project"].startswith("project-"))
        result = self.invoke("aggregate", "--project", CWD)["harnesses"]["pi"]
        self.assertEqual(result["status"], "ok")
        self.assertEqual((result["session_count"], result["turns"], result["user_messages"],
                          result["assistant_messages"], result["interruptions"], result["error_count"]),
                         (1, 3, 3, 6, 1, 1))
        self.assertEqual(result["tool_calls"], {"read": 1, "other": 1})
        self.assertEqual(result["active_days"], 1)
        self.assertEqual(result["hour_histogram_utc"][0], 9)
        self.assertIsNone(result["repeated_first_prompt_count"])
        self.assertIsNone(result["skipped_subagent_sessions"])
        self.assertNotIn("999999", json.dumps(result))
        self.assertEqual(self.invoke("aggregate", "--project", MISSING_CWD)["harnesses"]["pi"]["session_count"], 0)
        self.assertEqual(session.read_bytes(), before)
        self.assertFalse((self.workspace / ".azhou").exists())

    def test_jsonl_uses_lf_not_unicode_line_boundaries(self):
        content = SECRET + "\u2028continued\u2029paragraph\x85next"
        records = [
            header(),
            entry("1", None, "message", message={"role": "user", "content": content}),
            assistant("2", "1", content=[{"type": "text", "text": content}]),
            entry("3", "2", "message", message={"role": "toolResult", "content": content}),
        ]
        fixture = self.project / "unicode-fixture.jsonl"
        for ending in ("\n", "\r\n"):
            with self.subTest(ending=repr(ending)):
                original = (ending.join(json.dumps(record, ensure_ascii=False) for record in records)
                            + ending).encode("utf-8")
                fixture.write_bytes(original)
                result = self.invoke("aggregate", "--project", CWD)["harnesses"]["pi"]
                self.assertEqual(result["status"], "ok")
                self.assertEqual((result["turns"], result["assistant_messages"]), (1, 1))
                self.assertEqual(fixture.read_bytes(), original)

    def test_unknown_version_corruption_or_branch_holds_all_stats(self):
        cases = [
            (header(version=4), user("1", None)),
            (header(timestamp="2026-12-22"), user("1", None)),
            (header(), user("1", None), assistant("1", "1")),
            (header(), user("1", None), assistant("2", "1", "pending")),
            (header(), user("1", None), entry("2", "1", [], message={"role": "user"})),
            (header(parentSession="/unknown/fork.jsonl"), user("1", None)),
            (header(), user("1", None), assistant("2", "1"), assistant("3", "1")),
            (header(), user("1", None), entry("2", "1", "not-yet-recognized")),
            (header(), user("1", None), assistant("2", "1", "future-stop")),
        ]
        self.write(header(id="another-session"), user("1", None), name="separate-valid.jsonl")
        for records in cases:
            with self.subTest(records=records):
                self.write(*records)
                result = self.invoke("aggregate")["harnesses"]["pi"]
                self.assertEqual(result["status"], "unsupported")
                self.assertNotIn("session_count", result)
                self.assertEqual(self.invoke("metadata")["status"], "unsupported")

    def test_malformed_file_and_duplicate_session_identity_hold(self):
        self.write(header(), user("1", None))
        duplicate = self.write(header(), user("1", None), name="duplicate.jsonl")
        self.assertIn("duplicate Pi session", self.invoke("aggregate")["harnesses"]["pi"]["hold"])
        duplicate.write_bytes(b"{unfinished JSONL")
        self.assertIn("malformed Pi JSONL", self.invoke("aggregate")["harnesses"]["pi"]["hold"])

    def test_project_scope_never_parses_a_different_project(self):
        self.write(header(), user("1", None))
        other = self.project.parent / "--outside-project--"
        other.mkdir()
        (other / "unknown.jsonl").write_text("{malformed", encoding="utf-8")
        aggregate = self.invoke("aggregate", "--project", CWD)
        self.assertEqual(aggregate["harnesses"]["pi"]["session_count"], 1)
        self.assertEqual(aggregate["harnesses"]["pi"]["files_scanned"], 1)
        self.assertEqual(self.invoke("aggregate")["harnesses"]["pi"]["status"], "unsupported")

    def test_encoded_path_collision_skips_other_project_after_header(self):
        self.write(header(), user("1", None))
        selected = ("--project", CWD)
        before = self.invoke("aggregate", *selected)["harnesses"]["pi"]
        shadow = self.write(header(cwd=OTHER_CWD), name="shadow.jsonl")
        with shadow.open("ab") as stream:
            stream.write(b"{bad JSONL in another project\n")
        self.assertEqual(self.invoke("aggregate", *selected)["harnesses"]["pi"], before)
        self.assertEqual(self.invoke("detect", *selected)["harnesses"]["pi"]["session_files"], 1)
        self.assertEqual(self.invoke("discover", *selected)["files_scanned"], 1)
        self.assertEqual(self.invoke("metadata", *selected)["files_scanned"], 1)
        self.assertEqual(self.invoke("aggregate")["harnesses"]["pi"]["status"], "unsupported")

        shadow.write_bytes(b'{"type":"session","version":3,"cwd":"ambiguous","cwd":"duplicate"}\n')
        self.assertEqual(self.invoke("detect", *selected)["harnesses"]["pi"]["status"], "unsupported")
        failed = self.invoke("aggregate", *selected)["harnesses"]["pi"]
        self.assertEqual(failed["status"], "unsupported")
        self.assertNotIn("session_count", failed)

    def test_explicit_store_and_no_excerpts(self):
        self.write(header(), user("1", None))
        self.assertEqual(self.invoke("aggregate", explicit=False)["harnesses"]["pi"]["status"], "unsupported")
        self.assertEqual(self.invoke("aggregate", "--include-excerpts")["harnesses"]["pi"]["status"], "unsupported")
        result = subprocess.run(
            [sys.executable, "-B", str(SCRIPT), "detect", "--store-root", str(self.store)],
            cwd=self.workspace, text=True, encoding="utf-8", capture_output=True, timeout=10, check=True,
        )
        self.assertNotIn("pi", json.loads(result.stdout)["harnesses"])

    def test_symlink_leaf_holds_without_following(self):
        outside = self.workspace / "outside.jsonl"
        outside.write_text(json.dumps(header()) + "\n", encoding="utf-8")
        symlink = self.project / "link.jsonl"
        try:
            symlink.symlink_to(outside)
        except (NotImplementedError, OSError):
            self.skipTest("symlink capability unavailable")
        self.assertEqual(self.invoke("aggregate")["harnesses"]["pi"]["status"], "unsupported")


if __name__ == "__main__":
    unittest.main()
