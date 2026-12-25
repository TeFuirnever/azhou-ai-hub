import assert from "node:assert/strict";
import { execFile } from "node:child_process";
import { once } from "node:events";
import { mkdtemp, readFile, rm } from "node:fs/promises";
import { createServer } from "node:http";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { readMcpPanel } from "./mcp-panel-fixture.mjs";

const codex = new URL("../plugins/azhou-agent-inspector/", import.meta.url);
const zcode = new URL("../plugins/zcode/dashboard/", import.meta.url);
const [panelArt, wallpaper, dashboard, artwork, zcodeWallpaper, manifest, overlay, zcodePerformance] = await Promise.all([
  readFile(new URL("azhou.webp", codex), "base64"),
  readFile(new URL("wallpaper.webp", codex), "base64"),
  readFile(new URL("index.html", zcode), "utf8"),
  readFile(new URL("azhou.webp", zcode)),
  readFile(new URL("wallpaper.webp", zcode)),
  readFile(new URL(".codex-plugin/plugin.json", codex), "utf8"),
  readFile(new URL("overlay/overlay.html", zcode), "utf8"),
  readFile(new URL("performance.html", zcode), "utf8"),
]);
const codexVersion = JSON.parse(manifest).version;
const codexPanel = readMcpPanel(codex, "ui://azhou/session.html");
assert.equal(artwork.toString("base64"), panelArt, "The two dashboards use the same portrait");
assert.equal(zcodeWallpaper.toString("base64"), wallpaper, "The two dashboards use the same wallpaper");

const harness = `
<output id="smoke-result" data-result="pending"></output>
<script>
  async function until(predicate, description, attempts = 100) {
    for (let attempt = 0; attempt < attempts; attempt++) {
      if (predicate()) return;
      await new Promise(resolve => setTimeout(resolve, 25));
    }
    throw new Error(description);
  }
  async function checkUi(check) {
    const output = document.querySelector("#smoke-result");
    try {
      await check();
      output.dataset.result = "pass";
    } catch (error) {
      output.dataset.result = "fail";
      output.textContent = error.message;
    }
  }
</script>`;

