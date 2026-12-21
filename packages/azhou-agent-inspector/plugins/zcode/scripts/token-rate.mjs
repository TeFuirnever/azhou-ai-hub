#!/usr/bin/env node

import { loadSqlite } from "./lib/sqlite.mjs";

const { DatabaseSync } = await loadSqlite();
import os from "node:os";
import fs from "node:fs";
import path from "node:path";
import { STATE_TTL_MS, readGlobalState, globalSessionIdMatchingCwd, resolveSessionIdByCwd, readTurnState, timingWindows, turnCutoff, verifiedSubmitAt } from "./lib/session.mjs";
import { performance } from "../workbench-performance.mjs";

function readStatsConfig() {
  try {
    return JSON.parse(
      fs.readFileSync(process.env.TPS_MONITOR_CONFIG || path.join(os.homedir(), ".zcode", "tps-monitor.config.json"), "utf8")
    );
  } catch {
    return {};
  }
}
function normalizeStatsCfg(raw) {
  const f = raw && typeof raw === "object" && raw.statsFormat ? raw.statsFormat : {};
  return {
    wrap: ["quote", "code", "plain", "italic"].includes(f.wrap) ? f.wrap : "quote",
    sep: f.sep === "bar" ? "bar" : "dot",
    clock: f.clock !== false,
    spark: f.spark !== false,
    sparkMax: Math.min(8, Math.max(1, Number(f.sparkMax) || 4)),
  };
}
const STATS_CFG = normalizeStatsCfg(readStatsConfig());

const DB_PATH =
  process.env.ZCODE_USAGE_DB ||
  path.join(os.homedir(), ".zcode", "cli", "db", "db.sqlite");
const N = Number(process.env.TOKEN_RATE_WINDOW) || 5;
const HIST = Number(process.env.TOKEN_RATE_HIST) || 60;
const COMPOSER_MIN_GEN_MS = 200;
const MIN_GEN_MS = Number(process.env.TOKEN_RATE_MIN_MS) || COMPOSER_MIN_GEN_MS;
const MAX_GEN_MS = Number(process.env.TOKEN_RATE_MAX_MS) || 3_600_000;


function openDb() {
  return new DatabaseSync(DB_PATH, { readOnly: true });
}

function fallbackSessionId(db) {
  const fromGlobal = globalSessionIdMatchingCwd(process.cwd());
  if (fromGlobal) return fromGlobal;
  const byCwd = resolveSessionIdByCwd(db, process.cwd());
  if (byCwd) return byCwd;
  const st = readGlobalState();
  if (st && st.sessionId) return st.sessionId;
  const row = db
    .prepare("SELECT session_id FROM model_usage WHERE status = 'completed' ORDER BY completed_at DESC LIMIT 1")
    .get();
  return row ? row.session_id : null;
}

function resolveSession(db, sessionId) {
  const sid = sessionId || fallbackSessionId(db);
  return { sid, scoped: sessionId ? "explicit" : "auto" };
}

function scopeFor(db, sid, workbenchColumns = "") {
  const projection =
    "SELECT model_id, output_tokens, reasoning_tokens, input_tokens, cache_read_input_tokens," +
    " first_token_at, completed_at, time_to_first_token_ms, status" + workbenchColumns;
  const completed = " FROM model_usage WHERE status = 'completed'" + (sid ? " AND session_id = ?" : "");
  const main = completed + " AND query_source = 'main_turn'";
  const args = sid ? [sid] : [];
  const fromSql = db.prepare("SELECT 1" + main + " LIMIT 1").get(...args) ? main : completed;
  return { scopeSql: projection + fromSql, fromSql, args };
}

function toItem(r, minGenMs = MIN_GEN_MS) {
  const tok = r.output_tokens ?? 0;
  const reasoning = r.reasoning_tokens ?? 0;
  const hasTime = Number.isFinite(r.first_token_at) && Number.isFinite(r.completed_at) && r.completed_at > r.first_token_at;
  const genMs = hasTime ? r.completed_at - r.first_token_at : null;
  const rateTokens = tok + reasoning;
  const valid = genMs != null && genMs >= minGenMs && genMs < MAX_GEN_MS && rateTokens > 0;
  return {
    model: r.model_id,
    outputTokens: tok,
    reasoningTokens: reasoning,
    inputTokens: r.input_tokens ?? 0,
    cacheRead: r.cache_read_input_tokens ?? 0,
    ttftMs: Number.isFinite(r.time_to_first_token_ms) ? r.time_to_first_token_ms : null,
    genMs,
    tokPerSec: valid ? performance({ generated: rateTokens, generation_ms: genMs }).generationTps : null,
    completedAt: r.completed_at,
  };
}

function sessionAggregate(db, scopeSql, args, rated, includeUnrated = false) {
  if (!rated.length && !includeUnrated) return null;
  const sumRow = db
    .prepare(
      "SELECT COUNT(*) n, SUM(output_tokens) o, SUM(reasoning_tokens) r," +
      " SUM(input_tokens) i, SUM(cache_read_input_tokens) c FROM (" + scopeSql + ")"
    )
    .get(...args);
  if (!sumRow.n) return null;
  return {
    samples: rated.length,
    requests: sumRow.n ?? 0,
    avg: rated.length ? Math.round((rated.reduce((s, i) => s + i.tokPerSec, 0) / rated.length) * 10) / 10 : null,
    max: rated.length ? Math.max(...rated.map((i) => i.tokPerSec)) : null,
    min: rated.length ? Math.min(...rated.map((i) => i.tokPerSec)) : null,
    totalOutput: sumRow.o ?? 0,
    totalReasoning: sumRow.r ?? 0,
    totalInput: sumRow.i ?? 0,
    totalCacheRead: sumRow.c ?? 0,
  };
}

function query(sessionId, { includeUnrated = false } = {}) {
  const db = openDb();
  try {
    const { sid, scoped } = resolveSession(db, sessionId);
    const { scopeSql, args } = scopeFor(db, sid);
    const histRows = db.prepare(scopeSql + " ORDER BY completed_at DESC LIMIT ?").all(...args, HIST);
    const items = histRows.slice(0, N).map((row) => toItem(row));
    const rated = items.filter((i) => i.tokPerSec != null);
    const latest = rated[0] ?? items[0] ?? null;
    const session = sessionAggregate(db, scopeSql, args, rated, includeUnrated);
    return { sessionId: sid, scoped, latest, session, history: items.slice().reverse() };
  } finally {
    db.close();
  }
}

function countSessionTurns(db, sid) {
  try {
    return db.prepare(
      "SELECT COUNT(*) n FROM message WHERE session_id = ? AND json_valid(data)" +
      " AND json_extract(data, '$.role') = 'user'" +
      " AND COALESCE(json_extract(data, '$.synthetic'), 0) = 0"
    ).get(sid).n;
  } catch {
    return null;
  }
}

