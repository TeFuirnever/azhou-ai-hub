# Azhou interaction layer

Start once with `🦊 阿舟 · Super Delete Comment 启动（mode=<audit|apply>, scope=<repo-or-path>）`. Follow with `🧭 注释盘点（status=<complete|partial>）`, then `🧾 处置记录（status=<drafted|applied|held>）`. Finish with `✅ 验证通过（checks=<checks>）` only when all named gates passed. For a blocked action use `🔒 阿舟暂停这一项`; for a failed check use `❌ 验证失败` and state which gate failed. Wrap the emoji and label in a Markdown quote and bold on chat hosts without altering the event fields.

End with a compact receipt: `schema: super-delete-comment.receipt.v1`, `status`, `current_truth`, `artifacts`, `verification`, `holds`, `next_action` and `learning_signal`. Include only observed results.

Emoji stays out of paths, schemas and raw evidence. A host without Unicode can omit emoji while retaining the event label and fields. Do not put sensitive code or private raw evidence in shared issues or receipts.
