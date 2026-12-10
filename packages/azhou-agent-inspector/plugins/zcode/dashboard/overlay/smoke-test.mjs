#!/usr/bin/env node

import { spawn } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import assert from "node:assert/strict";

process.removeAllListeners("warning");
process.on("warning", () => {});
const { DatabaseSync } = await import("node:sqlite");

const here = path.dirname(fileURLToPath(import.meta.url));
const SERVER = path.join(here, "server.mjs");
const TMP = fs.mkdtempSync(path.join(os.tmpdir(), "tps-overlay-smoke-"));
const DB = path.join(TMP, "usage.sqlite");

const children = [];
let serverSeq = 0;
let failures = 0;

function buildFixture() {
  const db = new DatabaseSync(DB);
  const now = Date.now();
  db.exec(`
    CREATE TABLE session (
      id TEXT PRIMARY KEY, directory TEXT, time_created INTEGER, time_updated INTEGER, time_deleted INTEGER);
    CREATE TABLE model_usage (
      id TEXT PRIMARY KEY, session_id TEXT, turn_id TEXT, query_source TEXT,
      provider_id TEXT, model_id TEXT, status TEXT,
      started_at INTEGER, first_token_at INTEGER, completed_at INTEGER, time_to_first_token_ms INTEGER,
      input_tokens INTEGER, output_tokens INTEGER, reasoning_tokens INTEGER, cache_read_input_tokens INTEGER);
    CREATE TABLE turn_usage (
      session_id TEXT, turn_id TEXT, status TEXT, completed_at INTEGER, started_at INTEGER);
    CREATE TABLE part (
      id TEXT PRIMARY KEY, message_id TEXT, session_id TEXT, time_created INTEGER, time_updated INTEGER, data TEXT);
  `);
  const insSession = db.prepare(
    "INSERT INTO session (id, directory, time_created, time_updated, time_deleted) VALUES (?,?,?,?,NULL)");
  const insUsage = db.prepare(
    "INSERT INTO model_usage (id, session_id, turn_id, query_source, provider_id, model_id, status," +
    " started_at, first_token_at, completed_at, time_to_first_token_ms," +
    " input_tokens, output_tokens, reasoning_tokens, cache_read_input_tokens) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)");
  insSession.run("smoke-a", path.join(TMP, "dirA"), now, now);
  insUsage.run("a1", "smoke-a", "turn-a", "main_turn", "p", "m", "completed",
    now - 13000, now - 12000, now - 11000, 900, 1000, 500, 100, 0);
  insUsage.run("a2", "smoke-a", "turn-a", "main_turn", "p", "m", "completed",
    now - 5000, now - 4500, now - 2500, 700, 2000, 700, 0, 0);
  const insTurn = db.prepare("INSERT INTO turn_usage VALUES (?, ?, 'completed', ?, ?)");
  insTurn.run("smoke-a", "turn-a", now - 2500, null);
  insSession.run("smoke-b", path.join(TMP, "dirB"), now, now);
  insUsage.run("b1", "smoke-b", "turn-b", "main_turn", "p", "m", "completed",
    now - 62000, now - 61000, now - 60000, 800, 900, 400, 0, 0);
  db.prepare("INSERT INTO part (id, message_id, session_id, time_created, time_updated, data) VALUES (?,?,?,?,?,?)")
    .run("pb1", "msg-b1", "smoke-b", now - 30000, now - 1000,
      JSON.stringify({ type: "tool", tool: "Bash", state: { status: "running" } }));
  insSession.run("smoke-c", path.join(TMP, "dirC"), now, now);
  insUsage.run("c1", "smoke-c", "turn-c", "main_turn", "p", "m", "completed",
    now - 92000, now - 91000, now - 90000, 750, 800, 300, 0, 0);
  insTurn.run("smoke-c", "turn-c", now - 89000, now - 92000);
  insTurn.run("smoke-c", "late-older-turn", now - 87000, now - 97000);
  insSession.run("smoke-stale", path.join(TMP, "dirStale"), now, now);
  insUsage.run("s0", "smoke-stale", "turn-stale-ok", "main_turn", "p", "m", "completed",
    now - 62000, now - 61000, now - 60000, 800, 900, 400, 0, 0);
  insUsage.run("s1", "smoke-stale", "turn-stale", "main_turn", "p", "m", "failed",
    now - 4000, now - 3500, now - 1000, 500, 600, 0, 0, 0);
  db.prepare("INSERT INTO part (id, message_id, session_id, time_created, time_updated, data) VALUES (?,?,?,?,?,?)")
    .run("ps1", "msg-s1", "smoke-stale", now - 16 * 60 * 1000, now - 15 * 60 * 1000,
      JSON.stringify({ type: "tool", tool: "Bash", state: { status: "running" } }));
  db.close();
  const sessionsDir = path.join(TMP, "sessions");
  fs.mkdirSync(sessionsDir);
  fs.writeFileSync(path.join(sessionsDir, "smoke-c.json"), JSON.stringify({
    sessionId: "smoke-c", cwd: path.join(TMP, "dirC"), source: "stop",
    submittedAt: now - 93000, ts: now - 88000,
  }));
}

