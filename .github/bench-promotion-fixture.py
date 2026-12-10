import json
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile

EXTRA = "test_seed_copies_do_not_share_repository_or_patch_mutations"
RUN = '''
import json, time, unittest
from tests.test_promotion_binding import PromotionBindingTests
names = unittest.defaultTestLoader.getTestCaseNames(PromotionBindingTests)
names = [name for name in names if name != "test_seed_copies_do_not_share_repository_or_patch_mutations"]
suite = unittest.TestSuite(PromotionBindingTests(name) for name in names)
started = time.perf_counter()
result = unittest.TextTestRunner(verbosity=1).run(suite)
elapsed = time.perf_counter() - started
assert result.wasSuccessful() and result.testsRun == len(names) == 41
print(json.dumps({"case_ids": names, "skipped": sorted(test.id() for test, _ in result.skipped), "seconds": elapsed}))
'''

def command(*args, cwd=None):
    return subprocess.check_output(args, cwd=cwd, text=True, encoding="utf-8").strip()

root = Path.cwd()
candidate = command("git", "rev-parse", "HEAD^")
baseline = command("git", "rev-parse", "HEAD^^")
print("baseline", baseline, "candidate", candidate, flush=True)
assert command("git", "diff", "--name-only", baseline, candidate) == "tests/test_promotion_binding.py"
results = {"baseline": [], "candidate": []}
with tempfile.TemporaryDirectory() as directory:
    paths = {}
    for name, revision in (("baseline", baseline), ("candidate", candidate)):
        location = Path(directory) / name
        command("git", "worktree", "add", "--detach", str(location), revision, cwd=root)
        paths[name] = location
    try:
        ids = None
        for mode in ("baseline", "candidate", "candidate", "baseline"):
            payload = json.loads(command(sys.executable, "-B", "-c", RUN, cwd=paths[mode]))
            observed = (payload["case_ids"], payload["skipped"])
            if ids is None:
                ids = observed
            assert ids == observed
            results[mode].append(payload["seconds"])
            print(mode, round(payload["seconds"], 2), "seconds,", len(observed[0]), "cases,", len(observed[1]), "skipped", flush=True)
    finally:
        for location in paths.values():
            command("git", "worktree", "remove", str(location), cwd=root)
ratios = [after / before for before, after in zip(results["baseline"], results["candidate"])]
print(json.dumps({"baseline_sha": baseline, "candidate_sha": candidate, "results": results,
                  "pairs_candidate_over_baseline": ratios, "median_reduction_pct": round(100 * (1 - statistics.median(ratios)), 1),
                  "cases": len(ids[0]), "skips": len(ids[1])}), flush=True)
assert max(ratios) <= .85, "Both pairs must show at least a 15% reduction"
