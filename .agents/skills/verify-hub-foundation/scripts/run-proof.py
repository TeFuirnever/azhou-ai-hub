#!/usr/bin/env python3

import argparse
import hashlib
from importlib.metadata import PackageNotFoundError, distribution
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile


SKILL = "super-azhou-info"
ENTRY = Path("scripts/azhou_hub.py")
JOURNEYS = ("identity", "doctor", "setup-preview", "verify")


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def run_step(evidence, step, argv):
    overrides = {"GIT_OPTIONAL_LOCKS": "0"}
    write_json(
        evidence / f"{step}.command.json",
        {"argv": argv, "cwd": str(Path.cwd()), "environment_overrides": overrides},
    )
    with (evidence / f"{step}.out").open("wb") as out, (
        evidence / f"{step}.err"
    ).open("wb") as err:
        code = subprocess.run(
            argv, stdout=out, stderr=err, check=False, env=os.environ | overrides
        ).returncode
    (evidence / f"{step}.exit").write_text(f"{code}\n", encoding="utf-8")
    return code


def cli_step(evidence, step, *args):
    return run_step(evidence, step, [sys.executable, str(ENTRY), *args])


def read_output(evidence, step):
    return (evidence / f"{step}.out").read_text(encoding="utf-8")


def json_result(evidence, step, code, schema):
    require(code == 0, f"{step} exited {code}. See the command transcript.")
    payload = json.loads(read_output(evidence, step))
    require(
        isinstance(payload, dict) and payload.get("schema_version") == f"azhou-ai-hub.{schema}.v1",
        f"{step} returned an unexpected schema.",
    )
    return payload


def cli_json(evidence, step, command, *args):
    code = cli_step(evidence, step, command, *args, "--json")
    return json_result(evidence, step, code, command)


def launch_and_doctor(evidence):
    version = cli_json(evidence, "launch-version", "version")
    git_code = run_step(evidence, "launch-git-head", ["git", "rev-parse", "HEAD"])
    head = read_output(evidence, "launch-git-head").strip()
    require(git_code == 0 and head and version["commit"] == head, "Version and Git HEAD disagree.")

    doctor = cli_json(evidence, "doctor", "doctor")
    checks = {row["name"]: row for row in doctor["checks"]}
    require(
        doctor["valid"] is True and doctor["status"] == "healthy",
        "Doctor did not report a healthy checkout.",
    )
    for name in ("repository_shape", "python", "git_metadata", f"package:{SKILL}"):
        require(checks[name]["status"] == "pass", f"Doctor did not pass {name}.")
    require(checks["git_metadata"]["details"] == f"HEAD {head}", "Doctor reported a different Git HEAD.")
    return version


def check_identity(evidence, version):
    info = cli_json(evidence, "info", "info")
    require(Path(info["repository"]).resolve() == Path.cwd(), "Info reported a different checkout.")
    for key in ("commit", "branch", "dirty"):
        require(info["revision"][key] == version[key], f"Info and version disagree on {key}.")
    require(SKILL in info["installable_skills"], f"Info did not list {SKILL}.")
    commands = ["doctor", "info", "setup", "verify", "version"]
    require(
        info["primary_commands"] == info["commands"] == commands,
        "Info returned unexpected Foundation commands.",
    )


def check_setup_preview(evidence, scratch, version):
    for mode in ("link", "copy"):
        target = scratch / mode
        target.mkdir()
        args = ("--skill", SKILL, "--target", str(target))
        before = sorted(item.name for item in target.iterdir())
        write_json(evidence / f"{mode}-target-before.json", before)
        step = f"setup-{mode}"
        code = cli_step(evidence, step, "setup", *args, "--mode", mode, "--json")
        after = sorted(item.name for item in target.iterdir())
        write_json(evidence / f"{mode}-target-after.json", after)
        require(before == after == [], f"The {mode} preview changed the target directory.")

        plan = json_result(evidence, step, code, "setup")
        require(
            plan["status"] == "dry_run" and plan["applied"] is False,
            f"The {mode} preview reported an unexpected status.",
        )
        require(
            plan["mode"] == mode and plan["target"] == str(target),
            f"The {mode} plan names the wrong target or mode.",
        )
        plan_id = plan["planId"]
        require(isinstance(plan_id, str) and bool(plan_id), f"The {mode} preview returned no plan ID.")
        row, = plan["skills"]
        require(row["name"] == SKILL and row["status"] == "planned", f"The {mode} preview did not plan {SKILL}.")
        require(
            row["source"] == str(Path.cwd() / "skills" / SKILL) and row["destination"] == str(target / SKILL),
            f"The {mode} plan names the wrong source or destination.",
        )

        doctor = cli_json(evidence, f"doctor-{mode}-target", "doctor", *args)
        checks = {row["name"]: row for row in doctor["checks"]}
        target_check = checks[f"target:{SKILL}"]
        require(
            doctor["valid"] is True and doctor["status"] == "degraded"
            and target_check["status"] == "warn" and target_check["details"] == "not installed at target",
            f"Doctor did not confirm that {SKILL} is absent from the {mode} target.",
        )
    require(cli_json(evidence, "after-version", "version") == version, "Checkout version changed during setup previews.")


