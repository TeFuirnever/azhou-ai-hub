import { test } from "node:test";
import { execFileSync } from "node:child_process";
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { loadSqlite } from "../plugins/zcode/scripts/lib/sqlite.mjs";

const PLUGIN = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "plugins", "zcode");

const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "tps-test-"));
const dbFile = path.join(tmp, "db.sqlite");
const T0 = Date.now() - 60000;
process.env.ZCODE_USAGE_DB = dbFile;
process.env.TOKEN_RATE_WINDOW = "5";
process.env.TOKEN_RATE_HIST = "10";
process.env.TOKEN_RATE_MIN_MS = "100";
process.env.TOKEN_RATE_MAX_MS = "60000";
process.env.TPS_MONITOR_STATE_FILE = path.join(tmp, "state.json");

const { DatabaseSync } = await loadSqlite();
{
  const db = new DatabaseSync(dbFile);
  db.exec(`CREATE TABLE model_usage (
    session_id TEXT, status TEXT, query_source TEXT, model_id TEXT,
    output_tokens INTEGER, reasoning_tokens INTEGER, input_tokens INTEGER, cache_read_input_tokens INTEGER,
    first_token_at INTEGER, completed_at INTEGER, time_to_first_token_ms INTEGER, turn_id TEXT)`);
  const ins = db.prepare(
    "INSERT INTO model_usage VALUES (?, 'completed', 'main_turn', 'test-model', ?, ?, 120000, 118000, ?, ?, ?, ?)"
  );
  ins.run("s1", 500, 100, T0 + 1000, T0 + 2000, 800, "t_old");
  ins.run("s1", 900, 0, T0 + 2000, T0 + 5000, 700, "t_old");
  ins.run("s1", 80, 0, T0 + 6500, T0 + 7000, 450, "t_new");
  ins.run("s1", 20, 0, T0 + 7550, T0 + 7600, 100, "t_new");
  ins.run("s1", 220, 0, T0 + 9000, T0 + 10100, 600, "t_new");
  db.exec(`INSERT INTO model_usage VALUES ('s1', 'completed', 'sub', 'test-model', 999, 0, 120000, 118000, ${T0 + 8000}, ${T0 + 9000}, 500, 't_new')`);
  db.exec(`INSERT INTO model_usage VALUES ('s_other', 'completed', 'main_turn', 'test-model', 100, 0, 120000, 118000, ${T0 + 12000}, ${T0 + 13000}, 500, 't_x')`);
  db.close();
}

const { query, queryTurn, formatLine, formatTurnLine, formatTurnTable, buildTurnCard, fmtCompact, fmtNum } = await import(pathToFileURL(path.join(PLUGIN, "scripts", "token-rate.mjs")).href);

test("fmtCompact 分档:<1k 原始、1k~1w 一位小数、1w~100w 取整 k、≥100w 一位小数 M", () => {
  assert.equal(fmtCompact(999), "999");
  assert.equal(fmtCompact(1600), "1.6k");
  assert.equal(fmtCompact(9800), "9.8k");
  assert.equal(fmtCompact(51300), "51k");
  assert.equal(fmtCompact(128600), "129k");
  assert.equal(fmtCompact(73818000), "73.8M");
  assert.equal(fmtCompact(2000000), "2.0M");
});

test("fmtNum 千分位", () => {
  assert.equal(fmtNum(2762), "2,762");
  assert.equal(fmtNum(128643), "128,643");
  assert.equal(fmtNum(275), "275");
});

test("速率含思考 token:600 = (500+100)/1s", () => {
  const r = query("s1");
  const first = r.history[0];
  assert.equal(first.outputTokens, 500);
  assert.equal(first.tokPerSec, 600);
});

test("头条取最近有效样本,且排除无效与非主对话行", () => {
  const r = query("s1");
  assert.equal(r.latest.tokPerSec, 200);
  assert.ok(r.history.every((h) => h.outputTokens !== 999));
  const invalid = r.history.find((h) => h.outputTokens === 20);
  assert.equal(invalid.tokPerSec, null);
});

test("窗口统计与会话累计(独立 SUM,不受窗口限制)", () => {
  const r = query("s1");
  assert.equal(r.session.samples, 4);
  assert.equal(r.session.avg, 315);
  assert.equal(r.session.max, 600);
  assert.equal(r.session.totalOutput, 1720);
  assert.equal(r.session.totalReasoning, 100);
  assert.equal(r.session.requests, 5);
});

test("行文案:上轮标注、思考 token、会话累计", () => {
  const line = formatLine(query("s1"));
  assert.match(line, /\(上轮\)/);
  assert.match(line, /近4次均 315 \/ 峰 600/);
  assert.match(line, /累计 1\.8k tok/);
});

