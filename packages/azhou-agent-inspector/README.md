# Super Workbench · 阿舟工作台

Super Workbench is the display name. Package, marketplace, Skill and MCP IDs are unchanged.

**Upgrading from Hub v4.0.0?** ZCode’s old `/dashboard` command has been removed, with no alias. Click the generation rate below the composer to open Super Workbench. Session history and system resources are in the same panel.

**从 Hub v4.0.0 升级？** ZCode 的旧 `/dashboard` 命令已移除，不保留别名。点击输入框下方的生成速度打开 Super Workbench，在同一看板查看会话历史和本机资源。

Azhou AI Hub 的会话性能面板。Codex 和 ZCode 的插件 ID 是 `azhou-agent-inspector`，Antigravity 实验版的 ID 是 `azhou-agent-workbench`。各宿主用自己的插件管理器安装。市场目录使用本包的绝对路径。

| 宿主 | 安装 | 使用 |
|---|---|---|
| Codex Desktop | `codex plugin marketplace add /absolute/path/to/azhou-ai-hub/packages/azhou-agent-inspector`，再运行 `codex plugin add azhou-agent-inspector@azhou-agent-tools` | 在会话中调用 `azhou-workbench` skill 或直接请求 Super Workbench 读取统计。若回复中出现可展开的面板卡片，可从卡片打开侧栏。需要 Python 3 和本地 rollout 记录。 |
| ZCode Desktop 3.18.2+ | 在 ZCode 运行 `/plugin marketplace add /absolute/path/to/azhou-ai-hub/packages/azhou-agent-inspector`，再运行 `/plugin install azhou-agent-inspector@azhou-agent-tools` | 点击输入框底部的生成速度打开 Super Workbench，在同一看板展开「会话历史」或「本机资源」。需要 Node.js。 |

Antigravity 的实验性插件入口位于 `plugins/antigravity/`。计时 Hook 从首次模型调用计到本轮空闲结束，涵盖工具等待。计时 Hook 默认开启。启用独立的 Token 用量 Hook 后，工作台才会在每次模型调用结束时临时读取当前会话记录，提取输入、缓存和输出 Token 数。工作台只保存状态和指标。缓存命中率按整轮计算：缓存读取 ÷（未缓存输入 + 缓存读取）。只有整轮 Token 记录齐全且分母大于零才显示。输出数可能包含思考。「模型调用均速」使用模型调用耗时计算，包含思考和等待。记录不可读、不完整、超过 8 MiB 或会话无法确定时，Token 和速率留空。会话或工作区不匹配、事件重叠或计时异常时，耗时也留空。费用和 Context 占用暂时不可用。

状态保存在 `~/.cache/azhou-agent-workbench/antigravity/`，会话与工作区标识使用哈希。正在计时的状态还记录工作台专用的本地开机标记，用来区分重启和轮次重叠。可通过 `AZHOU_WORKBENCH_HOME` 指定已有、由当前用户拥有且禁止组或其他用户写入的状态根。状态会保留到用户删除。指标采集依赖 POSIX 文件描述符与锁。身份不完整时面板显示未绑定。刷新凭据保存在服务内存中，十分钟后失效，届时请在当前对话重新调用工作台。

从本包目录可先核对插件，再由原生管理器安装：

```sh
agy plugin validate --json plugins/antigravity
agy plugin install plugins/antigravity
```

Antigravity 按「服务器 + 工具」识别已保存的侧栏。工作台沿用 v3.0.0 的 `azhou-agent-workbench_workbench/session_performance`，避免升级后旧面板找不到服务器。原生校验会提示：这个服务器下超过 28 个字符的工具名不会加载。工作台最长工具名为 19 个字符，仓库会检查实际列出的每个工具名。若有其他警告或错误，先排查再安装。

从曾使用 `wb` 服务名的预览版升级时，请从当前侧栏菜单重新打开工作台；旧预览面板的绑定和授权不会自动迁移。若宿主要求授权，请只确认所需的工作台调用，不要放宽全局权限。

Antigravity identifies saved panels by server and tool. Workbench keeps the v3.0.0 route, `azhou-agent-workbench_workbench/session_performance`. The validator may warn about tool names longer than 28 characters on this server; the longest shipped name is 19, and the repository tests the actual tool list. Investigate any other warning or error before installing. If you tried a preview that used `wb`, reopen Workbench from the sidebar menu; old preview bindings and permissions are not migrated.

