import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { spawnSync } from "node:child_process";

process.removeAllListeners("warning");
process.on("warning", () => {});

const PLUGIN = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "plugins", "zcode");

const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "tps-session-test-"));
const dbFile = path.join(tmp, "db.sqlite");
process.env.ZCODE_USAGE_DB = dbFile;
process.env.TOKEN_RATE_WINDOW = "5";
process.env.TOKEN_RATE_HIST = "10";
process.env.TOKEN_RATE_MIN_MS = "100";
process.env.TOKEN_RATE_MAX_MS = "60000";
process.env.TPS_MONITOR_STATE_FILE = path.join(tmp, "state.json");

const DIR_A = path.join(tmp, "proj-a");
const DIR_B = path.join(tmp, "proj-b");
const T0 = Date.now() - 60000;

const { DatabaseSync } = await import("node:sqlite");
{
  const db = new DatabaseSync(dbFile);
  db.exec(`CREATE TABLE model_usage (
    session_id TEXT, status TEXT, query_source TEXT, model_id TEXT,
    output_tokens INTEGER, reasoning_tokens INTEGER, input_tokens INTEGER, cache_read_input_tokens INTEGER,
    first_token_at INTEGER, completed_at INTEGER, time_to_first_token_ms INTEGER, turn_id TEXT)`);
  db.exec(`CREATE TABLE session (
    id TEXT PRIMARY KEY, directory TEXT NOT NULL, time_created INTEGER NOT NULL,
    time_updated INTEGER NOT NULL, time_deleted INTEGER)`);
  const ins = db.prepare(
    "INSERT INTO model_usage VALUES (?, 'completed', 'main_turn', 'test-model', ?, 0, 120000, 118000, ?, ?, ?, ?)"
  );
  ins.run("sA", 80, T0 + 6500, T0 + 7000, 450, "t_a");
  ins.run("sA", 220, T0 + 9000, T0 + 10100, 600, "t_a");
  ins.run("sB", 100, T0 + 12000, T0 + 13000, 500, "t_b");
  db.prepare("INSERT INTO session VALUES (?, ?, ?, ?, NULL)").run("sA_old", DIR_A, T0, T0 + 1000);
  db.prepare("INSERT INTO session VALUES (?, ?, ?, ?, NULL)").run("sA", DIR_A, T0, T0 + 20000);
  db.prepare("INSERT INTO session VALUES (?, ?, ?, ?, NULL)").run("sB", DIR_B, T0, T0 + 30000);
  db.prepare("INSERT INTO session VALUES (?, ?, ?, ?, ?)").run("sDel", DIR_A, T0, T0 + 50000, T0 + 50000);
  db.close();
}

const sessionsDir = path.join(tmp, "tps-monitor.sessions");
const globalStateFile = process.env.TPS_MONITOR_STATE_FILE;

const { resolveSessionIdByCwd, readTurnState, turnCutoff, sessionStateFile, readSessionState, recordPrompt, recordStop, readGlobalState } = await import(
  pathToFileURL(path.join(PLUGIN, "scripts", "lib", "session.mjs")).href
);
const { queryTurn } = await import(pathToFileURL(path.join(PLUGIN, "scripts", "token-rate.mjs")).href);

function writeSessionState(sid, fields) {
  fs.mkdirSync(sessionsDir, { recursive: true });
  fs.writeFileSync(path.join(sessionsDir, `${sid}.json`), JSON.stringify(fields));
}

function writeGlobalState(fields) {
  fs.writeFileSync(globalStateFile, JSON.stringify(fields));
}

function runHook(script, payload, args = []) {
  const env = { ...process.env };
  delete env.ZCODE_SESSION_ID;
  delete env.CLAUDE_SESSION_ID;
  env.HOME = tmp;
  env.USERPROFILE = tmp;
  return spawnSync(process.execPath, [...args, path.join(PLUGIN, "hooks", script)], {
    input: JSON.stringify(payload),
    encoding: "utf8",
    env,
    timeout: 15000,
  });
}

test("resolveSessionIdByCwd:directory 精确匹配,取 time_updated 最新,跳过已删除行", () => {
  const db = new DatabaseSync(dbFile, { readOnly: true });
  try {
    assert.equal(resolveSessionIdByCwd(db, DIR_A), "sA");
    assert.equal(resolveSessionIdByCwd(db, DIR_B), "sB");
    assert.equal(resolveSessionIdByCwd(db, path.join(tmp, "no-such-dir")), null);
    assert.equal(resolveSessionIdByCwd(db, null), null);
  } finally {
    db.close();
  }
});