function turnCacheHit(rows, requests = rows) {
  let input = 0;
  let cached = 0;
  for (const row of rows) {
    const { input_tokens, cache_read_input_tokens } = row;
    if (!Number.isSafeInteger(input_tokens) || !Number.isSafeInteger(cache_read_input_tokens) ||
        input_tokens < 0 || cache_read_input_tokens < 0 || cache_read_input_tokens > input_tokens) return null;
    input += input_tokens;
    cached += cache_read_input_tokens;
  }
  if (requests.some(row => row.cache_read_input_tokens === 0 && row.reported_cache_zero !== 1)) return null;
  if (cached === 0 && (recordedTotal(requests, "input_tokens") !== input ||
      !requests.every(row => row.cache_read_input_tokens === 0))) return null;
  return performance({ input, cached }).cacheHitPercent;
}

function recordedTotal(rows, key) {
  let total = 0;
  for (const row of rows) {
    const value = row[key];
    if (!Number.isSafeInteger(value) || value < 0) return null;
    total += value;
  }
  return Number.isSafeInteger(total) ? total : null;
}

function tableColumns(db, table) {
  return new Set(db.prepare("SELECT name FROM pragma_table_info(?)").all(table).map(row => row.name));
}

const TURN_TOTALS = ["output_tokens", "input_tokens", "cache_read_input_tokens", "reasoning_tokens"];

function requestsMatchTurn(rows, rollup) {
  const ids = new Set(rows.map(row => row.logical_request_id));
  if (!rows.length || rows.length !== rollup.model_request_count || ids.size !== rows.length ||
      [...ids].some(id => typeof id !== "string" || !id)) return false;

  let comparable = false;
  for (const field of TURN_TOTALS) {
    const aggregate = rollup[field];
    if (!Number.isSafeInteger(aggregate) || aggregate < 0) continue;
    const measured = recordedTotal(rows, field);
    if (measured !== null) {
      if (measured !== aggregate) return false;
      comparable = true;
    } else {
      const known = rows.filter(row => Number.isSafeInteger(row[field]) && row[field] >= 0);
      const subtotal = recordedTotal(known, field);
      if (subtotal === null || subtotal > aggregate) return false;
    }
  }
  return comparable;
}

function hasGenerationTokens(row) {
  return recordedTotal([row], "output_tokens") !== null &&
    recordedTotal([row], "reasoning_tokens") !== null;
}

function measuredGeneration(rows) {
  const measured = rows
    .filter(hasGenerationTokens)
    .map(row => toItem(row, COMPOSER_MIN_GEN_MS))
    .filter(item => item.tokPerSec != null);
  const tokens = measured.reduce((sum, item) => sum + item.outputTokens + item.reasoningTokens, 0);
  const duration = measured.reduce((sum, item) => sum + item.genMs, 0);
  return performance({ generated: tokens, generation_ms: duration }).generationTps;
}

function optionalColumns(columns, names) {
  return names.map(name => columns.has(name) ? name : "NULL AS " + name).join(", ");
}

function cacheZeroProjection(columns) {
  return columns.has("raw_usage_json")
    ? ", CASE WHEN cache_read_input_tokens = 0 AND json_valid(raw_usage_json) THEN" +
      " json_type(raw_usage_json, '$.cacheReadTokens') = 'integer'" +
      " AND json_extract(raw_usage_json, '$.cacheReadTokens') = 0 END AS reported_cache_zero"
    : ", NULL AS reported_cache_zero";
}

function measuredRequestStart(row) {
  if (Number.isFinite(row.started_at)) return row.started_at;
  if (!Number.isFinite(row.first_token_at)) return null;
  const ttft = row.time_to_first_token_ms;
  return Number.isFinite(ttft) && ttft >= 0 ? row.first_token_at - ttft : null;
}

function attributableRequestStart(row) {
  const start = measuredRequestStart(row);
  return Number.isFinite(start) && start >= 0 && Number.isFinite(row.completed_at) &&
    start <= row.completed_at && !(row.first_token_at > row.completed_at) ? start : null;
}
function requestStartUpperBound(rows, completedAt) {
  if (completedAt != null && !Number.isFinite(completedAt)) return null;
  let bound = null;
  for (const row of rows) {
    const ended = row.completed_at;
    const first = row.first_token_at;
    if (!Number.isFinite(ended) || ended < 0 || ended > (completedAt ?? Infinity)) continue;
    const tokenTime = Number.isFinite(first) && first >= 0 && first <= ended ? first : ended;
    const time = Math.min(attributableRequestStart(row) ?? ended, tokenTime);
    bound = bound == null ? time : Math.min(bound, time);
  }
  return bound;
}

function estimatedDuration(start, end) {
  return Number.isFinite(start) && Number.isFinite(end) && start < end ? end - start : null;
}

function onlyRequestTurnInWindow(db, scope, { submittedAt, ts }) {
  const candidates = db.prepare(
    "SELECT DISTINCT turn_id FROM (" + scope.scopeSql +
    " AND completed_at > ? AND completed_at <= ? AND turn_id IS NOT NULL) LIMIT 2"
  ).all(...scope.args, submittedAt, ts);
  return candidates.length === 1 ? candidates[0].turn_id : null;
}

function measuredTurnDuration(db, requestScope, rollup, rows, windows, matchedRequests) {
  const requestStarts = rows.map(measuredRequestStart);
  if (!Number.isFinite(rollup.started_at) && !requestStarts.every(Number.isFinite)) return null;
  const starts = [rollup.started_at, ...requestStarts].filter(Number.isFinite);
  const first = starts.reduce((earliest, start) => Math.min(earliest, start), Infinity);
  if (first > rollup.completed_at) return null;
  const verifiedRequests = matchedRequests && rows.every(row =>
    attributableRequestStart(row) != null && row.completed_at <= rollup.completed_at);
  const window = windows.find(({ submittedAt, ts }) => {
    if (rollup.completed_at <= submittedAt || !rows.every(row =>
      row.completed_at > submittedAt && row.completed_at <= ts &&
      (!Number.isFinite(row.first_token_at) || (row.first_token_at >= submittedAt && row.first_token_at <= ts)))) return false;
    const nativeWithinWindow = first >= submittedAt && rollup.completed_at <= ts && starts.every(time => time <= ts);
    return nativeWithinWindow || (verifiedRequests && requestStarts.every(time => time >= submittedAt) &&
      onlyRequestTurnInWindow(db, requestScope, { submittedAt, ts }) === rollup.turn_id);
  });
  if (!window) return null;
  const firstInWindow = first >= window.submittedAt ? first
    : requestStarts.reduce((earliest, start) => Math.min(earliest, start), Infinity);
  const prior = db.prepare(
    "SELECT max(completed_at) AS ended FROM (" + requestScope.scopeSql + " AND turn_id <> ? AND completed_at < ?)"
  ).get(...requestScope.args, rollup.turn_id, firstInWindow).ended;
  return prior == null || prior <= window.submittedAt ? window.ts - window.submittedAt : null;
}

