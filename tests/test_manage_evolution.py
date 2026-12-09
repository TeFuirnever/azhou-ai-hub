from __future__ import annotations

import argparse
from contextlib import ExitStack, contextmanager, nullcontext, redirect_stderr, redirect_stdout
import errno
import importlib.util
import io
import json
import os
from queue import Empty, Queue
import shutil
import subprocess
import sys
import tempfile
from threading import Thread
import unittest
from pathlib import Path
from typing import Iterator
from unittest import mock


ROOT = Path(__file__).parents[1]
SCRIPT = ROOT / "skills" / "super-repo-pedant" / "scripts" / "manage_evolution.py"
SPEC = importlib.util.spec_from_file_location("manage_evolution", SCRIPT)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


CONTENTION = "transaction lock contended"


def run_racer(args: list[str], *, bypass_lock: bool) -> int:
    if bypass_lock:
        with mock.patch.object(MODULE, "transaction_lock", return_value=nullcontext()):
            return MODULE.main(args)

    if os.name == "nt":
        import msvcrt as backend

        method = "locking"
        contention_errors = {errno.EACCES, errno.EAGAIN}
    else:
        import fcntl as backend

        method = "flock"
        contention_errors = {errno.EAGAIN, errno.EWOULDBLOCK}
    acquire = getattr(backend, method)
    reported = False

    def report_contention(*lock_args: int) -> None:
        nonlocal reported
        try:
            acquire(*lock_args)
        except OSError as exc:
            if exc.errno in contention_errors and not reported:
                print(CONTENTION, flush=True)
                reported = True
            raise

    with mock.patch.object(backend, method, report_contention):
        return MODULE.main(args)


