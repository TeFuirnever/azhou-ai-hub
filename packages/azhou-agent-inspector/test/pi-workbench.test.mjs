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
    emit("turn_end", "a", { turnIndex, outcome: "completed", message: { role: "assistant", usage: { output: output ?? 0 } } });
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
  emit("turn_end", "a", { turnIndex: 1, outcome: "completed", message: { role: "assistant", usage: { output: 9 } } });
  emit("turn_end", "b", { turnIndex: 1, outcome: "aborted", message: { role: "assistant", usage: { output: 0 } } });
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
  emit("turn_end", "a", { turnIndex: 1, outcome: "completed", message: { role: "assistant", usage: { output: 7 } } });
  assert.doesNotMatch(widget[0].lines.join(" "), /tokens|tok\/s/);
});

test("Pi accepts first-choice usage and preserves it across chunks without usage", () => {
  const { emit, widget } = host();
  emit("session_start", "a");
  emit("turn_start", "a", { turnIndex: 1 });
  emit("provider_stream_event", "a", {
    api: "openai-completions", data: { choices: [{ usage: { completion_tokens: 7 } }] },
  });
  emit("provider_stream_event", "a", { api: "openai-completions", data: { choices: [] } });
  emit("turn_end", "a", { turnIndex: 1, outcome: "completed", message: { role: "assistant", usage: { output: 7 } } });
  assert.match(widget[0].lines[0], /7 output tokens/);
});

test("Pi does not carry an earlier zero into a final usage missing completion tokens", () => {
  const { emit, widget } = host();
  emit("session_start", "a");
  emit("turn_start", "a", { turnIndex: 1 });
  emit("provider_stream_event", "a", { api: "openai-completions", data: { usage: { completion_tokens: 0 } } });
  emit("provider_stream_event", "a", {
    api: "openai-completions", data: { usage: { prompt_tokens: 20 }, choices: [{ usage: { completion_tokens: 0 } }] },
  });
  emit("turn_end", "a", { turnIndex: 1, outcome: "completed", message: { role: "assistant", usage: { output: 0 } } });
  assert.doesNotMatch(widget[0].lines[0], /tokens|tok\/s/);
});

test("Pi ignores a completed non-assistant message without reading usage", () => {
  const { emit, widget } = host();
  emit("session_start", "a");
  emit("turn_start", "a", { turnIndex: 1 });
  emit("turn_end", "a", { turnIndex: 1, outcome: "completed", message: { role: "user", content: "Hi" } });
  assert.equal(widget.length, 0);
});

test("Pi clears a prior summary even when a new session starts without shutdown", () => {
  const { emit, widget } = host();
  emit("session_start", "a");
  emit("turn_start", "a", { turnIndex: 0 });
  emit("turn_end", "a", { turnIndex: 0, outcome: "completed", message: { role: "assistant", usage: { output: 0 } } });
  emit("session_start", "b");
  emit("session_shutdown", "a");
  assert.equal(widget.length, 2);
  assert.equal(widget[1].lines, undefined);
});

test("Pi keeps elapsed time alone when terminal usage cannot corroborate a stream", () => {
  const { emit, widget } = host();
  emit("session_start", "a");
  for (const [turnIndex, usage] of [[0, undefined], [1, { output: 3 }], [2, { output: 4.5 }]]) {
    emit("turn_start", "a", { turnIndex });
    emit("provider_stream_event", "a", { api: "openai-completions", data: { usage: { completion_tokens: turnIndex === 2 ? 4.5 : 2 } } });
    emit("turn_end", "a", { turnIndex, outcome: "completed", message: { role: "assistant", usage } });
  }
  assert.equal(widget.length, 3);
  for (const { lines } of widget) assert.match(lines[0], /^Super Workbench · \d+\.\d{2} s$/);
});

test("Pi consumes only the matched turn and corroborates only the final request snapshot", () => {
  const { emit, widget } = host();
  emit("session_start", "a");
  emit("turn_start", "a", { turnIndex: 2 });
  const report = count => emit("provider_stream_event", "a", {
    api: "openai-completions", data: { usage: { completion_tokens: count } },
  });
  report(7);
  emit("before_provider_request", "a");
  report(4);
  report(6);
  const finish = turnIndex => emit("turn_end", "a", {
    turnIndex, outcome: "completed", message: { role: "assistant", usage: { output: 6 } },
  });
  finish(1);
  finish(2);
  finish(2);
  assert.equal(widget.length, 1);
  assert.match(widget[0].lines[0], /6 output tokens/);
});

test("Pi consumes a terminal event even when the clock regresses", t => {
  let now = 2;
  t.mock.method(performance, "now", () => now);
  const { emit, widget } = host();
  emit("session_start", "a");
  emit("turn_start", "a", { turnIndex: 0 });
  const end = () => emit("turn_end", "a", {
    turnIndex: 0, outcome: "completed", message: { role: "assistant", usage: { output: 0 } },
  });
  now = 1;
  end();
  now = 3;
  end();
  assert.equal(widget.length, 0);
});

test("Pi suppresses non-finite throughput but retains corroborated counts", t => {
  let now = 0;
  t.mock.method(performance, "now", () => now);
  const { emit, widget } = host();
  emit("session_start", "a");
  emit("turn_start", "a", { turnIndex: 0 });
  emit("provider_stream_event", "a", { api: "openai-completions", data: { usage: { completion_tokens: 7 } } });
  now = Number.MIN_VALUE;
  emit("turn_end", "a", { turnIndex: 0, outcome: "completed", message: { role: "assistant", usage: { output: 7 } } });
  assert.equal(widget[0].lines[0], "Super Workbench · 0.00 s · 7 output tokens");
});