function sleep(ms) {
  return new Promise(function (res) { setTimeout(res, ms); });
}

function waitForReadyUrl(child, outRef, errRef) {
  return new Promise(function (resolve, reject) {
    let settled = false;
    function finish(err, url) {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      child.stdout.off("data", onStdout);
      child.off("exit", onExit);
      child.off("error", onError);
      if (err) reject(err);
      else resolve(url);
    }
    function onStdout(chunk) {
      outRef.value += chunk;
      const match = outRef.value.match(/http:\/\/127\.0\.0\.1:(\d+)/);
      if (match) finish(null, match[0]);
    }
    function onExit(code, signal) {
      finish(new Error("server 提前退出 (code=" + code + ", signal=" + signal + ")\nstdout: " + outRef.value + "\nstderr: " + errRef.value));
    }
    function onError(err) {
      finish(err);
    }
    const timer = setTimeout(function () {
      finish(new Error("server 未就绪 (等待就绪输出超时)\nstdout: " + outRef.value + "\nstderr: " + errRef.value));
    }, 10000);
    child.stdout.on("data", onStdout);
    child.once("exit", onExit);
    child.once("error", onError);
  });
}

async function startServer(cwd, extraEnv, script = SERVER) {
  const pidFile = path.join(TMP, "overlay-" + (++serverSeq) + ".pid");
  const child = spawn(process.execPath, [script, "--port", "0", "--cwd", cwd], {
    env: Object.assign({}, process.env, {
      HOME: TMP,
      USERPROFILE: TMP,
      TPS_URL: "",
      ZCODE_USAGE_DB: DB,
      TPS_MONITOR_STATE_FILE: path.join(TMP, "state.json"),
      TPS_MONITOR_SESSIONS_DIR: path.join(TMP, "sessions"),
      TPS_MONITOR_OVERLAY_PID: pidFile,
    }, extraEnv || {}),
    stdio: ["ignore", "pipe", "pipe"],
  });
  children.push(child);
  const outRef = { value: "" };
  const errRef = { value: "" };
  child.stderr.on("data", function (d) { errRef.value += d; });
  const base = await waitForReadyUrl(child, outRef, errRef);
  for (let i = 0; i < 40; i++) {
    try {
      const r = await fetch(base + "/", { cache: "no-store" });
      if (r.ok) return base;
    } catch {}
    await sleep(50);
  }
  throw new Error("server HTTP 探活失败 " + base + "\nstdout: " + outRef.value + "\nstderr: " + errRef.value);
}

async function live(base) {
  const r = await fetch(base + "/api/live", { cache: "no-store" });
  assert.equal(r.status, 200, "/api/live HTTP 状态");
  assert.ok((r.headers.get("content-type") || "").includes("application/json"), "/api/live Content-Type");
  return r.json();
}

