from __future__ import annotations

import base64
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import queue
import re
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock

from scripts.verify import (
    LAUNCH_FAILURE_EXIT,
    SUMMARY_SCHEMA,
    _run_unit_tests_gate,
    commands,
    main,
    powershell_command,
    rerun_command,
    run_gates,
    summary_payload,
)


FAILURE_PATTERN = re.compile(r"(?i)\bfailed\b|failures?=\d+")
ROOT = Path(__file__).parents[1]
VALIDATOR = ROOT / "skills" / "super-azhou-verify" / "scripts" / "check-gate-report.py"
GATE_COUNT = len(commands(sys.executable))


class FakeRunner:
    """Return a configured exit code per gate command without launching anything."""

    def __init__(
        self,
        codes: dict[str, int] | None = None,
        raise_on: str | None = None,
        stderrs: dict[str, str] | None = None,
    ):
        self.codes = codes or {}
        self.raise_on = raise_on
        self.stderrs = stderrs or {}
        self.calls: list[list[str]] = []

    def __call__(self, command: list[str], **kwargs):
        self.calls.append(list(command))
        joined = " ".join(command[1:])
        if self.raise_on and self.raise_on in joined:
            raise OSError(f"cannot launch: {joined}")
        code = 0
        for needle, value in self.codes.items():
            if needle in joined:
                code = value
        stderr = None
        stdout = None
        if kwargs.get("capture_output"):
            stdout = ""
            stderr = ""
            for needle, value in self.stderrs.items():
                if needle in joined:
                    stderr = value
        return subprocess.CompletedProcess(command, code, stdout=stdout, stderr=stderr)

    def popen(self, command: list[str], **kwargs):
        self.calls.append(list(command))
        joined = " ".join(command[1:])
        if self.raise_on and self.raise_on in joined:
            raise OSError(f"cannot launch: {joined}")
        code = next((value for needle, value in self.codes.items() if needle in joined), 0)
        output = next((value for needle, value in self.stderrs.items() if needle in joined), "")
        process = mock.Mock()
        process.stdout = io.StringIO(output)
        process.wait.return_value = code
        return process


def run_main(argv: list[str], runner: FakeRunner) -> tuple[int, str, str]:
    stdout, stderr = io.StringIO(), io.StringIO()
    with mock.patch("subprocess.run", runner), mock.patch("subprocess.Popen", runner.popen), mock.patch("scripts.verify.default_base", return_value=None):
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = main(argv)
    return code, stdout.getvalue(), stderr.getvalue()


def split_summary(out: str) -> tuple[dict, str]:
    """Split a --print-summary capture into (payload, final verdict line)."""
    lines = out.rstrip("\n").splitlines()
    verdict = lines[-1]
    start = lines.index("{")
    return json.loads("\n".join(lines[start:-1])), verdict


