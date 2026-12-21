# Claude Code Workbench status line (opt-in example)

Preview from the repository root with Python 3.11+ and the checkout intact. No install or settings change is needed.

```sh
python3 -I -B packages/azhou-agent-inspector/examples/claude-statusline.py < packages/azhou-agent-inspector/test/fixtures/claude/positive.json
```

Expected output is `Cache hit rate (latest request): 66.7%`.

To opt in manually on an unused status line, use `python3 -I -B "/absolute/path/to/azhou-ai-hub/packages/azhou-agent-inspector/examples/claude-statusline.py"` as the Claude Code status line command. **Keep any existing command in place.** If you already have a renderer, give this helper a copy of the same JSON your renderer already reads and append its output only when nonempty. If the renderer cannot share the input, leave it unchanged. Two sequential commands reading the same stdin cannot both consume it.

The [Claude Code context window fields](https://code.claude.com/docs/en/statusline#context-window-fields) describe the latest API response. From `context_window.current_usage`, Workbench divides `cache_read_input_tokens` by the sum of that count, `input_tokens` and `cache_creation_input_tokens`. Session `prompt_cache.hit_ratio` is ignored.

All three counts must be nonnegative JSON integers with a positive total within the shared calculator's safe range (up to 2^53 − 1). Zero reads show `0%`. Positive rates that round to zero show `<0.1%`. Missing, null, invalid or oversized input produces no output. The helper accepts one UTF-8 JSON document up to 64 KiB on stdin and uses only local code and in-memory SQLite. It never reads transcripts, stores usage or contacts a service.
