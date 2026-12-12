import { mkdirSync, readFileSync, renameSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { snapshot } from "./scripts/lib/collect-core.mjs";
import { readTurnState, timingWindows, turnCutoff, verifiedSubmitAt } from "./scripts/lib/session.mjs";
import { performance } from "./workbench-performance.mjs";

const numbers = new Intl.NumberFormat("en-US");
const compactNumbers = new Intl.NumberFormat("en-US", { notation: "compact", maximumFractionDigits: 1 });
const compact = (value) => compactNumbers.format(value).replace(/K$/, "k");
const rateValue = (value) => value < 1000 ? value.toFixed(1) : compact(value);
const countText = (value) => value == null ? "—" : numbers.format(value);
const englishCount = (value, noun) => `${countText(value)} ${noun}${value === 1 ? "" : "s"}`;
const seconds = (ms, unit) => ms == null ? "—" : `${(ms / 1000).toFixed(1)} ${unit}`;

const chinese = {
  live: "流式估算",
  last: "最近一段",
  turns: (count) => `会话 ${countText(count)} 轮`,
  segments: (count, current, recorded) => `${current ? "本轮" : "最近一轮"}${recorded ? "已记录" : ""} ${countText(count)} 段`,
  waiting: "本轮等待请求完成",
  empty: "暂无请求统计",
  output: "输出",
  reasoning: "思考",
  peak: "峰值",
  avg: "均速",
  tooShort: "样本过短",
  first: "首字",
  net: "净生成",
  total: "总用时",
  seconds: "秒",
  milliseconds: "毫秒",
  cache: "缓存命中",
  open: "打开 Super Workbench",
};

const english = {
  live: "Live estimate",
  last: "Last segment",
  turns: (count) => englishCount(count, "turn"),
  segments: (count, current, recorded) => `${englishCount(count, recorded ? "recorded segment" : "segment")} ${current ? "this" : "last"} turn`,
  waiting: "Waiting for request to finish",
  empty: "No request stats",
  output: "Output",
  reasoning: "Reasoning",
  peak: "Peak",
  avg: "Avg",
  tooShort: "Sample too short",
  first: "TTFT",
  net: "Net gen",
  total: "Total",
  seconds: "s",
  milliseconds: "ms",
  cache: "Cache hit",
  open: "Open Super Workbench",
};

const copyForLocale = (locale) => /^zh(?:[-_]|$)/i.test(locale) ? chinese : english;

function observedAfterRecord(record, stream) {
  return stream?.requestId && (!record || ((record.source === "session-start" || record.source === "stop") &&
    stream.observedAt > record.ts));
}

function turnActivity(record, stream, observed) {
  const stopped = record?.source === "stop";
  const submitted = record?.source === "prompt-submit";
  return {
    stopped,
    submitted,
    observed,
    streaming: Boolean(stream && (!stopped || (observed != null && stream.observedAt > record.ts))),
    cutoff: observed ?? turnCutoff(record),
  };
}

function rateTooltip(text, summary, rateLabel, streaming, copy) {
  const lines = [rateLabel ? `${text} · ${rateLabel}` : text];
  if (summary) {
    const { sessionTurns, turn, current } = summary;
    const turns = copy.turns(sessionTurns);
    if (turn) {
      lines.push(
        `${turns} · ${copy.segments(turn.requests, current, turn.requestDerived)}`,
        `${copy.first} ${seconds(turn.ttftMs, copy.seconds)} · ${copy.total} ${turn.totalMsEstimated ? "≈" : ""}${seconds(turn.totalMs, copy.seconds)}`,
      );
    } else {
      lines.push(`${turns} · ${streaming ? copy.waiting : copy.empty}`);
    }
  }
  const cacheHit = summary?.turn?.cacheHitPercent;
  const stats = Number.isFinite(cacheHit) ? [`${copy.cache} ${cacheHit}%`] : [];
  const tooltip = [...lines, ...stats, "", copy.open].join("\n");
  return tooltip.length <= 200 ? tooltip : [lines[0], ...stats, "", copy.open].join("\n");
}

function supportsDesktopVersion(version) {
  const match = /^(\d+)\.(\d+)\.(\d+)(?:\+[\w.-]+)?$/.exec(version);
  if (!match) return false;
  const [major, minor, patch] = match.slice(1).map(Number);
  return major > 3 || (major === 3 && (minor > 18 || (minor === 18 && patch >= 2)));
}

function measuredContextPercent(composition, sessionId) {
  if (composition?.sessionId !== sessionId || composition.phase !== "request") return undefined;
  const used = composition.providerContextTokens;
  const window = composition.model?.contextWindow;
  if (!Number.isSafeInteger(used) || used < 0 || !Number.isSafeInteger(window) || window <= 0) return undefined;
  return performance({ context_used: used, context_window: window }).contextUsagePercent;
}

export async function activate(ctx) {
  let version;
  try {
    const manifest = join(process.resourcesPath, "app.asar", "package.json");
    ({ version } = JSON.parse(readFileSync(manifest, "utf8")));
  } catch {
    ctx.log.warn("Could not determine the ZCode Desktop version. TPS requires ZCode 3.18.2 or later.");
    return;
  }
  if (!supportsDesktopVersion(version)) {
    ctx.log.warn(`TPS requires ZCode 3.18.2 or later (installed: ${version}).`);
    return;
  }

  const directory = join(ctx.extension.dataPath, "rates");
  const completed = new Map();
  const estimates = new Map();
  const summaries = new Map();
  const finalRefreshes = new Map();
  const observedStarts = new Map();
  const contextReadings = new Map();

  function contextFor(sessionId) {
    if (!ctx.context?.get || !ctx.context?.onDidChange) return undefined;
    const reading = contextReadings.get(sessionId);
    if (reading) return reading.percent;
    const next = {};
    contextReadings.set(sessionId, next);
    void Promise.resolve().then(() => ctx.context.get({ sessionId })).then((composition) => {
      next.percent = measuredContextPercent(composition, sessionId);
    }).catch(() => {
      if (contextReadings.get(sessionId) === next) contextReadings.delete(sessionId);
    });
    return undefined;
  }
  ctx.context?.onDidChange?.(({ sessionId }) => contextReadings.delete(sessionId));

  let copy = copyForLocale(Intl.DateTimeFormat().resolvedOptions().locale);
  const fileFor = (sessionId) => join(directory, `${encodeURIComponent(sessionId)}.json`);

  function show(sessionId) {
    const summary = summaries.get(sessionId);
    const estimate = summary?.current === false ? null : estimates.get(sessionId);
    const rate = estimate?.rate ?? completed.get(sessionId)?.rate;
    const text = rate == null ? "— tok/s" : `${rateValue(rate)} tok/s`;
    const rateLabel = estimate?.rate != null ? copy.live : rate == null ? "" : copy.last;
    const tooltip = rateTooltip(text, summary, rateLabel, Boolean(estimate), copy);
    ctx.slots.update("tps", { text, tooltip }, sessionId ? { sessionId } : "app");
  }

  function sessionActivity(queryObservedTerminal, sessionId, record) {
    const stream = estimates.get(sessionId);
    let window = observedStarts.get(sessionId);
    let observed = window?.since;
    const submittedAt = verifiedSubmitAt(record);
    if (observed != null && submittedAt != null && submittedAt > observed) {
      observedStarts.delete(sessionId);
      window = null;
      observed = null;
    }
    const since = observed ?? submittedAt;
    const prior = window?.terminal;
    const candidate = Number.isFinite(since) ? queryObservedTerminal(sessionId, since, {
      submitted: observed == null,
      prior,
    }) : null;
    const terminal = candidate ?? prior;
    if (terminal) {
      const newestStream = stream ?? finalRefreshes.get(sessionId)?.stream;
      if (observed != null && observedAfterRecord(record, newestStream) && newestStream.observedAt > terminal.completedAt) {
        const nextStart = terminal.completedAt + 1;
        observedStarts.set(sessionId, { since: nextStart });
        return turnActivity(record, stream, nextStart);
      }
      if (window) window.terminal = terminal;
      const activity = turnActivity(record, null, observed);
      const interruptedBefore = terminal.status === "completed"
        ? undefined : terminal.startedAt ?? activity.cutoff ?? terminal.completedAt;
      return { ...activity, terminal, interruptedBefore };
    }
    return turnActivity(record, stream, observed);
  }

  function readSummary(queryTurn, queryObservedTerminal, sessionId) {
    const record = readTurnState(sessionId);
    const pending = finalRefreshes.get(sessionId)?.stream;
    const { stopped, submitted, observed, streaming, cutoff, terminal, interruptedBefore } =
      sessionActivity(queryObservedTerminal, sessionId, record);
    const matchedStop = pending && stopped && Number.isFinite(record.submittedAt) &&
      record.submittedAt <= pending.observedAt && pending.observedAt <= record.ts;
    const legacyPrompt = pending && !record?.source && cutoff != null;
    const current = terminal ? terminal.status === "completed" && Boolean(matchedStop)
      : submitted || streaming || observed != null || Boolean(matchedStop || legacyPrompt);
    const summary = queryTurn(sessionId, {
      current, cutoff, composer: true, turnId: terminal?.turnId, previousBefore: interruptedBefore,
    });
    return { ...summary, current };
  }

  async function refreshStats(sessionId, refresh) {
    try {
      const { queryTurn, queryObservedTerminal } = await import("./scripts/token-rate.mjs");
      if (refresh && finalRefreshes.get(sessionId) !== refresh) return;
      const summary = readSummary(queryTurn, queryObservedTerminal, sessionId);
      if (refresh?.stream && summary.current && summary.turn) {
        if (refresh.turnId && refresh.turnId !== summary.turnId) {
          finalRefreshes.delete(sessionId);
          return;
        }
        refresh.turnId = summary.turnId;
      }
      summaries.set(sessionId, summary);
      show(sessionId);
      return summary;
    } catch (error) {
      ctx.log.warn("Could not refresh TPS details", error);
    }
  }

  const retryDelays = [200, 600, 1500];
  async function reconcileFinalStats(sessionId, refresh, attempt = 0) {
    const summary = await refreshStats(sessionId, refresh);
    if (finalRefreshes.get(sessionId) !== refresh) return;
    const verified = refresh.stream && summary?.current && summary.turn?.totalMs != null && !summary.turn.totalMsEstimated;
    if (verified || attempt === retryDelays.length) {
      finalRefreshes.delete(sessionId);
      return;
    }
    setTimeout(() => void reconcileFinalStats(sessionId, refresh, attempt + 1), retryDelays[attempt]).unref();
  }

  function restore(sessionId) {
    if (!completed.has(sessionId)) {
      let rate = null;
      try {
        const saved = JSON.parse(readFileSync(fileFor(sessionId), "utf8"));
        if (Number.isFinite(saved) && saved > 0) rate = saved;
      } catch (error) {
        if (error.code !== "ENOENT") ctx.log.warn("Could not read saved token rate", error);
      }
      completed.set(sessionId, { rate });
    }
    show(sessionId);
    return refreshStats(sessionId);
  }

  function restoreVisible(sessions) {
    return Promise.all(sessions
      .filter(({ sessionId }) => !estimates.has(sessionId))
      .map(({ sessionId }) => restore(sessionId)));
  }

  show(null);
  ctx.env?.onDidChange?.(({ locale }) => {
    const next = copyForLocale(locale);
    if (next === copy) return;
    copy = next;
    show(null);
    for (const sessionId of new Set([...completed.keys(), ...estimates.keys()])) show(sessionId);
  });
  let panelArtwork;
  function readArtwork() {
    const image = (file) => "data:image/webp;base64," +
      readFileSync(new URL("./dashboard/" + file, import.meta.url), "base64");
    return panelArtwork ??= { portrait: image("azhou.webp"), wallpaper: image("wallpaper.webp") };
  }

  ctx.views.register("session-performance", {
    entry: "./dashboard/performance.html",
    tools: {
      session_performance: {
        async run(_input, { view }) {
          const sessionId = view?.sessionId;
          if (typeof sessionId !== "string" || !sessionId) return { state: "unbound" };
          try {
            const { queryTurn, queryObservedTerminal, verifyStopTiming } = await import("./scripts/token-rate.mjs");
            const record = readTurnState(sessionId, { strict: true, verifyStopTiming });
            const { stopped, submitted, observed, streaming, cutoff, terminal, interruptedBefore } =
              sessionActivity(queryObservedTerminal, sessionId, record);
            const interrupted = terminal && terminal.status !== "completed";
            const running = !terminal && (submitted || streaming);
            const before = interrupted ? interruptedBefore
              : running ? (record?.source === "session-start" ? observed : cutoff) : null;
            if (running && before == null) return { state: "running" };
            const windows = timingWindows(record);
            const turnId = terminal?.status === "completed" ? terminal.turnId : undefined;
            const summary = queryTurn(sessionId, { workbench: { windows, before, turnId, preferStarted: true } });
            if (interrupted) {
              return summary.performance
                ? { state: "interrupted", lastCompleted: { state: "complete", ...summary.performance } }
                : { state: "interrupted" };
            }
            const awaitingObserved = !running && observed != null &&
              (!summary.turn || summary.turn.completedAt < observed);
            const pendingRun = awaitingObserved && (!stopped || record.ts < observed);
            const awaitingCurrent = stopped && cutoff != null &&
              (!summary.turn || summary.turn.completedAt < cutoff || (cutoff === verifiedSubmitAt(record) && !terminal));
            if (!summary.performance) {
              return { state: running || pendingRun ? "running" : awaitingCurrent || awaitingObserved || windows.length ? "unavailable" : "empty" };
            }
            const sample = { state: "complete", ...summary.performance };
            if (running || awaitingObserved || awaitingCurrent) {
              return { state: running || pendingRun ? "running" : "unavailable", lastCompleted: sample };
            }
            return { ...sample, contextUsagePercent: contextFor(sessionId) };
          } catch (error) {
            ctx.log.warn("Could not read session performance", error);
            throw Error("Could not read session performance");
          }
        },
      },
      artwork: { run: readArtwork },
      session_history: {
        async run(_input, { view }) {
          const sessionId = view?.sessionId;
          if (typeof sessionId !== "string" || !sessionId) return { state: "unbound" };
          const { query } = await import("./scripts/token-rate.mjs");
          const { session } = query(sessionId, { includeUnrated: true });
          return session ? {
            state: "complete", requests: session.requests, tokens: session.totalOutput + session.totalReasoning,
            avg: session.avg, max: session.max,
          } : { state: "empty" };
        },
      },
    },
  });
  ctx.views.register("dashboard", {
    entry: "./dashboard/index.html",
    tools: {
      sessions: {
        async run(_input, { view }) {
          const { querySessions, queryTurn, queryObservedTerminal } = await import("./scripts/token-rate.mjs");
          const focusedSessionId = view.sessionId;
          const data = querySessions({ focusedSessionId });
          const detailSessionId = focusedSessionId ?? data.sessions[0]?.sessionId;
          const detailSummary = detailSessionId ? readSummary(queryTurn, queryObservedTerminal, detailSessionId) : null;
          const withLiveRate = (session) => {
            const saved = session.sessionId === detailSessionId ? detailSummary : summaries.get(session.sessionId);
            const estimate = saved?.current === false ? null : estimates.get(session.sessionId)?.rate;
            const requestRate = estimate ?? completed.get(session.sessionId)?.rate;
            const turn = saved ? saved.turn : session.turn;
            return { ...session, turn, turnCurrent: saved?.current,
              requestRate, requestRateEstimated: estimate != null };
          };
          const focused = data.focusedSession ?? (focusedSessionId && detailSummary?.turn && {
            sessionId: focusedSessionId, label: focusedSessionId.slice(0, 13), status: "idle",
          });
          const focusedSession = focused ? withLiveRate(focused) : null;
          const contextUsagePercent = focusedSession ? contextFor(focusedSessionId) : undefined;
          if (contextUsagePercent !== undefined) focusedSession.contextUsagePercent = contextUsagePercent;
          return {
            ...data,
            sessions: data.sessions.map(withLiveRate),
            focusedSessionId,
            focusedSession,
          };
        },
      },
      metrics: { run: () => snapshot({}) },
      artwork: { run: readArtwork },
    },
  });
  function openDashboard({ scope }) {
    const target = scope.kind === "session" ? { sessionId: scope.sessionId }
      : scope.kind === "workspace" ? { workspace: scope.workspace }
        : "app";
    return ctx.views.open("dashboard", target);
  }
  ctx.commands.register("open-dashboard", openDashboard);
  ctx.commands.register("open-workbench", input =>
    input.scope.kind === "session"
      ? ctx.views.open("session-performance", { sessionId: input.scope.sessionId }) : openDashboard(input));
  ctx.workbench.onDidChange(({ sessions }) => {
    contextReadings.clear();
    return restoreVisible(sessions);
  });
  ctx.models.onDidGenerate(({ sessionId, requestId, phase, outputTokensPerSecond: rate }) => {
    const hasRate = Number.isFinite(rate) && rate > 0;
    const previous = estimates.get(sessionId);
    const last = completed.get(sessionId);
    if (phase !== "streaming" && previous && previous.requestId !== requestId) return;
    if (phase === "streaming") {
      if (requestId != null && requestId === last?.requestId) return;
      finalRefreshes.delete(sessionId);
      if (!hasRate && !requestId) return;
      const newRequest = !previous || previous.requestId !== requestId;
      if (newRequest) summaries.delete(sessionId);
      const stream = {
        requestId,
        rate: hasRate ? rate : newRequest ? undefined : previous.rate,
        observedAt: newRequest ? Date.now() : previous.observedAt,
      };
      if (newRequest && !observedStarts.has(sessionId)) {
        const record = readTurnState(sessionId);
        if (observedAfterRecord(record, stream)) {
          observedStarts.set(sessionId, { since: stream.observedAt });
        }
      }
      estimates.set(sessionId, stream);
      show(sessionId);
      return newRequest || (hasRate && previous.rate == null) ? refreshStats(sessionId) : undefined;
    }
    estimates.delete(sessionId);
    if (!previous) summaries.delete(sessionId);
    completed.set(sessionId, { requestId, rate: hasRate ? rate : last?.rate });
    show(sessionId);
    if (hasRate) {
      const destination = fileFor(sessionId);
      try {
        mkdirSync(directory, { recursive: true });
        writeFileSync(`${destination}.tmp`, JSON.stringify(rate), { mode: 0o600 });
        renameSync(`${destination}.tmp`, destination);
      } catch (error) {
        ctx.log.warn("Could not save completed token rate", error);
      }
    }
    const refresh = { stream: previous };
    finalRefreshes.set(sessionId, refresh);
    return reconcileFinalStats(sessionId, refresh);
  });
  await restoreVisible(await ctx.workbench.visibleSessions());
}