test("resolveSessionIdByCwd:旧库无 session 表 → 返回 null 不抛错", () => {
  const legacy = new DatabaseSync(path.join(tmp, "legacy.sqlite"));
  legacy.exec("CREATE TABLE model_usage (session_id TEXT)");
  try {
    assert.equal(resolveSessionIdByCwd(legacy, DIR_A), null);
  } finally {
    legacy.close();
  }
});

test("无显式会话:process.cwd() 命中 session 表 → 优先于状态文件与全局最新", async () => {
  const cwdDbFile = path.join(tmp, "cwd.sqlite");
  const db = new DatabaseSync(cwdDbFile);
  db.exec(`CREATE TABLE model_usage (
    session_id TEXT, status TEXT, query_source TEXT, model_id TEXT,
    output_tokens INTEGER, reasoning_tokens INTEGER, input_tokens INTEGER, cache_read_input_tokens INTEGER,
    first_token_at INTEGER, completed_at INTEGER, time_to_first_token_ms INTEGER, turn_id TEXT)`);
  db.exec(`CREATE TABLE session (
    id TEXT PRIMARY KEY, directory TEXT NOT NULL, time_created INTEGER NOT NULL,
    time_updated INTEGER NOT NULL, time_deleted INTEGER)`);
  db.prepare("INSERT INTO session VALUES ('sCwd', ?, ?, ?, NULL)").run(process.cwd(), T0, T0 + 40000);
  db.close();
  writeGlobalState({ sessionId: "sB", ts: Date.now(), source: "test" });
  const prevDb = process.env.ZCODE_USAGE_DB;
  process.env.ZCODE_USAGE_DB = cwdDbFile;
  try {
    const mod = await import(pathToFileURL(path.join(PLUGIN, "scripts", "token-rate.mjs")).href + "?cwd");
    assert.equal(mod.queryTurn(null).sessionId, "sCwd");
  } finally {
    process.env.ZCODE_USAGE_DB = prevDb;
  }
});

test("无显式会话:cwd 查不到(session 表存在但无匹配)→ 回退状态文件", () => {
  writeGlobalState({ sessionId: "sA", ts: Date.now(), source: "test" });
  assert.equal(queryTurn(null).sessionId, "sA");
});

test("无显式会话:再无状态文件 → 回退全局最新完成请求", () => {
  fs.rmSync(globalStateFile, { force: true });
  assert.equal(queryTurn(null).sessionId, "sB");
});

test("prompt-submit 钩子:写入本会话分文件与全局文件,输出严格 JSON", () => {
  const res = runHook("prompt-submit.mjs", { session_id: "sA", cwd: DIR_A }, ["--no-experimental-sqlite"]);
  assert.equal(res.status, 0, res.stderr);
  const out = JSON.parse(res.stdout);
  assert.equal(out.hookSpecificOutput.hookEventName, "UserPromptSubmit");
  assert.match(out.hookSpecificOutput.additionalContext, /取消之前的自动收尾统计指令/);
  assert.doesNotMatch(out.hookSpecificOutput.additionalContext, /token-rate\.mjs/);
  const st = JSON.parse(fs.readFileSync(path.join(sessionsDir, "sA.json"), "utf8"));
  assert.equal(st.sessionId, "sA");
  assert.equal(st.source, "prompt-submit");
  assert.equal(st.cwd, DIR_A);
  assert.ok(Number.isFinite(st.promptTs) && st.promptTs <= Date.now());
  const g = JSON.parse(fs.readFileSync(globalStateFile, "utf8"));
  assert.equal(g.sessionId, "sA");
});

test("session-start 钩子:同样写分文件+全局,输出严格 JSON", () => {
  const stopped = Date.now() - 100;
  const window = { submittedAt: stopped - 1000, ts: stopped };
  writeSessionState("sB", { sessionId: "sB", cwd: DIR_B, source: "stop", ...window });
  const res = runHook("session-start.mjs", { session_id: "sB", cwd: DIR_B }, ["--no-experimental-sqlite"]);
  assert.equal(res.status, 0, res.stderr);
  const out = JSON.parse(res.stdout);
  assert.equal(out.hookSpecificOutput.hookEventName, "SessionStart");
  assert.equal(out.hookSpecificOutput.additionalContext, "");
  const st = JSON.parse(fs.readFileSync(path.join(sessionsDir, "sB.json"), "utf8"));
  assert.equal(st.sessionId, "sB");
  assert.equal(st.source, "session-start");
  assert.ok(Number.isFinite(st.ts));
  assert.equal(st.promptTs, undefined);
  assert.deepEqual(st.pendingStop, window);
  assert.equal(JSON.parse(fs.readFileSync(globalStateFile, "utf8")).sessionId, "sB");
});

