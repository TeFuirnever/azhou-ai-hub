
import { randomUUID } from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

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

function isValidSessionId(sid) {
  if (typeof sid !== "string" || !sid || sid.length > 200) return false;
  if (sid === "." || sid === ".." || sid.includes("..") || /[\\/\0]/.test(sid)) return false;
  const dir = path.resolve(sessionsDir());
  const resolved = path.resolve(dir, `${sid}.json`);
  return path.dirname(resolved) === dir;
}

export function sessionStateFile(sid) {
  if (!isValidSessionId(sid)) throw new Error("invalid session id");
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
  if (!isValidSessionId(sid)) return null;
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

function releaseLock(lock, owner) {
  try {
    if (owner) fs.unlinkSync(path.join(lock, owner));
    fs.rmdirSync(lock);
  } catch (error) {
    if (!["ENOENT", "ENOTEMPTY", "EEXIST"].includes(error.code)) throw error;
  }
}

function clearAbandonedLock(lock) {
  let owner;
  try {
    [owner] = fs.readdirSync(lock);
  } catch (error) {
    if (error.code !== "ENOENT") throw error;
    return;
  }
  if (!owner) {
    releaseLock(lock);
    return;
  }
  const pid = Number(/^(\d+)-[0-9a-f-]{36}$/.exec(owner)?.[1]);
  if (!Number.isSafeInteger(pid) || pid <= 0) return;
  try {
    process.kill(pid, 0);
  } catch (error) {
    if (error.code === "ESRCH") releaseLock(lock, owner);
    else if (error.code !== "EPERM") throw error;
  }
}

function withStateWriter(file, write) {
  const lock = file + ".writer";
  fs.mkdirSync(path.dirname(file), { recursive: true });
  const candidate = fs.mkdtempSync(lock + "-");
  const owner = `${process.pid}-${randomUUID()}`;
  let acquired = false;
  try {
    fs.writeFileSync(path.join(candidate, owner), "", { flag: "wx", mode: 0o600 });
    const waiting = new Int32Array(new SharedArrayBuffer(4));
    const deadline = performance.now() + 750;
    while (!acquired) {
      try {
        fs.renameSync(candidate, lock);
        acquired = true;
      } catch (error) {
        const occupied = ["ENOTEMPTY", "EEXIST"].includes(error.code) ||
          (["EPERM", "EACCES"].includes(error.code) && fs.existsSync(lock));
        if (!occupied) throw error;
        clearAbandonedLock(lock);
        const remaining = deadline - performance.now();
        if (remaining <= 0) throw error;
        Atomics.wait(waiting, 0, 0, Math.min(10, remaining));
      }
    }
    return write();
  } finally {
    if (acquired) releaseLock(lock, owner);
    else fs.rmSync(candidate, { recursive: true, force: true });
  }
}

function validStop(stop, before) {
  return Number.isFinite(stop?.submittedAt) && Number.isFinite(stop.ts) && Number.isFinite(before) &&
    stop.submittedAt < stop.ts && stop.ts - stop.submittedAt < MAX_STOP_DURATION_MS &&
    stop.ts <= before && Date.now() - stop.ts <= STATE_TTL_MS;
}

function windowOf(stop) {
  return { submittedAt: stop.submittedAt, ts: stop.ts };
}

function sameWindow(a, b) {
  return a && b ? a.submittedAt === b.submittedAt && a.ts === b.ts : a === b;
}

function carriedWindows(previous, before, verify) {
  const prior = validStop(previous?.priorStop, before) ? previous.priorStop : null;
  const waiting = validStop(previous?.pendingStop, before) ? previous.pendingStop : null;
  const stopped = previous?.source === "stop" && validStop(previous, before) ? previous : null;
  if (stopped && verify) {
    try {
      if (verify(stopped)) return { priorStop: windowOf(stopped), pendingStop: undefined };
      if (waiting && verify(waiting)) return { priorStop: windowOf(waiting), pendingStop: windowOf(stopped) };
    } catch {}
  }
  const pending = waiting ?? stopped;
  return { priorStop: prior ? windowOf(prior) : undefined, pendingStop: pending ? windowOf(pending) : undefined };
}

function effectiveTurnState(local, global, sid, cwd, verify) {
  if (typeof cwd !== "string" || !cwd || (local && (local.sessionId !== sid || local.cwd !== cwd ||
      !["stop", "prompt-submit", "session-start"].includes(local.source)))) return local;
  if (global?.source !== "prompt-submit" || global.sessionId !== sid || global.cwd !== cwd ||
      !Number.isFinite(global.promptTs) || (local && global.promptTs <= local.ts) || global.promptTs > global.ts) return local;
  const before = global.promptTs;
  return { ...global, ...carriedWindows(local, before, validStop(local?.pendingStop, before) ? verify : undefined) };
}

export function verifiedSubmitAt(state) {
  if (state?.source === "prompt-submit" && Number.isFinite(state.promptTs)) return state.promptTs;
  if (state?.source === "stop" && Number.isFinite(state.submittedAt) && state.submittedAt < state.ts) return state.submittedAt;
  return null;
}

export function turnCutoff(state) {
  if (!state) return null;
  if (state.source === "session-start") return state.ts;
  if (state.source === "stop") {
    const cutoff = state.submittedAt ?? state.promptTs;
    return Number.isFinite(cutoff) && cutoff < state.ts ? cutoff : null;
  }
  return Number.isFinite(state.promptTs) ? state.promptTs : state.ts;
}

export function timingWindows(state) {
  if (!state) return [];
  const before = turnCutoff(state) ?? state.ts;
  const prior = [state.priorStop, state.pendingStop].filter(stop => validStop(stop, before));
  return state.source === "stop" && validStop(state, state.ts) ? [state, ...prior] : prior;
}

async function reconcilePublishedTiming(file, retained, previous, before) {
  if (previous?.source !== "stop" || !validStop(previous, before)) return;
  try {
    const { verifyStopTiming } = await import("../token-rate.mjs");
    const windows = carriedWindows(previous, before, stop => verifyStopTiming(retained.sessionId, stop));
    if (sameWindow(windows.priorStop, retained.priorStop) && sameWindow(windows.pendingStop, retained.pendingStop)) return;
    withStateWriter(file, () => {
      const current = readSessionState(retained.sessionId);
      if (current?.sessionId !== retained.sessionId || (current.cwd ?? null) !== retained.cwd) return;
      const submittedAt = verifiedSubmitAt(current);
      const retainedSubmit = verifiedSubmitAt(retained);
      const samePublication = current.source === retained.source && current.ts === retained.ts && submittedAt === retainedSubmit;
      const directStop = retained.source === "prompt-submit" && current.source === "stop" &&
        submittedAt != null && submittedAt === retainedSubmit;
      if (!samePublication && (current.ts <= retained.ts || submittedAt == null || submittedAt > current.ts ||
          (!directStop && submittedAt <= (retainedSubmit ?? retained.ts)))) return;

      const cutoff = samePublication ? before : submittedAt;
      const prior = windows.priorStop;
      const promote = validStop(prior, cutoff) && (samePublication || prior.ts < cutoff) &&
        (!validStop(current.priorStop, cutoff) || current.priorStop.ts < prior.ts);
      const priorStop = promote ? prior : current.priorStop;
      const ownsPending = samePublication || directStop;
      const inherited = current.pendingStop;
      const replacePending = sameWindow(inherited, retained.pendingStop) && (ownsPending || (
        inherited && !sameWindow(inherited, windows.pendingStop) &&
        validStop(windows.pendingStop, cutoff) && windows.pendingStop.ts < cutoff &&
        (sameWindow(inherited, prior) || sameWindow(inherited, current.priorStop))
      ));
      let pendingStop = replacePending ? windows.pendingStop : current.pendingStop;
      if ((replacePending || (ownsPending && promote)) && sameWindow(pendingStop, priorStop)) pendingStop = undefined;
      if (!sameWindow(priorStop, current.priorStop) || !sameWindow(pendingStop, current.pendingStop)) {
        writeJson(file, { ...current, priorStop, pendingStop });
      }
    });
  } catch {}
}

export async function recordPrompt(sid, cwd, source) {
  if (!isValidSessionId(sid)) return;
  const now = Date.now();
  const fields = { sessionId: sid, cwd: cwd || null, ts: now, source };
  if (source === "prompt-submit") fields.promptTs = now;
  const file = sessionStateFile(sid);
  const global = globalStateFile();
  try {
    withStateWriter(global, () => {
      if (!(readGlobalState()?.ts > now)) writeJson(global, fields);
    });
  } catch {}
  let publication;
  try {
    publication = withStateWriter(file, () => {
      const previous = readSessionState(sid);
      if (previous?.ts > now) return;
      const matching = previous?.sessionId === sid && (previous.cwd ?? null) === fields.cwd;
      const retained = { ...fields, ...carriedWindows(matching ? previous : null, now) };
      writeJson(file, retained);
      if (matching) return { retained, previous };
    });
  } catch {
    return;
  }
  if (publication) await reconcilePublishedTiming(file, publication.retained, publication.previous, now);
}

export async function recordStop(sid, cwd) {
  if (!isValidSessionId(sid)) return;
  const now = Date.now();
  const file = sessionStateFile(sid);
  let publication;
  try {
    publication = withStateWriter(file, () => {
      const local = readSessionState(sid);
      const workspace = cwd || local?.cwd || null;
      const prev = effectiveTurnState(local, readGlobalState(), sid, workspace);
      if (prev?.ts > now) return;
      const matching = prev?.sessionId === sid && (prev.cwd ?? null) === workspace;
      if (matching && prev.source === "stop" && validStop(prev, now)) return;
      const next = { sessionId: sid, cwd: workspace, ts: now, source: "stop" };
      if (matching) {
        if (prev.source === "prompt-submit" && Number.isFinite(prev.promptTs) &&
            prev.promptTs <= prev.ts && prev.promptTs < now) {
          next.submittedAt = prev.promptTs;
        } else {
          const cutoff = turnCutoff(prev);
          if (Number.isFinite(cutoff) && cutoff < now) next.promptTs = cutoff;
        }
        const before = turnCutoff(next) ?? now;
        if (validStop(prev.priorStop, before)) next.priorStop = windowOf(prev.priorStop);
        if (validStop(prev.pendingStop, before)) next.pendingStop = windowOf(prev.pendingStop);
      }
      writeJson(file, next);
      if (prev !== local && local?.source === "stop" && validStop(local.pendingStop, next.submittedAt)) return { next, local };
    });
  } catch {}
  if (publication) await reconcilePublishedTiming(file, publication.next, publication.local, publication.next.submittedAt);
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

export function readTurnState(sid, { strict = false, verifyStopTiming } = {}) {
  const local = readSessionState(sid, { strict });
  if (local && local.sessionId === sid) {
    return effectiveTurnState(local, readGlobalState(), sid, local.cwd, verifyStopTiming && (stop => verifyStopTiming(sid, stop)));
  }
  if (local && (strict || !local.sessionId)) return strict ? null : local;
  const global = readGlobalState();
  if (!local && global?.source === "prompt-submit") return effectiveTurnState(null, global, sid, global.cwd);
  if (strict) return null;
  return global?.sessionId === sid ? global : null;
}
