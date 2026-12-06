---
name: super-azhou-info
description: Azhou skill. Renamed from azhou-info (the old name still triggers this skill). Report provable Azhou AI Hub checkout information or revision facts. Use for project info, skills installable from this checkout, support facts, version, commit, branch, or dirty-state questions; also for 这是什么版本, 这个仓库有哪些技能可安装, or "what revision is this checkout on".
invocation: user-invoked orchestrator
---

# Azhou Info

**🦊 阿舟 · Azhou Info**

> 🔎 只报告仓库能证明的事实。

Use the repository Foundation CLI as the only authority. Do not reconstruct version or package facts from memory.

## Brand protocol

In a user-facing conversation, put the requested fact first with one inline signature, `🦊 阿舟` in Chinese or `🦊 Azhou` in English. On failure or hold, state the missing fact or corrective action first. Omit separate startup and status lines and the receipt in ordinary replies. If the user asks for protocol or a receipt, or the entry point identifies a headless, CI, or machine consumer, emit startup once with the selected mode and checkout scope:

```text
🦊 阿舟 · Azhou Info 启动（mode=<info|version>, scope=<checkout>）
```

Use `✅ 验证通过` only after the selected read-only command succeeds and its output is read back. Use `❌ 验证失败` for a command or evidence failure and `🔒 阿舟暂停这一项` when an explicit checkout is missing. Emoji is display-only; keep JSON keys, schema values, digests, paths, commands, test names, and raw evidence emoji-free. A host without Unicode may remove the leading emoji while preserving the fixed text, `（k=v, k=v）` field groups, fields, and values.

In protocol mode, emit startup before tool calls, using `scope=unresolved` when the checkout is unknown. Use concrete scope in the terminal event when resolved. In Markdown chat wrap protocol events as `> <emoji> **<label>**<protocol-tail>` (S1). Peeling the leading `>` and paired `**` restores the protocol line. Emit each protocol event once across the whole turn. If the startup is already in a progress message, continue with the result and terminal event. Machine consumers receive plain protocol.

## Workflow

1. Resolve the checkout from a user-supplied path, or from the current Git root only when both `scripts/azhou_hub.py` and `docs/skill-standard.md` exist. Do not scan unrelated directories or infer a harness home.
2. Run one read-only command from that checkout:
   - General project/runtime/support facts and installable repository inventory: `python scripts/azhou_hub.py info --json`
   - Revision, branch, dirty state, or release-version questions: `python scripts/azhou_hub.py version --json`
3. Report only fields returned by the command. The `installable_skills` list is checkout inventory (仓库可安装清单), not evidence of installation or loading. For installation at an explicit skill root, point to `doctor --target <skill-root> --json`; for what the active harness has loaded, point to that harness's native discovery. Neither is an Info mode. A missing `release_version` is not an installation failure and must not be invented.
4. In protocol mode, report the terminal outcome and end with a receipt containing `schema`, `status`, `mode`, `scope`, `command`, `changes`, `verification`, `holds`, and `next_action`. `changes` is always empty.

If no valid checkout is available, ask for the Hub checkout path. In protocol mode, report `status=hold`. For requirements and a smoke check, read [setup and compatibility](references/setup.md).
