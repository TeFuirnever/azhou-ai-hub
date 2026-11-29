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

const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "tps-sessions-test-"));
const dbFile = path.join(tmp, "db.sqlite");
process.env.ZCODE_USAGE_DB = dbFile;
process.env.TOKEN_RATE_MIN_MS = "100";
process.env.TOKEN_RATE_MAX_MS = "60000";

const DIR_A = path.join(tmp, "proj-a");
const DIR_B = path.join(tmp, "proj-b");
const DIR_C = path.join(tmp, "proj-c");
const DIR_D = path.join(tmp, "proj-old");
const NOW = Date.now();
const T0 = NOW - 15 * 60_000;

const { DatabaseSync } = await import("node:sqlite");
function buildDb(file) {
  const db = new DatabaseSync(file);
  db.exec(`CREATE TABLE model_usage (
    session_id TEXT, status TEXT, query_source TEXT, model_id TEXT,
    output_tokens INTEGER, reasoning_tokens INTEGER, input_tokens INTEGER, cache_read_input_tokens INTEGER,
    first_token_at INTEGER, completed_at INTEGER, time_to_first_token_ms INTEGER, turn_id TEXT)`);
  return db;
}
{
  const db = buildDb(dbFile);
  db.exec(`CREATE TABLE session (
    id TEXT PRIMARY KEY, directory TEXT NOT NULL, time_created INTEGER NOT NULL,
    time_updated INTEGER NOT NULL, time_deleted INTEGER)`);
  const ins = db.prepare(
    "INSERT INTO model_usage VALUES (?, 'completed', ?, 'test-model', ?, 0, 120000, 118000, ?, ?, ?, ?)"
  );
  ins.run("sA", "main_turn", 60, T0 + 1000, T0 + 1500, 400, "t_a0");
  ins.run("sA", "main_turn", 80, T0 + 6500, T0 + 7000, 450, "t_a");
  ins.run("sA", "main_turn", 220, T0 + 9000, T0 + 10100, 600, "t_a");
  ins.run("sActor", "subagent", 450, T0 + 8000, T0 + 9000, 300, "t_ac");
  ins.run("sB", "main_turn", 100, NOW - 4000, NOW - 3000, 500, "t_b");
  ins.run("sOld", "main_turn", 500, NOW - 25 * 3600_000, NOW - 25 * 3600_000 + 1000, 400, "t_old");
  const sess = db.prepare("INSERT INTO session VALUES (?, ?, ?, ?, ?)");
  sess.run("sA", DIR_A, T0, T0 + 10100, null);
  sess.run("sActor", DIR_A, T0, T0 + 9000, null);
  sess.run("sB", DIR_B, T0, NOW - 3000, null);
  sess.run("sNew", DIR_C, NOW, NOW, null);
  sess.run("sOld", DIR_D, NOW - 25 * 3600_000, NOW - 25 * 3600_000, null);
  db.exec("CREATE TABLE part (session_id TEXT, time_updated INTEGER, data TEXT)");
  db.prepare("INSERT INTO part VALUES (?, ?, ?)").run(
    "sNew",
    NOW - 1000,
    JSON.stringify({ type: "tool", state: { status: "running" } })
  );
  db.close();
}

const { querySessions, queryTurn } = await import(pathToFileURL(path.join(PLUGIN, "scripts", "token-rate.mjs")).href);

test("会话枚举:窗口内全出现、窗口外不出现,按最近活动排序", () => {
  const r = querySessions({ fresh: true });
  const ids = r.sessions.map((s) => s.sessionId);
  for (const want of ["sA", "sActor", "sB", "sNew"]) assert.ok(ids.includes(want), `${want} 应在泳道中`);
  assert.ok(!ids.includes("sOld"), "24h 窗口外的会话不该出现");
  assert.equal(ids[0] === "sB" || ids[0] === "sNew", true, "最新活动应排第一");
  assert.equal(r.sessions[r.sessions.length - 1].sessionId, "sActor", "活动最旧的 actor 应排最后");
  assert.equal(r.total >= 4, true, "total 不少于泳道数");
});