test("Stop 钩子:只更新本会话分文件,绝不覆写全局状态文件", () => {
  const PROMPT_AT = Date.now() - 5000;
  writeGlobalState({
    sessionId: "sB", cwd: DIR_B, ts: Date.now() - 1000,
    promptTs: Date.now() - 1000, source: "prompt-submit",
  });
  const before = fs.readFileSync(globalStateFile, "utf8");
  writeSessionState("sA", {
    sessionId: "sA", cwd: DIR_A, ts: PROMPT_AT, promptTs: PROMPT_AT, source: "prompt-submit",
  });
  const res = runHook("stop.mjs", { session_id: "sA", cwd: DIR_A });
  assert.equal(res.status, 0, res.stderr);
  assert.equal(res.stdout.trim(), "");
  assert.equal(fs.readFileSync(globalStateFile, "utf8"), before);
  const st = JSON.parse(fs.readFileSync(path.join(sessionsDir, "sA.json"), "utf8"));
  assert.equal(st.sessionId, "sA");
  assert.equal(st.source, "stop");
  assert.equal(st.submittedAt, PROMPT_AT);
  assert.equal(st.promptTs, undefined);
  assert.ok(st.ts >= PROMPT_AT);
  assert.equal(runHook("stop.mjs", { session_id: "sA", cwd: DIR_A }).status, 0);
  assert.deepEqual(JSON.parse(fs.readFileSync(path.join(sessionsDir, "sA.json"), "utf8")), st);
});

test("Stop preserves earlier windows without treating a legacy startup as a submit", () => {
  const sid = "startup-only";
  const startup = Date.now() - 20 * 60_000;
  const priorStop = { submittedAt: startup - 5000, ts: startup - 4000 };
  const pendingStop = { submittedAt: startup - 3000, ts: startup - 2000 };
  writeSessionState(sid, {
    sessionId: sid, cwd: DIR_A, source: "session-start", ts: startup, promptTs: startup, priorStop, pendingStop,
  });
  const res = runHook("stop.mjs", { session_id: sid, cwd: DIR_A });
  assert.equal(res.status, 0, res.stderr);
  const stopped = JSON.parse(fs.readFileSync(path.join(sessionsDir, sid + ".json"), "utf8"));
  assert.equal(stopped.source, "stop");
  assert.equal(stopped.promptTs, startup);
  assert.equal(stopped.submittedAt, undefined);
  assert.deepEqual(stopped.priorStop, priorStop);
  assert.deepEqual(stopped.pendingStop, pendingStop);
});

test("--current 守卫:提问时刻取本会话分文件,其他会话覆写全局文件不影响判定", () => {
  writeGlobalState({
    sessionId: "sB", cwd: DIR_B, ts: Date.now(), promptTs: T0 - 30000, source: "prompt-submit",
  });
  writeSessionState("sA", {
    sessionId: "sA", cwd: DIR_A, ts: Date.now(), promptTs: Date.now(), source: "prompt-submit",
  });
  const r = queryTurn("sA", { current: true });
  assert.equal(r.noCurrentTurnData, true);
  assert.equal(r.turn, null);
});

test("--current 守卫:分文件 promptTs 早于本问数据 → 正常返回(全局文件更晚也不拦截)", () => {
  writeGlobalState({
    sessionId: "sB", cwd: DIR_B, ts: Date.now(), promptTs: Date.now() + 60000, source: "prompt-submit",
  });
  writeSessionState("sA", {
    sessionId: "sA", cwd: DIR_A, ts: Date.now(), promptTs: T0 - 30000, source: "prompt-submit",
  });
  const r = queryTurn("sA", { current: true });
  assert.equal(r.noCurrentTurnData, undefined);
  assert.equal(r.turn.tokPerSec, 187.5);
});

test("Current-turn cutoff falls back to a matching global session record", () => {
  fs.rmSync(path.join(sessionsDir, "sB.json"), { force: true });
  writeGlobalState({ sessionId: "sB", ts: Date.now(), promptTs: T0 + 123, source: "test" });
  assert.equal(turnCutoff(readTurnState("sB")), T0 + 123);
  assert.equal(turnCutoff(readTurnState("unrelated")), null);
});

