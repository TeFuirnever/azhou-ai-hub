import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from scripts import integration_engineering_kit as kit


@unittest.skipUnless(os.environ.get("AZHOU_TEST_BUN") and os.environ.get("AZHOU_TEST_COMMANDER"),
                     "requires explicit Bun and locked commander fixture")
class PiBabysitRuntimeTest(unittest.TestCase):
    def test_read_only_watcher(self):
        bun = Path(os.environ["AZHOU_TEST_BUN"]).resolve(strict=True)
        commander = Path(os.environ["AZHOU_TEST_COMMANDER"]).resolve(strict=True)
        self.assertEqual(json.loads((commander / "package.json").read_bytes())["version"], "14.0.0")
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            output = base / "kit"
            kit.build("pi", output, Path(__file__).resolve().parents[1])
            scripts = output / "skills/babysit/scripts"
            executable = base / "gh"
            log = base / "commands"
            executable.write_text(f"#!{sys.executable}\n" + """
import json, os, sys
args = sys.argv[1:]
with open(os.environ["LOG"], "a", encoding="utf-8") as stream:
    stream.write(json.dumps(args) + "\\n")
assert os.environ.get("GH_HOST") == "github.com", "unexpected GitHub host"
assert os.environ.get("GH_REPO") == "github.com/fixture/repo", "unexpected GitHub repository"
mode = os.environ["MODE"]
if args[:2] == ["pr", "view"]:
    value = dict(mergeable="MERGEABLE", mergeStateStatus="BLOCKED" if mode == "review" else "CLEAN", reviewDecision="REVIEW_REQUIRED" if mode == "review" else "APPROVED", headRefOid="a"*40, headRefName="feature", baseRefName="main", state="OPEN", mergedAt=None, isDraft=False)
elif args[:2] == ["pr", "checks"]:
    value = [dict(name="Required", state="IN_PROGRESS" if mode == "pending" else "SUCCESS", bucket="pending" if mode == "pending" else "pass", description="", link="", workflow="CI")]
elif args[:2] == ["api", "graphql"] and any("query ReviewThreads" in arg for arg in args):
    value = {"data":{"repository":{"pullRequest":{"reviewThreads":{"pageInfo":{"hasNextPage":False,"endCursor":None},"nodes":[]}}}}}
elif args[:2] == ["api", "graphql"] and any("query PrCommitStatuses" in arg for arg in args):
    value = {"data":{"repository":{"pullRequest":{"commits":{"nodes":[{"commit":{"oid":"a"*40,"statusCheckRollup":{"state":"SUCCESS"}}}]}}}}}
else:
    raise SystemExit("unexpected command")
print(json.dumps(value))
""", encoding="utf-8")
            executable.chmod(0o755)
            env = {"PATH": str(base) + os.pathsep + os.defpath, "HOME": str(base),
                   "LOG": str(log), "MODE": "ready"}
            cmd = [str(bun), "--no-install", str(scripts / "observe.ts"),
                   "--owner", "fixture", "--repo", "repo", "--pr", "42"]
            missing = subprocess.run(cmd, cwd=base, env=env, text=True, encoding="utf-8",
                                     capture_output=True, timeout=10)
            self.assertEqual(missing.returncode, 78, missing.stderr)
            self.assertFalse(log.exists())
            shutil.copytree(commander, scripts / "node_modules/commander")
            invalid = subprocess.run(cmd + ["--stack"], cwd=base, env=env, capture_output=True, timeout=10)
            self.assertEqual(invalid.returncode, 64)
            self.assertFalse(log.exists())
            for conflict in ({"GH_HOST": "enterprise.invalid"}, {"GH_REPO": "enterprise.invalid/fixture/repo"},
                             {"GH_REPO": "github.com/other/repo"}, {"GH_REPO": "fixture/other"}):
                foreign = subprocess.run(cmd, cwd=base, env={**env, **conflict},
                                         capture_output=True, timeout=10)
                self.assertEqual(foreign.returncode, 64)
                self.assertFalse(log.exists())
            ready = subprocess.run(cmd, cwd=base, env=env, text=True, encoding="utf-8",
                                   capture_output=True, timeout=10)
            self.assertEqual(ready.returncode, 0, ready.stderr)
            row = json.loads(ready.stdout)["rows"][0]
            self.assertEqual(row["ci"]["kind"], "ci-clean")
            self.assertEqual(row["facts"]["reviewDecision"], "APPROVED")
            self.assertIn("fixture", ready.stdout)
            env["MODE"] = "review"
            review = subprocess.run(cmd, cwd=base, env=env, text=True, encoding="utf-8",
                                    capture_output=True, timeout=10)
            self.assertEqual(review.returncode, 0, review.stderr)
            self.assertEqual(json.loads(review.stdout)["rows"][0]["facts"]["reviewDecision"], "REVIEW_REQUIRED")
            self.assertNotEqual(review.stdout, ready.stdout)
            stopped = subprocess.run(cmd + ["--watch"], cwd=base, env=env, text=True,
                                     encoding="utf-8", capture_output=True, timeout=10)
            self.assertIn("review-required", stopped.stdout)
            env["MODE"] = "pending"
            child = subprocess.Popen(cmd + ["--watch"], cwd=base, env=env,
                                     stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
            try:
                import time
                time.sleep(1)
                self.assertIsNone(child.poll())
                child.terminate()
                child.communicate(timeout=5)
            finally:
                if child.poll() is None:
                    child.kill()
                    child.communicate(timeout=5)
            calls = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
            self.assertTrue(calls)
            self.assertTrue(all(args[:2] in (["pr","view"], ["pr","checks"], ["api","graphql"])
                                for args in calls), calls)
