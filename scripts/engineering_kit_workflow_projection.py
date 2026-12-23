"""Pi-only workflow projections derived from the locked pstack source."""
from __future__ import annotations

import re

WORKFLOWS = frozenset({
    "create-formal-verification-skill", "maintain-formal-verification-skill",
    "ketchup", "ketchup-video", "architect", "poteto-help", "babysit", "reflect", "statechart",
})

NOTICES = {
    "statechart": (
        "Use only an explicitly approved disposable model, config and optional executable view module. "
        "Use the installed Node and Java and the exact pinned TLC jar. No automatic dependency installation. "
        "Lean checking and image rendering through Pele are not available in this Pi workflow; "
        "report these branches as blocked rather than substituting another checker or renderer."
    ),
    "reflect": (
        "Proceed only with the user's explicitly approved complete, already-redacted active conversation "
        "bundle. Local readability is not consent to model-visible processing. Never scan or read session stores. "
        "Use the project's separately installed Super Session Insights reflection contract and run its "
        "reflection.py validate-evidence --input <approved-bundle> --require-complete-conversation before analysis. "
        "If absent, incomplete, redaction uncertain, or its actual tool policy unknown, hold. The result "
        "validates structure and user-declared completeness only, not source discovery, redaction or permission. "
        "Make no file writes during review or proposal."
    ),
    "architect": (
        "Read only the selected trusted Pi project. Show the two local design alternatives "
        "and the chosen ownership before implementation; keep the plan read-only until "
        "explicit user authorization for scoped edits. Project trust is not write authorization. "
        "Do not start another session or dispatch a worker."
    ),
    "create-formal-verification-skill": (
        "Use only the selected trusted Pi project. Confirm the write scope before creating "
        "a new project Skill under .agents/skills. Reject existing or symlinked destinations, "
        "symlinked parents, and paths outside the selected project. Use an installed verifier "
        "only; if unavailable, report blocked rather than installing it. "
        "Use the paired formal maintenance workflow only when packaged."
    ),
    "maintain-formal-verification-skill": (
        "Read only the selected trusted project's verification Skills under .agents/skills. "
        "Confirm write scope and reject symlinked or outside-project paths. Never advance the "
        "sync commit for a blocked check; an unavailable verifier is blocked. "
        "Use the paired formal creation workflow only when packaged."
    ),
    "babysit": (
        "Watch only the explicitly authorized single GitHub pull request. The bundled watcher "
        "is read-only; it does not authorize PR writes, merge, rerun, or push. Stop on missing "
        "tools, dependencies, permission, or user cancellation. No independent dispatch."
    ),
    "ketchup": (
        "Use only this Pi conversation and already authorized evidence. Never read another "
        "session's contents, make external writes, or dispatch an independent worker. "
        "If a needed fact or visual is unavailable, state that limitation."
    ),
    "ketchup-video": (
        "Render only when requested, in a new temporary directory outside the repo, using "
        "installed local tools. Never overwrite existing files, download dependencies, read "
        "other sessions, upload, or publish. If an installed renderer or source artifact "
        "is unavailable, report blocked. Check the decoded frames, subtitle strip and "
        "hold duration before handoff."
    ),
}