test("同目录多会话:全局显式记录(cwd 匹配)优先于 time_updated 最新的 actor 会话", async () => {
  const sharedDbFile = path.join(tmp, "shared-dir.sqlite");
  const NOW = Date.now();
  {
    const db = new DatabaseSync(sharedDbFile);
    db.exec(`CREATE TABLE model_usage (
      session_id TEXT, status TEXT, query_source TEXT, model_id TEXT,
      output_tokens INTEGER, reasoning_tokens INTEGER, input_tokens INTEGER, cache_read_input_tokens INTEGER,
      first_token_at INTEGER, completed_at INTEGER, time_to_first_token_ms INTEGER, turn_id TEXT)`);
    db.exec(`CREATE TABLE session (
      id TEXT PRIMARY KEY, directory TEXT NOT NULL, time_created INTEGER NOT NULL,
      time_updated INTEGER NOT NULL, time_deleted INTEGER)`);
    const insU = db.prepare(
      "INSERT INTO model_usage VALUES (?, 'completed', 'main_turn', 'test-model', ?, 0, 120000, 118000, ?, ?, ?, ?)");
    insU.run("sMain", 500, NOW - 5000, NOW - 2000, 500, "t_main");
    insU.run("sActor", 900, NOW - 1000, NOW + 1000, 400, "t_actor");
    db.prepare("INSERT INTO session VALUES (?, ?, ?, ?, NULL)").run("sMain", process.cwd(), T0, NOW - 6000);
    db.prepare("INSERT INTO session VALUES (?, ?, ?, ?, NULL)").run("sActor", process.cwd(), T0, NOW);
    db.close();
  }
  {
    const db = new DatabaseSync(sharedDbFile, { readOnly: true });
    try {
      assert.equal(resolveSessionIdByCwd(db, process.cwd()), "sActor");
    } finally {
      db.close();
    }
  }
  writeGlobalState({
    sessionId: "sMain", cwd: process.cwd(),
    ts: NOW - 10000, promptTs: NOW - 10000, source: "prompt-submit",
  });
  writeSessionState("sMain", {
    sessionId: "sMain", cwd: process.cwd(),
    ts: NOW - 10000, promptTs: NOW - 10000, source: "prompt-submit",
  });
  const prevDb = process.env.ZCODE_USAGE_DB;
  process.env.ZCODE_USAGE_DB = sharedDbFile;
  let sharedMod;
  try {
    sharedMod = await import(pathToFileURL(path.join(PLUGIN, "scripts", "token-rate.mjs")).href + "?shared");
  } finally {
    process.env.ZCODE_USAGE_DB = prevDb;
  }
  const r = sharedMod.queryTurn(null, { current: true });
  assert.equal(r.sessionId, "sMain");
  assert.equal(r.turn.tokPerSec, 166.7);
});

test("同目录多会话:全局记录目录不匹配 → 退回 cwd 解析(跨目录隔离不变)", async () => {
  writeGlobalState({
    sessionId: "sB", cwd: DIR_B, ts: Date.now(), promptTs: Date.now(), source: "prompt-submit",
  });
  const sharedMod = await import(pathToFileURL(path.join(PLUGIN, "scripts", "token-rate.mjs")).href + "?shared");
  assert.equal(sharedMod.queryTurn(null).sessionId, "sActor");
});

test("sessionStateFile 与读写函数拒绝路径穿越和分隔符", async () => {
  const escapedTarget = path.join(path.dirname(sessionsDir), "escaped-target.json");
  fs.rmSync(escapedTarget, { force: true });
  const beforeGlobal = readGlobalState();
  for (const badSid of ["../escaped-target", "..", ".", "a/b", "a\\b", "foo\0bar"]) {
    assert.throws(() => sessionStateFile(badSid), /invalid session id/);
    assert.equal(readSessionState(badSid), null);
    await recordPrompt(badSid, DIR_A, "prompt-submit");
    await recordStop(badSid, DIR_A);
  }
  assert.equal(fs.existsSync(escapedTarget), false);
  assert.deepEqual(readGlobalState(), beforeGlobal);
});

test("同目录多会话:全局记录过期(TTL)→ 退回 cwd 解析", async () => {
  writeGlobalState({
    sessionId: "sMain", cwd: process.cwd(),
    ts: Date.now() - 8 * 24 * 3600 * 1000, promptTs: Date.now() - 8 * 24 * 3600 * 1000,
    source: "prompt-submit",
  });
  const sharedMod = await import(pathToFileURL(path.join(PLUGIN, "scripts", "token-rate.mjs")).href + "?shared");
  assert.equal(sharedMod.queryTurn(null).sessionId, "sActor");
});

test("sessionStateFile 与读写函数拒绝路径穿越和分隔符", async () => {
  const escapedTarget = path.join(path.dirname(sessionsDir), "escaped-target.json");
  fs.rmSync(escapedTarget, { force: true });
  const beforeGlobal = readGlobalState();
  for (const badSid of ["../escaped-target", "..", ".", "a/b", "a\\b", "foo\0bar"]) {
    assert.throws(() => sessionStateFile(badSid), /invalid session id/);
    assert.equal(readSessionState(badSid), null);
    await recordPrompt(badSid, DIR_A, "prompt-submit");
    await recordStop(badSid, DIR_A);
  }
  assert.equal(fs.existsSync(escapedTarget), false);
  assert.deepEqual(readGlobalState(), beforeGlobal);
});
