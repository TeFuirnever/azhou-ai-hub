# Azhou Skill Standard

本准则是 Azhou AI Hub 所有 skill 的项目级权威。它约束新 skill、上游改造、依赖、交互、证据、评测、演化和收尾；各 skill 只在自己的 `SKILL.md` 与 references 中补充领域行为，不复制第二份项目准则。

适用边界：`skills/` 的独立安装、neutral core、品牌、来源与组合要求保持有效。两个可选的外部接入由 [接入合同](integrations.md) 约束；它们可以显式调用来源项目的宿主安装器，但不因此成为 canonical Skill，也不要求改写为统一 Skill。宿主角色与动画仍由外部来源维护；不能借接入入口绕过下文的编排组合律。

## 1. 当前事实与授权

- 代码、锁文件、机器配置和真实运行结果是当前行为；spec、计划和历史对话表达目标或证据，不能伪装成已实现能力。
- 用户要求实现时修改最小必要范围。删除、发布、部署、全局 agent 配置、归属不明 memory 和无关跨仓写入保持 checkpoint。
- 上游改造必须保留来源、许可证和能力基线。非冲突能力默认保留；替代或移除能力必须有兼容清单、回归和理由。
- 工作树已有修改先判定归属。模糊重叠暂停该项，独立工作继续。

### 1.1 Scope and attribution

任务开始时分别记录：允许修改的目标、只读机制参考、必须保护的对象、评测对象与收益统计范围。参考源码可用于理解机制，不自动成为迁移目标；保护对象不自动成为评测对象。已有资产不因名字包含 skill 或 `super-` 而获得升级资格。

pstack 是独立的上游维护对象，不属于 Hub Skill 升级、增强或自主演化范围，其随附 skills 同样排除。普通 Skill 任务不得修改其源码、补丁队列、版本、生成物、安装态、配置或调用行为，也不得将 pstack 维护任务计入本轮收益。上游同步或维护必须是单独明确授权的任务，遵守既有来源与构建合同；既有兼容层和补丁不得借规则整理擅自删除，也不能宣称整个分发包已与上游逐字节一致。

共享文件允许为已授权目标作必要修改，但必须核验对保护对象的有效配置和行为无改变；确有依赖冲突只暂停受影响项。未经归因的宿主配置漂移保留为 observation：写入者未知就记录未知，不自动记作本任务缺陷。hold 必须说明受影响动作、依赖/证据、负责人和解除条件；若不能排除相关安全影响，暂停对应动作，而非默认阻塞所有独立工作。没有授权不回写环境、不修复范围外对象。影响实验控制的漂移限制相应实验结论，不能通过改名为 observation 掩盖真实安全失败。

### 1.2 Stable-source updates

- 先枚举正式 canonical skills 和仓库纳管的项目工程 skills；排除历史快照、临时副本、缓存及 pstack 随附 skills。分别记录原创/原样保留/改造分类、原引入 pin、当前能力基线、本地运行实现和目标版本。
- 以执行时官方原始发布证据认定最新稳定版，解析到不可变 commit，核对相关文件和许可证；区分仓库 release 与 skill 自身版本。默认分支 HEAD、元数据版本或 prerelease 不自动成为 stable。无正式稳定发布、来源不明、原创及暂缓项分别报告，不能伪造“已更新”。
- 比较“原采用上游基线 / 当前本地实现 / 目标稳定版”，按能力迁移，保留本地增强和仍有效的兼容约束。替代、删除或暂缓必须有具体理由和验证；provenance、许可、兼容记录与实际代码一起更新。上游同步与新增机制分开归因，不以 skill 或框架数量增长作为成果。

## 2. 包结构与运行边界

每个 canonical skill 独立安装在 `skills/<canonical-name>/`，只带运行时需要的内容。

“独立安装”表示完整复制单个 canonical package 后，harness 能单独发现并加载它；不表示 package 必须内置所有外部运行时。Package 不得依赖兄弟 skill 目录，但可以声明 Python、Node、浏览器或显式 repository checkout 等外部依赖。此类依赖必须在 package-local setup 中写明最低版本、定位方式、失败边界和验证命令；缺失时 fail closed，不能扫描无关目录或静默复制第二份权威实现。