function attributedTurnStart(rollup, rowsForTurn, submittedAt) {
  const { started_at, completed_at } = rollup;
  const nativeStart = Number.isFinite(started_at) && started_at >= 0 &&
    (completed_at == null || started_at <= completed_at) ? started_at : null;
  const preferRequestStart = rollup.status === "completed" && submittedAt != null && nativeStart < submittedAt;
  if (nativeStart != null && !preferRequestStart) return nativeStart;
  if (completed_at == null) return nativeStart;
  const rows = rowsForTurn?.(rollup.turn_id) ?? [];
  if (!requestsMatchTurn(rows, rollup)) return nativeStart;
  let earliest = Infinity;
  for (const row of rows) {
    const start = attributableRequestStart(row);
    if (start == null || row.completed_at > completed_at) return nativeStart;
    earliest = Math.min(earliest, start);
  }
  return earliest;
}

function nativeRequestScope(db, sid, columns) {
  if (!["session_id", "turn_id", "status", "query_source", "model_id", "first_token_at", "completed_at",
    "time_to_first_token_ms", ...TURN_TOTALS].every(column => columns.has(column))) return null;
  const scope = scopeFor(db, sid, ", turn_id, " + optionalColumns(columns, ["logical_request_id", "started_at"]) +
    cacheZeroProjection(columns));
  const query = db.prepare(scope.scopeSql + " AND turn_id = ? ORDER BY completed_at ASC");
  return { ...scope, rowsForTurn: id => query.all(...scope.args, id) };
}

function startsBeforeSubmit(startedAt, submittedAt, rows) {
  if (startedAt != null && startedAt < submittedAt) return true;
  const requestBound = requestStartUpperBound(rows);
  return requestBound != null && requestBound < submittedAt;
}

function selectNativeRollup(db, sid, columns, rowsForTurn, {
  status = "completed", since, submitted = false, prior, before, turnId, preferStarted = false,
} = {}) {
  if (!["session_id", "turn_id", "status", "completed_at"].every(column => columns.has(column))) return null;
  const projection = optionalColumns(columns,
    [...TURN_TOTALS, "time_to_first_token_ms", "model_request_count", "started_at", "completed_at"]);
  let sql = "SELECT turn_id, status, " + projection + " FROM turn_usage" +
    " WHERE session_id = ? AND turn_id IS NOT NULL";
  if (status != null) {
    sql += " AND completed_at IS NOT NULL" + (status === "terminal"
      ? " AND status IN ('completed', 'cancelled', 'error')" : " AND status = 'completed'");
  }
  const args = [sid];
  if (since != null) {
    sql += " AND completed_at >= ?";
    args.push(since);
  }
  if (before != null) {
    sql += " AND completed_at < ?";
    args.push(before);
  }
  if (turnId != null) {
    sql += " AND turn_id = ?";
    args.push(turnId);
  }
  const newestFirst = " ORDER BY completed_at DESC";
  if (!preferStarted || turnId != null) {
    const rollup = db.prepare(sql + newestFirst + ", turn_id LIMIT 1").get(...args);
    if (!rollup) return null;
    return { rollup, startedAt: preferStarted ? attributedTurnStart(rollup, rowsForTurn) : rollup.started_at };
  }
  let attributed;
  let ambiguous;
  let fallbackStartBound;
  function rank(rollup, startedAt) {
    const candidate = { rollup, startedAt };
    if (startedAt == null) {
      if (!ambiguous || (rollup.completed_at === ambiguous.rollup.completed_at && rollup.turn_id < ambiguous.rollup.turn_id)) {
        ambiguous = candidate;
      }
    } else if (!attributed || startedAt > attributed.startedAt ||
        (startedAt === attributed.startedAt && rollup.completed_at === attributed.rollup.completed_at &&
          rollup.turn_id < attributed.rollup.turn_id)) {
      attributed = candidate;
    }
  }
  if (since == null) {
    const newest = db.prepare(sql + newestFirst + " LIMIT 1").get(...args);
    if (!newest) return null;
    rank(newest, attributedTurnStart(newest, rowsForTurn));
    const ties = db.prepare(sql + " AND completed_at = ? AND turn_id <> ?");
    for (const rollup of ties.iterate(...args, newest.completed_at, newest.turn_id)) {
      rank(rollup, attributedTurnStart(rollup, rowsForTurn));
    }
    if (!attributed) {
      fallbackStartBound = requestStartUpperBound(rowsForTurn?.(ambiguous.rollup.turn_id) ?? [], newest.completed_at);
    }
    const lowerCompletion = attributed?.startedAt ?? fallbackStartBound;
    if (lowerCompletion == null || lowerCompletion === newest.completed_at) return attributed ?? ambiguous;
    sql += " AND completed_at >= ? AND completed_at < ?";
    args.push(lowerCompletion, newest.completed_at);
  }
  for (const rollup of db.prepare(sql + newestFirst).iterate(...args)) {
    if (attributed && rollup.completed_at < attributed.startedAt) break;
    const rows = submitted ? rowsForTurn?.(rollup.turn_id) ?? [] : null;
    const startedAt = attributedTurnStart(rollup, rows ? () => rows : rowsForTurn, submitted ? since : undefined);
    if (since == null && (startedAt == null || (fallbackStartBound != null && startedAt <= fallbackStartBound))) continue;
    if (submitted && startsBeforeSubmit(startedAt, since, rows)) continue;
    if (prior && rollup.turn_id !== prior.turnId &&
        (startedAt == null || startedAt < since || (prior.startedAt != null && startedAt <= prior.startedAt))) continue;
    rank(rollup, startedAt);
  }
  return attributed ?? ambiguous ?? null;
}

function queryObservedTerminal(sessionId, since, { submitted = false, prior } = {}) {
  const db = openDb();
  try {
    const columns = tableColumns(db, "turn_usage");
    if (!["session_id", "turn_id", "status", "completed_at"].every(column => columns.has(column))) return null;
    const rowsForTurn = nativeRequestScope(db, sessionId, tableColumns(db, "model_usage"))?.rowsForTurn;
    const selected = selectNativeRollup(db, sessionId, columns, rowsForTurn, {
      status: "terminal", since, submitted, prior, preferStarted: true,
    });
    if (!selected) return null;
    const { rollup, startedAt } = selected;
    return { turnId: rollup.turn_id, status: rollup.status, startedAt, completedAt: rollup.completed_at };
  } finally {
    db.close();
  }
}

