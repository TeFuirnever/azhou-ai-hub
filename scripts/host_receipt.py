"""Isolated host discovery, bounded invocation, and redaction helper for Hub skills."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
from typing import Any

HOST_SKILL_SUBDIR = {
    "claude": (".claude", "skills"),
    "codex": (".agents", "skills"),
    "zcode": (".agents", "skills"),
}
STRIP_ENV_VARS = (
    "CLAUDE_CODE_SESSION_ID",
    "CLAUDE_SESSION_ID",
    "CLAUDE_PROJECT_DIR",
    "ZCODE_SESSION_ID",
    "ZCODE_PROJECT_DIR",
)
CODEX_FALLBACK = Path("/Applications/ChatGPT.app/Contents/Resources/codex-cli/bin/codex")
ZCODE_APP_BIN = Path("/Applications/ZCode.app/Contents/MacOS/ZCode")
ZCODE_APP_JS = Path("/Applications/ZCode.app/Contents/Resources/glm/zcode.cjs")
ZCODE_BUILTIN_CONFIG = Path("/Applications/ZCode.app/Contents/Resources/config/provider/zcode-builtin.json")
CLAUDE_FALLBACK = Path.home() / ".local" / "bin" / "claude"

REDACTION_RULES = (
    ("unix_home_path", re.compile(r"/(?:Users|home)/[^\s\"'<>|]+")),
    ("temp_path", re.compile(r"(?:/private/tmp|/tmp|/var/folders)/[^\s\"'<>|]*")),
    ("windows_home_path", re.compile(r"[A-Za-z]:\\+Users\\+[^\s\"'<>|]+", re.IGNORECASE)),
    ("private_key_header", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    (
        "secret_token_pattern",
        re.compile(r"\b(?:sk-[A-Za-z0-9_-]{16,}|ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|AKIA[A-Z0-9]{16}|AIza[A-Za-z0-9_-]{30,})\b"),
    ),
)

DEFAULT_DISCOVERY_PROMPT = (
    "List all skills available to you in this project by name only. Do not read files or run commands."
)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_text(text: str) -> str:
    return sha256_bytes(text.encode("utf-8"))


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def sanitized_env(
    base_env: dict[str, str] | None = None,
    extra: dict[str, str] | None = None,
) -> dict[str, str]:
    source = os.environ if base_env is None else base_env
    cleaned = {key: value for key, value in source.items() if key not in STRIP_ENV_VARS}
    if extra:
        cleaned.update(extra)
    return cleaned


def resolve_host_command(host: str, explicit_bin: str | None = None) -> tuple[list[str], dict[str, str]]:
    if host not in HOST_SKILL_SUBDIR:
        raise ValueError(f"unsupported host: {host!r}")
    if explicit_bin:
        return [explicit_bin], {}
    if host == "codex":
        found = shutil.which("codex")
        if found:
            return [found], {}
        if CODEX_FALLBACK.is_file():
            return [str(CODEX_FALLBACK)], {}
        raise FileNotFoundError("codex executable not found in PATH or Codex app bundle")
    if host == "claude":
        found = shutil.which("claude")
        if found:
            return [found], {}
        if CLAUDE_FALLBACK.is_file():
            return [str(CLAUDE_FALLBACK)], {}
        raise FileNotFoundError("claude executable not found in PATH or ~/.local/bin")
    found = shutil.which("zcode")
    if found:
        return [found], {}
    if ZCODE_APP_BIN.is_file() and ZCODE_APP_JS.is_file():
        extra = {"ELECTRON_RUN_AS_NODE": "1"}
        if ZCODE_BUILTIN_CONFIG.is_file():
            extra["ZCODE_BUILTIN_PROVIDER_CONFIG_FILE"] = str(ZCODE_BUILTIN_CONFIG)
        return [str(ZCODE_APP_BIN), str(ZCODE_APP_JS)], extra
    raise FileNotFoundError("zcode executable not found in PATH or ZCode app bundle")


def build_host_command(
    host: str,
    base_cmd: list[str],
    project: Path,
    prompt: str,
    *,
    model: str | None = None,
    mode: str | None = None,
    sandbox: str | None = None,
    last_message_file: Path | None = None,
    permission_mode: str | None = None,
    max_budget_usd: str | None = None,
) -> list[str]:
    if host == "codex":
        argv = [
            *base_cmd,
            "exec",
            "-s",
            sandbox or "read-only",
            "--skip-git-repo-check",
            "--ephemeral",
            "-C",
            str(project),
            "--json",
        ]
        if last_message_file is not None:
            argv.extend(["-o", str(last_message_file)])
        argv.append(prompt)
        return argv
    if host == "claude":
        argv = [
            *base_cmd,
            "-p",
            prompt,
            "--output-format",
            "stream-json",
            "--verbose",
            "--no-session-persistence",
            "--model",
            model or "haiku",
        ]
        if permission_mode:
            argv.extend(["--permission-mode", permission_mode])
        if max_budget_usd:
            argv.extend(["--max-budget-usd", max_budget_usd])
        return argv
    if host == "zcode":
        resolved_mode = mode or "plan"
        return [
            *base_cmd,
            "--cwd",
            str(project),
            "--mode",
            resolved_mode,
            "--json",
            "-p",
            prompt,
        ]
    raise ValueError(f"unsupported host: {host!r}")


def _is_under(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except (OSError, ValueError):
        return False


def _is_lexical_under(path: Path, root: Path) -> bool:
    try:
        Path(os.path.abspath(path)).relative_to(Path(os.path.abspath(root)))
        return True
    except ValueError:
        return False


def summarize_discovery(
    host: str,
    entries: list[dict[str, Any]],
    project_root: Path,
    target_skills: set[str],
    *,
    export_root: Path | None = None,
) -> dict[str, Any]:
    project_entries: list[dict[str, Any]] = []
    user_duplicates: list[dict[str, Any]] = []
    found_names: set[str] = set()
    if host == "claude":
        for entry in entries:
            name = str(entry.get("name", ""))
            if name in target_skills:
                found_names.add(name)
                project_entries.append({"name": name, "scope": "names_only"})
        return {
            "host": host,
            "path_visibility": "names_only",
            "project_entries": sorted(project_entries, key=lambda item: item["name"]),
            "user_duplicates": [],
            "missing_skills": sorted(target_skills - found_names),
        }

    for entry in entries:
        name = str(entry.get("name", ""))
        if name not in target_skills:
            continue
        raw_path = entry.get("path")
        scope = str(entry.get("scope", ""))
        source = str(entry.get("source", ""))
        item = {
            "name": name,
            "scope": scope,
            "enabled": bool(entry.get("enabled", True)),
        }
        if source:
            item["source"] = source
        path_matches = False
        if isinstance(raw_path, str) and raw_path:
            candidate = Path(raw_path)
            path_matches = _is_lexical_under(candidate, project_root) or _is_under(candidate, project_root)
            if not path_matches and scope == "repo" and export_root is not None:
                path_matches = _is_under(candidate, export_root)
        if scope in ("repo", "project") and (path_matches or not isinstance(raw_path, str)):
            item["resolved_in_project"] = True
            project_entries.append(item)
            found_names.add(name)
        else:
            item["resolved_in_project"] = False
            user_duplicates.append(item)

    return {
        "host": host,
        "path_visibility": "resolved_paths",
        "project_entries": sorted(project_entries, key=lambda item: item["name"]),
        "user_duplicates": sorted(user_duplicates, key=lambda item: (item["name"], item["scope"])),
        "missing_skills": sorted(target_skills - found_names),
    }


def check_redaction_text(text: str) -> list[str]:
    violations: list[str] = []
    for label, pattern in REDACTION_RULES:
        if pattern.search(text):
            violations.append(label)
    return violations


def evaluate_super_eli5_verdict(
    reply_text: str,
    audience_exit: int | None,
    audience_output: str = "",
) -> dict[str, Any]:
    normalized = reply_text.replace("**", "")
    startup_ok = "阿舟 · Eli5 启动" in normalized
    schema_ok = "super-eli5.receipt.v2" in reply_text
    claimed_pass = bool(re.search(r"audience_assertion\s*:\s*pass\b", reply_text))
    reasons: list[str] = []
    if not startup_ok:
        reasons.append("missing super-eli5 startup line")
    if not schema_ok:
        reasons.append("missing super-eli5.receipt.v2 schema marker")
    if not claimed_pass:
        reasons.append("reply receipt did not report audience_assertion: pass")
    if audience_exit is None:
        reasons.append("independent check_audience.py did not run")
    elif audience_exit == 1:
        reasons.append("independent check_audience.py returned exit 1 (model non-compliance)")
        violations = [line.strip() for line in audience_output.splitlines() if line.strip()]
        return {
            "verdict": "HOLD",
            "startup_ok": startup_ok,
            "schema_v2": schema_ok,
            "claimed_pass": claimed_pass,
            "audience_exit": audience_exit,
            "reasons": reasons,
            "violations": violations,
        }
    elif audience_exit != 0:
        reasons.append(f"independent check_audience.py returned exit {audience_exit}")

    if startup_ok and schema_ok and claimed_pass and audience_exit == 0:
        return {
            "verdict": "PASS",
            "startup_ok": True,
            "schema_v2": True,
            "claimed_pass": True,
            "audience_exit": 0,
            "reasons": [],
            "violations": [],
        }

    return {
        "verdict": "FAIL",
        "startup_ok": startup_ok,
        "schema_v2": schema_ok,
        "claimed_pass": claimed_pass,
        "audience_exit": audience_exit,
        "reasons": reasons,
        "violations": [],
    }


def check_git_clean_invariance(
    before_head: str,
    before_status: str,
    after_head: str,
    after_status: str,
) -> list[str]:
    errors: list[str] = []
    if before_head.strip() != after_head.strip():
        errors.append("git HEAD changed during host execution")
    if before_status != after_status:
        errors.append("git working tree status changed during host execution")
    return errors


def git_state(repo_root: Path) -> tuple[str, str]:
    head = subprocess.check_output(
        ["git", "-C", str(repo_root), "rev-parse", "HEAD"],
        text=True,
        encoding="utf-8",
    ).strip()
    status = subprocess.check_output(
        ["git", "-C", str(repo_root), "status", "--porcelain"],
        text=True,
        encoding="utf-8",
    )
    return head, status


def ensure_evidence_root(raw: str | None) -> Path:
    if raw is not None:
        root = Path(raw).resolve()
        root.mkdir(parents=True, exist_ok=True)
        return root
    return Path(tempfile.mkdtemp(prefix="azhou-host-receipt-")).resolve()


def _parse_trailing_json(text: str) -> dict[str, Any]:
    start = text.find("{")
    if start == -1:
        raise ValueError("expected JSON output from setup command")
    return json.loads(text[start:])


def export_commit_and_install(
    repo_root: Path,
    rev: str,
    skills: list[str],
    host: str,
    evidence_root: Path,
) -> dict[str, Any]:
    if host not in HOST_SKILL_SUBDIR:
        raise ValueError(f"unsupported host: {host!r}")
    commit_sha = subprocess.check_output(
        ["git", "-C", str(repo_root), "rev-parse", rev],
        text=True,
        encoding="utf-8",
    ).strip()
    tree_sha = subprocess.check_output(
        ["git", "-C", str(repo_root), "rev-parse", f"{commit_sha}^{{tree}}"],
        text=True,
        encoding="utf-8",
    ).strip()

    export_dir = evidence_root / f"export-{commit_sha[:8]}"
    project_dir = evidence_root / f"project-{host}"
    export_dir.mkdir(parents=True, exist_ok=True)
    project_dir.mkdir(parents=True, exist_ok=True)

    if not (export_dir / "scripts" / "azhou_hub.py").is_file():
        archive = subprocess.run(
            ["git", "-C", str(repo_root), "archive", "--format=tar", commit_sha],
            capture_output=True,
            check=True,
        )
        subprocess.run(
            ["tar", "-x", "-C", str(export_dir)],
            input=archive.stdout,
            check=True,
        )

    skill_list = skills
    if skill_list == ["all"]:
        skill_list = sorted(
            path.name
            for path in (export_dir / "skills").iterdir()
            if path.is_dir() and (path / "SKILL.md").is_file()
        )

    target_root = project_dir.joinpath(*HOST_SKILL_SUBDIR[host])
    skill_args: list[str] = []
    for name in skill_list:
        skill_args.extend(["--skill", name])

    dry_run = subprocess.run(
        [
            sys.executable,
            str(export_dir / "scripts" / "azhou_hub.py"),
            "setup",
            *skill_args,
            "--target",
            str(target_root),
            "--mode",
            "link",
            "--json",
        ],
        cwd=export_dir,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    dry_payload = _parse_trailing_json(dry_run.stdout)
    plan_id = dry_payload["planId"]

    apply_run = subprocess.run(
        [
            sys.executable,
            str(export_dir / "scripts" / "azhou_hub.py"),
            "setup",
            *skill_args,
            "--target",
            str(target_root),
            "--mode",
            "link",
            "--apply",
            "--plan-id",
            plan_id,
            "--json",
        ],
        cwd=export_dir,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    apply_payload = _parse_trailing_json(apply_run.stdout)
    digests = {
        str(item.get("name") or item.get("skill")): item.get("source_digest", "")
        for item in apply_payload.get("skills", [])
    }
    skill_md_sha256 = {
        name: sha256_file(export_dir / "skills" / name / "SKILL.md")
        for name in skill_list
        if (export_dir / "skills" / name / "SKILL.md").is_file()
    }
    return {
        "commit": commit_sha,
        "tree_sha": tree_sha,
        "host": host,
        "export_dir": str(export_dir),
        "project_dir": str(project_dir),
        "target_root": str(target_root),
        "plan_id": plan_id,
        "skills": skill_list,
        "source_digests": digests,
        "skill_md_sha256": skill_md_sha256,
    }


def _discover_codex(
    repo_root: Path,
    project_dir: Path,
    target_skills: set[str],
    explicit_bin: str | None,
    *,
    export_root: Path | None = None,
) -> dict[str, Any]:
    cmd, extra_env = resolve_host_command("codex", explicit_bin)
    bin_dir = str(Path(cmd[0]).parent)
    env = sanitized_env(extra={"PATH": bin_dir + os.pathsep + os.environ.get("PATH", ""), **extra_env})
    code = (
        "import json, sys; from pathlib import Path; "
        "sys.path.insert(0, sys.argv[1]); "
        "import scripts.codex_skill_discovery as d; "
        "entries, clean = d.read_skills(Path(sys.argv[2]), set(json.loads(sys.argv[3]))); "
        "print(json.dumps({'entries': entries, 'clean': clean}))"
    )
    result = subprocess.run(
        [sys.executable, "-c", code, str(repo_root), str(project_dir), json.dumps(sorted(target_skills))],
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
        check=True,
    )
    parsed = json.loads(result.stdout)
    summary = summarize_discovery(
        "codex", parsed["entries"], project_dir, target_skills, export_root=export_root
    )
    summary["errors_empty"] = bool(parsed["clean"])
    return summary


def _discover_zcode(project_dir: Path, target_skills: set[str], explicit_bin: str | None) -> dict[str, Any]:
    cmd, extra_env = resolve_host_command("zcode", explicit_bin)
    env = sanitized_env(extra=extra_env)
    result = subprocess.run(
        [*cmd, "skills", "list", "--cwd", str(project_dir), "--json"],
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
        check=True,
    )
    raw = json.loads(result.stdout)
    entries = raw.get("skills", []) if isinstance(raw, dict) else raw
    summary = summarize_discovery("zcode", entries, project_dir, target_skills)
    summary["total_catalog_entries"] = len(entries)
    return summary


def _discover_claude(project_dir: Path, target_skills: set[str], explicit_bin: str | None, model: str | None, timeout: int) -> dict[str, Any]:
    cmd, extra_env = resolve_host_command("claude", explicit_bin)
    env = sanitized_env(extra=extra_env)
    argv = build_host_command("claude", cmd, project_dir, DEFAULT_DISCOVERY_PROMPT, model=model)
    result = subprocess.run(
        argv,
        cwd=project_dir,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=timeout,
        check=False,
    )
    init_skills: list[dict[str, Any]] = []
    init_slash: list[str] = []
    reply_text = ""
    for line in result.stdout.splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if event.get("type") == "system" and event.get("subtype") == "init":
            init_skills = [{"name": name} for name in event.get("skills", [])]
            init_slash = list(event.get("slash_commands", []))
        elif event.get("type") == "result":
            reply_text = str(event.get("result", ""))
    summary = summarize_discovery("claude", init_skills, project_dir, target_skills)
    summary["exit_code"] = result.returncode
    summary["slash_commands_matched"] = sorted(set(init_slash) & target_skills)
    summary["reply_sha256"] = sha256_text(reply_text)
    return summary


def _extract_reply_text(host: str, stdout: str, last_message_file: Path | None) -> tuple[str, dict[str, Any]]:
    meta: dict[str, Any] = {}
    if host == "codex":
        if last_message_file is not None and last_message_file.is_file():
            return last_message_file.read_text(encoding="utf-8"), meta
        chunks: list[str] = []
        for line in stdout.splitlines():
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            item = event.get("item") if isinstance(event, dict) else None
            if isinstance(item, dict) and item.get("type") == "agent_message":
                chunks.append(str(item.get("text", "")))
        return "\n".join(chunks), meta
    if host == "claude":
        turns: list[str] = []
        result_text = ""
        for line in stdout.splitlines():
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            if event.get("type") == "system" and event.get("subtype") == "init":
                meta["reported_model"] = event.get("model")
                meta["permission_mode"] = event.get("permissionMode")
            elif event.get("type") == "assistant":
                msg = event.get("message", {})
                if isinstance(msg, dict):
                    if msg.get("model"):
                        meta["reported_model"] = msg.get("model")
                    for block in msg.get("content", []):
                        if isinstance(block, dict) and block.get("type") == "text":
                            text = str(block.get("text", "")).strip()
                            if text:
                                turns.append(text)
            elif event.get("type") == "result":
                result_text = str(event.get("result", "")).strip()
        if result_text and (not turns or turns[-1] != result_text):
            turns.append(result_text)
        return "\n\n".join(turns), meta
    try:
        payload = json.loads(stdout)
    except json.JSONDecodeError:
        try:
            payload = _parse_trailing_json(stdout)
        except ValueError:
            return stdout, meta
    if isinstance(payload, dict):
        meta["event_count"] = payload.get("eventCount")
        meta["usage"] = payload.get("usage")
        return str(payload.get("response", "")), meta
    return stdout, meta


def cmd_prepare(args: argparse.Namespace) -> int:
    root = Path(args.repo_root).resolve()
    evidence_root = ensure_evidence_root(args.evidence_root)
    info = export_commit_and_install(root, args.rev, args.skill, args.host, evidence_root)
    print(json.dumps(info, ensure_ascii=False, indent=2))
    return 0


def cmd_discover(args: argparse.Namespace) -> int:
    root = Path(args.repo_root).resolve()
    project = Path(args.project).resolve()
    targets = set(args.skill)
    if targets == {"all"}:
        skills_dir = project.joinpath(*HOST_SKILL_SUBDIR[args.host])
        targets = {
            path.name
            for path in skills_dir.iterdir()
            if path.is_dir() and not path.name.startswith(".") and (path / "SKILL.md").is_file()
        }
    export_root = Path(args.export_root).resolve() if getattr(args, "export_root", None) else project.parent
    if args.host == "codex":
        summary = _discover_codex(root, project, targets, args.host_bin, export_root=export_root)
    elif args.host == "zcode":
        summary = _discover_zcode(project, targets, args.host_bin)
    else:
        summary = _discover_claude(project, targets, args.host_bin, args.model, args.timeout)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


def cmd_invoke(args: argparse.Namespace) -> int:
    root = Path(args.repo_root).resolve()
    project = Path(args.project).resolve()
    evidence_root = ensure_evidence_root(args.evidence_root)
    run_dir = evidence_root / f"run-{args.host}-attempt-{args.attempt}-{int(time.time())}"
    run_dir.mkdir(parents=True, exist_ok=True)

    cmd, extra_env = resolve_host_command(args.host, args.host_bin)
    ver = subprocess.run(
        [*cmd, "--version"],
        env=sanitized_env(extra=extra_env),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=15,
        check=False,
    )
    host_version = (ver.stdout or ver.stderr).strip().splitlines()[0] if (ver.stdout or ver.stderr).strip() else "unknown"

    last_msg = run_dir / "last_message.md" if args.host == "codex" else None
    argv = build_host_command(
        args.host,
        cmd,
        project,
        args.prompt,
        model=args.model,
        mode=args.mode,
        sandbox=args.sandbox,
        last_message_file=last_msg,
        permission_mode=args.permission_mode,
        max_budget_usd=args.max_budget_usd,
    )
    before_head, before_status = git_state(root)
    env = sanitized_env(extra=extra_env)
    cwd = project if args.host == "claude" else evidence_root
    started = time.monotonic()
    timed_out = False
    try:
        proc = subprocess.run(
            argv,
            cwd=cwd,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=args.timeout,
            check=False,
        )
        exit_code = proc.returncode
        stdout, stderr = proc.stdout, proc.stderr
    except subprocess.TimeoutExpired as exc:
        timed_out = True
        exit_code = 142
        stdout = exc.stdout if isinstance(exc.stdout, str) else (exc.stdout.decode("utf-8", errors="replace") if exc.stdout else "")
        stderr = exc.stderr if isinstance(exc.stderr, str) else (exc.stderr.decode("utf-8", errors="replace") if exc.stderr else "")
    elapsed = round(time.monotonic() - started, 3)
    after_head, after_status = git_state(root)

    (run_dir / "stdout.log").write_text(stdout, encoding="utf-8")
    (run_dir / "stderr.log").write_text(stderr, encoding="utf-8")
    reply_text, meta = _extract_reply_text(args.host, stdout, last_msg)
    (run_dir / "reply.txt").write_text(reply_text, encoding="utf-8")

    git_errors = check_git_clean_invariance(before_head, before_status, after_head, after_status)
    summary = {
        "host": args.host,
        "host_version": host_version,
        "attempt": args.attempt,
        "timed_out": timed_out,
        "exit_code": exit_code,
        "elapsed_seconds": elapsed,
        "prompt_sha256": sha256_text(args.prompt),
        "reply_sha256": sha256_text(reply_text),
        "model_route": meta.get("reported_model") or args.model or "host-default",
        "mode": args.mode if args.host == "zcode" else None,
        "sandbox": args.sandbox if args.host == "codex" else None,
        "permission_mode": meta.get("permission_mode") or args.permission_mode,
        "git_invariant": not git_errors,
        "git_errors": git_errors,
        "run_dir": str(run_dir),
    }
    (run_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if not git_errors else 1


def cmd_verify_super_eli5(args: argparse.Namespace) -> int:
    root = Path(args.repo_root).resolve()
    checker = root / "skills" / "super-eli5" / "scripts" / "check_audience.py"
    reply_text = Path(args.reply_file).read_text(encoding="utf-8")
    audience_exit: int | None = None
    audience_output = ""
    if args.artifact:
        result = subprocess.run(
            [sys.executable, str(checker), str(Path(args.artifact).resolve())],
            cwd=checker.parent.parent,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=15,
            check=False,
        )
        audience_exit = result.returncode
        audience_output = (result.stdout + result.stderr).strip()
    verdict = evaluate_super_eli5_verdict(reply_text, audience_exit, audience_output)
    print(json.dumps(verdict, ensure_ascii=False, indent=2))
    return 0 if verdict["verdict"] == "PASS" else 1


def cmd_check_redaction(args: argparse.Namespace) -> int:
    failed: dict[str, list[str]] = {}
    for raw_path in args.files:
        path = Path(raw_path)
        violations = check_redaction_text(path.read_text(encoding="utf-8"))
        if violations:
            failed[str(path)] = violations
    print(json.dumps({"clean": not failed, "violations": failed}, ensure_ascii=False, indent=2))
    return 0 if not failed else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p_prepare = sub.add_parser("prepare", help="export a commit via git archive and install skills with --mode link")
    p_prepare.add_argument("--repo-root", default=str(Path(__file__).resolve().parents[1]))
    p_prepare.add_argument("--rev", default="HEAD")
    p_prepare.add_argument("--host", required=True, choices=sorted(HOST_SKILL_SUBDIR))
    p_prepare.add_argument("--skill", action="append", required=True)
    p_prepare.add_argument("--evidence-root", default=None)

    p_discover = sub.add_parser("discover", help="read the host skill discovery catalog for an isolated project")
    p_discover.add_argument("--repo-root", default=str(Path(__file__).resolve().parents[1]))
    p_discover.add_argument("--host", required=True, choices=sorted(HOST_SKILL_SUBDIR))
    p_discover.add_argument("--project", required=True)
    p_discover.add_argument("--export-root", default=None)
    p_discover.add_argument("--skill", action="append", required=True)
    p_discover.add_argument("--host-bin", default=None)
    p_discover.add_argument("--model", default="haiku")
    p_discover.add_argument("--timeout", type=int, default=120)

    p_invoke = sub.add_parser("invoke", help="run one bounded headless host invocation outside the repo")
    p_invoke.add_argument("--repo-root", default=str(Path(__file__).resolve().parents[1]))
    p_invoke.add_argument("--host", required=True, choices=sorted(HOST_SKILL_SUBDIR))
    p_invoke.add_argument("--project", required=True)
    p_invoke.add_argument("--prompt", required=True)
    p_invoke.add_argument("--evidence-root", default=None)
    p_invoke.add_argument("--host-bin", default=None)
    p_invoke.add_argument("--model", default=None)
    p_invoke.add_argument("--mode", default="plan")
    p_invoke.add_argument("--sandbox", default="read-only")
    p_invoke.add_argument("--permission-mode", default=None)
    p_invoke.add_argument("--max-budget-usd", default=None)
    p_invoke.add_argument("--timeout", type=int, default=300)
    p_invoke.add_argument("--attempt", type=int, default=1)

    p_verify = sub.add_parser("verify-super-eli5", help="independently verify a super-eli5 artifact and v2 receipt")
    p_verify.add_argument("--repo-root", default=str(Path(__file__).resolve().parents[1]))
    p_verify.add_argument("--reply-file", required=True)
    p_verify.add_argument("--artifact", default=None)

    p_redact = sub.add_parser("check-redaction", help="scan receipt or summary files for private paths and secrets")
    p_redact.add_argument("files", nargs="+")

    args = parser.parse_args(argv)
    if args.command == "prepare":
        return cmd_prepare(args)
    if args.command == "discover":
        return cmd_discover(args)
    if args.command == "invoke":
        return cmd_invoke(args)
    if args.command == "verify-super-eli5":
        return cmd_verify_super_eli5(args)
    if args.command == "check-redaction":
        return cmd_check_redaction(args)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