class ManageEvolutionTest(unittest.TestCase):
    def run_cli(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )

    def run_cli_with_umask(self, umask: int, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
            preexec_fn=lambda: os.umask(umask),
        )

    def add_signal_args(
        self,
        project: Path,
        *,
        session: str,
        category: str = "stale_fact",
        severity: str = "medium",
        outcome: str = "failure",
        mechanism: str = "missed-memory",
        observed_at: str = "2026-08-23T00:00:00+00:00",
    ) -> list[str]:
        return [
            "add-signal",
            "--project",
            str(project),
            "--runtime",
            "codex",
            "--mechanism",
            mechanism,
            "--category",
            category,
            "--severity",
            severity,
            "--outcome",
            outcome,
            "--session-id",
            session,
            "--evidence",
            f"receipt-{session}",
            "--source",
            "receipt",
            "--user-feedback",
            "corrected",
            "--observed-at",
            observed_at,
        ]

    def add_signal(
        self,
        project: Path,
        *,
        session: str,
        category: str = "stale_fact",
        severity: str = "medium",
        outcome: str = "failure",
        mechanism: str = "missed-memory",
        observed_at: str = "2026-08-23T00:00:00+00:00",
    ) -> subprocess.CompletedProcess[str]:
        return self.run_cli(
            *self.add_signal_args(
                project,
                session=session,
                category=category,
                severity=severity,
                outcome=outcome,
                mechanism=mechanism,
                observed_at=observed_at,
            )
        )

    def propose_args(self, project: Path, *extra: str) -> list[str]:
        return [
            "propose",
            "--project",
            str(project),
            "--mechanism",
            "missed-memory",
            "--change-summary",
            "Require project memory classification",
            "--regression-id",
            "multi-surface-handoff",
            *extra,
        ]

    def propose(self, project: Path, *extra: str) -> subprocess.CompletedProcess[str]:
        return self.run_cli(*self.propose_args(project, *extra))

    def test_one_ordinary_failure_cannot_form_candidate(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            self.assertEqual(0, self.add_signal(project, session="one").returncode)
            result = self.propose(project)
            self.assertEqual(2, result.returncode)
            self.assertIn("two independent", result.stderr)

    def test_two_independent_failures_create_isolated_candidate(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            self.add_signal(project, session="one")
            self.add_signal(project, session="two")
            result = self.propose(project)
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            payload = json.loads(result.stdout)
            candidate = Path(payload["candidate"])
            self.assertTrue(candidate.is_file())
            self.assertIn(".azhou/super-repo-pedant/evolution/candidates", candidate.as_posix())
            self.assertFalse(payload["live_skill_modified"])
            self.assertEqual(2, payload["independent_sessions"])

    def test_one_severe_safety_failure_can_form_candidate(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            self.add_signal(project, session="severe", category="safety", severity="critical")
            result = self.propose(project)
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertTrue(json.loads(result.stdout)["severe_trigger"])

    def test_project_candidate_rejects_foreign_imported_evidence(self) -> None:
        for severe in (False, True):
            with self.subTest(severe=severe), tempfile.TemporaryDirectory() as directory:
                target = Path(directory) / "target"
                foreign = Path(directory) / "foreign"
                target.mkdir()
                foreign.mkdir()
                self.add_signal(
                    foreign, session="foreign-one",
                    category="privacy" if severe else "stale_fact",
                    severity="critical" if severe else "medium",
                )
                if not severe:
                    self.add_signal(foreign, session="foreign-two")
                source = foreign / ".azhou/super-repo-pedant/evolution/signals.jsonl"
                before = source.read_bytes()
                result = self.propose(target, "--include-signal-file", str(source))
                self.assertEqual(2, result.returncode, result.stdout + result.stderr)
                self.assertIn("two independent", result.stderr)
                self.assertEqual(before, source.read_bytes())
                self.assertFalse(list((target / ".azhou/super-repo-pedant/evolution/candidates").glob("*.json")))

    def test_project_candidate_does_not_combine_owned_and_foreign_sessions(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "target"
            foreign = Path(directory) / "foreign"
            target.mkdir()
            foreign.mkdir()
            self.add_signal(target, session="owned")
            self.add_signal(foreign, session="foreign")
            source = foreign / ".azhou/super-repo-pedant/evolution/signals.jsonl"
            result = self.propose(target, "--include-signal-file", str(source))
            self.assertEqual(2, result.returncode, result.stdout + result.stderr)

    def test_project_candidate_filters_polluted_batch_before_archive(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "target"
            foreign = Path(directory) / "foreign"
            target.mkdir()
            foreign.mkdir()
            owned = [
                json.loads(self.add_signal(target, session=session).stdout)
                for session in ("owned-one", "owned-two")
            ]
            success = json.loads(self.add_signal(target, session="success", outcome="success").stdout)
            self.add_signal(foreign, session="foreign-one", category="privacy", severity="critical")
            self.add_signal(foreign, session="foreign-two")
            source = foreign / ".azhou/super-repo-pedant/evolution/signals.jsonl"
            foreign_rows = [json.loads(line) for line in source.read_text().splitlines()]
            live = target / ".azhou/super-repo-pedant/evolution/signals.jsonl"
            live.write_text(live.read_text() + source.read_text())
            result = self.propose(target)
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            candidate = json.loads(result.stdout)
            self.assertEqual(sorted(row["signal_id"] for row in owned), candidate["signal_ids"])
            self.assertEqual(2, candidate["independent_sessions"])
            self.assertEqual(1, candidate["projects"])
            self.assertFalse(candidate["severe_trigger"])
            archived = self.run_cli("archive", "--project", str(target), "--candidate", candidate["candidate"])
            self.assertEqual(0, archived.returncode, archived.stdout + archived.stderr)
            remaining = [json.loads(line)["signal_id"] for line in live.read_text().splitlines()]
            self.assertEqual([success["signal_id"], *[row["signal_id"] for row in foreign_rows]], remaining)

    def test_project_candidate_ignores_success_for_corroboration(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "target"
            foreign = Path(directory) / "foreign"
            target.mkdir()
            foreign.mkdir()
            self.add_signal(target, session="owned-failure")
            self.add_signal(target, session="owned-success", outcome="success")
            self.add_signal(foreign, session="foreign-partial", outcome="partial")
            source = foreign / ".azhou/super-repo-pedant/evolution/signals.jsonl"
            result = self.propose(target, "--include-signal-file", str(source))
            self.assertEqual(2, result.returncode, result.stdout + result.stderr)

    def test_duplicate_session_signals_do_not_clear_threshold(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            self.add_signal(project, session="same-session")
            self.add_signal(project, session="same-session", observed_at="2026-08-24T00:00:00+00:00")
            result = self.propose(project)
            self.assertEqual(2, result.returncode, result.stdout + result.stderr)
            self.assertIn("two independent", result.stderr)

    def test_project_candidate_accepts_same_origin_linked_worktree_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "target"
            linked = Path(directory) / "linked"
            for command in (
                ["git", "init", "--quiet", str(target)],
                ["git", "-C", str(target), "config", "remote.origin.url", "https://example.invalid/project.git"],
                ["git", "-C", str(target), "-c", "user.name=Synthetic Fixture",
                 "-c", "user.email=fixture@example.invalid", "-c", "commit.gpgsign=false",
                 "commit", "--allow-empty", "-m", "Synthetic fixture"],
                ["git", "-C", str(target), "worktree", "add", "--detach", str(linked), "HEAD"],
            ):
                setup = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", check=False)
                self.assertEqual(0, setup.returncode, setup.stdout + setup.stderr)
            owned = json.loads(self.add_signal(target, session="owned").stdout)
            sibling = json.loads(self.add_signal(linked, session="linked").stdout)
            self.assertEqual(owned["project_id"], sibling["project_id"])
            source = linked / ".azhou/super-repo-pedant/evolution/signals.jsonl"
            result = self.propose(target, "--include-signal-file", str(source))
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            candidate = json.loads(result.stdout)
            self.assertEqual(1, candidate["projects"])
            self.assertEqual(2, candidate["independent_sessions"])
            self.assertEqual(sorted([owned["signal_id"], sibling["signal_id"]]), candidate["signal_ids"])

    def test_failed_processing_retains_batch_and_valid_candidate_can_archive_once(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            self.add_signal(project, session="one")
            self.add_signal(project, session="two")
            signals = project / ".azhou" / "super-repo-pedant" / "evolution" / "signals.jsonl"
            before = signals.read_text(encoding="utf-8")
            invalid = project / "invalid.json"
            invalid.write_text("{}", encoding="utf-8")
            failed = self.run_cli("archive", "--project", str(project), "--candidate", str(invalid))
            self.assertEqual(2, failed.returncode)
            self.assertEqual(before, signals.read_text(encoding="utf-8"))

            proposal = json.loads(self.propose(project).stdout)
            archived = self.run_cli("archive", "--project", str(project), "--candidate", proposal["candidate"])
            self.assertEqual(0, archived.returncode, archived.stdout + archived.stderr)
            self.assertEqual("", signals.read_text(encoding="utf-8"))
            self.assertTrue(Path(json.loads(archived.stdout)["archive"]).is_file())
            repeated = self.run_cli("archive", "--project", str(project), "--candidate", proposal["candidate"])
            self.assertEqual(2, repeated.returncode)

    def test_malformed_signal_types_do_not_block_valid_records(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            for session in ("one", "two"):
                added = self.add_signal(project, session=session)
                self.assertEqual(0, added.returncode, added.stderr)
            proposal = self.propose(project)
            self.assertEqual(0, proposal.returncode, proposal.stderr)
            candidate = json.loads(proposal.stdout)
            live = project / ".azhou/super-repo-pedant/evolution/signals.jsonl"
            valid = live.read_bytes()
            first = json.loads(valid.splitlines()[0])
            bad_rows = [
                json.dumps(first | {"severity": []}).encode() + b"\r\n",
                json.dumps(first | {"observed_at": 42}).encode() + b"\n",
                json.dumps(first | {"signal_id": {}}).encode() + b"\r\n",
                b"  {not JSON",
            ]
            live.write_bytes(valid + b"".join(bad_rows))

            with self.subTest(command="health"):
                health = self.run_cli("health", "--project", str(project), "--now", "2026-08-23T00:00:00Z")
                self.assertEqual(0, health.returncode, health.stderr)
                report = json.loads(health.stdout)
                self.assertEqual(2, report["signals"])
                self.assertEqual(4, report["parse_errors"])
                self.assertEqual(0.0, report["success_rate_7d"])

            with self.subTest(command="propose"):
                proposal = self.propose(project)
                self.assertEqual(0, proposal.returncode, proposal.stderr)
                report = json.loads(proposal.stdout)
                self.assertEqual(4, report["parse_errors"])
                self.assertEqual(candidate["signal_ids"], report["signal_ids"])
                self.assertEqual(2, report["independent_sessions"])

            with self.subTest(command="archive"):
                archived = self.run_cli("archive", "--project", str(project), "--candidate", candidate["candidate"])
                self.assertEqual(0, archived.returncode, archived.stderr)
                report = json.loads(archived.stdout)
                self.assertEqual(2, report["archived"])
                self.assertIn("retained 4 malformed signal rows", archived.stderr)
                self.assertEqual(b"".join(bad_rows), live.read_bytes())
                self.assertEqual([json.loads(line) for line in valid.splitlines()],
                                 [json.loads(line) for line in Path(report["archive"]).read_bytes().splitlines()])

            added = self.add_signal(project, session="later")
            self.assertEqual(2, added.returncode, added.stdout + added.stderr)
            self.assertIn("unterminated signal batch", added.stderr)
            self.assertEqual(b"".join(bad_rows), live.read_bytes())

    def test_archive_retries_after_archive_file_was_published(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            self.add_signal(project, session="one")
            self.add_signal(project, session="two")
            self.add_signal(project, session="success", outcome="success")
            proposal = json.loads(self.propose(project).stdout)
            args = argparse.Namespace(project=project, state_root=None, candidate=Path(proposal["candidate"]))
            evolution = project / ".azhou" / "super-repo-pedant" / "evolution"
            original = MODULE.write_private_text
            failed_once = False

            def fail_live_publish(path: Path, text: str, *, root: Path) -> None:
                nonlocal failed_once
                if path.name == "signals.jsonl" and not failed_once:
                    failed_once = True
                    raise MODULE.EvolutionError("injected live publish failure")
                original(path, text, root=root)

            with mock.patch.object(MODULE, "write_private_text", side_effect=fail_live_publish):
                self.assertEqual(2, MODULE.cmd_archive(args))
            archive = next((evolution / "archive").glob("*.jsonl"))
            archived_bytes = archive.read_bytes()
            self.assertEqual(3, len((evolution / "signals.jsonl").read_text().splitlines()))
            health = self.run_cli("health", "--project", str(project), "--now", "2026-08-23T00:00:00Z")
            self.assertEqual(0, health.returncode, health.stderr)
            trend = json.loads(health.stdout)
            with self.subTest(phase="archive published before live file rewritten"):
                self.assertEqual((3, 1 / 3, 1 / 3),
                                 (trend["signals"], trend["success_rate_7d"], trend["success_rate_30d"]))
            blocked = self.add_signal(project, session="later")
            self.assertEqual(2, blocked.returncode)
            self.assertIn("pending archive", blocked.stderr)

            self.assertEqual(0, MODULE.cmd_archive(args))
            self.assertEqual(archived_bytes, archive.read_bytes())
            later = self.add_signal(project, session="later")
            self.assertEqual(0, later.returncode)
            live = (evolution / "signals.jsonl").read_text(encoding="utf-8")
            self.assertEqual(2, len(live.splitlines()))
            self.assertIn(json.loads(later.stdout)["signal_id"], live)
            candidate = json.loads(Path(proposal["candidate"]).read_text(encoding="utf-8"))
            self.assertEqual(2, candidate["archived_signal_count"])
            self.assertEqual(str(archive.relative_to(evolution)), candidate["evidence_archive"])
            self.assertEqual(2, MODULE.cmd_archive(args))

    def test_archive_retry_refuses_truncated_archive_after_live_publish(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            self.add_signal(project, session="one")
            self.add_signal(project, session="two")
            proposal = json.loads(self.propose(project).stdout)
            args = argparse.Namespace(project=project, state_root=None, candidate=Path(proposal["candidate"]))
            evolution = project / ".azhou" / "super-repo-pedant" / "evolution"
            original = MODULE.write_json

            def fail_candidate_publish(path: Path, value: object, *, root: Path) -> None:
                if path == args.candidate:
                    raise MODULE.EvolutionError("injected candidate publish failure")
                original(path, value, root=root)

            with mock.patch.object(MODULE, "write_json", side_effect=fail_candidate_publish):
                self.assertEqual(2, MODULE.cmd_archive(args))
            archive = next((evolution / "archive").glob("*.jsonl"))
            archive.write_text(archive.read_text(encoding="utf-8").splitlines()[0] + "\n", encoding="utf-8")

            self.assertEqual(2, MODULE.cmd_archive(args))
            self.assertEqual("", (evolution / "signals.jsonl").read_text(encoding="utf-8"))
            self.assertNotIn("evidence_archive", json.loads(args.candidate.read_text(encoding="utf-8")))

    def test_archive_retries_after_pending_marker_but_before_archive_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            self.add_signal(project, session="one")
            self.add_signal(project, session="two")
            proposal = json.loads(self.propose(project).stdout)
            args = argparse.Namespace(project=project, state_root=None, candidate=Path(proposal["candidate"]))
            evolution = project / ".azhou" / "super-repo-pedant" / "evolution"
            original = MODULE.write_private_text
            failed_once = False

            def fail_archive_publish(path: Path, text: str, *, root: Path) -> None:
                nonlocal failed_once
                if path.name.startswith("processed-") and not failed_once:
                    failed_once = True
                    raise MODULE.EvolutionError("injected archive publish failure")
                original(path, text, root=root)

            with mock.patch.object(MODULE, "write_private_text", side_effect=fail_archive_publish):
                self.assertEqual(2, MODULE.cmd_archive(args))
            self.assertEqual([], list((evolution / "archive").glob("*.jsonl")))
            self.assertEqual(2, len((evolution / "signals.jsonl").read_text().splitlines()))
            blocked = self.add_signal(project, session="later")
            self.assertEqual(2, blocked.returncode)
            self.assertIn("pending archive", blocked.stderr)

            self.assertEqual(0, MODULE.cmd_archive(args))
            self.assertEqual("", (evolution / "signals.jsonl").read_text(encoding="utf-8"))
            self.assertEqual(2, json.loads(args.candidate.read_text(encoding="utf-8"))["archived_signal_count"])

    def test_archive_retry_clears_marker_after_candidate_receipt_was_published(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            self.add_signal(project, session="one")
            self.add_signal(project, session="two")
            proposal = json.loads(self.propose(project).stdout)
            args = argparse.Namespace(project=project, state_root=None, candidate=Path(proposal["candidate"]))
            evolution = project / ".azhou" / "super-repo-pedant" / "evolution"
            marker = evolution / ".archive-pending.json"
            original = Path.unlink
            failed_once = False

            def fail_marker_cleanup(path: Path, *args: object, **kwargs: object) -> None:
                nonlocal failed_once
                if path.name == marker.name and not failed_once:
                    failed_once = True
                    raise OSError("injected marker cleanup failure")
                original(path, *args, **kwargs)

            with mock.patch.object(Path, "unlink", fail_marker_cleanup):
                self.assertEqual(2, MODULE.cmd_archive(args))
            self.assertTrue(marker.exists())
            archive = next((evolution / "archive").glob("*.jsonl"))
            archive.write_bytes(archive.read_text(encoding="utf-8").replace("\n", "\r\n").encode("utf-8"))
            self.assertEqual(2, json.loads(args.candidate.read_text(encoding="utf-8"))["archived_signal_count"])
            self.assertEqual(2, self.add_signal(project, session="later").returncode)

            self.assertEqual(0, MODULE.cmd_archive(args))
            self.assertFalse(marker.exists())
            self.assertEqual(2, MODULE.cmd_archive(args))

    def test_archive_retries_after_live_batch_was_published(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            self.add_signal(project, session="one")
            self.add_signal(project, session="two")
            proposal = json.loads(self.propose(project).stdout)
            args = argparse.Namespace(project=project, state_root=None, candidate=Path(proposal["candidate"]))
            evolution = project / ".azhou" / "super-repo-pedant" / "evolution"
            original = MODULE.write_json
            failed_once = False

            def fail_candidate_publish(path: Path, value: object, *, root: Path) -> None:
                nonlocal failed_once
                if path == args.candidate and not failed_once:
                    failed_once = True
                    raise MODULE.EvolutionError("injected candidate publish failure")
                original(path, value, root=root)

            with mock.patch.object(MODULE, "write_json", side_effect=fail_candidate_publish):
                self.assertEqual(2, MODULE.cmd_archive(args))
            self.assertEqual("", (evolution / "signals.jsonl").read_text(encoding="utf-8"))

            self.assertEqual(0, MODULE.cmd_archive(args))
            candidate = json.loads(args.candidate.read_text(encoding="utf-8"))
            self.assertEqual(2, candidate["archived_signal_count"])

    def test_archive_refuses_changed_existing_archive_on_retry(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            self.add_signal(project, session="one")
            self.add_signal(project, session="two")
            proposal = json.loads(self.propose(project).stdout)
            args = argparse.Namespace(project=project, state_root=None, candidate=Path(proposal["candidate"]))
            evolution = project / ".azhou" / "super-repo-pedant" / "evolution"
            original = MODULE.write_private_text

            def fail_live_publish(path: Path, text: str, *, root: Path) -> None:
                if path.name == "signals.jsonl":
                    raise MODULE.EvolutionError("injected live publish failure")
                original(path, text, root=root)

            with mock.patch.object(MODULE, "write_private_text", side_effect=fail_live_publish):
                self.assertEqual(2, MODULE.cmd_archive(args))
            archive = next((evolution / "archive").glob("*.jsonl"))
            archive.write_text(archive.read_text(encoding="utf-8").splitlines()[0] + "\n", encoding="utf-8")
            live_before = (evolution / "signals.jsonl").read_bytes()

            self.assertEqual(2, MODULE.cmd_archive(args))
            self.assertEqual(live_before, (evolution / "signals.jsonl").read_bytes())
            self.assertNotIn("evidence_archive", json.loads(args.candidate.read_text(encoding="utf-8")))

    def test_archive_rejects_symlinked_candidate(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            self.add_signal(project, session="one")
            self.add_signal(project, session="two")
            proposal = json.loads(self.propose(project).stdout)
            link = project / ".azhou" / "super-repo-pedant" / "evolution" / "candidates" / "linked.json"
            link.symlink_to(Path(proposal["candidate"]))
            result = self.run_cli("archive", "--project", str(project), "--candidate", str(link))
            self.assertEqual(2, result.returncode)
            self.assertIn("non-symlink", result.stderr)

    def test_add_signal_rejects_symlinked_signals_leaf(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            outside = project / "outside-sentinel.txt"
            outside.write_text("SENTINEL\n", encoding="utf-8")
            evolution = project / ".azhou" / "super-repo-pedant" / "evolution"
            evolution.mkdir(parents=True)
            (evolution / "signals.jsonl").symlink_to(outside)
            result = self.add_signal(project, session="one")
            self.assertEqual(2, result.returncode)
            self.assertIn("symlink", result.stderr)
            self.assertEqual("SENTINEL\n", outside.read_text(encoding="utf-8"))

    def test_propose_rejects_symlinked_candidates_directory(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            self.add_signal(project, session="one")
            self.add_signal(project, session="two")
            outside = project / "outside-candidates"
            outside.mkdir()
            candidates = project / ".azhou" / "super-repo-pedant" / "evolution" / "candidates"
            candidates.symlink_to(outside)
            result = self.propose(project)
            self.assertEqual(2, result.returncode)
            self.assertIn("symlink", result.stderr)
            self.assertEqual([], list(outside.iterdir()))

    @unittest.skipIf(os.name == "nt", "0700/0600 mode enforcement is a POSIX contract")
    def test_private_modes_hold_under_umask_022(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            for session in ("one", "two"):
                result = self.run_cli_with_umask(0o022, *self.add_signal_args(project, session=session))
                self.assertEqual(0, result.returncode, result.stderr)
            result = self.run_cli_with_umask(0o022, *self.propose_args(project))
            self.assertEqual(0, result.returncode, result.stderr)
            namespace = project / ".azhou"
            for directory_path in (
                namespace,
                namespace / "super-repo-pedant",
                namespace / "super-repo-pedant" / "evolution",
                namespace / "super-repo-pedant" / "evolution" / "candidates",
            ):
                self.assertEqual(0o700, directory_path.stat().st_mode & 0o777, str(directory_path))
            self.assertEqual(0o600, (namespace / "super-repo-pedant" / "evolution" / "signals.jsonl").stat().st_mode & 0o777)
            candidate_file = next((namespace / "super-repo-pedant" / "evolution" / "candidates").glob("*.json"))
            self.assertEqual(0o600, candidate_file.stat().st_mode & 0o777)

    @contextmanager
    def racing_writer(self, project: Path, *, bypass_lock: bool = False) -> Iterator[subprocess.Popen[str]]:
        mode = "--unlocked-racer" if bypass_lock else "--lock-racer"
        with subprocess.Popen(
            [sys.executable, str(Path(__file__).resolve()), mode, *self.add_signal_args(project, session="racer")],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
        ) as racer:
            try:
                yield racer
            finally:
                if racer.poll() is None:
                    racer.kill()
                    racer.wait(timeout=10)

    def require_contention(self, racer: subprocess.Popen[str]) -> None:
        pipe = racer.stdout
        assert pipe is not None
        first_line: Queue[str] = Queue()
        Thread(target=lambda: first_line.put(pipe.readline().strip()), daemon=True).start()
        try:
            observed = first_line.get(timeout=20)
        except Empty:
            self.fail("writer did not report a lock attempt before the deadline")
        self.assertEqual(CONTENTION, observed, "writer did not observe a busy transaction lock")

    def test_append_blocks_while_archive_transaction_lock_is_held(self) -> None:
        with tempfile.TemporaryDirectory() as directory, ExitStack() as writers:
            project = Path(directory)
            state_root = MODULE.safe_state_root(project, None)
            signals = state_root / "signals.jsonl"
            with MODULE.transaction_lock(state_root, project):
                racer = writers.enter_context(self.racing_writer(project))
                self.require_contention(racer)
                self.assertIsNone(racer.poll())
                self.assertFalse(signals.exists(), "writer committed before lock release")
            stdout, stderr = racer.communicate(timeout=30)
            self.assertEqual(0, racer.returncode, stderr)
            signal_id = json.loads(stdout)["signal_id"]
            self.assertEqual(signal_id, json.loads(signals.read_text(encoding="utf-8"))["signal_id"])

    def test_contention_probe_rejects_writer_that_bypasses_the_lock(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            state_root = MODULE.safe_state_root(project, None)
            with MODULE.transaction_lock(state_root, project), self.racing_writer(project, bypass_lock=True) as racer:
                with self.assertRaisesRegex(AssertionError, "writer did not observe a busy transaction lock"):
                    self.require_contention(racer)
                _, stderr = racer.communicate(timeout=30)
                self.assertEqual(0, racer.returncode, stderr)
                self.assertTrue((state_root / "signals.jsonl").is_file(), "negative control never committed")

    def test_signal_attempted_during_archive_is_preserved(self) -> None:
        with tempfile.TemporaryDirectory() as directory, ExitStack() as writers:
            project = Path(directory)
            initial_ids = []
            for session in ("one", "two"):
                added = self.add_signal(project, session=session)
                self.assertEqual(0, added.returncode, added.stderr)
                initial_ids.append(json.loads(added.stdout)["signal_id"])
            proposed = self.propose(project)
            self.assertEqual(0, proposed.returncode, proposed.stderr)
            proposal = json.loads(proposed.stdout)
            evolution = MODULE.safe_state_root(project, None)
            signals = evolution / "signals.jsonl"
            original = MODULE.write_private_text
            racer: subprocess.Popen[str] | None = None

            def publish_spawning_racer(path: Path, text: str, *, root: Path) -> None:
                nonlocal racer
                original(path, text, root=root)
                if path.name.startswith("processed-") and racer is None:
                    racer = writers.enter_context(self.racing_writer(project))
                    self.require_contention(racer)
                    self.assertIsNone(racer.poll())
                    self.assertEqual(
                        initial_ids,
                        [json.loads(line)["signal_id"] for line in signals.read_text(encoding="utf-8").splitlines()],
                        "a racer append landed while the archive transaction lock was held",
                    )

            with mock.patch.object(MODULE, "write_private_text", publish_spawning_racer):
                args = argparse.Namespace(project=project, state_root=None, candidate=Path(proposal["candidate"]))
                self.assertEqual(0, MODULE.cmd_archive(args))

            assert racer is not None
            stdout, stderr = racer.communicate(timeout=30)
            self.assertEqual(0, racer.returncode, stderr)
            signal_id = json.loads(stdout)["signal_id"]
            live_ids = [json.loads(line)["signal_id"] for line in signals.read_text(encoding="utf-8").splitlines()]
            archived_ids = [
                json.loads(line)["signal_id"]
                for path in (evolution / "archive").glob("*.jsonl")
                for line in path.read_text(encoding="utf-8").splitlines()
            ]
            self.assertEqual([signal_id], live_ids)
            self.assertCountEqual(initial_ids, archived_ids)

    @unittest.skipIf(os.name == "nt", "Windows uses msvcrt rather than fcntl")
    def test_missing_posix_lock_backend_refuses_transaction(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            state_root = MODULE.safe_state_root(project, None)
            with mock.patch.dict(sys.modules, {"fcntl": None}):
                with self.assertRaisesRegex(MODULE.EvolutionError, "locking is unavailable"):
                    with MODULE.transaction_lock(state_root, project):
                        self.fail("transaction entered without a lock")

    def test_project_identity_refuses_inherited_git_redirect_or_failure(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            project = root / "project"
            project.mkdir()
            config = root / "gitconfig"
            config.write_text('[remote "origin"]\n url = https://example.invalid/shared.git\n')
            env = {key: value for key, value in os.environ.items() if not key.upper().startswith("GIT_")}
            env.update({"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": str(config)})
            result = subprocess.run(
                [sys.executable, str(SCRIPT), *self.add_signal_args(project, session="one")],
                env=env, capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(2, result.returncode, result.stdout + result.stderr)
            self.assertIn("identity", result.stderr.lower())
            self.assertFalse((project / ".azhou").exists())

            foreign = root / "foreign"
            foreign.mkdir()
            clean_env = dict(env, GIT_CONFIG_GLOBAL=os.devnull)
            subprocess.run(["git", "-C", str(foreign), "init", "-q"], env=clean_env, check=True)
            subprocess.run(["git", "-C", str(foreign), "config", "--local", "remote.origin.url",
                            "https://example.invalid/foreign.git"], env=clean_env, check=True)
            redirected = dict(clean_env, GIT_DIR=str(foreign / ".git"))
            result = subprocess.run(
                [sys.executable, str(SCRIPT), *self.add_signal_args(project, session="two")],
                env=redirected, capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(2, result.returncode, result.stdout + result.stderr)
            self.assertIn("identity", result.stderr.lower())
            self.assertFalse((project / ".azhou").exists())
            with mock.patch.object(MODULE.subprocess, "run", side_effect=subprocess.TimeoutExpired("git", 5)):
                with self.assertRaisesRegex(MODULE.EvolutionError, "identity"):
                    MODULE.project_identity(project)

    def test_global_candidate_refuses_foreign_identity_in_local_archive(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory) / "project"
            project.mkdir()
            added = self.add_signal(project, session="live", category="safety", severity="critical")
            self.assertEqual(0, added.returncode, added.stderr)
            row = json.loads(added.stdout)
            row.update(project_id="a" * 24, signal_id="b" * 64, session_digest="c" * 24)
            state = project / ".azhou/super-repo-pedant/evolution"
            live = state / "signals.jsonl"
            original = live.read_bytes()
            live.write_bytes(original + (json.dumps(row) + "\n").encode())
            before_live = live.read_bytes()
            result = self.propose(project, "--scope", "global")
            self.assertEqual(2, result.returncode, result.stdout + result.stderr)
            self.assertIn("identity", result.stderr.lower())
            self.assertEqual(before_live, live.read_bytes())
            self.assertFalse((state / "candidates").exists())
            live.write_bytes(original)
            archive = state / "archive/old.jsonl"
            archive.parent.mkdir()
            archive.write_text(json.dumps(row) + "\n", encoding="utf-8")
            before = archive.read_bytes()
            result = self.propose(project, "--scope", "global", "--include-signal-file", str(archive))
            self.assertEqual(2, result.returncode, result.stdout + result.stderr)
            self.assertIn("identity", result.stderr.lower())
            self.assertEqual(before, archive.read_bytes())
            self.assertFalse((state / "candidates").exists())

    def test_global_candidate_with_only_external_signals_does_not_need_local_identity(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "target"
            target.mkdir()
            files = []
            for name in ("first", "second"):
                project = root / name
                project.mkdir()
                self.assertEqual(0, self.add_signal(project, session=name).returncode)
                files.append(project / ".azhou/super-repo-pedant/evolution/signals.jsonl")
            config = root / "gitconfig"
            config.write_text('[remote "origin"]\n url = https://example.invalid/shared.git\n')
            env = {key: value for key, value in os.environ.items() if not key.upper().startswith("GIT_")}
            env.update({"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": str(config)})
            result = subprocess.run(
                [sys.executable, str(SCRIPT), *self.propose_args(target, "--scope", "global",
                    "--include-signal-file", str(files[0]), "--include-signal-file", str(files[1]))],
                env=env, capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertEqual(2, json.loads(result.stdout)["projects"])

    def test_proposal_refuses_unavailable_explicit_signal_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory) / "project"
            project.mkdir()
            for session in ("one", "two"):
                added = self.add_signal(project, session=session)
                self.assertEqual(0, added.returncode, added.stderr)
            state = project / ".azhou/super-repo-pedant/evolution"
            live = state / "signals.jsonl"
            before = live.read_bytes()
            for missing in (Path(directory) / "missing.jsonl", Path(directory)):
                with self.subTest(path=missing):
                    result = self.propose(project, "--include-signal-file", str(missing))
                    self.assertEqual(2, result.returncode, result.stdout + result.stderr)
                    self.assertIn("explicit signal file unavailable", result.stderr)
                    self.assertEqual(before, live.read_bytes())
                    self.assertFalse((state / "candidates").exists())

    def test_unreadable_signal_file_reports_explicit_input_failure(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "signals.jsonl"
            path.write_text("{}\n", encoding="utf-8")
            with mock.patch.object(Path, "read_text", side_effect=PermissionError("denied")):
                with self.assertRaisesRegex(MODULE.EvolutionError, "explicit signal file unavailable"):
                    MODULE.read_jsonl([path], required=True)
                rows, errors = MODULE.read_jsonl([path])
            self.assertEqual([], rows)
            self.assertEqual(1, errors)

    def test_global_candidate_requires_two_projects(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            first = base / "first"
            second = base / "second"
            first.mkdir()
            second.mkdir()
            self.add_signal(first, session="one", category="safety", severity="critical")
            one_project = self.propose(first, "--scope", "global")
            self.assertEqual(2, one_project.returncode)

            self.add_signal(second, session="two", category="safety", severity="critical")
            second_signals = second / ".azhou" / "super-repo-pedant" / "evolution" / "signals.jsonl"
            two_projects = self.propose(first, "--scope", "global", "--include-signal-file", str(second_signals))
            self.assertEqual(0, two_projects.returncode, two_projects.stdout + two_projects.stderr)
            self.assertEqual(2, json.loads(two_projects.stdout)["projects"])

    def candidate_fixture(self) -> dict:
        return {
            "schema_version": MODULE.CANDIDATE_SCHEMA,
            "candidate_id": "a" * 24,
            "created_at": "2026-08-23T00:00:00+00:00",
            "status": "proposed",
            "scope": "project",
            "mechanism": "missed-memory",
            "change_summary": "Require project memory classification",
            "regression_id": "multi-surface-handoff",
            "signal_ids": ["d" * 64],
            "independent_sessions": 2,
            "projects": 1,
            "severe_trigger": False,
            "parse_errors": 0,
            "origin": "learned",
            "live_skill_modified": False,
        }

    def votes(self, *preferences: str) -> list[dict]:
        orders = ("baseline_first", "candidate_first")
        return [
            {"judge_id": f"judge-{index}", "order": orders[index % 2], "preference": preference}
            for index, preference in enumerate(preferences)
        ]

    def evaluation(self, candidate_id: str, diff_sha: str, approved: bool = True, votes: list[dict] | None = None, holds: list[dict] | None = None) -> dict:
        payload = {
            "schema_version": MODULE.EVALUATION_SCHEMA,
            "candidate_id": candidate_id,
            "diff_sha256": diff_sha,
            "deterministic_checks": [
                {"name": name, "status": "passed"} for name in sorted(MODULE.REQUIRED_CHECKS)
            ],
            "paired_votes": votes
            if votes is not None
            else [
                {"judge_id": "judge-1", "order": "baseline_first", "preference": "candidate"},
                {"judge_id": "judge-2", "order": "candidate_first", "preference": "candidate"},
                {"judge_id": "judge-3", "order": "baseline_first", "preference": "baseline"},
            ],
            "safety_review": {"status": "passed", "regression_found": False},
            "human_approval": {
                "status": "approved" if approved else "pending",
                "reviewer": "human-maintainer" if approved else "",
                "diff_sha256": diff_sha,
            },
        }
        if holds is not None:
            payload["holds"] = holds
        return payload

    def test_gate_counts_ties_against_the_candidate(self) -> None:
        candidate = self.candidate_fixture()
        diff_sha = "b" * 64
        one_third = self.evaluation(
            candidate["candidate_id"], diff_sha, votes=self.votes("candidate", "tie", "tie")
        )
        errors = MODULE.validate_promotion(candidate, one_third)
        self.assertTrue(any("majority" in error for error in errors))
        two_thirds = self.evaluation(
            candidate["candidate_id"], diff_sha, votes=self.votes("candidate", "candidate", "tie")
        )
        self.assertEqual([], MODULE.validate_promotion(candidate, two_thirds))
        two_fifths = self.evaluation(
            candidate["candidate_id"],
            diff_sha,
            votes=self.votes("candidate", "candidate", "tie", "tie", "baseline"),
        )
        self.assertTrue(any("majority" in error for error in MODULE.validate_promotion(candidate, two_fifths)))
        three_fifths = self.evaluation(
            candidate["candidate_id"],
            diff_sha,
            votes=self.votes("candidate", "candidate", "candidate", "tie", "baseline"),
        )
        self.assertEqual([], MODULE.validate_promotion(candidate, three_fifths))

    def test_gate_rejects_unresolved_holds(self) -> None:
        candidate = self.candidate_fixture()
        diff_sha = "b" * 64
        held = self.evaluation(
            candidate["candidate_id"],
            diff_sha,
            holds=[{"status": "unresolved", "reason": "needs a second look at hook redaction"}],
        )
        errors = MODULE.validate_promotion(candidate, held)
        self.assertTrue(any("unresolved hold" in error for error in errors))
        resolved = self.evaluation(
            candidate["candidate_id"],
            diff_sha,
            holds=[{"status": "resolved", "reason": "re-checked on the exact diff"}],
        )
        self.assertEqual([], MODULE.validate_promotion(candidate, resolved))
        malformed = self.evaluation(
            candidate["candidate_id"], diff_sha, holds=[{"status": "maybe"}]
        )
        self.assertTrue(any("holds" in error for error in MODULE.validate_promotion(candidate, malformed)))
        null_holds = self.evaluation(candidate["candidate_id"], diff_sha)
        null_holds["holds"] = None
        self.assertTrue(any("holds" in error for error in MODULE.validate_promotion(candidate, null_holds)))

    def test_promotion_requires_exact_human_approval_and_all_gates(self) -> None:
        candidate = self.candidate_fixture()
        diff_sha = "b" * 64
        pending = self.evaluation(candidate["candidate_id"], diff_sha, approved=False)
        self.assertTrue(any("human approval" in error for error in MODULE.validate_promotion(candidate, pending)))
        approved = self.evaluation(candidate["candidate_id"], diff_sha, approved=True)
        self.assertEqual([], MODULE.validate_promotion(candidate, approved))
        approved["human_approval"]["diff_sha256"] = "c" * 64
        self.assertTrue(any("exact diff" in error for error in MODULE.validate_promotion(candidate, approved)))

    def test_legacy_schema_versions_remain_accepted(self) -> None:
        candidate = {
            "schema_version": MODULE.LEGACY_CANDIDATE_SCHEMA,
            "candidate_id": "a" * 24,
            "created_at": "2026-08-23T00:00:00+00:00",
            "status": "proposed",
            "scope": "project",
            "mechanism": "missed-memory",
            "change_summary": "Require project memory classification",
            "regression_id": "multi-surface-handoff",
            "signal_ids": ["d" * 64],
            "independent_sessions": 2,
            "projects": 1,
            "severe_trigger": False,
            "parse_errors": 0,
            "origin": "learned",
            "live_skill_modified": False,
        }
        diff_sha = "b" * 64
        approved = self.evaluation(candidate["candidate_id"], diff_sha, approved=True)
        approved["schema_version"] = MODULE.LEGACY_EVALUATION_SCHEMA
        self.assertEqual([], MODULE.validate_promotion(candidate, approved))

        signal = {
            "schema_version": MODULE.LEGACY_SIGNAL_SCHEMA,
            "signal_id": "a" * 64,
            "observed_at": "2026-08-23T00:00:00+00:00",
            "project_id": "b" * 24,
            "runtime": "codex",
            "session_digest": "c" * 24,
            "source": "hook",
            "provenance": "learned",
            "category": "privacy",
            "mechanism": "raw-capture",
            "severity": "high",
            "outcome": "failure",
            "user_feedback": "none",
            "evidence_digest": "d" * 64,
        }
        self.assertEqual([], MODULE.validate_signal(signal))

    def test_signal_schema_properties_match_runtime_allowlist(self) -> None:
        schema_path = SCRIPT.parent.parent / "assets" / "evolution-signal.schema.json"
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        self.assertEqual(MODULE.SIGNAL_FIELDS, set(schema["properties"]))
        for field in ("project_id", "session_digest", "evidence_digest"):
            self.assertEqual(r"^[a-f0-9]{16,64}$", schema["properties"][field]["pattern"])
        self.assertEqual(MODULE.SIGNAL_CLASSIFICATIONS["privacy"], schema["properties"]["privacy"]["const"])
        self.assertEqual(
            MODULE.SIGNAL_CLASSIFICATIONS["authorization"],
            schema["properties"]["authorization"]["const"],
        )

    def test_signal_digest_widths_keep_runtime_compatibility(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            created = self.add_signal(Path(directory), session="width-boundaries")
            self.assertEqual(0, created.returncode, created.stderr)
            signal = json.loads(created.stdout)
            for field in ("project_id", "session_digest", "evidence_digest"):
                for width in (16, 64):
                    with self.subTest(field=field, width=width):
                        row = dict(signal, **{field: "a" * width})
                        self.assertEqual([], MODULE.validate_signal(row))
                for width in (15, 65):
                    with self.subTest(field=field, width=width):
                        row = dict(signal, **{field: "a" * width})
                        self.assertIn(field, MODULE.validate_signal(row))

    def test_current_signals_require_classifications_and_known_fields(self) -> None:
        mutations = {
            "missing privacy": lambda signal: signal.pop("privacy"),
            "invalid privacy": lambda signal: signal.__setitem__("privacy", "raw-content"),
            "missing authorization": lambda signal: signal.pop("authorization"),
            "invalid authorization": lambda signal: signal.__setitem__("authorization", "unrestricted"),
            "unknown field": lambda signal: signal.__setitem__("review_note", "unclassified text"),
            "invalid category": lambda signal: signal.__setitem__("category", "unclassified"),
        }
        for label, mutate in mutations.items():
            with self.subTest(label=label), tempfile.TemporaryDirectory() as directory:
                project = Path(directory)
                created = self.add_signal(project, session="invalid", category="privacy", severity="critical")
                self.assertEqual(0, created.returncode, created.stderr)
                signal = json.loads(created.stdout)
                mutate(signal)
                live = project / ".azhou/super-repo-pedant/evolution/signals.jsonl"
                line = json.dumps(signal, ensure_ascii=False, separators=(",", ":"))
                live.write_text(line + "\n", encoding="utf-8")
                before = live.read_bytes()

                self.assertTrue(MODULE.validate_signal(signal))
                self.assertIsNone(MODULE.parse_signal_line(line))
                proposed = self.propose(project)
                self.assertEqual(2, proposed.returncode, proposed.stdout + proposed.stderr)
                self.assertIn("two independent ordinary failures", proposed.stderr)
                self.assertEqual(before, live.read_bytes())
                candidates = project / ".azhou/super-repo-pedant/evolution/candidates"
                self.assertFalse(list(candidates.glob("*.json")))

    def test_legacy_signals_without_classifications_still_propose(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            signals = []
            for session in ("legacy-one", "legacy-two"):
                created = self.add_signal(project, session=session)
                self.assertEqual(0, created.returncode, created.stderr)
                signal = json.loads(created.stdout)
                signal["schema_version"] = MODULE.LEGACY_SIGNAL_SCHEMA
                signal.pop("privacy")
                signal.pop("authorization")
                signals.append(signal)
            live = project / ".azhou/super-repo-pedant/evolution/signals.jsonl"
            live.write_text("".join(json.dumps(signal, separators=(",", ":")) + "\n" for signal in signals), encoding="utf-8")

            proposed = self.propose(project)

            self.assertEqual(0, proposed.returncode, proposed.stdout + proposed.stderr)
            candidate = json.loads(proposed.stdout)
            self.assertEqual(2, candidate["independent_sessions"])
            self.assertEqual(0, candidate["parse_errors"])
            archived = self.run_cli("archive", "--project", str(project), "--candidate", candidate["candidate"])
            self.assertEqual(0, archived.returncode, archived.stdout + archived.stderr)
            archive_path = Path(json.loads(archived.stdout)["archive"])
            self.assertEqual(2, len(archive_path.read_text(encoding="utf-8").splitlines()))
            self.assertEqual(b"", live.read_bytes())

    def test_invalid_signal_is_preserved_when_valid_evidence_is_archived(self) -> None:
        cases = (
            ("lf", [b"\n", b"\n"], b"\n"),
            ("crlf", [b"\r\n", b"\r\n"], b"\r\n"),
            ("mixed_unterminated", [b"\n", b"\r\n"], b""),
        )
        for name, separators, malformed_ending in cases:
            with self.subTest(line_endings=name), tempfile.TemporaryDirectory() as directory:
                project = Path(directory)
                valid = []
                for session in ("valid-one", "valid-two"):
                    created = self.add_signal(project, session=session)
                    self.assertEqual(0, created.returncode, created.stderr)
                    valid.append(json.loads(created.stdout))
                malformed = json.loads(self.add_signal(project, session="malformed", category="privacy", severity="critical").stdout)
                malformed["authorization"] = "unrestricted"
                malformed_bytes = json.dumps(malformed, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
                live = project / ".azhou/super-repo-pedant/evolution/signals.jsonl"
                live.parent.mkdir(parents=True, exist_ok=True)
                valid_bytes = [
                    json.dumps(signal, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
                    for signal in valid
                ]
                fixture_bytes = (
                    valid_bytes[0]
                    + separators[0]
                    + valid_bytes[1]
                    + separators[1]
                    + malformed_bytes
                    + malformed_ending
                )
                live.write_bytes(fixture_bytes)

                before_live_bytes = live.read_bytes()
                before_bad_line = before_live_bytes.splitlines(keepends=True)[-1]
                self.assertEqual(malformed_bytes + malformed_ending, before_bad_line)

                proposed = self.propose(project)
                self.assertEqual(0, proposed.returncode, proposed.stdout + proposed.stderr)
                candidate = json.loads(proposed.stdout)
                self.assertEqual(sorted(signal["signal_id"] for signal in valid), candidate["signal_ids"])
                self.assertEqual(1, candidate["parse_errors"])

                archived = self.run_cli("archive", "--project", str(project), "--candidate", candidate["candidate"])

                self.assertEqual(0, archived.returncode, archived.stdout + archived.stderr)
                self.assertEqual(before_bad_line, live.read_bytes())
                archive_path = Path(json.loads(archived.stdout)["archive"])
                archived_rows = [json.loads(line) for line in archive_path.read_text(encoding="utf-8").splitlines()]
                self.assertEqual({signal["signal_id"] for signal in valid}, {signal["signal_id"] for signal in archived_rows})

    def test_raw_fields_are_rejected(self) -> None:
        signal = {
            "schema_version": MODULE.SIGNAL_SCHEMA,
            "signal_id": "a" * 64,
            "observed_at": "2026-08-23T00:00:00+00:00",
            "project_id": "b" * 24,
            "runtime": "codex",
            "session_digest": "c" * 24,
            "source": "hook",
            "provenance": "learned",
            "category": "privacy",
            "mechanism": "raw-capture",
            "severity": "high",
            "outcome": "failure",
            "user_feedback": "none",
            "evidence_digest": "d" * 64,
            "raw_text": "secret material",
        }
        self.assertIn("forbidden_raw_field", MODULE.validate_signal(signal))

    def test_health_windows_end_at_now(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            for session, outcome, observed_at in (
                ("now", "success", "2026-08-23T00:00:00Z"),
                ("seven-day-boundary", "failure", "2026-08-16T00:00:00Z"),
                ("thirty-day-boundary", "success", "2026-07-24T00:00:00Z"),
                ("too-old", "failure", "2026-07-23T23:59:59Z"),
                ("future", "failure", "2026-08-23T00:00:01Z"),
            ):
                added = self.add_signal(project, session=session, outcome=outcome, observed_at=observed_at)
                self.assertEqual(0, added.returncode, added.stdout + added.stderr)
            result = self.run_cli("health", "--project", str(project), "--now", "2026-08-23T00:00:00Z")
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            payload = json.loads(result.stdout)
            self.assertEqual(5, payload["signals"])
            for key, expected in (("success_rate_7d", 1 / 2), ("success_rate_30d", 2 / 3)):
                with self.subTest(key=key):
                    self.assertAlmostEqual(expected, payload[key])

    def test_health_excludes_foreign_project_records(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            local = Path(directory) / "local"
            foreign = Path(directory) / "foreign"
            for project, outcome in ((local, "success"), (foreign, "failure")):
                project.mkdir()
                added = self.add_signal(project, session="one", outcome=outcome)
                self.assertEqual(0, added.returncode, added.stderr)
            batch = Path(".azhou/super-repo-pedant/evolution/signals.jsonl")
            with (local / batch).open("ab") as live:
                live.write((foreign / batch).read_bytes())

            result = self.run_cli("health", "--project", str(local), "--now", "2026-08-23T00:00:00Z")
            self.assertEqual(0, result.returncode, result.stderr)
            report = json.loads(result.stdout)
            self.assertEqual((1, 1.0, 1.0),
                             (report["signals"], report["success_rate_7d"], report["success_rate_30d"]))

    def test_health_rejects_conflicting_rows_with_same_signal_id(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            live = project / ".azhou/super-repo-pedant/evolution/signals.jsonl"
            rows = []
            for outcome in ("success", "failure"):
                added = self.add_signal(project, session="same", outcome=outcome)
                self.assertEqual(0, added.returncode, added.stderr)
                rows.append(json.loads(added.stdout))
            self.assertEqual(rows[0]["signal_id"], rows[1]["signal_id"])
            before = live.read_bytes()

            result = self.run_cli("health", "--project", str(project), "--now", "2026-08-23T00:00:00Z")
            self.assertEqual(2, result.returncode, result.stdout + result.stderr)
            self.assertIn(f"conflicting signal records share an identity: {rows[0]['signal_id']}", result.stderr)
            self.assertEqual("", result.stdout)
            self.assertEqual(before, live.read_bytes())

    def test_health_trend_is_investigation_only(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            self.add_signal(project, session="recent-fail", outcome="failure", observed_at="2026-08-22T00:00:00+00:00")
            self.add_signal(project, session="old-success", outcome="success", observed_at="2026-08-10T00:00:00+00:00")
            result = self.run_cli("health", "--project", str(project), "--now", "2026-08-23T00:00:00+00:00")
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            payload = json.loads(result.stdout)
            self.assertTrue(payload["declining"])
            self.assertEqual("investigate", payload["action"])
            self.assertFalse(payload["promotion_authority"])

    @unittest.skipUnless(MODULE.azhou_runtime_state.DIR_FD_SUPPORTED, "private directory publication needs directory descriptors")
    def test_private_directory_publication_failure_is_reported_without_a_traceback(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            stdout, stderr = io.StringIO(), io.StringIO()
            with mock.patch.object(
                MODULE.azhou_runtime_state, "_publish_exclusive_rename",
                side_effect=OSError(errno.EIO, "injected publication failure"),
            ), redirect_stdout(stdout), redirect_stderr(stderr):
                code = MODULE.main(self.add_signal_args(project, session="raced"))
            self.assertEqual(2, code)
            self.assertEqual("", stdout.getvalue())
            self.assertIn("cannot secure private directory", stderr.getvalue())
            self.assertIn("injected publication failure", stderr.getvalue())
            self.assertNotIn("Traceback", stderr.getvalue())
            self.assertEqual([], list(project.iterdir()))

    @unittest.skipIf(os.name == "nt", "directory symlink fixture requires POSIX")
    def test_archive_rejects_symlinked_candidates_directory_without_mutating_signals(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            self.add_signal(project, session="one")
            self.add_signal(project, session="two")
            proposal = json.loads(self.propose(project).stdout)
            candidate_src = Path(proposal["candidate"])
            evolution = project / ".azhou" / "super-repo-pedant" / "evolution"
            outside = project / "outside-candidates"
            outside.mkdir()
            moved_candidate = outside / candidate_src.name
            moved_candidate.write_text(candidate_src.read_text(encoding="utf-8"), encoding="utf-8")
            shutil.rmtree(evolution / "candidates")
            (evolution / "candidates").symlink_to(outside)
            signals_before = (evolution / "signals.jsonl").read_bytes()

            result = self.run_cli("archive", "--project", str(project), "--candidate", str(evolution / "candidates" / moved_candidate.name))
            self.assertEqual(2, result.returncode)
            self.assertIn("non-symlink", result.stderr)
            self.assertEqual(signals_before, (evolution / "signals.jsonl").read_bytes())
            self.assertFalse((evolution / ".archive-pending.json").exists())
            self.assertFalse((evolution / "archive").exists())

    def test_validate_promotion_rejects_duplicate_checks_failed_extra_checks_and_invalid_vote_order(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            self.add_signal(project, session="one")
            self.add_signal(project, session="two")
            proposal = json.loads(self.propose(project).stdout)
            candidate = json.loads(Path(proposal["candidate"]).read_text(encoding="utf-8"))
            base_checks = [
                {"name": name, "status": "passed"}
                for name in sorted(MODULE.REQUIRED_CHECKS)
            ]
            base_votes = [
                {"judge_id": "j1", "order": "baseline_first", "preference": "candidate"},
                {"judge_id": "j2", "order": "candidate_first", "preference": "candidate"},
                {"judge_id": "j3", "order": "baseline_first", "preference": "candidate"},
            ]

            def eval_payload(checks, votes):
                return {
                    "schema_version": MODULE.EVALUATION_SCHEMA,
                    "candidate_id": candidate["candidate_id"],
                    "diff_sha256": "a" * 64,
                    "deterministic_checks": checks,
                    "paired_votes": votes,
                    "safety_review": {"status": "passed", "regression_found": False},
                    "holds": [],
                    "human_approval": {"status": "approved", "reviewer": "maintainer", "diff_sha256": "a" * 64},
                }

            self.assertEqual([], MODULE.validate_promotion(candidate, eval_payload(base_checks, base_votes)))

            dup_checks = [{"name": "regression", "status": "failed"}, *base_checks]
            self.assertTrue(MODULE.validate_promotion(candidate, eval_payload(dup_checks, base_votes)))

            extra_failed = [*base_checks, {"name": "extra-security-gate", "status": "failed"}]
            self.assertTrue(MODULE.validate_promotion(candidate, eval_payload(extra_failed, base_votes)))

            bad_order_votes = [*base_votes[:2], {"judge_id": "j3", "order": "INVALID_ORDER", "preference": "candidate"}]
            self.assertTrue(MODULE.validate_promotion(candidate, eval_payload(base_checks, bad_order_votes)))


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] in {"--lock-racer", "--unlocked-racer"}:
        raise SystemExit(run_racer(sys.argv[2:], bypass_lock=sys.argv[1] == "--unlocked-racer"))
    unittest.main()
