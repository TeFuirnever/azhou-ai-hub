#!/usr/bin/env python3

import argparse
from dataclasses import asdict, dataclass, replace
import hashlib
from itertools import product
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[4]
PRODUCT = ROOT / "skills/super-repo-pedant/scripts/manage_evolution.py"
PHASES = ("gate", "verify-applied")
BINDINGS = ("current", "stale", "missing")
APPLIED_FLAG = 'result["applied_verified"] = args.command == "verify-applied"'
GUARDS = {
    "external": 'if not DIGEST_RE.fullmatch(anchor) or anchor != actual["binding_sha256"]:',
    "evaluation": 'if evaluation.get("source_binding_sha256") != actual["binding_sha256"]:',
    "approval": 'if approval.get("source_binding_sha256") != actual["binding_sha256"]:',
    "diff": 'if evaluation.get("diff_sha256") != actual["binding"]["diff_sha256"]:',
}


@dataclass(frozen=True)
class Case:
    phase: str
    external: str = "current"
    evaluation: str = "current"
    approval: str = "current"
    diff: str = "current"

    def expected(self):
        if self.external == "missing":
            return {"exit": 2, "status": "missing_flag"}
        allowed = self.external == self.evaluation == self.approval == self.diff == "current"
        return {
            "exit": 0 if allowed else 1,
            "status": "accepted" if allowed else "rejected",
            "promotable": allowed and self.phase == "gate",
            "applied_verified": allowed and self.phase == "verify-applied",
        }


def sha256(data):
    return hashlib.sha256(data).hexdigest()


class Fixture:
    def __init__(self, directory):
        self.directory = directory
        self.repo = directory / "project"
        self.repo.mkdir()
        self.env = {key: value for key, value in os.environ.items() if not key.upper().startswith("GIT_")}
        self.env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_OPTIONAL_LOCKS="0", TMPDIR=str(directory))
        self.git("init", "--quiet")
        for key, value in {
            "user.name": "Synthetic Fixture",
            "user.email": "fixture@example.invalid",
            "core.autocrlf": "false",
            "commit.gpgsign": "false",
        }.items():
            self.git("config", key, value)

        policy = self.repo / "policy.txt"
        policy.write_bytes(b"before\n")
        self.git("add", "policy.txt")
        self.git("commit", "--quiet", "-m", "base")
        self.base = self.git("rev-parse", "HEAD").decode("ascii").strip()
        policy.write_bytes(b"after\n")
        self.git("commit", "--quiet", "-am", "candidate")
        self.target = self.git("rev-parse", "HEAD").decode("ascii").strip()
        self.target_tree = self.git("rev-parse", "HEAD^{tree}").decode("ascii").strip()
        self.git("checkout", "--quiet", "--detach", self.base)

        sys.dont_write_bytecode = True
        sys.path.insert(0, str(ROOT))
        from tests.test_manage_evolution import ManageEvolutionTest

        self.records = ManageEvolutionTest()
        candidate = self.records.candidate_fixture()
        self.candidate_id = candidate["candidate_id"]
        self.candidate = directory / "candidate.json"
        self.candidate.write_text(json.dumps(candidate), encoding="utf-8")
        self.evaluation = directory / "evaluation.json"
        self.patch = directory / "candidate.diff"
        current_patch = self.git("diff", "--binary", "--full-index", "--src-prefix=a/", "--dst-prefix=b/", self.base, self.target)
        stale_patch = self.git("diff", "--binary", "--full-index", "--src-prefix=old/", "--dst-prefix=new/", self.base, self.target)
        self.diffs = {}
        self.bindings = {}
        for name, patch in (("current", current_patch), ("stale", stale_patch)):
            self.diffs[name] = sha256(patch)
            self.patch.write_bytes(patch)
            binding = self.cli(PRODUCT, "bind")
            if binding.returncode != 0:
                raise RuntimeError(f"{name} fixture did not bind: {binding.stdout} {binding.stderr}")
            report = json.loads(binding.stdout)
            if (report["binding"]["diff_sha256"], report["binding"]["target_tree"]) != (self.diffs[name], self.target_tree):
                raise RuntimeError(f"{name} fixture did not bind the fixture bytes and tree")
            self.bindings[name] = report["binding_sha256"]
        if len(set(self.bindings.values())) != 2 or len(set(self.diffs.values())) != 2:
            raise RuntimeError("Fixture patches must share a result tree and have different bindings")
        self.patch.write_bytes(current_patch)

    def git(self, *args):
        return subprocess.run(
            ["git", *args], cwd=self.repo, env=self.env, capture_output=True, check=True, timeout=20
        ).stdout

    def cli(self, script, phase, *args):
        return subprocess.run(
            [sys.executable, "-B", str(script), phase, "--project", str(self.repo),
             "--candidate", str(self.candidate), "--patch", str(self.patch),
             "--base-commit", self.base, "--target-commit", self.target, *args],
            env=self.env, capture_output=True, text=True, encoding="utf-8", check=False, timeout=25,
        )

    def apply(self):
        self.git("apply", "--index", str(self.patch))
        self.git("commit", "--quiet", "-m", "explicit application")
        if self.git("rev-parse", "HEAD").decode("ascii").strip() == self.target:
            raise RuntimeError("The applied fixture must have its own commit id")

    def observe(self, case, script=PRODUCT):
        record = self.records.evaluation(self.candidate_id, self.diffs[case.diff])
        for state, destination in ((case.evaluation, record), (case.approval, record["human_approval"])):
            if state != "missing":
                destination["source_binding_sha256"] = self.bindings[state]
        self.evaluation.write_text(json.dumps(record), encoding="utf-8")
        args = [] if case.external == "missing" else ["--expected-binding-sha256", self.bindings[case.external]]
        run = self.cli(script, case.phase, "--evaluation", str(self.evaluation), *args)
        if run.returncode == 2 and not run.stdout and "--expected-binding-sha256" in run.stderr:
            return {"exit": 2, "status": "missing_flag"}, run.stderr.strip()
        try:
            payload = json.loads(run.stdout)
            errors = payload["errors"]
            if not isinstance(errors, list) or not all(isinstance(error, str) for error in errors):
                raise ValueError("invalid errors field")
            promotable, applied = payload["promotable"], payload["applied_verified"]
            if type(promotable) is not bool or type(applied) is not bool:
                raise ValueError("invalid success flags")
        except (ValueError, TypeError, KeyError):
            return {"exit": run.returncode, "status": "invalid_response"}, [run.stdout, run.stderr]
        decision = {
            "exit": run.returncode,
            "status": "rejected" if errors else "accepted",
            "promotable": promotable,
            "applied_verified": applied,
        }
        return decision, errors