function queryWorkbenchTurn(db, sid, { windows = [], before, turnId, since, submitted, preferStarted = false }) {
  const turnColumns = tableColumns(db, "turn_usage");
  if (!["session_id", "turn_id", "status", "completed_at"].every(column => turnColumns.has(column))) return { turn: null };
  const modelColumns = tableColumns(db, "model_usage");
  const requestScope = nativeRequestScope(db, sid, modelColumns);
  const selected = selectNativeRollup(db, sid, turnColumns, requestScope?.rowsForTurn, { before, turnId, since, submitted, preferStarted });
  if (!selected) return { turn: null };
  const { rollup, startedAt } = selected;
  const rows = requestScope?.rowsForTurn(rollup.turn_id) ?? [];
  const turn = { id: rollup.turn_id, startedAt, completedAt: rollup.completed_at };
  const rowsBefore = before == null || rows.every(row => Number.isFinite(row.completed_at) && row.completed_at < before);
  const matchedRequests = rowsBefore && requestsMatchTurn(rows, rollup);
  const durationMs = requestScope && windows.length && (Number.isFinite(rollup.started_at) || matchedRequests)
    ? measuredTurnDuration(db, requestScope, rollup, rows, windows, matchedRequests) : null;
  const outputTokens = recordedTotal([rollup], "output_tokens");
  const startUpperBound = startedAt == null ? requestStartUpperBound(rows, rollup.completed_at) : null;
  const nativeCacheRead = recordedTotal([rollup], "cache_read_input_tokens");
  const verifiedZero = nativeCacheRead === 0 && matchedRequests &&
    rows.every(row => row.cache_read_input_tokens === 0 && row.reported_cache_zero === 1);
  return { turn, startUpperBound, matchedRequests, hasNativeCacheRead: nativeCacheRead != null, reasoningTokens: recordedTotal([rollup], "reasoning_tokens"), performance: {
    durationMs,
    effectiveTps: performance({ output: outputTokens, turn_ms: durationMs }).effectiveTps,
    generationTps: matchedRequests ? measuredGeneration(rows) : null,
    inputTokens: recordedTotal([rollup], "input_tokens"),
    cacheReadTokens: nativeCacheRead === 0 && !verifiedZero ? null : nativeCacheRead,
    cacheHitPercent: turnCacheHit([rollup], matchedRequests ? rows : []),
    ttftMs: recordedTotal([rollup], "time_to_first_token_ms"),
    outputTokens,
    requests: recordedTotal([rollup], "model_request_count"),
  } };
}

function hasVerifiedStopTiming(db, sessionId, stop) {
  const options = { windows: [stop], since: stop.submittedAt, submitted: true, preferStarted: true };
  const withinStop = queryWorkbenchTurn(db, sessionId, { ...options, before: stop.ts + 1 });
  if (withinStop.performance?.durationMs != null) return true;
  const scope = nativeRequestScope(db, sessionId, tableColumns(db, "model_usage"));
  if (!scope) return false;
  const turnId = onlyRequestTurnInWindow(db, scope, stop);
  if (turnId == null) return false;
  const published = queryWorkbenchTurn(db, sessionId, { ...options, turnId });
  return published.performance?.durationMs != null;
}

export function verifyStopTiming(sessionId, stop) {
  const db = openDb();
  try {
    db.exec("BEGIN");
    return hasVerifiedStopTiming(db, sessionId, stop);
  } finally {
    db.close();
  }
}

