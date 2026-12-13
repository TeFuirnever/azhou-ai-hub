import assert from "node:assert/strict";
import test from "node:test";
import activate from "../examples/pi-workbench.ts";

function host() {
  const events = new Map();
  const widget = [];
  const ctx = id => ({
    sessionManager: { getSessionId: () => id },
    ui: { setWidget: (_key, lines, options) => widget.push({ lines, options }) },
  });
  activate({ on: (type, handler) => events.set(type, handler) });
  return { widget, emit: (type, id, event = {}) => events.get(type)?.(event, ctx(id)) };
}

test("Pi shows reported tokens including zero, not synthesized missing usage", () => {
  const { emit, widget } = host();
  emit("session_start", "a");
  for (const [turnIndex, output] of [[1, 7], [2, undefined], [3, 0]]) {
    emit("turn_start", "a", { turnIndex });
    if (output !== undefined) {
      emit("provider_stream_event", "a", { api: "openai-completions", data: { usage: { completion_tokens: output } } });
    }
    emit("turn_end", "a", { turnIndex, outcome: "completed", message: { usage: { output: output ?? 0 } } });
  }
  assert.equal(widget.length, 3);
  assert.match(widget[0].lines[0], /7 output tokens/);
  assert.doesNotMatch(widget[1].lines.join(" "), /tokens|tok\/s/);
  assert.match(widget[2].lines[0], /0 output tokens/);
  assert.equal(widget[0].options.placement, "belowEditor");
});

test("Pi clears on switch and rejects late or aborted turns", () => {
  const { emit, widget } = host();
  emit("session_start", "a");
  emit("turn_start", "a", { turnIndex: 1 });
  emit("session_shutdown", "a");
  emit("session_start", "b");
  emit("turn_start", "b", { turnIndex: 1 });
  emit("turn_end", "a", { turnIndex: 1, outcome: "completed", message: { usage: { output: 9 } } });
  emit("turn_end", "b", { turnIndex: 1, outcome: "aborted", message: { usage: { output: 0 } } });
  emit("session_shutdown", "b");
  emit("session_start", "a");
  assert.deepEqual(widget.map(x => x.lines), [undefined, undefined]);
});

test("Pi discards usage from a retried request and ignores unsupported event APIs", () => {
  const { emit, widget } = host();
  emit("session_start", "a");
  emit("turn_start", "a", { turnIndex: 1 });
  emit("provider_stream_event", "a", {
    api: "openai-completions", data: { usage: { completion_tokens: 7 } },
  });
  emit("before_provider_request", "a");
  emit("provider_stream_event", "a", {
    api: "anthropic-messages", data: { usage: { completion_tokens: 7 } },
  });
  emit("turn_end", "a", { turnIndex: 1, outcome: "completed", message: { usage: { output: 7 } } });
  assert.doesNotMatch(widget[0].lines.join(" "), /tokens|tok\/s/);
});
