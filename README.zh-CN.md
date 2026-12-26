# 🦊 Azhou AI Hub · 阿舟 AI 能力站

给 Agent 装上需要的技能，让它帮你画图、讲清复杂问题或审查代码。阿舟来源库收录 AI 官方文章，保留官方原文入口，详情页也会显示已审核的中文译文、阿舟随笔和官方视频入口。

[English](README.md) · [找技能](https://tefuirnever.github.io/azhou-ai-hub/zh/skills/) · [安装 Ask Azhou](#安装-ask-azhou) · [打开来源库](https://tefuirnever.github.io/azhou-ai-hub/zh/library/)

[按宿主选择安装方式](docs/installation.md#choose-your-agent-host)：ChatGPT Desktop、ZCode、Antigravity Desktop（实验性）和 Pi（有限支持）。建议使用宿主最新的官方稳定版。各能力已验证的宿主版本见[支持矩阵](docs/support-matrix.md)。ChatGPT Desktop 使用 Codex 引擎，CLI 检查不能代替桌面端验证。 已有安装时，请先查看[升级和卸载说明（英文）](docs/installation.md#upgrade-or-uninstall)。

官网的正式支持范围仅限桌面版 Google Chrome 和 Safari。详见[官网兼容性](https://tefuirnever.github.io/azhou-ai-hub/zh/support/#website-support)。

macOS 和 Windows 的 CLI、CI 与桌面宿主验证范围见[操作系统支持矩阵](docs/support-matrix.md#operating-system-support-deterministic-gate)。 Windows 从本地仓库安装时默认复制独立快照；macOS 和 Linux 仍默认创建链接。托管卸载只完成部分操作时，参阅[卸载记录与恢复说明](docs/foundations.md#managed-checkout-lifecycle-explicit-opt-in)；Windows 复制安装无法确认暂存目录已清理时，参阅[恢复说明](docs/installation.md#windows-notes)，不要盲目重试。在 macOS 上重启可能改变卷的设备号。安装对象的 inode、mode 与包摘要仍与受管理收据一致时，该收据继续有效，重启前留下的卸载记录也仍被认可。 Session Insights 的 Windows 发布条件见[私有输出说明](skills/super-session-insights/references/reflection-contract.md#output-security-by-platform)。

https://github.com/user-attachments/assets/4f126787-9da4-44d1-8968-7b122eda2efa

## 安装 Ask Azhou

不确定该用哪个技能时，先装 Ask Azhou。它会推荐一个适合任务的技能，说明理由和下一步。没有合适的技能时，它不会记录请求。

### 让 Agent 安装

在当前项目打开 Agent 会话，粘贴这段安装提示词。Agent 会先检查能否找到 Ask Azhou，再决定是否要安装。

> 请按 https://github.com/TeFuirnever/azhou-ai-hub/blob/main/docs/installation.md#install-with-an-agent 在当前项目只安装 super-ask-azhou，并确认当前 Agent 宿主能找到它。

<details>
<summary>手动安装</summary>

[按 Agent 工具选择安装方式（英文）](docs/installation.md#choose-your-agent-host)。Skills CLI 见[包管理器安装指南（英文）](docs/installation.md#package-manager-install)。也可以从本地仓库[手动复制（英文）](docs/installation.md#manual-copy)或[创建开发软链接（英文）](docs/installation.md#development-symlink)。

在 macOS 上，用 [Hub Doctor 核对 Pi 的项目级发现](docs/foundations.md#pi-project-skill-discovery)。[Pi 1.11.0 验收](evidence/pi-native-skills-acceptance-2026-12-22.md)用本机模拟服务验证了 25 个正式 Skill 的项目级安装、发现和显式斜杠命令展开，不等于已验证模型执行或自动选用。独立的 [Pi 审查包](packages/super-agent-cast/README.md) 需显式启用，支持文本审查及实验性的 macOS 隔离快照审查、解释和构建。

Antigravity Desktop 的[项目级候选安装方式（英文）](docs/installation.md#try-antigravity-desktop)可安装单个 Skill，或同时安装 Hub Skills 和 Agent Rules Books。已测试部分 Desktop 和 CLI 案例，但宿主尚未进入正式生产支持范围；详见[逐模块记录](evidence/antigravity-recon-2026-12-01.md#module-level-observations)。Session Insights 会明确提示 Antigravity 会话统计尚不支持。此方式不会安装 pstack、Hooks 或 Azhou Agent Workbench；这些能力的 Antigravity 插件与 Hook 候选正在开发，已在部分 CLI 与 Desktop 案例中验证 pstack 子代理调用和工作台计时、刷新。当前工作台候选默认开启计时 Hook。用户可另行开启 Token 用量 Hook，允许工作台读取会话记录来计算 Token 数和模型调用均速。早期修订版曾通过[有限用量验证](evidence/workbench-antigravity-usage-2026-12-02.md)覆盖一次已安装的 Desktop 用量路径。完整工作流和安装验收仍待完成；依赖浏览器的流程可能需要宿主权限。从本地仓库复制安装要求文件系统支持目标不存在时的原子重命名。

渲染或导出 Excalidraw 图前，先核对[本地运行要求（英文）](skills/super-excalidraw-diagram/references/setup.md#runtime-requirements)。

### 在 Codex 里首次安装

如果让 Agent 代装，请用[仅安装到当前项目的步骤（英文）](docs/installation.md#install-with-an-agent)，不会改动 `.gitignore`。

登录 Codex，在项目目录用 Node.js 22.20 或更新版本运行下面的命令，按提示确认安装到当前项目：安装范围保持 **Project**，确认时选 **Yes**。安装器随后会询问是否为所有项目添加第三方 `find-skills` 技能，不需要就选 **No**。

~~~bash
npx skills add https://tefuirnever.github.io/azhou-ai-hub/downloads/super-ask-azhou.tgz --agent codex
~~~

</details>

<a name="在-codex-里试一次"></a>

### 试用 Ask Azhou

在同一项目打开新会话，让 Agent 用 `super-ask-azhou` 回答下面的问题。在 Codex 里可以直接粘贴整段示例。Ask Azhou 应推荐 `super-archify`。

> `$super-ask-azhou` 我有一段 Mermaid，想把它做成可以交互查看的架构图。该用哪个 Hub 技能？

[安装 Archify](https://tefuirnever.github.io/azhou-ai-hub/zh/skills/#super-archify) · [代码分析指南（英文）](skills/super-archify/modules/code-analysis/README.md) · [排查已安装的技能（英文）](docs/installation.md#check-that-your-host-finds-the-skill) · [更新或卸载前的检查（英文）](docs/installation.md#upgrade-or-uninstall)

## Skills

[按任务搜索技能](https://tefuirnever.github.io/azhou-ai-hub/zh/skills/)。已知道要做什么时，可以直接打开对应的[例子](#上手试试)。
在站内打开技能说明后，即使切换了语言，也能回到原来的搜索结果。

<details>
<summary>全部 25 个可安装包</summary>

| 技能 | 能帮你做什么 |
|---|---|
| [Azhou Info](skills/super-azhou-info/SKILL.md) | 查看 Hub 本地仓库的 Git 修订、运行环境和支持情况。 |
| [Azhou Doctor](skills/super-azhou-doctor/SKILL.md) | 只读排查 Hub 仓库或本地安装的问题。 |
| [Azhou Setup](skills/super-azhou-setup/SKILL.md) | 用本地 Hub 仓库预览并安装、更新或卸载技能。 |
| [Azhou Verify](skills/super-azhou-verify/SKILL.md) | 运行完整的仓库检查。 |
| [Super Repo Pedant](skills/super-repo-pedant/SKILL.md) | 交接前只读核对文档、规则与实现，审计记录保存在受审仓库之外。 |
| [Excalidraw Diagram](skills/super-excalidraw-diagram/SKILL.md) | 离线绘图或转换 Mermaid，再导出 SVG 或 PNG。状态图、类图、ER 图等可继续编辑；饼图等类型仍以嵌入图片呈现。 |
| [Eli5](skills/super-eli5/SKILL.md) | 用一份可独立打开的 HTML 图解讲清复杂概念。 |
| [Ask Azhou](skills/super-ask-azhou/SKILL.md) | 描述你要做的事，找到适合的技能。 |
| [Arch Doc](skills/super-arch-doc/SKILL.md) | 从上游资料起草或审查架构文档；脚手架使用指定标题并拒绝已有输出路径。 |
| [Session Insights](skills/super-session-insights/SKILL.md) | 从已授权的本地 Agent 会话整理使用情况；[Pi v3 线性会话快照预览](skills/super-session-insights/references/report-contract.md#pi-v3-opt-in)仅在明确指定存储目录后运行，目前只验证了合成会话。 |
| [ASD-STE100](skills/super-asd-ste100/SKILL.md) | 用 ASD-STE100 规则改写给 Agent 看的英文指令。 |
| [Archify](skills/super-archify/SKILL.md) | 用 Archify v3.3.5 把系统、方案或代码库变成可交互的 HTML 架构图。 独立的 PR 入口可生成本地变更图并预览拟发布内容。 |
| [Lavish](skills/super-lavish/SKILL.md) | 把 Agent 的输出做成可审阅的 HTML，再把批注发回 Agent。 本机评审仅使用 loopback。 |
| [Imagegen](skills/super-imagegen/SKILL.md) | 用本机已安装的私有 azhou-imagegen 技能生成无参考图的普通图片并交付不含提示词和本机路径的导出副本，或执行已准备好的候选请求。 |
| [Super Margin Sieve](skills/super-margin-sieve/SKILL.md) | 审计代码注释，把重要决策写入 ADR，并用 ratchet 防止注释债反弹。 |
| [称墨 · Super Ink Scale](skills/super-ink-scale/SKILL.md) | 把 Agent 指令中的可执行规则交给代码，再用盲测判断哪些文字值得留下。 |
| [Super Agent Cast](skills/super-agent-cast/SKILL.md) | 通过宿主已授权的入口，请另一位 Agent 出方案、做复核或执行独立任务。 |
| [Super Maker’s Mark](skills/super-makers-mark/SKILL.md) | 为 Markdown 文档或 PR 草稿添加可选、可撤回的产物署名；经授权的 Agent 贡献 PR 在创建时使用。 |
| [Super Sounding Line](skills/super-sounding-line/SKILL.md) | 用专家动作、原始材料、具体方法和独立验证把任务做深，不扩大范围。 |
| [Rederive](skills/super-rederive/SKILL.md) | 通过重新推导设计，理解一个代码库。 |
| [i-have-adhd](skills/super-i-have-adhd/SKILL.md) | 把下一步放在最前面，每次给 ADHD 读者一小组行动。 |
| [Gh Axi](skills/super-gh-axi/SKILL.md) | 通过面向 Agent 的 CLI 操作 GitHub，支持按行读取 CI 日志。 |
| [Diagram Design](skills/super-diagram-design/SKILL.md) | 设计 HTML 或 SVG 图表，也可导入 draw.io、Mermaid、Excalidraw 和 PlantUML。 |
| [Frontend Design](skills/super-frontend-design/SKILL.md) | 为新界面或改版选设计方向，评审配色、排版和布局。 |
| [Brainstorming](skills/super-brainstorming/SKILL.md) | 动手前澄清需求、比较方案并确认设计。浏览器会记录点击和显式选择。 |

</details>

Repo Pedant 的[演进保护](skills/super-repo-pedant/references/evolution-contract.md)在 Git 配置改变项目身份时暂停依赖身份的操作；创建全局候选时拒绝本地状态中属于其他项目的记录，并在显式指定的信号文件不可用时停止创建候选。当前信号必须带隐私和授权分类，且只能包含已定义字段；旧版信号可以省略分类。无效行计入解析错误，归档时仍保留在活动批次中。项目、会话和证据 digest 继续接受运行时既有的 16–64 位十六进制长度。

### 上手试试

- [画一张登录时序图](docs/demos/super-excalidraw-diagram.md)，交付可编辑源文件和 PNG。
- [从上游资料起草架构文档](docs/demos/super-arch-doc.md)，确认结论有依据。
- [检查代码交接前的遗漏](docs/demos/super-repo-pedant.md)，找出还没解决的事项。

## Agent Rules Books

用工程书里的方法设计、重构和审查代码。请在使用规则的工作区安装。[查看 14 套规则](docs/agent-rules-books.zh-CN.md) · [安装指定规则](docs/installation.md#install-agent-rules-books)

<details>
<summary>在 Codex 里手动安装一套规则</summary>

~~~bash
npx skills add https://tefuirnever.github.io/azhou-ai-hub/downloads/refactoring.tgz --agent codex
~~~

安装器会询问是否为所有项目添加第三方 `find-skills` 技能，不需要就选 **No**。

</details>

## 集成

- [Super Workbench](packages/azhou-agent-inspector/README.md) 可在 ChatGPT Desktop、ZCode 和已信任的 Pi 项目中查看单轮指标。
- [Super Engineering Kit](docs/super-engineering-kit.md) 将三个工程组件组成 Codex 引擎的原生候选插件，为 ZCode 提供含 32 个 Skills 的 CLI 市场候选包，为 Pi 提供含 63 个 Skills 的原生候选包，并为 Antigravity 提供仅经 CLI 验证、含 52 个 Skills 的实验性原生候选插件。ZCode、Pi 和 Antigravity 不注册审查角色、不启用调度、Hook 或 MCP；Antigravity Desktop 中的 Skill 调用尚未验证，现有独立安装不受影响。
- [Super Agent Cast for Pi](packages/super-agent-cast/README.md) 是独立的可选包，默认不启用。在已信任项目中，通过角色配置表显式选择确切的工作模型：文本审查（`/azhou-cast`）仅接收批准的 brief，实验性的 macOS 原生隔离审查（`/azhou-cast-native`）仅读取批准的内联快照，实验性的原生解释（`/azhou-cast-explain`）返回带有快照原文引用、语义未经验证的解释，不访问历史，实验性的原生构建（`/azhou-cast-build`）仅返回经批准且有界的产物预览，不应用到项目；实验性的有序交叉评审（`/azhou-cast-cross-judge`）使用另行选择的确切非推理路由，按获批评分标准比较两份快照，最多四次请求。用 `/azhou-cast-check` 在不发出模型请求的情况下检查确切角色及路由是否满足本地配置条件，不验证启动器或凭据是否实际有效。原生角色要求审核过的完整运行时树和沙箱启动器校验值；父进程最多向选定的供应商及模型发送五次审查/解释或九次构建请求，可能产生费用。不启用自动调度或通用独立调度。原生审查和解释只在仍有获批快照未读时提供读取工具；全部验证后直接回答，不再提供工具。失败时仅显示固定原因代码，不披露供应商原始错误信息。明确声明的 GLM-5.3-Flash Messages 兼容路由仅允许规范的数字环回端点，不允许回退或重定向；仍需信任选定代理，不恢复 Claude 支持。 原生解释器每次回复只允许一次读取，不接受批量调用；固定的工具形状错误码不暴露原始参数，三快照 Flash 真实解释尚未通过验收。
- [阿舟鼠标指针](assets/cursors/azhou-double-hug/README.md)是独立的 macOS Mousecape 主题，悬停在链接上时显示手形指针。
- [阿舟跟随挂件](packages/azhou-cursor-pendant/README.md)在 macOS 上跨应用跟随鼠标。鼠标停稳后偶尔眨眼，松开拖拽时抱一下尾巴。可从仓库本地构建体验。

<details>
<summary>集成支持详情</summary>

| 项目 | 包 | 当前支持范围 |
|---|---|---|
| `azhou-agent-inspector` | [Super Workbench](packages/azhou-agent-inspector/README.md) | ChatGPT Desktop 可打开会话侧栏；ZCode 从输入框进入，在同一面板展开历史和本机资源。[安装 Pi 原生包](packages/azhou-agent-inspector/README.md#pi-terminal-workbench)后，在已信任项目的输入框下方查看单轮指标。macOS 上的 Pi 1.11.0 已用模拟用量验证，未测试真实供应商。Antigravity 仍为实验性支持。[各版本验收记录](docs/support-matrix.md#azhou-agent-workbench)。 |
| `pstack` | [pstack-agent-harness](packages/pstack-agent-harness/README.md) | `pstack-azhouzhou` 0.15.51 **候选版**：Codex 原生插件，以及自带捆绑 Skills 的 ZCode 插件。带日期的证据与限制：[支持矩阵](docs/support-matrix.md#optional-integrations)。 |
| `agent-compatibility` | [Agent Compatibility 试点](packages/agent-compatibility/README.md) | 固定上游与扫描器，提供四项仓库检查。可为 ZCode、Codex 和实验性的 Antigravity 生成项目包与用户级原生插件；Codex 个人角色需单独安装。 |
| `super-engineering-kit` | [Super Engineering Kit](docs/super-engineering-kit.md) | Codex 组合插件、ZCode 的 32 个 Skills CLI 市场候选包、Pi 的 63 个 Skills 原生候选包，以及通过原生 CLI 注册与移除验证、含 52 个 Skill 名称的 Antigravity 实验性候选插件。ZCode、Pi 和 Antigravity 不注册角色或启用调度；所有候选包均不注册 Hook 或 MCP。Antigravity Desktop 中的 Skill 调用尚未验证。 |
| `super-agent-cast` | [Super Agent Cast for Pi](packages/super-agent-cast/README.md) | 可选文本审查和实验性的 macOS 原生隔离快照审查、解释、构建预览；Pi 1.11.0 安装、命令与拒绝场景均以模拟回环证据验证。不声称真实供应商执行或通用独立调度。 |
| `cursor-toolkit` | [Cursor Engineering Toolkit](packages/cursor-toolkit/README.md) | 固定上游的 Thermos、CLI 设计指导及选定的 Team Kit 验证流程。宿主安装包为候选版；请查看 [ZCode 只读审查的记忆边界](packages/cursor-toolkit/README.md#zcode-read-only-reviews)。 [四宿主浏览器实测](evidence/cursor-toolkit-followup-2026-12-12.md)覆盖 PR 差异画布。 |

</details>

<a name="退役面"></a>

## 项目入口

- [安装与维护（英文）](docs/installation.md) · [获取帮助或报告故障](https://tefuirnever.github.io/azhou-ai-hub/zh/support/#get-help) · [查看 Agent 支持哪些技能（英文）](docs/skill-platform-view.md)
- [文档目录（英文）](docs/README.md) · [技能规范](docs/skill-standard.md) · [参与贡献](CONTRIBUTING.md) · [更新记录](CHANGELOG.md)
- [技能验证依据（英文）](docs/skill-evidence.md) · [安全问题](SECURITY.md) · [已退役工具](docs/architecture.md#retired-surfaces)

<details>
<summary>开发者命令（Foundation CLI）</summary>

每个适配器都委派给该 checkout 的零依赖 Foundation CLI，因此下面的命令要在本仓库的 clone 中执行——这是 checkout 辅助路线，与上文的包管理器安装不同（[checkout 辅助安装](docs/installation.md#checkout-assisted-setup)）。[Codex 发现检查](docs/installation.md#check-codex-discovery) · [Foundation CLI 合同](docs/foundations.md)

| Agent Skill | CLI 权威命令 | 修改边界 |
|---|---|---|
| `super-azhou-info` | `info`、`version` | 只读报告项目、运行时、Git revision 和 dirty state。 |
| `super-azhou-doctor` | `doctor` | 只读诊断仓库、指定安装目录及宿主。名字相同不代表由 Hub 安装。可选的 Treehouse lease 检查只读取租约记录和 Git 登记，不修复池状态，见 [Treehouse 诊断](docs/foundations.md#treehouse-diagnostics)。`--verify` 的验证子进程限时 10 分钟，有输出时会报告最后一行。 |
| `super-azhou-setup` | `setup`、`repair`、`migrate`、`uninstall` | 先 dry-run。安装时绑定已核对的计划；修复、迁移和卸载需要受管理收据，并在执行时重新检查当前状态。在 POSIX 上发布受管理收据及记录卸载要求文件系统支持硬链接。 |
| `super-azhou-verify` | `verify` | 运行可公开复现的仓库完整性 gate：gate 输出中捕获到的 Foundation setup JSON 结果，若格式损坏、被截断，或状态不是 `pass`/`dry_run`，整个判定即为红（不通过）。 |

~~~bash
python scripts/azhou_hub.py info --json
python scripts/azhou_hub.py version --json
python scripts/azhou_hub.py doctor --json
python scripts/azhou_hub.py setup --skill super-repo-pedant --target /absolute/path/to/harness/skills --json
python scripts/azhou_hub.py verify
~~~

仓库验证会使用[贡献指南](CONTRIBUTING.md#start)中固定版本的注释词法分析器。

查看[完整确定性测试套件](docs/foundations.md#commands)和[验证依据](docs/skill-evidence.md)。

</details>

## 许可证

阿舟维护的代码：[MIT](LICENSE)。阿舟素材：[CC BY-NC-ND 4.0](assets/azhou/NOTICE.md)。名称、标识与角色：[TRADEMARKS.md](TRADEMARKS.md)。第三方组件保留自己的声明与许可证：[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。
