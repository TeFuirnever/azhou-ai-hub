import assert from "node:assert/strict";
import { execFileSync, spawn } from "node:child_process";
import { once } from "node:events";
import { mkdtempSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { DatabaseSync, StatementSync } from "node:sqlite";
import { test } from "node:test";
import { setTimeout as delay } from "node:timers/promises";
import { fileURLToPath } from "node:url";
import { activate } from "../plugins/zcode/extension.mjs";
import { readGlobalState, readSessionState, recordPrompt, recordStop } from "../plugins/zcode/scripts/lib/session.mjs";

test("composer shows and restores per-session TPS on ZCode 3.18.2 and later", async (t) => {
  const root = mkdtempSync(join(tmpdir(), "tps-composer-test-"));
  const app = join(root, "app.asar");
  mkdirSync(app);
  process.env.ZCODE_USAGE_DB = join(root, "usage.sqlite");
  process.env.TPS_MONITOR_STATE_FILE = join(root, "state.json");
  process.env.TPS_MONITOR_SESSIONS_DIR = join(root, "sessions");
  process.env.TOKEN_RATE_MIN_MS = "1";
  mkdirSync(process.env.TPS_MONITOR_SESSIONS_DIR);
  const db = new DatabaseSync(process.env.ZCODE_USAGE_DB);
  db.exec(`CREATE TABLE message (session_id TEXT, data TEXT);
           CREATE TABLE model_usage (
             session_id TEXT, status TEXT, query_source TEXT, model_id TEXT,
             output_tokens INTEGER, reasoning_tokens INTEGER, input_tokens INTEGER,
             cache_read_input_tokens INTEGER, first_token_at INTEGER, completed_at INTEGER,
             time_to_first_token_ms INTEGER, turn_id TEXT, logical_request_id TEXT, id TEXT, raw_usage_json TEXT
           );
           CREATE TABLE turn_usage (
             session_id TEXT, turn_id TEXT, status TEXT, output_tokens INTEGER,
             input_tokens INTEGER, cache_read_input_tokens INTEGER, time_to_first_token_ms INTEGER,
             model_request_count INTEGER, reasoning_tokens INTEGER, completed_at INTEGER, started_at INTEGER
           );`);
  const addMessage = db.prepare("INSERT INTO message VALUES (?, ?)");
  for (const data of [{ role: "user" }, { role: "user", synthetic: true }, { role: "assistant" }]) {
    addMessage.run("sess-a", JSON.stringify(data));
  }
  const addRequest = db.prepare(
    "INSERT INTO model_usage VALUES (?, 'completed', 'main_turn', 'fixture', ?, 0, 100, 0, ?, ?, ?, ?, NULL, NULL, NULL)"
  );
  const setLogicalId = db.prepare("UPDATE model_usage SET logical_request_id = ? WHERE session_id = ? AND completed_at = ?");
  const addTurnUsage = db.prepare("INSERT INTO turn_usage VALUES (?, ?, 'completed', ?, ?, ?, ?, ?, 0, ?, NULL)");
  const now = Date.now();
  addRequest.run("sess-a", 83, now - 5400, now - 5368, 750, "turn-1");
  db.prepare("UPDATE model_usage SET cache_read_input_tokens = 50 WHERE session_id = ?").run("sess-a");
  addRequest.run("sess-a", 15, now - 5000, now - 4974, 350, "turn-1");
  db.prepare("UPDATE model_usage SET raw_usage_json = ? WHERE session_id = ? AND completed_at = ?")
    .run('{"cacheReadTokens":0}', "sess-a", now - 4974);
  setLogicalId.run("first-request", "sess-a", now - 5368);
  setLogicalId.run("second-request", "sess-a", now - 4974);
  addTurnUsage.run("sess-a", "turn-1", 98, 200, 50, 750, 2, now - 4900);

  Object.defineProperty(process, "resourcesPath", { value: root, configurable: true });
  t.after(() => {
    db.close();
    delete process.resourcesPath;
    rmSync(root, { recursive: true, force: true });
  });

  async function load(version, sessionId, locale = "zh-CN", context) {
    writeFileSync(join(app, "package.json"), JSON.stringify({ version }));
    const display = new Map();
    const tooltips = new Map();
    const commands = new Map();
    const views = new Map();
    const opened = [];
    let select, receive, changeLocale;
    await activate({
      extension: { dataPath: join(root, "data") },
      log: { warn() {} },
      env: locale == null ? undefined : {
        onDidChange(listener) {
          changeLocale = listener;
          listener({ locale });
        },
      },
      commands: { register(id, run) { commands.set(id, run); } },
      views: {
        register(id, view) { views.set(id, view); },
        async open(id, scope) { opened.push({ id, scope }); },
      },
      slots: {
        update(id, { text, tooltip }, scope) {
          display.set(scope.sessionId ?? scope, text);
          tooltips.set(scope.sessionId ?? scope, tooltip);
        },
      },
      context,
      workbench: {
        async visibleSessions() { return [{ sessionId }]; },
        onDidChange(listener) { select = listener; },
      },
      models: { onDidGenerate(listener) { receive = listener; } },
    });
    return {
      display,
      tooltips,
      commands,
      views,
      opened,
      setLocale: (locale) => changeLocale({ locale }),
      switchTo: (id) => select({ sessions: [{ sessionId: id }] }),
      generate: (id, phase, rate, requestId = "request-1") => receive({ sessionId: id, requestId, phase, outputTokensPerSecond: rate }),
    };
  }

  for (const version of ["3.17.2", "3.18.0", "3.18.1"]) {
    assert.equal((await load(version, "sess-a")).display.size, 0, version);
  }

  const current = await load("3.18.2", "sess-a");
  assert.equal(current.display.get("app"), "— tok/s");
  assert.equal(current.display.get("sess-a"), "— tok/s");
  assert.match(current.tooltips.get("sess-a"), /会话 1 轮 · 最近一轮 2 段/);
  assert.match(current.tooltips.get("sess-a"), /首字 0.8 秒 · 总用时/);
  assert.match(current.tooltips.get("sess-a"), /缓存命中率 25%/);
  current.setLocale("en-US");
  assert.match(current.tooltips.get("sess-a"), /TTFT 0.8 s · Total/);
  assert.doesNotMatch(current.tooltips.get("app"), /Cache hit|Context|Memory/);
  assert.match(current.tooltips.get("app"), /Open Super Workbench$/);
  current.setLocale("zh-TW");
  assert.match(current.tooltips.get("app"), /打开 Super Workbench$/);
  current.setLocale("fr-FR");
  assert.match(current.tooltips.get("app"), /Open Super Workbench$/);
  current.setLocale("");
  assert.match(current.tooltips.get("app"), /^zh(?:[-_]|$)/i.test(Intl.DateTimeFormat().resolvedOptions().locale) ? /打开 Super Workbench$/ : /Open Super Workbench$/);
  current.setLocale("zh-TW");
  assert.deepEqual([...current.views.keys()], ["session-performance"]);
  assert.deepEqual([...current.commands.keys()], ["open-workbench"]);
  const dashboard = current.views.get("session-performance");
  assert.deepEqual(await dashboard.tools.sessions.run({ sessionId: "sess-a" }, { view: {} }), { focusedSession: null });
  const focusedOnly = await dashboard.tools.sessions.run({}, { view: { sessionId: "sess-a" } });
  assert.deepEqual(Object.keys(focusedOnly), ["focusedSession"]);
  assert.equal(focusedOnly.focusedSession.sessionId, "sess-a");
  const firstContext = {
    sessionId: "sess-a", phase: "request", providerContextTokens: 13_160,
    model: { contextWindow: 80_000 }, categories: [{ id: "meta_user_context" }],
  };
  let composition = firstContext;
  let changeContext;
  const reads = [];
  const context = {
    async get({ sessionId }) {
      reads.push(sessionId);
      return composition;
    },
    onDidChange(listener) { changeContext = listener; },
  };
  const withContext = await load("4.0.0", "sess-a", "en-US", context);
  const dashboardRead = withContext.views.get("session-performance").tools.sessions.run;
  const focused = async (sessionId = "sess-a") => (await dashboardRead({ sessionId: "wrong" }, {
    view: { sessionId },
  })).focusedSession;
  const readAgain = async () => {
    await focused();
    await new Promise(resolve => setImmediate(resolve));
    return focused();
  };
  assert.equal((await readAgain()).contextUsagePercent, 16.5);
  assert.deepEqual(reads, ["sess-a"]);
  for (const invalid of [
    { ...firstContext, sessionId: "another-session" },
    { ...firstContext, phase: "draft-preview" },
    { ...firstContext, providerContextTokens: undefined, providerInputTokens: 400 },
    { ...firstContext, model: { contextWindow: 0 } },
  ]) {
    composition = invalid;
    changeContext({ sessionId: "sess-a" });
    assert.equal((await readAgain()).contextUsagePercent, undefined);
  }
  composition = { ...firstContext, providerContextTokens: 0 };
  changeContext({ sessionId: "sess-a" });
  assert.equal((await readAgain()).contextUsagePercent, 0);

  let finishOldRead;
  composition = new Promise(resolve => { finishOldRead = resolve; });
  changeContext({ sessionId: "sess-a" });
  assert.equal((await focused()).contextUsagePercent, undefined);
  composition = { ...firstContext, providerContextTokens: 20_000 };
  changeContext({ sessionId: "sess-a" });
  assert.equal((await readAgain()).contextUsagePercent, 25);
  finishOldRead(firstContext);
  await new Promise(resolve => setImmediate(resolve));
  assert.equal((await focused()).contextUsagePercent, 25);
  assert.equal((await focused()).categories, undefined);
  assert.equal((await dashboard.tools.sessions.run({}, { view: { sessionId: "sess-a" } }))
    .focusedSession.contextUsagePercent, undefined);
  assert.equal(dashboard.entry, "./dashboard/performance.html");
  const { portrait, wallpaper } = await dashboard.tools.artwork.run();
  for (const [data, filename] of [[portrait, "azhou.webp"], [wallpaper, "wallpaper.webp"]]) {
    const image = readFileSync(new URL("../plugins/zcode/dashboard/" + filename, import.meta.url), "base64");
    assert.equal(data, "data:image/webp;base64," + image);
  }
  const manifest = JSON.parse(readFileSync(new URL("../plugins/zcode/.zcode-plugin/plugin.json", import.meta.url)));
  assert.deepEqual(manifest.extension.contributes.commands.map(item => item.id), ["open-workbench"]);
  assert.deepEqual(manifest.extension.contributes.views.map(item => item.id), ["session-performance"]);
  const statusCommand = manifest.slots["composer.status"][0].target.command;
  for (const scope of [{ kind: "session", sessionId: "sess-a" }, { kind: "app" }, { kind: "workspace", workspace: "/workspace" }]) {
    await current.commands.get(statusCommand)({ scope });
    const target = scope.kind === "session" ? { sessionId: scope.sessionId } : scope.workspace ? { workspace: scope.workspace } : "app";
    assert.deepEqual(current.opened.at(-1), { id: "session-performance", scope: target });
  }
  const resources = await dashboard.tools.system_resources.run();
  assert.ok(resources.cpuCores >= 1 && resources.memTotalMB > 0);
  assert.ok(!("mode" in resources));
  const panel = current.views.get("session-performance");
  assert.equal(panel.entry, "./dashboard/performance.html");
  const { queryTurn } = await import("../plugins/zcode/scripts/token-rate.mjs");
  assert.equal(queryTurn(undefined).sessionId, "sess-a");
  for (const unbound of [undefined, null, ""]) {
    assert.deepEqual(queryTurn(unbound, { workbench: {} }), { turn: null });
  }
  assert.equal(queryTurn("sess-a", { workbench: {} }).turn.id, "turn-1");
  const payload = { sessionId: "wrong" };
  const panelRead = (sessionId) => panel.tools.session_performance.run(payload, { view: { sessionId } });
  assert.deepEqual(await panelRead(), { state: "unbound" });
  assert.deepEqual(await panelRead("sess-b"), { state: "empty" });
  addRequest.run("sess-history", 40, now - 7000, now - 6500, 100, "completed");
  addTurnUsage.run("sess-history", "completed", 40, 100, 0, 100, 1, now - 6400);
  addRequest.run("sess-history", 15, now - 3000, now - 2500, 100, "cancelled");
  db.prepare("INSERT INTO turn_usage VALUES (?, ?, 'cancelled', ?, ?, ?, ?, ?, 0, ?, NULL)")
    .run("sess-history", "cancelled", 15, 100, 0, 100, 1, now - 2400);
  const historyReading = await panelRead("sess-history");
  assert.equal(historyReading.state, "complete");
  assert.equal(historyReading.outputTokens, 40);
  assert.equal(historyReading.durationMs, null);
  assert.equal(historyReading.requests, 1);
  const canceledHistory = (await dashboard.tools.sessions.run({}, { view: { sessionId: "sess-history" } })).focusedSession;
  assert.equal(canceledHistory.turnCurrent, false);
  assert.equal(canceledHistory.turn.completedAt, null);
  assert.equal(canceledHistory.turn.totalOutput, 15);
  assert.equal(canceledHistory.turn.totalMsEstimated, true);
  writeFileSync(join(root, "sessions", "sess-history.json"), JSON.stringify({
    sessionId: "sess-history", source: "stop", promptTs: now - 3200, ts: now - 2000,
  }));
  assert.deepEqual(await panelRead("sess-history"), {
    state: "unavailable",
    lastCompleted: Object.fromEntries(Object.entries(historyReading).filter(([key]) => key !== "contextUsagePercent")),
  });
  assert.deepEqual(await panelRead("sess-a"), {
    state: "complete", durationMs: null, effectiveTps: null, generationTps: null,
    ttftMs: 750, inputTokens: 200, cacheReadTokens: 50, cacheHitPercent: 25,
    outputTokens: 98, requests: 2, contextUsagePercent: undefined,
  });
  const shortNativeTurn = queryTurn("sess-a", { composer: true }).turn;
  assert.equal(shortNativeTurn.totalOutput, 98);
  assert.equal(shortNativeTurn.tokPerSec, null);
  const openedBeforeHistory = current.opened.length;
  const readHistory = (sessionId) => panel.tools.session_history.run({}, { view: { sessionId } });
  assert.equal(panel.tools.open_dashboard, undefined);
  assert.deepEqual(await readHistory(undefined), { state: "unbound" });
  assert.deepEqual(await readHistory("unknown-session"), { state: "empty" });
  addRequest.run("sess-no-rate", 5, now - 1000, now - 1000, 200, "turn-short");
  db.prepare("UPDATE model_usage SET reasoning_tokens = 2 WHERE session_id = ?").run("sess-no-rate");
  assert.deepEqual(await readHistory("sess-no-rate"), {
    state: "complete", requests: 1, tokens: 7, avg: null, max: null, rates: [],
  });
  const history = await readHistory("sess-a");
  assert.ok(history.requests > 0);
  assert.ok(history.avg > 0);
  assert.ok(Number.isFinite(history.tokens) && history.tokens > 0);
  assert.ok(Number.isFinite(history.max) && history.max >= history.avg);
  assert.ok(history.rates.length && history.rates.every(rate => Number.isFinite(rate) && rate > 0));
  assert.deepEqual(Object.keys(history).sort(), ["avg", "max", "rates", "requests", "state", "tokens"]);
  assert.equal(current.opened.length, openedBeforeHistory);
  const stateFile = join(root, "sessions", "sess-a.json");
  const promptTs = now - 1800;
  writeFileSync(stateFile, JSON.stringify({
    sessionId: "sess-a", ts: promptTs, promptTs, source: "prompt-submit",
    priorStop: { submittedAt: now - 6200, ts: now - 4800 },
  }));
  addMessage.run("sess-a", JSON.stringify({ role: "user" }));
  const streamClock = t.mock.method(Date, "now", () => now - 1600);
  try {
    await current.generate("sess-a", "streaming", 42.1, "request-1");
  } finally {
    streamClock.mock.restore();
  }
  assert.equal((await panelRead("sess-a")).state, "running");
  assert.equal(current.display.get("sess-a"), "42.1 tok/s");
  assert.match(current.tooltips.get("sess-a"), /^42\.1 tok\/s · 流式估算/);
  assert.match(current.tooltips.get("sess-a"), /会话 2 轮 · 本轮等待请求完成/);
  assert.doesNotMatch(current.tooltips.get("sess-a"), /输出 98 tok/);
  addRequest.run("sess-a", 1700, now - 1600, now - 1400, 200, "turn-2");
  setLogicalId.run("native-1", "sess-a", now - 1400);
  await current.generate("sess-a", "final", 39.8, "request-1");
  assert.match(current.tooltips.get("sess-a"), /总用时 ≈0\.4 秒/);
  const beforeStop = await dashboard.tools.sessions.run({}, { view: { sessionId: "sess-a" } });
  assert.equal(beforeStop.focusedSession.turn.totalMs, 400);
  assert.equal(beforeStop.focusedSession.turn.totalMsEstimated, true);
  writeFileSync(stateFile, JSON.stringify({
    ...readSessionState("sess-a"), submittedAt: promptTs, promptTs: undefined, ts: now - 100, source: "stop",
  }));
  const pending = await panelRead("sess-a");
  assert.equal(pending.state, "unavailable");
  assert.equal(pending.outputTokens, undefined);
  assert.equal(pending.effectiveTps, undefined);
  assert.equal(pending.lastCompleted.outputTokens, 98);
  assert.equal(pending.lastCompleted.durationMs, 1400);
  addTurnUsage.run("sess-a", "turn-2", 1720, 200, null, 900, 2, now - 200);
  db.prepare("UPDATE turn_usage SET reasoning_tokens = NULL WHERE session_id = ? AND turn_id = ?")
    .run("sess-a", "turn-2");
  const aggregateFirst = await panelRead("sess-a");
  assert.equal(aggregateFirst.state, "complete");
  assert.equal(aggregateFirst.outputTokens, 1720);
  assert.equal(aggregateFirst.requests, 2);
  assert.equal(aggregateFirst.durationMs, null);
  assert.equal(aggregateFirst.effectiveTps, null);
  assert.equal(aggregateFirst.generationTps, null);
  assert.equal(queryTurn("sess-a", { composer: true }).turn.totalMsEstimated, true);
  addRequest.run("sess-a", 20, now - 540, now - 340, 100, "turn-2");
  setLogicalId.run("native-1", "sess-a", now - 340);
  assert.equal((await panelRead("sess-a")).generationTps, null);
  for (let attempt = 0; attempt < 100 && !current.tooltips.get("sess-a").includes("首字 0.9 秒"); attempt++) {
    await delay(25);
  }
  assert.match(current.tooltips.get("sess-a"), /本轮 2 段.*\n首字 0\.9 秒 · 总用时 ≈1\.5 秒/);
  assert.doesNotMatch(current.tooltips.get("sess-a"), /缓存命中/);
  const duplicateHistory = await dashboard.tools.sessions.run({}, { view: { sessionId: "sess-a" } });
  assert.equal(duplicateHistory.focusedSession.turn.totalMs, 1460);
  assert.equal(duplicateHistory.focusedSession.turn.totalMsEstimated, true);
  assert.equal(duplicateHistory.focusedSession.turn.totalOutput, 1720);
  assert.equal(duplicateHistory.focusedSession.turn.totalReasoning, null);
  assert.equal(duplicateHistory.focusedSession.turn.ttftMs, 900);
  assert.equal(duplicateHistory.focusedSession.turn.genMs, 0);
  assert.equal(duplicateHistory.focusedSession.turn.tokPerSec, null);
  setLogicalId.run("native-2", "sess-a", now - 340);
  db.prepare("UPDATE turn_usage SET input_tokens = 201 WHERE session_id = ? AND turn_id = ?").run("sess-a", "turn-2");
  assert.equal(queryTurn("sess-a", { composer: true }).turn.totalMsEstimated, true);
  db.prepare("UPDATE turn_usage SET input_tokens = 200 WHERE session_id = ? AND turn_id = ?").run("sess-a", "turn-2");
  db.prepare("UPDATE turn_usage SET output_tokens = 1721 WHERE session_id = ? AND turn_id = ?").run("sess-a", "turn-2");
  const inconsistent = await panelRead("sess-a");
  assert.equal(inconsistent.outputTokens, 1721);
  assert.equal(inconsistent.generationTps, null);
  db.prepare("UPDATE turn_usage SET output_tokens = 1720 WHERE session_id = ? AND turn_id = ?").run("sess-a", "turn-2");
  const measured = await panelRead("sess-a");
  assert.equal(measured.state, "complete");
  assert.equal(measured.durationMs, 1700);
  assert.equal(measured.effectiveTps, 1011.8);
  assert.equal(measured.outputTokens, 1720);
  assert.equal(measured.requests, 2);
  assert.equal(measured.generationTps, 4300);
  for (let attempt = 0; attempt < 100 && !current.tooltips.get("sess-a").includes("总用时 1.7 秒"); attempt++) {
    await delay(25);
  }
  assert.match(current.tooltips.get("sess-a"), /本轮 2 段.*\n.*总用时 1\.7 秒/);
  const afterStop = await dashboard.tools.sessions.run({}, { view: { sessionId: "sess-a" } });
  assert.equal(afterStop.focusedSession.turn.requests, 2);
  assert.equal(afterStop.focusedSession.turn.totalMs, 1700);
  assert.equal(afterStop.focusedSession.turn.totalMsEstimated, false);
  assert.equal(afterStop.focusedSession.turn.ttftMs, 900);
  assert.equal(afterStop.focusedSession.turn.tokPerSec, 4300);
  const sessionStart = fileURLToPath(new URL("../plugins/zcode/hooks/session-start.mjs", import.meta.url));
  execFileSync(process.execPath, [sessionStart], { input: JSON.stringify({ session_id: "sess-a" }) });
  assert.deepEqual(readSessionState("sess-a").priorStop, { submittedAt: promptTs, ts: now - 100 });
  assert.deepEqual(await panelRead("sess-a"), measured);
  addTurnUsage.run("sess-a", "turn-without-stop", 80, 120, 30, 200, 1, now - 50);
  execFileSync(process.execPath, [sessionStart], { input: JSON.stringify({ session_id: "sess-a" }) });
  const startup = await load("3.19.0", "sess-a");
  const startupTool = startup.views.get("session-performance").tools.session_performance;
  const startupReading = await startupTool.run({}, { view: { sessionId: "sess-a" } });
  assert.equal(startupReading.state, "complete");
  assert.equal(startupReading.outputTokens, 80);
  assert.equal(startupReading.durationMs, null);
  assert.equal(startupReading.effectiveTps, null);
  const startupTurn = (await startup.views.get("session-performance").tools.sessions.run({}, {
    view: { sessionId: "sess-a" },
  })).focusedSession.turn;
  assert.equal(startupTurn.totalOutput, 80);
  assert.equal(startupTurn.completedAt, now - 50);
  assert.equal(startupTurn.tokPerSec, null);
  db.prepare("DELETE FROM turn_usage WHERE session_id = ? AND turn_id = ?").run("sess-a", "turn-without-stop");

  const stopHook = fileURLToPath(new URL("../plugins/zcode/hooks/stop.mjs", import.meta.url));
  const submitHook = fileURLToPath(new URL("../plugins/zcode/hooks/prompt-submit.mjs", import.meta.url));
  function runHookAt(hook, ts, sessionId, cwd = root) {
    const clock = "data:text/javascript," + encodeURIComponent("Date.now = () => " + ts);
    execFileSync(process.execPath, ["--import", clock, hook], {
      input: JSON.stringify({ session_id: sessionId, cwd }),
    });
  }
  async function streamAt(ts, sessionId, requestId) {
    const clock = t.mock.method(Date, "now", () => ts);
    try {
      await current.generate(sessionId, "streaming", 40, requestId);
    } finally {
      clock.mock.restore();
    }
  }
  for (const sessionId of ["sess-missing-submit", "sess-startup-final-only", "sess-measured-submit"]) {
    const hasSubmit = sessionId === "sess-measured-submit";
    if (!hasSubmit) {
      addTurnUsage.run(sessionId, "before-start", 25, 100, 0, 200, 1, now - 1_206_000);
    }
    runHookAt(sessionStart, now - 1_205_000, sessionId);
    if (hasSubmit) runHookAt(submitHook, now - 5000, sessionId);
    addRequest.run(sessionId, 80, now - 4000, now - 1000, 200, "idle-turn");
    setLogicalId.run("idle-request", sessionId, now - 1000);
    addTurnUsage.run(sessionId, "idle-turn", 80, 100, 0, 200, 1, now - 600);
    if (sessionId === "sess-missing-submit") {
      const observed = t.mock.method(Date, "now", () => now - 500);
      try {
        await current.generate(sessionId, "streaming", null, "new-after-startup");
      } finally {
        observed.mock.restore();
      }
      const runningAfterStartup = await panelRead(sessionId);
      assert.equal(runningAfterStartup.state, "running");
      assert.equal(runningAfterStartup.lastCompleted.outputTokens, 80);
      await current.generate(sessionId, "final", null, "new-after-startup");
      assert.deepEqual(await panelRead(sessionId), runningAfterStartup);
    } else if (!hasSubmit) {
      await current.generate(sessionId, "final", null, "callback-idle");
      const warmAfterFinal = await panelRead(sessionId);
      assert.equal(warmAfterFinal.state, "complete");
      assert.equal(warmAfterFinal.outputTokens, 80);
      assert.equal(warmAfterFinal.durationMs, null);
      assert.equal(warmAfterFinal.lastCompleted, undefined);
      const coldAfterFinal = (await load("3.19.0", sessionId)).views.get("session-performance").tools.session_performance;
      assert.deepEqual(await coldAfterFinal.run({}, { view: { sessionId } }), warmAfterFinal);
    }
    runHookAt(stopHook, now, sessionId);
  }
  const missingSubmitCurrent = queryTurn("sess-missing-submit", { current: true });
  assert.equal(missingSubmitCurrent.turn, null);
  assert.equal(missingSubmitCurrent.noCurrentTurnData, true);
  const noSubmitEstimate = queryTurn("sess-missing-submit").turn;
  assert.equal(noSubmitEstimate.totalMs, 3200);
  assert.equal(noSubmitEstimate.totalMsEstimated, true);
  const noSubmit = await panelRead("sess-missing-submit");
  assert.equal(noSubmit.state, "unavailable");
  assert.equal(noSubmit.lastCompleted.outputTokens, 80);
  await current.generate("sess-missing-submit", "final", null, "second-final");
  await delay(2400);
  assert.deepEqual(await panelRead("sess-missing-submit"), noSubmit);
  await current.switchTo("sess-missing-submit");
  const missingSubmitHistory = async () => (await dashboard.tools.sessions.run({}, {
    view: { sessionId: "sess-missing-submit" },
  })).focusedSession.turn;
  assert.equal(await missingSubmitHistory(), null);
  addTurnUsage.run("sess-missing-submit", "late-after-stop", 180, 100, 0, 300, 1, now - 100);
  const lateNativeTurn = await missingSubmitHistory();
  assert.equal(lateNativeTurn.totalOutput, 180);
  assert.equal(lateNativeTurn.completedAt, now - 100);
  assert.equal(lateNativeTurn.tokPerSec, null);
  assert.equal(lateNativeTurn.totalMs, null);
  assert.equal((await panelRead("sess-missing-submit")).outputTokens, 180);
  await current.switchTo("sess-missing-submit");
  assert.match(current.tooltips.get("sess-missing-submit"), /首字 0\.3 秒/);

  const timedAggregateSid = "sess-timed-native-only";
  runHookAt(sessionStart, now - 3000, timedAggregateSid);
  const observedClock = t.mock.method(Date, "now", () => now - 1000);
  try {
    await current.generate(timedAggregateSid, "streaming", null, "timed-new-request");
  } finally {
    observedClock.mock.restore();
  }
  await current.generate(timedAggregateSid, "final", null, "timed-new-request");
  runHookAt(submitHook, now - 1500, timedAggregateSid);
  runHookAt(stopHook, now, timedAggregateSid);
  assert.deepEqual(await panelRead(timedAggregateSid), { state: "unavailable" });
  addTurnUsage.run(timedAggregateSid, "timed-native-turn", 70, 42, 0, 200, 1, now - 400);
  db.prepare("UPDATE turn_usage SET started_at = ? WHERE session_id = ?").run(now - 1200, timedAggregateSid);
  const timedHistory = (await dashboard.tools.sessions.run({}, { view: { sessionId: timedAggregateSid } })).focusedSession;
  assert.equal(timedHistory.turn.totalOutput, 70);
  assert.equal(timedHistory.turn.totalMs, 1500);
  assert.equal(timedHistory.turn.totalMsEstimated, false);
  assert.equal(timedHistory.turn.tokPerSec, null);
  assert.equal((await panelRead(timedAggregateSid)).durationMs, 1500);
  addRequest.run(timedAggregateSid, 70, now - 1000, now - 600, 100, "timed-native-turn");
  await current.switchTo(timedAggregateSid);
  assert.match(current.tooltips.get(timedAggregateSid), /总用时 1\.5 秒/);
  const timedAfterDetail = (await dashboard.tools.sessions.run({}, {
    view: { sessionId: timedAggregateSid },
  })).focusedSession.turn;
  assert.equal(timedAfterDetail.totalMs, 1500);
  assert.equal(timedAfterDetail.totalMsEstimated, false);
  assert.equal((await panelRead(timedAggregateSid)).durationMs, 1500);
  runHookAt(stopHook, now + 900, "sess-measured-submit");
  const actualSubmit = await panelRead("sess-measured-submit");
  assert.equal(actualSubmit.state, "complete");
  assert.equal(actualSubmit.outputTokens, 80);
  assert.equal(actualSubmit.durationMs, 5000);
  assert.equal(actualSubmit.effectiveTps, 16);
  const exact = queryTurn("sess-measured-submit", { composer: true }).turn;
  assert.equal(exact.totalMs, 5000);
  assert.equal(exact.totalMsEstimated, false);
  await current.generate("sess-measured-submit", "final", 62, "callback-after-own-stop");
  assert.match(current.tooltips.get("sess-measured-submit"), /最近一轮 1 段.*\n.*总用时 5\.0 秒/);
  assert.deepEqual(await panelRead("sess-measured-submit"), actualSubmit);
  const ownStopHistory = (await dashboard.tools.sessions.run({}, {
    view: { sessionId: "sess-measured-submit" },
  })).focusedSession;
  assert.equal(ownStopHistory.turnCurrent, false);
  assert.equal(ownStopHistory.turn.totalOutput, 80);
  assert.equal(ownStopHistory.turn.totalMsEstimated, false);

  const finalOnlySid = "sess-final-only";
  runHookAt(submitHook, now - 6000, finalOnlySid);
  addRequest.run(finalOnlySid, 40, now - 5600, now - 5000, 100, "final-a");
  setLogicalId.run("native-final-a", finalOnlySid, now - 5000);
  addTurnUsage.run(finalOnlySid, "final-a", 40, 100, 0, 100, 1, now - 4800);
  db.prepare("UPDATE turn_usage SET started_at = ? WHERE session_id = ? AND turn_id = ?")
    .run(now - 5900, finalOnlySid, "final-a");
  runHookAt(stopHook, now - 4500, finalOnlySid);
  const completedA = await panelRead(finalOnlySid);
  assert.equal(completedA.durationMs, 1500);
  await current.generate(finalOnlySid, "final", 40, "callback-b");
  assert.match(current.tooltips.get(finalOnlySid), /最近一轮 1 段.*\n.*总用时 1\.5 秒/);
  const finalHistory = async () =>
    (await dashboard.tools.sessions.run({}, { view: { sessionId: finalOnlySid } })).focusedSession;
  const previousFinal = await finalHistory();
  assert.equal(previousFinal.turnCurrent, false);
  assert.equal(previousFinal.turn.totalOutput, 40);
  assert.deepEqual(await panelRead(finalOnlySid), completedA);

  addRequest.run(finalOnlySid, 100, now - 1800, now - 1000, 200, "final-b");
  setLogicalId.run("native-final-b", finalOnlySid, now - 1000);
  addTurnUsage.run(finalOnlySid, "final-b", 100, 100, 0, 200, 1, now - 800);
  const newFinal = await panelRead(finalOnlySid);
  assert.equal(newFinal.state, "complete");
  assert.equal(newFinal.outputTokens, 100);
  assert.equal(newFinal.durationMs, null);
  for (let attempt = 0; attempt < 100 && !current.tooltips.get(finalOnlySid).includes("≈1.0 秒"); attempt++) {
    await delay(25);
  }
  assert.match(current.tooltips.get(finalOnlySid), /最近一轮 1 段.*\n.*总用时 ≈1\.0 秒/);
  const settledFinal = await finalHistory();
  assert.equal(settledFinal.turnCurrent, false);
  assert.equal(settledFinal.turn.totalOutput, 100);
  assert.equal(settledFinal.turn.totalMsEstimated, true);

  const overlappingObservedSid = "sess-overlapping-observed";
  runHookAt(sessionStart, now - 10_000, overlappingObservedSid);
  await streamAt(now - 8000, overlappingObservedSid, "overlapping-observed-a");
  addRequest.run(overlappingObservedSid, 20, now - 7800, now - 4100, 100, "overlapping-native-a");
  setLogicalId.run("overlapping-request-a", overlappingObservedSid, now - 4100);
  addTurnUsage.run(overlappingObservedSid, "overlapping-native-a", 20, 100, 0, 100, 1, now - 4000);
  db.prepare("UPDATE turn_usage SET started_at = ? WHERE session_id = ? AND turn_id = ?")
    .run(now - 8100, overlappingObservedSid, "overlapping-native-a");
  await current.generate(overlappingObservedSid, "final", 5, "overlapping-observed-a");
  assert.equal((await panelRead(overlappingObservedSid)).outputTokens, 20);
  await streamAt(now - 6200, overlappingObservedSid, "overlapping-observed-b");
  addRequest.run(overlappingObservedSid, 77, now - 6100, now - 5300, 100, "overlapping-native-b");
  setLogicalId.run("overlapping-request-b", overlappingObservedSid, now - 5300);
  addTurnUsage.run(overlappingObservedSid, "overlapping-native-b", 77, 100, 0, 100, 1, now - 5200);
  addTurnUsage.run(overlappingObservedSid, "ambiguous-late-turn", 99, 100, 0, 100, 1, now - 3800);
  await current.generate(overlappingObservedSid, "final", 96, "overlapping-observed-b");
  assert.match(current.tooltips.get(overlappingObservedSid), /总用时 ≈0\.9 秒/);
  for (let read = 0; read < 2; read++) {
    const completed = await panelRead(overlappingObservedSid);
    assert.equal(completed.state, "complete");
    assert.equal(completed.outputTokens, 77);
    assert.equal(completed.durationMs, null);
    const history = (await dashboard.tools.sessions.run({}, { view: { sessionId: overlappingObservedSid } })).focusedSession;
    assert.equal(history.turn.totalOutput, 77);
    assert.equal(history.turn.completedAt, now - 5200);
  }

  const multiSid = "sess-observed-multi";
  runHookAt(sessionStart, now - 10_000, multiSid);
  addTurnUsage.run(multiSid, "observed-prior", 25, 100, 0, 100, 1, now - 8500);
  await streamAt(now - 8000, multiSid, "observed-segment-a");
  addRequest.run(multiSid, 90, now - 7800, now - 7100, 100, "observed-multi-turn");
  setLogicalId.run("native-segment-a", multiSid, now - 7100);
  await current.generate(multiSid, "final", 40, "observed-segment-a");
  await streamAt(now - 6500, multiSid, "observed-segment-b");
  assert.match(current.tooltips.get(multiSid), /本轮已记录 1 段/);
  const multiHistory = async () =>
    (await dashboard.tools.sessions.run({}, { view: { sessionId: multiSid } })).focusedSession;
  const partialMulti = await multiHistory();
  assert.equal(partialMulti.turnCurrent, true);
  assert.equal(partialMulti.turn.totalOutput, 90);
  assert.equal(partialMulti.turn.requestDerived, true);
  const runningMulti = await panelRead(multiSid);
  assert.equal(runningMulti.state, "running");
  assert.equal(runningMulti.lastCompleted.outputTokens, 25);
  addRequest.run(multiSid, 60, now - 6200, now - 5200, 100, "observed-multi-turn");
  setLogicalId.run("native-segment-b", multiSid, now - 5200);
  await current.generate(multiSid, "final", 60, "observed-segment-b");
  await streamAt(now - 4800, multiSid, "observed-next-request");
  addRequest.run(multiSid, 110, now - 4650, now - 4350, 100, "observed-next-turn");
  setLogicalId.run("native-next-segment-a", multiSid, now - 4350);
  await current.generate(multiSid, "final", 60, "observed-next-request");
  addTurnUsage.run(multiSid, "observed-multi-turn", 150, 200, 0, 100, 2, now - 5000);
  await streamAt(now - 4200, multiSid, "observed-next-segment-b");
  assert.match(current.tooltips.get(multiSid), /本轮已记录 1 段/);
  assert.equal((await multiHistory()).turn.totalOutput, 110);
  const runningNext = await panelRead(multiSid);
  assert.equal(runningNext.state, "running");
  assert.equal(runningNext.lastCompleted.outputTokens, 150);
  await current.generate(multiSid, "final", 60, "observed-next-segment-b");
  addTurnUsage.run(multiSid, "observed-next-turn", 110, 100, 0, 100, 1, now - 3500);
  await streamAt(now - 3000, multiSid, "observed-third-request");
  assert.match(current.tooltips.get(multiSid), /本轮等待请求完成/);
  assert.equal((await multiHistory()).turn, null);
  assert.equal((await panelRead(multiSid)).lastCompleted.outputTokens, 110);

  for (const status of ["cancelled", "error"]) {
    const canceledSid = `sess-observed-${status}`;
    runHookAt(sessionStart, now - 10_000, canceledSid);
    addTurnUsage.run(canceledSid, "cancel-prior", 25, 100, 0, 100, 1, now - 8500);
    await streamAt(now - 8000, canceledSid, "cancel-request");
    addRequest.run(canceledSid, 55, now - 7800, now - 7100, 100, "cancel-turn");
    await current.generate(canceledSid, "final", 55, "cancel-request");
    assert.equal((await panelRead(canceledSid)).state, "running");
    db.prepare("INSERT INTO turn_usage (session_id, turn_id, status, started_at, completed_at) VALUES (?, ?, ?, ?, ?)")
      .run(canceledSid, "cancel-turn", status, now - 8050, now - 6900);
    await current.switchTo(canceledSid);
    assert.match(current.tooltips.get(canceledSid), /最近一轮已记录 1 段/);
    const interruptedHistory = (await dashboard.tools.sessions.run({}, { view: { sessionId: canceledSid } })).focusedSession;
    assert.equal(interruptedHistory.turnCurrent, false);
    assert.equal(interruptedHistory.turn.completedAt, null);
    assert.equal(interruptedHistory.turn.totalOutput, 55);
    assert.equal(interruptedHistory.turn.totalMsEstimated, true);
    if (status === "cancelled") {
      const interrupted = await panelRead(canceledSid);
      assert.equal(interrupted.state, "interrupted");
      assert.equal(interrupted.lastCompleted.outputTokens, 25);
      assert.deepEqual(await panelRead(canceledSid), interrupted);
      runHookAt(submitHook, now - 8200, canceledSid);
      runHookAt(stopHook, now - 6700, canceledSid);
    }
    await streamAt(now - 6300, canceledSid, "after-cancel-request");
    assert.match(current.tooltips.get(canceledSid), /本轮等待请求完成/);
    const afterCancellation = await panelRead(canceledSid);
    assert.equal(afterCancellation.state, "running");
    assert.equal(afterCancellation.lastCompleted.outputTokens, 25);
    assert.deepEqual(await panelRead("sess-b"), { state: "empty" });
    if (status === "cancelled") {
      addRequest.run(canceledSid, 64, now - 6000, now - 5600, 100, "after-cancel-turn");
      setLogicalId.run("native-after-cancel", canceledSid, now - 5600);
      addTurnUsage.run(canceledSid, "after-cancel-turn", 64, 100, 0, 100, 1, now - 5400);
      await current.generate(canceledSid, "final", 60, "after-cancel-request");
      for (let read = 0; read < 2; read++) {
        const completed = await panelRead(canceledSid);
        assert.equal(completed.state, "complete");
        assert.equal(completed.outputTokens, 64);
        const afterCancelHistory = (await dashboard.tools.sessions.run({}, { view: { sessionId: canceledSid } })).focusedSession;
        assert.equal(afterCancelHistory.turn.totalOutput, 64);
        assert.equal(afterCancelHistory.turn.completedAt, now - 5400);
      }
    }
  }

  const emptyInterruptedSid = "sess-interrupted-without-prior";
  runHookAt(submitHook, now - 4000, emptyInterruptedSid);
  db.prepare("INSERT INTO turn_usage (session_id, turn_id, status, started_at, completed_at) VALUES (?, ?, 'error', ?, ?)")
    .run(emptyInterruptedSid, "empty-error", now - 3900, now - 3600);
  runHookAt(stopHook, now - 3500, emptyInterruptedSid);
  assert.deepEqual(await panelRead(emptyInterruptedSid), { state: "interrupted" });
  const emptyInterruptedHistory = (await dashboard.tools.sessions.run({}, {
    view: { sessionId: emptyInterruptedSid },
  })).focusedSession;
  assert.equal(emptyInterruptedHistory?.turn ?? null, null);
  await current.switchTo(emptyInterruptedSid);
  assert.match(current.tooltips.get(emptyInterruptedSid), /暂无请求统计/);
  for (const status of ["cancelled", "completed"]) {
    const submittedSid = `sess-submitted-${status}`;
    addTurnUsage.run(submittedSid, "submitted-prior", 25, 100, 0, 100, 1, now - 8000);
    runHookAt(submitHook, now - 7000, submittedSid);
    await streamAt(now - 6700, submittedSid, "submitted-request");
    assert.equal((await panelRead(submittedSid)).state, "running");
    addRequest.run(submittedSid, 55, now - 6600, now - 6100, 100, "submitted-turn");
    setLogicalId.run("native-submitted-request", submittedSid, now - 6100);
    db.prepare("INSERT INTO turn_usage VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)")
      .run(submittedSid, "submitted-turn", status, 55, 100, 0, 100, 1, 0, now - 5900, now - 6750);
    await current.generate(submittedSid, "final", 50, "submitted-request");
    if (status === "completed") {
      addRequest.run(submittedSid, 999, now - 7300, now - 5650, 100, "overlapping-prior");
      addTurnUsage.run(submittedSid, "overlapping-prior", 999, 100, 0, 100, 1, now - 5600);
      db.prepare("UPDATE turn_usage SET started_at = ? WHERE session_id = ? AND turn_id = ?")
        .run(now - 7400, submittedSid, "overlapping-prior");
      await current.switchTo(submittedSid);
      assert.match(current.tooltips.get(submittedSid), /首字 0\.1 秒 · 总用时 ≈0\.6 秒/);
    }
    const beforeStop = await panelRead(submittedSid);
    const terminalHistory = (await dashboard.tools.sessions.run({}, { view: { sessionId: submittedSid } })).focusedSession;
    assert.equal(terminalHistory.turnCurrent, false);
    if (status === "cancelled") {
      assert.equal(beforeStop.state, "interrupted");
      assert.equal(beforeStop.lastCompleted.outputTokens, 25);
      assert.equal(terminalHistory.turn.completedAt, null);
    } else {
      assert.equal(beforeStop.state, "complete");
      assert.equal(beforeStop.outputTokens, 55);
      assert.equal(beforeStop.durationMs, null);
      assert.equal(terminalHistory.turn.completedAt, now - 5900);
    }
    runHookAt(stopHook, now - 5500, submittedSid);
    const afterStop = await panelRead(submittedSid);
    if (status === "cancelled") {
      assert.deepEqual(afterStop, beforeStop);
    } else {
      assert.equal(afterStop.outputTokens, 55);
      assert.equal(afterStop.durationMs, 1500);
      const reopened = await load("3.19.0", submittedSid);
      const reopenedPanel = reopened.views.get("session-performance").tools.session_performance;
      assert.deepEqual(await reopenedPanel.run({}, { view: { sessionId: submittedSid } }), afterStop);
      const stoppedHistory = (await dashboard.tools.sessions.run({}, { view: { sessionId: submittedSid } })).focusedSession;
      assert.equal(stoppedHistory.turn.totalOutput, 55);
      assert.equal(stoppedHistory.turn.totalMs, 1500);
    }
    runHookAt(submitHook, now - 5000, submittedSid);
    db.prepare("INSERT INTO turn_usage (session_id, turn_id, status, started_at, completed_at) VALUES (?, ?, ?, ?, ?)")
      .run(submittedSid, "late-prior", "cancelled", now - 5200, now - 4900);
    await streamAt(now - 4800, submittedSid, "submitted-next-request");
    const nextPanel = await panelRead(submittedSid);
    assert.equal(nextPanel.state, "running");
    assert.equal(nextPanel.lastCompleted.outputTokens, status === "cancelled" ? 25 : 55);
  }

  const attributedSid = "sess-attributed-submit";
  runHookAt(submitHook, now - 7000, attributedSid);
  await streamAt(now - 6700, attributedSid, "submitted-request");
  addRequest.run(attributedSid, 55, now - 6600, now - 6100, 100, "submitted-turn");
  setLogicalId.run("native-submitted-request", attributedSid, now - 6100);
  db.prepare("INSERT INTO turn_usage VALUES (?, ?, 'completed', ?, ?, ?, ?, ?, ?, ?, ?)")
    .run(attributedSid, "submitted-turn", 55, 100, 0, 100, 1, 0, now - 5900, now - 6750);
  addRequest.run(attributedSid, 10, now - 6100, now - 5800, 100, "partial-late-segment");
  setLogicalId.run("partial-late-request", attributedSid, now - 5800);
  addTurnUsage.run(attributedSid, "partial-late-segment", 300, 200, 0, 100, 2, now - 5700);
  assert.equal((await panelRead(attributedSid)).outputTokens, 55);
  addRequest.run(attributedSid, 95, null, now - 5580, null, "unattributed-prior");
  setLogicalId.run("unattributed-prior-request", attributedSid, now - 5580);
  addTurnUsage.run(attributedSid, "unattributed-prior", 95, 100, 0, null, 1, now - 5550);
  assert.equal(queryTurn(attributedSid, { composer: true, current: true }).turn.totalOutput, 55);
  runHookAt(stopHook, now - 5500, attributedSid);
  await current.generate(attributedSid, "final", 50, "submitted-request");
  assert.match(current.tooltips.get(attributedSid), /首字 0\.1 秒 · 总用时 1\.5 秒/);
  const attributedPanel = await panelRead(attributedSid);
  assert.equal(attributedPanel.outputTokens, 55);
  assert.equal(attributedPanel.durationMs, 1500);
  const attributedHistory = (await dashboard.tools.sessions.run({}, {
    view: { sessionId: attributedSid },
  })).focusedSession;
  assert.equal(attributedHistory.turn.totalOutput, 55);

  const legacyCompletionSid = "sess-legacy-completion-order";
  for (let i = 0; i < 128; i++) {
    addTurnUsage.run(legacyCompletionSid, `legacy-earlier-${i}`, 23, 100, 0, null, 1, now - 9000 - i);
  }
  addTurnUsage.run(legacyCompletionSid, "legacy-latest", 91, 100, 0, null, 1, now - 8500);
  async function legacyPanelCandidates(expectedOutput) {
    const queries = [];
    const reads = ["all", "get", "iterate"].map(method => {
      const execute = StatementSync.prototype[method];
      return t.mock.method(StatementSync.prototype, method, function (...args) {
        if (/\bFROM turn_usage\b/i.test(this.sourceSQL)) queries.push([this.sourceSQL, args]);
        return execute.apply(this, args);
      });
    });
    try {
      assert.equal((await panelRead(legacyCompletionSid)).outputTokens, expectedOutput);
    } finally {
      for (const read of reads) read.mock.restore();
    }
    return queries.map(([sql, args]) => db.prepare(sql).all(...args).map(row => row.turn_id));
  }
  assert.deepEqual(await legacyPanelCandidates(91), [["legacy-latest"], []]);
  const unbounded = db.prepare("SELECT turn_id FROM turn_usage WHERE session_id = ? ORDER BY completed_at DESC");
  assert.equal(unbounded.all(legacyCompletionSid).length, 129);
  const legacyCompletion = (await dashboard.tools.sessions.run({}, {
    view: { sessionId: legacyCompletionSid },
  })).focusedSession;
  assert.equal(legacyCompletion.turn.totalOutput, 91);
  assert.equal(legacyCompletion.turn.totalMs, null);
  addTurnUsage.run(legacyCompletionSid, "verified-tie", 73, 100, 0, null, 1, now - 8500);
  db.prepare("UPDATE turn_usage SET started_at = ? WHERE session_id = ? AND turn_id = ?")
    .run(now - 8600, legacyCompletionSid, "verified-tie");
  assert.deepEqual((await legacyPanelCandidates(73)).map(ids => ids.length), [1, 1, 0]);
  const addLegacyTurn = db.prepare(
    "INSERT INTO turn_usage VALUES (?, ?, 'completed', ?, 100, 0, NULL, 1, 0, ?, ?)"
  );
  for (const [order, lag] of [["without-peer", 0], ["peer-first", 0], ["peer-last", 0],
    ["peer-last", 1], ["peer-last", 200]]) {
    const sid = `sess-legacy-completion-tie-${order}-${lag}`;
    const verified = [
      ["attributed", 73, now - 10000, now - 13000],
      ["later-start", 42, now - 10500, now - 11000],
    ];
    const peer = ["ambiguous", 91, now - 10000 - lag, null];
    const turns = order === "peer-first" ? [peer, ...verified]
      : order === "peer-last" ? [...verified, peer] : verified;
    for (const turn of turns) addLegacyTurn.run(sid, ...turn);
    assert.equal((await panelRead(sid)).outputTokens, 42);
    assert.equal(queryTurn(sid, { composer: true }).turn.totalOutput, 42);
    assert.equal((await dashboard.tools.sessions.run({}, { view: { sessionId: sid } })).focusedSession.turn.totalOutput, 42);
  }

  const lateRequestSid = "sess-prior-request-after-submit";
  const legacyCli = fileURLToPath(new URL("../plugins/zcode/scripts/token-rate.mjs", import.meta.url));
  const firstTokenSid = "sess-prior-by-first-token";
  runHookAt(submitHook, now - 9500, firstTokenSid);
  addRequest.run(firstTokenSid, 23, now - 9200, now - 9000, 100, "previous-complete");
  addLegacyTurn.run(firstTokenSid, "previous-complete", 23, now - 8900, now - 9300);
  runHookAt(stopHook, now - 8750, firstTokenSid);
  runHookAt(submitHook, now - 7000, firstTokenSid);
  addRequest.run(firstTokenSid, 99, now - 7600, now - 5500, null, "prior-late-rollup");
  addTurnUsage.run(firstTokenSid, "prior-late-rollup", 99, 100, 0, null, 1, now - 5300);
  addRequest.run(firstTokenSid, 88, now - 7300, now - 5700, null, "prior-late-request");
  const firstTokenCurrent = () => JSON.parse(execFileSync(process.execPath, [legacyCli, "--turn", "--current", "--json"], {
    env: { ...process.env, ZCODE_SESSION_ID: firstTokenSid },
  }));
  const firstTokenHistory = async () => (await dashboard.tools.sessions.run({}, {
    view: { sessionId: firstTokenSid },
  })).focusedSession;
  await streamAt(now - 6800, firstTokenSid, "first-token-current-stream");
  assert.match(current.tooltips.get(firstTokenSid), /本轮等待请求完成/);
  assert.equal((await firstTokenHistory()).turn, null);
  assert.equal(firstTokenCurrent().noCurrentTurnData, true);
  const firstTokenRunning = await panelRead(firstTokenSid);
  assert.equal(firstTokenRunning.state, "running");
  assert.equal(firstTokenRunning.lastCompleted.outputTokens, 23);
  assert.equal(firstTokenRunning.lastCompleted.durationMs, 750);
  addRequest.run(firstTokenSid, 42, now - 6600, now - 6100, 100, "actual-current");
  assert.equal(firstTokenCurrent().turnId, "actual-current");
  addLegacyTurn.run(firstTokenSid, "actual-current", 42, now - 5900, now - 6700);
  runHookAt(stopHook, now - 5000, firstTokenSid);
  const firstTokenComplete = await panelRead(firstTokenSid);
  assert.equal(firstTokenComplete.outputTokens, 42);
  assert.equal(firstTokenComplete.durationMs, 2000);
  assert.equal((await firstTokenHistory()).turn.totalOutput, 42);
  assert.equal(firstTokenCurrent().turn.totalMs, 2000);
  const addRunning = db.prepare("INSERT INTO turn_usage (session_id, turn_id, status, started_at) VALUES (?, ?, 'running', ?)");
  const requestOnlyPriorSid = "sess-request-only-prior";
  addRequest.run(requestOnlyPriorSid, 98, now - 9700, now - 9200, null, "prior-request-group");
  addRequest.run(requestOnlyPriorSid, 42, now - 9500, now - 9310, 100, "newer-native");
  addLegacyTurn.run(requestOnlyPriorSid, "newer-native", 42, now - 9300, now - 9600);
  for (const runningRollup of [false, true]) {
    if (runningRollup) addRunning.run(requestOnlyPriorSid, "prior-request-group", null);
    assert.equal((await panelRead(requestOnlyPriorSid)).outputTokens, 42);
    assert.equal(queryTurn(requestOnlyPriorSid, { composer: true }).turnId, "newer-native");
    const requestOnlyHistory = (await dashboard.tools.sessions.run({}, {
      view: { sessionId: requestOnlyPriorSid },
    })).focusedSession;
    assert.equal(requestOnlyHistory.turn.totalOutput, 42);
  }
  const lateRollupSid = "sess-late-incomplete-rollup";
  addRequest.run(lateRollupSid, 30, null, now - 9700, null, "earlier-turn");
  addTurnUsage.run(lateRollupSid, "earlier-turn", 91, 200, 0, null, 2, now - 8800);
  const unmatchedEarlier = await panelRead(lateRollupSid);
  assert.equal(unmatchedEarlier.outputTokens, 91);
  assert.equal(unmatchedEarlier.durationMs, null);
  const startEvidence = queryTurn(lateRollupSid, { workbench: { preferStarted: true } }).turn;
  assert.equal(startEvidence.startedAt, null);
  addRequest.run(lateRollupSid, 42, now - 9100, now - 9050, 100, "later-turn");
  addLegacyTurn.run(lateRollupSid, "later-turn", 42, now - 9000, now - 9200);
  assert.equal((await panelRead(lateRollupSid)).outputTokens, 42);
  assert.equal(queryTurn(lateRollupSid, { composer: true }).turnId, "later-turn");
  assert.equal((await dashboard.tools.sessions.run({}, { view: { sessionId: lateRollupSid } })).focusedSession.turn.totalOutput, 42);
  const setLaterStatus = db.prepare("UPDATE turn_usage SET status = ? WHERE session_id = ? AND turn_id = ?");
  setLaterStatus.run("running", lateRollupSid, "later-turn");
  assert.equal(queryTurn(lateRollupSid, { composer: true }).turnId, "later-turn");
  setLaterStatus.run("completed", lateRollupSid, "later-turn");
  addRequest.run(lateRollupSid, 20, null, now - 8900, null, "earlier-turn");
  assert.equal(queryTurn(lateRollupSid, { composer: true }).turnId, "later-turn");
  const measuredSid = "sess-measured-submit";
  addLegacyTurn.run(measuredSid, "late-older-rollup", 999, now + 1000, now - 7000);
  const measuredHistory = queryTurn(measuredSid);
  assert.equal(measuredHistory.turnId, "idle-turn");
  assert.equal(measuredHistory.turn.totalOutput, 80);
  assert.equal(measuredHistory.turn.totalMs, 5000);
  assert.equal(measuredHistory.turn.totalMsEstimated, false);
  const measuredCli = JSON.parse(execFileSync(process.execPath, [legacyCli, "--turn", "--json"], {
    env: { ...process.env, ZCODE_SESSION_ID: measuredSid },
  }));
  assert.equal(measuredCli.turnId, "idle-turn");
  assert.equal(measuredCli.turn.totalMs, 5000);
  assert.equal(measuredCli.turn.totalMsEstimated, false);
  db.prepare("DELETE FROM turn_usage WHERE session_id = ? AND turn_id = ?").run(measuredSid, "late-older-rollup");
  const scopedTimingSid = "sess-measured-auxiliary-overlap";
  runHookAt(submitHook, now - 8000, scopedTimingSid);
  addRequest.run(scopedTimingSid, 70, now - 7700, now - 7300, 100, "main-timed");
  addLegacyTurn.run(scopedTimingSid, "main-timed", 70, now - 7200, now - 7800);
  addRequest.run(scopedTimingSid, 5, now - 8100, now - 7900, 100, "competing-turn");
  runHookAt(stopHook, now - 7000, scopedTimingSid);
  const setRequestSource = db.prepare("UPDATE model_usage SET query_source = ? WHERE session_id = ? AND turn_id = ?");
  for (const [source, durationMs] of [["auxiliary", 1000], ["main_turn", null]]) {
    setRequestSource.run(source, scopedTimingSid, "competing-turn");
    const scopedPanel = await panelRead(scopedTimingSid);
    assert.equal(scopedPanel.outputTokens, 70);
    assert.equal(scopedPanel.durationMs, durationMs);
    assert.equal(scopedPanel.effectiveTps, durationMs == null ? null : 70);
    const scopedHistory = queryTurn(scopedTimingSid, { composer: true }).turn;
    const scopedCli = JSON.parse(execFileSync(process.execPath, [legacyCli, "--turn", "--json"], {
      env: { ...process.env, ZCODE_SESSION_ID: scopedTimingSid },
    })).turn;
    for (const turn of [scopedHistory, scopedCli]) {
      assert.equal(turn.totalMs, durationMs ?? 500);
      assert.equal(turn.totalMsEstimated, durationMs == null);
    }
  }
  const scopedHistorySid = "sess-main-history-with-late-auxiliary";
  addRequest.run(scopedHistorySid, 70, now - 7700, now - 7300, 100, "completed-main");
  addRequest.run(scopedHistorySid, 90, now - 6900, now - 6500, 100, "late-auxiliary");
  setRequestSource.run("auxiliary", scopedHistorySid, "late-auxiliary");
  const alternateSid = "sess-scoped-alternate-turns";
  runHookAt(submitHook, now - 7000, alternateSid);
  addRequest.run(alternateSid, 100, now - 7500, now - 4800, null, "previous");
  addRequest.run(alternateSid, 42, now - 6200, now - 5200, 100, "latest-main");
  addRequest.run(alternateSid, 13, now - 6300, now - 5600, 100, "earlier-main");
  addRequest.run(alternateSid, 98, now - 5500, now - 5000, 100, "earlier-main");
  db.prepare("UPDATE model_usage SET query_source = 'auxiliary' WHERE session_id = ? AND completed_at = ?")
    .run(alternateSid, now - 5000);
  const legacyFallbackSid = "sess-compatible-non-main-history";
  addRequest.run(legacyFallbackSid, 37, now - 5900, now - 5400, 100, "legacy-fallback");
  setRequestSource.run("legacy", legacyFallbackSid, "legacy-fallback");
  const readScopedCli = (sid, ...flags) => JSON.parse(execFileSync(process.execPath, [legacyCli, "--turn", "--json", ...flags], {
    env: { ...process.env, ZCODE_SESSION_ID: sid },
  }));
  db.exec("ALTER TABLE turn_usage RENAME TO unavailable_turn_usage");
  try {
    const reopenedHistory = (await dashboard.tools.sessions.run({}, {
      view: { sessionId: scopedHistorySid },
    })).focusedSession;
    assert.equal(reopenedHistory.turn.totalOutput, 70);
    await current.switchTo(scopedHistorySid);
    assert.match(current.tooltips.get(scopedHistorySid), /最近一轮已记录 1 段/);
    assert.equal(readScopedCli(scopedHistorySid).turnId, "completed-main");
    assert.equal(queryTurn(alternateSid, { composer: true, current: true }).turn.totalOutput, 42);
    assert.equal(readScopedCli(alternateSid, "--current").turnId, "latest-main");
    assert.equal(queryTurn(legacyFallbackSid).turn.totalOutput, 37);
  } finally {
    db.exec("ALTER TABLE unavailable_turn_usage RENAME TO turn_usage");
  }
  const readCurrentCli = () => JSON.parse(execFileSync(process.execPath, [legacyCli, "--turn", "--current", "--json"], {
    env: { ...process.env, ZCODE_SESSION_ID: lateRequestSid },
  }));
  const readLateRequestHistory = async () => (await dashboard.tools.sessions.run({}, {
    view: { sessionId: lateRequestSid },
  })).focusedSession;
  runHookAt(submitHook, now - 7000, lateRequestSid);
  addRequest.run(lateRequestSid, 12, null, now - 7100, null, "late-prior-request");
  addRequest.run(lateRequestSid, 987, null, now - 5500, null, "late-prior-request");
  setLogicalId.run("early-native-request", lateRequestSid, now - 7100);
  setLogicalId.run("late-native-request", lateRequestSid, now - 5500);
  addRequest.run(lateRequestSid, 1, null, now - 7200, null, "prior-by-completion");
  addRequest.run(lateRequestSid, 10, null, now - 5550, null, "prior-by-completion");
  addRequest.run(lateRequestSid, 555, now - 6900, now - 5600, 400, "prior-without-rollup");
  addRequest.run(lateRequestSid, 777, now - 6950, now - 5700, null, "other-prior-request");
  addRunning.run(lateRequestSid, "other-prior-request", now - 7500);
  await streamAt(now - 6800, lateRequestSid, "current-request");
  assert.match(current.tooltips.get(lateRequestSid), /本轮等待请求完成/);
  assert.equal((await readLateRequestHistory()).turn, null);
  assert.equal(readCurrentCli().noCurrentTurnData, true);
  assert.equal(queryTurn(lateRequestSid).turn.totalOutput, 999);
  addRequest.run(lateRequestSid, 42, now - 6700, now - 6000, 100, "current-request-turn");
  setLogicalId.run("current-native-request", lateRequestSid, now - 6000);
  assert.equal((await readLateRequestHistory()).turn.totalOutput, 42);
  assert.equal(readCurrentCli().turn.totalOutput, 42);
  runHookAt(stopHook, now - 5300, lateRequestSid);
  assert.equal(readCurrentCli().turn.totalOutput, 42);
  addTurnUsage.run(lateRequestSid, "late-prior-request", 999, 200, 0, null, 2, now - 5400);
  const awaitingRollup = await panelRead(lateRequestSid);
  assert.equal(awaitingRollup.state, "unavailable");
  assert.equal(awaitingRollup.lastCompleted.outputTokens, 999);
  addTurnUsage.run(lateRequestSid, "current-request-turn", 42, 100, 0, 100, 1, now - 5900);
  const completedRequest = await panelRead(lateRequestSid);
  assert.equal(completedRequest.state, "complete");
  assert.equal(completedRequest.outputTokens, 42);
  assert.equal(completedRequest.durationMs, 1700);
  await current.generate(lateRequestSid, "final", 40, "current-request");
  assert.match(current.tooltips.get(lateRequestSid), /总用时 1\.7 秒/);
  assert.equal((await readLateRequestHistory()).turn.totalOutput, 42);
  runHookAt(submitHook, now - 5200, lateRequestSid);
  assert.deepEqual(readSessionState(lateRequestSid).priorStop, { submittedAt: now - 7000, ts: now - 5300 });

  const observedStopSid = "sess-newer-stop-after-observed";
  runHookAt(sessionStart, now - 10_000, observedStopSid);
  await streamAt(now - 9000, observedStopSid, "observed-callback");
  addTurnUsage.run(observedStopSid, "observed-turn", 21, 100, 0, 100, 1, now - 8000);
  await current.generate(observedStopSid, "final", 30, "observed-callback");
  assert.equal((await panelRead(observedStopSid)).outputTokens, 21);
  runHookAt(submitHook, now - 7000, observedStopSid);
  runHookAt(stopHook, now - 5000, observedStopSid);
  addTurnUsage.run(observedStopSid, "newer-stopped-turn", 84, 100, 0, 300, 1, now - 5300);
  await current.generate(observedStopSid, "final", 45, "newer-final-only");
  assert.match(current.tooltips.get(observedStopSid), /首字 0\.3 秒/);
  const newerStopped = await panelRead(observedStopSid);
  assert.equal(newerStopped.state, "complete");
  assert.equal(newerStopped.outputTokens, 84);
  assert.equal(newerStopped.durationMs, null);
  assert.deepEqual(await panelRead(observedStopSid), newerStopped);
  const stoppedHistory = (await dashboard.tools.sessions.run({}, {
    view: { sessionId: observedStopSid },
  })).focusedSession;
  assert.equal(stoppedHistory.turn.totalOutput, 84);

  for (const localSource of ["stop", "prompt-submit", "session-start"]) {
    const racedSubmitSid = `sess-global-submit-after-local-${localSource}`;
    const oldSubmitAt = now - 8400;
    const oldStopAt = now - 7600;
    const newSubmitAt = now - 7000;
    runHookAt(localSource === "session-start" ? sessionStart : submitHook, oldSubmitAt, racedSubmitSid);
    addRequest.run(racedSubmitSid, 37, now - 8200, now - 7900, 100, "old-local-turn");
    setLogicalId.run("old-local-request", racedSubmitSid, now - 7900);
    addTurnUsage.run(racedSubmitSid, "old-local-turn", 37, 100, 0, 100, 1, now - 7800);
    if (localSource === "stop") runHookAt(stopHook, oldStopAt, racedSubmitSid);
    const oldPanel = await panelRead(racedSubmitSid);
    assert.equal(oldPanel.outputTokens, 37);
    assert.equal(oldPanel.durationMs, localSource === "stop" ? 800 : null);
    const globalSubmit = { sessionId: racedSubmitSid, cwd: root, source: "prompt-submit", ts: newSubmitAt, promptTs: newSubmitAt };
    for (const mismatched of [{ ...globalSubmit, cwd: app }, { ...globalSubmit, sessionId: "other-session" }]) {
      writeFileSync(process.env.TPS_MONITOR_STATE_FILE, JSON.stringify(mismatched));
      assert.deepEqual(await panelRead(racedSubmitSid), oldPanel);
    }
    writeFileSync(process.env.TPS_MONITOR_STATE_FILE, JSON.stringify(globalSubmit));
    assert.equal((await panelRead(racedSubmitSid)).state, "running");
    await streamAt(now - 6800, racedSubmitSid, "new-global-request");
    assert.match(current.tooltips.get(racedSubmitSid), /本轮等待请求完成/);
    const racedHistory = (await dashboard.tools.sessions.run({}, {
      view: { sessionId: racedSubmitSid },
    })).focusedSession;
    assert.equal(racedHistory.turn, null);
    const cliAfterRacedSubmit = JSON.parse(execFileSync(process.execPath, [legacyCli, "--turn", "--current", "--json"], {
      env: { ...process.env, ZCODE_SESSION_ID: racedSubmitSid },
    }));
    assert.equal(cliAfterRacedSubmit.noCurrentTurnData, true);
    const runningGlobal = await panelRead(racedSubmitSid);
    assert.equal(runningGlobal.state, "running");
    assert.equal(runningGlobal.lastCompleted.outputTokens, 37);
    assert.equal(runningGlobal.lastCompleted.durationMs, localSource === "stop" ? 800 : null);
    addRequest.run(racedSubmitSid, 75, now - 6700, now - 5900, 100, "new-global-turn");
    setLogicalId.run("new-native-request", racedSubmitSid, now - 5900);
    addTurnUsage.run(racedSubmitSid, "new-global-turn", 75, 100, 0, 100, 1, now - 5800);
    runHookAt(stopHook, now - 5700, racedSubmitSid);
    const recoveredStop = readSessionState(racedSubmitSid);
    assert.equal(recoveredStop.submittedAt, newSubmitAt);
    assert.deepEqual(recoveredStop.pendingStop, localSource === "stop" ? { submittedAt: oldSubmitAt, ts: oldStopAt } : undefined);
    const recoveredPanel = await panelRead(racedSubmitSid);
    assert.equal(recoveredPanel.outputTokens, 75);
    assert.equal(recoveredPanel.durationMs, 1300);
  }
  const globalOnlySid = "sess-global-only-submit";
  const globalOnlyFile = join(process.env.TPS_MONITOR_SESSIONS_DIR, globalOnlySid + ".json");
  const globalOnlySubmit = now - 4000;
  runHookAt(submitHook, globalOnlySubmit, globalOnlySid);
  writeFileSync(globalOnlyFile, "{");
  await assert.rejects(() => panelRead(globalOnlySid), /Could not read session performance/);
  rmSync(globalOnlyFile);
  assert.deepEqual(await panelRead(globalOnlySid), { state: "running" });
  assert.deepEqual(await panelRead("sess-foreign-global-only"), { state: "empty" });
  runHookAt(stopHook, now - 3500, "sess-foreign-global-only");
  assert.equal(readSessionState("sess-foreign-global-only").submittedAt, undefined);
  runHookAt(stopHook, now - 3500, globalOnlySid, app);
  assert.equal(readSessionState(globalOnlySid).submittedAt, undefined);
  rmSync(globalOnlyFile);
  addRequest.run(globalOnlySid, 75, now - 3700, now - 3100, 100, "global-only-turn");
  addLegacyTurn.run(globalOnlySid, "global-only-turn", 75, now - 3050, now - 3800);
  runHookAt(stopHook, now - 3000, globalOnlySid);
  const globalOnlyStop = readSessionState(globalOnlySid);
  assert.equal(globalOnlyStop.submittedAt, globalOnlySubmit);
  assert.equal(globalOnlyStop.priorStop, undefined);
  assert.equal(globalOnlyStop.pendingStop, undefined);
  assert.equal((await panelRead(globalOnlySid)).durationMs, 1000);
  for (const busy of [false, true]) {
    const sid = busy ? "sess-recovered-pending-busy" : "sess-recovered-pending";
    const pending = { submittedAt: now - 10_000, ts: now - 9000 };
    const cancelled = { submittedAt: now - 8200, ts: now - 7000 };
    runHookAt(submitHook, pending.submittedAt, sid);
    addRequest.run(sid, 70, now - 9700, now - 9300, 100, "pending-a");
    setLogicalId.run("pending-a-request", sid, now - 9300);
    runHookAt(stopHook, pending.ts, sid);
    runHookAt(submitHook, cancelled.submittedAt, sid);
    db.prepare("INSERT INTO turn_usage (session_id, turn_id, status, started_at, completed_at) VALUES (?, ?, 'cancelled', ?, ?)")
      .run(sid, "cancelled-b", now - 7900, now - 7200);
    runHookAt(stopHook, cancelled.ts, sid);
    assert.deepEqual(readSessionState(sid).pendingStop, pending);
    addTurnUsage.run(sid, "pending-a", 70, 100, 0, 100, 1, now - 9200);
    const submittedAt = now - 6500;
    writeFileSync(process.env.TPS_MONITOR_STATE_FILE, JSON.stringify({
      sessionId: sid, cwd: root, source: "prompt-submit", ts: submittedAt, promptTs: submittedAt,
    }));
    const recovered = await panelRead(sid);
    assert.equal(recovered.state, "running");
    assert.equal(recovered.lastCompleted.outputTokens, 70);
    assert.equal(recovered.lastCompleted.durationMs, 1000);
    if (busy) db.exec("BEGIN EXCLUSIVE");
    try {
      runHookAt(stopHook, now - 5500, sid);
    } finally {
      if (busy) db.exec("ROLLBACK");
    }
    const stopped = readSessionState(sid);
    assert.equal(stopped.submittedAt, submittedAt);
    assert.deepEqual(stopped.priorStop, busy ? undefined : pending);
    assert.deepEqual(stopped.pendingStop, busy ? pending : cancelled);
    const afterStop = await panelRead(sid);
    assert.equal(afterStop.state, "unavailable");
    assert.deepEqual(afterStop.lastCompleted, recovered.lastCompleted);
  }

  const newerSid = "sess-measured-submit";
  const earlierStreamClock = t.mock.method(Date, "now", () => now - 20);
  try {
    await current.generate(newerSid, "streaming", null, "earlier-request");
  } finally {
    earlierStreamClock.mock.restore();
  }
  await current.generate(newerSid, "streaming", 35, "earlier-request");
  assert.equal((await panelRead(newerSid)).state, "complete");
  assert.match(current.tooltips.get(newerSid), /最近一轮 1 段/);
  assert.doesNotMatch(current.tooltips.get(newerSid), /本轮 1 段|流式估算/);
  const completedHistory = await dashboard.tools.sessions.run({}, { view: { sessionId: newerSid } });
  assert.equal(completedHistory.focusedSession.requestRateEstimated, false);
  assert.equal(completedHistory.focusedSession.turn.totalOutput, 80);
  await current.generate(newerSid, "final", 35, "earlier-request");
  await current.generate(newerSid, "streaming", 35, "earlier-request");
  assert.equal((await panelRead(newerSid)).state, "complete");

  const newerStreamClock = t.mock.method(Date, "now", () => now + 1000);
  try {
    await current.generate(newerSid, "streaming", null, "newer-request");
  } finally {
    newerStreamClock.mock.restore();
  }
  const newerRunning = await panelRead(newerSid);
  assert.equal(newerRunning.state, "running");
  assert.equal(newerRunning.lastCompleted.outputTokens, 80);
  assert.equal(newerRunning.lastCompleted.durationMs, 5000);
  assert.match(current.tooltips.get(newerSid), /本轮等待请求完成/);
  const awaitingHistory = await dashboard.tools.sessions.run({}, { view: { sessionId: newerSid } });
  assert.equal(awaitingHistory.focusedSession.turn, null);
  assert.equal(awaitingHistory.focusedSession.requestRateEstimated, false);
  await current.generate(newerSid, "streaming", 40, "newer-request");
  assert.match(current.tooltips.get(newerSid), /40\.0 tok\/s · 流式估算.*\n.*本轮等待请求完成/);
  await current.generate(newerSid, "final", 60, "newer-request");
  assert.deepEqual(await panelRead(newerSid), newerRunning);
  await current.switchTo(newerSid);
  const restoredPending = (await dashboard.tools.sessions.run({}, { view: { sessionId: newerSid } })).focusedSession;
  assert.equal(restoredPending.turnCurrent, true);
  assert.equal(restoredPending.turn, null);
  assert.deepEqual(await panelRead(newerSid), newerRunning);
  assert.deepEqual(await panelRead("sess-b"), { state: "empty" });
  addRequest.run(newerSid, 120, now + 2000, now + 4000, 200, "newer-turn");
  setLogicalId.run("native-newer-request", newerSid, now + 4000);
  addTurnUsage.run(newerSid, "newer-turn", 120, 100, 0, 200, 1, now + 4500);
  const newer = await panelRead(newerSid);
  assert.equal(newer.state, "complete");
  assert.equal(newer.outputTokens, 120);
  assert.equal(newer.durationMs, null);
  assert.equal(newer.effectiveTps, null);
  for (let attempt = 0; attempt < 100 && !current.tooltips.get(newerSid).includes("≈2.2 秒"); attempt++) {
    await delay(25);
  }
  assert.match(current.tooltips.get(newerSid), /最近一轮 1 段.*\n.*总用时 ≈2\.2 秒/);
  const newerHistoryView = await dashboard.tools.sessions.run({}, { view: { sessionId: newerSid } });
  assert.equal(newerHistoryView.focusedSession.turn.totalOutput, 120);
  assert.equal(newerHistoryView.focusedSession.turn.totalMsEstimated, true);
  for (const options of [{}, { current: true }, { current: true, composer: true }]) {
    const { turn } = queryTurn(newerSid, options);
    assert.equal(turn.totalOutput, 120);
    assert.equal(turn.totalMs, 2200);
    assert.equal(turn.totalMsEstimated, true);
  }
  runHookAt(stopHook, now + 5000, newerSid);
  assert.deepEqual(await panelRead(newerSid), newer);

  const activeSid = "sess-final-segment-active";
  addRequest.run(activeSid, 40, now - 3600, now - 3300, 100, "before-submit");
  runHookAt(submitHook, now - 3000, activeSid);
  await current.generate(activeSid, "final", 50, "unobserved-request");
  const activeHistory = async () =>
    (await dashboard.tools.sessions.run({}, { view: { sessionId: activeSid } })).focusedSession;
  assert.equal((await activeHistory()).turn, null);
  addRequest.run(activeSid, 60, now - 2600, now - 2100, 100, "active-multi-request");
  await current.switchTo(activeSid);
  assert.match(current.tooltips.get(activeSid), /本轮已记录 1 段/);
  assert.equal((await activeHistory()).turnCurrent, true);
  assert.equal((await panelRead(activeSid)).state, "running");
  addRequest.run(activeSid, 140, now - 1200, now - 500, 100, "active-multi-request");
  for (let attempt = 0; attempt < 100 && !current.tooltips.get(activeSid).includes("本轮已记录 2 段"); attempt++) {
    await delay(25);
  }
  assert.match(current.tooltips.get(activeSid), /本轮已记录 2 段/);
  const activeTurn = (await activeHistory()).turn;
  assert.equal(activeTurn.totalOutput, 200);
  assert.equal(activeTurn.totalMsEstimated, true);
  assert.equal(activeTurn.requestDerived, true);
  assert.equal(activeTurn.tokPerSec, 166.7);
  assert.equal((await panelRead(activeSid)).state, "running");

  const legacySid = "sess-legacy-stop";
  const legacyWindow = { promptTs: now - 1_205_000, ts: now - 1000 };
  addRequest.run(legacySid, 50, now - 5000, now - 4000, 100, "legacy-turn");
  addTurnUsage.run(legacySid, "legacy-turn", 50, 100, 0, 100, 1, now - 3000);
  writeFileSync(join(root, "sessions", legacySid + ".json"), JSON.stringify({
    sessionId: legacySid, cwd: root, source: "stop", ...legacyWindow,
  }));
  const legacyReading = await panelRead(legacySid);
  assert.equal(legacyReading.state, "complete");
  assert.equal(legacyReading.outputTokens, 50);
  assert.equal(legacyReading.durationMs, null);
  assert.equal(legacyReading.effectiveTps, null);
  const legacyEstimate = queryTurn(legacySid).turn;
  assert.equal(legacyEstimate.totalMs, 1100);
  assert.equal(legacyEstimate.totalMsEstimated, true);
  runHookAt(sessionStart, now, legacySid);
  assert.equal(readSessionState(legacySid).pendingStop, undefined);
  assert.equal((await panelRead(legacySid)).durationMs, null);

  const publishedAfterStopSid = "sess-published-after-stop";
  const submittedAt = now - 10_000;
  const stoppedAt = submittedAt + 6232;
  const nativeTurn = "published-after-stop";
  runHookAt(submitHook, submittedAt, publishedAfterStopSid);
  addRequest.run(publishedAfterStopSid, 34, submittedAt + 5072, submittedAt + 6142, 4112, nativeTurn);
  setLogicalId.run("completed-request", publishedAfterStopSid, submittedAt + 6142);
  runHookAt(stopHook, stoppedAt, publishedAfterStopSid);
  addTurnUsage.run(publishedAfterStopSid, nativeTurn, 34, 100, 0, 4112, 1, stoppedAt + 4);
  db.prepare("UPDATE turn_usage SET started_at = ? WHERE session_id = ? AND turn_id = ?")
    .run(submittedAt - 4212, publishedAfterStopSid, nativeTurn);
  const publishedAfterStop = await panelRead(publishedAfterStopSid);
  assert.equal(publishedAfterStop.state, "complete");
  assert.equal(publishedAfterStop.durationMs, 6232);
  assert.equal(publishedAfterStop.outputTokens, 34);
  assert.equal(publishedAfterStop.effectiveTps, 5.5);
  assert.equal(publishedAfterStop.generationTps, 31.8);
  const moveRequestCompletion = db.prepare("UPDATE model_usage SET completed_at = ? WHERE session_id = ? AND turn_id = ?");
  moveRequestCompletion.run(stoppedAt + 1, publishedAfterStopSid, nativeTurn);
  assert.equal((await panelRead(publishedAfterStopSid)).durationMs, null);
  moveRequestCompletion.run(submittedAt + 6142, publishedAfterStopSid, nativeTurn);
  runHookAt(submitHook, now - 2000, publishedAfterStopSid);
  const nextWhileRunning = await panelRead(publishedAfterStopSid);
  assert.equal(nextWhileRunning.state, "running");
  const { contextUsagePercent, ...completedTurn } = publishedAfterStop;
  assert.deepEqual(nextWhileRunning.lastCompleted, completedTurn);

  for (const [overlapSid, ttft, estimateMs] of [
    ["sess-overlapping-request", 300, 600],
    ["sess-overlap-unknown-start", null, 300],
  ]) {
    runHookAt(submitHook, now - 1600, overlapSid);
    addRequest.run(overlapSid, 80, now - 1500, now - 1200, ttft, "earlier-start");
    setLogicalId.run("earlier-start", overlapSid, now - 1200);
    addTurnUsage.run(overlapSid, "earlier-start", 80, 100, 0, ttft, 1, now - 900);
    runHookAt(stopHook, now - 700, overlapSid);
    const overlapping = await panelRead(overlapSid);
    assert.equal(overlapping.state, ttft == null ? "complete" : "unavailable");
    const sample = ttft == null ? overlapping : overlapping.lastCompleted;
    assert.equal(sample.outputTokens, 80);
    assert.equal(sample.durationMs, null);
    assert.equal(sample.effectiveTps, null);
    for (const options of [{}, { composer: true }]) {
      const overlapEstimate = queryTurn(overlapSid, options).turn;
      assert.equal(overlapEstimate.totalMs, estimateMs);
      assert.equal(overlapEstimate.totalMsEstimated, true);
    }
    runHookAt(sessionStart, now, overlapSid);
    assert.equal(readSessionState(overlapSid).priorStop, undefined);
  }

  const partialOverlapSid = "sess-overlap-late-row";
  runHookAt(submitHook, now - 2500, partialOverlapSid);
  addRequest.run(partialOverlapSid, 60, now - 1400, now - 1000, 200, "late-overlap");
  setLogicalId.run("later-committed-first", partialOverlapSid, now - 1000);
  addTurnUsage.run(partialOverlapSid, "late-overlap", 100, 200, 0, 200, 2, now - 800);
  runHookAt(stopHook, now - 500, partialOverlapSid);
  const partialOverlap = await panelRead(partialOverlapSid);
  assert.equal(partialOverlap.outputTokens, 100);
  assert.equal(partialOverlap.durationMs, null);
  assert.equal(partialOverlap.effectiveTps, null);
  assert.equal(queryTurn(partialOverlapSid).turn.totalMsEstimated, true);
  runHookAt(sessionStart, now, partialOverlapSid);
  assert.equal(readSessionState(partialOverlapSid).priorStop, undefined);
  addRequest.run(partialOverlapSid, 40, now - 2400, now - 2000, 200, "late-overlap");
  setLogicalId.run("earlier-committed-last", partialOverlapSid, now - 2000);
  const completeOverlap = await panelRead(partialOverlapSid);
  assert.equal(completeOverlap.outputTokens, 100);
  assert.equal(completeOverlap.generationTps, 125);
  assert.equal(completeOverlap.durationMs, null);
  assert.equal(completeOverlap.effectiveTps, null);

  const waitingSid = "sess-waiting";
  addRequest.run(waitingSid, 99, now - 1_214_000, now - 1_213_000, 100, "old-turn");
  addTurnUsage.run(waitingSid, "old-turn", 99, 100, 0, 100, 1, now - 1_212_000);
  runHookAt(sessionStart, now - 1_205_000, waitingSid);
  runHookAt(stopHook, now, waitingSid);
  const waiting = await panelRead(waitingSid);
  assert.equal(waiting.state, "unavailable");
  assert.equal(waiting.lastCompleted.outputTokens, 99);
  for (const options of [{ current: true }, { current: true, composer: true }]) {
    const result = queryTurn(waitingSid, options);
    assert.equal(result.noCurrentTurnData, true);
    assert.equal(result.turn, null);
  }
  await current.generate(waitingSid, "streaming", 30);
  assert.match(current.tooltips.get(waitingSid), /本轮等待请求完成/);
  assert.doesNotMatch(current.tooltips.get(waitingSid), /输出 99 tok/);

  await recordPrompt("sess-a", null, "prompt-submit");
  const nextPrompt = readSessionState("sess-a").promptTs;
  addRequest.run("sess-a", 7, nextPrompt + 100, nextPrompt + 400, 50, "turn-3");
  const running = {
    state: "running",
    lastCompleted: Object.fromEntries(Object.entries(measured).filter(([k]) => k !== "contextUsagePercent")),
  };
  assert.deepEqual(await panelRead("sess-a"), running);
  assert.deepEqual(await panelRead("sess-b"), { state: "empty" });
  await current.switchTo("sess-b");
  assert.equal(current.display.get("sess-b"), "— tok/s");
  await current.generate("sess-b", "final", 112.6);
  assert.equal(current.display.get("sess-a"), "39.8 tok/s");

  const restarted = await load("3.19.0", "sess-b");
  const reopenedPanel = restarted.views.get("session-performance").tools.session_performance;
  assert.deepEqual(await reopenedPanel.run({}, { view: { sessionId: "sess-a" } }), running);
  assert.equal(restarted.display.get("sess-b"), "112.6 tok/s");
  await restarted.switchTo("sess-a");
  assert.equal(restarted.display.get("sess-a"), "39.8 tok/s");

  writeFileSync(stateFile, JSON.stringify({
    ...readSessionState("sess-a"), submittedAt: nextPrompt, promptTs: undefined, ts: nextPrompt + 500, source: "stop",
  }));
  assert.deepEqual(await panelRead("sess-a"), { ...running, state: "unavailable" });
  const laterClock = t.mock.method(Date, "now", () => nextPrompt + 600);
  try {
    await recordPrompt("sess-a", null, "prompt-submit");
  } finally {
    laterClock.mock.restore();
  }
  assert.deepEqual(await panelRead("sess-a"), running);
  await current.switchTo("sess-b");
  assert.deepEqual(await panelRead("sess-b"), { state: "empty" });
  await current.switchTo("sess-a");
  assert.deepEqual(await panelRead("sess-a"), running);

  const reopenedAfterPendingStop = await load("3.19.0", "sess-a");
  const previous = reopenedAfterPendingStop.views.get("session-performance").tools.session_performance;
  assert.deepEqual(await previous.run({}, { view: { sessionId: "sess-a" } }), running);

  const lateSid = "sess-late";
  addRequest.run(lateSid, 20, now - 5000, now - 4500, 100, "late-a");
  setLogicalId.run("native-late-a", lateSid, now - 4500);
  addTurnUsage.run(lateSid, "late-a", 20, 100, 0, 100, 1, now - 4400);
  addRequest.run(lateSid, 60, now - 2900, now - 2300, 100, "late-b");
  setLogicalId.run("native-late-b", lateSid, now - 2300);
  writeFileSync(join(root, "sessions", lateSid + ".json"), JSON.stringify({
    sessionId: lateSid, source: "stop", submittedAt: now - 3000, ts: now - 2000,
    priorStop: { submittedAt: now - 5400, ts: now - 4200 },
  }));
  await recordPrompt(lateSid, null, "prompt-submit");
  const beforeCommit = await panelRead(lateSid);
  assert.equal(beforeCommit.state, "running");
  assert.equal(beforeCommit.lastCompleted.outputTokens, 20);
  assert.equal(beforeCommit.lastCompleted.durationMs, 1200);
  addTurnUsage.run(lateSid, "late-b", 60, 100, 0, 100, 1, now - 2200);
  const afterCommit = await panelRead(lateSid);
  const lateCold = (await load("3.19.0", lateSid)).views.get("session-performance").tools.session_performance;
  assert.deepEqual(await lateCold.run({}, { view: { sessionId: lateSid } }), afterCommit);
  assert.equal(afterCommit.state, "running");
  assert.equal(afterCommit.lastCompleted.outputTokens, 60);
  assert.equal(afterCommit.lastCompleted.durationMs, 1000);
  assert.equal(afterCommit.lastCompleted.effectiveTps, 60);

  const busySid = "sess-busy";
  const pendingA = { submittedAt: now - 5200, ts: now - 4200 };
  addRequest.run(busySid, 70, now - 5000, now - 4500, 100, "busy-a");
  setLogicalId.run("native-busy-a", busySid, now - 4500);
  addTurnUsage.run(busySid, "busy-a", 70, 100, 0, 100, 1, now - 4400);
  addRequest.run(busySid, 90, now - 2900, now - 2300, 100, "busy-interrupted");
  writeFileSync(join(root, "sessions", busySid + ".json"), JSON.stringify({
    sessionId: busySid, source: "stop", submittedAt: now - 3000, ts: now - 2000, pendingStop: pendingA,
  }));
  db.exec("BEGIN EXCLUSIVE");
  try {
    await recordPrompt(busySid, null, "prompt-submit");
  } finally {
    db.exec("ROLLBACK");
  }
  const busyCold = (await load("3.19.0", busySid)).views.get("session-performance").tools.session_performance;
  const recovered = await busyCold.run({}, { view: { sessionId: busySid } });
  assert.equal(recovered.state, "running");
  assert.equal(recovered.lastCompleted.outputTokens, 70);
  assert.equal(recovered.lastCompleted.durationMs, 1000);
  assert.equal(recovered.lastCompleted.effectiveTps, 70);

  for (const successor of ["stop", "changed-stop", "newer-submit", "recovered-submit",
    "newer-prior", "different-workspace", "different-session"]) {
    const sid = `sess-verified-timing-${successor}`;
    const older = { submittedAt: now - 8500, ts: now - 8000 };
    const verified = { submittedAt: now - 7500, ts: now - 6500 };
    const submitAt = now - 6000;
    const stopAt = now - 5000;
    const statePath = join(root, "sessions", sid + ".json");
    writeFileSync(statePath, JSON.stringify({
      sessionId: sid, cwd: root, source: "stop", ...verified, pendingStop: older,
    }));
    addRequest.run(sid, 63, now - 7300, now - 6800, 100, "verified-a");
    setLogicalId.run("verified-a-request", sid, now - 6800);
    addTurnUsage.run(sid, "verified-a", 63, 100, 0, 100, 1, now - 6700);
    db.prepare("INSERT INTO turn_usage (session_id, turn_id, status, started_at, completed_at) VALUES (?, ?, 'cancelled', ?, ?)")
      .run(sid, "cancelled-c", now - 5800, now - 5200);
    const recoveredSubmit = successor === "recovered-submit";
    if (recoveredSubmit) {
      writeFileSync(process.env.TPS_MONITOR_STATE_FILE, JSON.stringify({
        sessionId: sid, cwd: root, source: "prompt-submit", ts: submitAt, promptTs: submitAt,
      }));
    }
    const clock = t.mock.method(Date, "now", () => recoveredSubmit ? stopAt : submitAt);
    try {
      const reconciliation = recoveredSubmit ? recordStop(sid, root) : recordPrompt(sid, root, "prompt-submit");
      if (!recoveredSubmit) runHookAt(stopHook, stopAt, sid);
      const stopped = readSessionState(sid);
      assert.equal(stopped.submittedAt, submitAt);
      assert.deepEqual(stopped.pendingStop, older);
      if (successor !== "stop" && successor !== "changed-stop") runHookAt(submitHook, now - 4500, sid);
      if (successor === "changed-stop") {
        writeFileSync(statePath, JSON.stringify({ ...stopped, pendingStop: { ...older, ts: older.ts + 1 } }));
      }
      const newer = readSessionState(sid);
      if (successor === "newer-prior") {
        writeFileSync(statePath, JSON.stringify({ ...newer, priorStop: { submittedAt: submitAt, ts: stopAt } }));
      }
      if (successor === "different-workspace") writeFileSync(statePath, JSON.stringify({ ...newer, cwd: app }));
      if (successor === "different-session") writeFileSync(statePath, JSON.stringify({ ...newer, sessionId: "unrelated" }));
      const beforeReconciliation = readSessionState(sid);
      await reconciliation;
      if (successor === "stop") {
        const { pendingStop, ...expected } = stopped;
        assert.deepEqual(readSessionState(sid), { ...expected, priorStop: verified });
      } else if (successor === "changed-stop") {
        assert.deepEqual(readSessionState(sid), { ...beforeReconciliation, priorStop: verified });
      } else if (successor === "newer-submit" || recoveredSubmit) {
        assert.equal(beforeReconciliation.promptTs, now - 4500);
        assert.deepEqual(readSessionState(sid), { ...beforeReconciliation, priorStop: verified });
      } else {
        assert.deepEqual(readSessionState(sid), beforeReconciliation);
      }
    } finally {
      clock.mock.restore();
    }
    if (successor === "stop" || successor === "changed-stop") {
      const interrupted = await panelRead(sid);
      assert.equal(interrupted.state, "interrupted");
      assert.equal(interrupted.lastCompleted.outputTokens, 63);
      assert.equal(interrupted.lastCompleted.durationMs, 1000);
      assert.equal(interrupted.lastCompleted.effectiveTps, 63);
    } else if (successor === "newer-submit" || recoveredSubmit) {
      const running = await panelRead(sid);
      assert.equal(running.state, "running");
      assert.equal(running.lastCompleted.outputTokens, 63);
      assert.equal(running.lastCompleted.durationMs, 1000);
      assert.equal(running.lastCompleted.effectiveTps, 63);
    }
  }

  const raceFile = join(root, "sessions", "sess-race.json");
  const earlierStop = {
    sessionId: "sess-race", source: "stop", submittedAt: now - 1000, ts: now - 400,
    priorStop: { submittedAt: now - 2000, ts: now - 1500 },
  };
  writeFileSync(raceFile, JSON.stringify(earlierStop));
  const raceStart = Math.max(Date.now(), nextPrompt + 601);
  const raceClock = t.mock.method(Date, "now", () => raceStart);
  try {
    const startRace = recordPrompt("sess-race", null, "session-start");
    assert.equal(readGlobalState().sessionId, "sess-race");
    await Promise.all([startRace, recordPrompt("other-race-session", null, "prompt-submit")]);
  } finally {
    raceClock.mock.restore();
  }
  assert.equal(readGlobalState().sessionId, "other-race-session");
  assert.equal(readSessionState("sess-race").source, "session-start");
  assert.deepEqual(readSessionState("sess-race").priorStop, earlierStop.priorStop);

  addRequest.run("sess-race", 20, now - 890, now - 500, 100, "race-turn");
  setLogicalId.run("native-race", "sess-race", now - 500);
  addTurnUsage.run("sess-race", "race-turn", 20, 100, 0, 100, 1, now - 450);
  writeFileSync(raceFile, JSON.stringify(earlierStop));
  const moduleURL = JSON.stringify(new URL("../plugins/zcode/scripts/lib/session.mjs", import.meta.url).href);
  const resumeFile = join(root, "resume");
  function worker(source) {
    const child = spawn(process.execPath, ["--input-type=module", "-e", source], {
      stdio: ["ignore", "pipe", "inherit"], timeout: 6500,
    });
    t.after(() => child.kill());
    const exit = once(child, "exit");
    const ready = Promise.race([once(child.stdout, "data"), exit.then(([code]) => {
      throw Error("Hook exited before reaching the race: " + code);
    })]);
    return { ready, exit };
  }
  const opening = worker(`
    import fs from "node:fs";
    import { recordPrompt, sessionStateFile } from ${moduleURL};
    const read = fs.readFileSync;
    const state = sessionStateFile("sess-race");
    let reads = 0;
    fs.readFileSync = (file, ...args) => {
      const value = read(file, ...args);
      if (file === state && ++reads === 2) {
        fs.writeSync(1, "compared");
        const wait = new Int32Array(new SharedArrayBuffer(4));
        const deadline = Date.now() + 5000;
        while (!fs.existsSync(${JSON.stringify(resumeFile)})) {
          if (Date.now() >= deadline) throw Error("resume signal missing");
          Atomics.wait(wait, 0, 0, 2);
        }
      }
      return value;
    };
    await recordPrompt("sess-race", null, "prompt-submit");
  `);
  assert.equal(String((await opening.ready)[0]), "compared");
  const currentPrompt = readSessionState("sess-race").promptTs;
  assert.ok(currentPrompt > earlierStop.ts);
  let stopping;
  try {
    const unrelatedPrompt = now - 1000;
    writeFileSync(join(root, "sessions", "sess-unrelated.json"), JSON.stringify({
      sessionId: "sess-unrelated", source: "prompt-submit", promptTs: unrelatedPrompt, ts: unrelatedPrompt,
    }));
    const unrelated = worker(`
      import fs from "node:fs";
      import { recordStop } from ${moduleURL};
      recordStop("sess-unrelated");
      fs.writeSync(1, "stopped");
    `);
    assert.equal(String((await unrelated.ready)[0]), "stopped");
    assert.equal((await unrelated.exit)[0], 0);
    assert.equal(readSessionState("sess-unrelated").source, "stop");
    assert.equal(readSessionState("sess-unrelated").submittedAt, unrelatedPrompt);

    stopping = worker(`
      import fs from "node:fs";
      import { recordStop, sessionStateFile } from ${moduleURL};
      const lock = sessionStateFile("sess-race") + ".writer";
      const rename = fs.renameSync;
      let reported = false;
      fs.renameSync = (from, to) => {
        try {
          return rename(from, to);
        } catch (error) {
          if (!reported && to === lock && ["ENOTEMPTY", "EEXIST", "EPERM", "EACCES"].includes(error.code) &&
              fs.existsSync(lock)) {
            reported = true;
            fs.writeSync(1, "lock contended");
          }
          throw error;
        }
      };
      recordStop("sess-race");
    `);
    assert.equal(String((await stopping.ready)[0]), "lock contended");
    assert.equal(readSessionState("sess-race").source, "prompt-submit");
  } finally {
    writeFileSync(resumeFile, "");
  }
  assert.equal((await opening.exit)[0], 0);
  assert.equal((await stopping.exit)[0], 0);
  assert.equal(readSessionState("sess-race").source, "stop");
  assert.equal(readSessionState("sess-race").submittedAt, currentPrompt);
  assert.deepEqual(readSessionState("sess-race").priorStop, { submittedAt: now - 1000, ts: now - 400 });

  writeFileSync(raceFile, JSON.stringify(earlierStop));
  await recordPrompt("sess-race", null, "session-start");
  assert.deepEqual(readSessionState("sess-race").priorStop, { submittedAt: now - 1000, ts: now - 400 });

  function pauseBeforeVerification(sid, timestamp, resume, recoverStop = false) {
    return worker(`
      import fs from "node:fs";
      import { DatabaseSync } from "node:sqlite";
      import { recordPrompt, recordStop } from ${moduleURL};
      const prepare = DatabaseSync.prototype.prepare;
      let paused = false;
      DatabaseSync.prototype.prepare = function (...args) {
        if (!paused) {
          paused = true;
          fs.writeSync(1, "verifying");
          const wait = new Int32Array(new SharedArrayBuffer(4));
          const deadline = performance.now() + 5000;
          while (!fs.existsSync(${JSON.stringify(resume)})) {
            if (performance.now() >= deadline) throw Error("resume signal missing");
            Atomics.wait(wait, 0, 0, 2);
          }
        }
        return prepare.apply(this, args);
      };
      Date.now = () => ${timestamp};
      if (${recoverStop}) await recordStop(${JSON.stringify(sid)}, ${JSON.stringify(root)});
      else await recordPrompt(${JSON.stringify(sid)}, ${JSON.stringify(root)}, "prompt-submit");
    `);
  }

  const interleavings = [
    ["prompt", true, "ready"],
    ["prompt", false, "ready"],
    ["stop", true, "ready"],
    ["stop", false, "ready"],
    ["prompt", true, "late"],
    ["prompt", false, "late"],
    ["stop", true, "late"],
    ["stop", false, "late"],
    ["successor", true, "late"],
    ["successor", false, "late"],
    ["successor", true, "changed-pending"],
    ["recovered-stop", true, "ready"],
    ["recovered-stop", false, "ready"],
    ["stop", true, "changed-pending"],
  ];
  for (const [publication, olderFirst, timing] of interleavings) {
    const sid = `sess-reconcile-${publication}-${olderFirst ? "older" : "newer"}-${timing}`;
    const newerIsLate = timing === "late" || publication === "successor";
    const older = { submittedAt: now - 9500, ts: now - 8500 };
    const newer = { submittedAt: now - 8000, ts: now - 7000 };
    const submit = now - 6500;
    const stop = now - 5500;
    const successor = now - 6000;
    const olderResume = join(root, sid + "-older");
    const newerResume = join(root, sid + "-newer");
    const statePath = join(root, "sessions", sid + ".json");
    writeFileSync(statePath, JSON.stringify({
      sessionId: sid, cwd: root, source: "stop", ...older,
    }));
    for (const [turnId, output, window] of [["older", 19, older], ["newer", 83, newer]]) {
      addRequest.run(sid, output, window.submittedAt + 200, window.ts - 200, 100, turnId);
      setLogicalId.run(turnId + "-request", sid, window.ts - 200);
      if (turnId === "older" || !newerIsLate) {
        addTurnUsage.run(sid, turnId, output, 100, 0, 100, 1, window.ts - 100);
      }
    }
    const olderWriter = pauseBeforeVerification(sid, newer.submittedAt, olderResume);
    try {
      assert.equal(String((await olderWriter.ready)[0]), "verifying");
      runHookAt(stopHook, newer.ts, sid);
      const recoverStop = publication === "recovered-stop";
      if (recoverStop) {
        writeFileSync(process.env.TPS_MONITOR_STATE_FILE, JSON.stringify({
          sessionId: sid, cwd: root, source: "prompt-submit", ts: submit, promptTs: submit,
        }));
      }
      const newerWriter = pauseBeforeVerification(sid, recoverStop ? stop : submit, newerResume, recoverStop);
      assert.equal(String((await newerWriter.ready)[0]), "verifying");
      if (publication === "stop") runHookAt(stopHook, stop, sid);
      if (publication === "successor") runHookAt(submitHook, successor, sid);
      assert.deepEqual(readSessionState(sid).pendingStop, older);
      const separatePending = { submittedAt: now - 11_000, ts: now - 10_000 };
      if (timing === "changed-pending") {
        writeFileSync(statePath, JSON.stringify({ ...readSessionState(sid), pendingStop: separatePending }));
      }
      const writers = [[olderWriter, olderResume, older], [newerWriter, newerResume, newer]];
      if (!olderFirst) writers.reverse();
      for (const [writer, resume, expected] of writers) {
        writeFileSync(resume, "");
        assert.equal((await writer.exit)[0], 0);
        const state = readSessionState(sid);
        assert.deepEqual(state.priorStop, newerIsLate ? older : olderFirst ? expected : newer);
        if (timing === "changed-pending") {
          assert.deepEqual(state.pendingStop, separatePending);
        } else if (writer === olderWriter && olderFirst) {
          assert.deepEqual(state.pendingStop, older);
        }
      }
      const expectedPending = timing === "late" ? newer : timing === "changed-pending" ? separatePending : undefined;
      assert.deepEqual(readSessionState(sid).pendingStop, expectedPending);
      if (publication === "successor") {
        const { source, ts, promptTs } = readSessionState(sid);
        assert.deepEqual({ source, ts, promptTs }, { source: "prompt-submit", ts: successor, promptTs: successor });
        if (timing === "changed-pending") continue;
      }
      if (timing === "late") addTurnUsage.run(sid, "newer", 83, 100, 0, 100, 1, newer.ts - 100);
      if (publication === "prompt" || publication === "successor") {
        const running = await panelRead(sid);
        assert.equal(running.state, "running");
        assert.equal(running.lastCompleted.outputTokens, 83);
        assert.equal(running.lastCompleted.durationMs, 1000);
        assert.equal(running.lastCompleted.effectiveTps, 83);
        runHookAt(stopHook, stop, sid);
      }
      const stopped = readSessionState(sid);
      const stoppedSubmit = publication === "successor" ? successor : submit;
      assert.equal(stopped.submittedAt, stoppedSubmit);
      assert.equal(stopped.ts, stop);
      assert.deepEqual(stopped.pendingStop, expectedPending);
      db.prepare("INSERT INTO turn_usage (session_id, turn_id, status, started_at, completed_at) VALUES (?, ?, 'cancelled', ?, ?)")
        .run(sid, "cancelled", stoppedSubmit + 100, stop - 100);
      const interrupted = await panelRead(sid);
      assert.equal(interrupted.state, "interrupted");
      assert.equal(interrupted.lastCompleted.outputTokens, 83);
      assert.equal(interrupted.lastCompleted.durationMs, 1000);
      assert.equal(interrupted.lastCompleted.effectiveTps, 83);
      if (publication === "prompt" && olderFirst && timing === "late") {
        const interruptedHistory = (await dashboard.tools.sessions.run({}, { view: { sessionId: sid } })).focusedSession;
        assert.equal(interruptedHistory.turnCurrent, false);
        assert.equal(interruptedHistory.turn.completedAt, newer.ts - 100);
        assert.equal(interruptedHistory.turn.totalOutput, 83);
        assert.equal(interruptedHistory.turn.totalMs, 1000);
        assert.equal(interruptedHistory.turn.totalMsEstimated, false);
        await current.switchTo(sid);
        assert.match(current.tooltips.get(sid), /最近一轮 1 段.*\n.*总用时 1\.0 秒/);
      }
    } finally {
      writeFileSync(olderResume, "");
      writeFileSync(newerResume, "");
    }
  }

  addTurnUsage.run("sess-a", "turn-after-prompt", 999, 400, 0, 10, 1, nextPrompt + 700);
  db.prepare("UPDATE turn_usage SET started_at = ? WHERE session_id = ? AND turn_id = ?")
    .run(nextPrompt + 599, "sess-a", "turn-after-prompt");
  addTurnUsage.run("sess-a", "turn-while-closed", 60, 120, 30, 200, 1, now - 150);
  const cold = await load("3.19.0", "sess-a");
  const coldTool = cold.views.get("session-performance").tools.session_performance;
  const coldRead = sessionId => coldTool.run({}, { view: { sessionId } });
  const historical = {
    state: "running", lastCompleted: { ...running.lastCompleted, durationMs: null, effectiveTps: null },
  };
  const newerHistory = {
    state: "running", lastCompleted: {
      state: "complete", durationMs: null, effectiveTps: null, generationTps: null,
      inputTokens: 120, cacheReadTokens: 30, cacheHitPercent: 25, ttftMs: 200, outputTokens: 60, requests: 1,
    },
  };
  assert.deepEqual(await panelRead("sess-a"), newerHistory);
  assert.deepEqual(await coldRead("sess-a"), newerHistory);
  await cold.switchTo("sess-b");
  assert.deepEqual(await coldRead("sess-b"), { state: "empty" });
  await cold.switchTo("sess-a");
  assert.deepEqual(await coldRead("sess-a"), newerHistory);
  db.prepare("DELETE FROM turn_usage WHERE session_id = ? AND turn_id IN (?, ?)")
    .run("sess-a", "turn-after-prompt", "turn-while-closed");

  for (const [rate, text] of [[999.9, "999.9"], [1000, "1k"], [999950, "1M"], [1e9, "1B"]]) {
    await current.generate("sess-large", "streaming", rate);
    assert.equal(current.display.get("sess-large"), `${text} tok/s`);
  }
  current.setLocale("en-GB");
  assert.match(current.tooltips.get("sess-large"), /^1B tok\/s · Live estimate\n/);
  assert.match(current.tooltips.get("sess-large"), /Waiting for request to finish/);
  await current.switchTo("sess-b");
  assert.match(current.tooltips.get("sess-b"), /No request stats/);
  assert.equal(current.display.get("sess-a"), "39.8 tok/s");
  current.setLocale("zh-CN");
  addMessage.run("sess-large", JSON.stringify({ role: "user" }));
  addRequest.run("sess-large", 2_500_000_000, now - 1500, now - 500, 200, "turn-large");
  db.prepare("UPDATE model_usage SET reasoning_tokens = ? WHERE session_id = ?").run(1_200_000, "sess-large");
  await current.generate("sess-large", "final", 2_500_000_000);
  const tooltip = current.tooltips.get("sess-large");
  assert.match(tooltip, /^2\.5B tok\/s · 最近一段\n/);
  assert.match(tooltip, /\n\n打开 Super Workbench$/);
  assert.ok(tooltip.length <= 200);

  const localized = await load("3.19.0", "sess-large", "en-US");
  const english = localized.tooltips.get("sess-large");
  assert.match(english, /^2\.5B tok\/s · Last segment\n1 turn · 1 recorded segment last turn/);
  assert.ok(english.length <= 200);

  const late = await load("4.0.0", "sess-late", "en-US");
  const lateState = join(root, "sessions", "sess-late.json");
  writeFileSync(lateState, JSON.stringify({ ts: now, promptTs: now - 700 }));
  addMessage.run("sess-late", JSON.stringify({ role: "user" }));
  await late.generate("sess-late", "streaming", 30);
  assert.match(late.tooltips.get("sess-late"), /Waiting for request to finish/);
  await late.generate("sess-late", "final", 40);
  assert.match(late.tooltips.get("sess-late"), /^40\.0 tok\/s · Last segment/);
  assert.doesNotMatch(late.tooltips.get("sess-late"), /Waiting for request to finish/);
  addRequest.run("sess-late", 8, now - 650, now - 450, 30, "late-turn");
  for (let attempt = 0; attempt < 50 && !late.tooltips.get("sess-late").includes("1 recorded segment this turn"); attempt++) {
    await delay(25);
  }
  assert.match(late.tooltips.get("sess-late"), /1 recorded segment this turn/);

  writeFileSync(lateState, JSON.stringify({ ts: now, promptTs: now - 200 }));
  await late.generate("sess-late", "streaming", 35, "request-2");
  await late.generate("sess-late", "final", 50, "request-1");
  assert.match(late.tooltips.get("sess-late"), /^35\.0 tok\/s · Live estimate/);
  await late.generate("sess-late", "final", null, "request-2");
  assert.match(late.tooltips.get("sess-late"), /^40\.0 tok\/s · Last segment/);
  assert.doesNotMatch(late.tooltips.get("sess-late"), /Waiting for request to finish|Live estimate/);

  const system = await load("3.18.2", "sess-b", null);
  assert.equal(system.display.get("sess-b"), "112.6 tok/s");

  function writeTurnState(sessionId, source, promptTs = now - 1000) {
    const ts = source === "stop" ? now - 200 : promptTs;
    const timing = source === "stop" ? { submittedAt: promptTs } : { promptTs };
    writeFileSync(join(root, "sessions", sessionId + ".json"), JSON.stringify({ sessionId, ts, source, ...timing }));
  }

  writeTurnState("sess-no-first", "stop");
  addTurnUsage.run("sess-no-first", "turn-no-first", 50, 125, 25, 250, null, now - 250);
  const withoutFirst = {
    state: "complete", durationMs: null, effectiveTps: null, generationTps: null, outputTokens: 50,
    inputTokens: 125, cacheReadTokens: 25, cacheHitPercent: 20, ttftMs: 250, requests: null,
    contextUsagePercent: undefined,
  };
  assert.deepEqual(await panelRead("sess-no-first"), withoutFirst);
  addRequest.run("sess-no-first", 50, null, now - 300, 250, "turn-no-first");
  assert.deepEqual(await panelRead("sess-no-first"), withoutFirst);

  addRequest.run("sess-no-output", 100, now - 1600, now - 600, 120, "turn-no-output");
  addRequest.run("sess-no-output", null, null, now - 300, null, "turn-no-output");
  setLogicalId.run("native-measured", "sess-no-output", now - 600);
  setLogicalId.run("native-uncounted", "sess-no-output", now - 300);
  addTurnUsage.run("sess-no-output", "turn-no-output", null, 200, 0, 120, 2, now - 250);
  db.prepare("UPDATE turn_usage SET started_at = ? WHERE session_id = ?").run(now - 1850, "sess-no-output");
  writeTurnState("sess-no-output", "stop", now - 2000);
  assert.deepEqual(await panelRead("sess-no-output"), {
    state: "complete", durationMs: 1800, effectiveTps: null, generationTps: 100, outputTokens: null,
    inputTokens: 200, cacheReadTokens: null, cacheHitPercent: null, ttftMs: 120, requests: 2,
    contextUsagePercent: undefined,
  });
  const partialCounters = queryTurn("sess-no-output", { composer: true }).turn;
  assert.equal(partialCounters.totalOutput, null);
  assert.equal(partialCounters.totalMs, 1800);
  assert.equal(partialCounters.totalMsEstimated, false);
  assert.equal(partialCounters.tokPerSec, 100);
  const partialRate = (await dashboard.tools.sessions.run({}, {
    view: { sessionId: "sess-no-output" },
  })).focusedSession.turn;
  assert.equal(partialRate.requests, 2);
  assert.equal(partialRate.rated, 1);
  assert.equal(partialRate.tokPerSec, 100);
  assert.equal(partialRate.requestDerived, undefined);
  const cli = fileURLToPath(new URL("../plugins/zcode/scripts/token-rate.mjs", import.meta.url));
  const { turn: legacyCounters } = JSON.parse(execFileSync(process.execPath, [cli, "--turn", "--json"], {
    env: { ...process.env, ZCODE_SESSION_ID: "sess-no-output" },
  }));
  assert.equal(legacyCounters.totalOutput, 100);
  assert.equal(legacyCounters.requests, 2);
  assert.equal(legacyCounters.totalMs, 1800);
  assert.equal(legacyCounters.totalMsEstimated, false);

  for (const [label, raw, stored, expected] of [
    ["missing", "{}", 0, null],
    ["explicit-zero", '{"cacheReadTokens":0}', 0, 0],
    ["positive", '{"cacheReadTokens":30}', 30, 25],
    ["mismatch", '{"cacheReadTokens":30}', 0, null],
    ["invalid", "{", 0, null],
  ]) {
    const sid = "cache-" + label;
    addRequest.run(sid, 60, now - 700, now - 350, 120, "cache-turn");
    setLogicalId.run("cache-request", sid, now - 350);
    db.prepare("UPDATE model_usage SET input_tokens = 120, cache_read_input_tokens = ?, raw_usage_json = ? WHERE session_id = ?")
      .run(stored, raw, sid);
    addTurnUsage.run(sid, "cache-turn", 60, 120, stored, 120, 1, now - 250);
    writeTurnState(sid, "stop");
    const reading = await panelRead(sid);
    assert.equal(reading.cacheHitPercent, expected, label + ": panel");
    assert.equal(reading.cacheReadTokens, expected === null ? null : stored, label + ": details");
    assert.doesNotMatch(JSON.stringify(reading), /raw_usage_json|reported_cache_zero/);
    assert.equal(queryTurn(sid, { composer: true }).turn.cacheHitPercent, expected, label + ": history");
    db.prepare("DELETE FROM turn_usage WHERE session_id = ?").run(sid);
    assert.equal(queryTurn(sid, { composer: true }).turn.cacheHitPercent, expected, label + ": request fallback");
  }

  for (const stored of [0, 30]) {
    const sid = "no-input-" + stored;
    addRequest.run(sid, 60, now - 700, now - 350, 120, "no-input");
    setLogicalId.run("request", sid, now - 350);
    db.prepare("UPDATE model_usage SET input_tokens = NULL, cache_read_input_tokens = ?, raw_usage_json = ? WHERE session_id = ?")
      .run(stored, JSON.stringify({ cacheReadTokens: stored }), sid);
    addTurnUsage.run(sid, "no-input", 60, null, stored, 120, 1, now - 250);
    writeTurnState(sid, "stop");
    const reading = await panelRead(sid);
    assert.equal(reading.cacheReadTokens, stored);
    assert.equal(reading.cacheHitPercent, null);
  }

  const setCache = db.prepare("UPDATE model_usage SET input_tokens = 120, cache_read_input_tokens = ?," +
    " raw_usage_json = ? WHERE session_id = ? AND completed_at = ?");
  for (const [label, raw, expected] of [["missing", "{}", null], ["explicit", '{"cacheReadTokens":0}', 12.5]]) {
    await t.test("mixed cache counters: " + label, async () => {
      const sid = "mixed-cache-" + label;
      addRequest.run(sid, 60, now - 1500, now - 1100, 120, "mixed");
      addRequest.run(sid, 60, now - 700, now - 300, 120, "mixed");
      setLogicalId.run("A", sid, now - 1100);
      setLogicalId.run("B", sid, now - 300);
      setCache.run(30, '{"cacheReadTokens":30}', sid, now - 1100);
      setCache.run(0, raw, sid, now - 300);
      addTurnUsage.run(sid, "mixed", 120, 240, 30, 120, 2, now - 250);
      writeTurnState(sid, "stop", now - 2000);
      const panel = await panelRead(sid);
      const history = queryTurn(sid, { composer: true }).turn;
      db.prepare("DELETE FROM turn_usage WHERE session_id = ?").run(sid);
      const fallback = queryTurn(sid, { composer: true }).turn;
      assert.equal(panel.cacheReadTokens, 30);
      assert.deepEqual([panel.cacheHitPercent, history.cacheHitPercent, fallback.cacheHitPercent],
        [expected, expected, expected]);
    });
  }

  await t.test("legacy request subset preserves native cache uncertainty", async () => {
    const sid = "partial-cache";
    addRequest.run(sid, 60, now - 700, now - 300, 120, "partial");
    setCache.run(0, '{"cacheReadTokens":0}', sid, now - 300);
    addTurnUsage.run(sid, "partial", 120, 240, 0, 120, null, now - 250);
    writeTurnState(sid, "stop");
    const history = queryTurn(sid, { composer: true }).turn;
    assert.equal(history.rated, 1);
    assert.equal(history.genMs, 400);
    assert.equal(history.totalMsEstimated, true);
    assert.equal((await panelRead(sid)).cacheHitPercent, null);
    assert.equal(history.cacheHitPercent, null);

    assert.equal((await panelRead(sid)).cacheReadTokens, null);
    db.prepare("UPDATE turn_usage SET input_tokens = NULL WHERE session_id = ?").run(sid);
    assert.equal(queryTurn(sid, { composer: true }).turn.cacheHitPercent, null);
    db.prepare("UPDATE turn_usage SET input_tokens = 240, cache_read_input_tokens = 30 WHERE session_id = ?").run(sid);
    assert.equal((await panelRead(sid)).cacheHitPercent, 12.5);
    assert.equal(queryTurn(sid, { composer: true }).turn.cacheHitPercent, 12.5);
  });

  const sparseSid = "sess-sparse-legacy-rollup";
  addRequest.run(sparseSid, 40, now - 3000, now - 2600, 100, "legacy-sparse");
  addRequest.run(sparseSid, 60, now - 2000, now - 1600, 100, "legacy-sparse");
  db.prepare("UPDATE model_usage SET raw_usage_json = ? WHERE session_id = ? AND completed_at = ?")
    .run('{"cacheReadTokens":0}', sparseSid, now - 1600);
  db.prepare("UPDATE model_usage SET cache_read_input_tokens = 50 WHERE session_id = ? AND completed_at = ?")
    .run(sparseSid, now - 2600);
  addTurnUsage.run(sparseSid, "legacy-sparse", null, null, null, null, null, now - 1500);
  db.prepare("UPDATE turn_usage SET reasoning_tokens = NULL WHERE session_id = ?").run(sparseSid);
  await current.switchTo(sparseSid);
  assert.match(current.tooltips.get(sparseSid), /最近一轮已记录 2 段.*\n.*首字 0\.1 秒 · 总用时 ≈1\.5 秒/);
  assert.match(current.tooltips.get(sparseSid), /缓存命中率 25%/);
  const sparseHistory = (await dashboard.tools.sessions.run({}, { view: { sessionId: sparseSid } })).focusedSession.turn;
  assert.equal(sparseHistory.requests, 2);
  assert.equal(sparseHistory.totalOutput, 100);
  assert.equal(sparseHistory.totalReasoning, 0);
  assert.equal(sparseHistory.genMs, 800);
  assert.equal(sparseHistory.rated, 2);
  assert.equal(sparseHistory.tokPerSec, 125);
  assert.equal(sparseHistory.peak, 150);
  assert.equal(sparseHistory.spark.length, 2);
  assert.equal(sparseHistory.requestDerived, true);
  const sparsePanel = await panelRead(sparseSid);
  assert.equal(sparsePanel.outputTokens, null);
  assert.equal(sparsePanel.requests, null);
  assert.equal(sparsePanel.generationTps, null);
  assert.equal(sparsePanel.durationMs, null);
  db.prepare("UPDATE turn_usage SET output_tokens = 140, reasoning_tokens = 0, input_tokens = 200," +
    " cache_read_input_tokens = 60, time_to_first_token_ms = 200, model_request_count = 2 WHERE session_id = ?").run(sparseSid);
  const completeLegacyHistory = (await dashboard.tools.sessions.run({}, { view: { sessionId: sparseSid } })).focusedSession.turn;
  assert.equal(completeLegacyHistory.totalOutput, 140);
  assert.equal(completeLegacyHistory.ttftMs, 200);
  assert.equal(completeLegacyHistory.cacheHitPercent, 30);
  assert.equal(completeLegacyHistory.tokPerSec, 125);
  assert.equal(completeLegacyHistory.peak, 150);
  assert.equal(completeLegacyHistory.spark, sparseHistory.spark);
  assert.equal(completeLegacyHistory.requestDerived, true);
  assert.equal((await panelRead(sparseSid)).generationTps, null);

  const modernSid = "sess-sparse-modern-rollup";
  addRequest.run(modernSid, 40, now - 3000, now - 2600, 100, "modern-sparse");
  setLogicalId.run("modern-sparse-request", modernSid, now - 2600);
  addTurnUsage.run(modernSid, "modern-sparse", 140, null, null, null, 2, now - 1500);
  const modernTurn = queryTurn(modernSid, { composer: true }).turn;
  assert.equal(modernTurn.requests, 2);
  assert.equal(modernTurn.totalOutput, 140);
  assert.equal(modernTurn.ttftMs, null);
  assert.equal(modernTurn.tokPerSec, null);
  assert.equal(modernTurn.requestDerived, undefined);

  writeTurnState("sess-row-id", "prompt-submit");
  await current.generate("sess-row-id", "final", null, "generic-id");
  addRequest.run("sess-row-id", 10, now - 800, now - 300, 120, "turn-row-id");
  writeTurnState("sess-row-id", "stop");
  db.prepare("UPDATE model_usage SET id = ? WHERE session_id = ?").run("generic-id", "sess-row-id");
  assert.deepEqual(await panelRead("sess-row-id"), { state: "unavailable" });
  addTurnUsage.run("sess-row-id", "turn-row-id", 80, 100, 0, 120, null, now - 250);
  const aggregate = await panelRead("sess-row-id");
  assert.equal(aggregate.state, "complete");
  assert.equal(aggregate.outputTokens, 80);
  assert.equal(aggregate.requests, null);

  db.exec("BEGIN EXCLUSIVE");
  try {
    for (const sessionId of ["sess-b", "sess-a"]) {
      await assert.rejects(() => reopenedPanel.run({}, { view: { sessionId } }), /Could not read session performance/);
    }
  } finally {
    db.exec("ROLLBACK");
  }
  assert.equal((await reopenedPanel.run({}, { view: { sessionId: "sess-a" } })).lastCompleted.outputTokens, 1720);
  for (const [sessionId, cached, raw, expected] of [
    ["sess-tiny-cache", 1, '{"cacheReadTokens":1}', "Cache hit rate <0.1%"],
    ["sess-zero-cache", 0, '{"cacheReadTokens":0}', "Cache hit rate 0%"],
    ["sess-no-cache-data", 0, null, null],
  ]) {
    addRequest.run(sessionId, 10, now - 4000, now - 3900, 50, "turn-cache");
    db.prepare("UPDATE model_usage SET input_tokens = 30000, cache_read_input_tokens = ?, raw_usage_json = ? WHERE session_id = ?")
      .run(cached, raw, sessionId);
    const sample = await load("3.18.2", sessionId, "en-US");
    const hover = sample.tooltips.get(sessionId).split("\n");
    assert.equal(hover.find(line => line.startsWith("Cache hit")) ?? null, expected);
  }

  db.exec("ALTER TABLE model_usage RENAME COLUMN turn_id TO invalid_turn_id");
  const legacy = (await load("3.18.2", "sess-b")).views.get("session-performance").tools.session_performance;
  assert.deepEqual(await legacy.run({}, { view: { sessionId: "sess-b" } }), { state: "empty" });
  assert.deepEqual(await legacy.run({}, { view: { sessionId: "sess-no-first" } }), withoutFirst);
  assert.deepEqual(await legacy.run({}, { view: { sessionId: "sess-row-id" } }), {
    ...aggregate, durationMs: null, effectiveTps: null,
  });
  assert.deepEqual(await legacy.run({}, { view: { sessionId: "sess-a" } }), {
    ...historical, lastCompleted: { ...historical.lastCompleted, generationTps: null },
  });
});
