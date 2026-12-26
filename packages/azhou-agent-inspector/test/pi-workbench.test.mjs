import assert from "node:assert/strict";
import test from "node:test";
import activate from "../plugins/pi/workbench.ts";
import { workbenchLocale } from "../shared/workbench-locale.mjs";

process.env.LC_ALL = "en_US.UTF-8";

function host() {
  const events = new Map();
  const widget = [];
  const ctx = id => ({
    sessionManager: { getSessionId: () => id },
    ui: { setWidget: (_key, content, options) => widget.push({ content, options, lines: typeof content === "function" ? content(null, { fg: (_color, text) => text }).render(160) : content }) },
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
  assert.match(widget[0].lines[0], /tok\/s/);
  assert.doesNotMatch(widget[1].lines.join(" "), /tokens|tok\/s/);
  assert.match(widget[2].lines[0], /0 tok\/s/);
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
  assert.match(widget[0].lines[0], /tok\/s/);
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
  for (const { lines } of widget) assert.match(lines[0], /^Workbench  Turn \d+\.\d{2}s$/);
});

test("Pi consumes only the matched turn and corroborates only the final request snapshot", t => {
  let now = 0;
  t.mock.method(performance, "now", () => now);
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
  now = 1000;
  const finish = turnIndex => emit("turn_end", "a", {
    turnIndex, outcome: "completed", message: { role: "assistant", usage: { output: 6 } },
  });
  finish(1);
  finish(2);
  finish(2);
  assert.equal(widget.length, 1);
  assert.match(widget[0].lines[0], /6 tok\/s/);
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
  assert.equal(widget[0].lines[0], "Workbench  Turn 0.00s, 7 output tokens");
});

function rawUsage(prompt_tokens, cached_tokens) {
  return { completion_tokens: 7, prompt_tokens, prompt_tokens_details: { cached_tokens } };
}

function cacheTurn() {
  const { emit, widget } = host();
  emit("session_start", "a");
  emit("turn_start", "a", { turnIndex: 1 });
  const stream = (data, id = "a") => emit("provider_stream_event", id, { api: "openai-completions", data });
  const end = (id = "a", turnIndex = 1, outcome = "completed", cacheRead = 0, input = 3 - cacheRead) => {
    emit("turn_end", id, { turnIndex, outcome, message: { role: "assistant", usage: { output: 7, cacheRead, input, cacheWrite: 0 } } });
    return widget.at(-1)?.lines?.[0];
  };
  return { emit, stream, end, widget };
}

test("Pi distinguishes explicit zero, rounded hits and full hits from normalized zero", () => {
  for (const [cached, percent] of [[0, 0], [1, 33.3], [3, 100]]) {
    const { stream, end } = cacheTurn();
    const usage = rawUsage(3, cached);
    stream(cached ? { choices: [{ usage }] } : { usage });
    stream({ choices: [] });
    const line = end("a", 1, "completed", cached);
    assert.match(line, /tok\/s/);
    assert.ok(line.endsWith(`Cache hit rate (last request) ${percent}%`), line);
  }
  const { stream, end } = cacheTurn();
  stream({ usage: { completion_tokens: 7, prompt_tokens: 3 } });
  assert.doesNotMatch(end(), /cache|%/i);
});

test("Pi rejects invalid cache pairs independently of output", () => {
  for (const [total, cached] of [[0, 0], [-1, 0], [3, -1], [3, 4], [3, 0.5], [3.5, 1],
    ["3", 1], [3, "0"], [3, null], [Infinity, 1], [3, NaN], [2 ** 53, 1], [3, 2 ** 53]]) {
    const { stream, end } = cacheTurn();
    stream({ usage: rawUsage(total, cached) });
    const line = end();
    assert.match(line, /tok\/s/);
    assert.doesNotMatch(line, /cache|%/i);
  }
});

test("Pi replaces the entire usage snapshot and clears it before retry", () => {
  for (const usage of [{ prompt_tokens: 3 }, { prompt_tokens_details: { cached_tokens: 1 } }, {}]) {
    const { stream, end } = cacheTurn();
    stream({ usage: rawUsage(3, 1) });
    stream({ usage, choices: [{ usage: rawUsage(3, 1) }] });
    assert.doesNotMatch(end(), /cache|%/i);
  }
  const { emit, stream, end } = cacheTurn();
  stream({ usage: rawUsage(3, 1) });
  emit("before_provider_request", "a");
  emit("provider_stream_event", "a", { api: "anthropic-messages", data: { usage: rawUsage(3, 1) } });
  assert.doesNotMatch(end(), /cache|%/i);
});

test("Pi never transfers cache evidence across turn, abort or session boundaries", () => {
  const { emit, stream, end, widget } = cacheTurn();
  stream({ usage: rawUsage(3, 1) });
  emit("turn_start", "a", { turnIndex: 2 });
  end();
  assert.equal(widget.length, 0);
  assert.doesNotMatch(end("a", 2), /cache|%/i);
  emit("turn_start", "a", { turnIndex: 3 });
  stream({ usage: rawUsage(3, 1) });
  end("a", 3, "aborted");
  end("a", 3);
  assert.equal(widget.length, 1);
  emit("turn_start", "a", { turnIndex: 4 });
  stream({ usage: rawUsage(3, 1) });
  emit("session_start", "b");
  emit("turn_start", "b", { turnIndex: 4 });
  stream({ usage: rawUsage(3, 1) }, "a");
  assert.doesNotMatch(end("b", 4), /cache|%/i);
});

test("Pi does not display stream cache counts that the completed message cannot corroborate", () => {
  const { stream, end } = cacheTurn();
  stream({ usage: rawUsage(100, 25) });
  assert.doesNotMatch(end("a", 1, "completed", 0, 100), /25%/);
});

test("Pi displays a small positive cache hit above measured zero", () => {
  const { stream, end } = cacheTurn();
  stream({ usage: rawUsage(10000, 1) });
  assert.match(end("a", 1, "completed", 1, 9999), /Cache hit rate \(last request\) <0\.1%$/);
});

test("Pi fits complete metric groups in one themed row and never splits a label", t => {
  let now = 0;
  t.mock.method(performance, "now", () => now);
  const { stream, end, widget } = cacheTurn();
  stream({ usage: rawUsage(3, 1) });
  now = 50;
  end("a", 1, "completed", 1);
  const factory = widget.at(-1).content;
  assert.equal(typeof factory, "function");
  const theme = { fg: (_color, text) => '\x1b[32m' + text + '\x1b[0m' };
  const component = factory(null, theme);
  const row = width => component.render(width).map(line => line.replace(/\x1b\[[0-9;]+m/g, ""));
  assert.match(row(100)[0], /^Workbench  Turn .*s, .* tok\/s   Cache hit rate \(last request\) 33\.3%$/);
  assert.match(row(42)[0], /^Workbench  Turn .*s, .* tok\/s$/);
  assert.match(row(26)[0], /^Workbench  Turn .*s$/);
  assert.deepEqual(row(6), []);
  assert.match(row(100)[0], /Cache hit rate \(last request\) 33\.3%$/);
  for (let width = 1; width <= 100; width++) {
    assert.ok(row(width).every(line => line.length <= width && /^[\x20-\x7e]+$/.test(line)));
  }
});


test("shared locale normalization has explicit precedence and deterministic fallback", () => {
  for (const [candidates, expected] of [
    [["zh_CN.UTF-8"], "zh-CN"], [["zh-Hant-TW"], "zh-CN"], [["en_GB"], "en-US"],
    [[undefined, "", "zh-CN"], "zh-CN"], [["fr-FR", "zh-CN"], "en-US"],
    [["invalid locale", "zh_CN"], "zh-CN"], [[{}, null, "C"], "en-US"],
    [["C", "zh_CN.UTF-8"], "en-US"], [["C.UTF-8", "zh_CN.UTF-8"], "en-US"],
    [["POSIX", "zh_CN.UTF-8"], "en-US"], [["", "C.UTF-8", "zh_CN"], "en-US"],
    [["zh_CN", "C"], "zh-CN"],
  ]) assert.equal(workbenchLocale(...candidates), expected);
});

test("Pi localizes Chinese widget and preserves whole metric groups at narrow widths", t => {
  let now = 0;
  t.mock.method(performance, "now", () => now);
  const original = process.env.LC_ALL;
  try {
    process.env.LC_ALL = "zh_CN.UTF-8";
    const { stream, end, widget } = cacheTurn();
    stream({ usage: rawUsage(3, 1) });
    now = 160;
    end("a", 1, "completed", 1);
    const factory = widget.at(-1).content;
    const component = factory(null, { fg: (_color, text) => text });
    assert.match(component.render(100)[0], /^Workbench  本轮 .+ 秒.*缓存命中率（最近请求） 33\.3%$/);
    assert.deepEqual(component.render(35), ["Workbench  本轮 0.16 秒, 43.8 tok/s"], "whole throughput group fits at 35 columns");
    assert.deepEqual(component.render(34), ["Workbench  本轮 0.16 秒"], "one less column drops the entire group");
    for (let width = 1; width <= 100; width++) {
      for (const row of component.render(width)) {
        assert.ok(Array.from(row).reduce((n, c) => n + (/\p{Script=Han}|[（）]/u.test(c) ? 2 : 1), 0) <= width);
        assert.ok(!row.includes("缓存") || row.includes("缓存命中率（最近请求） 33.3%"));
        assert.doesNotMatch(row, /Turn|Cache hit rate/);
      }
    }
  } finally {
    process.env.LC_ALL = original;
  }
});
