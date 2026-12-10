#!/usr/bin/env node

import http from "node:http";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { snapshot } from "../scripts/lib/collect-core.mjs";
import { query as tokenRateQuery, queryTurn as tokenRateTurnQuery, querySessions as tokenRateSessions } from "../scripts/token-rate.mjs";

const STATE_FILE = path.join(os.homedir(), ".zcode", "tps-monitor.last-session.json");

function followedSessionId() {
  try {
    const st = JSON.parse(fs.readFileSync(STATE_FILE, "utf8"));
    if (st && st.sessionId && Date.now() - (st.ts || 0) < 7 * 24 * 3600 * 1000) {
      return { id: st.sessionId, source: st.source || "hook" };
    }
  } catch {}
  return { id: null, source: "auto" };
}

const args = process.argv.slice(2);
const portIdx = args.indexOf("--port");
const rawPort = portIdx !== -1 ? Number(args[portIdx + 1]) : NaN;
const PORT = Number.isInteger(rawPort) && rawPort >= 0 && rawPort <= 65535 ? rawPort : 7423;
const HOST = "127.0.0.1";
const idleIdx = args.indexOf("--idle-exit");
const IDLE_EXIT_MIN = idleIdx !== -1 ? Number(args[idleIdx + 1]) : 180;
const here = path.dirname(fileURLToPath(import.meta.url));
const indexHtml = fs.readFileSync(path.join(here, "index.html"), "utf8");
const artwork = new Map([
  ["/azhou.webp", path.join(here, "azhou.webp")],
  ["/wallpaper.webp", path.join(here, "wallpaper.webp")],
]);

const PID_FILE = path.join(os.homedir(), ".zcode", "tps-monitor.dashboard.pid");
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

let lastRequestAt = Date.now();
const server = http.createServer(async (req, res) => {
  lastRequestAt = Date.now();
  if (req.url === "/" || req.url.startsWith("/index")) {
    res.writeHead(200, { "Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store" });
    res.end(indexHtml);
    return;
  }
  const artPath = artwork.get(req.url);
  if (artPath) {
    res.writeHead(200, { "Content-Type": "image/webp" });
    res.end(fs.readFileSync(artPath));
    return;
  }
  if (req.url.startsWith("/api/metrics")) {
    try {
      const s = await snapshot();
      res.writeHead(200, { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" });
      res.end(JSON.stringify(s));
    } catch (err) {
      res.writeHead(500, { "Content-Type": "application/json; charset=utf-8" });
      res.end(JSON.stringify({ error: err.message }));
    }
    return;
  }
  if (req.url.startsWith("/api/token-rate")) {
    try {
      const followed = followedSessionId();
      const r = tokenRateQuery(followed.id);
      r.follow = followed;
      try {
        r.turn = tokenRateTurnQuery(followed.id).turn;
      } catch {}
      res.writeHead(200, { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" });
      res.end(JSON.stringify(r));
    } catch (err) {
      res.writeHead(500, { "Content-Type": "application/json; charset=utf-8" });
      res.end(JSON.stringify({ error: err.message }));
    }
    return;
  }
  if (req.url.startsWith("/api/sessions")) {
    try {
      const r = tokenRateSessions();
      res.writeHead(200, { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" });
      res.end(JSON.stringify(r));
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
  const src = process.env.TPS_URL && !process.env.TPS_URL.startsWith("${")
    ? `remote: ${process.env.TPS_URL}`
    : "demo(内置演示数据)";
  console.log(`[azhou-agent-inspector] 大屏已启动: http://${HOST}:${boundPort}   数据源: ${src}`);
  if (IDLE_EXIT_MIN > 0) {
    console.log(`[azhou-agent-inspector] ${IDLE_EXIT_MIN} 分钟无访问将自动退出(--idle-exit 0 关闭该行为)`);
  }
});

if (IDLE_EXIT_MIN > 0) {
  const tick = Math.min(60000, Math.max(1000, (IDLE_EXIT_MIN * 60 * 1000) / 2));
  const timer = setInterval(() => {
    if (Date.now() - lastRequestAt > IDLE_EXIT_MIN * 60 * 1000) {
      console.log("[azhou-agent-inspector] 长时间无访问,大屏自动退出");
      server.close(() => process.exit(0));
      setTimeout(() => process.exit(0), 2000).unref();
    }
  }, tick);
  timer.unref();
}
