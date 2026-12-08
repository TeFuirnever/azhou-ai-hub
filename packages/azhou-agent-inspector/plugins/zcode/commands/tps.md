---
description: 默认查看 Token 速率,也可查看业务 TPS、延迟分位数、错误率与系统资源
---

使用 azhou-agent-inspector 插件获取速率指标并以中文清晰展示。Token 速率来自 ZCode usage 数据库,是真实数据;业务 TPS 未配置 `metrics_url` 时只是演示数据。token 速率脚本 `../scripts/token-rate.mjs` 与采集脚本 `../scripts/collect.mjs` 都在插件目录(本插件的安装位置)的 `scripts/` 下;这两个相对路径以本命令文件所在目录为基准。带 `!` 的代码块是 shell 步骤,宿主会把其中的 `${ZCODE_PLUGIN_ROOT}` 换成插件目录;如果它没有被替换,用 `~/.zcode/cli/plugins/installed_plugins.json` 里 `azhou-agent-inspector` 那一项的 `installPath` 代替;登记表里没有这一项时,如实告知用户「未找到插件安装位置」,不要猜目录。

执行步骤：

1. 无参数时默认查看 **Token 速率**(真实数据),运行 token 速率脚本的 `--json`,只运行这一次;模型、速率与累计都取自这一份输出:

   ```!
   node "${ZCODE_PLUGIN_ROOT}/scripts/token-rate.mjs" --json
   ```

   `latest` 是最近几次(默认 5 次)已完成的模型请求里最新的一次**能测速**的请求,不一定是最新完成的那一次:最新一次的生成耗时不足 0.2 秒、超过 1 小时、缺少时间记录或没有输出 token 时测不出速率,`latest` 仍是更早的那次;这几次都测不出速率时,`latest` 才是最新一次,它的 `tokPerSec` 为 `null`。字段:`model` 是模型名,`tokPerSec` 是速率(tok/s),`ttftMs` 是首字耗时,`outputTokens` 与 `reasoningTokens` 是输出与思考 token 数,`genMs` 是生成耗时,`completedAt` 是这次请求的完成时间(毫秒时间戳,按本地时间展示)。`history` 是这几次请求按完成时间先后的排列,最后一条是最新完成的请求;它的 `completedAt` 比 `latest` 的新,说明速率来自更早的一次。`session` 是所在会话的统计:`avg` 与 `max` 是这几次里能测速的 `samples` 次的平均与峰值速率,`totalOutput` 加 `totalReasoning` 是累计输出 token;`latest` 为 `null` 时没有已完成的模型请求。需要其他视角时给上面的命令加参数:`--turn --current` 只返回有可信提交时间的当前一问；缺少时间或本轮尚无记录时不回退到上一轮。明确要看最近完成的一轮时用 `--turn`（不加 `--current`）；`--sessions` 是**所有会话**总览(每会话一行:速率/累计/生成中/活跃/空闲),适合用户问"各个会话都多快 / 哪些在跑"。
2. 仅当用户明确要看 **业务 TPS**(QPS、接口延迟、错误率、CPU、内存),或说明已配置 `metrics_url` 时,才调用 MCP 工具 `tps_snapshot`(即时快照)。
3. 只给数字参数(如 `/tps 10`)或要求采样观察业务 TPS 时,改用 `tps_watch` 并把 seconds 设为该数字(2-30 之间),展示采样统计(平均/峰值)。采样观察的是业务 TPS 而不是 Token 速率,回答的第一句先说明这一点。
4. 要在浏览器查看会话仪表盘，运行 `node (插件目录)/dashboard/server.mjs`，再打开 `http://127.0.0.1:7423`。页面每秒刷新最新活动会话的统计。
5. 查业务 TPS 而 MCP 工具不可用时,退回运行采集脚本,加 `--watch N` 可采样观察:

   ```!
   node "${ZCODE_PLUGIN_ROOT}/scripts/collect.mjs"
   ```

展示要求:

- Token 速率:注明模型名和这次请求的完成时间,两者都取自 `latest`;速率来自比最新一次更早的请求时照实说明,不要说成最新一笔。模型名只在 `--json` 输出的 `latest.model` 里(`--sessions --json` 是每个会话的 `model`);没有已完成的模型请求时如实说明,不要拿业务 TPS 或演示数据顶替。
- 业务 TPS:用列表或表格呈现:TPS、延迟 p50/p95/p99、错误率、CPU、内存。只有数据模式是 demo(演示数据)时才说明模式:先说这些数字不是真实业务指标,再提示可在 设置 → 插件管理 → azhou-agent-inspector 中配置 metrics_url 接入真实数据源。

用户附加要求:$ARGUMENTS
