---
description: 查看 Token 速率(真实数据),或业务 TPS、延迟分位数、错误率与系统资源快照
---

使用 azhou-agent-inspector 插件获取速率指标并以中文清晰展示。Token 速率来自 ZCode usage 数据库,是真实数据;业务 TPS 未配置 `metrics_url` 时只是演示数据。

执行步骤：

1. 无参数时默认查看 **Token 速率**(真实数据),运行 token 速率脚本(本命令文件所在目录的 `../scripts/token-rate.mjs`):
   - `node ../scripts/token-rate.mjs` — 最近一次请求 + 会话累计;
   - `node ../scripts/token-rate.mjs --turn --current` — 最新一问(本问)的即时统计;
   - `node ../scripts/token-rate.mjs --sessions` — **所有会话**总览(每会话一行:速率/累计/生成中/活跃/空闲),适合用户问"各个会话都多快 / 哪些在跑"。
2. 仅当用户明确要看 **业务 TPS**(QPS、接口延迟、错误率、CPU、内存),或说明已配置 `metrics_url` 时,才调用 MCP 工具 `tps_snapshot`(即时快照)。
3. 只给数字参数(如 `/tps 10`)或要求采样观察业务 TPS 时,改用 `tps_watch` 并把 seconds 设为该数字(2-30 之间),展示采样统计(平均/峰值)。
4. 要在浏览器查看会话仪表盘，运行 `node (插件目录)/dashboard/server.mjs`，再打开 `http://127.0.0.1:7423`。页面每秒刷新最新活动会话的统计。
5. 查业务 TPS 而 MCP 工具不可用时,退回运行采集脚本(本命令文件所在目录的 `../scripts/collect.mjs`),加 `--watch N` 可采样观察。

展示要求:

- Token 速率:注明模型名;没有已完成的模型请求时如实说明,不要拿业务 TPS 或演示数据顶替。
- 业务 TPS:用列表或表格呈现:TPS、延迟 p50/p95/p99、错误率、CPU、内存。
- 注明数据模式:remote(真实接口)或 demo(演示数据)。若结果不是 remote,主动说明这些数字是演示数据而非真实业务指标,并提示可在 设置 → 插件管理 → azhou-agent-inspector 中配置 metrics_url 接入真实数据源。

用户附加要求:$ARGUMENTS