test("本轮统计:按最新 turn_id 圈定,多段加权速率", () => {
  const r = queryTurn("s1");
  assert.equal(r.turnId, "t_new");
  assert.equal(r.turn.requests, 3);
  assert.equal(r.turn.rated, 2);
  assert.equal(r.turn.totalOutput, 320);
  assert.equal(r.turn.ttftMs, 450);
  assert.equal(r.turn.tokPerSec, 187.5);
  assert.equal(r.turn.peak, 200);
  assert.equal(r.session.samples, 4);
});

test("本轮文案:默认引用块结构(速率加粗、段数在首字后、· 分隔、净/总在累计后)", () => {
  const line = formatTurnLine(queryTurn("s1"));
  assert.match(line, /⚡ \*\*187\.5 tok\/s\*\*/, "quote 默认加粗");
  assert.match(line, /首字 0\.5s · 3 段 · 输出/, "段数紧跟首字");
  assert.match(line, /输出 320 tok · 峰 200/);
  assert.match(line, /累计 1\.8k .*净 [\d.]+s \/ 总 ≈[\d.]+s/, "总用时估算有标记");
  assert.ok(!/[▁▂▃▄▅▆▇█]/.test(line), "单行不显示走势柱");
  assert.ok((line.match(/ · /g) || []).length >= 4, "中点分段");
  assert.ok(!line.includes(" │ "), "默认无竖线");
});

test("统计行可配置:code 去加粗 / sep 竖线 / clock 开关", () => {
  const r = queryTurn("s1");
  const base = { wrap: "quote", sep: "dot", clock: true, spark: true, sparkMax: 4 };
  assert.ok(!formatTurnLine(r, { ...base, wrap: "code" }).includes("**"), "code 不加粗");
  assert.ok(formatTurnLine(r, { ...base, sep: "bar" }).includes(" │ 首字"), "bar=竖线分隔");
  assert.ok(!formatTurnLine(r, { ...base, clock: false }).includes("⏱"), "clock 关");
});

test("本轮表格:三行 GFM、八列齐全、速率加粗、无数据时为空串", () => {
  const rr = { ...queryTurn("s1"), turn: { ...queryTurn("s1").turn, spark: "▂▇▃" } };
  const tbl = formatTurnTable(rr);
  const rows = tbl.split("\n");
  assert.equal(rows.length, 3, "表头 + 分隔 + 数据行");
  assert.match(rows[0], /^\| ⚡ 本轮 \| 走势 \| 首字 \| 输出 \| 峰值 \| 净 \/ 总 \| 会话累计 \| ⏱ \|$/);
  assert.match(rows[1], /^\|:---:\|:---:\|:---:\|:---:\|:---:\|:---:\|:---:\|:---:\|$/);
  assert.match(rows[2], /\*\*187\.5\*\* tok\/s/);
  assert.match(rows[2], /▂▇▃ ×3/, "走势单元格(注入 spark)");
  assert.match(rows[2], /1\.8k tok/);
  assert.match(rows[2], /≈[\d.]+s/);
  assert.equal(formatTurnTable({ turn: null }), "");
});

test("本轮卡片:静态片段、竖条数=spark 段数、主题变量、无 turn 为空串", () => {
  const r = { ...queryTurn("s1"), turn: { ...queryTurn("s1").turn, spark: "▂▇▃" } };
  const card = buildTurnCard(r);
  assert.equal(buildTurnCard({ turn: null }), "");
  assert.match(card, /id="tps-turn-stats"/);
  assert.match(card, /class="viz-stat-value tabular-nums">187\.5</);
  assert.match(card, /var\(--viz-series-1\)/);
  assert.match(card, /首字|输出|累计|净 \/ 总|时刻/);
  assert.match(card, /≈[\d.]+s/);
  assert.ok(!card.includes("<script"), "全静态,无内联脚本");
  const bars = card.match(/height:\d+%;border-radius:2px/g) || [];
  assert.equal(bars.length, r.turn.spark.length, "竖条数等于 spark 段数");
});