def matrix(fixture):
    report = {"combinations": 0, "expected_successes": 0, "observed_successes": 0, "counterexamples": []}
    for phase in PHASES:
        if phase == "verify-applied":
            fixture.apply()
        for bindings in product(BINDINGS, BINDINGS, BINDINGS, ("current", "stale")):
            case = Case(phase, *bindings)
            expected = case.expected()
            observed, diagnostics = fixture.observe(case)
            report["combinations"] += 1
            report["expected_successes"] += int(expected["exit"] == 0)
            report["observed_successes"] += int(observed["exit"] == 0)
            if observed != expected:
                report["counterexamples"].append(
                    {"case": asdict(case), "expected": expected, "observed": observed, "diagnostics": diagnostics}
                )
    report["passed"] = not report["counterexamples"]
    return report


def break_witness(fixture, name, original, replacement, case, broken_decision):
    directory = fixture.directory / name
    directory.mkdir()
    mutant = directory / PRODUCT.name
    for dependency in ("azhou_runtime_state.py", "promotion_binding.py"):
        shutil.copyfile(PRODUCT.with_name(dependency), directory / dependency)
    source = PRODUCT.read_text(encoding="utf-8")
    if source.count(original) != 1:
        raise RuntimeError(f"Cannot locate the {name} check uniquely. Check the coverage record.")
    mutant.write_text(source.replace(original, replacement, 1), encoding="utf-8")
    expected = case.expected()
    baseline, diagnostics = fixture.observe(case)
    observed, mutant_diagnostics = fixture.observe(case, mutant)
    return {
        "variant": name, "case": asdict(case), "expected": expected, "baseline": baseline,
        "mutant": observed, "detected": baseline == expected and observed == broken_decision and observed != expected,
        "baseline_diagnostics": diagnostics, "mutant_diagnostics": mutant_diagnostics,
    }


def prove_break(fixture):
    valid_case = Case("gate")
    accepted = valid_case.expected()
    witnesses = [
        break_witness(fixture, field, guard, "if False:", replace(valid_case, **{field: "stale"}), accepted)
        for field, guard in GUARDS.items()
    ]
    witnesses.append(break_witness(
        fixture, "phase_flag", APPLIED_FLAG, 'result["applied_verified"] = True',
        valid_case, accepted | {"applied_verified": True},
    ))
    return {"mutants": witnesses, "passed": all(witness["detected"] for witness in witnesses)}


def main():
    parser = argparse.ArgumentParser(description="Check exact approval binding through the real promotion CLI.")
    parser.add_argument("--prove-break", action="store_true", help="Disable each covered guard in a temporary copy.")
    args = parser.parse_args()
    try:
        with tempfile.TemporaryDirectory(prefix="hub-promotion-proof-") as temporary:
            fixture = Fixture(Path(temporary).resolve())
            report = prove_break(fixture) if args.prove_break else matrix(fixture)
            report["runtime"] = {
                "python": sys.version.split()[0],
                "git": fixture.git("--version").decode("utf-8").strip(),
            }
            report["product_sha256"] = {
                path.name: sha256(path.read_bytes()) for path in (PRODUCT, PRODUCT.with_name("promotion_binding.py"))
            }
    except (OSError, RuntimeError, ValueError, TypeError, KeyError, subprocess.SubprocessError) as exc:
        report = {"passed": False, "setup_error": str(exc)}
    print(json.dumps(report, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
