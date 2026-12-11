---
name: super-lavish
description: "Azhou skill. Renamed from lavish (the old name still triggers this skill). Turn complex or visual agent responses into rich, reviewable HTML artifacts the user can annotate, select, and send feedback on through the lavish-axi CLI browser review loop. Use when about to give a plan, comparison, diagram, table, code diff, report, prototype, or anything easier to grasp visually than as prose; also for 把这个结果做成可审阅的 HTML. Static interactive diagram maps and one-page explainers belong to super-archify; editable Excalidraw scenes belong to super-excalidraw-diagram; a human-annotated feedback loop on a generated page belongs here; raster images belong to super-imagegen."
invocation: both
---

# Super Lavish Editor

Super Lavish Editor turns rich HTML artifacts into collaborative human review surfaces. First generate an interactive HTML artifact for the request, then run `npx -y lavish-axi@0.1.100 <html-file>` so the user can inspect it in the browser, annotate elements or selected text, queue prompts, and send feedback back to the agent.

**🦊 阿舟 · Super Lavish**

> 把复杂结果变成可审阅的界面。

## Brand protocol

Emit once when the skill starts, before any tool call:

```text
🦊 阿舟 · Super Lavish 启动（mode=<artifact|review|export|share>, scope=<short scope>）
```

In a Markdown chat host, wrap each brand broadcast as `> <emoji> **<label>**<protocol-tail>` (S1 chat presentation). Peeling the leading `>` and paired `**` must restore the protocol line. Headless, CI logs, receipts, and machine fields stay protocol-only.

Use `✅ 验证通过` only after the named checks actually ran. Use `❌ 验证失败` when this attempt fails and name one repair action, and `🔒 阿舟暂停这一项` when input, permission, or a dependency is missing. Emoji is display-only: keep it out of JSON keys, schema values, digests, paths, commands, test names, and raw evidence. A host without Unicode may strip the leading emoji while preserving the fixed text, the `（k=v, k=v）` field grouping, fields, and values. Raw evidence stays out of receipts unless the user supplied it. Stage events, the status dictionary, and the stable receipt are defined in the [Azhou interaction layer](references/brand-layer.md).

## Current guidance lives in the CLI

Do not follow workflow, design, or playbook details from memory — installed copies go stale. Get the current source of truth from the locked CLI baseline:

- `npx -y lavish-axi@0.1.100 --help` for commands and the review-loop workflow
- `npx -y lavish-axi@0.1.100 reply --help` to post an agent reply and exit once the server accepts it, when you are not about to long-poll
- `npx -y lavish-axi@0.1.100 design` for design-direction priority and current snippets
- `npx -y lavish-axi@0.1.100 playbook <id>` for focused artifact guidance (`playbook` with no id lists the ids)

You do not need `lavish-axi` installed globally. Invoke the locked baseline with `npx -y lavish-axi@0.1.100 <html-file>`. If CLI output shows a follow-up command starting with `lavish-axi`, run it as `npx -y lavish-axi@0.1.100 ...` instead. In restricted subprocess sandboxes, CI, or agent harnesses where `npx -y` exits opaquely, use an already-installed copy of the same version directly: `node "$(npm root)/lavish-axi/dist/cli.mjs" <html-file>` for a local install, `node "$(npm root -g)/lavish-axi/dist/cli.mjs" <html-file>` for a global install, or the bare `lavish-axi <html-file>` bin after installing version `0.1.100` once.

## Request

$ARGUMENTS

If the request above is non-empty, the user invoked `/super-lavish` (or the compatibility name `/lavish`) explicitly. Build the HTML artifact for that request now.
If it is empty, infer what to visualize from the conversation: a plan, comparison, diagram, table, code view, report, prototype, or review loop that is clearer as a page than as prose.

## Artifact workflow

1. Generate the HTML artifact for the request. Default path `.lavish/<name>.html`. Whether a project ignores that path is the project's own setting. Wherever the request runs, stop before writing if there is a symbolic link in any existing path component from the base directory through the artifact, including the final name even when that link is dangling; choose a safe path or hold. The base directory is the work tree root inside a Git work tree and the working directory outside one. A path outside that base is checked along its whole existing chain from where the path starts to resolve — the filesystem root for an absolute path, the working directory for a relative one — down to the artifact, not cut off at the base; a linked directory the user names, `/tmp` on macOS included, is therefore held on purpose. When the artifact's path lies inside a Git work tree — the one the request runs in or any other, of this repository or a different one — check the artifact's own path before writing it. Establish that first: `git -C <the path's nearest existing directory> rev-parse --show-toplevel` exits 0 and prints the root of the work tree that owns the path. When it fails, the path lies outside every work tree, and gets no Git check, only if that directory and every directory above it hold no `.git` entry; otherwise the work tree cannot be established. Inside one, run both checks from that same directory with the path written in absolute form: `git check-ignore -q <path>` exits 0 and `git --literal-pathspecs ls-files -- <path>` exits 0 and prints nothing, because an ignored directory can still hold a file Git already tracks. For `check-ignore`, exit 1 alone means not ignored; a work tree that cannot be established, an exit other than 0 or 1, or a failed `git ls-files`, is a check error: stop before writing and report it. A file that is already tracked gets no write, even where Git reports it as not ignored: generate the artifact under another path that passes the same two checks, say so in the reply, and hold the write when the request leaves no such path. A path that is not ignored and not tracked gets a reminder in the reply — a commit would carry the private comments and selection state — and the project's ignore rules stay untouched. Keep artifacts with private content out of Git unless the user explicitly selects a sanitized file for version control.
2. Read [setup](references/setup.md) before first use, or whenever Node, npx, or the locked baseline is not verified yet.
3. Open the review session with the locked baseline and keep polling in the foreground. Repair any `self_paint_warning` the CLI reports before polling; passive layout warnings that were not queued stay inert.
4. Long-poll for feedback and apply every returned prompt in the same session. Use one `reply` only when the user asks for a one-shot answer without re-polling.
5. Run `end` when the review finishes and process one final `Send & End` return. Do not reopen a session the user ended from the browser unless the user asks; when material new facts require reopening, explain why first.
6. End with the stable `super-lavish.receipt.v1` receipt from [brand-layer](references/brand-layer.md).

## Authorization boundaries

- Create local artifacts and open local review sessions when they are in scope. For a local review, use `LAVISH_AXI_HOST=127.0.0.1`, leave `LAVISH_AXI_PUBLIC_URL` and `LAVISH_AXI_DISCOVER_ALL_INTERFACES` unset, and do not inherit external listener or host-allowlist overrides. A public URL, a non-loopback listener, or expanded discovery requires separate authorization. Do not restart an existing service to force it into this configuration; hold if it cannot be used locally without changing its network exposure.
- Do not install global packages, install session hooks, or change global agent configuration without explicit authorization.
- Do not run `share` without explicit publication authorization. A share uses the third-party `ht-ml.app` service and is public by default unless a password is supplied. Authorization to create or review an artifact is not authorization to publish it.
- `.lavish/` artifacts can carry private comments and selection state: copying, exporting, or sharing the file also transfers that content.

## Completion

End with the stable receipt defined in [brand-layer.md](references/brand-layer.md): `super-lavish.receipt.v1`. Keep `complete`, `complete_with_holds`, `hold`, and `failed` distinct; none substitutes for another. A local artifact or an open session does not prove human review, export portability, or publication. Browser feedback is only deliverable after the poll returns it; an open session does not prove feedback was persisted.
