"""Assemble a native plugin without installing it or enabling integrations."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import uuid

try:
    from . import engineering_kit_catalog as catalog
    from . import engineering_kit_workflow_projection as workflows
    from . import integration_agent_compatibility as compatibility
    from . import integration_common as common
    from . import integration_cursor_toolkit as toolkit
    from . import integration_pstack_antigravity as antigravity
except ImportError:
    import engineering_kit_catalog as catalog
    import engineering_kit_workflow_projection as workflows
    import integration_agent_compatibility as compatibility
    import integration_common as common
    import integration_cursor_toolkit as toolkit
    import integration_pstack_antigravity as antigravity

COMPONENT = "super-engineering-kit"
DISPLAY_NAME = "Super Engineering Kit"
VERSION = "0.1.0"
CODEX = "codex"
COLLISIONS = {
    "skills": catalog.TOOLKIT_COLLISIONS,
    "agents": {"thermo-nuclear-review-subagent.md", "thermo-nuclear-code-quality-review-subagent.md"},
}
REGISTRATION_NAMES = {".mcp.json", "mcp.json", "mcp_config.json", "hooks.json", "plugin.json"}


class CodexKit:
    marketplace = False
    host = CODEX
    source_tree = CODEX
    source_manifest = manifest = ".codex-plugin/plugin.json"
    toolkit_layout = "project"
    toolkit_dirs = {"skills": ".agents/skills", "agents": ".codex/agents"}
    role_mode = "explicit"
    role_dir = "project-roles/agents"
    role_suffix = ".toml"
    namespace = ""
    quote = '\\"'
    manifest_fields = {"skills": "./skills/", "interface": {
        "displayName": DISPLAY_NAME,
        "shortDescription": "Project engineering, reviews, and compatibility",
        "developerName": "Azhou AI Hub",
        "category": "Developer Tools",
    }}

    def component_plans(self, root: Path) -> dict:
        return {
            "cursor-toolkit": {"version": "1.0.0", **toolkit.plan(self.host, self.toolkit_layout, root)},
            "agent-compatibility": {"version": "1.0.0", **compatibility.plan(self.host, "native", root)},
        }

    def populate(self, root: Path, pstack: Path, output: Path,
                 projected: tuple[catalog.Projection, ...]) -> None:
        for surface in ("skills", "docs", "agents"):
            _copy_surface(pstack / surface, output / surface)
        (output / self.role_dir).mkdir(parents=True)
        with tempfile.TemporaryDirectory(prefix="azhou-kit-inputs-") as directory:
            staging = Path(directory)
            third_party, compat = staging / "toolkit", staging / "compat"
            toolkit.build(self.host, self.toolkit_layout, third_party, root)
            compatibility.build(self.host, "native", compat, root)
            _join_components(output, third_party, compat, self)

    project_skills = staticmethod(catalog.codex_projections)

    def rename_role(self, item: Path, installed: Path) -> None:
        text = installed.read_text(encoding="utf-8")
        marker = f'name = "{item.stem}"\n'
        if text.count(marker) != 1:
            raise common.IntegrationError("unexpected Codex role identity")
        installed.write_text(text.replace(marker, f'name = "{installed.stem}"\n', 1), encoding="utf-8")

    def finish(self, thermos: Path, skill: Path, compat: Path) -> None:
        for selected in (thermos, skill):
            note = (
                "> Codex does not register the accompanying project roles when this plugin is installed. "
                "If a required role is unavailable or resolves outside the selected project, stop that "
                "dispatch and explain how to enable the exact project role. Do not substitute a role.\n\n"
            )
            content = selected.read_text(encoding="utf-8")
            index = content.index("\n---\n")+5
            selected.write_text(content[:index]+"\n"+note+content[index:], encoding="utf-8")


class PortableKit:
    marketplace = False
    """Shared skills-only projection; each host supplies a native source and guide."""
    role_mode = "unsupported"
    pstack_guide_links: frozenset[str] = frozenset()
    canvas_title = "Pi"
    pstack_guide_notice = b""

    def component_plans(self, root: Path) -> dict:
        toolkit_root = common.package_root("cursor-toolkit", hub_root=root)
        return {
            "cursor-toolkit": {
                "version": "1.0.0",
                **toolkit.plan_portable_skills(self.host, root),
                "review_canvas": {name: hashlib.sha256((toolkit_root / name).read_bytes()).hexdigest()
                                  for name in ("render_pi_review_canvas.py", "pi-review-canvas.md")},
            },
            "agent-compatibility": {"version": "1.0.0", **compatibility.plan_scanner_only(self.host, root)},
        }

    def populate(self, root: Path, pstack: Path, output: Path,
                 projected: tuple[catalog.Projection, ...]) -> None:
        skills = output / "skills"
        skills.mkdir()
        by_id = {projection.id: projection for projection in projected}
        self.populate_pstack(pstack, output, projected)
        self.project_verifier(skills, by_id.get(catalog.SkillId("pstack", "", "create-verification-skill")))
        upstream = common.package_root("cursor-toolkit", hub_root=root) / "upstream"
        for projection in projected:
            if projection.id.component != "cursor-toolkit":
                continue
            name = projection.id.name
            if name == "pr-review-canvas":
                continue
            component = projection.id.namespace
            alias = projection.native_name
            target = skills / alias
            _copy_skill(upstream / component / "skills" / name, target)
            if alias != name:
                _rename_header(target / "SKILL.md", name, alias)
            shutil.copyfile(upstream / component / "LICENSE", target / "LICENSE")

        canvas_projection = by_id.get(catalog.SkillId("cursor-toolkit", "cursor-team-kit", "pr-review-canvas"))
        if canvas_projection:
            canvas = skills / canvas_projection.native_name
            canvas_source = upstream / "cursor-team-kit"
            _copy_skill(canvas_source / "skills" / "pr-review-canvas", canvas)
            toolkit.adapt_review_canvas(canvas)
            renderer = canvas / "renderer.js"
            renderer.write_bytes(renderer.read_bytes().replace(b"\r\n", b"\n"))
            toolkit_root = upstream.parent
            for source, target in (("pi-review-canvas.md", "SKILL.md"),
                                   ("render_pi_review_canvas.py", "render_pi_review_canvas.py")):
                shutil.copyfile(toolkit_root / source, canvas / target)
            if self.canvas_title != "Pi":
                body = (canvas / "SKILL.md").read_bytes()
                heading = b"# PR Review Canvas for Pi"
                if body.count(heading) != 1:
                    raise common.IntegrationError("unexpected offline review canvas heading")
                (canvas / "SKILL.md").write_bytes(body.replace(
                    heading, f"# PR Review Canvas for {self.canvas_title}".encode(), 1))
            shutil.copyfile(canvas_source / "LICENSE", canvas / "LICENSE")

        _populate_scanner_only(root, skills, by_id.get(catalog.SCANNER))

    def populate_pstack(self, pstack: Path, output: Path,
                        projected: tuple[catalog.Projection, ...]) -> None:
        skills = output / "skills"
        for projection in projected:
            if projection.id.component != "pstack":
                continue
            name = projection.id.name
            _copy_skill(pstack / "skills" / name, skills / projection.native_name)
            if name in self.pstack_guide_links:
                skill = skills / projection.native_name / "SKILL.md"
                original = skill.read_bytes()
                frontmatter = re.match(rb"\A---\r?\n.*?^---(\r?\n)", original, re.DOTALL | re.MULTILINE)
                if not frontmatter:
                    raise common.IntegrationError(f"unexpected frontmatter for {name}")
                newline = frontmatter[1]
                skill.write_bytes(original[:frontmatter.end()] + newline + self.pstack_guide_notice + newline
                                  + original[frontmatter.end():])

    def project_verifier(self, skills: Path, verifier_projection: catalog.Projection | None) -> None:
        if verifier_projection:
            verifier = skills / verifier_projection.native_name / "SKILL.md"
            source = verifier.read_bytes()
            cursor_path = b".cursor/skills/verify-<app>/"
            maintenance = (b"Point the user at `/maintain-verification-skill` for keeping the map honest "
                           b"as the app changes. Suggest a cadence only if they ask.")
            write_target = b"Write `.agents/skills/verify-<app>/SKILL.md`"
            if source.count(cursor_path) != 3 or source.count(maintenance) != 1:
                raise common.IntegrationError("unexpected verification Skill source")
            rewritten = source.replace(cursor_path, b".agents/skills/verify-<app>/")
            if rewritten.count(write_target) != 1:
                raise common.IntegrationError("unexpected verification Skill write instruction")
            verifier.write_bytes(rewritten.replace(
                write_target,
                b"Use only the user's selected and trusted project. Confirm the write scope before "
                b"creating a new Skill. Existing or symlinked destinations, symlinked parent directories, "
                b"and paths outside the selected project are not valid targets. " + write_target,
            ).replace(
                maintenance,
                ("Give the user the rerun command for the generated Skill. The upstream maintenance "
                f"workflow is not included in {self.canvas_title} because independent dispatch is not available.").encode(),
            ))


class PiKit(PortableKit):
    host = "pi"
    source_tree = "skills-root"
    source_manifest = "plugin.json"
    manifest = "package.json"
    role_mode = "unsupported"
    manifest_fields = {"pi": {"skills": ["./skills"]}}
    project_skills = staticmethod(catalog.pi_projections)

    pstack_guide_notice = (b"Read [the Pi skills-only guide](../../docs/harness/skills-root.md) "
                           b"before applying this Skill.")
    pstack_guide_links = frozenset({
        "principle-build-the-lever",
        "principle-guard-the-context-window",
        "principle-never-block-on-the-human",
    })

    def populate_pstack(self, pstack: Path, output: Path,
                        projected: tuple[catalog.Projection, ...]) -> None:
        super().populate_pstack(pstack, output, projected)
        names = frozenset(item.id.name for item in projected if item.id.component == "pstack")
        for item in projected:
            if item.id.component == "pstack" and item.id.name in workflows.WORKFLOWS:
                skill = output / "skills" / item.native_name / "SKILL.md"
                skill.write_bytes(workflows.project(item.id.name, skill.read_bytes(), names))
        if "statechart" in names:
            entry = output / "skills/statechart/scripts/check-tla.mjs"
            entry.write_bytes(workflows.STATECHART_ENTRYPOINT.encode("utf-8"))
        if "babysit" in names:
            scripts = output / "skills/babysit/scripts"
            scripts.mkdir()
            source = pstack / "skills/poteto-mode/scripts"
            watcher = scripts / "watch-pr"
            watcher.mkdir()
            for filename in ("cli.ts", "github.ts", "policy.ts", "render.ts", "types.ts"):
                shutil.copy2(source / "watch-pr" / filename, watcher / filename)
            for filename in ("package.json", "bun.lock"):
                shutil.copy2(source / filename, scripts / filename)
            (scripts / "observe.ts").write_bytes(workflows.BABYSIT_ENTRYPOINT.encode("utf-8"))
        guide = output / "docs/harness/skills-root.md"
        guide.parent.mkdir(parents=True)
        guide.write_text(
            "# pstack in Pi\n\n"
            "Load another packaged Skill with `/skill:<name>`. This package supplies Skills only. "
            "Use the current Pi session's approved tools. If a needed capability is unavailable, "
            "report the missing capability rather than opening another session or choosing a substitute model.\n\n"
            "Do not delegate or start a second session from this package. For optional worker steps, use a "
            "bounded single-session review instead. Use a deterministic local check for the Build the Lever "
            "principle and read or summarize one bounded slice at a time for Guard the Context Window. "
            "Proceed without blocking only for authorized, reversible local work. A Skill is not explicit "
            "authorization to commit, publish, send messages, or change shared state. For technical writing, "
            "load the companion with `/skill:unslop`.\n",
            encoding="utf-8",
        )


class AntigravityKit(PortableKit):
    host = "antigravity"
    source_tree = CODEX
    source_manifest = "plugin.json"
    manifest = "plugin.json"
    manifest_fields = compatibility.plugin_host("agent-compatibility", host, "native").manifest_fields(
        DISPLAY_NAME, {})
    project_skills = staticmethod(catalog.antigravity_projections)
    canvas_title = "Antigravity"

    def component_plans(self, root: Path) -> dict:
        plans = super().component_plans(root)
        source = antigravity.plan(root)
        plans["pstack"] = {"antigravity_adapter": {
            "source_lock_sha256": source["source_lock_sha256"],
            "adapter_inputs": source["adapter_inputs"],
            "implementation_sha256": hashlib.sha256(Path(antigravity.__file__).read_bytes()).hexdigest(),
        }}
        return plans

    def populate_pstack(self, pstack: Path, output: Path,
                        projected: tuple[catalog.Projection, ...]) -> None:
        source = pstack.parents[2] / "tools/build-antigravity.mjs"
        with tempfile.TemporaryDirectory(prefix="azhou-kit-antigravity-") as directory:
            staged = Path(directory).resolve() / "plugin"
            try:
                subprocess.run(["node", str(source), str(staged)], check=True,
                               capture_output=True, text=True, encoding="utf-8")
            except (OSError, subprocess.CalledProcessError) as exc:
                raise common.IntegrationError("Antigravity pstack staging failed") from exc
            super().populate_pstack(staged, output, projected)
        guide = output / "docs/harness/antigravity.md"
        guide.parent.mkdir(parents=True)
        guide.write_text(
            "# Super Engineering Kit in Antigravity\n\n"
            "This package supplies Skills only. Use the current host's approved tools and the selected "
            "project's authorized paths. No agent roles, SessionStart hooks, MCP servers or background "
            "workers are registered. Apply standalone review rubrics in the current session; this is "
            "not independent dispatch. If a required worker, tool or model is unavailable, report the "
            "hold without a substitute role, model or transport.\n\n"
            "For optional worker steps, use a bounded single-session review. Use a deterministic local "
            "check for Build the Lever and read or summarize one bounded slice at a time for Guard "
            "the Context Window. A Skill is not authorization to commit, publish, send messages, "
            "install tools or change shared state. Do not access another project's sessions. "
            "Use the host's discovered Skill names, including the unslop companion for technical "
            "writing. No persistent model-sheet or live browser service is supplied.\n",
            encoding="utf-8",
        )


def _populate_scanner_only(root: Path, skills: Path,
                           projection: catalog.Projection | None) -> None:
    if projection is not None:
        scanner = skills / projection.native_name
        scanner.mkdir()
        (scanner / "SKILL.md").write_text(
            "---\nname: scan-agent-compatibility\n"
            "description: Run the locked deterministic Agent Compatibility scanner on a selected repository.\n"
            "disable-model-invocation: true\n---\n\n"
            "# Scan agent compatibility\n\n"
            "This is a scanner-only check, not the full four-reviewer Agent Compatibility workflow. "
            "Do not launch reviewers or report the combined compatibility score.\n\n"
            "With the user's selected repository, run `python3 /absolute/path/to/scanner/scan.py "
            "/absolute/path/to/repository`. Resolve `scanner/scan.py` relative to this Skill. "
            "The scanner may fetch locked npm dependencies in a temporary directory. "
            "If this is not allowed or scanning fails, report that the check did not run. "
            "Report the scanner findings as observed; do not claim startup, tests or docs were validated.\n",
            encoding="utf-8",
        )
        package = common.package_root("agent-compatibility", hub_root=root)
        compatibility.copy_locked_scanner(package, scanner)


class ZCodeKit(PortableKit):
    host = "zcode"
    source_tree = host
    source_manifest = "plugin.json"
    manifest = ".zcode-plugin/plugin.json"
    manifest_fields = {"skills": "./skills/"}
    marketplace = True
    canvas_title = "ZCode"
    project_skills = staticmethod(catalog.zcode_projections)
    pstack_guide_links = catalog.ZCODE_PSTACK
    pstack_guide_notice = b"Read [the ZCode skills-only guide](../../docs/harness/zcode.md) before applying this Skill."

    def populate_pstack(self, pstack: Path, output: Path,
                        projected: tuple[catalog.Projection, ...]) -> None:
        super().populate_pstack(pstack, output, projected)
        guide = output / "docs/harness/zcode.md"
        guide.parent.mkdir(parents=True)
        guide.write_text(
            "# Super Engineering Kit in ZCode\n\n"
            "Use the current host's approved tools and selected project. "
            "This skills-only projection registers no agents, hooks, MCP servers or commands. "
            "Apply principles in the current session with bounded local checks. "
            "If a required independent worker or tool is absent, report the hold; do not substitute "
            "a role, provider or transport. Skill text is not authorization to install, publish, "
            "write outside the project or change shared state. Load a companion by its discovered "
            "qualified name.\n",
            encoding="utf-8",
        )


KitAdapter = CodexKit | PiKit | AntigravityKit | ZCodeKit
_ADAPTERS = {adapter.host: adapter for adapter in (CodexKit, PiKit, AntigravityKit, ZCodeKit)}
HOST_MANIFESTS = {host: adapter.manifest for host, adapter in _ADAPTERS.items()}


def kit_adapter(host: str) -> KitAdapter:
    try:
        return _ADAPTERS[host]()
    except KeyError:
        raise common.IntegrationError("unsupported host for the one-plugin candidate") from None


def _pstack(root: Path, host: str) -> Path:
    return common.package_root("pstack", hub_root=root) / "harness" / "pstack" / host


def _plain_tree(directory: Path) -> None:
    for entry in [directory, *directory.rglob("*")]:
        if entry.is_symlink() or not (entry.is_dir() or entry.is_file()):
            raise common.IntegrationError(f"not a plain component tree: {entry.name}")


def plan(host: str, root: Path) -> dict:
    return _plan(kit_adapter(host), root)


def _catalog_for(adapter: KitAdapter, root: Path) -> tuple[catalog.ResolvedSkill, ...]:
    source = _pstack(root, "skills-root") / "skills"
    if source.is_symlink() or not source.is_dir():
        raise common.IntegrationError("invalid pstack Skill inventory directory")
    names = []
    for path in source.iterdir():
        skill = path / "SKILL.md"
        if path.is_symlink() or not path.is_dir() or skill.is_symlink() or not skill.is_file():
            raise common.IntegrationError(f"invalid pstack source Skill: {path.name}")
        names.append(path.name)
    try:
        entries = catalog.inventory(names, toolkit.SELECTION, compatibility.SKILL)
        return catalog.resolve(entries, adapter.project_skills(entries))
    except catalog.CatalogError as exc:
        raise common.IntegrationError(str(exc)) from exc


def _packaged(rows: tuple[catalog.ResolvedSkill, ...]) -> tuple[catalog.Projection, ...]:
    return tuple(row.projection for row in rows
                 if row.gate == catalog.Gate.PACKAGED and row.projection is not None)


def _check_projection_layout(output: Path, projected: tuple[catalog.Projection, ...]) -> None:
    expected = {item.native_name for item in projected}
    actual = set()
    for path in (output / "skills").iterdir():
        skill = path / "SKILL.md"
        if path.is_symlink() or not path.is_dir() or skill.is_symlink() or not skill.is_file():
            raise common.IntegrationError(f"invalid built Skill projection: {path.name}")
        _skill_name_field(skill, path.name)
        actual.add(path.name)
    if actual != expected:
        raise common.IntegrationError("built Skill projections differ from reviewed catalog: missing "
                                      + ", ".join(sorted(expected - actual))
                                      + "; added " + ", ".join(sorted(actual - expected)))


def _plan(adapter: KitAdapter, root: Path,
          rows: tuple[catalog.ResolvedSkill, ...] | None = None) -> dict:
    host = adapter.host
    if rows is None:
        rows = _catalog_for(adapter, root)
    pstack = _pstack(root, adapter.source_tree)
    _plain_tree(pstack)
    pstack_package = common.package_root("pstack", hub_root=root)
    meta = json.loads((pstack / adapter.source_manifest).read_text(encoding="utf-8"))
    source = json.loads((pstack_package / "hub-package.json").read_text(encoding="utf-8"))
    if meta["version"] != source["version"]:
        raise common.IntegrationError("pstack native version differs from its source record")
    component_plans = adapter.component_plans(root)
    pstack_projection = component_plans.pop("pstack", {})
    inputs = {
        "schema": "azhou-hub.engineering-kit.v1",
        "component": COMPONENT,
        "host": host,
        "version": VERSION,
        "components": {
            "pstack": {
                "version": source["version"], "source_commit": source["commit"],
                "native_tree": compatibility.git_tree_id(pstack).hex(),
                **pstack_projection,
            },
            **component_plans,
        },
        "adapter_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "workflow_projection_sha256": hashlib.sha256(Path(workflows.__file__).read_bytes()).hexdigest(),
        "catalog": {
            "schema": "azhou-hub.engineering-kit-catalog.v1",
            "implementation_sha256": hashlib.sha256(Path(catalog.__file__).read_bytes()).hexdigest(),
            "skills": [row.record() for row in rows],
        },
        "activation": {"hooks": False, "mcp": False,
                       "project_roles": adapter.role_mode},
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


def _skill_name_field(path: Path, expected: str) -> tuple[list[bytes], int]:
    lines = path.read_bytes().splitlines(keepends=True)
    available = [line.rstrip(b"\r\n") for line in lines]
    marker = f"name: {expected}".encode()
    if not available or available[0] != b"---" or b"---" not in available[1:]:
        raise common.IntegrationError(f"unexpected frontmatter for {expected}")
    end = available.index(b"---", 1)
    matches = []
    for index in range(1, end):
        line = available[index]
        if not line or line.startswith((b" ", b"\t", b"#")):
            continue
        field = re.match(rb"([A-Za-z0-9_-]+):(?:[ \t]|$)", line)
        if field is None:
            raise common.IntegrationError(f"unexpected frontmatter for {expected}")
        if field[1] == b"name":
            matches.append(index)
    if len(matches) != 1 or available[matches[0]] != marker:
        raise common.IntegrationError(f"unexpected frontmatter for {expected}")
    for line in available[matches[0] + 1:end]:
        if not line.strip() or line.lstrip().startswith(b"#"):
            continue
        if line.startswith((b" ", b"\t")):
            raise common.IntegrationError(f"unexpected frontmatter for {expected}")
        break
    return lines, matches[0]


def _rename_header(path: Path, old: str, new: str) -> None:
    lines, index = _skill_name_field(path, old)
    marker = f"name: {old}".encode()
    lines[index] = f"name: {new}".encode() + lines[index][len(marker):]
    path.write_bytes(b"".join(lines))

def _copy_surface(source: Path, destination: Path) -> None:
    _plain_tree(source)
    if any(path.name.lower() in REGISTRATION_NAMES for path in source.rglob("*")):
        raise common.IntegrationError(f"unexpected runtime registration in {source.name}")
    if source.is_dir():
        shutil.copytree(source, destination)
    else:
        shutil.copy2(source, destination)


def _copy_skill(source: Path, destination: Path) -> None:
    if destination.exists() or not (source / "SKILL.md").is_file():
        raise common.IntegrationError(f"duplicate or missing Skill: {destination.name}")
    _copy_surface(source, destination)


def _join_components(output: Path, third_party: Path, compat: Path, adapter: CodexKit) -> None:
    for surface, aliases in COLLISIONS.items():
        target = output / (adapter.role_dir if surface == "agents" else surface)
        additional = third_party / adapter.toolkit_dirs[surface]
        expected = aliases if target == output / surface else set()
        existing = {path.name.casefold() for path in target.iterdir()}
        overlap = existing & {path.name.casefold() for path in additional.iterdir()}
        if overlap != expected:
            raise common.IntegrationError(f"{surface} collisions changed; review before building")
        for item in sorted(additional.iterdir()):
            identity = item.with_suffix(".md").name if surface == "agents" else item.name
            alias = "cursor-toolkit-" + item.name if identity in aliases else item.name
            installed = target / alias
            if alias.casefold() in existing:
                raise common.IntegrationError(f"duplicate host entry: {alias}")
            copier = _copy_skill if surface == "skills" else _copy_surface
            copier(item, installed)
            if alias != item.name:
                if surface == "skills":
                    _rename_header(installed / "SKILL.md", item.name, alias)
                else:
                    adapter.rename_role(item, installed)
            existing.add(alias.casefold())
        for item in sorted((compat / surface).iterdir()):
            if item.name.casefold() in existing:
                raise common.IntegrationError(f"duplicate host entry: {item.name}")
            copier = _copy_skill if surface == "skills" else _copy_surface
            copier(item, target / item.name)
            existing.add(item.name.casefold())

    thermos = output / "skills/cursor-toolkit-thermos/SKILL.md"
    text = thermos.read_text(encoding="utf-8")
    field = r'(subagent_type: ")(thermo-nuclear-(?:code-quality-)?review-subagent)(")'
    text, fields = re.subn(field, rf"\g<1>{adapter.namespace}cursor-toolkit-\g<2>\g<3>", text)
    if fields != 2:
        raise common.IntegrationError("Toolkit reviewer contract changed")
    role_dir = output / adapter.role_dir
    role_suffix = adapter.role_suffix
    for source in sorted(COLLISIONS["agents"]):
        reviewer_name = Path(source).stem
        rubric = reviewer_name.removesuffix("-subagent")
        aliased_rubric = f"cursor-toolkit-{rubric}"
        rubric_link = f"../{rubric}/SKILL.md"
        if text.count(rubric_link) != 1:
            raise common.IntegrationError(f"Toolkit rubric link changed: {rubric}")
        text = text.replace(rubric_link, f"../{aliased_rubric}/SKILL.md")

        role = role_dir / f"cursor-toolkit-{reviewer_name}{role_suffix}"
        role_text = role.read_text(encoding="utf-8")
        rubric_reference = f"`{rubric}` skill (shipped in the Thermos plugin)"
        if role_text.count(rubric_reference) != 1:
            raise common.IntegrationError(f"Toolkit role rubric changed: {rubric}")
        role_text = role_text.replace(
            rubric_reference,
            f"`{aliased_rubric}` skill in Super Engineering Kit at the path supplied by the parent",
        ).replace(
            f"the {rubric} skill in the Thermos plugin",
            f"the {aliased_rubric} skill in Super Engineering Kit",
        )
        native_role = f"{adapter.namespace}cursor-toolkit-{reviewer_name}"
        quote = adapter.quote
        old_dispatch = f"subagent_type: {quote}{reviewer_name}{quote}"
        if role_text.count(old_dispatch) != 1:
            raise common.IntegrationError(f"Toolkit role dispatch example changed: {reviewer_name}")
        role.write_text(
            role_text.replace(old_dispatch, f"subagent_type: {quote}{native_role}{quote}"),
            encoding="utf-8",
        )
    thermos.write_text(text, encoding="utf-8")
    skill = output / "skills" / compatibility.SKILL / "SKILL.md"
    adapter.finish(thermos, skill, compat)


def build(host: str, output: Path, root: Path) -> dict:
    return _build(kit_adapter(host), output, root)


def _build(adapter: KitAdapter, output: Path, root: Path) -> dict:
    host = adapter.host
    rows = _catalog_for(adapter, root)
    receipt = _plan(adapter, root, rows)
    projected = _packaged(rows)
    try:
        output.mkdir()
    except FileExistsError as exc:
        raise common.IntegrationError("build output must be a new directory") from exc
    try:
        pstack = _pstack(root, adapter.source_tree)
        package = output / COMPONENT if adapter.marketplace else output
        if adapter.marketplace:
            package.mkdir()
        adapter.populate(root, pstack, package, projected)
        _check_projection_layout(package, projected)

        manifest = {
            "name": COMPONENT, "version": VERSION,
            "description": f"{DISPLAY_NAME}: pstack, Cursor Engineering Toolkit, and Agent Compatibility",
            "author": {"name": "Azhou AI Hub"}, "license": "MIT",
            **adapter.manifest_fields,
        }
        destination = package / adapter.manifest
        destination.parent.mkdir(exist_ok=True)
        destination.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        if adapter.marketplace:
            marketplace = {"name": "azhou-engineering-kit", "owner": {"name": "Azhou AI Hub"},
                           "plugins": [{"name": COMPONENT, "version": VERSION,
                                        "description": manifest["description"],
                                        "source": f"./{COMPONENT}"}]}
            (output / "marketplace.json").write_text(json.dumps(marketplace, indent=2) + "\n",
                                                      encoding="utf-8")
        licenses = package / "licenses"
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
        shutil.copyfile(root / "LICENSE", package / "LICENSE")
        shutil.copyfile(root / "docs/super-engineering-kit.md", package / "README.md")
        notices = common.package_root("pstack", hub_root=root)
        for name in ("NOTICE.md", "NOTICE-skills.md"):
            shutil.copyfile(notices / name, package / f"pstack-{name}")
        (package / "components.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
        if _plan(adapter, root)["fingerprint"] != receipt["fingerprint"]:
            raise common.IntegrationError("component inputs changed while building")
        return {**receipt, "output": str(output)}
    except BaseException:
        shutil.rmtree(output)
        raise


def role_plan(project: Path, payload: dict[str, bytes]) -> dict:
    if (not project.is_absolute() or not project.is_dir() or project != project.resolve()
            or project == Path.home().resolve() or project == Path(project.anchor)):
        raise common.IntegrationError("use a canonical, existing project directory, not the home or filesystem root")
    if not payload or any(not re.fullmatch(r"[a-z0-9-]+\.toml", name) for name in payload):
        raise common.IntegrationError("invalid project role inputs")
    config = project / ".codex"
    target = config / "agents"
    if any(path.is_symlink() for path in (config, target)):
        raise common.IntegrationError("project configuration must not be a symlink")
    if config.exists() and not config.is_dir():
        raise common.IntegrationError("project configuration is not a directory")
    status = "ready"
    if target.exists():
        if (not target.is_dir() or {path.name for path in target.iterdir()} != set(payload)
                or any(not file.is_file() or file.is_symlink() or file.read_bytes() != payload[file.name]
                       for file in target.iterdir())):
            raise common.IntegrationError("existing project roles are not replaced or merged")
        status = "already_present"
    inputs = {
        "schema": "azhou-hub.engineering-kit-project-roles.v1",
        "project": str(project),
        "destination": str(target),
        "files": {name: hashlib.sha256(body).hexdigest() for name, body in sorted(payload.items())},
        "status": status,
    }
    return {**inputs, "plan_id": common.plan_digest(inputs)}


def apply_roles(project: Path, payload: dict[str, bytes], reviewed_id: str) -> dict:
    receipt = role_plan(project, payload)
    if receipt["plan_id"] != reviewed_id:
        raise common.IntegrationError("project role plan changed; review a new preview")
    if receipt["status"] == "already_present":
        return receipt
    if not common.azhou_runtime_state.DIR_FD_SUPPORTED:
        raise common.IntegrationError("project role activation requires native directory safety support")

    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    stage = ".kit-roles-" + uuid.uuid4().hex
    root_fd = os.open(project, flags)
    try:
        try:
            os.mkdir(".codex", mode=0o700, dir_fd=root_fd)
        except FileExistsError:
            pass
        config_fd = os.open(".codex", flags, dir_fd=root_fd)
        try:
            os.mkdir(stage, mode=0o700, dir_fd=config_fd)
            stage_fd = os.open(stage, flags, dir_fd=config_fd)
            published = False
            try:
                for name, body in payload.items():
                    file_fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=stage_fd)
                    with os.fdopen(file_fd, "wb") as handle:
                        handle.write(body)
                common.azhou_runtime_state._publish_exclusive_rename(stage, "agents", directory_fd=config_fd)
                published = True
            finally:
                if not published:
                    for name in os.listdir(stage_fd):
                        os.unlink(name, dir_fd=stage_fd)
                    os.rmdir(stage, dir_fd=config_fd)
                os.close(stage_fd)
        finally:
            os.close(config_fd)
    except OSError as exc:
        raise common.IntegrationError(f"project roles could not be published without replacing files: {exc}") from exc
    finally:
        os.close(root_fd)
    return {**receipt, "status": "applied"}


def _current_roles(adapter: CodexKit, root: Path) -> dict[str, bytes]:
    with tempfile.TemporaryDirectory(prefix="azhou-kit-role-preview-") as directory:
        ready = Path(directory) / "kit"
        _build(adapter, ready, root)
        return {path.name: path.read_bytes() for path in (ready / adapter.role_dir).glob(f"*{adapter.role_suffix}")}


def main(argv: list[str], *, hub_root: Path = common.ROOT) -> int:
    parser = argparse.ArgumentParser(prog=f"azhou-ai-hub integrations {COMPONENT}")
    parser.add_argument("action", choices=("plan", "build", "roles"))
    parser.add_argument("--host", choices=HOST_MANIFESTS, required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--project", type=Path)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--plan-id")
    args = parser.parse_args(argv)
    adapter = kit_adapter(args.host)
    if args.action == "roles":
        if adapter.role_mode != "explicit" or args.output or not args.project or args.apply != bool(args.plan_id):
            parser.error("roles requires --host codex and --project; --apply requires --plan-id")
        project = args.project
        payload = _current_roles(adapter, hub_root)
        result = (apply_roles(project, payload, args.plan_id) if args.apply
                  else role_plan(project, payload))
    else:
        if (args.action == "build") != (args.output is not None) or args.project or args.apply or args.plan_id:
            parser.error("build requires --output; project activation options belong to roles")
        result = _build(adapter, args.output.absolute(), hub_root) if args.output else _plan(adapter, hub_root)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0
