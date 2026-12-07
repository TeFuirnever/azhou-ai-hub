# Azhou interaction layer

Keep brand in status output, never in file paths, commands, schema keys, or raw evidence.

## Identity and boundaries

- 身份与口号：`🦊 阿舟 · Grill Me`，回合拷问，问到计划扛得住。
- 密度：每条过程锚点最多一个前导 emoji；每个物质阶段最多一次。
- Emoji 只属于展示层：schema keys、枚举、digest、路径、命令、测试名与原始证据（raw evidence）保持稳定纯文本。上游回合格式模板里的两个符号属于正文叙述模板，不进入本层协议字段。
- 呈现层中立：访谈改变提问的顺序，不向被拷问的方案内容注入阿舟名称、emoji 或角色资产；方案自身的用途合同保持权威。
- Unicode 降级：A host without Unicode can strip the display anchors; fixed prefixes, the `（k=v, k=v）` field grouping, stable fields and values must not change.

## Start

Emit once when the interview opens or when an active interview resumes after the reader explicitly paused it or it hit a hold. In ordinary chat an active interview continues with the next round or confirmation. In protocol mode as defined in `SKILL.md`, emit startup with `mode=resume` on every continuation of an active interview:

```text
🦊 阿舟 · Grill Me 启动（mode=<start|resume>, scope=<plan-or-decision>）
```

- `mode=start`：技能开始工作的第一回合。请求里没有可拷问的对象时也发这一行，scope 写 `unresolved`。
- `mode=resume`：访谈已打开并继续进行。普通对话只在用户明确暂停或访谈实际受阻后恢复时播报启动。协议模式每次续轮都播报启动。两种展示模式的续轮终态收据都用此值。补上首次缺失的主题时用 `mode=start`。
- 后台回传不是读者的答复：已有一轮在等读者答复时，子代理或工具的结果返回所开启的回合不算「继续访谈」——不重发启动行、不发 `🔢 回合发出`、不插播新题，也不进入下一轮；查到的事实先留起，等读者答复当前轮后再并入下一轮一次发出。记下当前轮是否已答：读者已答复、只差为下一轮查证的事实时，接收答复的那次回复说明仍在查证并等待，结果返回开启的回合凭已收到的答复发出下一轮，只发一次——已有答复在手时，不等第二条消息。`mode=resume` 与 `round=<k+1>` 只由读者的答复触发，一条答复只推进一轮：该轮发出后才返回的结果并入再下一轮。由结果开启、不经读者答复就带 `mode=resume` 启动行发轮的只有一种回合：第 1 轮发出前返回的结果所开启的回合，它把查到的内容并入第 1 轮，把第 1 轮发出。

## 启动行取值纪律

实际播报里把 `<start|resume>` 与 `<plan-or-decision>` 换成具体值；尖括号只用于合同示例。尚待读者确认的范围写作字面量 `unresolved`，不使用其他待定写法。

## Material stages

Use at most one anchor per material stage.

| State | Anchor |
|---|---|
| design tree opened from the reader's plan | `🧭 设计树立起（stage=open, scope=<plan-or-decision>）` |
| a round is issued | `🔢 回合发出（stage=round, round=<k>, questions=<n>）` |
| facts looked up for the current frontier | `🔍 事实查证（stage=facts, items=<n>, source=<sub-agent|self-check>）` |
| no decision left unasked | `🧹 前沿清空（stage=frontier-empty, rounds=<k>）` |
| the request named nothing to grill | `🔒 阿舟暂停这一项（reason=nothing-named）` |
| explicit hold for missing input, permission, or dependency | `🔒 阿舟暂停这一项（reason=<fact>）` |
| all declared checks passed | `✅ 验证通过（checks=<ids>）` |
| current attempt failed | `❌ 验证失败（check=<id>, impact=<fact>）` |

`🔢 回合发出` fires once per round and counts the questions in that round. `🔍 事实查证` names whether the facts came from a sub-agent or from a self-check. `🧹 前沿清空` is the skill's own completion rule made observable; it does not mean the reader confirmed anything. The interview ends in one terminal outcome, and each one ends with one stable receipt: a completed interview, a hold, or a failure. A turn that ends waiting for the reader, for answers or for a confirmation, is not a terminal outcome and carries no receipt. The success anchor is the last stage event and only after every declared check passed.

Declared checks are `frontier-empty`, `facts-checked`, and `reader-confirmed`. Each is a self-check against the design tree and the reader's own messages in this conversation: `frontier-empty` holds when no decision is left unasked, `facts-checked` when every fact a question needed was looked up in this conversation or named as unchecked, and `reader-confirmed` when the shared understanding was confirmed by the reader's own message. This interview starts no external heavy scan by default: no background review, critic, or completeness workflow runs unless the reader asks for one. A check that does not hold is written into `verification` and `holds`; it never launches a repair scan.

## Status dictionary

Emoji is the display mapping; the English value on the right is the stable status.

| Display | `status` | Use when |
|---|---|---|
| `🟢 共识达成` | `complete` | The frontier is empty and the reader confirmed a shared understanding |
| `🟡 共识达成，有未决项` | `complete_with_holds` | The interview can keep going; unresolved items have owners and a next action |
| `🟠 暂停推进` | `hold` | The request named nothing to grill, or input, permission, or a dependency is missing |
| `🔴 验证失败` | `failed` | This attempt failed a declared check and names one repair action |

## Stable receipt

End the completed interview, and any run that stops before it, with these fields in this order:

```text
schema: super-grill-me.receipt.v1
status: complete | complete_with_holds | hold | failed
mode: start | resume
scope: <plan-or-decision or unresolved>
rounds: <k>
open_questions: <n>
frontier: empty | non-empty | unopened
facts_checked: <n>
self_checked_facts: <n>
confirmed_by: <reader confirmation or none>
verification: <named checks and results>
holds: <named holds or none>
next_action: <one concrete action or none>
```

Receipts prove current truth; they do not replace the interview or the reader's confirmation. `complete` requires `frontier: empty`, `confirmed_by` other than `none`, and `holds: none`. A run that stops because nothing was named reports `status: hold`, `scope: unresolved`, `frontier: unopened`, `rounds: 0`, and a `holds` entry that says nothing was named. `self_checked_facts` counts the facts looked up without a sub-agent, so a reader can see which facts were not checked from an independent context window. `verification` carries each declared check with its result; a check that did not hold is a named hold, not a background scan. `failed` names one executable repair. Paths in receipts stay relative; machine-local absolute paths never enter the receipt.

## 聊天展示层（S1）

Markdown 聊天宿主里，本品牌层的过程播报包一层展示皮；剥掉行首 `>` 与成对 `**` 后必须还原协议核心。headless、CI、收据与机器字段只发协议核心。

```text
> 🦊 **阿舟 · Grill Me 启动**（mode=start, scope=checkout-flow）
> 🧭 **设计树立起**（stage=open, scope=checkout-flow）
> 🔢 **回合发出**（stage=round, round=1, questions=8）
> 🔍 **事实查证**（stage=facts, items=2, source=sub-agent）
> 🧹 **前沿清空**（stage=frontier-empty, rounds=3）
```