test("ZCode CLI --current does not expose a historical turn without a verified submission", (t) => {
  const stateFile = process.env.TPS_MONITOR_STATE_FILE;
  t.after(() => fs.rmSync(stateFile, { force: true }));
  const now = Date.now();
  const expired = now - 8 * 24 * 3600_000;
  const valid = { sessionId: "s1", cwd: process.cwd(), source: "prompt-submit", ts: now, promptTs: T0 + 5000 };
  const cliText = (...flags) => execFileSync(process.execPath, [
    path.join(PLUGIN, "scripts", "token-rate.mjs"), "--turn", ...flags,
  ], { env: { ...process.env, ZCODE_SESSION_ID: "s1" }, encoding: "utf8" });
  const cli = (...flags) => JSON.parse(cliText("--json", ...flags));
  fs.rmSync(stateFile, { force: true });
  assert.equal(cliText("--current").trim(), "暂无本轮请求记录");
  const cases = [
    ["missing state", null],
    ["invalid JSON", "{"],
    ["missing prompt timestamp", { ...valid, promptTs: undefined }],
    ["malformed prompt timestamp", { ...valid, promptTs: "123" }],
    ["expired state", { ...valid, ts: expired, promptTs: expired }],
    ["expired prompt with fresh stop", { ...valid, source: "stop", submittedAt: expired }],
    ["prompt after state update", { ...valid, ts: now - 60000 }],
    ["wrong session", { ...valid, sessionId: "another-session" }],
    ["session startup only", { ...valid, source: "session-start", ts: now - 60000 }],
    ["stop without verified submit", { ...valid, source: "stop" }],
  ];
  for (const [label, state] of cases) {
    if (state == null) fs.rmSync(stateFile, { force: true });
    else fs.writeFileSync(stateFile, typeof state === "string" ? state : JSON.stringify(state));
    const current = cli("--current");
    assert.equal(current.turn, null, label);
    assert.equal(current.turnId, null, label);
    assert.equal(current.noCurrentTurnData, true, label);
    const latest = cli();
    assert.equal(latest.turnId, "t_new", label);
    assert.equal(latest.turn.totalOutput, 320, label);
    assert.deepEqual(current.session, latest.session, label);
  }
  fs.writeFileSync(stateFile, JSON.stringify(valid));
  const current = cli("--current");
  assert.equal(current.turnId, "t_new");
  assert.equal(current.turn.totalOutput, 320);
  assert.equal(current.noCurrentTurnData, undefined);
});

test("--current 守卫:提问时刻晚于本轮全部数据 → 不返回本问(绝不拿上一轮冒充)", () => {
  fs.writeFileSync(
    process.env.TPS_MONITOR_STATE_FILE,
    JSON.stringify({ sessionId: "s1", cwd: process.cwd(), ts: Date.now(), promptTs: Date.now() - 1, source: "prompt-submit" })
  );
  const r = queryTurn("s1", { current: true });
  assert.equal(r.noCurrentTurnData, true);
  assert.equal(r.turn, null);
  assert.equal(formatTurnLine(r), "暂无本轮请求记录");
});

test("--current 守卫:本问已有入库数据 → 正常返回", (t) => {
  const now = Date.now();
  t.mock.method(Date, "now", () => now + 6000);
  fs.writeFileSync(
    process.env.TPS_MONITOR_STATE_FILE,
    JSON.stringify({ sessionId: "s1", cwd: process.cwd(), ts: Date.now(), promptTs: T0 + 5000, source: "prompt-submit" })
  );
  const r = queryTurn("s1", { current: true });
  assert.equal(r.noCurrentTurnData, undefined);
  assert.equal(r.turn.tokPerSec, 187.5);
});

test("--current 守卫:Stop 钩子更新过状态文件后,仍以已确认的提问时刻为准", (t) => {
  const now = Date.now();
  t.mock.method(Date, "now", () => now + 6000);
  fs.writeFileSync(
    process.env.TPS_MONITOR_STATE_FILE,
    JSON.stringify({
      sessionId: "s1",
      ts: Date.now(),
      submittedAt: T0 + 5000,
      promptTs: T0 + 5000,
      source: "stop",
    })
  );
  const r = queryTurn("s1", { current: true });
  assert.equal(r.noCurrentTurnData, undefined);
  assert.equal(r.turn.tokPerSec, 187.5);
});

test("无显式会话时优先状态文件里的会话(而非全局最近完成请求)", () => {
  fs.writeFileSync(
    process.env.TPS_MONITOR_STATE_FILE,
    JSON.stringify({ sessionId: "s1", ts: Date.now(), source: "test" })
  );
  assert.equal(queryTurn(null).sessionId, "s1");
  assert.equal(query(null).sessionId, "s1");
});

