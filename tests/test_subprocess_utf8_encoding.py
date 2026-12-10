from __future__ import annotations

import ast
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCANNED_PREFIXES = ("tests/", "benchmarks/", "scripts/", "skills/", "packages/")
EXCLUDED_PREFIXES = ("packages/pstack-agent-harness/",)
SUBPROCESS_FUNCS = frozenset({"run", "Popen", "check_output", "check_call"})


def _is_true_constant(node: ast.AST | None) -> bool:
    return isinstance(node, ast.Constant) and node.value is True


def find_unencoded_subprocess_text_calls(source: str, filename: str = "<string>") -> list[tuple[int, str]]:
    tree = ast.parse(source, filename=filename)
    hits: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func_name = ""
        if isinstance(node.func, ast.Attribute) and node.func.attr in SUBPROCESS_FUNCS:
            func_name = node.func.attr
        elif isinstance(node.func, ast.Name) and node.func.id in SUBPROCESS_FUNCS:
            func_name = node.func.id
        if not func_name:
            continue
        keywords = {kw.arg: kw.value for kw in node.keywords if kw.arg}
        is_text_mode = _is_true_constant(keywords.get("text")) or _is_true_constant(
            keywords.get("universal_newlines")
        )
        if is_text_mode and "encoding" not in keywords:
            hits.append((node.lineno, func_name))
    return sorted(hits)


class SubprocessUtf8EncodingSweepTest(unittest.TestCase):
    def test_tracked_python_subprocess_text_pipes_specify_encoding(self) -> None:
        tracked = subprocess.check_output(
            ["git", "ls-files", "*.py"],
            cwd=ROOT,
            text=True,
            encoding="utf-8",
        ).splitlines()
        violations: list[str] = []
        for rel in tracked:
            if not rel.startswith(SCANNED_PREFIXES) or rel.startswith(EXCLUDED_PREFIXES):
                continue
            source = (ROOT / rel).read_text(encoding="utf-8")
            for lineno, func_name in find_unencoded_subprocess_text_calls(source, rel):
                violations.append(f"{rel}:{lineno}: subprocess.{func_name}(text=True) missing encoding=")
        self.assertEqual([], violations, "\n".join(violations))

    def test_detector_flags_missing_encoding_and_allows_explicit_utf8(self) -> None:
        sample = (
            "import subprocess\n"
            "subprocess.run(['echo', 'ok'], text=True)\n"
            "subprocess.Popen(['echo', 'ok'], universal_newlines=True)\n"
            "subprocess.run(['echo', 'ok'], text=True, encoding='utf-8')\n"
            "subprocess.run(['echo', 'ok'])\n"
        )
        self.assertEqual(
            [(2, "run"), (3, "Popen")],
            find_unencoded_subprocess_text_calls(sample, "sample.py"),
        )


if __name__ == "__main__":
    unittest.main()
