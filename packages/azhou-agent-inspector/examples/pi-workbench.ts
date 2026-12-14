import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { performance as calculate } from "../shared/workbench-performance.mjs";
import { finishTurn, startTurn } from "./turn-evidence.mjs";

const widget = "azhou-workbench";
const title = "Super Workbench";

type UsageChunk = { usage?: { completion_tokens?: unknown } | null };
type Turn = NonNullable<ReturnType<typeof startTurn>> & { reported?: number };

export default function activate(pi: ExtensionAPI): void {
  let session: string | undefined;
  let turn: Turn | undefined;

  pi.on("session_start", (_event, ctx) => {
    const next = ctx.sessionManager.getSessionId();
    if (session !== undefined && session !== next) ctx.ui.setWidget(widget, undefined);
    session = next;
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
    turn.reported = typeof count === "number" ? count : undefined;
  });

  pi.on("turn_end", (event, ctx) => {
    if (!turn) return;
    const facts = finishTurn(turn, ctx.sessionManager.getSessionId(), event.turnIndex, performance.now(), turn.reported);
    if (!facts) return;
    turn = undefined;
    if (event.outcome !== "completed" || event.message.role !== "assistant") return;
    const output = facts.output === event.message.usage?.output ? facts.output : undefined;
    const turn_ms = facts.turn_ms;
    const metrics = calculate({ output, turn_ms });
    const summary = [title, (turn_ms / 1000).toFixed(2) + " s"];
    if (output !== undefined) summary.push(output + " output tokens");
    if (metrics.effectiveTps != null) summary.push(metrics.effectiveTps + " tok/s (whole turn)");
    ctx.ui.setWidget(widget, [summary.join(" · ")], { placement: "belowEditor" });
  });
}
