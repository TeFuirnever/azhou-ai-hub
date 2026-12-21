# Pi Workbench developer preview

The preview is an explicitly loaded Pi extension, not a distributed plugin or supported installation target. It does not change defaults or use MCP.

Run Pi 1.10.0 with the extension path:

```sh
pi -e /absolute/path/to/azhou-ai-hub/packages/azhou-agent-inspector/examples/pi-workbench.ts
```

After a completed turn, check the inline summary below the editor. It shows elapsed time for the latest completed Pi turn in the active session. It shows output tokens and whole-turn throughput only for an observed OpenAI-compatible stream count corroborated by Pi's completed turn. No usage means no token or rate display; a reported zero remains zero. On session teardown the extension clears its widget. It does not persist history or report generation-only speed.

The cache hit rate uses the shared Workbench formula for the final request only. The latest `openai-completions` usage object (top-level or first choice) must report both `prompt_tokens` and `prompt_tokens_details.cached_tokens` as safe integers. The total must be positive and the cached count must be between zero and the total. The completed message must corroborate the stream counters. Explicit zero shows `0%`, and a positive value below display precision shows `<0.1%`. Missing or invalid counters hide the rate, even if Pi normalizes missing cache usage to zero. A retry clears the previous request’s counters.

缓存命中率仅用本地事件 fixture 验证。此前已用 macOS 上的 Pi 1.10.0 和本地回环模拟服务验证。未验证真实供应商、终端视觉效果、历史或安装升级。无需修改日常配置；下次启动时去掉 `-e` 即可。
