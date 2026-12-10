from __future__ import annotations

import importlib.util
import io
from contextlib import redirect_stdout
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skills" / "super-arch-doc" / "scripts" / "verify_doc.py"
SPEC = importlib.util.spec_from_file_location("arch_doc_verify", SCRIPT)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def _run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )


class ArchDocVerifyTest(unittest.TestCase):
    def test_consecutive_blank_lines_fail_outside_fences_only(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            bad = root / "bad.md"
            bad.write_text("# Doc\n\n\n\nBody\n", encoding="utf-8")
            bad_res = _run_cli(str(bad))
            self.assertEqual(1, bad_res.returncode, bad_res.stdout)
            self.assertIn("consecutive 3+ blank lines", bad_res.stdout)

            ok = root / "ok.md"
            ok.write_text("# Doc\n\n```text\n\n\n\n```\n\nBody\n", encoding="utf-8")
            ok_res = _run_cli(str(ok))
            self.assertEqual(0, ok_res.returncode, ok_res.stdout + ok_res.stderr)

    def test_trace_flags_fail_closed_on_missing_or_empty_inputs(self) -> None:
        doc_body = (
            "# Arch\n\n"
            "| 功能 | PRD | 模块 | 详细设计 |\n"
            "|---|---|---|---|\n"
            "| F01 | PRD-F01 | api | DETAIL-001 |\n"
        )
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            doc = root / "arch.md"
            doc.write_text(doc_body, encoding="utf-8")

            missing_prd = _run_cli(str(doc), "--trace-prd", str(root / "missing.md"))
            self.assertEqual(1, missing_prd.returncode)
            self.assertIn("PRD 文件不存在", missing_prd.stdout)

            empty_prd = root / "empty-prd.md"
            empty_prd.write_text("", encoding="utf-8")
            empty_prd_res = _run_cli(str(doc), "--trace-prd", str(empty_prd))
            self.assertEqual(1, empty_prd_res.returncode)
            self.assertIn("PRD 缺少锚点 PRD-F01", empty_prd_res.stdout)

            empty_dir = root / "empty-details"
            empty_dir.mkdir()
            empty_dir_res = _run_cli(str(doc), "--trace-detail-dir", str(empty_dir))
            self.assertEqual(1, empty_dir_res.returncode)
            self.assertIn("DETAIL 文件缺失: DETAIL-001", empty_dir_res.stdout)

            missing_dir = _run_cli(str(doc), "--trace-detail-dir", str(root / "no-dir"))
            self.assertEqual(1, missing_dir.returncode)
            self.assertIn("DETAIL 目录不存在", missing_dir.stdout)

            valid_prd = root / "prd.md"
            valid_prd.write_text("## PRD-F01\n", encoding="utf-8")
            (empty_dir / "DETAIL-001-api.md").write_text("# Detail\n", encoding="utf-8")
            good = _run_cli(
                str(doc),
                "--trace-prd",
                str(valid_prd),
                "--trace-detail-dir",
                str(empty_dir),
            )
            self.assertEqual(0, good.returncode, good.stdout + good.stderr)

    def test_plantuml_cli_uses_java_jar_fallback_and_named_startuml_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            doc = Path(directory) / "arch.md"
            doc.write_text(
                "# Arch\n\n```plantuml\n@startuml arch_overview\nAlice -> Bob: hello\n@enduml\n```\n",
                encoding="utf-8",
            )
            calls: list[list[str]] = []

            def fake_which(name: str) -> str | None:
                return {
                    "plantuml": None,
                    "plantuml.jar": "/opt/plantuml/plantuml.jar",
                    "java": "/usr/bin/java",
                }.get(name)

            def fake_run(cmd: list[str], capture_output: bool = False) -> subprocess.CompletedProcess[bytes]:
                calls.append(list(cmd))
                return subprocess.CompletedProcess(cmd, 0, b"", b"")

            out = io.StringIO()
            with mock.patch.object(sys, "argv", ["verify_doc.py", str(doc), "--plantuml-cli"]), \
                 mock.patch.object(shutil, "which", side_effect=fake_which), \
                 mock.patch.object(subprocess, "run", side_effect=fake_run), \
                 redirect_stdout(out):
                rc = MODULE.main()

            self.assertEqual(0, rc, out.getvalue())
            self.assertEqual(1, len(calls))
            self.assertEqual(
                ["/usr/bin/java", "-jar", "/opt/plantuml/plantuml.jar", "-failfast2", "-tpng"],
                calls[0][:5],
            )


if __name__ == "__main__":
    unittest.main()