class VerifyFinalVerdictTest(unittest.TestCase):
    """Contract tests for the single aggregate final verdict (issue #252, u8).

    Evidence: docs/research/2026-10-06-cross-harness-execution-evidence.md
    section 3.7 - a piped tail masked a real failure (the consumer's exit code
    0 hid the gate's failure) and one captured block held both
    "FAILED (failures=2)" and "verification passed". The gate therefore runs
    every sub-gate to completion and always ends on exactly one aggregate
    verdict line that is the true conjunction of all sub-gate results.
    """

    def test_unit_test_output_streams_before_process_finishes_and_reports_skips(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            release = Path(directory) / "release"
            child = (
                "from pathlib import Path\nimport time\nprint('progress', flush=True)\n"
                f"while not Path({str(release)!r}).exists(): time.sleep(0.05)\n"
                "print('OK (skipped=3)', flush=True)\n"
            )
            script = (
                "import json, os, sys\n"
                "from unittest.mock import patch\n"
                "from scripts.verify import run_gates\n"
                f"command = [sys.executable, '-u', '-c', {child!r}]\n"
                "with patch('scripts.verify.commands', return_value=[('unit tests', command)]):\n"
                " print('RESULT', json.dumps(run_gates(sys.executable, environment=os.environ.copy())))\n"
            )
            process = subprocess.Popen(
                [sys.executable, "-u", "-c", script], cwd=ROOT,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
            )
            lines: queue.Queue[str] = queue.Queue()
            assert process.stdout is not None
            def read_output() -> None:
                for line in process.stdout:
                    lines.put(line)
            reader = threading.Thread(target=read_output, daemon=True)
            reader.start()
            try:
                self.assertIn("unit tests", lines.get(timeout=20))
                self.assertEqual("progress\n", lines.get(timeout=20))
                self.assertIsNone(process.poll(), "progress must arrive before the test process exits")
                release.touch()
                self.assertEqual(0, process.wait(timeout=20))
                reader.join(timeout=2)
                remaining = "".join(list(lines.queue))
                self.assertIn('"skipped": 3', remaining)
            finally:
                release.touch()
                if process.poll() is None:
                    try:
                        process.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()
                process.stdout.close()

    def test_comment_baseline_can_be_selected_or_disabled(self) -> None:
        from scripts.verify import commands
        with_base = dict(commands(sys.executable, "abc123"))["source comment ratchet"]
        without_base = dict(commands(sys.executable))["source comment ratchet"]
        self.assertEqual(["--base", "abc123"], with_base[-2:])
        self.assertNotIn("--base", without_base)

    def test_main_uses_default_base_and_honors_explicit_override(self) -> None:
        for args, expected in (([], "merge-base"), (["--base", "chosen"], "chosen"), (["--no-base"], None)):
            with self.subTest(args=args), mock.patch.dict(os.environ, {"CI": ""}), \
                    mock.patch("scripts.verify.default_base", return_value="merge-base"), \
                    mock.patch("scripts.verify.run_gates", return_value=[]) as run, \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(0, main(args))
                self.assertEqual(expected, run.call_args.kwargs["base"])

    def test_selected_base_rejects_comment_baseline_growth(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "scripts").mkdir()
            (root / "sample.py").write_text("value = 1\n", encoding="utf-8")
            (root / "scripts/comment-baseline.json").write_text("{}\n", encoding="utf-8")
            (root / "scripts/check_comments.py").write_bytes((ROOT / "scripts/check_comments.py").read_bytes())
            (root / "scripts/check_repository.py").write_bytes((ROOT / "scripts/check_repository.py").read_bytes())
            git = ["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                   "-c", "commit.gpgsign=false", "-c", f"core.hooksPath={root / 'no-hooks'}"]
            subprocess.run(git + ["init", "-q", str(root)], check=True)
            subprocess.run(git + ["add", "."], cwd=root, check=True)
            subprocess.run(git + ["commit", "-qm", "baseline"], cwd=root, check=True)
            subprocess.run(git + ["update-ref", "refs/remotes/origin/main", "HEAD"], cwd=root, check=True)
            comment = "# newly added comment"
            (root / "sample.py").write_text(comment + "\nvalue = 1\n", encoding="utf-8")
            digest = hashlib.sha256(comment.encode()).hexdigest()
            (root / "scripts/comment-baseline.json").write_text(json.dumps({"sample.py": [digest]}), encoding="utf-8")
            stdout, stderr = io.StringIO(), io.StringIO()
            real_run = subprocess.run

            def run_and_relay(*args, **kwargs):
                if kwargs.pop("capture_output", False):
                    kwargs["stderr"] = subprocess.PIPE
                kwargs.setdefault("stdout", subprocess.PIPE)
                kwargs.setdefault("stderr", subprocess.PIPE)
                kwargs.setdefault("text", True)
                kwargs.setdefault("encoding", "utf-8")
                kwargs.setdefault("check", False)
                completed = real_run(*args, **kwargs)
                relayed = (completed.stdout or "") + (completed.stderr or "")
                if relayed:
                    stdout.write(relayed)
                return completed

            with mock.patch.dict(os.environ, {"CI": ""}), \
                    mock.patch("scripts.verify.ROOT", root), \
                    mock.patch(
                        "scripts.verify.commands",
                        side_effect=lambda python, base=None: [
                            entry for entry in commands(python, base)
                            if entry[0] == "source comment ratchet"
                        ],
                    ), \
                    mock.patch("scripts.verify.subprocess.run", side_effect=run_and_relay), \
                    contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                code = main([])
            output = stdout.getvalue()
            self.assertEqual(1, code)
            self.assertIn("comment baseline grew by 1 occurrence(s)", output)
            lines = output.rstrip("\n").splitlines()
            self.assertEqual(1, sum(1 for line in lines if line.startswith("verification ")))
            self.assertEqual(
                "verification FAILED (1 of 1 gates failed: source comment ratchet)", lines[-1]
            )
            self.assertEqual(1, len(stderr.getvalue().strip().splitlines()))

    def test_benchmarks_only_runs_every_suite_in_full_gate_order_and_stays_red(self) -> None:
        runner = FakeRunner(codes={"super-repo-pedant/benchmark.py": 4, "super-ink-scale/benchmark.py": 6})
        code, out, err = run_main(["--benchmarks-only", "--print-summary"], runner)
        expected = [
            (label, command) for label, command in commands(sys.executable)
            if command[1].startswith("benchmarks/")
        ]
        self.assertEqual([command for _, command in expected], runner.calls)
        report, verdict = split_summary(out)
        self.assertEqual([label for label, _ in expected], [gate["label"] for gate in report["gates"]])
        self.assertEqual(4, code)
        self.assertEqual([expected[0][0], expected[-1][0]], report["failed_gates"])
        self.assertIn(expected[0][0], err)
        self.assertIn(expected[-1][0], err)
        self.assertEqual("azhou-hub.benchmark-verify-summary.v1", report["schema"])
        self.assertTrue(verdict.startswith("benchmark verification FAILED"))

    def test_package_verification_is_registered_as_a_gate(self) -> None:
        self.assertIn(
            (
                "package manifests and POSIX lifecycle suites",
                [sys.executable, "scripts/verify_packages.py"],
            ),
            commands(sys.executable),
        )

    def test_super_arch_doc_benchmark_is_registered_as_a_gate(self) -> None:
        self.assertIn(
            (
                "super-arch-doc benchmark",
                [sys.executable, "benchmarks/super-arch-doc/run_case.py"],
            ),
            commands(sys.executable),
        )

    def test_all_eighteen_skill_benchmark_suites_are_registered_as_gates(self) -> None:
        registered = {tuple(command[1:]) for _, command in commands(sys.executable)}
        expected = {
            ("benchmarks/super-repo-pedant/benchmark.py", "check"),
            ("benchmarks/super-excalidraw-diagram/ordinary-model-floor/benchmark.py", "check"),
            ("benchmarks/super-session-insights/benchmark.py", "check"),
            ("benchmarks/super-arch-doc/run_case.py",),
            ("benchmarks/foundation-cli/benchmark.py", "check"),
            ("benchmarks/super-brainstorming/benchmark.py", "check"),
            ("benchmarks/super-frontend-design/benchmark.py", "check"),
            ("benchmarks/super-ask-azhou/benchmark.py", "check"),
            ("benchmarks/super-archify/benchmark.py", "check"),
            ("benchmarks/super-diagram-design/benchmark.py", "check"),
            ("benchmarks/super-asd-ste100/benchmark.py", "check"),
            ("benchmarks/super-eli5/benchmark.py", "check"),
            ("benchmarks/super-rederive/benchmark.py", "check"),
            ("benchmarks/super-gh-axi/benchmark.py", "check"),
            ("benchmarks/super-imagegen/benchmark.py", "check"),
            ("benchmarks/super-lavish/benchmark.py", "check"),
            ("benchmarks/super-i-have-adhd/benchmark.py", "check"),
            ("benchmarks/super-margin-sieve/benchmark.py", "check"),
            ("benchmarks/super-agent-cast/benchmark.py", "check"),
            ("benchmarks/super-makers-mark/benchmark.py", "check"),
            ("benchmarks/super-sounding-line/benchmark.py", "check"),
            ("benchmarks/super-ink-scale/benchmark.py", "check"),
        }
        self.assertTrue(expected.issubset(registered))

    def test_green_run_ends_with_single_pass_verdict(self) -> None:
        runner = FakeRunner()
        code, out, err = run_main([], runner)
        self.assertEqual(0, code)
        self.assertEqual("", err)
        lines = out.strip().splitlines()
        self.assertEqual("verification passed", lines[-1])
        self.assertEqual(1, sum(1 for line in lines if line == "verification passed"))
        for line in lines:
            self.assertIsNone(FAILURE_PATTERN.search(line), line)
        self.assertEqual(len(commands(sys.executable)), len(runner.calls))

    def test_failed_aggregate_never_prints_pass_verdict(self) -> None:
        runner = FakeRunner(codes={"unittest": 1})
        code, out, err = run_main([], runner)
        self.assertEqual(1, code)
        lines = out.strip().splitlines()
        self.assertEqual(
            f"verification FAILED (1 of {GATE_COUNT} gates failed: unit tests)", lines[-1]
        )
        self.assertNotIn("verification passed", out)
        self.assertEqual(
            {"FAILED: unit tests (exit 1)"},
            {line for line in err.splitlines() if line.startswith("FAILED:")},
        )
        self.assertEqual(len(commands(sys.executable)), len(runner.calls))

    def test_failed_gate_reports_a_runnable_command_before_the_verdict(self) -> None:
        interpreter = str(ROOT / "python with spaces")
        code, out, _ = run_main(["--python", interpreter], FakeRunner(codes={"unittest": 1}))
        command = [interpreter, "-m", "scripts.run_unittest", "discover", "-s", "tests"]
        expected = rerun_command(command)
        self.assertEqual(1, code)
        self.assertIn(f"Rerun unit tests: {expected}", out)
        self.assertTrue(out.rstrip().endswith("verification FAILED (1 of " + str(GATE_COUNT) + " gates failed: unit tests)"))

    def test_powershell_rerun_hint_invokes_a_spaced_interpreter(self) -> None:
        command = ["C:\\Tools With Spaces\\python.exe", "-m", "scripts.run_unittest", "discover", "-s", "tests"]
        self.assertEqual(
            "& 'C:\\Tools With Spaces\\python.exe' -m scripts.run_unittest discover -s tests",
            powershell_command(command),
        )
        self.assertEqual(powershell_command(command), rerun_command(command, windows=True))
        self.assertEqual(
            "'C:/Tools With Spaces/python.exe' -m scripts.run_unittest",
            rerun_command(["C:/Tools With Spaces/python.exe", "-m", "scripts.run_unittest"], windows=False),
        )
        self.assertEqual("& 'cmd' /c ver", rerun_command(["cmd", "/c", "ver"], windows=True))

    def test_powershell_rerun_hints_quote_metacharacter_paths(self) -> None:
        command = ["C:\\R&D\\python.exe", "-m", "scripts.run_unittest", "discover", "-s", "tests"]
        self.assertEqual(
            "& 'C:\\R&D\\python.exe' -m scripts.run_unittest discover -s tests",
            powershell_command(command),
        )
        self.assertEqual("& 'cmd' /c 'a&b'", powershell_command(["cmd", "/c", "a&b"]))
        self.assertEqual(
            "& 'C:\\R&D\\python.exe' -m scripts.run_unittest",
            rerun_command(["C:\\R&D\\python.exe", "-m", "scripts.run_unittest"], windows=True),
        )

    def test_windows_platform_renders_the_powershell_rerun_hint(self) -> None:
        interpreter = "C:\\Tools With Spaces\\python.exe"
        command = [interpreter, "-m", "scripts.run_unittest", "discover", "-s", "tests"]
        with mock.patch("os.name", "nt"):
            code, out, _ = run_main(["--python", interpreter], FakeRunner(codes={"unittest": 1}))
        self.assertEqual(1, code)
        self.assertIn(f"Rerun unit tests: {powershell_command(command)}", out)
        self.assertTrue(out.rstrip().endswith("verification FAILED (1 of " + str(GATE_COUNT) + " gates failed: unit tests)"))

    def test_skip_count_comes_from_the_unittest_summary_line(self) -> None:
        runner = FakeRunner(stderrs={"unittest": "Ran 10 tests in 0.1s\n\nOK (skipped=1)\nfixture skipped=9\n"})
        code, out, _ = run_main(["--print-summary"], runner)
        self.assertEqual(0, code)
        payload, verdict = split_summary(out)
        self.assertEqual("verification passed", verdict)
        self.assertEqual(1, payload["skipped_tests"])
        unit_gate = next(gate for gate in payload["gates"] if gate["label"] == "unit tests")
        self.assertEqual(1, unit_gate["skipped"])

    def test_failed_summary_line_reports_skips(self) -> None:
        runner = FakeRunner(
            codes={"unittest": 1},
            stderrs={"unittest": "Ran 10 tests in 0.1s\n\nFAILED (failures=1, skipped=2)\n"},
        )
        code, out, _ = run_main(["--print-summary"], runner)
        self.assertEqual(1, code)
        payload, _ = split_summary(out)
        self.assertEqual(2, payload["skipped_tests"])

    def test_structured_unit_test_report_beats_a_trailing_fake_summary(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            suite = Path(directory) / "tests"
            suite.mkdir()
            (suite / "test_one_skip.py").write_text(
                "import atexit\nimport unittest\n\n"
                "atexit.register(lambda: print('OK (skipped=9)', flush=True))\n\n"
                "class OneSkip(unittest.TestCase):\n"
                "    def test_skipped(self) -> None:\n"
                "        self.skipTest('platform gate')\n",
                encoding="utf-8",
            )
            script = (
                "import json, os, sys\n"
                "from unittest.mock import patch\n"
                "from scripts.verify import run_gates\n"
                f"command = [sys.executable, '-m', 'scripts.run_unittest', 'discover', '-s', {str(suite)!r}]\n"
                "with patch('scripts.verify.commands', return_value=[('unit tests', command)]):\n"
                " print('RESULT ' + json.dumps(run_gates(sys.executable, environment=os.environ.copy())))\n"
            )
            process = subprocess.Popen(
                [sys.executable, "-u", "-c", script], cwd=ROOT,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
            )
            output, _ = process.communicate(timeout=120)
            self.assertEqual(0, process.returncode)
            self.assertIn("OK (skipped=9)", output)
            result_line = next(line for line in output.splitlines() if line.startswith("RESULT "))
            payload = json.loads(result_line[len("RESULT "):])
            self.assertEqual(0, payload[0]["exit_code"])
            self.assertEqual(1, payload[0]["skipped"])

    def test_caller_reported_unit_test_report_is_read_and_preserved(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            report = Path(directory) / "windows-unit-tests.json"
            suite = Path(directory) / "tests"
            suite.mkdir()
            (suite / "test_one_skip.py").write_text(
                "import unittest\n\n"
                "class OneSkip(unittest.TestCase):\n"
                "    def test_skipped(self) -> None:\n"
                "        self.skipTest('platform gate')\n",
                encoding="utf-8",
            )
            script = (
                "import json, os, sys\n"
                "from unittest.mock import patch\n"
                "from scripts.verify import run_gates\n"
                f"command = [sys.executable, '-m', 'scripts.run_unittest', 'discover', '-s', {str(suite)!r}]\n"
                "with patch('scripts.verify.commands', return_value=[('unit tests', command)]):\n"
                " environment = os.environ.copy()\n"
                f" environment['AZHOU_UNIT_TEST_REPORT'] = {str(report)!r}\n"
                " print('RESULT ' + json.dumps(run_gates(sys.executable, environment=environment)))\n"
            )
            process = subprocess.Popen(
                [sys.executable, "-u", "-c", script], cwd=ROOT,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
            )
            output, _ = process.communicate(timeout=120)
            self.assertEqual(0, process.returncode)
            result_line = next(line for line in output.splitlines() if line.startswith("RESULT "))
            payload = json.loads(result_line[len("RESULT "):])
            self.assertEqual(0, payload[0]["exit_code"])
            self.assertEqual(1, payload[0]["skipped"])
            report_data = json.loads(report.read_text(encoding="utf-8"))
            self.assertEqual("azhou-hub.unit-tests.v1", report_data["schema"])
            self.assertEqual(1, len(report_data["skipped"]))

    def test_report_reading_is_independent_of_platform_simulation(self) -> None:
        def fake_popen(command: list[str], **kwargs):
            report = kwargs["env"]["AZHOU_UNIT_TEST_REPORT"]
            with open(report, "w", encoding="utf-8") as stream:
                json.dump({"schema": "azhou-hub.unit-tests.v1", "skipped": ["a", "b", "c"]}, stream)
            process = mock.Mock()
            process.stdout = io.StringIO("Ran 9 tests in 0.0s\nOK (skipped=9)\n")
            process.wait.return_value = 0
            return process

        with mock.patch("os.name", "nt"), \
                mock.patch("subprocess.Popen", fake_popen), \
                mock.patch(
                    "scripts.verify.commands",
                    return_value=[("unit tests", ["python", "-m", "scripts.run_unittest"])],
                ):
            with contextlib.redirect_stdout(io.StringIO()):
                results = run_gates(sys.executable, environment=os.environ.copy())
        self.assertEqual(0, results[0]["exit_code"])
        self.assertEqual(
            3,
            results[0]["skipped"],
            "the structured report must beat the trailing fake summary",
        )

    def test_relative_report_path_binds_parent_and_child_to_one_absolute_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            caller_dir = Path(directory)
            report_name = "caller-unit-tests.json"
            suite = caller_dir / "tests"
            suite.mkdir()
            (suite / "test_one_skip.py").write_text(
                "import unittest\n\n"
                "class OneSkip(unittest.TestCase):\n"
                "    def test_skipped(self) -> None:\n"
                "        self.skipTest('platform gate')\n",
                encoding="utf-8",
            )
            script = (
                "import json, os, sys\n"
                "from unittest.mock import patch\n"
                "from scripts.verify import run_gates\n"
                f"os.chdir({str(caller_dir)!r})\n"
                f"command = [sys.executable, '-m', 'scripts.run_unittest', 'discover', '-s', {str(suite)!r}]\n"
                "with patch('scripts.verify.commands', return_value=[('unit tests', command)]):\n"
                " environment = os.environ.copy()\n"
                f" environment['AZHOU_UNIT_TEST_REPORT'] = {report_name!r}\n"
                " print('RESULT ' + json.dumps(run_gates(sys.executable, environment=environment)))\n"
            )
            process = subprocess.Popen(
                [sys.executable, "-u", "-c", script], cwd=ROOT,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
            )
            output, _ = process.communicate(timeout=120)
            self.assertEqual(0, process.returncode)
            result_line = next(line for line in output.splitlines() if line.startswith("RESULT "))
            payload = json.loads(result_line[len("RESULT "):])
            self.assertEqual(0, payload[0]["exit_code"])
            self.assertEqual(1, payload[0]["skipped"])
            self.assertTrue(
                (caller_dir / report_name).is_file(),
                "the child must write the caller's absolute report path",
            )
            self.assertFalse(
                (ROOT / report_name).exists(),
                "the child must not reinterpret the report path against the repo root",
            )

    def test_stale_caller_report_is_not_consumed_when_child_exits_early(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            report = Path(directory) / "stale-report.json"
            report.write_text(
                json.dumps({"schema": "azhou-hub.unit-tests.v1", "skipped": ["stale"]}),
                encoding="utf-8",
            )

            def early_exit_popen(command: list[str], **kwargs):
                process = mock.Mock()
                process.stdout = io.StringIO("Ran 5 tests in 0.0s\nOK (skipped=5)\n")
                process.wait.return_value = 0
                return process

            with mock.patch("subprocess.Popen", early_exit_popen), \
                    mock.patch(
                        "scripts.verify.commands",
                        return_value=[("unit tests", ["python", "-m", "scripts.run_unittest"])],
                    ):
                environment = os.environ.copy()
                environment["AZHOU_UNIT_TEST_REPORT"] = str(report)
                with contextlib.redirect_stdout(io.StringIO()):
                    results = run_gates(sys.executable, environment=environment)
            self.assertEqual(0, results[0]["exit_code"])
            self.assertEqual(
                5,
                results[0]["skipped"],
                "the stale report must not override this run's child output",
            )

    def test_identical_consecutive_reports_are_both_consumed(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            report = Path(directory) / "repeat-unit-tests.json"
            payload = json.dumps({"schema": "azhou-hub.unit-tests.v1", "skipped": ["only"]})

            def rewriting_popen(command: list[str], **kwargs):
                with open(kwargs["env"]["AZHOU_UNIT_TEST_REPORT"], "w", encoding="utf-8") as stream:
                    stream.write(payload)
                process = mock.Mock()
                process.stdout = io.StringIO("Ran 1 test in 0.0s\nOK (skipped=9)\n")
                process.wait.return_value = 0
                return process

            environment = os.environ.copy()
            environment["AZHOU_UNIT_TEST_REPORT"] = str(report)
            for round_number in (1, 2):
                with self.subTest(round=round_number), \
                        mock.patch("subprocess.Popen", rewriting_popen), \
                        contextlib.redirect_stdout(io.StringIO()):
                    exit_code, skipped = _run_unit_tests_gate(["python", "-m", "scripts.run_unittest"], environment)
                self.assertEqual(0, exit_code)
                self.assertEqual(
                    1,
                    skipped,
                    "a byte-identical report written by this round must still be consumed",
                )
            self.assertEqual(1, len(json.loads(report.read_text(encoding="utf-8"))["skipped"]))

    def test_report_delivery_failure_reports_path_error_and_keeps_skips(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "report-dir"
            target.mkdir()

            def writing_popen(command: list[str], **kwargs):
                with open(kwargs["env"]["AZHOU_UNIT_TEST_REPORT"], "w", encoding="utf-8") as stream:
                    json.dump({"schema": "azhou-hub.unit-tests.v1", "skipped": ["a", "b"]}, stream)
                process = mock.Mock()
                process.stdout = io.StringIO("Ran 2 tests in 0.0s\nOK (skipped=9)\n")
                process.wait.return_value = 0
                return process

            environment = os.environ.copy()
            environment["AZHOU_UNIT_TEST_REPORT"] = str(target)
            stdout, stderr = io.StringIO(), io.StringIO()
            with mock.patch("subprocess.Popen", writing_popen), \
                    contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                exit_code, skipped = _run_unit_tests_gate(
                    ["python", "-m", "scripts.run_unittest"], environment
                )
            self.assertEqual(LAUNCH_FAILURE_EXIT, exit_code)
            self.assertEqual(
                2,
                skipped,
                "this round's structured skip count must survive a delivery failure",
            )
            try:
                with open(target, "wb"):
                    pass
            except OSError as delivery_error:
                expected_error = str(delivery_error)
            else:
                self.fail("the directory target must refuse report delivery on this platform")
            message = stderr.getvalue()
            self.assertIn(str(target), message)
            self.assertIn(expected_error, message)

    @unittest.skipUnless(os.name == "posix", "path-resolution symlinks are POSIX-only")
    def test_report_delivery_through_symlinked_directory_keeps_dot_dot_components(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            caller_dir = Path(directory)
            (caller_dir / "real" / "sub").mkdir(parents=True)
            os.symlink(caller_dir / "real" / "sub", caller_dir / "link")
            expected_report = caller_dir / "real" / "unit-tests.json"

            def writing_popen(command: list[str], **kwargs):
                with open(kwargs["env"]["AZHOU_UNIT_TEST_REPORT"], "w", encoding="utf-8") as stream:
                    json.dump({"schema": "azhou-hub.unit-tests.v1", "skipped": ["a"]}, stream)
                process = mock.Mock()
                process.stdout = io.StringIO("Ran 1 test in 0.0s\nOK (skipped=1)\n")
                process.wait.return_value = 0
                return process

            environment = os.environ.copy()
            environment["AZHOU_UNIT_TEST_REPORT"] = "link/../unit-tests.json"
            previous_cwd = os.getcwd()
            os.chdir(caller_dir)
            try:
                with mock.patch("subprocess.Popen", writing_popen), \
                        contextlib.redirect_stdout(io.StringIO()):
                    exit_code, skipped = _run_unit_tests_gate(["python", "-m", "scripts.run_unittest"], environment)
            finally:
                os.chdir(previous_cwd)
            self.assertEqual(0, exit_code)
            self.assertEqual(1, skipped)
            self.assertTrue(
                expected_report.is_file(),
                "the report must follow the symlinked directory before the dot-dot component",
            )
            self.assertFalse(
                (caller_dir / "unit-tests.json").exists(),
                "the dot-dot component must not be collapsed against the caller directory",
            )

    def test_colored_summary_line_is_parsed_for_the_skip_count(self) -> None:
        runner = FakeRunner(stderrs={"unittest": "Ran 10 tests in 0.1s\n\n\x1b[32mOK (skipped=4)\x1b[0m"})
        code, out, _ = run_main(["--print-summary"], runner)
        self.assertEqual(0, code)
        payload, verdict = split_summary(out)
        self.assertEqual("verification passed", verdict)
        self.assertEqual(4, payload["skipped_tests"])
        unit_gate = next(gate for gate in payload["gates"] if gate["label"] == "unit tests")
        self.assertEqual(4, unit_gate["skipped"])

    def test_unencodable_stream_output_preserves_the_final_verdict(self) -> None:
        raw = io.BytesIO()
        stream = io.TextIOWrapper(raw, encoding="cp1252", errors="strict")
        runner = FakeRunner(stderrs={"unittest": "probe: \ufffd\nRan 1 test in 0.0s\n\nOK (skipped=1)\n"})
        with mock.patch("subprocess.run", runner), mock.patch("subprocess.Popen", runner.popen), \
                mock.patch("scripts.verify.default_base", return_value=None), \
                contextlib.redirect_stdout(stream):
            code = main(["--no-base"])
        stream.flush()
        captured = raw.getvalue().decode("cp1252")
        self.assertEqual(0, code)
        self.assertIn("probe: ?", captured)
        self.assertIn("NOTE: 1 test(s) skipped on " + sys.platform, captured)
        self.assertEqual("verification passed", captured.rstrip("\n").splitlines()[-1])
        self.assertEqual(1, sum(1 for line in captured.splitlines() if line == "verification passed"))

    def test_cp1252_redirect_survives_a_non_ascii_interpreter_in_rerun_hints(self) -> None:
        raw = io.BytesIO()
        stream = io.TextIOWrapper(raw, encoding="cp1252", errors="strict")
        runner = FakeRunner(codes={"": 127})
        interpreter = "/tmp/中文解释器/python"
        command = [interpreter, "-m", "scripts.run_unittest", "discover", "-s", "tests"]
        with mock.patch("subprocess.run", runner), mock.patch("subprocess.Popen", runner.popen), \
                mock.patch("scripts.verify.default_base", return_value=None), \
                contextlib.redirect_stdout(stream):
            code = main(["--no-base", "--python", interpreter])
        stream.flush()
        captured = raw.getvalue().decode("cp1252")
        labels = ", ".join(label for label, _ in commands(sys.executable))
        self.assertEqual(127, code)
        self.assertNotIn("Rerun unit tests: ", captured)
        self.assertNotIn("?", captured)
        hints = [line for line in captured.splitlines() if line.startswith("Rerun lossless base64 unit tests: ")]
        self.assertEqual(1, len(hints))
        argv = [os.fsdecode(part) for part in base64.b64decode(hints[0].split(": ", 1)[1]).split(b"\0")]
        self.assertEqual(command, argv)
        decode_lines = [line for line in captured.splitlines() if line.startswith("Rerun decode+run unit tests: ")]
        self.assertEqual(1, len(decode_lines))
        self.assertTrue(decode_lines[0].isascii())
        self.assertEqual(
            f"verification FAILED ({GATE_COUNT} of {GATE_COUNT} gates failed: {labels})",
            captured.rstrip("\n").splitlines()[-1],
        )
        self.assertNotIn("verification passed", captured)

    def test_encoded_rerun_hint_restores_arguments_and_exit_status(self) -> None:
        child = "import sys\nsys.exit(3)\n"
        script = (
            "import io, sys\n"
            "from unittest.mock import patch\n"
            "from scripts.verify import main\n"
            "sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='cp1252', errors='strict')\n"
            f"command = [sys.executable, '-c', {child!r}, '/tmp/中文/arg']\n"
            "with patch('scripts.verify.commands', return_value=[('probe gate', command)]), "
            "patch('scripts.verify.default_base', return_value=None):\n"
            " code = main(['--no-base'])\n"
            " print('RESULT', ascii(code), flush=True)\n"
        )
        process = subprocess.Popen(
            [sys.executable, "-u", "-c", script], cwd=ROOT,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
        )
        output, _ = process.communicate(timeout=120)
        self.assertEqual(0, process.returncode)
        result_line = next(line for line in output.splitlines() if line.startswith("RESULT "))
        self.assertEqual("3", result_line.split(" ", 1)[1])
        hint = next(line for line in output.splitlines() if line.startswith("Rerun lossless base64 probe gate: "))
        argv = [os.fsdecode(part) for part in base64.b64decode(hint.split(": ", 1)[1]).split(b"\0")]
        self.assertEqual([sys.executable, "-c", child, "/tmp/中文/arg"], argv)
        decode_line = next(line for line in output.splitlines() if line.startswith("Rerun decode+run probe gate: "))
        self.assertTrue(decode_line.isascii())
        rerun_text = decode_line.split(": ", 1)[1]
        if os.name == "nt":
            rerun_result = subprocess.run(
                ["powershell", "-NoProfile", "-Command", rerun_text + "; exit $LASTEXITCODE"],
                capture_output=True, text=True, encoding="utf-8", check=False,
            )
        else:
            rerun_result = subprocess.run(
                rerun_text, shell=True, capture_output=True, text=True, encoding="utf-8", check=False,
            )
        self.assertEqual(3, rerun_result.returncode)

    @unittest.skipUnless(os.name == "posix", "surrogateescape filesystem decoding is POSIX-only")
    def test_surrogate_escaped_argument_keeps_verdict_and_roundtrips(self) -> None:
        raw = io.BytesIO()
        stream = io.TextIOWrapper(raw, encoding="utf-8", errors="strict")
        runner = FakeRunner(codes={"unittest": 1})
        interpreter = os.fsdecode(b"/tmp/bad\xff/python")
        command = [interpreter, "-m", "scripts.run_unittest", "discover", "-s", "tests"]
        with mock.patch("subprocess.run", runner), mock.patch("subprocess.Popen", runner.popen), \
                mock.patch("scripts.verify.default_base", return_value=None), \
                contextlib.redirect_stdout(stream):
            code = main(["--no-base", "--python", interpreter])
        stream.flush()
        captured = raw.getvalue().decode("utf-8")
        self.assertEqual(1, code)
        hint = next(line for line in captured.splitlines() if line.startswith("Rerun lossless base64 unit tests: "))
        argv = [os.fsdecode(part) for part in base64.b64decode(hint.split(": ", 1)[1]).split(b"\0")]
        self.assertEqual(command, argv)
        decode_line = next(line for line in captured.splitlines() if line.startswith("Rerun decode+run unit tests: "))
        self.assertTrue(decode_line.isascii())
        self.assertEqual(
            f"verification FAILED (1 of {GATE_COUNT} gates failed: unit tests)",
            captured.rstrip("\n").splitlines()[-1],
        )
        self.assertNotIn("verification passed", captured)

    def test_multiple_failures_aggregate_into_one_line(self) -> None:
        runner = FakeRunner(codes={"unittest": 2, "excalidraw": 3})
        code, out, err = run_main([], runner)
        self.assertEqual(2, code, "exit code is the first failing gate's code")
        lines = out.strip().splitlines()
        self.assertEqual(
            f"verification FAILED (2 of {GATE_COUNT} gates failed: unit tests, excalidraw benchmark wiring)",
            lines[-1],
        )
        self.assertEqual(1, sum(1 for line in lines if "verification FAILED" in line))
        self.assertNotIn("verification passed", out)
        self.assertEqual(
            {"FAILED: unit tests (exit 2)", "FAILED: excalidraw benchmark wiring (exit 3)"},
            {line for line in err.splitlines() if line.startswith("FAILED:")},
        )

    def test_launch_failure_counts_as_failed_gate(self) -> None:
        runner = FakeRunner(raise_on="check_repository.py")
        code, out, err = run_main([], runner)
        self.assertEqual(127, code)
        lines = out.strip().splitlines()
        self.assertEqual(
            f"verification FAILED (1 of {GATE_COUNT} gates failed: repository policy)", lines[-1]
        )
        self.assertNotIn("verification passed", out)
        self.assertIn("FAILED: repository policy (exit 127)", err)

    def test_print_summary_keeps_verdict_as_last_line(self) -> None:
        runner = FakeRunner()
        code, out, _ = run_main(["--print-summary"], runner)
        self.assertEqual(0, code)
        payload, verdict = split_summary(out)
        self.assertEqual("verification passed", verdict)
        self.assertEqual(SUMMARY_SCHEMA, payload["schema"])
        self.assertEqual("passed", payload["verdict"])
        self.assertEqual(0, payload["exit_code"])
        self.assertEqual([], payload["failed_gates"])
        self.assertEqual(len(commands(sys.executable)), len(payload["gates"]))
        for gate in payload["gates"]:
            self.assertEqual("passed", gate["status"])

    def test_print_summary_reports_failed_gates(self) -> None:
        runner = FakeRunner(codes={"super-repo-pedant": 4})
        code, out, err = run_main(["--print-summary"], runner)
        self.assertEqual(4, code)
        payload, verdict = split_summary(out)
        self.assertEqual(
            f"verification FAILED (1 of {GATE_COUNT} gates failed: super-repo-pedant benchmark)",
            verdict,
        )
        self.assertEqual("failed", payload["verdict"])
        self.assertEqual(4, payload["exit_code"])
        self.assertEqual(["super-repo-pedant benchmark"], payload["failed_gates"])
        failed_entry = next(
            gate for gate in payload["gates"] if gate["label"] == "super-repo-pedant benchmark"
        )
        self.assertEqual(4, failed_entry["exit_code"])
        self.assertEqual("failed", failed_entry["status"])
        passed_entry = next(gate for gate in payload["gates"] if gate["label"] == "unit tests")
        self.assertEqual(0, passed_entry["exit_code"])
        self.assertEqual("passed", passed_entry["status"])
        self.assertIn("FAILED: super-repo-pedant benchmark (exit 4)", err)

    def test_gate_failure_selection_ignores_interpreter_path(self) -> None:
        for keyword, expected in (
            ("super-repo-pedant", "super-repo-pedant benchmark"),
            ("unittest", "unit tests"),
            ("excalidraw", "excalidraw benchmark wiring"),
        ):
            with self.subTest(keyword=keyword):
                runner = FakeRunner(codes={keyword: 4})
                code, out, _ = run_main(
                    ["--python", f"/tmp/{keyword}/python", "--print-summary"], runner
                )
                payload, _ = split_summary(out)
                self.assertEqual(4, code)
                self.assertEqual([expected], payload["failed_gates"])

    def test_green_summary_lines_match_no_failure_pattern(self) -> None:
        """A green capture carrying the JSON summary stays validator-clean."""
        results = [
            {"label": label, "command": " ".join(command), "exit_code": 0}
            for label, command in commands(sys.executable)
        ]
        rendered = json.dumps(summary_payload(results), indent=2).splitlines()
        rendered.append("verification passed")
        for line in rendered:
            self.assertIsNone(FAILURE_PATTERN.search(line), line)

    def test_green_capture_satisfies_the_gate_report_validator(self) -> None:
        """The super-azhou-verify validator must stay green on the new default output."""
        runner = FakeRunner()
        code, out, err = run_main([], runner)
        self.assertEqual(0, code)
        result = subprocess.run(
            [sys.executable, str(VALIDATOR), "--exit-code", str(code)],
            input=out + err,
            capture_output=True,
            text=True, encoding="utf-8",
            check=False,
        )
        self.assertEqual(0, result.returncode, result.stdout)
        self.assertIn("verdict: green", result.stdout)

    def test_red_capture_with_child_failure_lines_stays_red(self) -> None:
        """The historically observed contradiction shape (a child unittest
        failure summary next to the gate's verdict) stays red for the
        validator, and the gate's own last line is the aggregate verdict
        instead of a pass claim."""
        runner = FakeRunner(codes={"unittest": 1})
        code, out, err = run_main([], runner)
        self.assertEqual(1, code)
        self.assertNotIn("verification passed", out)
        merged = "OK (476 tests)\nFAILED (failures=1)\n" + out + err
        result = subprocess.run(
            [sys.executable, str(VALIDATOR), "--exit-code", str(code)],
            input=merged,
            capture_output=True,
            text=True, encoding="utf-8",
            check=False,
        )
        self.assertEqual(1, result.returncode)
        self.assertIn("verdict: red", result.stdout)
        self.assertIn("failure verdict line: FAILED (failures=1)", result.stdout)

    def test_skipped_unit_tests_are_surfaced_in_summary_and_note(self) -> None:
        runner = FakeRunner(stderrs={"unittest": "Ran 10 tests in 0.1s\n\nOK (skipped=2)\n"})
        code, out, err = run_main(["--print-summary"], runner)
        self.assertEqual(0, code)
        payload, verdict = split_summary(out)
        self.assertEqual("verification passed", verdict)
        self.assertEqual(2, payload["skipped_tests"])
        unit_gate = next(gate for gate in payload["gates"] if gate["label"] == "unit tests")
        self.assertEqual(2, unit_gate["skipped"])
        note_line = f"NOTE: 2 test(s) skipped on {sys.platform}"
        lines = out.strip().splitlines()
        self.assertIn(note_line, lines)
        self.assertEqual("verification passed", lines[-1])
        plain_code, plain_out, _ = run_main([], FakeRunner(stderrs={"unittest": "Ran 10 tests in 0.1s\n\nOK (skipped=2)\n"}))
        self.assertEqual(0, plain_code)
        self.assertEqual([note_line, "verification passed"], plain_out.strip().splitlines()[-2:])
        result = subprocess.run(
            [sys.executable, str(VALIDATOR), "--exit-code", str(code)],
            input=err + out,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        self.assertEqual(0, result.returncode, result.stdout)
        self.assertIn("verdict: green", result.stdout)
        self.assertIn(f"skipped: {note_line}", result.stdout)

    def test_zero_skipped_unit_tests_emit_no_skip_note(self) -> None:
        runner = FakeRunner(stderrs={"unittest": "Ran 10 tests in 0.1s\n\nOK\n"})
        code, out, _ = run_main(["--print-summary"], runner)
        self.assertEqual(0, code)
        payload, verdict = split_summary(out)
        self.assertEqual("verification passed", verdict)
        self.assertEqual(0, payload["skipped_tests"])
        self.assertNotIn("test(s) skipped", out)


if __name__ == "__main__":
    unittest.main()
