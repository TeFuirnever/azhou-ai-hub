---
description: 查看 Token 速率(真实数据),或业务 TPS、延迟分位数、错误率与系统资源快照
---

使用 azhou-agent-inspector 插件获取速率指标并以中文清晰展示。Token 速率来自 ZCode usage 数据库,是真实数据;业务 TPS 未配置 `metrics_url` 时只是演示数据。token 速率脚本 `../scripts/token-rate.mjs` 与采集脚本 `../scripts/collect.mjs` 都在插件目录(本插件的安装位置)的 `scripts/` 下;这两个相对路径以本命令文件所在目录为基准。带 `!` 的代码块是 shell 步骤,宿主会把其中的 `${ZCODE_PLUGIN_ROOT}` 换成插件目录;如果它没有被替换,先在 `~/.zcode/cli/plugins/cache/` 下找到 `azhou-agent-inspector` 当前版本的目录。

执行步骤：

1. 无参数时默认查看 **Token 速率**(真实数据),运行 token 速率脚本;第一行输出可直接展示,`--json` 的输出用来取模型名:

   ```!
   node "${ZCODE_PLUGIN_ROOT}/scripts/token-rate.mjs"
   node "${ZCODE_PLUGIN_ROOT}/scripts/token-rate.mjs" --json
   ```

   需要其他视角时给上面的命令加参数:`--turn --current` 是最新一问(本问)的即时统计;`--sessions` 是**所有会话**总览(每会话一行:速率/累计/生成中/活跃/空闲),适合用户问"各个会话都多快 / 哪些在跑"。
2. 仅当用户明确要看 **业务 TPS**(QPS、接口延迟、错误率、CPU、内存),或说明已配置 `metrics_url` 时,才调用 MCP 工具 `tps_snapshot`(即时快照)。
3. 只给数字参数(如 `/tps 10`)或要求采样观察业务 TPS 时,改用 `tps_watch` 并把 seconds 设为该数字(2-30 之间),展示采样统计(平均/峰值)。数字参数观察的是业务 TPS 而不是 Token 速率。
4. 要在浏览器查看会话仪表盘，运行 `node (插件目录)/dashboard/server.mjs`，再打开 `http://127.0.0.1:7423`。页面每秒刷新最新活动会话的统计。
5. 查业务 TPS 而 MCP 工具不可用时,退回运行采集脚本,加 `--watch N` 可采样观察:

   ```!
   node "${ZCODE_PLUGIN_ROOT}/scripts/collect.mjs"
   ```

展示要求:

- Token 速率:注明模型名,它只在 `--json` 输出的 `latest.model` 里(`--sessions --json` 是每个会话的 `model`);没有已完成的模型请求时如实说明,不要拿业务 TPS 或演示数据顶替。
- 业务 TPS:用列表或表格呈现:TPS、延迟 p50/p95/p99、错误率、CPU、内存。
- 注明数据模式:remote(真实接口)或 demo(演示数据)。若结果不是 remote,主动说明这些数字是演示数据而非真实业务指标,并提示可在 设置 → 插件管理 → azhou-agent-inspector 中配置 metrics_url 接入真实数据源。

用户附加要求:$ARGUMENTS
