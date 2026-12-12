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
    old_header = """  var oL = 0, nL = 0, pD = false, pA = false;
  for (var pi = 0; pi < wsOut.length; pi++) {
    var line = wsOut[pi];
    if (line.startsWith('--- ') || line.startsWith('+++ ') || line.startsWith('diff ')) continue;
    if (line.startsWith('@@')) {"""
    new_header = r"""  var oL = 0, nL = 0, pD = false, pA = false, inHunk = false, oldEnd = 0, newEnd = 0;
  for (var pi = 0; pi < wsOut.length; pi++) {
    var line = wsOut[pi];
    if (line.startsWith('diff ')) { inHunk = false; continue; }
    if (!inHunk && (line.startsWith('--- ') || line.startsWith('+++ '))) continue;
    if (line.startsWith('\\ No newline at end of file')) continue;
    if (line === '' && (!inHunk || (oL >= oldEnd && nL >= newEnd))) continue;
    if (line.startsWith('@@')) {
      inHunk = true;"""
    old_hunk = r"""      var hm = line.match(/@@ -(\d+)(?:,\d+)? \+(\d+)/);
      if (hm) { oL = parseInt(hm[1]); nL = parseInt(hm[2]); }"""
    new_hunk = r"""      var hm = line.match(/@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))?/);
      if (hm) {
        oL = parseInt(hm[1], 10); nL = parseInt(hm[3], 10);
        oldEnd = oL + (hm[2] === undefined ? 1 : parseInt(hm[2], 10));
        newEnd = nL + (hm[4] === undefined ? 1 : parseInt(hm[4], 10));
      }"""
    new_parse = """    if (isImport(line)) {
      if (!line.startsWith('+')) oL++;
      if (!line.startsWith('-')) nL++;
      pD = false; pA = false; continue;
    }
    if (line.startsWith('+')) {
      var ae ="""
    if any(text.count(s) != 1 for s in (old_filter, old_header, old_hunk, old_parse)):
        raise common.IntegrationError("PR review renderer changed; review adapter")
    renderer.write_text(text.replace(old_filter, "  var filtered = lines;", 1)
                        .replace(old_header, new_header, 1)
                        .replace(old_hunk, new_hunk, 1)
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
            "Resolve each rubric relative to this SKILL.md and include its exact path "
            "in the corresponding assignment: ../thermo-nuclear-review/SKILL.md and "
            "../thermo-nuclear-code-quality-review/SKILL.md. Never substitute another "
            "plugin's same-named Skill. For read-only Git checks use --no-optional-locks. "
            "Verify proposed fixes; do not assert behavioral equivalence without evidence. "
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
        end = "5. After both finish,"
        if text.count(end) != 1:
            raise common.IntegrationError("Thermos synthesis changed; review delivery adapter")
        workflow = text.split(end)[0].replace(marker, marker + guidance, 1)
        if host == "claude-code":
            workflow = workflow.replace("async background subagents", "foreground subagents").replace(
                "run_in_background: true", "run_in_background: false"
            )
        contract = """5. Wait silently for both results. Deduplicate by root cause, not symptom.
   Keep the draft private. Give a fresh independent verifier subagent the scoped diff,
   draft, cited sources and read-only constraints. Require both reviewers and the final synthesis
   verifier to return numerical observations as data only (arguments, baseline, changed).
   Have the verifier independently reproduce them. If unavailable, say the synthesis is unverified.

## Choose exactly one delivery mode

- For ordinary findings, prioritize confirmed issues with evidence, resolve disagreements,
  and identify remaining uncertainties. Preserve unrelated findings in mixed reviews.
- For a single numerical regression, including multiple symptoms of one expression,
  deliver the renderer output alone. No interim summaries. Discard prose from all agents.
  Include a failing test case and a boundary case when available. Never extrapolate a ratio.
  Run `python3 -I -B <this Skill directory>/render_cases.py` with JSON on stdin.
  Schema example (replace all values with verified evidence):
  `{"location":"module.py:8","source":"test_module.py:9","cases":[[[2,3],5,6]]}`.
  If blocked or unverified, cite the source and mark unverified without numbers.
  Otherwise copy stdout verbatim from **Numerical change** through the last table row.
  Do not translate the heading or column names. No verdict, explanation, fix or footer.
  The rendered Markdown is the complete final message. Stop at the last pipe character.
"""
        renderer = (upstream.parent / "render_cases.py").read_text(encoding="utf-8")
        if host == "zcode":
            contract += """
### ZCode 数值报告交付校验

单项数值回归的最终回复是供程序读取的 Markdown。即使会话使用中文，以下字段也必须原样保留：
**Numerical change** 和 | Input | Baseline | Changed |。保留所有行内代码反引号。
发送前运行 `python3 -I -B <this Skill directory>/render_cases.py --check`，通过标准输入提交
`{"report":"完整待发送原文","evidence":复核后的原始渲染输入对象}`。校验通过后直接发送
report 字符串的内容。禁止本地化字段、润色、添加代码围栏或任何说明。校验失败时重新取渲染器
原文校验。无法校验时明确标注未验证。
"""
            for label, literal in (("**Numerical change**", "`Δ`"),
                                   ("| Input | Baseline | Changed |", "| `args` | `baseline(*args)` | `changed(*args)` |")):
                if renderer.count(label) != 1 or label not in contract:
                    raise common.IntegrationError("Thermos labels changed; review ZCode formatting")
                renderer = renderer.replace(label, literal)
                contract = contract.replace(label, literal)
        thermos.write_text(workflow + contract, encoding="utf-8")
        (thermos.parent / "render_cases.py").write_text(renderer, encoding="utf-8")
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