function queryTurn(sessionId, opts = {}) {
  if (opts.workbench && (typeof sessionId !== "string" || !sessionId)) return { turn: null };
  const db = openDb();
  try {
    db.exec("BEGIN");
    const sid = sessionId || fallbackSessionId(db);
    if (!sid) return { sessionId: null, turnId: null, turn: null, session: null };
    if (opts.workbench) return queryWorkbenchTurn(db, sid, opts.workbench);
    const composer = opts.composer ? { sessionTurns: countSessionTurns(db, sid) } : {};
    const modelColumns = tableColumns(db, "model_usage");
    const { scopeSql, fromSql, args } = scopeFor(db, sid, ", " + optionalColumns(modelColumns, ["started_at", "logical_request_id"]) +
      (opts.composer ? cacheZeroProjection(modelColumns) : ""));
    let session = null;
    if (!opts.composer) {
      const winRows = db.prepare(scopeSql + " ORDER BY completed_at DESC LIMIT ?").all(...args, N);
      session = sessionAggregate(db, scopeSql, args, winRows.map((row) => toItem(row)).filter((i) => i.tokPerSec != null));
    }
    let turnId = opts.composer ? opts.turnId : null;
    let turnRows = [];
    const rowsForTurn = (id, before) => db.prepare(scopeSql + " AND turn_id = ?" +
      (before == null ? "" : " AND completed_at < ?") + " ORDER BY completed_at ASC"
    ).all(...args, id, ...(before == null ? [] : [before]));
    try {
      turnId ??= db.prepare("SELECT turn_id" + fromSql + " AND turn_id IS NOT NULL" +
        " ORDER BY completed_at DESC LIMIT 1").get(...args)?.turn_id;
      if (turnId) turnRows = rowsForTurn(turnId);
    } catch {
      if (!opts.composer) return { sessionId: sid, turnId: null, turn: null, session };
    }
    const state = readTurnState(sid, {
      verifyStopTiming: (id, stop) => hasVerifiedStopTiming(db, id, stop),
    });
    const requiresSubmit = opts.current && !opts.composer;
    const sentAt = state?.sessionId === sid ? verifiedSubmitAt(state) : null;
    if (requiresSubmit) {
      const now = Date.now();
      if (sentAt == null || sentAt <= 0 || sentAt > state.ts || sentAt > now || now - sentAt > STATE_TTL_MS) {
        return { sessionId: sid, turnId: null, turn: null, session, noCurrentTurnData: true };
      }
    }
    const cutoff = requiresSubmit ? sentAt
      : opts.current && !opts.turnId ? opts.cutoff ?? turnCutoff(state) : null;
    const submitted = cutoff != null && cutoff === verifiedSubmitAt(state);
    let staleRows = turnRows.length > 0 && cutoff != null && turnRows.at(-1).completed_at < cutoff;
    let turnColumns;
    const rollupForRequest = (id, rows) => selectNativeRollup(
      db, sid, turnColumns ??= tableColumns(db, "turn_usage"), () => rows,
      { status: null, turnId: id, preferStarted: true }
    );
    let requestRollup;
    if (submitted && turnRows.length && !staleRows) {
      requestRollup = rollupForRequest(turnId, turnRows);
      if (startsBeforeSubmit(requestRollup?.startedAt, cutoff, turnRows)) {
        staleRows = true;
        const alternatives = db.prepare(
          "SELECT turn_id" + fromSql + " AND turn_id <> ? AND completed_at >= ?" +
          " GROUP BY turn_id ORDER BY MAX(completed_at) DESC"
        );
        for (const candidate of alternatives.iterate(...args, turnId, cutoff)) {
          const rows = rowsForTurn(candidate.turn_id);
          if (!(rows.at(-1)?.completed_at >= cutoff)) continue;
          const rollup = rollupForRequest(candidate.turn_id, rows);
          if (startsBeforeSubmit(rollup?.startedAt, cutoff, rows)) continue;
          turnId = candidate.turn_id;
          turnRows = rows;
          requestRollup = rollup;
          staleRows = false;
          break;
        }
      }
    }
    const lastAt = turnRows.at(-1)?.completed_at;
    const windows = timingWindows(state);
    if (!opts.composer && (!turnRows.length || staleRows)) {
      return { sessionId: sid, turnId: turnId ?? null, turn: null, session,
        ...(staleRows ? { noCurrentTurnData: true } : {}) };
    }
    const previousBefore = turnRows.length ? undefined : opts.previousBefore;
    const completed = opts.composer || windows.length
      ? queryWorkbenchTurn(db, sid, {
        windows, before: previousBefore, turnId: opts.composer ? (previousBefore == null ? opts.turnId : undefined) : turnId,
        preferStarted: opts.composer, since: opts.composer ? cutoff : undefined, submitted,
      })
      : null;
    const nativeTurn = completed?.turn;
    let nativeIsNewer = nativeTurn && nativeTurn.completedAt >= lastAt;
    if (opts.composer && nativeTurn && nativeTurn.id !== turnId && turnRows.length && !staleRows) {
      if (requestRollup === undefined) requestRollup = rollupForRequest(turnId, turnRows);
      if (nativeTurn.startedAt != null && requestRollup?.startedAt != null) {
        nativeIsNewer = nativeTurn.startedAt >= requestRollup.startedAt;
      } else if (cutoff == null && requestRollup?.startedAt != null && completed.startUpperBound != null &&
          requestRollup.startedAt > completed.startUpperBound) {
        nativeIsNewer = false;
      } else if (nativeTurn.startedAt != null) {
        const requestBound = requestStartUpperBound(turnRows, requestRollup?.rollup.completed_at);
        if (requestBound != null && nativeTurn.startedAt > requestBound) nativeIsNewer = true;
        else if (cutoff != null) {
          nativeIsNewer = Boolean(requestRollup) ||
            !turnRows.some(row => measuredRequestStart(row) > nativeTurn.completedAt);
        }
      }
    }
    if (opts.composer && nativeTurn && (!cutoff || nativeTurn.completedAt >= cutoff) &&
        (!turnRows.length || staleRows || nativeIsNewer) && nativeTurn.id !== turnId) {
      turnId = nativeTurn.id;
      turnRows = modelColumns.has("turn_id") ? rowsForTurn(turnId, previousBefore) : [];
    } else if (staleRows) {
      turnRows = [];
    }
    const native = nativeTurn && nativeTurn.id === turnId &&
      (!opts.composer || !cutoff || nativeTurn.completedAt >= cutoff) ? completed.performance : null;
    const composerTotals = opts.composer ? native : null;
    if (!turnRows.length && !composerTotals) {
      return { sessionId: sid, turnId: turnId ?? null, turn: null, session, ...composer,
        ...(staleRows ? { noCurrentTurnData: true } : {}) };
    }
    const minGenMs = opts.composer ? COMPOSER_MIN_GEN_MS : MIN_GEN_MS;
    const items = turnRows.map((row) => toItem(row, minGenMs));
    const legacyRequestStats = Boolean(composerTotals && !completed.matchedRequests && items.length &&
      turnRows.every(row => row.logical_request_id == null) &&
      (composerTotals.requests == null || composerTotals.requests === items.length));
    const requestFallback = !composerTotals || legacyRequestStats;
    const requestCacheFallback = requestFallback && composerTotals?.inputTokens == null &&
      (!composerTotals || !completed.hasNativeCacheRead);
    const segmentStats = requestFallback || completed.matchedRequests;
    const rated = segmentStats ? items.filter((item, index) => item.tokPerSec != null &&
      (!composerTotals || hasGenerationTokens(turnRows[index]))) : [];
    const ratedGenMs = rated.reduce((s, i) => s + i.genMs, 0);
    const lastAtMs = items.at(-1)?.completedAt ?? nativeTurn?.completedAt;
    const generationTps = composerTotals?.generationTps ?? (requestFallback ? performance({
      generated: rated.reduce((s, i) => s + i.outputTokens + i.reasoningTokens, 0),
      generation_ms: ratedGenMs,
    }).generationTps : null);
    const measuredMs = native?.durationMs ?? null;
    const totalMs = measuredMs ?? estimatedDuration(
      turnRows.map(row => measuredRequestStart(row) ?? row.first_token_at).filter(Number.isFinite)
        .reduce((earliest, start) => Math.min(earliest, start), Infinity),
      lastAtMs
    );
    const sparkRates = rated.slice(-STATS_CFG.sparkMax).map((i) => i.tokPerSec);
    const turn = {
      requests: composerTotals?.requests ?? (requestFallback ? items.length : null),
      rated: rated.length,
      ttftMs: composerTotals?.ttftMs ?? (requestFallback ? items[0]?.ttftMs : null),
      firstAt: items[0]?.completedAt ?? null,
      lastAt: lastAtMs,
      genMs: opts.composer && segmentStats ? items.reduce((s, i) => s + (i.genMs ?? 0), 0) : ratedGenMs,
      totalMs,
      totalMsEstimated: measuredMs === null && totalMs !== null,
      totalOutput: composerTotals ? composerTotals.outputTokens ?? (legacyRequestStats ? recordedTotal(turnRows, "output_tokens") : null)
        : items.reduce((s, i) => s + i.outputTokens, 0),
      totalReasoning: composerTotals ? completed.reasoningTokens ?? (legacyRequestStats ? recordedTotal(turnRows, "reasoning_tokens") : null)
        : items.reduce((s, i) => s + i.reasoningTokens, 0),
      tokPerSec: generationTps,
      peak: rated.length ? Math.max(...rated.map((i) => i.tokPerSec)) : null,
      spark: STATS_CFG.spark ? sparkBars(sparkRates) : "",
      ...(opts.composer ? {
        completedAt: composerTotals ? nativeTurn.completedAt : null,
        cacheHitPercent: requestCacheFallback ? turnCacheHit(turnRows) : composerTotals.cacheHitPercent,
        ...(requestFallback ? { requestDerived: true } : {}),
      } : {}),
    };
    return { sessionId: sid, turnId, turn, session, ...composer };
  } finally {
    db.close();
  }
}

const SESSIONS_WITHIN_MS = Number(process.env.TPS_SESSIONS_WITHIN_MS) || 24 * 3600 * 1000;
const SESSIONS_HIST = Number(process.env.TPS_SESSIONS_HIST) || 40;
const SESSIONS_RING = 64;
const SESSIONS_ACTIVE_MS = 10 * 60 * 1000;
const SESSIONS_GENERATING_MS = 8000;
const SESSIONS_OVERLAP_MS = 10000;

const sessionsStore = new Map();