const codexPage = `<!doctype html><body>${harness}<script>
  const frame = document.createElement("iframe");
  const send = (message) => frame.contentWindow.postMessage({ jsonrpc: "2.0", ...message }, "*");
  const push = (data) => send({ method: "ui/notifications/tool-result", params: { structuredContent: data } });
  const usage = (effectiveTps) => ({
    state: "complete", effectiveTps, durationMs: 2000, outputTokens: 364,
    ttftMs: 200, cacheHitPercent: 75, contextUsagePercent: 40.5, responses: 2,
  });
  let refreshMode = "interrupted";
  let previousRefresh;
  let nextRefresh;
  let appVersion;
  window.addEventListener("message", event => {
    if (event.source !== frame.contentWindow || event.data?.jsonrpc !== "2.0") return;
    const { method, id, params } = event.data;
    if (method === "ui/initialize") {
      appVersion = params?.appInfo?.version;
      send({ id, result: { protocolVersion: "2026-01-26", hostCapabilities: {}, hostContext: { locale: "en-GB" } } });
    } else if (method === "ui/notifications/initialized") {
      push(usage(42.5));
    } else if (method === "tools/call" && params.name === "session_performance") {
      if (refreshMode === "failed") {
        send({ id, error: { code: -32603, message: "Fixture failure" } });
      } else if (refreshMode === "switch") {
        previousRefresh = id;
        send({ method: "ui/notifications/tool-input", params: { arguments: {} } });
      } else if (refreshMode === "hold") {
        nextRefresh = id;
      } else {
        send({ id, result: { structuredContent: { state: "interrupted", lastCompleted: usage(182) } } });
      }
    }
  });
  frame.src = "/codex-panel";
  frame.style.cssText = "width: 280px; height: 420px; border: 0";
  document.body.append(frame);
  const panel = (selector) => frame.contentDocument?.querySelector(selector);
  const text = (selector) => panel(selector)?.textContent;
  checkUi(async () => {
    await until(() => text(".rate") === "42.5 tok/s", "Codex did not render the initial tool result");
    if (appVersion !== ${JSON.stringify(codexVersion)}) throw Error("Codex handshake reported " + appVersion);
    await until(() => frame.contentDocument.documentElement.lang === "en-US", "Codex ignored host locale");
    if (text("#duration-label") !== "Turn duration (Codex record)" || text("#refresh") !== "Refresh" ||
        text("#performance") !== "Performance details" || !panel("#performance").title.includes("Time to first token 0.2 s") ||
        panel("#refresh").getAttribute("aria-label") !== "Refresh session data") throw Error("Codex English labels are mixed");
    send({ method: "ui/notifications/host-context-changed", params: { theme: "dark" } });
    await new Promise(resolve => setTimeout(resolve, 25));
    if (frame.contentDocument.documentElement.lang !== "en-US") throw Error("Unrelated host context reset locale");
    send({ method: "ui/notifications/host-context-changed", params: { locale: "zh-Hant-TW" } });
    await until(() => frame.contentDocument.documentElement.lang === "zh-CN", "Codex ignored live locale change");
    if (text(".rate") !== "42.5 tok/s" || text("#duration-label") !== "整轮耗时（Codex 记录）") throw Error("Codex lost metrics on locale change");
    const legacy = document.createElement("iframe");
    legacy.src = "/codex-panel";
    document.body.append(legacy);
    const legacyRefresh = () => legacy.contentDocument?.getElementById("refresh");
    await until(() => legacyRefresh()?.hidden, "A panel awaiting a host should hide Refresh");
    const legacyWindow = legacy.contentWindow;
    Object.defineProperty(legacyWindow.navigator, "language", { configurable: true, value: "en-GB" });
    legacyWindow.dispatchEvent(new legacyWindow.Event("languagechange"));
    if (legacy.contentDocument.documentElement.lang !== "en-US" ||
        legacy.contentDocument.querySelector("#state").textContent !== "Open Workbench in Codex to see session data.") {
      throw Error("Codex ignored browser locale fallback");
    }
    Object.defineProperty(legacyWindow.navigator, "language", { configurable: true, value: "zh-Hant-TW" });
    legacyWindow.dispatchEvent(new legacyWindow.Event("languagechange"));
    if (legacy.contentDocument.documentElement.lang !== "zh-CN") throw Error("Codex ignored live browser locale fallback");
    legacyWindow.openai = { callTool: async () => ({ structuredContent: usage(18) }) };
    legacyWindow.dispatchEvent(new legacyWindow.CustomEvent("openai:set_globals", {
      detail: { globals: { toolOutput: usage(17), locale: "zh-CN" } },
    }));
    if (legacyRefresh().hidden) throw new Error("A late legacy host did not enable Refresh");
    if (legacy.contentDocument.documentElement.lang !== "zh-CN") throw Error("Legacy host locale ignored");
    legacyWindow.dispatchEvent(new legacyWindow.CustomEvent("openai:set_globals", {detail: { globals: {locale: "en-US"} }}));
    if (legacy.contentDocument.documentElement.lang !== "en-US" || legacyRefresh().textContent !== "Refresh" ||
        legacy.contentDocument.querySelector(".rate").textContent !== "17 tok/s") throw Error("Legacy locale change lost data");
    legacyWindow.dispatchEvent(new legacyWindow.Event("languagechange"));
    if (legacy.contentDocument.documentElement.lang !== "en-US") throw Error("Browser locale overrode explicit legacy host locale");
    const currentWindow = frame.contentWindow;
    Object.defineProperty(currentWindow.navigator, "language", { configurable: true, value: "en-US" });
    currentWindow.dispatchEvent(new currentWindow.Event("languagechange"));
    if (frame.contentDocument.documentElement.lang !== "zh-CN") throw Error("Browser locale overrode explicit MCP host locale");
    legacyRefresh().click();
    await until(() => legacy.contentDocument.querySelector(".rate")?.textContent === "18 tok/s",
      "The late legacy host did not refresh the snapshot");
    let finishLegacyRefresh;
    legacyWindow.openai.callTool = () => new Promise(resolve => { finishLegacyRefresh = resolve; });
    legacyRefresh().click();
    legacyWindow.dispatchEvent(new legacyWindow.CustomEvent("openai:set_globals", {
      detail: { globals: { toolInput: {} } },
    }));
    finishLegacyRefresh({ structuredContent: usage(999) });
    await new Promise(resolve => setTimeout(resolve, 25));
    if (!legacy.contentDocument.querySelector("#snapshot").hidden || !legacyRefresh().disabled) {
      throw new Error("The legacy Codex bridge displayed the old session while the next tool result was pending");
    }
    legacyWindow.dispatchEvent(new legacyWindow.CustomEvent("openai:set_globals", {
      detail: { globals: { toolOutput: usage(19) } },
    }));
    if (legacyRefresh().disabled || legacy.contentDocument.querySelector(".rate").textContent !== "19 tok/s") {
      throw new Error("The legacy Codex bridge did not show the new session");
    }
    legacy.remove();
    await until(() => text("[data-metric=cacheHitPercent]") === "75%", "Codex did not render cache hit rate");
    if (!panel(".summary [data-metric=cacheHitPercent]")?.getClientRects().length) throw Error("Codex kept cache hit rate behind a disclosure");
    const performance = panel("#performance");
    for (const expected of ["首个 token 等待 0.2 秒", "Context 占用 40.5%", "模型响应数 2"]) {
      if (!performance.title.includes(expected)) throw new Error("Codex performance hover omitted " + expected);
    }
    if (performance.title.includes("Memory") || performance.title.includes("42.5 tok/s") || performance.title.includes("75%")) {
      throw new Error("Codex repeated or invented metrics in its performance details");
    }
    performance.click();
    if (!performance.parentElement.open) throw new Error("Codex did not expose performance details on click");
    performance.click();
    if (performance.parentElement.open) throw new Error("Codex performance details did not close");
    performance.click();
    await until(() => panel("header img")?.naturalWidth === panel("header img")?.naturalHeight &&
      panel("header img").naturalWidth > 0, "Codex did not load the square portrait");
    const backdrop = frame.contentWindow.getComputedStyle(panel("body")).backgroundImage;
    const wallpaperUrl = backdrop.match(/data:image\\/webp;base64,[A-Za-z0-9+/=]+/)?.[0];
    if (!wallpaperUrl) throw new Error("Codex did not apply the bundled wallpaper");
    const wallpaperImage = new frame.contentWindow.Image();
    wallpaperImage.src = wallpaperUrl;
    await wallpaperImage.decode();
    const duration = panel("[data-metric=durationMs]").getBoundingClientRect();
    const rate = panel(".rate").getBoundingClientRect();
    const sameColumn = Math.abs(duration.left - rate.left) < 1;
    if (sameColumn ? rate.top < duration.bottom : Math.abs(duration.bottom - rate.bottom) > 1) {
      throw new Error("Codex key metrics overlapped or lost their alignment");
    }
    panel("#refresh").focus();
    panel("#refresh").click();
    if (text("#feedback") !== "正在刷新…" || panel("#refresh").getAttribute("aria-disabled") !== "true") {
      throw new Error("Codex did not show that refresh was pending");
    }
    await until(() => text(".rate") === "182 tok/s" && text("#feedback") === "已刷新。", "Codex refresh did not render the replacement sample");
    await until(() => !panel("#round").hidden && text("#round").includes("上一已完成轮"),
      "Codex lost the previous-turn label after interruption");

    if (frame.contentWindow.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      await until(() => text("#feedback") === "", "Codex feedback did not clear with reduced motion", 200);
    } else {
      await until(() => panel("#feedback").hasAttribute("data-retiring"), "Codex feedback did not enter retiring fade state", 200);
      if (text("#feedback") !== "已刷新。") throw new Error("Codex feedback cleared its text before fading out");
      panel("#refresh").click();
      if (panel("#feedback").hasAttribute("data-retiring")) throw new Error("A new refresh did not interrupt feedback retirement");
      await until(() => text("#feedback") === "已刷新。", "Interrupted feedback retirement did not show the new confirmation");
    }

    if (frame.contentDocument.activeElement !== panel("#refresh")) throw new Error("Codex refresh stole focus");

    refreshMode = "failed";
    panel("#refresh").click();
    await until(() => text("#feedback").includes("刷新失败") && !panel("#refresh").hasAttribute("aria-disabled"),
      "Codex did not recover from a failed refresh");
    if (text(".rate") !== "182 tok/s") throw new Error("A failed refresh cleared the last valid snapshot");

    refreshMode = "switch";
    panel("#refresh").click();
    await until(() => previousRefresh, "Codex did not start the refresh before a session change");
    send({ id: previousRefresh, result: { structuredContent: usage(999) } });
    await new Promise(resolve => setTimeout(resolve, 25));
    if (!panel("#snapshot").hidden || !panel("#refresh").disabled) {
      throw new Error("Codex kept the old session visible while the next tool result was pending");
    }
    push({ state: "empty" });
    await until(() => !panel("#refresh").disabled && text("#state").includes("尚无可用"),
      "The latest host result did not re-enable refresh for the new session");

    refreshMode = "hold";
    panel("#refresh").click();
    await until(() => nextRefresh, "Codex did not start the second refresh before a session change");
    previousRefresh = nextRefresh;
    nextRefresh = undefined;
    push({ state: "empty" });
    await until(() => !panel("#refresh").hasAttribute("aria-disabled"), "Codex refresh did not finish after a new host result");
    refreshMode = "hold";
    panel("#refresh").click();
    await until(() => nextRefresh, "Codex did not allow a refresh of the new session");
    send({ id: previousRefresh, result: { structuredContent: usage(999) } });
    await new Promise(resolve => setTimeout(resolve, 25));
    if (!panel("#snapshot").hidden || panel("#refresh").getAttribute("aria-disabled") !== "true") {
      throw new Error("An old response changed the visible session or ended its new refresh");
    }
    send({ id: nextRefresh, result: { structuredContent: usage(287) } });
    await until(() => text(".rate") === "287 tok/s" && !panel("#refresh").hasAttribute("aria-disabled"),
      "The latest refresh did not complete");

    const cancelTool = () => send({
      method: "ui/notifications/tool-cancelled", params: { reason: "Fixture cancelled" },
    });
    cancelTool();
    await new Promise(resolve => setTimeout(resolve, 25));
    if (text(".rate") !== "287 tok/s") throw Error("An unmatched cancellation discarded the current snapshot");
    send({ method: "ui/notifications/tool-input", params: { arguments: {} } });
    await until(() => panel("#refresh").disabled && panel("#snapshot").hidden,
      "Codex did not enter the waiting state");
    cancelTool();
    await until(() => !panel("#refresh").disabled && panel("#state").dataset.state === "interrupted",
      "A cancelled Codex tool call left Refresh disabled");
    if (!panel("#snapshot").hidden) throw Error("Cancellation restored a different session snapshot");
    refreshMode = "interrupted";
    panel("#refresh").click();
    await until(() => text(".rate") === "182 tok/s", "Codex could not refresh after cancellation");

    push({ state: "running", lastCompleted: { ...usage(12345.6), durationMs: 9725112,
      outputTokens: 123456789012, ttftMs: null, cacheHitPercent: 0 } });
    await until(() => text(".rate") === "12,345.6 tok/s" && !panel("#snapshot").hidden,
      "Codex did not update when host data returned");
    if (panel("[data-metric=ttftMs]").parentElement.getClientRects().length ||
        !panel("[data-metric=cacheHitPercent]").parentElement.getClientRects().length || text("[data-metric=cacheHitPercent]") !== "0%" ||
        panel("#round").hidden || !text("#state").includes("进行中")) {
      throw new Error("Codex lost the running state, missing value, or measured zero");
    }
    const root = frame.contentDocument.documentElement;
    for (const width of [240, 280, 320, 684]) {
      frame.style.width = width + "px";
      for (const fontSize of ["100%", "200%"]) {
        root.style.fontSize = fontSize;
        if (root.scrollWidth > root.clientWidth) throw new Error("Codex sidebar overflow at " + width + "px / " + fontSize);
        const refresh = panel("#refresh").getBoundingClientRect();
        if (refresh.right > width || refresh.width === 0) throw new Error("Codex refresh button moved off-screen");
      }
    }
  });
</script>`;

