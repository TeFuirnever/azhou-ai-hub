# super-arch-doc benchmark

行为基准：验证「脚手架 → 收尾门」闭环在真实模板上可用。

## case-01-scaffold

自动 runner（在仓库根执行）：

```bash
python benchmarks/super-arch-doc/run_case.py [--receipt <path.json>]
```

`run_case.py` 逐项断言下列期望，输出逐项 PASS/FAIL 与 JSON 收据（schema / status / skill-tree digest / artifacts 产物说明字段），退出码 0 全过、1 有失败：

1. `new_doc.py` 脚手架退出码 0；产物含文档控制行 `文档 ID：\`ARCH-2026-099\``（及版本 / 状态 / 日期）。
2. `verify_doc.py` 退出码 0（空图配平、零断链、无未入账图注、空白合规）。
3. 模板内的 3 处 `design-doc.md` 选择器链接被改写为纯文本标注（产物 `grep -c "design-doc.md#"` 为 3，但无 Markdown 断链）。
4. 来源表须逐一列出模板目录中的每份 Markdown 模板，且 SHA-256 与文件一致；空表、缺项或重复项均失败。

回执的 `date` 记录运行开始时的本机日期。`--receipt` 接受新路径或现有普通文件。先在目标同目录写完临时文件，再原子替换目标。保存失败时命令返回 1、报告错误并保留旧回执。

当前状态：`run_case.py` 已接入 `scripts/verify.py`（`super-arch-doc benchmark`）与 `.github/workflows/ci.yml`（`Benchmark integrity` 下的 `Super Arch Doc` 步骤，[PR #691](https://github.com/TeFuirnever/azhou-ai-hub/pull/691)），公开 gate 注册的 benchmark 完整性套件现为四套（`super-repo-pedant` / `super-excalidraw-diagram` / `super-session-insights` / `super-arch-doc`），历史收据见 `evidence/arch-doc-benchmark-receipt-2026-09-04.json`（2026-09-04）。
