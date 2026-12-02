
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

export const STATE_TTL_MS = 7 * 24 * 3600 * 1000;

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
  try {
    fs.mkdirSync(path.dirname(file), { recursive: true });
    fs.writeFileSync(file, JSON.stringify(fields));
  } catch {}
}

export function updateSessionState(sid, patch) {
  if (!sid) return null;
  const prev = readSessionState(sid) || {};
  const next = { ...prev, ...patch };
  writeJson(sessionStateFile(sid), next);
  return next;
}

function validStop(stop, before) {
  return Number.isFinite(stop?.promptTs) && Number.isFinite(stop.ts) &&
    stop.promptTs < stop.ts && stop.ts <= before;
}

export async function recordPrompt(sid, cwd, source) {
  if (!sid) return;
  const now = Date.now();
  const fields = { sessionId: sid, cwd: cwd || null, ts: now, promptTs: now, source };
  const matches = state => state?.sessionId === sid && (state.cwd ?? null) === fields.cwd;
  let previous = readSessionState(sid);
  let queryTurn;
  if (matches(previous) && previous.source === "stop" && validStop(previous.priorStop, now)) {
    try {
      ({ queryTurn } = await import("../token-rate.mjs"));
    } catch {}
    previous = readSessionState(sid);
  }
  let stop = previous?.priorStop;
  if (matches(previous) && previous.source === "stop" && validStop(previous, now)) {
    if (!validStop(stop, now)) stop = previous;
    else if (queryTurn) {
      try {
        const verified = queryTurn(sid, { workbench: { prompt: previous, before: now } });
        if (verified.performance?.durationMs != null) stop = previous;
      } catch {}
    }
  }
  const local = matches(previous) && validStop(stop, now)
    ? { ...fields, priorStop: { promptTs: stop.promptTs, ts: stop.ts } }
    : fields;
  writeJson(sessionStateFile(sid), local);
  writeJson(globalStateFile(), fields);
}

export function recordStop(sid, cwd) {
  if (!sid) return;
  const prev = readSessionState(sid) || {};
  let promptTs = Date.now();
  if (Number.isFinite(prev.promptTs)) promptTs = prev.promptTs;
  updateSessionState(sid, {
    sessionId: sid,
    cwd: cwd || prev.cwd || null,
    ts: Date.now(),
    promptTs,
    source: "stop",
  });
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