const zcodeHost = `<script>
  let focusedSessionId = "B";
  let slowSessionRead;
  let failMetrics = true;
  window.smoke = { reads: 0, metrics: 0, hold: false, failSessions: false,
    release() { slowSessionRead?.(); },
    failMetrics() { failMetrics = true; },
    recoverMetrics() { failMetrics = false; },
  };
  window.addEventListener("message", (event) => {
    if (event.data?.type === "smoke-focus") focusedSessionId = event.data.sessionId;
  });
  const lane = (sessionId, rate, requestRate) => ({
    sessionId, label: "Smoke " + sessionId, model: "Fixture",
    cwd: "/fixtures/engineering/shared/long-checkout-path/.treehouse/" + sessionId + "/same-project-name",
    requestRate, turnCurrent: sessionId !== "A",
    status: "active", latest: { tokPerSec: rate, outputTokens: 200, genMs: 1000, completedAt: Date.now() },
    turn: { tokPerSec: rate, totalMs: rate * 10, completedAt: sessionId === "D" ? null : Date.now(),
      totalMsEstimated: sessionId === "A" || sessionId === "D", genMs: sessionId === "A" ? 600 : 0,
      ttftMs: sessionId === "A" ? 100 : null, totalOutput: 200,
      totalReasoning: 0, requests: 1, rated: true, peak: rate },
    session: { avg: rate, max: rate, totalOutput: 200, totalReasoning: 0, requests: 1 },
    history: [rate - 2, rate],
  });
  window.zcode = {
    locale: "en-US",
    ready: async () => {},
    async callTool(name) {
      if (name === "artwork") return { structuredContent: {
        portrait: "data:image/webp;base64,${panelArt}",
        wallpaper: "data:image/webp;base64,${wallpaper}",
      } };
      if (name === "metrics") {
        window.smoke.metrics += 1;
        if (failMetrics) throw new Error("metrics unavailable");
        return { structuredContent: { system: {
          cpuPercent: null, memUsedMB: 4096, memTotalMB: 8192, memPercent: 50,
          hostUptimeHours: 1, platform: "fixture", cpuCores: 4,
        } } };
      }
      window.smoke.reads += 1;
      if (window.smoke.failSessions) throw new Error("sessions unavailable");
      const recent = lane("A", 100, 125);
      recent.turn = { ...recent.turn, requests: 2, rated: 1 };
      const measured = lane("B", 200);
      measured.turn = { ...measured.turn, requests: 2, rated: 1 };
      const segmentOnly = lane("C", 175);
      segmentOnly.turnCurrent = false;
      segmentOnly.turn.tokPerSec = null;
      const canceled = { ...lane("D", 150), turnCurrent: false };
      const streaming = { ...lane("E", 50, 125), requestRateEstimated: true };
      const sparse = lane("F", 125);
      sparse.turn.requestDerived = true;
      sparse.turn.totalMsEstimated = true;
      const activeRequests = lane("G", 166.7);
      activeRequests.turn = { ...activeRequests.turn, requestDerived: true, totalMsEstimated: true, completedAt: null, requests: 2 };
      const focusedSession = focusedSessionId === "B" ? { ...measured, contextUsagePercent: 27.4 }
        : focusedSessionId === "A" ? recent : focusedSessionId === "C" ? segmentOnly
          : focusedSessionId === "D" ? canceled : focusedSessionId === "E" ? streaming
            : focusedSessionId === "F" ? sparse : focusedSessionId === "G" ? activeRequests : null;
      const result = { structuredContent: { sessions: [recent], total: 2, focusedSessionId, focusedSession } };
      if (window.smoke.hold) {
        window.smoke.hold = false;
        await new Promise(resolve => { slowSessionRead = resolve; });
      }
      return result;
    },
  };
</script>`;
const zcodePage = `<!doctype html><body>${harness}<iframe title="ZCode dashboard" src="/zcode-panel"></iframe><script>
  const frame = document.querySelector("iframe");
  const doc = () => frame.contentDocument;
  const value = (id) => doc()?.getElementById(id)?.textContent;
  checkUi(async () => {
    await until(() => doc()?.querySelector(".brand h1"), "ZCode heading rendered");
    const headingLeftBeforeLoad = doc().querySelector(".brand h1").getBoundingClientRect().left;
    await until(() => value("dName") === "Smoke B" && Number(value("dRate")) === 200, "ZCode did not follow the focused session");
    if (value("dCap") !== "Generation segment average") throw new Error("ZCode mislabeled the rated segment average");
    await until(() => value("resourceStatus") === "System resources unavailable", "ZCode did not report first resource read failure");
    if (!doc().getElementById("resourceReadings").hidden) throw new Error("ZCode displayed placeholders after the first resource read failed");
    frame.contentWindow.smoke.recoverMetrics();
    doc().dispatchEvent(new frame.contentWindow.Event("visibilitychange"));
    if (value("dDuration") !== "2.0 s") throw new Error("ZCode did not show the focused turn duration");
    if (doc().querySelector(".session-list, #lanes, #follow")) {
      throw new Error("ZCode rendered a second session navigation list");
    }
    if (value("dSub").includes("Generation segment average")) {
      throw new Error("ZCode repeated the turn rate already shown in the headline");
    }
    const details = doc().getElementById("performanceDetails");
    const summary = details.querySelector("summary");
    if (details.hidden || details.open || summary.textContent !== "Performance details") {
      throw new Error("ZCode did not start with a closed performance disclosure");
    }
    summary.focus();
    summary.click();
    const detailLabels = [...doc().querySelectorAll("#dSub dt")].map(term => term.textContent);
    if (!details.open || detailLabels.includes("TTFT") || detailLabels.includes("Generation") || !value("dSub").includes("reasoning0 tok")) {
      throw new Error("ZCode did not expose measured values including zero while omitting missing values");
    }
    const contextReading = () => [...doc().querySelectorAll("#dSub dt")]
      .find(term => term.textContent === "Context usage")?.nextElementSibling?.textContent;
    if (contextReading() !== "27.4%" || detailLabels.includes("Memory")) {
      throw new Error("ZCode did not render measured Context or showed an unknown Memory count");
    }
    const detailList = doc().querySelector("#dSub dl");
    const selection = doc().getSelection();
    selection.selectAllChildren(detailList);
    const selectedText = selection.toString();
    const initialReads = frame.contentWindow.smoke.reads;
    const stableIds = ["dName", "dModel", "dRate", "dDuration", "cCum", "sGen"];
    const nodes = stableIds.map(id => doc().getElementById(id).firstChild);
    await until(() => frame.contentWindow.smoke.reads >= initialReads + 2, "ZCode did not refresh the same session");
    if (stableIds.some((id, index) => doc().getElementById(id).firstChild !== nodes[index])) {
      throw new Error("An unchanged dashboard value was rewritten on poll");
    }
    if (!selectedText || selection.toString() !== selectedText || doc().activeElement !== summary || !details.open) {
      throw new Error("A ZCode refresh disturbed the current disclosure, focus, or selected text");
    }
    selection.removeAllRanges();
    summary.click();
    if (details.open) throw new Error("ZCode performance details did not close");
    frame.contentWindow.smoke.failSessions = true;
    await until(() => value("liveTxt") === "Disconnected · Showing last data", "Dashboard did not identify the stale snapshot");
    if (Number(value("dRate")) !== 200) throw new Error("Dashboard discarded the last reading on disconnect");
    frame.contentWindow.smoke.failSessions = false;
    await until(() => doc().getElementById("live").dataset.state === "live", "Dashboard did not resume after reconnecting");
    const portrait = doc().querySelector(".brand img");
    await until(() => portrait.naturalWidth > 0 && !portrait.classList.contains("is-loading"), "ZCode portrait did not load");
    if (!portrait.naturalWidth || portrait.naturalWidth !== portrait.naturalHeight) {
      throw new Error("ZCode did not load the square portrait");
    }
    if (Math.abs(doc().querySelector(".brand h1").getBoundingClientRect().left - headingLeftBeforeLoad) > 0.5) {
      throw new Error("Loading the ZCode portrait shifted the heading horizontally");
    }
    const standalone = document.createElement("iframe");
    standalone.src = "/zcode-http-panel";
    standalone.style.cssText = "position: absolute; left: -9999px";
    document.body.append(standalone);
    const artPaths = ["/azhou.webp", "/wallpaper.webp"];
    await until(() => artPaths.every(path => standalone.contentWindow.performance
      .getEntriesByName(new URL(path, location.href).href).length > 0) &&
      standalone.contentDocument.querySelector("#brandPortrait")?.naturalWidth > 0,
      "Standalone history did not request its portrait and wallpaper from the expected paths");
    standalone.remove();
    const wallpaper = new frame.contentWindow.Image();
    wallpaper.src = "data:image/webp;base64,${wallpaper}";
    await until(() => wallpaper.naturalWidth > 0, "ZCode wallpaper did not load");
    const root = doc().documentElement;
    const startTheme = root.dataset.theme;
    const scrollbarWidth = 16;
    const scrollbar = doc().createElement("style");
    scrollbar.textContent = "html { scrollbar-gutter: stable; } html::-webkit-scrollbar { width: " + scrollbarWidth + "px; }";
    doc().head.append(scrollbar);
    for (const theme of ["light", "dark"]) {
      if (root.dataset.theme !== theme) doc().getElementById("themeBtn").click();
      const backdrop = frame.contentWindow.getComputedStyle(doc().body, "::before").backgroundImage;
      if (root.dataset.theme !== theme || !backdrop.includes("data:image/webp;base64,")) {
        throw new Error("ZCode did not apply its wallpaper in " + theme);
      }
      for (const width of [240, 360, 684, 920, 1200]) {
        frame.style.width = width + "px";
        for (const fontSize of ["100%", "200%"]) {
          root.style.fontSize = fontSize;
          if (frame.contentWindow.innerWidth - root.clientWidth < scrollbarWidth) {
            throw new Error("ZCode dashboard did not reserve scrollbar width at " + width + "px / " + fontSize + " / " + theme);
          }
          if (root.scrollWidth > root.clientWidth + 1) {
            throw new Error("ZCode dashboard overflow at " + width + "px / " + fontSize + " / " + theme);
          }
          const header = doc().querySelector(".top").getBoundingClientRect();
          const themeButton = doc().getElementById("themeBtn").getBoundingClientRect();
          if (themeButton.left < header.left - 1 || themeButton.right > header.right + 1) {
            throw new Error("ZCode theme button overflow at " + width + "px / " + fontSize + " / " + theme);
          }
          const directory = doc().getElementById("dDir");
          const pathRange = doc().createRange();
          pathRange.selectNodeContents(directory);
          if (!directory.textContent.endsWith("/B/same-project-name") ||
              directory.scrollWidth > directory.clientWidth + 1 ||
              (width === 240 && pathRange.getClientRects().length < 2)) {
            throw new Error("ZCode clipped the focused session path");
          }
          for (const id of ["dDurationLabel", "dCap"]) {
            const label = doc().getElementById(id);
            const column = label.parentElement.getBoundingClientRect();
            const labelRange = doc().createRange();
            labelRange.selectNodeContents(label);
            const fragments = [...labelRange.getClientRects()].filter(rect => rect.width > 0 && rect.height > 0);
            if (!fragments.length || fragments.some(rect => rect.left < column.left - 1 || rect.right > column.right + 1)) {
              throw new Error("ZCode metric label " + id + " escaped its column at " + width + "px / " + fontSize + " / " + theme);
            }
          }
          const duration = doc().querySelector("#dDuration").getBoundingClientRect();
          const rate = doc().querySelector(".hero .rate").getBoundingClientRect();
          const stacked = Math.abs(duration.left - rate.left) < 1;
          if (stacked ? rate.top < duration.bottom : Math.abs(duration.bottom - rate.bottom) > 1) {
            throw new Error("ZCode primary metrics overlapped or lost their alignment");
          }
          if (fontSize === "100%" && (width === 240 && !stacked || width === 1200 && stacked)) {
            throw new Error("ZCode primary metrics did not adapt to the available width");
          }
        }
      }
    }
    root.style.removeProperty("font-size");
    scrollbar.remove();
    if (root.dataset.theme !== startTheme) doc().getElementById("themeBtn").click();
    await until(() => value("cpu") === "—" && value("mem") === "4.0 / 8 GB", "ZCode did not render memory when CPU was unavailable");
    frame.contentWindow.postMessage({type: "smoke-focus", sessionId: "A"}, "*");
    await until(() => value("dName") === "Smoke A" && Number(value("dRate")) === 125, "Dashboard did not follow a ZCode session change");
    if (value("dDuration") !== "≈1.0 s") throw new Error("ZCode did not mark the history duration estimate");
    if (value("dDurationLabel") !== "Last completed turn duration") throw new Error("ZCode mislabeled the prior turn");
    if (!value("dDir").endsWith("/A/same-project-name")) throw new Error("ZCode retained the previous working directory");
    if (contextReading() !== undefined) throw new Error("Context leaked to another session");
    const turnRate = [...doc().querySelectorAll("#dSub dt")].find(term => term.textContent === "Generation segment average");
    if (turnRate?.nextElementSibling?.textContent !== "100.0 tok/s") {
      throw new Error("ZCode hid the turn rate while the headline showed the request rate");
    }
    frame.contentWindow.postMessage({type: "smoke-focus", sessionId: "C"}, "*");
    await until(() => value("dName") === "Smoke C" && Number(value("dRate")) === 175, "ZCode did not fall back to the latest request rate");
    if (value("dCap") !== "Latest segment rate") throw new Error("ZCode labeled the latest segment rate as a turn rate");
    frame.contentWindow.postMessage({type: "smoke-focus", sessionId: "D"}, "*");
    await until(() => value("dName") === "Smoke D" && value("dDuration") === "≈1.5 s", "ZCode did not show the canceled turn estimate");
    if (value("dDurationLabel") !== "Turn duration" || value("dCap") !== "Generation segment average") {
      throw new Error("ZCode labeled a canceled turn as completed");
    }
    frame.contentWindow.postMessage({type: "smoke-focus", sessionId: "E"}, "*");
    await until(() => value("dName") === "Smoke E" && Number(value("dRate")) === 125, "ZCode did not use the host streaming rate");
    if (value("dCap") !== "Live estimate") throw new Error("ZCode mislabeled the host streaming rate");
    frame.contentWindow.postMessage({type: "smoke-focus", sessionId: "F"}, "*");
    await until(() => value("dName") === "Smoke F" && Number(value("dRate")) === 125, "ZCode hid the recorded segment average");
    if (value("dCap") !== "Mean recorded segment rate" || !value("dDuration").startsWith("≈")) {
      throw new Error("ZCode mislabeled request-derived performance");
    }
    frame.contentWindow.postMessage({type: "smoke-focus", sessionId: "G"}, "*");
    await until(() => value("dName") === "Smoke G" && Number(value("dRate")) === 166.7, "ZCode hid the active request rate");
    if (value("dCap") !== "Mean recorded segment rate" || !value("dSub").includes("Recorded request segments")) {
      throw new Error("ZCode mislabeled active request segments");
    }
    frame.contentWindow.postMessage({type: "smoke-focus", sessionId: "no-usage"}, "*");
    await until(() => value("dName") === "No session data" && value("dRate") === "—" && value("dDuration") === "—" &&
      !value("dDir") && !value("dModel") && value("cCum") === "--", "An empty session displayed stats from a different session");
    if (!doc().querySelector(".hero").hidden || !doc().querySelector(".session-history").hidden ||
        !details.hidden || !doc().getElementById("dEmpty").hidden) {
      throw new Error("An empty session showed placeholders or an unrelated request status");
    }
    frame.contentWindow.postMessage({type: "smoke-focus", sessionId: null}, "*");
    await until(() => value("dName") === "Smoke A", "An unscoped dashboard did not show the latest session");

    const host = frame.contentWindow.smoke;
    const before = host.reads;
    host.hold = true;
    host.failMetrics();
    await until(() => host.reads > before, "ZCode did not start the held request");
    await new Promise(resolve => setTimeout(resolve, 1250));
    if (host.reads !== before + 1) throw new Error("ZCode overlapped reads of the same session data");
    frame.contentWindow.postMessage({type: "smoke-focus", sessionId: "B"}, "*");
    await until(() => value("resourceStatus").includes("last reading"),
      "ZCode did not label stale resource readings on failure");
    if (value("mem") !== "4.0 / 8 GB") throw new Error("A failed resource read cleared the last valid data");
    host.recoverMetrics();
    doc().dispatchEvent(new frame.contentWindow.Event("visibilitychange"));
    await until(() => !value("resourceStatus").includes("last reading"),
      "ZCode did not refresh resources as soon as it became visible");
    await until(() => value("liveTxt") === "Disconnected · Showing last data", "ZCode did not mark the retained data after a timeout", 320);
    await until(() => value("dName") === "Smoke B", "ZCode did not recover after a session read timed out");
    host.release();
    await new Promise(resolve => setTimeout(resolve, 50));
    if (value("dName") !== "Smoke B") throw new Error("ZCode applied a response after its deadline");
  });
</script>`;