def _help_projection(header: bytes, body: bytes, packaged: frozenset[str]) -> bytes:
    """Route only to catalog-approved Pi Skills, using the pinned upstream question map."""
    start = b"## Pick a skill"
    end = b"If a skill directory next to this one"
    if body.count(start) != 1 or body.count(end) != 1:
        raise ValueError("unexpected help routing table")
    table = body.split(start, 1)[1].split(end, 1)[0]
    rows = re.findall(rb"^\| ([^|\n]+) \| \[`/([a-z0-9-]+)`\]\(\.\./\2/SKILL\.md\) \|$", table, re.MULTILINE)
    if len(rows) < 20 or len({name for _, name in rows}) != len(rows):
        raise ValueError("unexpected help routing rows")
    title = b"description: Guides users through pstack setup, /poteto-mode, and picking the skill, playbook, or principle for a task. Type /poteto-help with a question."
    if header.count(title) != 1:
        raise ValueError("unexpected help description")
    header = header.replace(title, b"description: Find a packaged Pi engineering Skill for a task without starting the work. Use /skill:poteto-help with a question.")
    available = [b"| " + question + b" | [`/skill:" + name + b"`](../" + name + b"/SKILL.md) |"
                 for question, name in rows if name.decode() in packaged]
    blocked = [b"`" + name + b"`" for _, name in rows if name.decode() not in packaged]
    mapped = {name.decode() for _, name in rows}
    if not all(re.fullmatch(r"[a-z0-9-]+", name) for name in packaged):
        raise ValueError("unexpected packaged Skill name")
    additional = sorted(packaged - mapped - {"poteto-help"})
    fallback = [b"- [`/skill:" + name.encode("utf-8") + b"`](../" + name.encode("utf-8") + b"/SKILL.md)"
                for name in additional]
    body = [
        b"# Poteto help for Pi",
        b"Read [the Pi skills-only guide](../../docs/harness/skills-root.md). Answer the question, give one prompt the user can send and link the packaged Skill you actually read. Do not start work, launch another agent, choose a model, install anything or change configuration. This is a help router, not a workflow runner.",
        b"Use the current trusted project catalog only. Recommend only the packaged pstack commands in the table or additional list below; a matching Skill still requires its own prerequisites and the user's authorization. Do not use the historical bundled reference files as Pi setup or invocation instructions.",
        b"| The user wants to | Available Skill |\n|---|---|\n" + b"\n".join(available),
        b"Unavailable in this package: " + b", ".join(blocked) + b"." if blocked else b"No unavailable entries in this map.",
        b"## Additional packaged Skills",
        b"Read the linked SKILL.md frontmatter description and its constraints before recommending an additional workflow or principle. This help Skill answers navigation questions itself.",
        b"\n".join(fallback) if fallback else b"No additional packaged Skills.",
        b"For a requested pstack workflow absent from the resolved package list, report unavailable rather than offering a substitute or presenting a foreign-host invocation.",
    ]
    return header + b"\n---\n\n" + b"\n\n".join(body) + b"\n"


