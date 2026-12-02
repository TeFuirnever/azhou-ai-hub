
import { randomUUID } from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { DatabaseSync } from "node:sqlite";

export const STATE_TTL_MS = 7 * 24 * 3600 * 1000;
export const MAX_STOP_DURATION_MS = 6 * 3600_000;

export function globalStateFile() {
  return (
    process.env.TPS_MONITOR_STATE_FILE ||
    path.join(os.homedir(), ".zcode", "tps-monitor.last-session.json")
  );
}

export function sessionsDir() {
  return (
    process.env.TPS_MONITOR_SESSIONS_DIR ||
    path.join(path.dirname(globalStateFile()), "tps-monitor.sessions")
  );
}

export function sessionStateFile(sid) {
  return path.join(sessionsDir(), `${sid}.json`);
}

function readJsonTtl(file, ttlMs, strict = false) {
  try {
    const st = JSON.parse(fs.readFileSync(file, "utf8"));
    if (!st || !Number.isFinite(st.ts) || Date.now() - st.ts > ttlMs) return null;
    return st;
  } catch (error) {
    if (strict && error.code !== "ENOENT") throw error;
    return null;
  }
}

export function readGlobalState(ttlMs = STATE_TTL_MS) {
  return readJsonTtl(globalStateFile(), ttlMs);
}

export function readSessionState(sid, { ttlMs = STATE_TTL_MS, strict = false } = {}) {
  if (!sid) return null;
  return readJsonTtl(sessionStateFile(sid), ttlMs, strict);
}

function writeJson(file, fields) {
  const temporary = file + "." + randomUUID() + ".tmp";
  try {
    fs.mkdirSync(path.dirname(file), { recursive: true });
    fs.writeFileSync(temporary, JSON.stringify(fields), { flag: "wx", mode: 0o600 });
    fs.renameSync(temporary, file);
  } finally {
    fs.rmSync(temporary, { force: true });
  }
}

function withStateWriter(write) {
  const global = globalStateFile();
  fs.mkdirSync(path.dirname(global), { recursive: true });
  const lock = new DatabaseSync(global + ".lock");
  try {
    lock.exec("PRAGMA busy_timeout = 250; BEGIN IMMEDIATE");
    return write(global);
  } finally {
    lock.close();
  }
}

export function validStop(stop, before) {
  return Number.isFinite(stop?.promptTs) && Number.isFinite(stop.ts) && Number.isFinite(before) &&
    stop.promptTs < stop.ts && stop.ts - stop.promptTs < MAX_STOP_DURATION_MS &&
    stop.ts <= before && Date.now() - stop.ts <= STATE_TTL_MS;
}

function windowOf(stop) {
  return { promptTs: stop.promptTs, ts: stop.ts };
}

export async function recordPrompt(sid, cwd, source) {
  if (!sid) return;
  const now = Date.now();
  const fields = { sessionId: sid, cwd: cwd || null, ts: now, promptTs: now, source };
  const file = sessionStateFile(sid);
  try {
    const publication = withStateWriter(global => {
      const previous = readSessionState(sid);
      if (previous?.ts > now) return null;
      if (!(readGlobalState()?.ts > now)) writeJson(global, fields);
      const matching = previous?.sessionId === sid && (previous.cwd ?? null) === fields.cwd;
      const prior = matching && validStop(previous.priorStop, now) ? previous.priorStop : null;
      const waiting = matching && validStop(previous.pendingStop, now) ? previous.pendingStop : null;
      const stopped = matching && previous.source === "stop" && validStop(previous, now);
      const retained = { ...fields };
      if (prior) retained.priorStop = windowOf(prior);
      if (stopped || waiting) retained.pendingStop = windowOf(stopped ? previous : waiting);
      writeJson(file, retained);
      return stopped ? { retained, waiting } : null;
    });
    if (!publication) return;
    const { retained, waiting } = publication;
    const { queryTurn } = await import("../token-rate.mjs");
    const verified = [retained.pendingStop, waiting].find(stop => stop &&
      queryTurn(sid, { workbench: { prompt: { ...stop, sessionId: sid, source: "stop" }, before: now } })
        .performance?.durationMs != null);
    if (!verified) return;
    withStateWriter(() => {
      const current = readSessionState(sid);
      if (JSON.stringify(current) !== JSON.stringify(retained)) return;
      current.priorStop = windowOf(verified);
      if (verified === retained.pendingStop) delete current.pendingStop;
      writeJson(file, current);
    });
  } catch {}
}

export function recordStop(sid, cwd) {
  if (!sid) return;
  const now = Date.now();
  try {
    withStateWriter(() => {
      const prev = readSessionState(sid);
      if (prev?.ts > now) return;
      const workspace = cwd || prev?.cwd || null;
      const matching = prev?.sessionId === sid && (prev.cwd ?? null) === workspace;
      const next = {
        sessionId: sid, cwd: workspace, ts: now, source: "stop",
        promptTs: matching && Number.isFinite(prev.promptTs) ? prev.promptTs : now,
      };
      if (matching) {
        if (validStop(prev.priorStop, next.promptTs)) next.priorStop = windowOf(prev.priorStop);
        if (validStop(prev.pendingStop, next.promptTs)) next.pendingStop = windowOf(prev.pendingStop);
      }
      writeJson(sessionStateFile(sid), next);
    });
  } catch {}
}

export function globalSessionIdMatchingCwd(cwd) {
  if (!cwd) return null;
  const st = readGlobalState();
  if (!st || !st.sessionId || !st.cwd) return null;
  try {
    if (path.resolve(st.cwd) !== path.resolve(cwd)) return null;
  } catch {
    return null;
  }
  return st.sessionId;
}

export function resolveSessionIdByCwd(db, cwd) {
  if (!cwd) return null;
  try {
    const row = db
      .prepare(
        "SELECT id FROM session" +
          " WHERE directory = ? AND (time_deleted IS NULL OR time_deleted = 0)" +
          " ORDER BY time_updated DESC LIMIT 1"
      )
      .get(cwd);
    return row ? row.id : null;
  } catch {
    return null;
  }
}

export function lastPromptTs(sid) {
  const per = readSessionState(sid);
  if (per) {
    const t = Number.isFinite(per.promptTs) ? per.promptTs : per.ts;
    if (Number.isFinite(t)) return t;
  }
  const g = readGlobalState();
  if (g) {
    const t = Number.isFinite(g.promptTs) ? g.promptTs : g.ts;
    if (Number.isFinite(t)) return t;
  }
  return null;
}