const overlayHost = `<script>
  window.smoke = { reads: 0, fail: false };
  window.fetch = async (url, { signal }) => {
    if (url !== "/api/live") throw Error("Unexpected Overlay request: " + url);
    const rate = 150 + ++window.smoke.reads;
    if (rate === 151 && !location.search) await new Promise(resolve => { window.smoke.release = resolve; });
    if (window.smoke.hang) await new Promise((_, reject) => {
      signal.addEventListener("abort", () => reject(signal.reason), { once: true });
    });
    const data = location.search ? { status: "no-data" } : {
      status: "idle", turn: { tokPerSec: rate, totalOutput: 200, requests: 1 },
      history: [100, rate],
    };
    return { ok: !window.smoke.fail, json: async () => data };
  };
</script>`;
const overlayPage = `<!doctype html><body>${harness}<iframe title="Overlay" src="/overlay-panel"></iframe><script>
  const frame = document.querySelector("iframe");
  const byId = id => frame.contentDocument?.getElementById(id);
  checkUi(async () => {
    await until(() => frame.contentWindow?.smoke?.release, "Overlay did not start its first automatic reading");
    const host = frame.contentWindow.smoke;
    const state = byId("state"), pause = byId("btnPause"), refresh = byId("btnRefresh"), spark = byId("btnSpark");
    if (refresh.hasAttribute("aria-disabled")) throw new Error("Automatic polling disabled the refresh action");
    refresh.click();
    if (!state.textContent.includes("正在刷新") || !refresh.hasAttribute("aria-disabled")) {
      throw new Error("Manual refresh did not acknowledge the in-flight reading");
    }
    host.release();
    await until(() => byId("num")?.textContent === "151", "Overlay did not load its first reading");
    if (host.reads !== 1) throw new Error("Manual refresh duplicated the in-flight automatic request");
    pause.click();
    refresh.click();
    await until(() => byId("num").textContent === "152", "Overlay did not refresh while paused");
    if (state.textContent !== "已暂停" || pause.getAttribute("aria-pressed") !== "true") {
      throw new Error("One-shot refresh resumed automatic polling");
    }
    await new Promise(resolve => setTimeout(resolve, 1200));
    if (host.reads !== 2) throw new Error("Paused overlay kept polling");
    const infoTop = byId("info").getBoundingClientRect().top;
    spark.click();
    const points = byId("sparkline").getAttribute("points");
    spark.click();
    if (byId("spark").classList.contains("on") || byId("sparkline").getAttribute("points") !== points) {
      throw new Error("Closing the sparkline cleared its path before fading out");
    }
    spark.click();
    if (!points || byId("sparkline").getAttribute("points") !== points || spark.getAttribute("aria-pressed") !== "true") {
      throw new Error("Overlay did not restore the cached sparkline while paused");
    }
    if (byId("info").getBoundingClientRect().top !== infoTop) {
      throw new Error("Toggling the sparkline moved the stats text");
    }
    host.fail = true;
    refresh.click();
    await until(() => state.textContent.includes("刷新失败") && state.textContent.includes("上次数据"),
      "Overlay did not identify the stale snapshot after manual refresh failed");
    if (byId("num").textContent !== "152") throw new Error("Overlay replaced its last reading on failure");
    host.fail = false;
    host.hang = true;
    refresh.click();
    await until(() => state.textContent.includes("刷新失败") && !refresh.hasAttribute("aria-disabled"),
      "A stalled reading did not expire and re-enable refresh", 600);
    if (byId("num").textContent !== "152") throw new Error("A stalled request erased the last reading");
    host.hang = false;
    const readsBeforeResume = host.reads;
    Object.defineProperty(frame.contentDocument, "hidden", { value: true });
    pause.click();
    await until(() => host.reads > readsBeforeResume && state.textContent === "空闲", "Overlay did not resume polling in the background");
    frame.src = "/overlay-panel?style=line";
    await until(() => byId("info")?.textContent === "暂无会话数据", "Overlay line mode did not render the empty state");
    if (byId("btnSpark").getClientRects().length) throw new Error("Line mode exposed a control with no effect");
    await until(() => !byId("btnRefresh").hasAttribute("aria-disabled"), "Overlay did not finish the empty response");
    frame.contentWindow.smoke.fail = true;
    byId("btnRefresh").click();
    await until(() => byId("state").textContent.includes("连接中断"), "Empty overlay did not report the connection failure");
    if (byId("state").textContent.includes("上次数据")) throw new Error("The overlay claimed a reading after an empty response");
  });
</script>`;

