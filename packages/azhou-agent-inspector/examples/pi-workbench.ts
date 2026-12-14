import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { performance as calculate } from "../shared/workbench-performance.mjs";
import { finishTurn, matchesTurn, startTurn } from "./turn-evidence.mjs";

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
    const id = ctx.sessionManager.getSessionId();
    if (!turn || !matchesTurn(turn, id, event.turnIndex)) return;
    const accepted = turn;
    turn = undefined;
    if (event.outcome !== "completed" || event.message.role !== "assistant") return;
    const count = accepted.reported === event.message.usage?.output ? accepted.reported : undefined;
    const facts = finishTurn(accepted, id, event.turnIndex, performance.now(), count);
    if (!facts) return;
    const { output, turn_ms } = facts;
    const metrics = calculate(facts);
    const summary = [title, (turn_ms / 1000).toFixed(2) + " s"];
    if (output !== undefined) summary.push(output + " output tokens");
    if (Number.isFinite(metrics.effectiveTps)) summary.push(metrics.effectiveTps + " tok/s (whole turn)");
    ctx.ui.setWidget(widget, [summary.join(" · ")], { placement: "belowEditor" });
  });
}
