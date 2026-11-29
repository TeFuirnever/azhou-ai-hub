# Azhou AI Hub principles

本页记录已确认的产品方向与取舍。它不替代 [Skill Standard](skill-standard.md)、[integration contract](integrations.md)、[support matrix](support-matrix.md) 或现有 license，也不把 Planned 工作变成已交付能力。[Roadmap](roadmap.md) 记录下一步；当前实现以 code、configuration 和原始 evidence 为准。

## Myself first, community-ready

先解决维护者真实使用中的 workflow 问题，再把有价值的能力做成别人可复用、可配置的 package。社区实践用于发现不同场景、改进能力与边界；不为了抽象上的完整性建设无人使用的平台。

## 两个互补 pillars

| Pillar | 主要价值 | 约束 |
|---|---|---|
| Human-facing Skills | 帮助人理解、判断并行动，补充 pstack、matt-style engineering workflows | 保持真实任务的 actionability，不重复接管已有 engineering workflow |
| Azhou UI personalization | 统一角色体验，可适度改善 readability 与 layout | 尊重 agent harness 的 native workflow、permissions、tools 与 model semantics；可配置、可逆，不做 replacement client |

原第三个 pillar（模型编排与路由）已于 2026-11-12 退役，不再是现役方向；见 [HUB-RET-001](decisions/hub-retirement-physical-deletion.md)。

各项能力独立 opt-in。某个 Skill 或 UI 的安装与启用不自动启用其他能力；现有每个 task 一个 workflow owner 的 composition rule 保持有效。

## Azhou IP 与 firsthand endorsement

Azhou IP 是一个统一角色，以及维护者亲自使用后认为 useful / valuable 的个人背书。统一 identity 不要求共享 runtime 或 character engine。Automated tests 证明对应 checks，不能代替 owner endorsement；个人使用反馈、正式 visual approval 和 community validation 分别记录。任何一种认可都不自动覆盖所有 harnesses、versions 或整个 catalog，也不追认未验证能力。

保留 upstream authorship、attribution、provenance 和现有 notices；Azhou identity 不抹去来源。能力适配与 Azhou identity 都是修改 upstream 的合理原因，但应保留 core behavioral intent，使用 harness native mechanisms，并清楚记录有意改变、fallback 与 unsupported states。无需强制 universal runtime 或跨 harness parity。

## Capability-first support 与维护

按真实 capability 选择适合的 harness，不永久规定全项目 Codex-first，也不要求所有 harness 同时支持。每项 support claim 写明 capability、upstream revision、实际 validated harness/version、evidence 与 known limits；未验证、experimental、unsupported、deprecated 如实标注，不用 portable package 推导 runtime parity。

Upstream updates 先 review 再 merge，不自动覆盖本地适配。Bug report、planned release 或 known breaking change 触发相关 revalidation；没有 SLA 或 all-version promise。Efficiency 或 cost comparisons 固定同一 task topology 和 quality criteria，计入 retries，区分 token counts、monetary cost 与 quota；没有对应 evidence 不宣称 savings。

## 让人理解，再作判断与行动

Explanation、structured output 与 visualization 都是工具；选择任务所需的最简单 presentation，不要求所有回答输出 HTML、固定 headings 或统一 artifact。保留影响判断的 evidence、limits、material uncertainty 和必要细节；显示更短不能缩减 underlying analysis、search 或 retained information。

Review Contract（Outcome、Evidence、Limits、Decision）只是轻量 candidate approach。目前只有一次 discussion example 与用户“更清楚”的反馈，尚无 quantitative proof；可在需要审阅和决策时试用，不强制每个 response 都套用，也不替代现有 Skill 的任务合同。

## 把复杂留给系统

做面向用户的取舍时，优先让人顺利完成手上的任务。授权、数据归属和风险边界遵循现有合同。

- 可以从任务、当前页面或可靠证据判断的，由系统判断。影响授权、发布范围或数据归属的选择交给人。
- 当前用不到的高级设置、历史和排查入口，等需要时再展开。
- 用户已授权、目标已确认的常规操作，直接完成并报告结果。
- 同一个动作在不同入口使用同样的名称、反馈和风险提示。
- 每次操作都回应。可逆的操作提供撤销或再次切换，涉及删除和覆盖时先展示影响范围。
- 刷新、返回、切换语言和后台更新时，保住正在阅读的位置、当前选择、焦点和未提交输入。出错时保留还能用的数据。
- 常用操作容易找到。删除、覆盖和变更安装范围需要明确行动。
- 入口就地说清下一步、操作对象和结果；失败时给出原因和可做的下一步。

### 上线前体验复核

官网、Skill 和 CLI 的用户可见功能、文案或交互有变化时，在合并或发布前对照上面八条复核最终候选版本。纯文案改动也要在实际呈现的位置读一遍。

- **官网**从支持范围内的桌面浏览器完成受影响的任务。根据改动检查首屏、窄窗口布局、键盘焦点、切换语言或返回，以及等待、空态、失败和撤销。
- **Skill**在适用的宿主里从实际调用入口走一遍，核对默认判断、提问时机、过程反馈，以及交付结果能否直接使用。
- **CLI**从真实命令入口核对用法、默认值、确认提示、输出与退出状态。涉及删除、覆盖或发布时，在隔离数据上核对影响范围、确认和恢复路径。

在 PR 的 Evidence 里记下走过的入口、场景和可观察结果，包括发现及修复的体验问题。没有 PR 的发布把同样的证据留在发布记录。现有证据对最终候选仍然有效时可以复用。受影响的路径缺少验证，或本次改动引入的体验问题还未修复时，暂缓合并或发布该改动。

## Rights-controlled assets 的 distribution intent

已确认的产品意图是：在有权控制的 Azhou character/assets 范围内，随 official packages 正常使用；单独 extraction、modification 或 redistribution 需另行 permission。这是 intended distribution boundary，**不是新 license，也不是已生效的追溯限制**。它不撤回已有 grants，不覆盖 upstream / third-party assets，也不表示全部代码或素材都可发布。

Code licensing 继续逐 component 遵循实际 [LICENSE](../LICENSE)、[third-party notices](../THIRD_PARTY_NOTICES.md) 和 package notices。落地 asset policy 前须核对具体资产的 ownership、provenance、已有 grants 与发布内容；冲突或缺失项是该资产/发布的 legal implementation blocker，不能通过本页默默替换 license 或改写既有授权。现有根 MIT 与 brand-asset notices 未建立逐资产的新限制，本次不把 policy intent 宣称为已完成 legal implementation；Agent Skin code 自 #441 独立重写后由根 MIT 覆盖；Agent Skin 的阿舟素材自 2026-11-13 以 CC BY-NC-ND 4.0 发布在 `assets/azhou/`，品牌见 TRADEMARKS.md；本地 private overlay 不分发。

## Lightweight community practice

采用 Try → Report → Improve → Verify：尝试一个真实任务，报告可复现问题或实际价值，提出小范围改进，再核对结果与边界。真实 examples、脱敏 failure cases、validation 和 documentation 都是有价值的贡献。不要求提交 private sessions、凭据或个人素材，不建设额外 contribution platform。