function newSubsetState() {
  return { lastAt: 0, lastItem: null, ring: [], totals: { n: 0, o: 0, r: 0, i: 0, c: 0 }, turn: null };
}
function newLaneState(cwd) {
  return { cwd: cwd || null, main: newSubsetState(), all: newSubsetState() };
}

function ingestRow(st, row) {
  const t = toItem(row);
  if (row.completed_at >= st.lastAt) {
    st.lastItem = t;
    st.lastAt = row.completed_at;
  }
  if (t.tokPerSec != null) {
    const index = st.ring.findIndex((point) =>
      point.at > t.completedAt || (point.at === t.completedAt && point.id > row.rid)
    );
    st.ring.splice(index < 0 ? st.ring.length : index, 0, { at: t.completedAt, id: row.rid, rate: t.tokPerSec });
    if (st.ring.length > SESSIONS_RING) st.ring.shift();
  }
  st.totals.n += 1;
  st.totals.o += t.outputTokens;
  st.totals.r += t.reasoningTokens;
  st.totals.i += t.inputTokens;
  st.totals.c += t.cacheRead;

  const tid = row.turn_id ?? null;
  if (!st.turn || st.turn.id !== tid) {
    if (st.turn && t.completedAt < st.turn.lastAt) return;
    st.turn = {
      id: tid, requests: 0, rated: 0, ratedTokens: 0, ratedGenMs: 0,
      ttftMs: t.ttftMs, firstAt: t.completedAt, lastAt: t.completedAt,
      genMs: 0, totalOutput: 0, totalReasoning: 0, peak: null,
    };
  }
  const turn = st.turn;
  turn.requests += 1;
  turn.lastAt = Math.max(turn.lastAt, t.completedAt);
  if (t.completedAt < turn.firstAt) {
    turn.firstAt = t.completedAt;
    turn.ttftMs = t.ttftMs;
  }
  turn.genMs += t.genMs ?? 0;
  turn.totalOutput += t.outputTokens;
  turn.totalReasoning += t.reasoningTokens;
  if (t.tokPerSec != null) {
    turn.rated += 1;
    turn.ratedTokens += t.outputTokens + t.reasoningTokens;
    turn.ratedGenMs += t.genMs;
    turn.peak = Math.max(turn.peak ?? 0, t.tokPerSec);
  }
}

function turnView(st) {
  const t = st.turn;
  if (!t || t.id == null || t.requests === 0) return null;
  return {
    requests: t.requests,
    rated: t.rated,
    ttftMs: t.ttftMs,
    firstAt: t.firstAt,
    lastAt: t.lastAt,
    genMs: t.genMs,
    totalOutput: t.totalOutput,
    totalReasoning: t.totalReasoning,
    tokPerSec: performance({ generated: t.ratedTokens, generation_ms: t.ratedGenMs }).generationTps,
    peak: t.peak,
    requestDerived: true,
  };
}

function querySessions(opts = {}) {
  const withinMs = opts.withinMs ?? SESSIONS_WITHIN_MS;
  const histMax = Math.min(opts.histMax ?? SESSIONS_HIST, SESSIONS_RING);
  const laneMax = opts.laneMax ?? 12;
  const db = openDb();
  try {
    const now = Date.now();
    const existing = opts.fresh ? null : sessionsStore.get(withinMs);
    const cache = existing ?? { lastSeenAt: 0, seen: new Map(), lanes: new Map() };
    db.exec("BEGIN");

    const known = new Map();
    try {
      const rows = db
        .prepare(
          "SELECT id, directory, time_updated FROM session" +
            " WHERE (time_deleted IS NULL OR time_deleted = 0) AND time_updated > ?"
        )
        .all(now - withinMs);
      for (const r of rows) known.set(r.id, { cwd: r.directory, timeUpdated: r.time_updated });
    } catch {}

    const newSessions = new Set();
    const laneFor = (sid) => {
      let lane = cache.lanes.get(sid);
      if (!lane) {
        lane = newLaneState(known.get(sid)?.cwd);
        cache.lanes.set(sid, lane);
        newSessions.add(sid);
      }
      return lane;
    };
    for (const [sid, session] of known) laneFor(sid).cwd = session.cwd || null;

    const since = Math.max(now - withinMs, cache.lastSeenAt - SESSIONS_OVERLAP_MS);
    const rows = db
      .prepare(
        "SELECT rowid AS rid, session_id, query_source, model_id, output_tokens, reasoning_tokens," +
          " input_tokens, cache_read_input_tokens, first_token_at, completed_at, time_to_first_token_ms, turn_id" +
          " FROM model_usage WHERE status = 'completed' AND completed_at > ?"
      )
      .all(since)
      .sort((a, b) => a.completed_at - b.completed_at || a.rid - b.rid);
    for (const row of rows) {
      if (cache.seen.has(row.rid)) continue;
      cache.seen.set(row.rid, row.completed_at);
      const lane = laneFor(row.session_id);
      ingestRow(lane.all, row);
      if (row.query_source === "main_turn") ingestRow(lane.main, row);
      cache.lastSeenAt = Math.max(cache.lastSeenAt, row.completed_at);
    }
    const activityStart = now - withinMs;
    const cutoff = Math.max(activityStart, cache.lastSeenAt - SESSIONS_OVERLAP_MS);
    for (const [id, completedAt] of cache.seen) {
      if (completedAt <= cutoff) cache.seen.delete(id);
    }

    if (newSessions.size) {
      const totals = db.prepare(
        "SELECT session_id, COUNT(*) n, SUM(output_tokens) o, SUM(reasoning_tokens) r," +
        " SUM(input_tokens) i, SUM(cache_read_input_tokens) c," +
        " COUNT(CASE WHEN query_source = 'main_turn' THEN 1 END) main_n," +
        " SUM(CASE WHEN query_source = 'main_turn' THEN output_tokens ELSE 0 END) main_o," +
        " SUM(CASE WHEN query_source = 'main_turn' THEN reasoning_tokens ELSE 0 END) main_r," +
        " SUM(CASE WHEN query_source = 'main_turn' THEN input_tokens ELSE 0 END) main_i," +
        " SUM(CASE WHEN query_source = 'main_turn' THEN cache_read_input_tokens ELSE 0 END) main_c" +
        " FROM model_usage WHERE status = 'completed' AND session_id IN (SELECT value FROM json_each(?))" +
        " GROUP BY session_id"
      ).all(JSON.stringify([...newSessions]));
      for (const row of totals) {
        const lane = cache.lanes.get(row.session_id);
        lane.all.totals = { n: row.n, o: row.o ?? 0, r: row.r ?? 0, i: row.i ?? 0, c: row.c ?? 0 };
        lane.main.totals = { n: row.main_n, o: row.main_o ?? 0, r: row.main_r ?? 0, i: row.main_i ?? 0, c: row.main_c ?? 0 };
      }
    }

    for (const [sid, lane] of cache.lanes) {
      if (!known.has(sid) && lane.all.lastAt <= activityStart) cache.lanes.delete(sid);
    }

    const generatingSids = new Set();
    try {
      const cand = [...cache.lanes.entries()]
        .filter(([sid, l]) => Math.max(l.all.lastAt, known.get(sid)?.timeUpdated || 0) > now - 60 * 60 * 1000)
        .map(([sid]) => sid);
      if (cand.length) {
        const ph = cand.map(() => "?").join(",");
        for (const r of db
          .prepare(
            "SELECT DISTINCT session_id FROM part WHERE session_id IN (" + ph + ")" +
              " AND time_updated > ?" +
              " AND json_extract(data, '$.type') = 'tool' AND json_extract(data, '$.state.status') = 'running'"
          )
          .all(...cand, now - 10 * 60 * 1000)) {
          generatingSids.add(r.session_id);
        }
      }
    } catch {}

    const lanes = [];
    for (const [sid, lane] of cache.lanes) {
      const st = lane.main.totals.n > 0 ? lane.main : lane.all;
      const lastAt = Math.max(lane.all.lastAt, known.get(sid)?.timeUpdated || 0);
      const status =
        (lane.all.lastAt > 0 && now - lane.all.lastAt <= SESSIONS_GENERATING_MS) || generatingSids.has(sid)
          ? "generating"
          : lastAt > 0 && now - lastAt <= SESSIONS_ACTIVE_MS
            ? "active"
            : "idle";
      const rated = st.ring.map((point) => point.rate);
      const session = st.totals.n
        ? {
            requests: st.totals.n,
            totalOutput: st.totals.o,
            totalReasoning: st.totals.r,
            totalInput: st.totals.i,
            totalCacheRead: st.totals.c,
            avg: rated.length ? Math.round((rated.reduce((s, v) => s + v, 0) / rated.length) * 10) / 10 : null,
            max: rated.length ? Math.max(...rated) : null,
          }
        : null;
      const cwd = lane.cwd;
      lanes.push({
        sessionId: sid,
        cwd,
        label: cwd ? path.basename(cwd) : sid.slice(0, 13),
        model: st.lastItem ? st.lastItem.model : null,
        status,
        lastAt: lastAt || null,
        latest: st.lastItem,
        turn: turnView(st),
        history: rated.slice(-histMax),
        session,
      });
    }
    lanes.sort((a, b) => (b.lastAt || 0) - (a.lastAt || 0));

    if (!opts.fresh) sessionsStore.set(withinMs, cache);
    const result = { ts: now, withinMs, sessions: lanes.slice(0, laneMax), total: lanes.length };
    if (opts.focusedSessionId != null) {
      result.focusedSession = lanes.find((session) => session.sessionId === opts.focusedSessionId) ?? null;
    }
    return result;
  } finally {
    db.close();
  }
}