def project(name: str, source: bytes, packaged: frozenset[str]) -> bytes:
    if name not in WORKFLOWS:
        raise ValueError("unknown workflow projection")
    newline = b"\r\n" if b"\r\n" in source else b"\n"
    clean = source.replace(b"\r\n", b"\n")
    if not clean.startswith(b"---\n") or clean.count(b"\n---\n") != 1:
        raise ValueError("unexpected workflow frontmatter")
    header, body = clean.split(b"\n---\n", 1)
    if b"name: " + name.encode() + b"\n" not in header + b"\n":
        raise ValueError("unexpected workflow name")
    if name == "poteto-help":
        return _help_projection(header, body, packaged).replace(b"\n", newline)
    if name == "statechart":
        old_description = b'description: "Check a TLA+ model with TLC or a Lean 4 proof and draw it as Mermaid. Report shortest bug paths for TLA+, and plain-English lemma graphs, proof trees, gaps, failing steps, native code, and custom axioms for Lean 4. Use for /statechart."'
        start, end = b"## Run", b"## TLA+ workflow"
        lean, chart = b"## Lean 4 workflow", b"## Show the chart"
        if any(body.count(x) != 1 for x in (start, end, lean, chart)) or header.count(old_description) != 1:
            raise ValueError("unexpected statechart source")
        header = header.replace(old_description, b'description: "Check an approved disposable TLA+ model with the pinned TLC tool and draw its Mermaid state chart, with shortest violation paths. Use for /skill:statechart. Lean and image rendering are not supported."')
        prefix, remaining = body.split(start, 1)
        _, remaining = remaining.split(end, 1)
        tla, _ = remaining.split(lean, 1)
        handoff = b"""## Show the chart

Show chart.mmd and report.md as appropriate. TLA+ charts above 500 states draw only bug paths and may emit no chart when no rule breaks; report that limit and the state count. Image rendering and Lean are held.

## Hand off

Give each chart, its Mermaid text, and the exact command to regenerate into a new --out folder. Report every broken rule with the operator's sentence and numbered path from report.md, omissions, and steps hidden by --view. When a TLA+ model describes code, replay each bug path against the real code as a test or live repro, one step per action. If a bug does not occur, treat the model as wrong until you prove otherwise.
"""
        body = prefix.replace(b" or how a Lean 4 proof works", b"") + b"""## Run

Use Node 22.18 to 22.x or 23.6+, Java 11+, and the upstream-pinned TLC 1.7.4 jar. Set JAVA and TLA2TOOLS to absolute paths to the already available executable and jar. Do not install dependencies. Use a scratch directory outside the selected project, a fresh output path, and the user's approved model and config only. A view is executable code; use it only if reviewed and approved.

```sh
node <skill-dir>/scripts/check-tla.mjs SPEC.tla [--config FILE] [--view FILE] --out NEW_DIR
```

The adapter verifies the exact pinned TLC jar SHA-256 and requires an explicit Java path. Missing dependencies fail closed. Exit 0 means all checked rules hold, 1 means a finding, and 2 means invalid inputs or unavailable tooling. Inspect report.md for skipped rules: incomplete checks are not a pass. Lean and Pele rendering are held, not replaced.

""" + end + tla + handoff
    if name == "architect":
        marker = b"For a large or contested design, run the **arena** skill instead of sketching alone."
        if body.count(marker) != 1:
            raise ValueError("unexpected architect source")
        body = body.replace(marker, (
            b"For a large or contested design, independent arena dispatch is unavailable in Pi. "
            b"Report that step as blocked and hand off the two local sketches for review; "
            b"do not substitute a self-review for independent candidates."
        ))
    if name == "reflect":
        description = b"description: Mine the active transcript for durable learnings and route each to a concrete edit on an existing skill. Use when the user says reflect."
        if header.count(description) != 1:
            raise ValueError("unexpected reflection workflow source")
        header = header.replace(description, b"description: Propose durable improvements to existing project Skills from an explicitly approved, complete redacted active conversation. Use when the user says reflect.")
        original = b"Read the whole transcript."
        replacement = b"Use the complete approved bundle described above; never recover missing transcript material."
        destination = b"Never edit a skill under `plugins/cache/`. Before approval, show its destination, `.cursor/skills/<skill>/` or `~/.cursor/skills/<skill>/`. After approval, copy the skill folder there and edit the copy. Never open a PR or push."
        adapted = (b"Show the existing Skill and the proposed destination under the selected Pi project's "
                   b"`.agents/skills/<skill>/` before approval. After approval, copy the Skill folder into "
                   b"that project or edit the previously approved project-owned copy. Reject existing unowned "
                   b"destinations, linked files or ancestors, and paths outside the selected project; "
                   b"no global or plugin-cache changes. Never open a PR or push.")
        if body.count(original) != 1 or body.count(destination) != 1:
            raise ValueError("unexpected reflection workflow source")
        body = body.replace(original, replacement).replace(destination, adapted)
        body = body.replace(b"Mine this conversation for durable learnings", b"Mine only the approved bundle for durable learnings")
    if name == "create-formal-verification-skill":
        start = b"If the check is a TLA+ model,"
        end = b"## Prove it before you hand off"
        if body.count(start) != 1 or body.count(end) != 1:
            raise ValueError("unexpected formal workflow source")
        prefix, tail = body.split(start, 1)
        _, suffix = tail.split(end, 1)
        body = prefix + (b"If using TLA+, interpret the installed checker result directly. " +
                         (b"Use /skill:statechart for approved disposable TLA+ checks only, if its explicit prerequisites are available. Lean and image rendering remain held.\n\n" if "statechart" in packaged else b"The standalone statechart workflow is not packaged for Pi. Do not claim unavailable visualisation.\n\n")) + end + suffix
    if name == "babysit":
        body = b"""# Babysit a PR in Pi

Use this only when the user requests a specific PR watch. Declare the selected repository
and PR number on github.com. First check that Bun, gh and the exact locked dependencies are available.
The adapter rejects conflicting GH_HOST or GH_REPO settings; it pins the selected GitHub scope.
Do not install missing dependencies without explicit authorization. Use the bundled
read-only watcher, not the upstream automatic dependency bootstrap:

```bash
bun --no-install <this-skill>/scripts/observe.ts --owner <owner> --repo <repo> --pr <number>
```

For a bounded watch add `--watch`; otherwise one status snapshot is returned. The watcher
reports CI, mergeability and review threads. A zero exit from a status-only query is not
evidence of merge readiness. Inspect the verdict, unresolved reviews, exact head and
required checks. A timeout, pending approval or unknown query is not a passing result.

Stop on a conflict, unresolved human decision, unavailable dependency or cancelled watch.
Consider a scoped repair only when independently authorized; verify the real defect and
rerun the checks. Never alter history, skip checks, dismiss security findings or infer
permission to merge. Do not contact reviewers, reply, push or rerun CI without authorization.
Stop after three authorized repair rounds and report remaining blockers and commit SHAs.
Use /skill:unslop for concise reports when available.

The watcher runtime is copied byte-for-byte from the locked pstack poteto-mode scripts;
the Pi entrypoint is a bounded read-only adapter. No startup hooks, role or foreign loop
Skill are supplied.
"""
        if b"# Babysit a PR" not in clean or b"## Provenance" not in clean:
            raise ValueError("unexpected babysit source")
        body += b"\n## Provenance" + clean.split(b"## Provenance", 1)[1]
    for companion in ("create-formal-verification-skill", "maintain-formal-verification-skill"):
        marker = ("/" + companion).encode()
        replacement = ("/skill:" + companion).encode() if companion in packaged else b"the unavailable companion workflow"
        body = body.replace(marker, replacement)
    for companion in ("bro", "ketchup"):
        marker = ("[`/" + companion + "`](../" + companion + "/SKILL.md)").encode()
        if marker in body and companion not in packaged:
            raise ValueError("missing hard dependency")
        body = body.replace(marker, ("[`/skill:" + companion + "`](../" + companion + "/SKILL.md)").encode())
    return (header + b"\n---\n\n> " + NOTICES[name].encode() + b"\n" + body).replace(b"\n", newline)


