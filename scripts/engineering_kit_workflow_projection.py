"""Pi-only workflow projections derived from the locked pstack source."""
from __future__ import annotations

import re

WORKFLOWS = frozenset({
    "create-formal-verification-skill", "maintain-formal-verification-skill",
    "ketchup", "ketchup-video", "architect", "poteto-help",
})

NOTICES = {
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
    body = [
        b"# Poteto help for Pi",
        b"Read [the Pi skills-only guide](../../docs/harness/skills-root.md). Answer the question, give one prompt the user can send and link the packaged Skill you actually read. Do not start work, launch another agent, choose a model, install anything or change configuration. This is a help router, not a workflow runner.",
        b"Use the current trusted project catalog only. Recommend the commands in this table; a matching Skill still requires its own prerequisites and the user's authorization. Do not use the historical bundled reference files as Pi setup or invocation instructions.",
        b"| The user wants to | Available Skill |\n|---|---|\n" + b"\n".join(available),
        b"Unavailable in this package: " + b", ".join(blocked) + b"." if blocked else b"No unavailable entries in this map.",
        b"Principles: read the matching principle leaf from the current package before applying it. For a requested workflow not in the table, report unavailable rather than offering a substitute or presenting a foreign-host invocation.",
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
    if name == "architect":
        marker = b"For a large or contested design, run the **arena** skill instead of sketching alone."
        if body.count(marker) != 1:
            raise ValueError("unexpected architect source")
        body = body.replace(marker, (
            b"For a large or contested design, independent arena dispatch is unavailable in Pi. "
            b"Report that step as blocked and hand off the two local sketches for review; "
            b"do not substitute a self-review for independent candidates."
        ))
    if name == "create-formal-verification-skill":
        start = b"If the check is a TLA+ model,"
        end = b"## Prove it before you hand off"
        if body.count(start) != 1 or body.count(end) != 1:
            raise ValueError("unexpected formal workflow source")
        prefix, tail = body.split(start, 1)
        _, suffix = tail.split(end, 1)
        body = prefix + (b"If using TLA+, interpret the installed checker result directly. "
                         b"The standalone statechart workflow is not packaged for Pi. "
                         b"Do not claim unavailable visualisation.\n\n") + end + suffix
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