在 Antigravity 的 Customizations → Installed → Super Workbench → Hooks 中，可关闭计时组 `azhou-workbench-timing`。如需统计 Token，请保持计时组开启，并启用默认关闭的 `azhou-workbench-token-usage`。在 Antigravity 的侧栏插件菜单手动打开时，工作台可能没有当前对话的绑定。若宿主向手动打开的侧栏提供 MCP Apps `message` 能力，未绑定面板会显示「绑定当前会话」按钮；否则请在当前对话输入 `/azhou-workbench` 或请求「打开 Super Workbench」（也可以直接用 `/azhou-workbench` 作为输入框快捷入口）。工具结果会更新侧栏并启用「刷新」。回合结束后点「刷新」查看本轮指标。宿主要求确认 MCP 访问时，请按提示处理。更新后如果仍出现旧面板，可在 Customizations → Installed → Super Workbench → MCP 的 workbench 菜单中使用 Restart。2026-12-02 在现有 macOS 用户配置中实测了早期 0.12.14 修订版的调用、刷新及会话切换。 [Antigravity 侧栏入口文档](https://antigravity.google/docs/mcp-apps#entrypoints) · [版本验收记录](../../docs/support-matrix.md#azhou-agent-workbench)

3.0.0 的 Codex、ZCode 和实验性 Antigravity 会话面板使用同一份模板和计算公式。主指标区显示整轮耗时和输出吞吐，吞吐按整轮耗时计算，包含工具等待。Codex 采用宿主记录的轮次耗时，ZCode 需要已核对的提交到 Stop 计时，Antigravity 的计时范围见上文。展开「性能详情」可查看宿主提供的首字延迟、速率、Token、缓存或 Context。缺少测量值时，主指标显示 `—`，对应详情项省略。

Context 占用需要宿主提供请求的实测用量和窗口上限。ZCode 4.0.0 的侧栏从扩展接口读取，与输入框圆环采用相同的实测用量。只有草稿预估时省略该项。ZCode 的缓存命中率以本轮输入 Token 为分母。只有逐请求记录明确上报零命中时才显示 0%，不把缺失值当作零。ZCode 输入框在模型请求结束后移除等待提示，并短暂重查延迟写入的用量。刷新失败时面板保留最近一次读到的数据，由刷新反馈说明。

新一轮进行中或中断时，面板可显示同一会话的上一已完成轮读数，并标明来源。ZCode 会话面板的整轮用量来自宿主已完成的轮次汇总。生成区段与汇总核对后，面板才显示「生成区段均速」。

在独立悬浮窗中，暂停自动刷新之后仍可点「立即刷新一次」。再次点暂停按钮会恢复自动刷新。卡片模式可展开或收起速率曲线。

在 ZCode，点击输入框底部的生成速度打开 Super Workbench。有宿主实测数据时，整轮指标区直接显示缓存命中率。需要更多信息时，在同一看板展开「会话历史」或「本机资源」，无需另开页签。

In ZCode, select the generation rate below the composer to open Super Workbench. The summary shows cache hit rate when measured. Expand **Session history** or **System resources** in the same panel when needed.

### Workbench language

The web panels follow the native host locale (when supplied) before browser language; the Pi terminal follows its process locale on session start. Simplified Chinese and English are shipped: Chinese locale variants use Simplified Chinese; other recognized languages use English. Language changes in an open web panel retain existing metrics. The name Super Workbench, native command IDs, resource URIs and technical units stay stable. The host owns its outer launcher chrome; localized MCP titles are provided where supported, but hosts may cache or ignore that metadata.

网页面板优先使用宿主语言，其次使用浏览器语言；Pi 在会话启动时使用终端进程语言。中文地区使用简体中文，其他语言使用英文；切换语言不清空读数。宿主外层入口由宿主负责显示，不能保证宿主采纳动态标题。

### Pi terminal Workbench

Use the latest stable Pi in the target project. The native Pi package adds an inline summary below the editor after a completed turn. It does not add a web panel, MCP server, commands, or global package registration. Review and grant project trust in Pi before running the native package commands below. Without trust, native commands reject project changes and may not list project packages.

```sh
python3 /absolute/path/to/azhou-ai-hub/scripts/azhou_hub.py integrations azhou-agent-inspector plan --harness pi
package=/absolute/path/to/azhou-ai-hub/packages/azhou-agent-inspector/plugins/pi
pi list
pi install "$package" --local
pi list
```

Run these commands from the project, not your home directory. In `pi list`, verify exactly one Workbench registration, with the reviewed absolute path under **Project packages**. A registration does not establish that the project is trusted or that a provider reported usage. Do not also load the previous preview via `-e` or keep a second Workbench copy in Pi settings or extension folders. If you find an unmanaged copy, inspect it separately before changing anything.

For an upgrade between checkouts, keep the previous package directory until the new version passes a fresh-session check. Identify its exact project-scoped source with `pi list`, remove that source with `pi remove "$previous_package" --local`, then install and verify the new source. If the new install or check fails, remove the new project entry if present and re-register the previous source. Never remove a user-scoped or unrelated entry. To uninstall, use `pi remove "$package" --local` and verify the exact entry is absent with `pi list`. Pi only unregisters this local source; it does not delete the Hub checkout.

Pi always shows elapsed time for a completed turn. Output throughput is whole-turn throughput, not generation-only speed. Cache hit rate applies to the latest request and appears only when Pi corroborates the OpenAI-compatible stream usage. Missing data stays hidden, reported zero shows `0%`, and a small positive value can show `<0.1%`. The widget does not persist history or replace Pi’s footer. Narrow terminals drop optional metric groups rather than cutting labels.

Pi 原生包按项目安装，需在宿主确认项目可信。读数出现在输入框下方，不新开页面，不修改全局配置。发现旧预览或重复注册时先核对来源；升级回退和卸载只处理已经确认的项目级注册。

From this package directory:

~~~sh
python3 scripts/build-shared.py --check
node --test test/*.test.mjs
python3 -B test/pi_native_smoke.py --pi /absolute/path/to/pi
python3 -B -m unittest discover -s test -p '*_test.py'
node test/browser-smoke.mjs
node test/antigravity-browser-smoke.mjs
node plugins/zcode/dashboard/overlay/smoke-test.mjs
python3 scripts/check-desktop-panel.py --codex /absolute/path/to/codex
~~~

After editing `shared/` or a native panel bridge, run `python3 scripts/build-shared.py` to regenerate the files in each independent plugin directory. The Pi native smoke test uses a temporary profile and loopback model fixture without contacting a model provider. The browser smoke tests use simulated host bridges and a loopback port. Set `CHROME_BIN` to your installed Chrome executable when it is outside PATH.

[Upstream and artwork notices](NOTICE.md)