const performanceHost = `<script>
  let deviceLocale = "zh-CN";
  Object.defineProperty(navigator, "languages", { get: () => [deviceLocale] });
  Object.defineProperty(navigator, "language", { get: () => deviceLocale });
  let session = "A";
  let fixtureHostContext = { theme: "light" };
  let onSwitch;
  let finishOld;
  let delayNext = false;
  let failPerformance = false;
  let running = false;
  let historyReads = 0;
  let resourceReads = 0;
  let failResources = false;
  let cacheRate = 0;
  let cacheReadTokens = 0;
  let failHistory = false;
  let releaseHistory;
  let holdHistory = false;
  let reads = 0;
  window.zcode = {
    async ready() {},
    get hostContext() { return fixtureHostContext; },
    subscribe(onChange) { onSwitch = onChange; },
    async callTool(name) {
      if (name === "artwork") return { structuredContent: {
        portrait: "data:image/webp;base64,${panelArt}",
        wallpaper: "data:image/webp;base64,${wallpaper}",
      }};
      if (name === "open_dashboard") throw Error("New view forbidden from the session panel");
      if (name === "system_resources") {
        resourceReads++;
        if (failResources) throw Error("resources unavailable");
        return { structuredContent: { cpuPercent: 0, cpuCores: 8, memUsedMB: 4096, memTotalMB: 8192, hostUptimeHours: 2 } };
      }
      if (name === "session_history") {
        historyReads++;
        const result = session === "A" ? { state: "complete", requests: 3, tokens: 1234, avg: 82, max: 100, rates: [64, 100] }
          : session === "short" ? { state: "complete", requests: 1, tokens: 7, avg: null, max: null, rates: [] } : { state: "empty" };
        if (holdHistory) {
          holdHistory = false;
          await new Promise(resolve => { releaseHistory = resolve; });
        }
        if (failHistory) throw Error("history unavailable");
        return { structuredContent: result };
      }
      reads++;
      if (failPerformance) throw Error("session database unavailable");
      const completed = { state: "complete", durationMs: 2000, effectiveTps: 42.5, generationTps: 100, inputTokens: 120, cacheHitPercent: cacheRate, cacheReadTokens, requests: 3 };
      const snapshot = session !== "A" ? { state: "empty" }
        : running ? { state: "running", lastCompleted: completed } : completed;
      if (delayNext) {
        delayNext = false;
        await new Promise(resolve => { finishOld = resolve; });
      }
      return { structuredContent: snapshot };
    },
  };
  window.fixture = {
    reads: () => reads,
    locale: value => { fixtureHostContext = { ...fixtureHostContext, locale: value }; window.zcode.locale = value; onSwitch(); },
    theme: value => { fixtureHostContext = { ...fixtureHostContext, theme: value }; onSwitch(); },
    deviceLocale: value => { deviceLocale = value; window.dispatchEvent(new Event("languagechange")); },
    fail: value => { failPerformance = value; },
    running: value => { running = value; },
    hold: () => { delayNext = true; },
    readyToSwitch: () => Boolean(finishOld),
    switchSession: (next = "B", locale, contextScope = false) => {
      session = next;
      if (locale) window.zcode.locale = locale;
      if (contextScope) fixtureHostContext = { ...fixtureHostContext, locale, sessionId: next };
      onSwitch();
    },
    resolveOld: () => {
      finishOld();
      finishOld = undefined;
    },
    historyReads: () => historyReads,
    resourceReads: () => resourceReads,
    failResources: value => { failResources = value; },
    cacheUsage: (rate, count) => { cacheRate = rate; cacheReadTokens = count; },
    failHistory: value => { failHistory = value; },
    holdHistory: () => { holdHistory = true; },
    historyPending: () => Boolean(releaseHistory),
    releaseHistory: () => { releaseHistory(); releaseHistory = undefined; },
  };
</script>`;

