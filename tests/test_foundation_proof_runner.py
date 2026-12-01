import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
RUNNER = ROOT / ".agents/skills/verify-hub-foundation/scripts/run-proof.py"


class FoundationProofRunnerTest(unittest.TestCase):
    def test_passing_gate_cannot_certify_changed_bytes_in_an_already_dirty_checkout(self):
        with tempfile.TemporaryDirectory() as temporary:
            evidence_root = Path(temporary)
            checkout = evidence_root / "checkout"
            for relative in ("scripts", "docs", "skills/super-azhou-info"):
                (checkout / relative).mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / "scripts/azhou_hub.py", checkout / "scripts/azhou_hub.py")
            for relative in ("README.md", "docs/skill-standard.md", "skills/super-azhou-info/SKILL.md"):
                (checkout / relative).write_text("fixture\n", encoding="utf-8")
            (checkout / "scripts/verify.py").write_text(
                "from pathlib import Path\n"
                "Path('README.md').write_text('during run\\n', encoding='utf-8')\n"
                "print('verification passed')\n",
                encoding="utf-8",
            )
            for args in (
                ("init", "-q"),
                ("add", "."),
                ("-c", "user.name=Proof Fixture", "-c", "user.email=proof@example.invalid", "commit", "-qm", "fixture"),
            ):
                subprocess.run(["git", *args], cwd=checkout, check=True, capture_output=True)
            (checkout / "README.md").write_text("already dirty\n", encoding="utf-8")

            result = subprocess.run(
                [sys.executable, str(RUNNER), "verify", "--evidence-root", str(evidence_root)],
                cwd=checkout,
                env=os.environ | {"PYTHONDONTWRITEBYTECODE": "1"},
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
            )

            self.assertEqual(result.returncode, 1, result.stderr)
            evidence = Path(result.stdout.strip())
            self.assertEqual((evidence / "verify.exit").read_text().strip(), "0")
            self.assertEqual((evidence / "verify.out").read_text().strip(), "verification passed")
            before, after = [
                json.loads((evidence / f"verify-scope-{when}.out").read_text(encoding="utf-8"))
                for when in ("before", "after")
            ]
            self.assertEqual(before["resolved"], after["resolved"])
            self.assertEqual(before["paths"], after["paths"])
            self.assertNotEqual(before["identity"]["worktree"], after["identity"]["worktree"])
            receipt = json.loads((evidence / "result.json").read_text(encoding="utf-8"))
            self.assertEqual(receipt["verdict"], "failed")
            self.assertIn("inputs changed", receipt["error"])
            self.assertTrue(receipt["scratch_removed"])