test("旧库无 turn_id 列:本轮查询优雅降级不抛错", async () => {
  const legacyFile = path.join(tmp, "legacy.sqlite");
  const db = new DatabaseSync(legacyFile);
  db.exec(`CREATE TABLE model_usage (
    session_id TEXT, status TEXT, query_source TEXT, model_id TEXT,
    output_tokens INTEGER, reasoning_tokens INTEGER, input_tokens INTEGER, cache_read_input_tokens INTEGER,
    first_token_at INTEGER, completed_at INTEGER, time_to_first_token_ms INTEGER)`);
  db.exec("INSERT INTO model_usage VALUES ('s2', 'completed', 'main_turn', 'm', 100, 0, 100000, 99000, 1000, 2000, 500)");
  db.close();
  process.env.ZCODE_USAGE_DB = legacyFile;
  try {
    const legacy = await import(pathToFileURL(path.join(PLUGIN, "scripts", "token-rate.mjs")).href + "?legacy");
    const r = legacy.queryTurn("s2");
    assert.equal(r.turnId, null);
    assert.equal(r.turn, null);
    assert.equal(r.session.samples, 1);
  } finally {
    process.env.ZCODE_USAGE_DB = dbFile;
  }
});

test("doctor:夹具环境全部通过", async () => {
  fs.mkdirSync(path.join(tmp, ".zcode"), { recursive: true });
  fs.writeFileSync(path.join(tmp, ".zcode", "tps-monitor.last-session.json"),
    JSON.stringify({ sessionId: "sess_test", ts: Date.now(), source: "test" }));
  process.env.ZCODE_USAGE_DB = dbFile;
  const prevHome = process.env.HOME;
  const prevUserProfile = process.env.USERPROFILE;
  process.env.HOME = tmp;
  process.env.USERPROFILE = tmp;
  try {
    const { runDoctor } = await import(pathToFileURL(path.join(PLUGIN, "scripts", "doctor.mjs")).href);
    const report = await runDoctor();
    assert.equal(report.failed, 0, JSON.stringify(report.checks, null, 2));
  } finally {
    if (prevHome === undefined) delete process.env.HOME;
    else process.env.HOME = prevHome;
    if (prevUserProfile === undefined) delete process.env.USERPROFILE;
    else process.env.USERPROFILE = prevUserProfile;
  }
});

test("explicit session selection keeps the raw session ID out of CLI metrics", () => {
  for (const extra of [[], ["--turn"]]) {
    const output = JSON.parse(execFileSync(process.execPath, [
      path.join(PLUGIN, "scripts", "token-rate.mjs"), "--json", ...extra,
    ], { env: { ...process.env, ZCODE_SESSION_ID: "s1" }, encoding: "utf8" }));
    assert.equal(Object.hasOwn(output, "sessionId"), false);
    assert.ok(output.session.totalOutput > 0);
    if (extra.length) {
      assert.equal(output.turn.totalMs, 4050);
      assert.equal(output.turn.totalMsEstimated, true);
    }
  }
});

test("doctor:空或非法 PID 文件不触发 kill 0 并显示未运行", () => {
  for (const content of ["", "0", "-1", "abc", "123abc"]) {
    const pidHome = fs.mkdtempSync(path.join(tmp, "doctor-pid-"));
    fs.mkdirSync(path.join(pidHome, ".zcode"), { recursive: true });
    fs.writeFileSync(path.join(pidHome, ".zcode", "tps-monitor.dashboard.pid"), content);
    const output = JSON.parse(execFileSync(process.execPath, [
      path.join(PLUGIN, "scripts", "doctor.mjs"), "--json",
    ], {
      env: { ...process.env, HOME: pidHome, USERPROFILE: pidHome, ZCODE_USAGE_DB: dbFile },
      encoding: "utf8",
    }));
    const dash = output.checks.find((c) => c.name === "大屏进程");
    assert.ok(dash, `missing 大屏进程 check for ${JSON.stringify(content)}`);
    assert.equal(dash.detail, "未运行");
    assert.equal(dash.hint, null);
  }
});

test("formatTurnLine: 分钟与小时进位不出现 1m60s", async () => {
  const { formatTurnLine } = await import(pathToFileURL(path.join(PLUGIN, "scripts", "token-rate.mjs")).href);
  const mk = (genMs, totalMs) => formatTurnLine({
    turn: {
      lastAt: Date.now(), tokPerSec: 100, ttftMs: 500, requests: 1,
      totalOutput: 200, totalReasoning: 0, peak: null, genMs, totalMs, totalMsEstimated: false,
    },
    session: { totalOutput: 200, totalReasoning: 0 },
  }, { wrap: "bold", sep: "dot", clock: false });

  assert.match(mk(119600, 59960), /净 2m00s \/ 总 1m00s/);
  assert.match(mk(3599600, 120400), /净 1h00m \/ 总 2m00s/);
});
