# Repo-pedant evidence

这里定义 `repo-pedant` 的演化材料边界。

## 公开收据

- [2026-12-19 Maintainer host installation records for Hub 4.0.0](maintainer-host-v4-installation-2026-12-19.md)：`81b6bdc2` 上维护者 Mac 的项目级安装记录：一个工作区项目里 24 个 canonical Skill 的受管副本（两处 Skill 根各 24 份回执）与 14 本 Agent Rules Books、三处用户配置中的 Super Workbench 4.0.0、未重装的 Agent Compatibility 1.0.0；Codex 引擎原生目录 24/24 enabled、Claude Code `2.1.353` 列出 24 个 Skill 名与 14 本书名、ZCode Desktop `4.2.1` 会话加载受管副本并跑通只读 `info`；不升级为 Desktop 面板行为、逐包加载重放、Antigravity Desktop 发现调用或 pstack `0.15.51` 候选验收证明。
- [2026-12-08 Canonical package load on ZCode](canonical-skill-load-zcode-2026-12-08.md)：`22b5c334` 上 ZCode CLI `0.18.3`（`bigmodel/glm-5.3`）的 22/22 发现、21/22 逐包加载（`super-azhou-info` 首轮空响应记为 `FAIL`）；不升级为当前 23 包全量重放、GUI 行为或模型质量证明。
- [2026-12-08 Super Eli5 v2 host checks（Claude Code / Codex / ZCode）](super-eli5-host-check-claude-2026-12-08.md) · [Codex](super-eli5-host-check-codex-2026-12-08.md) · [ZCode](super-eli5-host-check-zcode-2026-12-08.md)：`22b5c334` 上 Claude Code（`2.1.337`）完成 `/eli5` 任务并独立通过 `check_audience.py`（退出 `0`，`super-eli5.receipt.v2`），边界任务 `180 s` 超时记 `HOLD`；Codex 完成 `app-server` 发现（`codex exec` 因账号额度受限至 `2026-12-10` 记 `HOLD`）；ZCode 完成 `skills list` 发现，多步无头调用超时记 `HOLD`；均不升级为跨宿主完整通过或个人根安装证明。
- [2026-12-08 Foundation discovery and invocations across Codex, Claude Code, ZCode](foundation-discovery-invocation-hosts-2026-12-08.md)：`d67dacb8`/`bbeefa8c` 上三宿主 23/23 包发现、Claude 只读 `info`/`doctor`/`setup` dry-run 通过、`super-azhou-verify` 于 `verify.log` 通过后超时（且独立 `check-gate-report.py` 误匹配合成 `FAILED:` 夹具行记偏差）、ZCode `--mode yolo` 通过 `info`/`doctor`（`--mode build` 权限拒止、`setup` 空响应记 `FAIL`）、Codex 额度受限记 `HOLD`；不升级为 `verify` 端到端通过或 Codex 实操证明。
- [2026-12-08 Super Repo Pedant host check](super-repo-pedant-host-check-2026-12-08.md)：三宿主发现；Claude 与 ZCode（`--mode yolo`）运行 `inventory_knowledge.py snapshot` 在 `.azhou/super-repo-pedant/inventory.json` 生成 `v2` 清单后超时记 `HOLD`（ZCode `--mode build` 权限拒止，Codex 额度受限）；不升级为完整 5 阶段收尾或 `codex` 实跑证明。
- [2026-12-08 Super Grill Me host check](super-grill-me-host-check-2026-12-08.md)：三宿主发现；ZCode（`--mode plan`）通过第 1 轮访谈（`self-check` 降级）与 `nothing-named` 暂停；Claude 复证 `nothing-named` 暂停，显式与自主到达请求超时（Codex 额度受限）；不升级为多轮至收敛或无偏差自主触发证明。
- [2026-12-08 Super Rederive host check](super-rederive-host-check-2026-12-08.md)：三宿主发现与 Claude 启动行观察；Claude/ZCode 授课及 `.azhou/super-rederive/` 保存尝试超时记 `HOLD`，Codex 额度受限未跑 `codex exec resume`（`0` 轮完整回合）；不升级为完整课程或会话续接持久性证明。
- [2026-12-08 Super i-have-adhd host check](super-i-have-adhd-host-check-2026-12-08.md)：三宿主发现（记录用户作用域同名上游副本）；ZCode（`--mode plan`）通过 `/super-i-have-adhd` 3 步开启合同、回执与 `stop adhd mode` 退出；Claude 通过退出合同、开启回合超时（Codex 额度受限）；不升级为裸 `/i-have-adhd` 冲突消解或 Codex 实跑证明。
- [2026-12-08 Super Frontend Design host check](super-frontend-design-host-check-2026-12-08.md)：三宿主发现与 Claude 启动行；Claude/ZCode 无头设计方向生成超时、Codex 额度受限，均记 `HOLD`；不升级为完整设计输出或视觉评审证明。
- [2026-12-08 Super ASD-STE100 host check](super-asd-ste100-host-check-2026-12-08.md)：三宿主发现；Claude 通过 strict 改写、写盘及独立 `ste-lint.py` 退出 `0`（`0` 违规）；ZCode `--mode build` 返回内联改写并于写/执行权限暂停、`--mode yolo` 空响应记 `FAIL`（Codex 额度受限）；不升级为 ZCode/Codex `ste-lint.py` 执行证明。
- [2026-12-08 Super Arch Doc host check](super-arch-doc-host-check-2026-12-08.md)：三宿主发现；Claude 与 ZCode（`--mode yolo`）运行 `new_doc.py` 产出并通过独立 `verify_doc.py`（退出 `0`）后超时记 `HOLD`（可选 PlantUML CLI 未运行，Codex 额度受限）；不升级为完整多阶段成文或 PlantUML 渲染证明。
- [2026-12-08 Super Diagram Design host check](super-diagram-design-host-check-2026-12-08.md)：三宿主发现与 Claude 启动行；Claude/ZCode 于超时前未生成 HTML 产物（Playwright `export_png.py` 未运行，Codex 额度受限）；不升级为图表渲染、自检实跑或导出证明。
- [2026-12-08 Super Ask Azhou host check](super-ask-azhou-host-check-2026-12-08.md)：三宿主发现；针对 README 原文 Mermaid 路由提问，Claude（`d67dacb8` 与 `bbeefa8c`）及 ZCode（`d67dacb8 --mode plan`）均推荐 `super-archify`（ZCode `bbeefa8c` 超时、Codex 额度受限）；不升级为全目录意图边界覆盖或 Codex 实跑证明。
- [2026-12-08 Super Excalidraw Diagram host check](super-excalidraw-diagram-host-check-2026-12-08.md)：三宿主发现与 Claude 启动行；Claude/ZCode 超时未写 `.excalidraw` 文件（npm/Playwright 渲染未运行，Codex 额度受限）；不升级为宿主生成、风格校验或离线渲染证明。
- [2026-12-08 Super Archify host check](super-archify-host-check-2026-12-08.md)：三宿主发现；Claude 通过 `finalize architecture`（含 `validate`/`deliver`/`check`/本地 Chrome `browser-check: pass`，未请求视觉审图）；ZCode `--mode build` 权限拒止与 `--mode yolo` 超时、`Codex` 额度受限记 `HOLD`；不升级为人工视觉审图或 ZCode/Codex 通过证明。
- [2026-12-08 Super Brainstorming host check](super-brainstorming-host-check-2026-12-08.md)：三宿主发现；Claude 通过无头第 1 轮开场提问（按约束关闭浏览器伴侣服务）；ZCode 超时、Codex 额度受限记 `HOLD`；不升级为伴侣服务器生命周期、多轮收敛或跨宿主证明。
- [2026-12-08 Super Gh Axi host check](super-gh-axi-host-check-2026-12-08.md)：三宿主发现（记录用户作用域同名上游副本）；Claude 在维护者授权下通过只读 `npx -y gh-axi@0.1.52 --help` 与 `repo view`（零写操作、零凭证泄露）；ZCode 权限拒止/超时、Codex 额度受限记 `HOLD`；不升级为写操作或 ZCode/Codex 实跑证明。
- [2026-12-08 Super Imagegen host check](super-imagegen-host-check-2026-12-08.md)：三宿主发现（含本机已安装私有 `azhou-imagegen`）；Claude 在 1 张限额内跑过 `--doctor --json` 与 `azhou_gen.py` 生成草图原件与 `completed` 回执后于 `azhou_export.py` 导出前超时记 `HOLD`（临时文件已删除）；ZCode 解析私有安装并权限拒止、参考图边界尝试超时、Codex 额度受限；不升级为 `azhou_export.py` 交付、商用许可或缺少私有安装时的 fail-closed 实跑证明。
- [2026-12-08 Super Lavish host check](super-lavish-host-check-2026-12-08.md)：三宿主发现；Claude 通过无符号链接/仓外路径安全预检与 `.lavish/demo.html` 生成（`complete_with_holds`，未授权的 `npx lavish-axi@0.1.98` 与浏览器审阅回路保持 `HOLD`）；ZCode 超时、Codex 额度受限；不升级为真实浏览器反馈轮询或写隔离工作树修改权限证明。