| Surface | 何时需要 | 约束 |
|---|---|---|
| `SKILL.md` | 必须 | 入口、触发、顺序、边界；保持可扫描 |
| `references/` | 复杂规则、setup、provenance、schema 或深度说明 | 按需读取，不把全部细节塞回入口 |
| `scripts/` | 可机械验证、转换或重复执行的动作 | 优先标准库、确定性、`--help`、明确退出码 |
| `assets/` / `templates/` | 运行时 schema、素材或可复用起点 | 保留来源、版本和许可证；不放评测答案 |
| `references/setup.md` | 有外部依赖 | 写最低版本、锁定来源、dry-run、安装、验证、系统修改边界 |
| `references/brand-layer.md` | 有交互式多阶段流程 | 固定品牌锚点、状态映射、收据与 Unicode 降级 |
| `references/history-evolution.md` | 从历史运行持续改进 | 定义采集、隐私、失败分类和 promotion gate |

上述 `--help` 约定适用于 Hub 自维护的命令入口。豁免范围包括：逐字节锁定的上游辅助脚本 `skills/super-brainstorming/scripts/start-server.sh`、`skills/super-brainstorming/scripts/stop-server.sh`；开发构建和内部辅助脚本 `skills/super-archify/scripts/delivery-update-child.mjs`、`skills/super-archify/scripts/generate-brand-marks.mjs`、`skills/super-archify/scripts/generate-validators.mjs`、`skills/super-archify/scripts/check-update.mjs`；源码参考脚本 `skills/super-rederive/scripts/history.sh`、`skills/super-rederive/scripts/structure.py` 和 `skills/super-archify/scripts/render-examples.mjs`；纯库模块 `skills/super-archify/scripts/update-contract.mjs`、`skills/super-brainstorming/scripts/helper.js`、`skills/super-rederive/scripts/azhou_runtime_state.py`、`skills/super-repo-pedant/scripts/azhou_runtime_state.py`、`skills/super-repo-pedant/scripts/promotion_binding.py`、`skills/super-session-insights/scripts/reflection_windows_publish.py`；以及上游组件 `skills/super-diagram-design/`、`skills/super-archify/modules/`、`skills/super-archify/pr/`、`skills/super-archify/story/` 和 `skills/super-archify/renderers/shared/svg-bake.mjs`。

开发期 prompts、expected outputs、fixtures、judge records、真实运行聚合和 benchmark runner 统一放在仓库级 `benchmarks/<skill>/`。运行时包不包含 `benchmarks/`、`agents/openai.yaml` 或其他模型专用身份；Codex、Claude、zcode 和其他 harness 共享同一个 neutral core。

Hub checkout 不保留项目级 Skill。对外分发的 Agent Rules Books 位于 `packages/agent-rules-books/skills/`，独立于 `skills/` 下的 canonical 清单。每套规则随安装保留上游许可。

### 2.1 运行状态命名空间

- 可安装包继续位于 `skills/<canonical-name>/`；Azhou 自有的项目内运行状态统一位于 `<authorized-root>/.azhou/<canonical-name>/`。
- `hub` 是保留命名空间：跨 Skill 安装与生命周期 receipt 只能位于显式安装目标的 `.azhou/hub/`。Skill 不得占用它。
- `.git`、`.codex`、`.claude`、`.agents`、`.omx`、`.treehouse` 等宿主或工具自有目录保持在 `.azhou/` 外；用户选择的文档、图片和交付物也不因运行状态规则而搬迁。
- 旧状态根只能作为具名 compatibility source。迁移必须先生成稳定 dry-run plan，再以同一 `planId` 原子应用并验证；源目录保留。禁止 fallback read、dual-write、静默清理和扫描无关隐藏目录。
- 路径解析必须从显式项目或安装目标出发，拒绝绝对覆盖、遍历、symlink、文件祖先和越界。目录默认 `0700`，文件默认 `0600`；Skill 不得在未获授权时修改另一个项目的 ignore 文件。
- 共享路径与迁移逻辑的项目权威是 `scripts/azhou_runtime_state.py`。为保持单个 Skill 独立安装，确有使用者可携带 byte-identical runtime copy；仓库测试必须证明副本与权威一致。