function fmtCompact(n) {
  if (n >= 1_000_000) return (n / 1_000_000).toFixed(1) + "M";
  if (n >= 10_000) return Math.round(n / 1000) + "k";
  if (n >= 1000) return (n / 1000).toFixed(1) + "k";
  return String(n);
}

function fmtNum(n) {
  return n.toLocaleString("en-US");
}

function formatLine(r) {
  const l = r.latest;
  if (!l) return "暂无已完成的模型请求";
  const t = new Date(l.completedAt).toLocaleTimeString("zh-CN", { hour12: false });
  const parts = [
    `⚡ ${l.tokPerSec ?? "-"} tok/s(上轮)`,
    `首字 ${l.ttftMs != null ? (l.ttftMs / 1000).toFixed(1) : "-"}s`,
    `输出 ${fmtNum(l.outputTokens)}${l.reasoningTokens ? `(+${fmtNum(l.reasoningTokens)} 思考)` : ""} tok / 生成 ${l.genMs != null ? (l.genMs / 1000).toFixed(1) : "-"}s`,
  ];
  if (r.session) {
    parts.push(`近${r.session.samples}次均 ${r.session.avg} / 峰 ${r.session.max}`);
    parts.push(`累计 ${fmtCompact(r.session.totalOutput + r.session.totalReasoning)} tok`);
  }
  parts.push(`⏱ ${t}`);
  return parts.join(" · ");
}

function sparkBars(vals) {
  if (!vals || vals.length < 2) return "";
  const min = Math.min(...vals), max = Math.max(...vals);
  const bars = "▁▂▃▄▅▆▇█";
  return vals.map((v) => bars[Math.round(((v - min) / (max - min || 1)) * 7)]).join("");
}

function fmtDur(ms) {
  const s = ms / 1000;
  if (s < 59.95) return s.toFixed(1) + "s";
  const totalSec = Math.round(s);
  if (totalSec < 3600) {
    return Math.floor(totalSec / 60) + "m" + String(totalSec % 60).padStart(2, "0") + "s";
  }
  return Math.floor(totalSec / 3600) + "h" + String(Math.floor((totalSec % 3600) / 60)).padStart(2, "0") + "m";
}

function fmtTurnDuration(turn) {
  if (turn.totalMs == null) return "-";
  return (turn.totalMsEstimated ? "≈" : "") + fmtDur(turn.totalMs);
}

function formatTurnLine(r, cfg = STATS_CFG) {
  const t = r.turn;
  if (!t) return "暂无本轮请求记录";
  const time = new Date(t.lastAt).toLocaleTimeString("zh-CN", { hour12: false });
  const rate = `${t.tokPerSec ?? "-"} tok/s`;
  const head = [`⚡ ${cfg.wrap === "code" ? rate : `**${rate}**`}`];
  const seg = [
    `首字 ${t.ttftMs != null ? (t.ttftMs / 1000).toFixed(1) + "s" : "-"}`,
  ];
  if (t.requests > 1) seg.push(`${t.requests} 段`);
  seg.push(`输出 ${fmtNum(t.totalOutput)}${t.totalReasoning ? `(+${fmtNum(t.totalReasoning)} 思考)` : ""} tok${t.requests > 1 ? ` · 峰 ${t.peak ?? "-"}` : ""}`);
  if (r.session) seg.push(`累计 ${fmtCompact(r.session.totalOutput + r.session.totalReasoning)}`);
  seg.push(`净 ${t.genMs > 0 ? fmtDur(t.genMs) : "-"} / 总 ${fmtTurnDuration(t)}`);
  if (cfg.clock) seg.push(`⏱ ${time}`);
  const sepStr = cfg.sep === "dot" ? " · " : " │ ";
  return head.join(" ") + sepStr + seg.join(sepStr);
}

