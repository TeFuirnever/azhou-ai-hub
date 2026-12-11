import subprocess
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class CiChangedPathsTest(unittest.TestCase):
    def classify(self, paths: bytes) -> str:
        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "classify_ci_paths.py")],
            input=paths, capture_output=True, check=True,
        )
        return result.stdout.decode("ascii").strip()

    def test_only_repository_documentation_takes_fast_lane(self):
        self.assertEqual("true", self.classify(
            b"README.md\0README.zh-CN.md\0docs/guides/start.md\0evidence/receipt.md\0"
        ))

    def test_runtime_instructions_and_code_require_windows(self):
        for path in (
            b"AGENTS.md", b"CLAUDE.md", b"skills/super-ask-azhou/SKILL.md",
            b"skills/super-repo-pedant/references/brand-layer.md",
            b"packages/pstack-agent-harness/harness/pstack/codex/docs/harness/codex.md",
            b"packages/temp/evidence/runtime.py", b"docs/example.py",
            b".github/workflows/ci.yml", b"site/_data/skills.js",
        ):
            with self.subTest(path=path):
                self.assertEqual("false", self.classify(b"docs/guide.md\0" + path + b"\0"))

    def test_empty_or_malformed_inventory_requires_windows(self):
        for paths in (b"", b"docs/guide.md", b"docs/guide.md\0\0", b"docs/../AGENTS.md\0"):
            with self.subTest(paths=paths):
                self.assertEqual("false", self.classify(paths))