const performancePage = `<!doctype html><body>${harness}<iframe title="Session performance" src="/performance-panel" width="280"></iframe><script>
  const frame = document.querySelector("iframe");
  const select = selector => frame.contentDocument?.querySelector(selector);
  checkUi(async () => {
    await until(() => select(".rate")?.textContent === "42.5 tok/s", "ZCode did not render the shared metrics");
    await until(() => select(".brand img")?.naturalWidth > 0, "ZCode did not render the shared artwork");
    if (select('[data-metric="inputTokens"]').textContent !== "120") throw Error("Missing input count");
    const fixture = frame.contentWindow.fixture;
    const cache = select('.summary [data-metric="cacheHitPercent"]');
    if (cache?.textContent !== "0%" || !cache.getClientRects().length) {
      throw Error("A measured zero cache hit rate must be visible without expanding details");
    }
    const details = select("#performance").parentElement;
    details.querySelector("summary").click();
    const count = select('[data-metric="cacheReadTokens"]');
    if (!details.open || !count.getClientRects().length || count.textContent !== "0") {
      throw Error("Expanded details hid a measured zero cache count");
    }
    fixture.cacheUsage(null, null);
    select("#refresh").click();
    await until(() => cache.parentElement.hidden, "Missing cache usage was displayed as a measurement");
    if (!details.open || !count.parentElement.hidden || count.getClientRects().length) {
      throw Error("Expanded details retained an unknown cache count");
    }
    fixture.cacheUsage(0.01, 1);
    select("#refresh").click();
    await until(() => cache.textContent === "<0.1%" && cache.getClientRects().length, "Tiny positive cache hit rate must display <0.1%");
    fixture.cacheUsage(25, 30);
    select("#refresh").click();
    await until(() => cache.textContent === "25%" && cache.getClientRects().length, "Measured cache hit rate did not become visible");
    const resources = select("#local-resources");
    if (!resources || resources.hidden || resources.open || fixture.resourceReads()) {
      throw Error("Local resources must be available here, with no background sampling before expansion");
    }
    const resourceDocument = frame.contentDocument;
    resources.querySelector("summary").click();
    await until(() => select("#resource-cpu").textContent === "0%", "CPU 0% did not render inline");
    if (select("#resource-memory").textContent !== "4.0 / 8.0 GB" || frame.contentDocument !== resourceDocument) {
      throw Error("Reading host resources moved the user off the dashboard");
    }
    fixture.failResources(true);
    select("#refresh").click();
    await until(() => select("#resource-feedback").textContent.includes("上次"), "Failed read did not identify stale data");
    fixture.failResources(false);
    resources.querySelector("summary").click();
    await until(() => !resources.open, "Resources did not close");
    const collapsedReads = fixture.resourceReads();
    select("#refresh").click();
    if (fixture.resourceReads() !== collapsedReads) throw Error("Collapsed resources were sampled");

    const requestCount = select('[data-metric="requests"]');
    const responseRow = select('[data-metric="responses"]').parentElement;
    const generationRate = select('[data-metric="generationTps"]');
    if (frame.contentDocument.documentElement.lang !== "zh-CN") throw Error("Missing locale did not follow the device language");
    if (requestCount.textContent !== "3" || requestCount.previousElementSibling.textContent !== "模型请求数" ||
        requestCount.parentElement.hidden || !responseRow.hidden) {
      throw Error("ZCode did not distinguish model requests from responses");
    }
    if (generationRate.textContent !== "100 tok/s" || generationRate.parentElement.hidden ||
        generationRate.previousElementSibling.textContent !== "生成区段均速") {
      throw Error("ZCode did not show the measured generation segment average");
    }
    const deviceReads = fixture.resourceReads();
    fixture.deviceLocale("en-US");
    if (frame.contentDocument.documentElement.lang !== "en-US" ||
        select("#session-history summary").textContent !== "Session history" ||
        select("#local-resources summary").textContent !== "System resources" ||
        select(".rate").textContent !== "42.5 tok/s" || fixture.resourceReads() !== deviceReads) {
      throw Error("Device locale did not update all sections without discarding metrics");
    }
    fixture.deviceLocale("zh-CN");
    if (frame.contentDocument.documentElement.lang !== "zh-CN" ||
        select("#local-resources summary").textContent !== "本机资源") {
      throw Error("Device locale did not restore Chinese fallback");
    }
    details.open = true;
    fixture.locale("en-US");
    fixture.deviceLocale("zh-CN");
    if (frame.contentDocument.documentElement.lang !== "en-US") throw Error("Device locale overrode host locale");
    if (frame.contentDocument.documentElement.lang !== "en-US" ||
        select("#refresh").textContent !== "Refresh" || select("#session-history summary")?.textContent !== "Session history" ||
        select("#duration-label").textContent !== "Turn duration (submit to finish)" ||
        requestCount.previousElementSibling.textContent !== "Model requests" ||
        generationRate.previousElementSibling.textContent !== "Generation segment average" ||
        select("#session-history").open) {
      throw Error("ZCode live locale change did not translate the panel");
    }
    await until(() => select('[data-metric="durationMs"]').textContent === "2.0 s" &&
      select(".rate").textContent === "42.5 tok/s", "Updated locale did not restore the scoped reading");
    details.open = true;
    const history = select("#session-history");
    const toggle = history.querySelector("summary");
    if (history.hidden || history.open || fixture.historyReads() !== 0 || select("#open-dashboard")) {
      throw Error("History is not an on-demand disclosure");
    }
    const sameDocument = frame.contentDocument;
    toggle.focus();
    toggle.click();
    await until(() => select("#history-tokens").textContent === "1,234 tok", "History did not render inline");
    if (!select("#history-trend").getClientRects().length || select("#history-trend polyline").points.numberOfItems !== 2) {
      throw Error("History did not retain the measured generation trend in the same view");
    }
    if (frame.contentDocument !== sameDocument || sameDocument.activeElement !== toggle || !details.open) {
      throw Error("Showing history moved the user away from their work");
    }
    const beforeContextChange = [fixture.reads(), fixture.historyReads(), fixture.resourceReads()];
    fixture.failHistory(true);
    fixture.locale("zh-CN");
    if (select("#session-history summary").textContent !== "会话历史" ||
        select("#history-tokens").textContent !== "1,234 tok" || select("#session-history dl").hidden ||
        select(".rate").textContent !== "42.5 tok/s" || select("#snapshot").hidden) {
      throw Error("Host locale change discarded the open history or primary reading");
    }
    fixture.theme("dark");
    if (select("#history-tokens").textContent !== "1,234 tok" || select(".rate").textContent !== "42.5 tok/s" ||
        select("#session-history dl").hidden || select("#snapshot").hidden ||
        [fixture.reads(), fixture.historyReads(), fixture.resourceReads()].some((n, i) => n !== beforeContextChange[i])) {
      throw Error("Host presentation context change discarded metrics or issued redundant reads");
    }
    fixture.locale("en-US");
    fixture.failHistory(false);
    fixture.holdHistory();
    select("#refresh").click();
    await until(fixture.historyPending, "Expected delayed history refresh");
    const queuedHistoryRead = fixture.historyReads() + 1;
    select("#refresh").click();
    fixture.releaseHistory();
    await until(() => fixture.historyReads() === queuedHistoryRead, "Refresh requested during read was silently lost");
    fixture.failHistory(true);
    select("#refresh").click();
    await until(() => select("#history-status").textContent.includes("Showing the last reading"), "Missing history failure feedback");
    if (select("#history-tokens").textContent !== "1,234 tok") throw Error("Failed read discarded history");
    fixture.failHistory(false);
    toggle.click();
    await until(() => !history.open, "Clicking again did not close history");
    const countBeforeClose = fixture.historyReads();
    select("#refresh").click();
    if (fixture.historyReads() !== countBeforeClose) throw Error("Collapsed history requested data");
    fixture.holdHistory();
    toggle.click();
    await until(fixture.historyPending, "Expected an in-flight history read");
    fixture.switchSession("B", "zh-CN");
    fixture.releaseHistory();
    if (select("#history-tokens").textContent !== "" || !select("#snapshot").hidden) throw Error("Previous session persisted on ambiguous combined locale and session change");
    await until(() => history.open && select("#history-status").textContent.includes("暂无可用"),
      "Combined locale and session change did not render only the new session");
    if (select("#history-tokens").textContent !== "") throw Error("Old in-flight history leaked into the new session");
    fixture.switchSession("short", "en-US");
    await until(() => select("#history-tokens").textContent === "7 tok", "Unrated requests did not show history totals");
    if (select("#history-requests").textContent !== "1" || !select("#history-average").parentElement.hidden ||
        !select("#history-peak").parentElement.hidden || !select("#history-status").hidden || select("#history-trend").getClientRects().length) {
      throw Error("Unavailable rate readings should be hidden without replacing the totals");
    }
    fixture.switchSession("A");
    await until(() => select(".rate").textContent === "42.5 tok/s", "Could not restore test session");
    fixture.fail(true);
    select("#refresh").click();
    await until(() => select("#feedback").textContent === "Refresh failed. Showing the last reading.",
      "ZCode did not report the database failure in English");
    if (select("#snapshot").hidden || select(".rate").textContent !== "42.5 tok/s") {
      throw Error("A failed ZCode read cleared the last available sample");
    }
    const beforeEnglishVariant = fixture.reads();
    fixture.locale("en-GB");
    if (select("#snapshot").hidden || select(".rate").textContent !== "42.5 tok/s" ||
        select("#feedback").textContent !== "Refresh failed. Showing the last reading." ||
        frame.contentDocument.documentElement.lang !== "en-US" || fixture.reads() !== beforeEnglishVariant) {
      throw Error("Changing between English locales reset the current reading or feedback");
    }
    fixture.fail(false);
    fixture.running(true);
    fixture.hold();
    await until(fixture.readyToSwitch, "ZCode did not start a poll before the turn finished");
    const refresh = select("#refresh");
    if (refresh.disabled || refresh.hasAttribute("aria-disabled")) throw Error("The user cannot queue a refresh during a poll");
    const reads = fixture.reads();
    fixture.running(false);
    fixture.hold();
    refresh.click();
    refresh.click();
    if (fixture.reads() !== reads || refresh.getAttribute("aria-disabled") !== "true" ||
        select("#feedback").textContent !== "Refreshing…") {
      throw Error("Repeated clicks did not queue one refresh behind the poll");
    }
    fixture.theme("light");
    fixture.locale("zh-TW");
    if (fixture.reads() !== reads || refresh.getAttribute("aria-disabled") !== "true" ||
        select("#feedback").textContent !== "正在刷新…" || select("#snapshot").hidden ||
        select(".rate").textContent !== "42.5 tok/s") {
      throw Error("Changing language reset the queued refresh or its reading");
    }
    fixture.resolveOld();
    await until(() => fixture.readyToSwitch() && fixture.reads() === reads + 1, "The queued click did not start a new native read");
    if (select("#feedback").textContent !== "正在刷新…") throw Error("The earlier poll acknowledged the click");
    fixture.resolveOld();
    await until(() => select("#feedback").textContent === "已刷新。" &&
      select("#state").dataset.state === "complete" && !refresh.hasAttribute("aria-disabled"),
      "The click did not display the turn that finished after polling started");
    if (fixture.reads() !== reads + 1) throw Error("The click started extra native requests");

    fixture.hold();
    await until(fixture.readyToSwitch, "ZCode did not start the next automatic poll");
    const beforeSwitch = fixture.reads();
    refresh.click();
    fixture.switchSession("B", "en-US", true);
    if (!select("#snapshot").hidden || select("#feedback").textContent) throw Error("A queued click survived an ambiguous session and locale switch");
    fixture.hold();
    fixture.resolveOld();
    await until(() => fixture.readyToSwitch() && fixture.reads() === beforeSwitch + 1, "ZCode did not request the new session");
    if (!select("#snapshot").hidden || select("#feedback").textContent) throw Error("The old poll restored the previous session");
    fixture.resolveOld();
    await until(() => select("#state").dataset.state === "empty", "ZCode did not read the new session");
    if (fixture.reads() !== beforeSwitch + 1 || select("#feedback").textContent) {
      throw Error("The queued click refreshed a different session");
    }
    fixture.switchSession("A");
    await until(() => select("#state").dataset.state === "complete", "ZCode did not recover the first session");

    fixture.locale("en-US");
    fixture.running(true);
    refresh.click();
    await until(() => select("#state").dataset.state === "running" &&
      select("#feedback").textContent === "Refreshed.", "Manual refresh did not show the previous completed turn");
    if (requestCount.textContent !== "3" || requestCount.parentElement.hidden || !responseRow.hidden) {
      throw Error("The previous ZCode turn did not show its request count");
    }
    const beforeLocale = fixture.reads();
    fixture.locale("zh-TW");
    if (frame.contentDocument.documentElement.lang !== "zh-CN" || select("#feedback").textContent !== "已刷新。" ||
        requestCount.previousElementSibling.textContent !== "模型请求数" || fixture.reads() !== beforeLocale) {
      throw Error("ZCode did not relocalize its existing feedback");
    }
    fixture.running(false);
    fixture.hold();
    const beforeManual = fixture.reads();
    refresh.click();
    if (select("#feedback").textContent !== "正在刷新…") throw Error("Manual refresh did not start after locale refresh");
    await until(() => fixture.readyToSwitch() && fixture.reads() === beforeManual + 1,
      "ZCode did not hold the native request started by the manual click");
    const timedOutCallCount = fixture.reads();
    await until(() => select("#feedback").textContent.includes("刷新失败"), "ZCode did not show a request timeout", 380);
    if (!refresh.disabled) throw Error("ZCode enabled refresh while the timed-out native request was in flight");
    refresh.click();
    await new Promise(resolve => setTimeout(resolve, 1200));
    if (fixture.reads() !== timedOutCallCount) throw Error("ZCode sent overlapping native performance requests");
    fixture.switchSession();
    if (!select("#snapshot").hidden || fixture.reads() !== timedOutCallCount) {
      throw Error("ZCode retained the old sample or overlapped the native call on session switch");
    }
    fixture.resolveOld();
    await until(() => select("#state").dataset.state === "empty", "ZCode did not resume polling the new session");
    if (!select("#snapshot").hidden || refresh.disabled) {
      throw Error("An old ZCode response overwrote the new session");
    }
  });
</script>`;

