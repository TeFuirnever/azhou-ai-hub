# Azhou Agent Workbench · 阿舟 Agent 工作台

Azhou AI Hub 的 Agent 状态透视模块。当前版本提供 Performance，展示各宿主的原生会话性能。两个宿主的插件 ID 均为 `azhou-agent-inspector`，运行时由各自的插件管理器负责。市场目录使用本包的绝对路径。

| 宿主 | 安装 | 使用 |
|---|---|---|
| Codex Desktop | `codex plugin marketplace add /absolute/path/to/azhou-ai-hub/packages/azhou-agent-inspector`，再运行 `codex plugin add azhou-agent-inspector@azhou-agent-tools` | 在会话中调用阿舟 Agent 工作台读取统计。若回复中出现可展开的面板卡片，可从卡片打开侧栏。需要 Python 3 和本地 rollout 记录。 |
| ZCode Desktop 3.18.2+ | 在 ZCode 运行 `/plugin marketplace add /absolute/path/to/azhou-ai-hub/packages/azhou-agent-inspector`，再运行 `/plugin install azhou-agent-inspector@azhou-agent-tools` | 输入框底部显示生成速率，点击打开会话仪表盘。辅助命令包括 `/tps`。需要 Node.js。 |

Antigravity 的实验性插件入口位于 `plugins/antigravity/`。默认关闭的 `azhou-workbench-timing` Hook 可记录从首次模型调用到本轮空闲结束的耗时（含工具），不读取会话正文；会话或工作区不匹配、事件重叠和计时异常时不报告耗时。它不提供 token、吞吐、费用或上下文占用。状态保存在 `~/.cache/azhou-agent-workbench/antigravity/`，会话与工作区标识使用哈希；可通过 `AZHOU_WORKBENCH_HOME` 指定已有、由当前用户拥有且不允许组或其他用户写入的状态根。状态会保留到用户删除；该计时路径依赖 POSIX 文件描述符与锁，其他平台暂不提供耗时。手动打开面板或身份不完整时显示未绑定。在测试项目中，CLI 和 Desktop 的 MCP 调用返回了运行中状态；Desktop 面板在回合结束后刷新显示耗时，切换到新会话时不会沿用旧数据。刷新凭据只保存在服务内存中，十分钟后失效；失效后需要在当前对话中重新调用工作台。正式安装和其他 Desktop 状态尚未验证；安装由 Antigravity 原生插件管理器负责。

从本包目录可先核对插件，再由原生管理器安装：

```sh
agy plugin validate --strict plugins/antigravity
agy plugin install plugins/antigravity
```

安装后 Hook 仍默认关闭。若要记录耗时，可在安装前将插件复制到独立目录，把副本 `hooks.json` 中 `azhou-workbench-timing` 的 `enabled` 设为 `true`，然后用上面的命令校验并安装该副本。安装后在当前对话中调用工作台，再从工具结果打开面板；结束后点「刷新」查看耗时。若宿主拒绝 MCP 工具访问，使用宿主的权限流程处理。

Codex 侧栏与 ZCode 的仪表盘使用相同的阿舟头像、工作室壁纸和深浅两套配色。两边都把整轮耗时和速率放在主指标区。ZCode 在输入框底部提供速率入口，并展示会话统计和生成速率曲线。切到要查看的会话，再点该会话输入框的速率。仪表盘在会话标题下显示完整工作目录，窄栏里会换行。

在两个面板中都可以展开「性能详情」。在 Codex 也可以悬停该按钮，在 ZCode 也可以悬停输入框底部的速率。Context 占用取自宿主最近一次有测量值的请求及其窗口上限。ZCode 4.0.0 的原生侧栏通过扩展接口读取，使用与输入框圆环相同的请求用量。草稿预估和缺少请求测量值的会话不显示 Context 占用。两个宿主都暂不显示本轮 Memory 注入条数。ZCode 输入框在模型请求结束后移除等待提示。用量晚于完成事件写入时，工作台会短暂重查本轮统计。ZCode 的缓存命中按本轮有效输入计算。刷新失败时保留最近一次读到的数据，并标明它来自上次读取。

在独立悬浮窗中，暂停自动刷新之后仍可点「立即刷新一次」。再次点暂停按钮会恢复自动刷新。卡片模式可展开或收起速率曲线。

Codex 的整轮吞吐包含工具等待。ZCode 的生成速率按生成区段计算。缺少本轮数据时，相关主指标显示 `—`。已安装旧版独立 ZCode TPS 插件的用户可先在插件管理器停用它，避免重复状态项。

From this package directory:

~~~sh
node --test test/*.test.mjs
python3 -B -m unittest discover -s test -p '*_test.py'
node test/browser-smoke.mjs
node plugins/zcode/dashboard/overlay/smoke-test.mjs
python3 scripts/check-desktop-panel.py --codex /absolute/path/to/codex
~~~

The smoke tests use disposable fixtures and need access to a loopback port. The browser smoke requires Chrome. Set `CHROME_BIN` when its executable is outside PATH. It exercises browser rendering with simulated host bridges.

[Upstream and artwork notices](NOTICE.md)
