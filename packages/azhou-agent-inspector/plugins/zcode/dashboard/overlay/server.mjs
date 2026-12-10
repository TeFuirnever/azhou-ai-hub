#!/usr/bin/env node

process.removeAllListeners("warning");
process.on("warning", () => {});

const { DatabaseSync } = await import("node:sqlite");
import http from "node:http";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { readGlobalState, globalSessionIdMatchingCwd, resolveSessionIdByCwd } from "../../scripts/lib/session.mjs";
import { query as tokenRateQuery, queryTurn as tokenRateTurnQuery } from "../../scripts/token-rate.mjs";

const DB_PATH =
  process.env.ZCODE_USAGE_DB ||
  path.join(os.homedir(), ".zcode", "cli", "db", "db.sqlite");
const GENERATING_WINDOW_MS = 8000;
const PART_RUNNING_WINDOW_MS = 10 * 60 * 1000;

const args = process.argv.slice(2);
const portIdx = args.indexOf("--port");
const rawPort = portIdx !== -1 ? Number(args[portIdx + 1]) : NaN;
const PORT = Number.isInteger(rawPort) && rawPort >= 0 && rawPort <= 65535 ? rawPort : 17873;
const cwdIdx = args.indexOf("--cwd");
const CWD = path.resolve(cwdIdx !== -1 ? args[cwdIdx + 1] : process.cwd());
const HOST = "127.0.0.1";
const idleIdx = args.indexOf("--idle-exit");
const IDLE_EXIT_MIN = idleIdx !== -1 ? Number(args[idleIdx + 1]) : 480;
const here = path.dirname(fileURLToPath(import.meta.url));
const overlayHtml = fs.readFileSync(path.join(here, "overlay.html"), "utf8");

const PID_FILE =
  process.env.TPS_MONITOR_OVERLAY_PID ||
  path.join(os.homedir(), ".zcode", "tps-monitor.overlay.pid");
function writePid() {
  try {
    fs.mkdirSync(path.dirname(PID_FILE), { recursive: true });
    fs.writeFileSync(PID_FILE, String(process.pid));
  } catch {}
}
function cleanup() {
  try {
    if (fs.existsSync(PID_FILE) && fs.readFileSync(PID_FILE, "utf8").trim() === String(process.pid)) {
      fs.unlinkSync(PID_FILE);
    }
  } catch {}
}
process.on("SIGINT", () => process.exit(0));
process.on("SIGTERM", () => process.exit(0));
process.on("exit", cleanup);

function resolveFollowedSession(db, cwd) {
  const fromGlobal = globalSessionIdMatchingCwd(cwd);
  if (fromGlobal) return { sid: fromGlobal, source: "global-state" };
  const byCwd = resolveSessionIdByCwd(db, cwd);
  if (byCwd) return { sid: byCwd, source: "cwd" };
  const st = readGlobalState();
  if (st && st.sessionId) return { sid: st.sessionId, source: "global-state" };
  try {
    const row = db
      .prepare("SELECT session_id FROM model_usage WHERE status = 'completed' ORDER BY completed_at DESC LIMIT 1")
      .get();
    if (row) return { sid: row.session_id, source: "latest-request" };
  } catch {}
  return { sid: null, source: "auto" };
}

function isGenerating(db, sid, now) {
  try {
    const row = db
      .prepare("SELECT completed_at FROM model_usage WHERE session_id = ? AND status = 'completed' ORDER BY completed_at DESC LIMIT 1")
      .get(sid);
    if (row && Number.isFinite(row.completed_at) && now - row.completed_at <= GENERATING_WINDOW_MS) {
      return true;
    }
  } catch {}
  try {
    const row = db
      .prepare(
        "SELECT 1 FROM part WHERE session_id = ?" +
          " AND time_updated > ?" +
          " AND json_extract(data, '$.type') = 'tool'" +
          " AND json_extract(data, '$.state.status') = 'running' LIMIT 1"
      )
      .get(sid, now - PART_RUNNING_WINDOW_MS);
    if (row) return true;
  } catch {}
  return false;
}

function livePayload() {
  const now = Date.now();
  const empty = {
    ts: now,
    sessionId: null,
    follow: { source: "auto" },
    status: "no-data",
    turn: null,
    latest: null,
    session: null,
    history: [],
  };
  let db;
  try {
    db = new DatabaseSync(DB_PATH, { readOnly: true });
  } catch {
    return empty;
  }
  try {
    const { sid, source } = resolveFollowedSession(db, CWD);
    if (!sid) return empty;
    const generating = isGenerating(db, sid, now);
    let turn = null;
    let session = null;
    let latest = null;
    let history = [];
    try {
      const q = tokenRateTurnQuery(sid);
      turn = q.turn || null;
      session = q.session || null;
    } catch {}
    try {
      const q = tokenRateQuery(sid);
      latest = q.latest || null;
      history = (q.history || []).map((i) => i.tokPerSec).filter((v) => v != null);
    } catch {}
    const status = generating
      ? "generating"
      : turn || latest || session
        ? "idle"
        : "no-data";
    return { ts: now, sessionId: sid, follow: { source }, status, turn, latest, session, history };
  } finally {
    db.close();
  }
}

let lastRequestAt = Date.now();
const server = http.createServer((req, res) => {
  lastRequestAt = Date.now();
  const path = (req.url || "/").split("?")[0];
  if (path === "/" || path.startsWith("/overlay")) {
    res.writeHead(200, { "Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store" });
    res.end(overlayHtml);
    return;
  }
  if (path.startsWith("/api/live")) {
    try {
      res.writeHead(200, { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" });
      res.end(JSON.stringify(livePayload()));
    } catch (err) {
      res.writeHead(500, { "Content-Type": "application/json; charset=utf-8" });
      res.end(JSON.stringify({ error: err.message }));
    }
    return;
  }
  res.writeHead(404, { "Content-Type": "text/plain; charset=utf-8" });
  res.end("not found");
});

server.listen(PORT, HOST, () => {
  const addr = server.address();
  const boundPort = typeof addr === "object" && addr ? addr.port : PORT;
  writePid();
  console.log(`[azhou-agent-inspector] 悬浮窗服务已启动: http://${HOST}:${boundPort}   跟随目录: ${CWD}`);
  if (IDLE_EXIT_MIN > 0) {
    console.log(`[azhou-agent-inspector] ${IDLE_EXIT_MIN} 分钟无访问将自动退出(--idle-exit 0 关闭该行为)`);
  }
});

if (IDLE_EXIT_MIN > 0) {
  const tick = Math.min(60000, Math.max(1000, (IDLE_EXIT_MIN * 60 * 1000) / 2));
  const timer = setInterval(() => {
    if (Date.now() - lastRequestAt > IDLE_EXIT_MIN * 60 * 1000) {
      console.log("[azhou-agent-inspector] 长时间无访问,悬浮窗服务自动退出");
      server.close(() => process.exit(0));
      setTimeout(() => process.exit(0), 2000).unref();
    }
  }, tick);
  timer.unref();
}