const delayedLocalePage = `<!doctype html><body>${harness}<iframe title="Session performance" src="/performance-delayed-locale" width="280"></iframe><script>
  const frame = document.querySelector("iframe");
  const select = selector => frame.contentDocument?.querySelector(selector);
  checkUi(async () => {
    await until(() => select(".rate")?.textContent === "42.5 tok/s", "Delayed-locale panel did not render metrics");
    const resources = select("#local-resources");
    if (frame.contentDocument.documentElement.lang !== "en-US" ||
        select("#refresh").textContent !== "Refresh" ||
        select("#session-history summary").textContent !== "Session history" ||
        resources.querySelector("summary").textContent !== "System resources" ||
        resources.open || frame.contentWindow.fixture.resourceReads() !== 0) {
      throw Error("Ready-time host locale did not translate all collapsed sections");
    }
    resources.querySelector("summary").click();
    await until(() => select("#resource-cpu").textContent === "0%", "Resource read failed after ready-time localization");
    if (resources.querySelector("summary").textContent !== "System resources") {
      throw Error("Resource label changed when expanded");
    }
  });
</script>`;

const codexStandalone = codexPanel.replace("</body>", `${harness}<script>
  checkUi(async () => {
    const assertStandalone = (expectedLanguage, expectedMessage) => {
      if (document.documentElement.lang !== expectedLanguage ||
          document.querySelector("#state").textContent !== expectedMessage) {
        throw Error("Codex did not localize how to open a standalone panel");
      }
      if (!document.querySelector("#refresh").hidden || !document.querySelector("#snapshot").hidden) {
        throw Error("A standalone Codex panel exposed session controls or data");
      }
    };
    const englishMessage = "Open Workbench in Codex to see session data.";
    const chineseMessage = "在 Codex 中打开工作台，即可查看会话数据。";
    const initiallyChinese = /^zh(?:[-_]|$)/i.test(navigator.language);
    assertStandalone(initiallyChinese ? "zh-CN" : "en-US", initiallyChinese ? chineseMessage : englishMessage);
    for (const [locale, expectedLanguage, expectedMessage] of [["zh-TW", "zh-CN", chineseMessage],
        ["en-GB", "en-US", englishMessage]]) {
      Object.defineProperty(navigator, "language", { configurable: true, value: locale });
      window.dispatchEvent(new Event("languagechange"));
      assertStandalone(expectedLanguage, expectedMessage);
    }
  });
</script></body>`);

