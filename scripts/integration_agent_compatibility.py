"""Plan and build Agent Compatibility without changing any host settings."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
from typing import Callable, NamedTuple

try:
    from . import integration_common as common
except ImportError:
    import integration_common as common

COMPONENT = "agent-compatibility"
SKILL = "check-agent-compatibility"
SCANNER_ROLE = "compatibility-scan-review"
UPSTREAM_SCAN = '1. Try the published scanner first with `npx -y agent-compatibility@latest --json "<path>"`.\n2. If you are clearly working inside the scanner source repo and the published package path fails for an environment reason, fall back to the local scanner entrypoint.\n3. Only say the scanner is unavailable after you have actually tried the published package, and the local fallback when it is clearly available.'
LOCKED_SCAN = (
    '1. Run `python3 "<absolute scanner script>" "<absolute repository path>"` '
    'using the two absolute paths supplied by the parent. The script invokes the locked CLI with JSON output.\n'
    '2. If the locked invocation fails, report its error and the unavailable scan.'
)


class PluginHost(NamedTuple):
    name: str
    paths: tuple[str, str, str]
    role_fields: tuple[str, ...] | None
    manifest_fields: Callable[[str, dict], dict]
    marketplace: Callable[[dict, dict], tuple[str, dict]] | None
    toolkit_native: bool = True
    qualify_roles: bool = False
    foreground_reviews: bool = False
    literal_report: bool = False
    project_config: tuple[str, str] | None = None

    def directories(self, layout: str) -> tuple[str, str]:
        return self.paths[1:] if layout == "project" else ("skills", "agents")

    def configure(self, output: Path, layout: str) -> None:
        if layout == "project" and self.project_config:
            path, text = self.project_config
            (output / path).write_text(text, encoding="utf-8")

    def role_definition(self, original: Path) -> tuple[str, str]:
        frontmatter, body = original.read_text(encoding="utf-8").split("\n---\n", 1)
        description = next(line.removeprefix("description: ") for line in frontmatter.splitlines()
                           if line.startswith("description: "))
        name = original.stem
        if name == SCANNER_ROLE:
            if body.count(UPSTREAM_SCAN) != 1:
                raise common.IntegrationError("upstream scanner instructions changed; review the runtime adapter")
            body = body.replace(UPSTREAM_SCAN, LOCKED_SCAN)
        if self.role_fields is None:
            return f"{name}.toml", (
                f'name = {json.dumps(name)}\ndescription = {json.dumps(description)}\n'
                f'developer_instructions = {json.dumps(body.strip(), ensure_ascii=False)}\n'
            )
        header = "\n".join(["---", f"name: {name}", f"description: {json.dumps(description)}", *self.role_fields, "---"])
        return original.name, f"{header}\n{body}"


def _codex_manifest(display_name: str, original: dict) -> dict:
    return {"skills": "./skills/", "interface": {
        "displayName": display_name,
        "shortDescription": "Review a repository's agent compatibility",
        "longDescription": original["description"],
        "developerName": "Cursor and Azhou AI Hub",
        "category": "Developer Tools",
        "capabilities": ["Read"],
    }}


def _codex_marketplace(original: dict, entry: dict) -> tuple[str, dict]:
    entry.update({"source": {"source": "local", "path": f"./{COMPONENT}"},
                  "policy": {"installation": "AVAILABLE", "authentication": "ON_INSTALL",
                             "products": ["CODEX"]}, "category": "Developer Tools"})
    market = {"name": "azhou-agent-compatibility", "interface": {"displayName": "Agent Compatibility"},
              "plugins": [entry]}
    return ".agents/plugins/marketplace.json", market


def _claude_marketplace(original: dict, entry: dict) -> tuple[str, dict]:
    entry.update({"source": f"./{COMPONENT}", "version": original["version"]})
    market = {"name": "azhou-agent-compatibility", "owner": {"name": "Azhou AI Hub"},
              "description": "Agent Compatibility from Azhou AI Hub", "plugins": [entry]}
    return ".claude-plugin/marketplace.json", market


_PROFILES = (
    PluginHost(
        "zcode", (".zcode-plugin/plugin.json", ".agents/skills", ".zcode/agents"),
        ("tools: [Read, Grep, Glob, Bash]",),
        lambda name, source: {"skills": "./skills/", "agents": "./agents/"},
        lambda source, entry: ("marketplace.json", {"name": "azhou-agent-compatibility", "plugins": [entry]}),
        literal_report=True,
    ),
    PluginHost(
        "codex", (".codex-plugin/plugin.json", ".agents/skills", ".codex/agents"),
        None, _codex_manifest, _codex_marketplace, toolkit_native=False,
        project_config=(".codex/config.toml", "[features]\nmulti_agent_v2 = true\n"),
    ),
    PluginHost(
        "claude-code", (".claude-plugin/plugin.json", ".claude/skills", ".claude/agents"),
        ("model: inherit", "tools: Read, Grep, Glob, Bash"),
        lambda name, source: {"license": "MIT", "author": source["author"]} if source else {},
        _claude_marketplace, qualify_roles=True, foreground_reviews=True,
    ),
    PluginHost(
        "antigravity", ("plugin.json", ".agents/skills", ".agents/agents"),
        ("model: inherit", "mainAgent: false", "subagent: true",
         "commandExecutionPolicy: sandbox", "tools: [read_file, run_command]"),
        lambda name, source: {"$schema": "https://antigravity.google/schemas/v1/plugin.json", "displayName": name},
        None,
    ),
)
_ADAPTERS = {profile.name: profile for profile in _PROFILES}
HOSTS = {name: profile.paths for name, profile in _ADAPTERS.items()}
LAYOUTS = {COMPONENT: ("project", "native", "marketplace"), "cursor-toolkit": ("project", "native")}


def plugin_host(component: str, host: str, layout: str) -> PluginHost:
    profile = _ADAPTERS.get(host)
    if profile is None or layout not in LAYOUTS.get(component, ()):
        raise common.IntegrationError("unknown host or layout")
    if layout == "marketplace" and not profile.marketplace:
        raise common.IntegrationError("Antigravity installs its native plugin directory directly")
    if component == "cursor-toolkit" and layout == "native" and not profile.toolkit_native:
        raise common.IntegrationError("build Codex's project layout for the Skill and roles")
    return profile


def git_object_id(kind: str, data: bytes) -> bytes:
    return hashlib.sha1(f"{kind} {len(data)}\0".encode() + data, usedforsecurity=False).digest()


def git_tree_id(root: Path) -> bytes:
    def order(path: Path) -> bytes:
        return (path.name + ("/" if path.is_dir() else "")).encode()

    entries = []
    for path in sorted(root.iterdir(), key=order):
        if path.is_dir():
            mode, identifier = b"40000", git_tree_id(path)
        else:
            mode = b"100755" if path.stat().st_mode & 0o111 else b"100644"
            identifier = git_object_id("blob", path.read_bytes())
        entries.append(mode + b" " + path.name.encode() + b"\0" + identifier)
    return git_object_id("tree", b"".join(entries))


def plan(host: str, layout: str, hub_root: Path) -> dict:
    return _plan(plugin_host(COMPONENT, host, layout), layout, hub_root)


def _plan(profile: PluginHost, layout: str, hub_root: Path) -> dict:
    lock = common.load_lock(COMPONENT, hub_root=hub_root)
    source = common.package_root(COMPONENT, hub_root=hub_root)
    if git_tree_id(source / "upstream").hex() != lock["upstream_tree"]:
        raise common.IntegrationError("pristine upstream tree does not match its pinned Git tree")
    inputs = {
        "package": common.plan_digest(lock),
        "adapter": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "host": profile.name,
        "layout": layout,
    }
    return {"status": "ready", **inputs, "source_commit": lock["commit"], "fingerprint": common.plan_digest(inputs)}


def build(host: str, layout: str, output: Path, hub_root: Path) -> dict:
    profile = plugin_host(COMPONENT, host, layout)
    result = _plan(profile, layout, hub_root)
    package = common.package_root(COMPONENT, hub_root=hub_root)
    upstream = package / "upstream"
    roles = [profile.role_definition(path) for path in sorted((upstream / "agents").glob("*.md"))]
    skill_source = (upstream / "skills" / SKILL / "SKILL.md").read_text(encoding="utf-8")
    skill_header, skill_body = skill_source.split("\n---\n", 1)
    skill_header = "\n".join(
        f"description: {json.dumps(line.removeprefix('description: '))}"
        if line.startswith("description: ") else line
        for line in skill_header.splitlines()
    )
    skill_text = f"{skill_header}\n---\n{skill_body}"
    dispatch = (
        "Use the host's native subagent dispatcher to start the four named roles. "
        "Pass the selected repository's absolute path to each role and wait for each result. "
        "For the scanner role also pass the absolute path of `scanner/scan.py` next to this Skill. "
        "If a named role cannot run, report which check did not execute.\n\n"
    )
    if skill_text.count("## Workflow\n\n") != 1:
        raise common.IntegrationError("upstream workflow changed; review the host dispatch adapter")
    skill_text = skill_text.replace("## Workflow\n\n", "## Workflow\n\n" + dispatch, 1)
    if profile.qualify_roles and layout != "project":
        for filename, _ in roles:
            role = Path(filename).stem
            skill_text = skill_text.replace(f"`{role}`", f"`{COMPONENT}:{role}`")
    try:
        output.mkdir()
    except FileExistsError as exc:
        raise common.IntegrationError("build output must be a new directory") from exc
    try:
        plugin = output / COMPONENT if layout == "marketplace" else output
        skills_path, agents_path = profile.directories(layout)
        skill = plugin / skills_path / SKILL
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text(skill_text, encoding="utf-8")
        scanner = skill / "scanner"
        scanner.mkdir()
        for filename in ("scan.py", "package.json", "package-lock.json"):
            shutil.copyfile(package / "scanner" / filename, scanner / filename)
        shutil.copyfile(upstream / "LICENSE", skill / "LICENSE")
        agents = plugin / agents_path
        agents.mkdir(parents=True)
        for filename, text in roles:
            (agents / filename).write_text(text, encoding="utf-8")
        profile.configure(output, layout)
        if layout != "project":
            original = json.loads((upstream / ".cursor-plugin" / "plugin.json").read_text(encoding="utf-8"))
            manifest = {key: original[key] for key in ("name", "version", "description")}
            manifest.update(profile.manifest_fields("Agent Compatibility", original))
            path = plugin / profile.paths[0]
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        if layout == "marketplace" and profile.marketplace is not None:
            entry = {"name": COMPONENT, "description": original["description"]}
            relative, market = profile.marketplace(original, entry)
            market_path = output / relative
            market_path.parent.mkdir(parents=True, exist_ok=True)
            market_path.write_text(json.dumps(market, indent=2) + "\n", encoding="utf-8")
        result["output"] = str(output)
        return result
    except BaseException:
        shutil.rmtree(output)
        raise


def main(argv: list[str], *, hub_root: Path = common.ROOT) -> int:
    parser = argparse.ArgumentParser(prog="azhou-ai-hub integrations agent-compatibility")
    parser.add_argument("action", choices=("plan", "build"))
    parser.add_argument("--host", choices=HOSTS, required=True)
    parser.add_argument("--layout", choices=LAYOUTS[COMPONENT], default="project")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    if args.action == "build" and args.output is None:
        parser.error("build requires --output")
    if args.action == "plan" and args.output is not None:
        parser.error("plan does not accept --output")
    try:
        result = (build(args.host, args.layout, args.output.absolute(), hub_root)
                  if args.action == "build" else plan(args.host, args.layout, hub_root))
    except OSError as exc:
        raise common.IntegrationError(f"Agent Compatibility build failed: {exc}") from exc
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0