- [2026-11-24 Super Grill Me 宿主检出 on Claude Code](super-grill-me-host-check-claude-2026-11-24.md)：`8463555c` 上的项目级 link 安装、headless 发现，以及显式请求、未命名 hold 与模型自主到达三种调用的脱敏回执，基线提交上同一请求不触发访谈；记录五条偏差（暂停锚点一个字符损坏、带计划的回复没有阶段行、问题未按回是即接受措辞、普通输出模式会等模型自起的后台工作、同一宿主在小项目里读了参考文件后发出了阶段行）；不升级为个人根安装、交互会话、跨宿主、其他模型或首轮之后路径的证明。

- [2026-11-18 skill 升级 v1.2.2 审查说明](../docs/research/2026-11-18-skill-upgrade-v1.2.2.md)：正式稳定来源（`v1.2.1`+`v1.2.2` release，commit `71cd50ff`，neat-freak skill 版本仍 `3.1.1`）、三方能力比较与兼容台账 v5 重述（28 项处置零变动）；本轮零运行时变更、无 A/B/C 评测与受控演化内容，故无机器记录，证据为该审查说明与 provenance Update path 条目；不升级为模型质量或行为变更证明。

- [2026-11-10 skill 升级机器记录](skill-upgrade-2026-11-10.json) 与[审查说明](../docs/research/2026-11-10-skill-upgrade.md)：正式稳定来源、实际 A/B/C、独立合成验收、保护与恢复；C2 已获 exact-diff 人类批准，见[受控演化决定](../benchmarks/super-repo-pedant/history/project-evidence-promotion-2026-11-10.json)；该批准与整项上游同步及文档变更分别归因。