BABYSIT_ENTRYPOINT = """import { readFileSync } from "node:fs";
import { join } from "node:path";
let version;
try { version = JSON.parse(readFileSync(join(import.meta.dir, "node_modules/commander/package.json"), "utf8")).version; }
catch { console.error("Locked commander 14.0.0 is required; no dependency was installed."); process.exit(78); }
if (version !== "14.0.0") { console.error("Locked commander 14.0.0 is required."); process.exit(78); }
const argv = process.argv.slice(2);
const watch = argv.at(-1) === "--watch";
if (watch) argv.pop();
const tokens = ["--owner", "--repo", "--pr"];
if (argv.length !== 6 || tokens.some((token, i) => argv[i*2] !== token)
    || !/^[A-Za-z0-9_.-]+$/.test(argv[1]) || !/^[A-Za-z0-9_.-]+$/.test(argv[3])
    || !/^[1-9][0-9]*$/.test(argv[5])) {
  console.error("Specify --owner OWNER --repo REPO --pr NUMBER [--watch].");
  process.exit(64);
}
const selected = `github.com/${argv[1]}/${argv[3]}`;
const host = process.env.GH_HOST;
const repo = process.env.GH_REPO;
if ((host && host !== "github.com") || (repo && repo !== selected && repo !== selected.slice(11))) {
  console.error("Conflicting GitHub host or repository; no query was sent.");
  process.exit(64);
}
process.env.GH_HOST = "github.com";
process.env.GH_REPO = selected;
const { main } = await import("./watch-pr/cli.ts");
process.exitCode = await main([...argv, "--timeout", "300", "--interval", "15",
    ...(watch ? [] : ["--status-only"])]);
"""

# The adapter only gates prerequisites and TLA+ scope; the pinned upstream runtime
# performs the actual checking, charting, cancellation and verdict generation.
STATECHART_ENTRYPOINT = """import fs from "node:fs";
import path from "node:path";
import { createHash } from "node:crypto";
import { parseArgs } from "node:util";
const die = (message) => { console.error(message); process.exit(2); };
let args;
try { args = parseArgs({ allowPositionals: true, options: {
  config: { type: "string" }, view: { type: "string" }, out: { type: "string" }
}}); } catch (error) { die(String(error)); }
if (args.positionals.length !== 1 || !args.positionals[0].endsWith(".tla") || !args.values.out)
  die("TLA+ only: give SPEC.tla and --out NEW_DIR.");
const { TLA2TOOLS, JAVA } = process.env;
if (!TLA2TOOLS || !path.isAbsolute(TLA2TOOLS) || !fs.existsSync(TLA2TOOLS)
    || !fs.statSync(TLA2TOOLS).isFile())
  die("Explicit absolute path to the pinned TLA2TOOLS jar is required.");
if (createHash("sha256").update(fs.readFileSync(TLA2TOOLS)).digest("hex")
    !== "936a262061c914694dfd669a543be24573c45d5aa0ff20a8b96b23d01e050e88")
  die("TLC 1.7.4 checksum mismatch; no verifier ran.");
if (!JAVA || !path.isAbsolute(JAVA) || !fs.existsSync(JAVA) || !fs.statSync(JAVA).isFile())
  die("Explicit absolute path to an installed JAVA executable is required.");
if (fs.lstatSync(args.values.out, {throwIfNoEntry:false}))
  die("Output must be a new directory.");
await import("./statechart.ts");
"""