function assertStructure(d) {
  assert.deepEqual(Object.keys(d).sort(),
    ["follow", "history", "latest", "session", "sessionId", "status", "ts", "turn"], "顶层字段");
  assert.ok(Array.isArray(d.history) && d.history.every(function (v) { return typeof v === "number"; }),
    "history 为数字数组");
  assert.ok(Number.isFinite(d.ts), "ts 为有限数字");
  assert.ok(d.sessionId === null || typeof d.sessionId === "string", "sessionId 类型");
  assert.ok(d.follow && typeof d.follow === "object" && typeof d.follow.source === "string", "follow.source 类型");
  assert.ok(["generating", "idle", "no-data"].indexOf(d.status) !== -1, "status 取值");
  [d.turn, d.latest, d.session].forEach(function (x, i) {
    const name = ["turn", "latest", "session"][i];
    assert.ok(x === null || typeof x === "object", name + " 为 null 或对象");
  });
  if (d.turn) {
    assert.equal(typeof d.turn.requests, "number", "turn.requests");
    assert.ok(d.turn.tokPerSec === null || typeof d.turn.tokPerSec === "number", "turn.tokPerSec");
    assert.ok(d.turn.ttftMs === null || typeof d.turn.ttftMs === "number", "turn.ttftMs");
    assert.equal(typeof d.turn.totalOutput, "number", "turn.totalOutput");
  }
  if (d.latest) {
    assert.equal(typeof d.latest.outputTokens, "number", "latest.outputTokens");
    assert.ok(d.latest.tokPerSec === null || typeof d.latest.tokPerSec === "number", "latest.tokPerSec");
  }
  if (d.session) {
    assert.equal(typeof d.session.totalOutput, "number", "session.totalOutput");
    assert.equal(typeof d.session.requests, "number", "session.requests");
  }
}

function check(name, fn) {
  return Promise.resolve()
    .then(fn)
    .then(function () { console.log("  ✓ " + name); })
    .catch(function (err) {
      failures++;
      console.error("  ✗ " + name + ": " + (err && err.message ? err.message : err));
    });
}