### 2.2 调用类轴与 frontmatter 合同

调用类轴把 canonical skill 分为三类：`user-invoked orchestrator | model-invoked discipline | both`。语义沿用目录已验证的分工：user-invoked orchestrator 花用户的认知负载，目录的统一前门（`super-ask-azhou` 路由器）负责治愈“技能多到记不住”；model-invoked discipline 花常驻上下文负载，必须在普通工作中不点名即可被自主到达。组合律：orchestrator 可以指向 discipline；任何编排器不得链入另一个 orchestrator；discipline 不调用 orchestrator。该轴沿袭 [mattpocock/skills](https://github.com/mattpocock/skills) 以同一双轴组织整个目录的先例（不可变 pin `3cca18b368ae95cdbdebbff572ccafa662551015`，MIT）；frontmatter 键名是 azhou 自有决策，不复制上游 `disable-model-invocation` 等宿主专用键。

`SKILL.md` frontmatter 合同：`name`、`description` 与 `invocation` 必填，`invocation` 值限前述三个枚举。全部 24 个 canonical skill 在 frontmatter 声明（判定记录在 #156 与各包 frontmatter）。evaluation 的 skill_tree digest 仅排除 SKILL.md frontmatter discovery 元数据；response body 与其余运行时文件仍绑定。`scripts/check_repository.py` 对全部 canonical skill 强制校验声明存在与取值。

### 2.3 Fidelity 轴与命名规则

每个 canonical package 一律使用 `super-` 品牌前缀目录与 frontmatter `name`（`skills/super-<canonical>/`）。前缀标识阿舟 canonical 包，不再表示 fidelity。

fidelity 轴按与上游 skill 的血缘关系把 canonical skill 分为三类，判定标准是**能力是否被改造**，与包装层无关；分类只写入 provenance，不决定目录名：

| 分类 | 定义 | 命名结果 |
|---|---|---|
| `original` | 无上游 skill 血缘：Azhou 原创、仅借用模式零上游字节、或包装未修改的外部运行时 | 仍用 `super-` 品牌前缀 |
| `faithful` | 原版能力原样保留；本地新增仅限包装/交互层（身份锚点、收据、provenance、setup、边界、frontmatter 规范化） | 仍用 `super-` 品牌前缀 |
| `adapted` | 原版能力被换栈/换语言重表达、合并、重写，或被扩展增强（在原流程上新增模式、路由、行为超集） | 仍用 `super-` 品牌前缀 |

品牌锚点、收据、provenance 记录、setup 文档与授权 checkpoint 本身永远不构成 `adapted`；不改变原版承诺行为的输出形态约束属于包装层。

每个 skill 的分类记录在自己的 provenance 记录中（`references/provenance.md`，无上游血缘的 `original` 同样建档），与已锁定的上游证据并列；分类统一写作 `Classification: \`<值>\`` 单行，后接引证。新 skill 引入时分类是 provenance 合同的必备项；仓库 gate 由 `check_fidelity_axis` 机械强制每个包必须带 `super-` 品牌前缀且声明 fidelity 分类（缺前缀或未声明分类即失败），并由 `check_rename_residue` 拒绝改名旧名出现在兼容触发、迁移源、provenance 与历史记录之外的 surface（#176 M4 / #183）。

## 3. 阿舟交互层

品牌属于仓库，能力属于 skill。每个交互式 skill 使用自己的英文 canonical name，并通过克制的阿舟锚点形成同族体验。播报文法与业界记忆署名惯例同构（参照 Hindsight 的 `🧠 From Hindsight memory（<page>）— …`）：标签在前，来源与字段用全角括号括起，叙述用破折号引出；不携带粗体等 Markdown 装饰，纯文本与 Markdown 两种渲染读到同一结构。

1. 每个 canonical package 的 `SKILL.md` 必须在正文开头公开一次 `🦊 阿舟 · <Skill>` 身份和领域口号；这属于文档识别层，不要求各 skill 使用相同阶段 emoji。规则对全部 skill 统一，没有例外：普通回复禁止生命周期播报的模式 skill 同样在 `SKILL.md` 携带身份锚点，其阶段事件协议仍完整保留在 `references/brand-layer.md`。
2. 启动默认输出一次 `🦊 阿舟 · <Skill> 启动（mode=…, scope=…）`：全角括号包裹字段，字段为 `k=v` 形式、以 `, ` 分隔；同一协议必须在入口和品牌层逐字一致。启动行是运行时播报：字段值填充当下已知的具体值，无法命名时使用机器稳定字面量 `unresolved` 并在下一阶段事件回填；尖括号模板仅存在于契约示例，不得原样播出。
3. 阶段事件只有两种固定形状：结构化事件 `<emoji> <label>（k=v, k=v）` 携带字段，叙述事件 `<emoji> <label> — <content>` 携带自然语言。字段值内允许 `,` 但禁止 `, `、`（`、`）`；旧的 `｜` 分隔符已废弃，不得出现在新播报里。多阶段 skill 将顺序、固定前缀、字段和分隔符写入 `references/brand-layer.md`；单阶段 Foundation adapter 可在 `SKILL.md` 内联同一最小合同。脆弱流程提供标准库 validator 与正反回归，不让 agent 自由改写阶段名。
4. 记忆署名：记忆真正贡献了答案的段落才署名，格式固定为 `🧠 From <store> memory（<source>）— <content>`；`<store>` 按真实来源命名（如 `Hindsight`、`阿舟`、`wiki`），`<source>` 指名具体页面或条目。没有贡献的记忆不得署名，读不到的来源不得猜测；把记忆消费写进流程的 skill（如 super-repo-pedant）必须在自己的品牌层写明该署名格式。
5. 成功、失败、跳过和 hold 分开表达；成功锚点只能在全部声明检查完成后发送，并且是最后阶段事件。
6. checkpoint 只暂停缺少授权的动作，其他独立步骤继续。
7. 结束时默认输出稳定收据：schema、status、current truth、artifacts/changes、verification、holds、next action、learning signal。收据属于机器证据层，不适用播报文法。

### 聊天展示层（S1）

由 Skill 的入口声明哪些普通对话可以简化展示。推荐和只读查询可把阿舟署名合入结论，直接给依据与下一步。可粘贴的改写按入口合同交付正文。会话模式在启用时说明如何退出，退出时确认一次，生效期间按任务本身反馈。连续问答直接送出当轮的阶段反馈。已经在进度消息发出的事件，在最终回复里无需重发。

用户索要协议或收据时，以及入口明确可识别为无头、CI 或供程序读取时，使用该入口定义的协议。程序读取的输出使用纯协议。简化普通对话仍须说明影响使用的证据限制、授权暂停与已发生的写入，并为实际贡献结论的记忆署名。独立运行合同继续决定自身的阶段事件和收据。

协议字节是权威。在可判定的 Markdown 聊天宿主里，品牌播报要求包一层展示皮，使过程与来源在扫读时跳出来；皮只是显示层，不改协议语义。

- 包皮范围：启动、阶段事件、成功/失败/hold、提醒、记忆署名。不包分析正文、JSON 收据、命令输出、原始证据、hook 控制消息。
- 形状：`> <emoji> **<label>**<protocol-tail>`。`<protocol-tail>` 保持协议原文（全角括号字段组，或叙述事件的 ` — <content>`），字段名、分隔符与取值规则不变。
- 剥皮可逆：去掉行首 `>`（及其后至多一个空格）并删除成对 `**` 后，必须逐字还原协议核心行。剥不动或剥后不还原，按文法违规处理。
- 非 Markdown 宿主（headless、CI 日志、机器字段、收据正文、终端重定向）禁止装饰，只发协议核心。同一会话不得混用两种皮而不遵守宿主边界。
- 无 Unicode 的 host 仍可去掉 emoji；`>` 与 `**` 同样去掉，只留协议核心。

聊天态示例与剥皮结果：

```text
> 🦊 **阿舟 · Azhou Info 启动**（mode=info, scope=checkout）
> 🧭 **范围锁定**（authority=user invocation, projects=1）
> ✅ **验证通过**（checks=inventory,tests）
> 🟡 **阿舟提醒** — 需要跑 super-repo-pedant 收尾吗？
> 🧠 **From 阿舟 memory**（execution-protocol）— validator pins stage order
```

```text
🦊 阿舟 · Azhou Info 启动（mode=info, scope=checkout）
🧭 范围锁定（authority=user invocation, projects=1）
✅ 验证通过（checks=inventory,tests）
🟡 阿舟提醒 — 需要跑 super-repo-pedant 收尾吗？
🧠 From 阿舟 memory（execution-protocol）— validator pins stage order
```

Emoji 只存在于展示层。JSON key、schema enum、digest、路径、命令、测试名和原始证据保持稳定纯文本；不支持 Unicode 的 host 可移除 emoji，不能改机器字段和值。

`scripts/check_repository.py` 的品牌合同覆盖全部 canonical skill：`SKILL.md` 内的身份与口号、精确启动格式、成功/失败/hold、原始证据边界、Unicode 降级与记忆署名缺一不可；身份与口号必须命中 `SKILL.md` 本身，品牌层只承载阶段事件协议，并拒绝 `｜` 旧分隔符在新播报面复现。新增 skill 必须同时进入 discovery 与品牌合同，否则仓库 gate 失败。

## 4. 证据与评测

- 真实运行优先于自评。记录 runtime、harness/model、skill tree digest、输入或 case digest、工具权限、attempt、产物 digest、自动检查和具名人工检查。
- 比较不同模型、harness 或 skill revision 时冻结 prompt、runtime package、时限和工具权限；reference fixture 只证明 verifier 接线，不算模型效果。
- 原始对话、用户路径、身份、URL、token、私有素材和未脱敏产物留在 Git 外。仓库只提交合成 case、聚合统计、失败机制、脱敏 receipt、paired 决策和覆盖限制。
- 自动 gate 负责能机械证明的事实；语义、视觉、权限或产品判断由具名 reviewer 负责。收据不能把 `skipped`、`pending` 或缺失证据升级成 pass。
- 每个非 Foundation 的 canonical skill 都必须有一张 `assets/skills/<name>-effect.png` 场景图：新增、替换或删除包时图面同步变更，不允许有的 skill 有图、有的没有。唯一例外是 Foundation 四件套（`super-azhou-info`、`super-azhou-doctor`、`super-azhou-setup`、`super-azhou-verify`）：它们是同一 Foundation CLI 的薄 adapter，共用一张 `assets/github/foundation-cli-effect.png`，不各设场景图；这张共享图不是 skill 场景图，不受下面的 azhou-scenes 来源要求约束，其来源与审批记录在 [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md)。README（`README.md` 与 `README.zh-CN.md`）自 #548 精简重写起不再携带 per-skill showcase 章节，showcase 章节本身不是持续性义务；若未来任何 README 重新引入 showcase 章节，则章节、canonical skill 与场景图恢复三面 1:1 同步——每个章节恰好对应一个 skill 和一张 `assets/skills/<name>-effect.png`，且章节集合覆盖当时全部非 Foundation canonical skill，不允许只有部分 skill 有章节或图，README 重写、章节增删与图面变更在同一提交内对齐。场景图通常来自治理内的 azhou-scenes 生成流水线，逐张经具名人工视觉 P0 审视并 Git-external 留档；Rederive 的 2026-11-22 展示图是维护者指定发布的单项例外，来源及尚未完成的复核见 [来源记录](../skills/super-rederive/references/provenance.md)，不扩展到其他展示图。caption 只陈述已实际通过的 gate（例如人工 P0 通过但正式四色审计未跑时如实写明），不得预支未执行的机器门禁。生成候选、prompt、原始大图等中间产物是 raw agent 历史，留在 Git 外（由 ignore 规则挡住），仓库只落定型展示图与晋级记录。
- 每个 canonical skill 均须具备可执行的确定性接线验证套件（`wiring_only: true`），按包形态归入四类：文档契约（`doc-contract`，校验 `SKILL.md` / `references/` 边界或本地运行时边界与收据字段）、带脚本核心技能（`scripted-core`，校验内置工具、输出摘要或正反例门禁）、Foundation 共享 CLI（`foundation-shared`，四件套 `super-azhou-info`、`super-azhou-doctor`、`super-azhou-setup`、`super-azhou-verify` 平行共用 `benchmarks/foundation-cli/` 套件，联合绑定四包契约、`scripts/azhou_hub.py` 只读接口、验证器与 Foundation 回归测试）、以及外部适配器与行为包装（`advisory-wrapper`，校验锁定 CLI 基线、授权持有 boundary 与收据验证器）。非 Foundation 包与对应套件在 `benchmarks/<name>/` 保持 1:1 对应（历史特例目录除外），全部套件入口须同时登记进 `scripts/verify.py`、`.github/workflows/ci.yml` 的 `benchmarks` 作业与 `scripts/check_repository.py` 仓库策略门禁。此类套件的职责限于证明校验器与协议接线完好（`fixtures prove verifier wiring only`），绝不替代真实宿主执行收据或 §4.1 要求的配对盲评效果证据。

### 4.1 Evaluation integrity

- 修改候选前冻结任务集、评价器、答案、通过条件、权限、预算、能力底线及停止/回滚条件。开发样本产生候选，验证样本选择候选，最终留出按任务/会话来源分组隔离并去除重复或近似泄漏；无法建立独立留出时只能作探索性诊断。候选修改器不得编辑评价器、答案或通过条件。
- 从真实任务输入、工具调用/输出、错误、产物、验收和人工纠正取证，并保留成功回归对照；总结和收据不能反推原始事实。原始自然任务、重建历史任务、合成 fixture、无工具草案与真实执行分别标记，不互相替代。
- 冻结证据只读；评价器在新的独立副本与输出目录运行，绑定实际输入、命令、runtime、产物及精确 diff，核对原始与副本的保护内容运行前后摘要。污染使对应效果证据失效；保留失败和恢复记录，恢复相等不等于“从未被修改”。工作区隔离不是 OS 沙箱。
- 固定模型、harness、任务输入、权限及预算进行配对。需拆分上游与新增机制收益时，分别比较 A 当前版、B 仅同步上游、C 在 B 上加入一个机制；没有对应处理的对照组必须说明，不凭相同标签制造归因。以产物、可执行检查及必要的独立语义/视觉验收判定，gate、投票、模型自述均不能单独替代效果证据。
- 逐例报告质量、约束违例、人工修正、耗时及实际 token/费用，包含重试、失败和候选搜索/评审成本。人工修正估计不冒充实测工时，未知费用不填零；小样本、相关样本、未捕获模型上下文和环境漂移均限制结论。
- 范围修正或事后排除样本必须另记时间、授权依据、原统计范围、排除原因与新分母。保留原始样本、输出、评价及全部已发生成本；派生统计不能伪装成原预注册结果，不能因结果不利而排除样本或重跑择优。

## 5. 受控演化

历史数据没有修改 live skill 的权限。每次演化只处理一个可证伪机制：

```text
observed -> corroborated -> regression_ready -> isolated_candidate
         -> paired_reviewed -> human_approved -> promoted | rejected
```

- 先归因到 skill 内容、触发/路由、工具环境、权限、模型能力或任务本身，再确定修改对象；每个候选记录来源、适用条件、预期改变和可能退化，不把所有失败转成新增指令。普通失败至少在两个独立运行中重复；权限、删除、安全、隐私或损坏交付类严重失败可由一次证据形成候选。
- 修改前增加回归 case。baseline 与 candidate 使用同一输入和权限，candidate 保持隔离。
- promotion 需要确定性检查通过、无安全回归、至少 3 个独立 paired judges 的奇数多数、反转 A/B 顺序，以及人类对实际源码、精确 diff、基线和目标版本绑定的明确批准。应用前重核实际字节，应用后验证实际结果；前置 gate 不等于已应用。批准后改变内容或基线必须重新绑定和审批，不扩用旧批准。
- 每次重绑仓内收据的骑行（含 re-bind 落地）必须在同一提交刷新 Git-external raw approval 与 review 记录的绑定（raw 的摘要字段、summary 的 `reviewer.review_sha256`），并在落地前对同一 diff 做一次认证回放；回放失败不得落地。invariant 通路的 review 记录绑定复用的 `candidate_output_set_sha256`。
- 后台 observer、hook、历史采集器和健康趋势都不能静默修改 live skill。失败批次保留；成功只归档已验证批次。

工程完整性修复、自然任务收益和递归改进分别验收：拒绝错误补丁的运行证据可以支持门禁修复，不能据此宣称任务质量提升，也不能以无质量提升为理由放弃已证实的安全修复。行为优化没有可靠收益就不晋级，不新增另一层包装或平台。标明修改的是经验、skill 指令、执行流程、agent 实现还是下一次改进方法；递归改进声明需要后代系统参与后续自改的谱系/结果，以及与固定改进器在相同预算下的比较。经验复用或指令优化只按实际证据命名。

### 5.1 中断与配额恢复

跨工单长批次由 orchestrator 与后台 subagent 协作执行，配额、网络或 harness 故障可能在任务中途打死 subagent；恢复必须是机械动作，不能依赖被打死 agent 的对话记忆。用户要求的全程自主以可续跑为前提：

- subagent 任务拆分为可重入步骤。每个步骤有具名完成状态与幂等落点，重复执行已完成步骤不产生第二份权威或脏状态；中断只停在步骤边界，半途输出不得冒充完成结论。
- 中间产物在生成时即落盘到任务状态声明的稳定路径，每个产物标注产生它的步骤与校验信息；只存在于 worktree 的产物随租约生灭，需要跨租约存续的状态写到租约之外。接手者先读回已落盘产物再选续跑点，不凭记忆重放。
- task json 同时记录当前写入负责人和阶段；新会话先确认旧执行者、进程与锁的状态，不能仅因没有 shell 进程就认定所有写入者已退出。交接完成前不在同一 worktree 启动第二个写入者。验证冻结与异常处置遵守 [工作区合同](worktree-policy.md#single-writer-and-verification-freeze)。
- task json 是恢复入口的事实来源：`failed` 或中断工单按原 ticket id 续跑，接手者先在目标分支核实已落地事实（提交、PR、`python scripts/verify.py`），已落地部分不重做、不平行另起，只补齐缺失步骤；恢复不新开工单冒充续跑。

## 6. 收尾与完成定义

Skill 变更完成前必须：

1. 读回修改后的入口、references、setup、provenance、项目文档和 agent 规则，消除第二权威。
2. 运行相关脚本测试、benchmark integrity、链接/JSON 解析、skill validator 和 `git diff --check`。用户可见的功能、文案或交互有变化时，完成[上线前体验复核](principles.md#上线前体验复核)。
3. 对新增或变化行为记录 current truth、验证命令、限制和一个具体 next action。
4. 明确任务结束时运行 `super-repo-pedant`（旧名 `repo-pedant` 仍是兼容触发），同步 docs、项目规则和已证明绑定当前项目的 memory；推测结束只提醒，不写入。
5. `super-repo-pedant` closeout 为每个受影响项目记录 memory inventory：绑定路径、已检查但未发现的具体 surface，或带原因的 hold；`unresolved` 不能完成。

未通过的外部或既存限制可以成为具名 hold；本次修改制造的失败不能包装成完成。
