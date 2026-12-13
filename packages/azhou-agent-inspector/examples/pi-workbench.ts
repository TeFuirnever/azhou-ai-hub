import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { performance as calculate } from "../shared/workbench-performance.mjs";

const widget = "azhou-workbench";
const title = "Super Workbench";

type UsageChunk = { usage?: { completion_tokens?: unknown } | null };

type Turn = {
  index: number;
  started: number;
  reported?: number;
};

export default function activate(pi: ExtensionAPI): void {
  let session: string | undefined;
  let turn: Turn | undefined;

  pi.on("session_start", (_event, ctx) => {
    session = ctx.sessionManager.getSessionId();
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
    turn = { index: event.turnIndex, started: performance.now() };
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
    turn.reported = typeof count === "number" && Number.isSafeInteger(count) && count >= 0 ? count : undefined;
  });

  pi.on("turn_end", (event, ctx) => {
    if (ctx.sessionManager.getSessionId() !== session || !turn || event.turnIndex !== turn.index) return;
    const accepted = turn;
    turn = undefined;
    if (event.outcome !== "completed" || event.message.role !== "assistant") return;
    const output = accepted.reported === event.message.usage.output ? accepted.reported : undefined;
    const turn_ms = performance.now() - accepted.started;
    const metrics = calculate({ output, turn_ms });
    const summary = [title, (turn_ms / 1000).toFixed(2) + " s"];
    if (output !== undefined) summary.push(output + " output tokens");
    if (metrics.effectiveTps != null) summary.push(metrics.effectiveTps + " tok/s (whole turn)");
    ctx.ui.setWidget(widget, [summary.join(" · ")], { placement: "belowEditor" });
  });
}
