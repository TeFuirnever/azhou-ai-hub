# Pi Workbench developer preview

The preview is an explicitly loaded Pi extension, not a distributed plugin or supported installation target. It does not change defaults or use MCP.

Run Pi 1.10.0 with the extension path:

```sh
pi -e /absolute/path/to/azhou-ai-hub/packages/azhou-agent-inspector/examples/pi-workbench.ts
```

After a completed turn, check the inline summary below the editor. It shows elapsed time for the latest completed Pi turn in the active session. It shows output tokens and whole-turn throughput only for an observed OpenAI-compatible stream count corroborated by Pi's completed turn. No usage means no token or rate display; a reported zero remains zero. On session teardown the extension clears its widget. It does not persist history or report generation-only speed.

已用 macOS 上的 Pi 1.10.0 和本地回环模拟服务验证。未验证真实供应商、终端视觉效果、历史或安装升级。无需修改日常配置；下次启动时去掉 `-e` 即可。

## DSH Web

The [DSH Web preview](dsh/README.md) shares the same [turn evidence](turn-evidence.mjs)
but uses DSH's own attempt accounting. Unlike a corroborated Pi stream, this route
cannot distinguish an explicit zero from absent output and shows time alone in both cases.
