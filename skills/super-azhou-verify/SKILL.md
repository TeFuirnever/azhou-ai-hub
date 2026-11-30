---
name: super-azhou-verify
description: Azhou skill. Renamed from azhou-verify (the old name still triggers this skill). Run and report the authoritative Azhou AI Hub repository verification gate. Use before completion, handoff, commit, pull request, release, or when full-codebase evidence is requested; also for 跑一遍完整门禁, 交付前验证, or "prove it passes before I claim done".
invocation: both
---

# Azhou Verify

**🦊 阿舟 · Azhou Verify**

> 🧪 完整 gate 跑完，结论才成立。

Use the repository Foundation CLI as the only full-gate entry. Do not replace it with selected tests or infer success from prior output.

## Brand protocol

Emit this exact display event once, at the start of every run, with the resolved checkout scope:

```text
🦊 阿舟 · Azhou Verify 启动（mode=verify, scope=<checkout>）
```

Use `✅ 验证通过` only after the full gate exits successfully and its output is read back. Use `❌ 验证失败` for any failed or unavailable gate and `🔒 阿舟暂停这一项` when an explicit checkout is missing. Emoji is display-only; keep JSON keys, schema values, digests, paths, commands, test names, and raw evidence emoji-free. A host without Unicode may remove the leading emoji while preserving the fixed text, `（k=v, k=v）` field groups, fields, and values.

In a Markdown chat host, wrap each brand broadcast as `> <emoji> **<label>**<protocol-tail>` (S1). Peeling the leading `>` and paired `**` must restore the protocol line. Emit the startup broadcast **before any tool call**. Headless, CI logs, receipts, and machine fields stay protocol-only.

## Workflow

1. Resolve the checkout from a user-supplied path, or from the current Git root only when both `scripts/azhou_hub.py` and `docs/skill-standard.md` exist. Do not scan unrelated directories or infer a harness home.
2. Follow [setup and compatibility](references/setup.md#requirements) to prepare the checkout's virtual environment and pinned comment lexer. Run `python scripts/azhou_hub.py verify` from that checkout with the prepared interpreter. This is the public, reproducible integrity gate. Use `--python <interpreter>` only when the user or environment requires an explicit interpreter, and prepare that interpreter with the same requirements.
3. Derive the verdict mechanically: the gate is **green** only when the exit code is 0 and the captured output ends with the gate's own passing summary; a failure verdict line anywhere in the captured output makes it **red**. An outer argparse usage/error block before the verifier's first `==>` gate marker also makes the capture red, even if a wrapper reports exit code 0. Expected negative argparse cases inside a marked gate's test output are judged by that gate's exit status and the final aggregate verdict. Run `scripts/check-gate-report.py` from this Skill to check the exit code and capture. A recognizable Foundation setup JSON result in the capture, including a JSON-encoded capture field, also makes the verdict red if it is malformed, truncated, or has a status other than `pass` or `dry_run`. Quote the exit code and the last captured line in the receipt `verification` field. A green gate takes the success anchor; a red or unavailable gate takes the failure anchor with the conflicting lines quoted. Skipped and unavailable checks appear in the report as skipped and unavailable.
4. A failed gate blocks a completion claim but does not authorize fixes outside the user's task.
5. End with a receipt containing `schema`, `status`, `mode`, `scope`, `command`, `changes`, `verification`, `holds`, and `next_action`. `changes` is always empty.

For requirements and the exact full-gate boundary, read [setup and compatibility](references/setup.md).