- [2026-08-23 public install smoke](public-install-smoke-2026-08-23.md)：从公开 GitHub 默认分支发现并隔离安装两个 canonical skill；不升级为发布、跨 harness 或模型质量证明。
- [2026-09-01 Foundation discovery/invocation on Claude Code](foundation-discovery-invocation-claude-2026-09-01.md)：四个 Foundation package 的项目级 link 安装、headless 主机发现与文档化只读调用；不升级为个人根安装、交互会话或跨 harness 一致性证明。
- [2026-09-01 Foundation discovery/invocation on zcode](foundation-discovery-invocation-zcode-2026-09-01.md)：四个 Foundation package 的项目级 link 安装、`skills list` 主机发现与文档化只读调用；调用依赖已授权的最小用户级 model provider 配置；不升级为 GUI 行为或跨 harness 一致性证明。
- [2026-09-04 Foundation discovery/invocation on Codex](foundation-discovery-invocation-codex-2026-09-04.md)：一次性检出上的 headless 会话列出全部四个 package 并执行文档化只读调用与完整 verify 门禁（setup 干跑对已管理根按契约 fail-closed）；不升级为交互 TUI 行为或跨 harness 一致性证明。
- [2026-10-06 Foundation discovery/invocation on Kimi Code](foundation-discovery-invocation-kimi-2026-10-06.md)：一次性检出上的 headless 会话在模型可见 skill 发现面列出十四个 canonical package 中的十三个（ask-azhou 记录为未出现的原因未诊断缺失），并执行文档化只读 info 调用（直跑复核一致）；不升级为交互 TUI、hook 面、MCP 传输或 doctor/setup/verify 调用证明。
- [2026-10-22 Brand compliance live receipt](brand-effect-audit-receipt-2026-10-22.md)：PR #324 后在 Claude Code headless 实弹四个 skill 的品牌启动/阶段锚点服从率与对抗探针拦截；启动行 75% 未达预声明 ≥95%，成功/失败/hold 与阶段锚点 100%；不升级为跨 harness 服从率或记忆署名实弹证明。机器读数见 [brand-effect-audit-2026-10-22/](brand-effect-audit-2026-10-22/)。

## 可进入 Git

- 脱敏 synthetic fixtures；
- 不含会话标识的聚合计数；
- 失败机制与证据哈希；
- 回归 prompts、验证命令、paired votes；
- 已知覆盖限制。

## 不进入 Git

- Codex 或 Claude 原始 JSONL；
- zcode 原始 session JSON；
- 带 request/correction excerpt 的采集报告；
- 用户路径、身份、账号、URL、token、私有代码或未公开资产。

本地运行 `collect_agent_history.py` 后，先用 `validate_evidence_bundle.py` 校验，再依据高信号哈希回看原始会话，把机制级结论写入 `benchmarks/super-repo-pedant/history/`。原始历史始终留在 runtime 自己的目录。
