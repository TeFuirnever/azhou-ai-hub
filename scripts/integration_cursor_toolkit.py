"""Build host-specific Cursor engineering workflows from pristine upstream."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil

try:
    from . import integration_common as common
    from .integration_agent_compatibility import HOSTS, git_tree_id, role_definition
except ImportError:
    import integration_common as common
    from integration_agent_compatibility import HOSTS, git_tree_id, role_definition

COMPONENT = "cursor-toolkit"
SELECTION = {
    "cli-for-agent": ("cli-for-agents",),
    "cursor-team-kit": ("control-cli", "control-ui", "verify-this", "pr-review-canvas"),
    "thermos": ("thermos", "thermo-nuclear-review", "thermo-nuclear-code-quality-review"),
}


def adapt_review_canvas(skill: Path) -> None:
    instructions = skill / "SKILL.md"
    text = instructions.read_text(encoding="utf-8")
    old = "--paginate \\\n  --jq '[.[] | {key:"
    new = "--paginate --slurp \\\n  | jq '[.[][] | {key:"
    if text.count(old) != 1:
        raise common.IntegrationError("PR review pagination changed; review adapter")
    text = text.replace(old, new, 1)
    command = "gh api repos/{owner}/{repo}/pulls/{number}/files --paginate --slurp \\\n  | jq "
    if text.count(command) != 1:
        raise common.IntegrationError("PR review fetch command changed; review adapter")
    text = text.replace(command, "set -o pipefail\n" + command, 1)
    old_key = '(.filename | gsub("[^a-zA-Z0-9]"; "_"))'
    old_example = '<div data-diff="path_to_file_ts"></div>'
    old_card = 'data-diff="retryClient"'
    old_guidance = 'The diff data keys should match the `data-diff` attribute values in the HTML:'
    if any(text.count(s) != 1 for s in (old_key, old_example, old_card, old_guidance)):
        raise common.IntegrationError("PR review patch keys changed; review adapter")
    text = text.replace(old_key, '.filename', 1).replace(
        old_example, '<div data-diff="path/to/file.ts"></div>', 1
    ).replace(old_card, 'data-diff="retryClient.ts"', 1)
    text = text.replace(
        old_guidance,
        'The diff data keys are the exact filenames. Use the same filename in each '
        '`data-diff` attribute, HTML-escaping attribute values (including quotes and ampersands):',
        1,
    )
    instructions.write_text(text, encoding="utf-8")

    renderer = skill / "renderer.js"
    text = renderer.read_text(encoding="utf-8")
    old_filter = """  var filtered = lines.filter(function(l) {
    if (l.startsWith('--- ') || l.startsWith('+++ ') || l.startsWith('@@') || l.startsWith('diff ')) return true;
    return !isImport(l);
  });"""
    old_parse = """    if (line.startsWith('+')) {
      var ae ="""
    new_parse = """    if (isImport(line)) {
      if (!line.startsWith('+')) oL++;
      if (!line.startsWith('-')) nL++;
      pD = false; pA = false; continue;
    }
    if (line.startsWith('+')) {
      var ae ="""
    if text.count(old_filter) != 1 or text.count(old_parse) != 1:
        raise common.IntegrationError("PR review renderer changed; review adapter")
    renderer.write_text(text.replace(old_filter, "  var filtered = lines;", 1)
                        .replace(old_parse, new_parse, 1), encoding="utf-8")


def plan(host: str, layout: str, hub_root: Path) -> dict:
    if host not in HOSTS or layout not in ("project", "native"):
        raise common.IntegrationError("unknown host or layout")
    if host == "codex" and layout == "native":
        raise common.IntegrationError("build Codex's project layout for the Skill and roles")
    lock = common.load_lock(COMPONENT, hub_root=hub_root)
    package = common.package_root(COMPONENT, hub_root=hub_root)
    metadata = json.loads((package / "hub-package.json").read_text(encoding="utf-8"))
    trees = metadata.get("upstream_trees")
    if not isinstance(trees, dict) or set(trees) != set(SELECTION):
        raise common.IntegrationError("all three upstream tree identities are required")
    for name, expected in trees.items():
        if git_tree_id(package / "upstream" / name).hex() != expected:
            raise common.IntegrationError(f"pristine upstream tree changed: {name}")
    inputs = {
        "package": common.plan_digest(lock),
        "adapter": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "role_adapter": hashlib.sha256(Path(__file__).with_name("integration_agent_compatibility.py").read_bytes()).hexdigest(),
        "host": host,
        "layout": layout,
    }
    return {"status": "ready", **inputs, "source_commit": lock["commit"],
            "fingerprint": common.plan_digest(inputs)}


def build(host: str, layout: str, output: Path, hub_root: Path) -> dict:
    receipt = plan(host, layout, hub_root)
    upstream = common.package_root(COMPONENT, hub_root=hub_root) / "upstream"
    manifest_path, project_skills, project_agents = HOSTS[host]
    try:
        output.mkdir()
    except FileExistsError as exc:
        raise common.IntegrationError("build output must be a new directory") from exc
    try:
        skills_path, agents_path = (project_skills, project_agents) if layout == "project" else ("skills", "agents")
        skills = output / skills_path
        skills.mkdir(parents=True)
        for component, names in SELECTION.items():
            for name in names:
                destination = skills / name
                shutil.copytree(upstream / component / "skills" / name, destination)
                shutil.copyfile(upstream / component / "LICENSE", destination / "LICENSE")
        adapt_review_canvas(skills / "pr-review-canvas")
        thermos = skills / "thermos" / "SKILL.md"
        text = thermos.read_text(encoding="utf-8")
        marker = "## Workflow\n"
        if text.count(marker) != 1:
            raise common.IntegrationError("Thermos workflow changed; review dispatch adapter")
        guidance = (
            "\nUse this host's native subagent dispatcher for the two named reviewers. "
            "Provide each reviewer the same diff and file context, and wait for both. "
            "Require each reported finding to cite the actual changed file and lines, "
            "and distinguish observed evidence from unverified hypotheses. "
            "Check cited evidence before combining the reports. "
            "Verify numerical claims and proposed fixes against concrete examples, "
            "including relevant boundary and rounding cases. If verification is unavailable, "
            "label the claim or fix unverified; do not assert behavioral equivalence. "
            "When the user requests a read-only review, do not write files, notes, or memories, "
            "including outside the project; apply the same constraint to each reviewer. "
            "If either reviewer cannot run, report the missing review. "
            "Do not publish comments or merge without the user's authorization.\n"
        )
        if host == "claude-code" and layout == "native":
            guidance += (
                "Use the plugin-qualified reviewer types "
                "`cursor-toolkit:thermo-nuclear-review-subagent` and "
                "`cursor-toolkit:thermo-nuclear-code-quality-review-subagent`; "
                "do not substitute similarly named roles from another plugin.\n"
            )
        thermos.write_text(text.replace(marker, marker + guidance, 1), encoding="utf-8")
        agents = output / agents_path
        agents.mkdir(parents=True)
        for original in sorted((upstream / "thermos" / "agents").glob("*.md")):
            filename, role = role_definition(original, host)
            (agents / filename).write_text(role, encoding="utf-8")
        if host == "codex":
            (output / ".codex" / "config.toml").write_text("[features]\nmulti_agent_v2 = true\n", encoding="utf-8")
        if layout == "native":
            manifest = {"name": COMPONENT, "version": "1.0.0",
                        "description": "Cursor engineering verification and review workflows"}
            if host == "antigravity":
                manifest.update({"$schema": "https://antigravity.google/schemas/v1/plugin.json",
                                 "displayName": "Cursor Engineering Toolkit"})
            elif host == "zcode":
                manifest.update({"skills": "./skills/", "agents": "./agents/"})
            manifest["license"] = "MIT"
            path = output / manifest_path
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
            shutil.copyfile(upstream / "thermos" / "LICENSE", output / "LICENSE")
            shutil.copyfile(common.package_root(COMPONENT, hub_root=hub_root) / "README.md", output / "README.md")
        if plan(host, layout, hub_root)["fingerprint"] != receipt["fingerprint"]:
            raise common.IntegrationError("inputs changed while building; discard the output and retry")
        return {**receipt, "output": str(output)}
    except BaseException:
        shutil.rmtree(output)
        raise


def main(argv: list[str], *, hub_root: Path = common.ROOT) -> int:
    parser = argparse.ArgumentParser(prog="azhou-ai-hub integrations cursor-toolkit")
    parser.add_argument("action", choices=("plan", "build"))
    parser.add_argument("--host", choices=HOSTS, required=True)
    parser.add_argument("--layout", choices=("project", "native"), default="project")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    if (args.action == "build") != (args.output is not None):
        parser.error("build requires --output; plan does not accept it")
    try:
        result = (build(args.host, args.layout, args.output.absolute(), hub_root)
                  if args.action == "build" else plan(args.host, args.layout, hub_root))
    except OSError as exc:
        raise common.IntegrationError(f"Cursor toolkit build failed: {exc}") from exc
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0
