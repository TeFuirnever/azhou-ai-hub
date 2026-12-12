"""Assemble one Claude Code plugin without installing it or enabling integrations."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import tempfile

try:
    from . import integration_agent_compatibility as compatibility
    from . import integration_common as common
    from . import integration_cursor_toolkit as toolkit
except ImportError:
    import integration_agent_compatibility as compatibility
    import integration_common as common
    import integration_cursor_toolkit as toolkit

COMPONENT = "super-engineering-kit"
DISPLAY_NAME = "Super Engineering Kit"
VERSION = "0.1.0"
HOST = "claude-code"
COLLISIONS = {
    "skills": {"thermos", "thermo-nuclear-review", "thermo-nuclear-code-quality-review"},
    "agents": {"thermo-nuclear-review-subagent.md", "thermo-nuclear-code-quality-review-subagent.md"},
}
REGISTRATION_NAMES = {".mcp.json", "mcp.json", "mcp_config.json", "hooks.json", "plugin.json"}


def _pstack(root: Path) -> Path:
    return common.package_root("pstack", hub_root=root) / "harness" / "pstack" / HOST


def _plain_tree(directory: Path) -> None:
    for entry in [directory, *directory.rglob("*")]:
        if entry.is_symlink() or not (entry.is_dir() or entry.is_file()):
            raise common.IntegrationError(f"not a plain component tree: {entry.name}")


def plan(host: str, root: Path) -> dict:
    if host != HOST:
        raise common.IntegrationError("the one-plugin candidate currently supports Claude Code only")
    pstack = _pstack(root)
    _plain_tree(pstack)
    pstack_package = common.package_root("pstack", hub_root=root)
    meta = json.loads((pstack / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
    source = json.loads((pstack_package / "hub-package.json").read_text(encoding="utf-8"))
    if meta["version"] != source["version"]:
        raise common.IntegrationError("pstack native version differs from its source record")
    inputs = {
        "schema": "azhou-hub.engineering-kit.v1",
        "component": COMPONENT,
        "host": host,
        "version": VERSION,
        "components": {
            "pstack": {
                "version": source["version"], "source_commit": source["commit"],
                "native_tree": compatibility.git_tree_id(pstack).hex(),
            },
            "cursor-toolkit": {
                "version": "1.0.0", **toolkit.plan(host, "native", root),
            },
            "agent-compatibility": {
                "version": "1.0.0", **compatibility.plan(host, "native", root),
            },
        },
        "adapter_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "activation": {"hooks": False, "mcp": False},
        "distribution_files": {
            label: hashlib.sha256(path.read_bytes()).hexdigest()
            for label, path in {
                "README.md": root / "docs/super-engineering-kit.md",
                "LICENSE": root / "LICENSE",
                "pstack-NOTICE.md": pstack_package / "NOTICE.md",
                "pstack-NOTICE-skills.md": pstack_package / "NOTICE-skills.md",
            }.items()
        },
    }
    return {**inputs, "status": "ready", "fingerprint": common.plan_digest(inputs)}


def _rename_header(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    prefix, start, rest = text.partition("\n---\n")
    marker = f"name: {old}\n"
    if not start or not prefix.startswith("---\n") or (prefix+"\n").count(marker) != 1:
        raise common.IntegrationError(f"unexpected frontmatter for {old}")
    prefix = (prefix+"\n").replace(marker, f"name: {new}\n", 1).removesuffix("\n")
    path.write_text(prefix + start + rest, encoding="utf-8")


def _copy_surface(source: Path, destination: Path) -> None:
    _plain_tree(source)
    if any(path.name.lower() in REGISTRATION_NAMES for path in source.rglob("*")):
        raise common.IntegrationError(f"unexpected runtime registration in {source.name}")
    if source.is_dir():
        shutil.copytree(source, destination)
    else:
        shutil.copy2(source, destination)


def _adapt_pstack_for_kit(output: Path) -> None:
    for relative in (
        "skills/poteto-mode/SKILL.md", "skills/no-comments/SKILL.md",
        "skills/thermos/SKILL.md", "skills/poteto-help/SKILL.md",
        "docs/guide/01-setup.md", "docs/harness/claude-code.md",
    ):
        path = output / relative
        text = path.read_text(encoding="utf-8")
        text = text.replace("pstack-azhouzhou:", f"{COMPONENT}:")
        text = text.replace(
            'with `/plugin marketplace add <absolute-Hub-package-directory>`, then '
            '`/plugin install pstack-azhouzhou@azhou-hub`',
            'inside Super Engineering Kit; do not install the standalone pstack again',
        )
        text = text.replace(
            'run `/plugin marketplace add <absolute-Hub-package-directory>`, then '
            '`/plugin install pstack-azhouzhou@azhou-hub`',
            'use this Super Engineering Kit package without installing a second copy of pstack',
        )
        text = re.sub(
            r'(subagent_type: ")(poteto-agent|comment-sicko|thermo-nuclear-(?:code-quality-)?review-subagent)(")',
            rf"\g<1>{COMPONENT}:\g<2>\g<3>",
            text,
        )
        if relative.endswith("docs/harness/claude-code.md"):
            text = (
                "> In Super Engineering Kit, SessionStart is not registered. Use the sheet "
                "instructions directly when needed. All four pstack reviewer and worker "
                "roles belong to the `super-engineering-kit:` namespace.\n\n" + text
            )
        if "pstack-azhouzhou@" in text:
            raise common.IntegrationError(f"unmapped standalone install guidance: {relative}")
        path.write_text(text, encoding="utf-8")


def _join_components(output: Path, third_party: Path, compat: Path) -> None:
    for surface, expected in COLLISIONS.items():
        target = output / surface
        additional = third_party / surface
        existing = {path.name.casefold() for path in target.iterdir()}
        overlap = existing & {path.name.casefold() for path in additional.iterdir()}
        if overlap != expected:
            raise common.IntegrationError(f"{surface} collisions changed; review before building")
        for item in sorted(additional.iterdir()):
            alias = "cursor-toolkit-" + item.name if item.name in expected else item.name
            installed = target / alias
            if alias.casefold() in existing:
                raise common.IntegrationError(f"duplicate host entry: {alias}")
            _copy_surface(item, installed)
            if alias != item.name:
                if surface == "skills":
                    _rename_header(installed / "SKILL.md", item.name, alias)
                else:
                    _rename_header(installed, item.stem, installed.stem)
            existing.add(alias.casefold())
        for item in sorted((compat / surface).iterdir()):
            if item.name.casefold() in existing:
                raise common.IntegrationError(f"duplicate host entry: {item.name}")
            _copy_surface(item, target / item.name)
            existing.add(item.name.casefold())

    thermos = output / "skills/cursor-toolkit-thermos/SKILL.md"
    text = thermos.read_text(encoding="utf-8")
    reviewer = r"`cursor-toolkit:(thermo-nuclear-(?:code-quality-)?review-subagent)`"
    text, count = re.subn(reviewer, rf"`{COMPONENT}:cursor-toolkit-\1`", text)
    field = r'(subagent_type: ")(thermo-nuclear-(?:code-quality-)?review-subagent)(")'
    text, fields = re.subn(field, rf"\g<1>{COMPONENT}:cursor-toolkit-\g<2>\g<3>", text)
    if count != 2 or fields != 2:
        raise common.IntegrationError("Toolkit reviewer contract changed")
    thermos.write_text(text, encoding="utf-8")
    skill = output / "skills" / compatibility.SKILL / "SKILL.md"
    text = skill.read_text(encoding="utf-8")
    for role in sorted(path.stem for path in (compat / "agents").glob("*.md")):
        marker = f"`agent-compatibility:{role}`"
        if marker not in text:
            raise common.IntegrationError(f"Compatibility reviewer contract changed: {role}")
        text = text.replace(marker, f"`{COMPONENT}:{role}`")
    skill.write_text(text, encoding="utf-8")


def build(host: str, output: Path, root: Path) -> dict:
    receipt = plan(host, root)
    try:
        output.mkdir()
    except FileExistsError as exc:
        raise common.IntegrationError("build output must be a new directory") from exc
    try:
        pstack = _pstack(root)
        for surface in ("skills", "agents", "docs"):
            _copy_surface(pstack / surface, output / surface)
        _adapt_pstack_for_kit(output)
        with tempfile.TemporaryDirectory(prefix="azhou-kit-inputs-") as directory:
            staging = Path(directory)
            third_party, compat = staging / "toolkit", staging / "compat"
            toolkit.build(host, "native", third_party, root)
            compatibility.build(host, "native", compat, root)
            _join_components(output, third_party, compat)

        manifest = {
            "name": COMPONENT, "version": VERSION,
            "description": f"{DISPLAY_NAME}: pstack, Cursor Engineering Toolkit, and Agent Compatibility",
            "author": {"name": "Azhou AI Hub"}, "license": "MIT",
        }
        destination = output / ".claude-plugin/plugin.json"
        destination.parent.mkdir()
        destination.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        licenses = output / "licenses"
        licenses.mkdir()
        originals = {
            "pstack": pstack / "LICENSE",
            "agent-compatibility": common.package_root("agent-compatibility", hub_root=root) / "upstream/LICENSE",
            **{
                name: common.package_root("cursor-toolkit", hub_root=root) / "upstream" / name / "LICENSE"
                for name in toolkit.SELECTION
            },
        }
        for name, license_path in originals.items():
            shutil.copyfile(license_path, licenses / f"{name}.txt")
        shutil.copyfile(root / "LICENSE", output / "LICENSE")
        shutil.copyfile(root / "docs/super-engineering-kit.md", output / "README.md")
        notices = common.package_root("pstack", hub_root=root)
        for name in ("NOTICE.md", "NOTICE-skills.md"):
            shutil.copyfile(notices / name, output / f"pstack-{name}")
        (output / "components.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
        if plan(host, root)["fingerprint"] != receipt["fingerprint"]:
            raise common.IntegrationError("component inputs changed while building")
        return {**receipt, "output": str(output)}
    except BaseException:
        shutil.rmtree(output)
        raise


def main(argv: list[str], *, hub_root: Path = common.ROOT) -> int:
    parser = argparse.ArgumentParser(prog=f"azhou-ai-hub integrations {COMPONENT}")
    parser.add_argument("action", choices=("plan", "build"))
    parser.add_argument("--host", choices=(HOST,), required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    if (args.action == "build") != (args.output is not None):
        parser.error("build requires --output; plan does not take --output")
    result = build(args.host, args.output.absolute(), hub_root) if args.output else plan(args.host, hub_root)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0
