# 🦊 Azhou AI Hub · 阿舟 AI 能力站

给 Agent 装上需要的技能，让它帮你画图、讲清复杂问题或审查代码。阿舟来源库收录 AI 官方文章，保留官方原文入口，详情页也会显示已审核的中文译文、阿舟随笔和官方视频入口。

[English](README.md) · [找技能](https://tefuirnever.github.io/azhou-ai-hub/zh/skills/) · [安装 Ask Azhou](#安装-ask-azhou) · [打开来源库](https://tefuirnever.github.io/azhou-ai-hub/zh/library/)

官网的正式支持范围仅限桌面版 Google Chrome 和 Safari。详见[官网兼容性](https://tefuirnever.github.io/azhou-ai-hub/zh/support/#website-support)。

https://github.com/user-attachments/assets/4f126787-9da4-44d1-8968-7b122eda2efa

## 安装 Ask Azhou

不确定该用哪个技能时，先装 Ask Azhou。它会根据任务推荐技能，你可以再安装需要的那一个。

### 让 Agent 安装

在当前项目打开 Agent 会话，粘贴这段安装提示词。Agent 会先检查能否找到 Ask Azhou，再决定是否要安装。

> 请按 https://github.com/TeFuirnever/azhou-ai-hub/blob/main/docs/installation.md#install-with-an-agent 在当前项目只安装 super-ask-azhou，并确认当前 Agent 宿主能找到它。

<details>
<summary>手动安装</summary>

[按 Agent 工具选择安装方式（英文）](docs/installation.md#choose-your-agent-host)。Skills CLI 见[包管理器安装指南（英文）](docs/installation.md#package-manager-install)。也可以从本地仓库[手动复制（英文）](docs/installation.md#manual-copy)或[创建开发软链接（英文）](docs/installation.md#development-symlink)。

Antigravity Desktop 的[项目级候选安装方式（英文）](docs/installation.md#try-antigravity-desktop)可安装单个 Skill，或同时安装 Hub Skills 和 Agent Rules Books；已测试隔离的 Info、Doctor、Setup 预览及 MCP 案例，但宿主尚未进入正式生产支持范围；各模块证据见[逐模块记录](evidence/antigravity-recon-2026-12-01.md#module-level-observations)。CLI sandbox 测试检查了 Diagram Design 的三个导入路径修正和项目内 onboarding 文件。Session Insights 会明确提示 Antigravity 会话统计尚不支持。Repo Pedant 有针对单个授权转写文件的实验性读取器；保守的读取调用识别可能漏掉 shell 读取，事件序号有缺口的文件会被拒绝；不能据此认定会话绑定或进化证据已验证。在 sandbox 中直接读取宿主转写的测试被拒绝访问，具体权限原因尚未确定。反思报告的输出修复已在记录的候选版本上通过 sandbox 完整门禁；浏览器检查可能需要宿主权限。一次 Excalidraw CLI sandbox 渲染被本地资源服务访问限制阻断。Azhou Setup 可引导[实验性项目副本更新（英文）](docs/installation.md#preview-a-project-copy-update)，替换一个已审核的副本并保留备份与恢复记录；本地修改只保存在备份中，不会自动合并。当前或旧收据目录中有任何条目时，即使属于其他 Skill，也会阻止更新。Linux tmpfs 和 ext4 的合成测试及一次 Antigravity CLI sandbox 更新已通过；另一次 CLI 预览无法访问工作目录外的 checkout。Desktop 更新路径仍未验证。从本地仓库复制安装要求文件系统支持目标不存在时的原子重命名。托管迁移若报告 partial，恢复前应检查保留的备份。

渲染或导出 Excalidraw 图前，先核对[本地运行要求（英文）](skills/super-excalidraw-diagram/references/setup.md#runtime-requirements)。

### 在 Codex 里首次安装

登录 Codex，在项目目录用 Node.js 22.20 或更新版本运行下面的命令，按提示确认安装到当前项目。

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
<summary>全部 21 个可安装包</summary>

| 技能 | 能帮你做什么 |
|---|---|
| [Azhou Info](skills/super-azhou-info/SKILL.md) | 查看 Hub 本地仓库的版本、运行环境和支持情况。 |
| [Azhou Doctor](skills/super-azhou-doctor/SKILL.md) | 只读排查 Hub 仓库或本地安装的问题。 |
| [Azhou Setup](skills/super-azhou-setup/SKILL.md) | 用本地 Hub 仓库预览并安装、更新或卸载技能。 |
| [Azhou Verify](skills/super-azhou-verify/SKILL.md) | 运行完整的仓库检查。 |
| [Super Repo Pedant](skills/super-repo-pedant/SKILL.md) | 交接前检查文档、规则和实现是否一致。 |
| [Excalidraw Diagram](skills/super-excalidraw-diagram/SKILL.md) | 画一张可继续编辑的 Excalidraw 图，并导出 SVG 或 PNG。 |
| [Eli5](skills/super-eli5/SKILL.md) | 用一份可独立打开的 HTML 图解讲清复杂概念。 |
| [Ask Azhou](skills/super-ask-azhou/SKILL.md) | 描述你要做的事，找到适合的技能。 |
| [Arch Doc](skills/super-arch-doc/SKILL.md) | 从上游资料起草或审查架构文档；脚手架使用指定标题并拒绝已有输出路径。 |
| [Session Insights](skills/super-session-insights/SKILL.md) | 从已授权的本地 Agent 会话整理使用情况和工作规律。 |
| [ASD-STE100](skills/super-asd-ste100/SKILL.md) | 用 ASD-STE100 规则改写给 Agent 看的英文指令。 |
| [Archify](skills/super-archify/SKILL.md) | 把系统、方案或代码库变成可交互的 HTML 架构图。 |
| [Lavish](skills/super-lavish/SKILL.md) | 把 Agent 的输出做成可审阅的 HTML，再把批注发回 Agent。 |
| [Imagegen](skills/super-imagegen/SKILL.md) | 用本机已有的私有 azhou-imagegen 技能执行生图请求。 |
| [Rederive](skills/super-rederive/SKILL.md) | 通过重新推导设计，理解一个代码库。 |
| [i-have-adhd](skills/super-i-have-adhd/SKILL.md) | 把下一步放在最前面，每次给 ADHD 读者一小组行动。 |
| [Gh Axi](skills/super-gh-axi/SKILL.md) | 通过面向 Agent 的 CLI 操作 GitHub。 |
| [Diagram Design](skills/super-diagram-design/SKILL.md) | 设计 HTML 或 SVG 图表，也可导入 draw.io、Mermaid、Excalidraw 和 PlantUML。 |
| [Frontend Design](skills/super-frontend-design/SKILL.md) | 为新界面或改版选设计方向，评审配色、排版和布局。 |
| [Brainstorming](skills/super-brainstorming/SKILL.md) | 动手前澄清需求、比较方案并确认设计。 |
| [Grill Me](skills/super-grill-me/SKILL.md) | 逐个追问方案里的关键决定，发现没想清楚的地方。 |

</details>

Repo Pedant 的[演进保护](skills/super-repo-pedant/references/evolution-contract.md)在 Git 配置改变项目身份时暂停依赖身份的操作；创建全局候选时拒绝本地状态中属于其他项目的记录，并在显式指定的信号文件不可用时停止创建候选。当前信号必须带隐私和授权分类，且只能包含已定义字段；旧版信号可以省略分类。无效行计入解析错误，归档时仍保留在活动批次中。项目、会话和证据 digest 继续接受运行时既有的 16–64 位十六进制长度。

### 上手试试

- [画一张登录时序图](docs/demos/super-excalidraw-diagram.md)，交付可编辑源文件和 PNG。
- [从上游资料起草架构文档](docs/demos/super-arch-doc.md)，确认结论有依据。
- [检查代码交接前的遗漏](docs/demos/super-repo-pedant.md)，找出还没解决的事项。

## Agent Rules Books

用工程书里的方法设计、重构和审查代码。[查看 14 套规则](docs/agent-rules-books.zh-CN.md) · [安装指定规则](docs/installation.md#install-agent-rules-books)

<details>
<summary>在 Codex 里手动安装一套规则</summary>

~~~bash
npx skills add TeFuirnever/azhou-ai-hub --skill refactoring --agent codex
~~~

</details>

## 集成

- [阿舟 Agent 工作台](packages/azhou-agent-inspector/README.md)在 Codex 和 ZCode 显示对话耗时和速度。
- [pstack](packages/pstack-agent-harness/README.md)提供实现和审查工作流。当前状态见[支持矩阵](docs/support-matrix.md#optional-integrations)。
- [阿舟鼠标指针](assets/cursors/azhou-double-hug/README.md)是独立的 macOS Mousecape 主题，悬停在链接上时显示手形指针。
- [阿舟跟随挂件](packages/azhou-cursor-pendant/README.md)在 macOS 上跨应用跟随鼠标。鼠标停稳后偶尔眨眼，松开拖拽时抱一下尾巴。可从仓库本地构建体验。

<details>
<summary>集成支持详情</summary>

| 项目 | 包 | 当前支持范围 |
|---|---|---|
| `azhou-agent-inspector` | [阿舟 Agent 工作台](packages/azhou-agent-inspector/README.md) | Codex 会话侧面板、ZCode 输入框状态项与会话仪表盘。两个面板都显示整轮耗时和速率，可按需展开性能详情。宿主提供实际请求的用量和窗口上限时，详情会显示 Context 占用。工作台 0.12.13 遵循系统的「减少动态效果」偏好。通过各宿主自己的插件管理器安装。[各版本验收记录与待验项](docs/support-matrix.md#azhou-agent-workbench)。 |
| `pstack` | [pstack-agent-harness](packages/pstack-agent-harness/README.md) | `pstack-azhouzhou` 0.15.43 **候选版**：Codex 和 Claude Code 原生插件，以及自带捆绑 Skills 的 ZCode 插件。带日期的证据与限制：[支持矩阵](docs/support-matrix.md#optional-integrations)。 |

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
| `super-azhou-doctor` | `doctor` | 诊断仓库、显式安装 target 和宿主陈旧安装，不自动修复。可选的 Treehouse lease 检查只读取租约记录和 Git 登记，不修复池状态，见 [Treehouse 诊断](docs/foundations.md#treehouse-diagnostics)。`--verify` 的验证子进程限时 10 分钟，有输出时会报告最后一行。 |
| `super-azhou-setup` | `setup`、`repair`、`migrate`、`uninstall` | 先 dry-run。安装时绑定已核对的计划；修复、迁移和卸载需要受管理收据，并在执行时重新检查当前状态。 |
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