test("a scoped session is returned outside the recent-session limit", () => {
  const recent = querySessions({ fresh: true, laneMax: 1 });
  const scoped = querySessions({ fresh: true, laneMax: 1, focusedSessionId: "sA" });
  assert.deepEqual(scoped.sessions, recent.sessions);
  assert.equal(scoped.focusedSession.sessionId, "sA");
  assert.equal(scoped.focusedSession.turn.tokPerSec, 187.5);
  const missing = querySessions({ fresh: true, laneMax: 1, focusedSessionId: "missing" });
  assert.equal(missing.focusedSession, null);
});

test("每会话独立统计:同目录主会话与 actor 互不串数据,口径 main_turn 优先", () => {
  const r = querySessions({ fresh: true });
  const by = Object.fromEntries(r.sessions.map((s) => [s.sessionId, s]));
  const a = by.sA;
  assert.equal(a.cwd, DIR_A);
  assert.equal(a.label, "proj-a");
  assert.equal(a.session.totalOutput, 360);
  assert.equal(a.session.requests, 3);
  assert.equal(a.turn.requests, 2);
  assert.equal(a.turn.tokPerSec, 187.5);
  const q = queryTurn("sA");
  assert.equal(q.turn.tokPerSec, a.turn.tokPerSec);
  const ac = by.sActor;
  assert.equal(ac.session.totalOutput, 450);
  assert.equal(ac.turn.tokPerSec, 450);
  assert.notEqual(ac.session.totalOutput, a.session.totalOutput, "actor 与主会话统计必须隔离");
  assert.equal(by.sB.session.totalOutput, 100);
});

test("status 三态:generating(完成段 8s 内 / part running)、active、idle;新会话占空泳道", () => {
  const r = querySessions({ fresh: true });
  const by = Object.fromEntries(r.sessions.map((s) => [s.sessionId, s]));
  assert.equal(by.sB.status, "generating", "3 秒前完成段 → generating");
  assert.equal(by.sNew.status, "generating", "part 表 running 工具 → generating");
  assert.equal(by.sA.status, "idle", "15 分钟前的活动 → idle");
  assert.ok(by.sNew.session === null && by.sNew.latest === null && by.sNew.turn === null, "新会话为空泳道");
  assert.equal(by.sNew.label, "proj-c");
});

test("增量缓存:首轮后新插入的行,第二次调用可见且累计正确", () => {
  const first = querySessions();
  const before = first.sessions.find((s) => s.sessionId === "sA");
  assert.equal(before.session.totalOutput, 360);
  const db = new DatabaseSync(dbFile);
  db.prepare(
    "INSERT INTO model_usage VALUES (?, 'completed', 'main_turn', 'test-model', ?, 0, 120000, 118000, ?, ?, ?, ?)"
  ).run("sA", 100, NOW + 10_000, NOW + 11_000, 500, "t_a2");
  db.close();
  const second = querySessions();
  const after = second.sessions.find((s) => s.sessionId === "sA");
  assert.equal(after.session.totalOutput, 460, "累计应加上新段");
  assert.equal(after.session.requests, 4);
  assert.equal(after.turn.requests, 1);
  assert.equal(after.turn.tokPerSec, 100, "最新轮切换到 t_a2");
  assert.equal(after.status, "generating", "新段刚完成 → generating");
  assert.equal(second.sessions[0].sessionId, "sA", "sA 变为最新活动,排到第一");
});

test("late usage rows update cached lanes once without replacing the latest turn", () => {
  const db = new DatabaseSync(dbFile);
  const insert = db.prepare(
    "INSERT INTO model_usage VALUES (?, 'completed', 'main_turn', 'test-model', ?, 0, 0, 0, ?, ?, 100, ?)"
  );
  const earlierCompletion = NOW + 10_500;
  insert.run("sLate", 120, earlierCompletion - 1000, earlierCompletion, "t_late");
  insert.run("sA", 30, earlierCompletion - 1000, earlierCompletion, "t_a");
  db.close();

  for (const result of [querySessions(), querySessions(), querySessions({ fresh: true })]) {
    const late = result.sessions.find((lane) => lane.sessionId === "sLate");
    const other = result.sessions.find((lane) => lane.sessionId === "sA");
    assert.equal(late?.session.totalOutput, 120);
    assert.equal(other.session.totalOutput, 490);
    assert.equal(other.turn.totalOutput, 100);
    assert.equal(other.history.at(-1), 100);
  }
});