function formatTurnTable(r) {
  const t = r.turn;
  if (!t) return "";
  const time = new Date(t.lastAt).toLocaleTimeString("zh-CN", { hour12: false });
  const head = ["⚡ 本轮", "走势", "首字", "输出", "峰值", "净 / 总", "会话累计", "⏱"];
  const row = [
    `**${t.tokPerSec ?? "-"}** tok/s`,
    t.spark ? `${t.spark}${t.requests > 1 ? ` ×${t.requests}` : ""}` : "—",
    t.ttftMs != null ? (t.ttftMs / 1000).toFixed(1) + "s" : "-",
    fmtNum(t.totalOutput) + (t.totalReasoning ? ` +${fmtNum(t.totalReasoning)}思考` : "") + " tok",
    t.requests > 1 ? String(t.peak ?? "-") : "—",
    `${t.genMs > 0 ? fmtDur(t.genMs) : "-"} / ${fmtTurnDuration(t)}`,
    r.session ? fmtCompact(r.session.totalOutput + r.session.totalReasoning) + " tok" : "-",
    time,
  ];
  const line = (cells) => `| ${cells.join(" | ")} |`;
  return [line(head), "|" + head.map(() => ":---:").join("|") + "|", line(row)].join("\n");
}

function buildTurnCard(r) {
  const t = r.turn;
  if (!t) return "";
  const time = new Date(t.lastAt).toLocaleTimeString("zh-CN", { hour12: false });
  const LV = { "▁": 16, "▂": 29, "▃": 42, "▄": 55, "▅": 68, "▆": 81, "▇": 90, "█": 100 };
  const bars = t.spark
    ? [...t.spark]
        .map((c) => {
          const h = LV[c] ?? 50;
          return `<div style="width:7px;height:${h}%;border-radius:2px;background:var(--viz-series-1);opacity:${(0.45 + (h / 100) * 0.55).toFixed(2)}"></div>`;
        })
        .join("")
    : `<div style="width:7px;height:100%;border-radius:2px;background:var(--viz-series-1);opacity:.9"></div>`;
  const chip = (k, v) =>
    `<div><div class="text-small text-muted">${k}</div><div class="tabular-nums">${v}</div></div>`;
  return `<div id="tps-turn-stats">
  <div class="card" style="padding:14px 18px;display:flex;align-items:center;gap:22px;flex-wrap:wrap;">
    <div style="display:flex;align-items:center;gap:12px;">
      <i data-lucide="zap" aria-hidden="true" style="color:var(--viz-series-1)"></i>
      <div>
        <div class="text-small text-muted">本轮速率</div>
        <div style="display:flex;align-items:baseline;gap:6px;">
          <span class="viz-stat-value tabular-nums">${t.tokPerSec ?? "-"}</span>
          <span class="text-small text-muted">tok/s</span>
        </div>
        <div class="text-small text-muted">${t.requests} 段${t.requests > 1 && t.peak != null ? ` · 峰 ${t.peak}` : ""}</div>
      </div>
    </div>
    <div style="display:flex;align-items:flex-end;gap:3px;height:40px" role="img" aria-label="本轮各段速率走势">${bars}</div>
    <div style="flex:1"></div>
    <div class="viz-row" style="gap:18px;align-items:center">
      ${chip("首字", t.ttftMs != null ? (t.ttftMs / 1000).toFixed(1) + "s" : "-")}
      ${chip("输出", fmtNum(t.totalOutput) + (t.totalReasoning ? ` +${fmtNum(t.totalReasoning)}思考` : "") + ' <span class="text-small text-muted">tok</span>')}
      ${r.session ? chip("累计", fmtCompact(r.session.totalOutput + r.session.totalReasoning)) : ""}
      ${chip("净 / 总", `${t.genMs > 0 ? fmtDur(t.genMs) : "-"} / ${fmtTurnDuration(t)}`)}
      ${r.session && r.session.avg != null ? chip("近段均", String(r.session.avg)) : ""}
      ${chip("时刻", time)}
    </div>
  </div>
</div>`;
}

if (process.argv[1] && process.argv[1].endsWith("token-rate.mjs")) {
  const json = process.argv.includes("--json");
  const turnOnly = process.argv.includes("--turn");
  const current = process.argv.includes("--current");
  const sessionsMode = process.argv.includes("--sessions");
  const table = process.argv.includes("--table");
  const card = process.argv.includes("--card");
  const outIdx = process.argv.indexOf("--out");
  const outFile = outIdx !== -1 ? process.argv[outIdx + 1] : null;
  const sid = process.env.ZCODE_SESSION_ID || process.env.CLAUDE_SESSION_ID || null;
  if (sessionsMode) {
    const r = querySessions();
    if (json) console.log(JSON.stringify(r, null, 2));
    else {
      for (const s of r.sessions) {
        const icon = s.status === "generating" ? "●" : s.status === "active" ? "◦" : "·";
        const state = s.status === "generating" ? "生成中" : s.status === "active" ? "活跃" : "空闲";
        const rate =
          s.turn && s.turn.tokPerSec != null
            ? `本轮 ${s.turn.tokPerSec} tok/s${s.turn.requests > 1 ? `(${s.turn.requests} 段)` : ""}`
            : s.latest && s.latest.tokPerSec != null
              ? `最近 ${s.latest.tokPerSec} tok/s`
              : "暂无速率样本";
        const cum = s.session ? `累计 ${fmtCompact(s.session.totalOutput + s.session.totalReasoning)} tok` : "无数据";
        const t = s.lastAt ? new Date(s.lastAt).toLocaleTimeString("zh-CN", { hour12: false }) : "--:--:--";
        console.log(`${icon} ${s.label}  ${rate} · ${cum} · ${state}${s.cwd ? ` · ${s.cwd}` : ""} · ${t}`);
      }
    }
  } else if (turnOnly) {
    const r = queryTurn(sid, { current });
    if (json) {
      const { turnId, turn, session, noCurrentTurnData } = r;
      console.log(JSON.stringify({ turnId, turn, session, noCurrentTurnData }, null, 2));
    } else if (card) {
      if (r.turn && outFile) {
        try {
          fs.mkdirSync(path.dirname(outFile), { recursive: true });
          fs.writeFileSync(outFile, buildTurnCard(r));
        } catch {}
      }
    }
    else if (table && r.turn) console.log(formatTurnTable(r));
    else if (r.turn || r.noCurrentTurnData) console.log(formatTurnLine(r));
  } else {
    const r = query(sid);
    if (json) {
      const { scoped, latest, session, history } = r;
      console.log(JSON.stringify({ scoped, latest, session, history }, null, 2));
    } else {
      const s = r.session;
      console.log(formatLine(r));
      if (s) {
        console.log(`会话累计:输出 ${fmtNum(s.totalOutput)}${s.totalReasoning ? `(+${fmtNum(s.totalReasoning)} 思考)` : ""} tok · 输入 ${fmtNum(s.totalInput)} tok(其中缓存读 ${fmtNum(s.totalCacheRead)}) · 请求 ${s.requests} 次`);
      }
    }
  }
}

export { query, queryTurn, queryObservedTerminal, querySessions, formatLine, formatTurnLine, formatTurnTable, buildTurnCard, fmtCompact, fmtNum };
