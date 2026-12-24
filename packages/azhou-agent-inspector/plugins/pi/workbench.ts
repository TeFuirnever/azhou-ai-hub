import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { workbenchLocale } from "./workbench-locale.mjs";
import { performance as calculate } from "./workbench-performance.mjs";
import { finishTurn, matchesTurn, startTurn } from "./turn-evidence.mjs";

const widget = "azhou-workbench";
const title = "Workbench";
const heading = title + "  ";
const columns = (text: string) => Array.from(text).reduce((n, char) => n + (/\p{Script=Han}/u.test(char) || char === "（" || char === "）" ? 2 : 1), 0);
const separator = "   ";

function summaryWidget(elapsed: string, speed: string | undefined, cacheHit: string | undefined, language: string) {
  const chinese = language === "zh-CN";
  const turn = (chinese ? "本轮 " : "Turn ") + elapsed;
  const latestCache = cacheHit === undefined ? undefined : (chinese ? "缓存命中率（最近请求） " : "Cache hit rate (last request) ") + cacheHit;
  return (_tui: unknown, theme: { fg(color: "muted" | "dim", text: string): string }) => ({
    render(width: number) {
      if (columns(heading + turn) > width) return [];
      let remaining = width - columns(heading + turn);
      let speedSuffix = "";
      let cacheSuffix = "";
      if (speed !== undefined && columns(speed) + 2 <= remaining) {
        speedSuffix = theme.fg("dim", ", ") + speed;
        remaining -= columns(speed) + 2;
      }
      if (latestCache !== undefined && separator.length + columns(latestCache) <= remaining) {
        cacheSuffix = theme.fg("dim", separator) + latestCache;
      }
      return [theme.fg("muted", heading) + turn + speedSuffix + cacheSuffix];
    },
    invalidate() {},
  });
}

type UsageChunk = {
  usage?: {
    completion_tokens?: unknown;
    prompt_tokens?: unknown;
    prompt_tokens_details?: { cached_tokens?: unknown } | null;
  } | null;
};
type Turn = NonNullable<ReturnType<typeof startTurn>> & {
  reported?: { output?: number; cache?: { input: number; cached: number } };
};

export default function activate(pi: ExtensionAPI): void {
  let session: string | undefined;
  let language = "en-US";
  let turn: Turn | undefined;

  pi.on("session_start", (_event, ctx) => {
    const next = ctx.sessionManager.getSessionId();
    if (session !== undefined && session !== next) ctx.ui.setWidget(widget, undefined);
    session = next;
    language = workbenchLocale(process.env.LC_ALL, process.env.LC_MESSAGES, process.env.LANG, Intl.DateTimeFormat().resolvedOptions().locale);
    turn = undefined;
  });

  pi.on("session_shutdown", (_event, ctx) => {
    if (ctx.sessionManager.getSessionId() !== session) return;
    ctx.ui.setWidget(widget, undefined);
    session = undefined;
    turn = undefined;
  });

  pi.on("turn_start", (event, ctx) => {
    if (ctx.sessionManager.getSessionId() !== session) return;
    turn = startTurn(session, event.turnIndex, performance.now());
  });

  pi.on("before_provider_request", (_event, ctx) => {
    if (turn && ctx.sessionManager.getSessionId() === session) turn.reported = undefined;
  });

  pi.on("provider_stream_event", (event, ctx) => {
    if (!turn || ctx.sessionManager.getSessionId() !== session || event.api !== "openai-completions") return;
    const chunk = event.data as (UsageChunk & { choices?: UsageChunk[] }) | null;
    const usage = chunk?.usage ?? chunk?.choices?.[0]?.usage;
    if (!usage) return;
    const count = usage.completion_tokens;
    const input = usage.prompt_tokens;
    const cached = usage.prompt_tokens_details?.cached_tokens;
    turn.reported = { output: typeof count === "number" ? count : undefined };
    if (typeof input === "number" && Number.isSafeInteger(input) && input > 0 &&
        typeof cached === "number" && Number.isSafeInteger(cached) && cached >= 0 && cached <= input) {
      turn.reported.cache = { input, cached };
    }
  });

  pi.on("turn_end", (event, ctx) => {
    const id = ctx.sessionManager.getSessionId();
    if (!turn || !matchesTurn(turn, id, event.turnIndex)) return;
    const accepted = turn;
    turn = undefined;
    if (event.outcome !== "completed" || event.message.role !== "assistant") return;
    const reported = accepted.reported?.output;
    const count = reported === event.message.usage?.output ? reported : undefined;
    const facts = finishTurn(accepted, id, event.turnIndex, performance.now(), count);
    if (!facts) return;
    const { output, turn_ms } = facts;
    const finalUsage = event.message.usage;
    const rawCache = accepted.reported?.cache;
    const cache = rawCache && count !== undefined && finalUsage?.cacheRead === rawCache.cached &&
      Number.isSafeInteger(finalUsage.input) && finalUsage.input >= 0 &&
      Number.isSafeInteger(finalUsage.cacheWrite) && finalUsage.cacheWrite >= 0 &&
      finalUsage.input + finalUsage.cacheRead + finalUsage.cacheWrite === rawCache.input ? rawCache : undefined;
    const metrics = calculate({ ...facts, ...cache });
    const chinese = language === "zh-CN";
    const elapsed = (turn_ms / 1000).toFixed(2) + (chinese ? " 秒" : "s");
    const speed = Number.isFinite(metrics.effectiveTps) ? metrics.effectiveTps + " tok/s" :
      output === undefined ? undefined : output + (chinese ? " 输出 Token" : " output tokens");
    const rate = metrics.cacheHitPercent;
    const cacheHit = cache && Number.isFinite(rate) ?
      cache.cached > 0 && rate < 0.1 ? "<0.1%" : rate + "%" : undefined;
    ctx.ui.setWidget(widget, summaryWidget(elapsed, speed, cacheHit, language), { placement: "belowEditor" });
  });
}