test("lane speed and single-turn speed use only valid timed samples", () => {
  const db = new DatabaseSync(dbFile);
  const insert = db.prepare(
    "INSERT INTO model_usage VALUES (?, 'completed', 'main_turn', 'test-model', ?, 0, 0, 0, ?, ?, 100, ?)"
  );
  insert.run("sMixed", 100, NOW - 3000, NOW - 2000, "t_mixed");
  insert.run("sMixed", 900, null, NOW - 1800, "t_mixed");
  insert.run("sMixed", 50, NOW - 1750, NOW - 1700, "t_mixed");
  db.close();
  const { turn } = querySessions({ fresh: true }).sessions.find((lane) => lane.sessionId === "sMixed");
  assert.equal(turn.totalOutput, 1050);
  assert.equal(turn.requests, 3);
  assert.equal(turn.rated, 1);
  assert.equal(turn.tokPerSec, 100);
  assert.equal(turn.tokPerSec, queryTurn("sMixed").turn.tokPerSec);
});

test("expired cached lanes disappear and a reopened session retains lifetime usage", (t) => {
  let time = NOW;
  t.mock.method(Date, "now", () => time);
  const query = () => querySessions({ withinMs: 24 * 3600_000, laneMax: 20 });
  const lane = (result, id) => result.sessions.find((session) => session.sessionId === id);
  assert.ok(lane(query(), "sA"));
  assert.ok(lane(query(), "sNew"));

  time += 26 * 3600_000;
  assert.equal(lane(query(), "sA"), undefined);
  assert.equal(lane(query(), "sNew"), undefined);

  const db = new DatabaseSync(dbFile);
  db.prepare("UPDATE session SET time_updated = ? WHERE id = 'sA'").run(time);
  assert.equal(lane(query(), "sA").session.totalOutput, 490);
  const insert = db.prepare(
    "INSERT INTO model_usage VALUES (?, 'completed', 'main_turn', 'test-model', ?, 0, 0, 0, ?, ?, 100, ?)"
  );
  insert.run("sA", 150, time - 1000, time, "t_resumed");
  insert.run("sOld", 60, time - 1000, time, "t_revived");
  db.close();

  for (const result of [query(), query(), querySessions({ fresh: true })]) {
    assert.equal(lane(result, "sA").session.totalOutput, 640);
    assert.equal(lane(result, "sA").turn.tokPerSec, 150);
    assert.equal(lane(result, "sOld").session.totalOutput, 560);
  }
});

test("旧库无 session 表(CLI 子进程):usage 行 distinct 出泳道,label 退化为会话号", () => {
  const tmp2 = fs.mkdtempSync(path.join(os.tmpdir(), "tps-sessions-nosess-"));
  const db2File = path.join(tmp2, "db.sqlite");
  const db2 = buildDb(db2File);
  db2.prepare(
    "INSERT INTO model_usage VALUES (?, 'completed', 'main_turn', 'test-model', ?, 0, 120000, 118000, ?, ?, ?, ?)"
  ).run("sX", 200, NOW - 3000, NOW - 2000, 400, "t_x");
  db2.close();
  const res = spawnSync(process.execPath, [path.join(PLUGIN, "scripts", "token-rate.mjs"), "--sessions", "--json"], {
    env: { ...process.env, ZCODE_USAGE_DB: db2File },
    encoding: "utf8",
    timeout: 15000,
  });
  assert.equal(res.status, 0, "CLI 应正常退出");
  const out = JSON.parse(res.stdout);
  assert.equal(out.sessions.length, 1);
  assert.equal(out.sessions[0].sessionId, "sX");
  assert.equal(out.sessions[0].label, "sX".slice(0, 13));
  assert.equal(out.sessions[0].session.totalOutput, 200);
  const res2 = spawnSync(process.execPath, [path.join(PLUGIN, "scripts", "token-rate.mjs"), "--sessions"], {
    env: { ...process.env, ZCODE_USAGE_DB: db2File },
    encoding: "utf8",
    timeout: 15000,
  });
  assert.match(res2.stdout, /sX/);
  assert.match(res2.stdout, /生成中|活跃|空闲/);
});