async function main() {
  buildFixture();
  console.log("[smoke] 夹具库: " + DB);

  const dashboard = await startServer(TMP, {}, path.join(here, "..", "server.mjs"));
  await check("Dashboard serves the shipped page, artwork and fixture usage", async function () {
    const page = await fetch(dashboard + "/");
    assert.equal(page.status, 200);
    assert.match(page.headers.get("content-type"), /^text\/html\b/);
    await page.body.cancel();
    for (const name of ["azhou.webp", "wallpaper.webp"]) {
      const art = await fetch(dashboard + "/" + name);
      assert.equal(art.status, 200);
      assert.equal(art.headers.get("content-type"), "image/webp");
      assert.deepEqual(Buffer.from(await art.arrayBuffer()), fs.readFileSync(path.join(here, "..", name)));
    }
    assert.equal((await fetch(dashboard + "/unregistered.webp")).status, 404);
    const usage = await fetch(dashboard + "/api/sessions");
    assert.equal(usage.status, 200);
    const { sessions } = await usage.json();
    const lane = sessions.find((session) => session.sessionId === "smoke-a");
    assert.equal(lane.turn.tokPerSec, 433.3);
    assert.equal(lane.session.totalOutput, 1200);
    const focused = await fetch(dashboard + "/api/token-rate");
    assert.equal(focused.status, 200);
    const active = await focused.json();
    assert.equal(active.sessionId, "smoke-a");
    assert.equal(active.turn.requests, 2);
    assert.equal(active.turn.ttftMs, 900);
    assert.equal(active.turn.totalOutput, 1200);
    assert.equal(active.turn.totalReasoning, 100);
    assert.equal(active.turn.totalMs, 10500);
    assert.equal(active.turn.totalMsEstimated, true);
    const system = await fetch(dashboard + "/api/metrics");
    assert.equal(system.status, 200);
    assert.ok(Number.isFinite((await system.json()).system.memTotalMB));
    assert.equal((await fetch(dashboard + "/missing")).status, 404);
  });

  const A = await startServer(path.join(TMP, "dirA"));
  await check("GET / 返回 overlay.html", async function () {
    const r = await fetch(A + "/", { cache: "no-store" });
    assert.equal(r.status, 200);
    assert.ok((r.headers.get("content-type") || "").includes("text/html"), "Content-Type html");
    await r.body.cancel();
  });
  await check("会话 A:cwd 解析 + completed_at 窗口 → generating", async function () {
    const d = await live(A);
    assertStructure(d);
    assert.equal(d.sessionId, "smoke-a", "按 --cwd 定位会话");
    assert.equal(d.follow.source, "cwd", "follow.source=cwd");
    assert.equal(d.status, "generating", "最近完成在 8s 内");
    assert.ok(d.turn, "turn 非空");
    assert.equal(d.turn.requests, 2, "本轮两段");
    assert.equal(d.turn.ttftMs, 900);
    assert.equal(d.turn.tokPerSec, 433.3, "本轮即时速率 (600+700)/3.0s");
    assert.equal(d.turn.totalOutput, 1200, "本轮输出");
    assert.equal(d.turn.totalReasoning, 100);
    assert.ok(d.session, "session 非空");
    assert.equal(d.session.totalOutput, 1200, "会话累计输出");
    assert.equal(d.session.requests, 2, "会话请求段数");
    assert.ok(d.latest, "latest 非空");
    assert.equal(d.latest.outputTokens, 700, "latest 为最近一段");
  });

  const B = await startServer(path.join(TMP, "dirB"));
  await check("会话 B:running tool part → generating", async function () {
    const d = await live(B);
    assertStructure(d);
    assert.equal(d.sessionId, "smoke-b");
    assert.equal(d.follow.source, "cwd");
    assert.equal(d.status, "generating", "60s 前完成,靠 part 判定");
    assert.ok(d.turn, "turn 非空");
    assert.equal(d.turn.requests, 1);
  });

  const C = await startServer(path.join(TMP, "dirC"));
  await check("会话 C:无近期活动 → idle", async function () {
    const d = await live(C);
    assertStructure(d);
    assert.equal(d.sessionId, "smoke-c");
    assert.equal(d.status, "idle");
    assert.ok(d.turn, "idle 仍保留最近一轮数据");
  });
  await check("Dashboard and overlay keep the selected turn's measured duration", async function () {
    const local = fs.readFileSync(path.join(TMP, "sessions", "smoke-c.json"));
    fs.writeFileSync(path.join(TMP, ".zcode", "tps-monitor.last-session.json"), local);
    const focused = await fetch(dashboard + "/api/token-rate");
    assert.equal(focused.status, 200);
    for (const result of [await focused.json(), await live(C)]) {
      assert.equal(result.sessionId, "smoke-c");
      assert.equal(result.turn.totalOutput, 300);
      assert.equal(result.turn.totalMs, 5000);
      assert.equal(result.turn.totalMsEstimated, false);
    }
  });

  const D = await startServer(TMP, { ZCODE_USAGE_DB: path.join(TMP, "missing.sqlite") });
  await check("库缺失 → 结构完整的 no-data", async function () {
    const d = await live(D);
    assertStructure(d);
    assert.equal(d.sessionId, null);
    assert.equal(d.status, "no-data");
    assert.equal(d.turn, null);
    assert.equal(d.latest, null);
    assert.equal(d.session, null);
    assert.equal(typeof d.follow.source, "string");
  });

  {
    const db = new DatabaseSync(DB);
    const now = Date.now();
    db.prepare("INSERT INTO session (id, directory, time_created, time_updated, time_deleted) VALUES (?,?,?,?,NULL)")
      .run("smoke-a-actor", path.join(TMP, "dirA"), now, now + 1000);
    db.close();
    fs.writeFileSync(path.join(TMP, "state.json"), JSON.stringify({
      sessionId: "smoke-a", cwd: path.join(TMP, "dirA"),
      ts: Date.now(), promptTs: Date.now(), source: "prompt-submit",
    }));
  }
  const E = await startServer(path.join(TMP, "dirA"));
  await check("同目录多会话:全局显式记录优先于 time_updated 最新的 actor", async function () {
    const d = await live(E);
    assertStructure(d);
    assert.equal(d.sessionId, "smoke-a", "跟随用户显式记录的主会话");
    assert.equal(d.follow.source, "global-state", "follow.source=global-state");
    assert.ok(d.turn, "turn 非空");
    assert.equal(d.turn.tokPerSec, 433.3, "主会话本轮速率,而非被 actor 顶掉");
  });

  const F = await startServer(path.join(TMP, "dirStale"));
  await check("超时 running tool 与 failed 请求不锁定为 generating", async function () {
    const d = await live(F);
    assertStructure(d);
    assert.equal(d.sessionId, "smoke-stale");
    assert.equal(d.status, "idle");
  });
}

function cleanup() {
  children.forEach(function (c) {
    try { c.kill("SIGTERM"); } catch {}
  });
}

main()
  .then(function () {
    cleanup();
    return sleep(300);
  })
  .then(function () {
    if (failures) {
      console.error("[smoke] 失败 " + failures + " 项");
      process.exit(1);
    }
    console.log("[smoke] 全部通过");
    process.exit(0);
  })
  .catch(function (err) {
    console.error("[smoke] 运行出错: " + (err && err.stack ? err.stack : err));
    cleanup();
    process.exit(1);
  });

process.on("exit", function () {
  children.forEach(function (c) {
    try { c.kill("SIGKILL"); } catch {}
  });
  try { fs.rmSync(TMP, { recursive: true, force: true }); } catch {}
});