const routes = {
  "/codex": codexPage,
  "/codex-panel": codexPanel,
  "/codex-standalone": codexStandalone,
  "/zcode": zcodePage,
  "/zcode-panel": dashboard.replace("<head>", "<head>" + zcodeHost),
  "/zcode-http-panel": dashboard,
  "/azhou.webp": artwork,
  "/wallpaper.webp": zcodeWallpaper,
  "/performance": performancePage,
  "/performance-panel": zcodePerformance.replace("<head>", "<head>" + performanceHost),
  "/delayed-locale": delayedLocalePage,
  "/performance-delayed-locale": zcodePerformance.replace("<head>", "<head>" + performanceHost.replace("async ready() {}", 'async ready() { this.locale = "en-US"; }')),
  "/overlay": overlayPage,
  "/overlay-panel": overlay.replace("<head>", "<head>" + overlayHost),
};
const server = createServer((request, response) => {
  const pathname = new URL(request.url, "http://127.0.0.1").pathname;
  const body = Object.hasOwn(routes, pathname) ? routes[pathname] : null;
  const contentType = Buffer.isBuffer(body) ? "image/webp" : "text/html; charset=utf-8";
  response.writeHead(body ? 200 : 404, { "content-type": contentType });
  response.end(body);
});
const profile = await mkdtemp(join(tmpdir(), "azhou-browser-smoke-"));
const launchTimeout = 30_000;
const launchAttempts = 3;
const launchChrome = args => new Promise(resolve => {
  const started = Date.now();
  const child = execFile(process.env.CHROME_BIN || "google-chrome", args, { maxBuffer: 4_000_000 },
    (error, stdout, stderr) => { clearTimeout(timer); resolve({ error, stdout, stderr, elapsed: Date.now() - started }); });
  const timer = setTimeout(() => {
    child.kill("SIGKILL");
    child.stdout.destroy();
    child.stderr.destroy();
  }, launchTimeout);
});
const outcome = ({ error, stdout, stderr, elapsed }) => {
  const pageLoad = stderr.split("\n").find(line => /Page load (failed|timed out)|renderer (destruction|termination)/.test(line))
    ?.replace(/^.*\] /, "");
  const ending = !error ? "exited with 0" : error.signal ? `was killed by ${error.signal}`
    : Number.isInteger(error.code) ? `exited with ${error.code}` : `could not start (${error.code})`;
  return `Chrome ${ending} after ${(elapsed / 1000).toFixed(1)}s with ${stdout.length} chars of DOM` + (pageLoad ? `, ${pageLoad}` : "");
};
try {
  server.listen(0, "127.0.0.1");
  await once(server, "listening");
  const { port } = server.address();
  for (const host of ["codex", "codex-standalone", "zcode", "performance", "delayed-locale", "overlay"]) {
    let result;
    for (let attempt = 1; !result; attempt++) {
      const launch = await launchChrome([
        "--headless", "--no-first-run", "--disable-background-networking",
        `--user-data-dir=${join(profile, `${host}-${attempt}`)}`,
        `--virtual-time-budget=${host === "zcode" ? 60_000 : 18_000}`,
        "--dump-dom", `http://127.0.0.1:${port}/${host}`,
      ]);
      const dom = launch.stdout.match(/<output id="smoke-result"[^>]*>[\s\S]*?<\/output>/)?.[0];
      const verdict = dom?.match(/data-result="(pass|fail)"/)?.[1];
      if (verdict || (!launch.error && dom)) {
        result = dom;
      } else if (attempt === launchAttempts) {
        throw new Error(`${host} browser smoke: ${attempt} Chrome launches were discarded; the last ${outcome(launch)}`);
      } else {
        console.log(`RETRY: ${host} browser smoke attempt ${attempt} of ${launchAttempts} was discarded (${outcome(launch)})`);
      }
    }
    assert.match(result, /data-result="pass"/, `${host} browser smoke: ${result}`);
    console.log(`PASS: ${host} browser smoke`);
  }
} finally {
  server.close();
  await rm(profile, { recursive: true, force: true });
}
