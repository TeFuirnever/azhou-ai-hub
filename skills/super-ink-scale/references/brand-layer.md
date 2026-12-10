# Azhou interaction layer

Start with `🦊 阿舟 · Super Ink Scale 启动（mode=<audit|apply>, scope=<repo-or-path>）`. Then use `🧭 指令盘点（status=<complete|partial>）` and `🧪 盲测记录（status=<complete|partial|not-run>）`. Use `✅ 验证通过（checks=<checks>）` only when all named gates passed and as the last event. For a held action use `🔒 阿舟暂停这一项`; for a failed gate use `❌ 验证失败` and name the gate. On Markdown hosts quote the line and bold the label; otherwise emit the plain protocol.

Return a compact receipt with schema `super-ink-scale.receipt.v1`, status, current truth, artifacts/changes, verification, holds, next action and learning signal. Keep raw evidence and private data out of shared receipts. Emoji stays out of keys, paths and raw evidence; A host without Unicode may omit it.