def file_identity(path):
    resolved = Path(path).resolve(strict=True)
    with resolved.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    return {"path": str(resolved), "mode": stat.S_IMODE(resolved.stat().st_mode), "sha256": digest}


def lexer_identity():
    try:
        lexer = distribution("Pygments")
    except PackageNotFoundError:
        return None
    files = [
        file_identity(lexer.locate_file(path))
        for path in sorted(lexer.files or ())
        if path.parts[0] == "pygments" and path.suffix == ".py"
    ]
    require(files, "Cannot identify the installed Pygments source files.")
    digest = hashlib.sha256(json.dumps(files, sort_keys=True).encode("utf-8")).hexdigest()
    return {"version": lexer.version, "file_count": len(files), "manifest_sha256": digest}


def gate_snapshot(evidence, when, head):
    step = f"verify-scope-{when}"
    code = cli_step(evidence, step, "scope", "--project", str(Path.cwd()), "--base", head, "--head", head)
    scope = json_result(evidence, step, code, "change-scope")
    git = shutil.which("git")
    require(git, "Cannot locate the Git executable used by the verifier.")
    runtime = {
        "python_version": sys.version,
        "python": file_identity(sys.executable),
        "git": file_identity(git),
        "pygments": lexer_identity(),
        "runner": file_identity(__file__),
        "foundation_cli": file_identity(ENTRY),
        "repository_gate": file_identity("scripts/verify.py"),
    }
    write_json(evidence / f"verify-runtime-{when}.json", runtime)
    return scope, runtime


def check_repo_gate(evidence, head):
    before = gate_snapshot(evidence, "before", head)
    require(before[0]["resolved"]["worktree_head"] == head, "Checkout HEAD changed before repository verification.")
    code = cli_step(evidence, "verify", "verify")
    after = gate_snapshot(evidence, "after", head)
    require(before == after, "Checkout or verifier inputs changed during repository verification. Repeat on a stable checkout.")
    require(code == 0, f"Repository verification exited {code}. See the command transcript.")
    lines = read_output(evidence, "verify").rstrip().splitlines()
    require(lines and lines[-1] == "verification passed", "Repository verifier did not report its passing verdict.")


def main():
    parser = argparse.ArgumentParser(description="Drive the Foundation CLI from this checkout and retain evidence.")
    parser.add_argument("journey", choices=JOURNEYS)
    parser.add_argument("--evidence-root", type=Path, default=Path(tempfile.gettempdir()))
    args = parser.parse_args()
    if sys.version_info < (3, 11) or not ENTRY.is_file():
        parser.error("Run from the Azhou AI Hub checkout root with Python 3.11 or newer.")
    evidence_root = args.evidence_root.resolve()
    if not evidence_root.is_dir() or evidence_root.is_relative_to(Path.cwd()):
        parser.error("The evidence root must be an existing directory outside the checkout.")

    evidence = Path(tempfile.mkdtemp(prefix="azhou-hub-foundation-proof-", dir=evidence_root))
    print(evidence, flush=True)
    result = {"journey": args.journey, "verdict": "failed"}
    scratch = None
    try:
        with tempfile.TemporaryDirectory(prefix="scratch-", dir=evidence) as scratch_path:
            scratch = Path(scratch_path)
            version = launch_and_doctor(evidence)
            if args.journey == "identity":
                check_identity(evidence, version)
            elif args.journey == "setup-preview":
                check_setup_preview(evidence, scratch, version)
            elif args.journey == "verify":
                check_repo_gate(evidence, version["commit"])
        result["verdict"] = "passed"
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as exc:
        result["error"] = str(exc)
        print(f"{args.journey}: {exc}", file=sys.stderr)
    finally:
        result["scratch_path"] = str(scratch) if scratch is not None else None
        result["scratch_removed"] = scratch is not None and not scratch.exists()
        write_json(evidence / "result.json", result)
    return 0 if result["verdict"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
