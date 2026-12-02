import { mkdirSync, readFileSync, renameSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { snapshot } from "./scripts/lib/collect-core.mjs";
import { readSessionState } from "./scripts/lib/session.mjs";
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
  segments: (count, current) => `${current ? "本轮" : "最近一轮"} ${countText(count)} 段`,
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
  open: "打开 Agent 工作台",
};

const english = {
  live: "Live estimate",
  last: "Last segment",
  turns: (count) => englishCount(count, "turn"),
  segments: (count, current) => `${englishCount(count, "segment")} ${current ? "this" : "last"} turn`,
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
  open: "Open Agent Workbench",
};

const copyForLocale = (locale) => /^zh(?:[-_]|$)/i.test(locale) ? chinese : english;

function rateTooltip(text, summary, rateLabel, streaming, copy) {
  const lines = [rateLabel ? `${text} · ${rateLabel}` : text];
  if (summary) {
    const { sessionTurns, turn, current } = summary;
    const turns = copy.turns(sessionTurns);
    if (turn) {
      lines.push(
        `${turns} · ${copy.segments(turn.requests, current)}`,
        `${copy.first} ${seconds(turn.ttftMs, copy.seconds)} · ${copy.total} ${seconds(turn.totalMs, copy.seconds)}`,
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
  const sessionPerformance = new Map();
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
    const estimate = estimates.get(sessionId);
    const rate = estimate?.rate ?? completed.get(sessionId);
    const text = rate == null ? "— tok/s" : `${rateValue(rate)} tok/s`;
    const rateLabel = estimate ? copy.live : rate == null ? "" : copy.last;
    const tooltip = rateTooltip(text, summaries.get(sessionId), rateLabel, Boolean(estimate), copy);
    ctx.slots.update("tps", { text, tooltip }, sessionId ? { sessionId } : "app");
  }

  async function refreshStats(sessionId, current = false, refresh) {
    try {
      const { queryTurn } = await import("./scripts/token-rate.mjs");
      if (refresh && finalRefreshes.get(sessionId) !== refresh) return;
      current ||= estimates.has(sessionId);
      const summary = { ...queryTurn(sessionId, { current, composer: true }), current };
      summaries.set(sessionId, summary);
      show(sessionId);
      return summary;
    } catch (error) {
      ctx.log.warn("Could not refresh TPS details", error);
    }
  }

  const retryDelays = [200, 600, 1500];
  async function reconcileFinalStats(sessionId, refresh, attempt = 0) {
    const summary = await refreshStats(sessionId, true, refresh);
    if (finalRefreshes.get(sessionId) !== refresh) return;
    if (summary?.turn || attempt === retryDelays.length) {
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
      completed.set(sessionId, rate);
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
            const { queryTurn } = await import("./scripts/token-rate.mjs");
            const prompt = readSessionState(sessionId, { strict: true });
            const sameSession = prompt?.sessionId === sessionId;
            const hasPrompt = sameSession && prompt.source === "prompt-submit";
            const prior = sameSession ? prompt.priorStop : null;
            const priorStop = Number.isFinite(prior?.promptTs) && Number.isFinite(prior.ts) &&
              Number.isFinite(prompt.promptTs) && prior.promptTs < prior.ts && prior.ts <= prompt.promptTs
              ? { ...prior, sessionId, source: "stop" }
              : null;
            const readings = sessionPerformance.get(sessionId) ?? {};
            const workspace = sameSession ? prompt.cwd ?? null : null;
            function read(stop) {
              const observed = readings.current?.promptTs === stop?.promptTs ? readings.current : readings.previous;
              const requestIds = stop && observed?.promptTs === stop.promptTs && observed.workspace === workspace
                ? observed.requestIds : undefined;
              const summary = queryTurn(sessionId, { workbench: { prompt: stop, requestIds, through: stop?.ts } });
              if (summary.performance) {
                const endedAt = stop?.ts ?? summary.turn.lastAt;
                const previous = readings.confirmed;
                if (Number.isFinite(endedAt) && (previous?.workspace !== workspace || endedAt >= previous.endedAt)) {
                  readings.confirmed = { endedAt, workspace, sample: { state: "complete", ...summary.performance } };
                  sessionPerformance.set(sessionId, readings);
                }
              }
              return summary;
            }
            const running = hasPrompt || estimates.has(sessionId);
            const stop = sameSession && prompt.source === "stop" ? prompt : null;
            let state = running ? "running" : "unavailable";
            if (!running) {
              const summary = read(stop ?? priorStop);
              if (summary.performance) {
                return { state: "complete", ...summary.performance, contextUsagePercent: contextFor(sessionId) };
              }
              if (!summary.turn && !priorStop) state = "empty";
            }
            if (priorStop && (running || stop)) read(priorStop);
            const confirmed = readings.confirmed;
            return sameSession && confirmed?.workspace === workspace && confirmed.endedAt <= prompt.promptTs
              ? { state, lastCompleted: confirmed.sample } : { state };
          } catch (error) {
            ctx.log.warn("Could not read session performance", error);
            throw Error("Could not read session performance");
          }
        },
      },
      artwork: { run: readArtwork },
      open_dashboard: {
        async run(_input, { view }) {
          const sessionId = view?.sessionId;
          if (sessionId) await ctx.views.open("dashboard", { sessionId });
          return { opened: Boolean(sessionId) };
        },
      },
    },
  });
  ctx.views.register("dashboard", {
    entry: "./dashboard/index.html",
    tools: {
      sessions: {
        async run(_input, { view }) {
          const { querySessions } = await import("./scripts/token-rate.mjs");
          const focusedSessionId = view.sessionId;
          const data = querySessions({ focusedSessionId });
          const withLiveRate = (session) => {
            const estimate = estimates.get(session.sessionId)?.rate;
            const requestRate = estimate ?? completed.get(session.sessionId);
            const saved = summaries.get(session.sessionId);
            const turn = saved ? saved.turn : session.turn;
            return { ...session, turn, composerTurn: Boolean(saved), requestRate, requestRateEstimated: estimate != null };
          };
          const focusedSession = data.focusedSession && withLiveRate(data.focusedSession);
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
  ctx.commands.register("open-performance", ({ scope }) => {
    if (scope.kind === "session") return ctx.views.open("session-performance", { sessionId: scope.sessionId });
  });
  ctx.commands.register("open-dashboard", ({ scope }) => {
    const target = scope.kind === "session" ? { sessionId: scope.sessionId }
      : scope.kind === "workspace" ? { workspace: scope.workspace }
        : "app";
    return ctx.views.open("dashboard", target);
  });
  ctx.workbench.onDidChange(({ sessions }) => {
    contextReadings.clear();
    return restoreVisible(sessions);
  });
  ctx.models.onDidGenerate(({ sessionId, requestId, phase, outputTokensPerSecond: rate }) => {
    const hasRate = Number.isFinite(rate) && rate > 0;
    const previous = estimates.get(sessionId);
    const readings = sessionPerformance.get(sessionId) ?? {};
    if ((phase === "streaming" || phase === "final") && typeof requestId === "string" && requestId &&
        !readings.current?.requestIds.has(requestId) && !readings.previous?.requestIds.has(requestId)) {
      const prompt = readSessionState(sessionId);
      if (prompt?.sessionId === sessionId && Number.isFinite(prompt.promptTs) &&
          ["prompt-submit", "stop"].includes(prompt.source)) {
        const workspace = prompt.cwd ?? null;
        if (readings.current?.promptTs !== prompt.promptTs || readings.current.workspace !== workspace) {
          readings.previous = readings.current;
          readings.current = { promptTs: prompt.promptTs, workspace, requestIds: new Set() };
        }
        readings.current.requestIds.add(requestId);
        sessionPerformance.set(sessionId, readings);
      }
    }
    if (phase !== "streaming" && previous && previous.requestId !== requestId) return;
    if (phase === "streaming") {
      finalRefreshes.delete(sessionId);
      if (!hasRate) return;
      const newRequest = !previous || previous.requestId !== requestId;
      if (newRequest) summaries.delete(sessionId);
      estimates.set(sessionId, { requestId, rate });
      show(sessionId);
      return newRequest ? refreshStats(sessionId, true) : undefined;
    }
    estimates.delete(sessionId);
    if (!previous) summaries.delete(sessionId);
    if (hasRate) completed.set(sessionId, rate);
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
    const refresh = {};
    finalRefreshes.set(sessionId, refresh);
    return reconcileFinalStats(sessionId, refresh);
  });
  await restoreVisible(await ctx.workbench.visibleSessions());
}
