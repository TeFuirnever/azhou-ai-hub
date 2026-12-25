    const host = window.zcode;
    let hostLocale;
    let hostLanguage;
    let hostContext;
    const presentationFields = new Set([
      "theme", "locale", "displayMode", "availableDisplayModes", "containerDimensions",
      "safeAreaInsets", "platform", "userAgent", "timeZone", "deviceCapabilities", "styles", "titleBar",
    ]);
    function presentationChanged() {
      const previous = hostContext;
      const next = hostContext = host?.hostContext;
      if (!previous || !next || previous === next) return false;
      const changed = Object.keys({ ...previous, ...next }).filter(key => !Object.is(previous[key], next[key]));
      return changed.length > 0 && changed.every(key => presentationFields.has(key));
    }
    function syncHostLanguage() {
      const locale = host?.locale;
      const changed = locale !== hostLocale;
      hostLocale = locale;
      const next = workbenchLocale(locale, ...(navigator.languages ?? []), navigator.language);
      if (next !== hostLanguage) {
        hostLanguage = next;
        setPanelLanguage(next, next === "en-US"
          ? { duration: "Turn duration (submit to finish)", unavailable: "Complete usage for this turn is unavailable." }
          : { duration: "整轮耗时（提交至结束）", unavailable: "本轮暂无完整的用量统计。" });
      }
      return changed;
    }
    syncHostLanguage();
    let ready = false;
    let nativePending = false;
    let manualQueued = false;
    const canRefresh = () => ready && !nativePending;
    const requestSnapshot = async () => {
      const owner = activeRefresh;
      nativePending = true;
      const pending = Promise.resolve().then(() => host.callTool("session_performance", {})).finally(() => {
        nativePending = false;
        refresh.disabled = false;
        if (manualQueued) {
          manualQueued = false;
          void update();
        }
        scheduleRead();
      });
      let timer;
      try {
        return await Promise.race([
          pending,
          new Promise((_, reject) => {
            timer = setTimeout(() => {
              if (manualQueued) setFeedback(snapshot.hidden ? "failure" : "stale");
              reject(Error("timeout"));
            }, 8000);
          }),
        ]);
      } finally {
        clearTimeout(timer);
        if (activeRefresh === owner) refresh.disabled = nativePending;
      }
    };
    onRefresh = () => {
      void readResources();
      if (history.open) {
        if (historyRequest) historyRefreshQueued = true;
        else void readHistory();
      }
      if (manualQueued || activeRefresh?.manual) return;
      if (nativePending && activeRefresh) {
        manualQueued = true;
        activeRefresh = undefined;
        refresh.setAttribute("aria-disabled", "true");
        setFeedback("loading");
      } else {
        void update();
      }
    };
    const history = document.querySelector("#session-history");
    const historyData = history.querySelector("dl");
    const historyStatus = history.querySelector("[role=status]");
    const historySummary = history.querySelector("summary");
    const historyTrend = history.querySelector("svg");
    const historyTerms = history.querySelectorAll("dt");
    const historyValues = history.querySelectorAll("dd");
    const historyCopy = {
      "zh-CN": {
        labels: ["会话历史", "累计生成 Token", "已完成模型请求", "近期生成均速", "近期生成峰值"],
        trend: "近期生成速率趋势", loading: "正在读取会话历史…", empty: "此会话暂无可用的历史数据。",
        failure: "无法读取会话历史，请刷新重试。", stale: "读取历史失败，仍显示上次数据。",
      },
      "en-US": {
        labels: ["Session history", "Total generated tokens", "Completed model requests", "Recent average generation rate", "Recent peak generation rate"],
        trend: "Recent generation rate trend", loading: "Reading session history…", empty: "No history available for this session.",
        failure: "Could not read session history. Try refreshing.", stale: "History refresh failed. Showing the last reading.",
      },
    };
    let historyReading;
    let historyFeedback = "";
    let historyRequest;
    let historyRefreshQueued = false;
    function renderHistory() {
      const copy = historyCopy[language];
      [historySummary, ...historyTerms].forEach((node, i) => {
        if (node.textContent !== copy.labels[i]) node.textContent = copy.labels[i];
      });
      const status = copy[historyFeedback] ?? "";
      if (historyStatus.textContent !== status) historyStatus.textContent = status;
      historyStatus.hidden = !status;
      historyData.hidden = !historyReading;
      const rates = historyReading?.rates ?? [];
      historyTrend.toggleAttribute("hidden", rates.length < 2);
      historyTrend.setAttribute("aria-label", copy.trend);
      const highest = Math.max(1, ...rates);
      historyTrend.querySelector("polyline").setAttribute("points",
        rates.length < 2 ? "" : rates.map((rate, index) => `${2 + index * 116 / (rates.length - 1)},${38 - rate * 36 / highest}`).join(" "));

      const values = historyReading
        ? [formats.outputTokens(historyReading.tokens) + " tok", formats.requests(historyReading.requests),
          ...[historyReading.avg, historyReading.max].map(rate => rate === null ? "" : formats.generationTps(rate))]
        : [];
      historyValues.forEach((node, i) => {
        const value = values[i] ?? "";
        node.parentElement.hidden = !value;
        if (node.textContent !== value) node.textContent = value;
      });
    }
    async function readHistory() {
      if (!ready || historyRequest || !history.open) return;
      const request = {};
      historyRequest = request;
      historyFeedback = "loading";
      renderHistory();
      let timer;
      try {
        const result = await Promise.race([
          host.callTool("session_history", {}),
          new Promise((_, reject) => { timer = setTimeout(() => reject(Error("timeout")), 8000); }),
        ]);
        if (historyRequest !== request || !history.open) return;
        const data = result?.structuredContent;
        const nonNegative = value => Number.isFinite(value) && value >= 0;
        if (result?.isError || !["complete", "empty", "unbound"].includes(data?.state) ||
            (data.state === "complete" && (!nonNegative(data.tokens) || !nonNegative(data.requests) ||
              ![data.avg, data.max].every(rate => rate === null || nonNegative(rate)) ||
              !Array.isArray(data.rates) || data.rates.length > 200 || !data.rates.every(nonNegative)))) {
          throw Error("history unavailable");
        }
        historyReading = data.state === "complete" ? data : null;
        historyFeedback = historyReading ? "" : "empty";
      } catch {
        if (historyRequest === request && history.open) historyFeedback = historyReading ? "stale" : "failure";
      } finally {
        clearTimeout(timer);
        if (historyRequest === request) {
          historyRequest = undefined;
          renderHistory();
          if (historyRefreshQueued) {
            historyRefreshQueued = false;
            void readHistory();
          }
        }
      }
    }
    function cancelHistoryRead() {
      historyRequest = undefined;
      historyRefreshQueued = false;
    }
    history.addEventListener("toggle", () => {
      if (history.open) void readHistory();
      else cancelHistoryRead();
    });
    function resetHistory(keepOpen) {
      cancelHistoryRead();
      historyReading = undefined;
      historyFeedback = "";
      if (!keepOpen) history.open = false;
      renderHistory();
      if (history.open) void readHistory();
    }
    renderHistory();
    const resources = document.querySelector("#local-resources");
    const resourceFeedback = resources.querySelector("[role=status]");
    const resourceData = resources.querySelector("dl");
    const resourceCopy = {
      "zh-CN": {
        labels: ["本机资源", "CPU", "内存", "运行时长", "CPU 核心"],
        loading: "正在读取本机资源…", failure: "暂时无法读取本机资源。", stale: "读取失败，仍显示上次数据。",
      },
      "en-US": {
        labels: ["System resources", "CPU", "Memory", "Uptime", "CPU cores"],
        loading: "Reading system resources…", failure: "System resources are unavailable.", stale: "Read failed. Showing the last reading.",
      },
    };
    let resourceReading;
    let resourceState;
    let resourceRequest;
    const measured = value => Number.isFinite(value) && value >= 0;
    function renderResources() {
      const copy = resourceCopy[language];
      resources.querySelectorAll("summary, dt").forEach((node, index) => { node.textContent = copy.labels[index]; });
      resourceFeedback.textContent = copy[resourceState] ?? "";
      resourceFeedback.hidden = !resourceFeedback.textContent;
      resourceData.hidden = !resourceReading;
      if (!resourceReading) return;
      const { cpuPercent, memUsedMB, memTotalMB, hostUptimeHours, cpuCores } = resourceReading;
      const decimal = new Intl.NumberFormat(language, { minimumFractionDigits: 1, maximumFractionDigits: 1 });
      const values = [
        measured(cpuPercent) && cpuPercent <= 100 ? percent(cpuPercent) : "—",
        measured(memUsedMB) && measured(memTotalMB) && memTotalMB > 0 && memUsedMB <= memTotalMB
          ? decimal.format(memUsedMB / 1024) + " / " + decimal.format(memTotalMB / 1024) + " GB" : "—",
        measured(hostUptimeHours) ? decimal.format(hostUptimeHours) + (language === "en-US" ? " h" : " 小时") : "—",
        measured(cpuCores) && cpuCores > 0 ? formats.requests(cpuCores) : "—",
      ];
      resourceData.querySelectorAll("dd").forEach((node, i) => { node.textContent = values[i]; });
    }
    async function readResources() {
      if (!ready || !resources.open || resourceRequest) return;
      const request = {};
      resourceRequest = request;
      resourceState = "loading";
      renderResources();
      let timer;
      try {
        const result = await Promise.race([
          host.callTool("system_resources", {}),
          new Promise((_, reject) => { timer = setTimeout(() => reject(Error("timeout")), 8000); }),
        ]);
        if (resourceRequest !== request || !resources.open) return;
        const data = result?.structuredContent;
        if (result?.isError || !data || ![data.cpuPercent, data.memTotalMB, data.cpuCores].some(measured)) throw Error("resources unavailable");
        resourceReading = data;
        resourceState = "";
      } catch {
        if (resourceRequest === request && resources.open) resourceState = resourceReading ? "stale" : "failure";
      } finally {
        clearTimeout(timer);
        if (resourceRequest === request) {
          resourceRequest = undefined;
          renderResources();
        }
      }
    }
    resources.addEventListener("toggle", () => {
      if (resources.open) void readResources();
      else resourceRequest = undefined;
    });
    renderResources();
    window.addEventListener("languagechange", () => {
      const previous = hostLanguage;
      syncHostLanguage();
      if (hostLanguage !== previous) {
        renderHistory();
        renderResources();
      }
    });
    function scheduleRead() {
      clearTimeout(readTimer);
      if (!document.hidden && !nativePending) readTimer = setTimeout(read, 1000);
    }

    let readTimer;
    async function read() {
      await update(false);
      scheduleRead();
    }

    document.addEventListener("visibilitychange", () => {
      clearTimeout(readTimer);
      if (!document.hidden && ready) void read();
    });

    if (host?.callTool) {
      host.ready().then(() => {
        ready = true;
        hostContext = host.hostContext;
        syncHostLanguage();
        renderHistory();
        renderResources();
        refresh.hidden = false;
        history.hidden = false;
        resources.hidden = false;
        host.subscribe?.(() => {
          const presentationOnly = presentationChanged();
          const previousLanguage = hostLanguage;
          const localeChanged = syncHostLanguage();
          if (presentationOnly) {
            if (hostLanguage !== previousLanguage) {
              renderHistory();
              renderResources();
            }
            return;
          }
          resetHistory(localeChanged);
          if (hostLanguage !== previousLanguage) renderResources();
          manualQueued = false;
          acceptSnapshot(null);
          refresh.disabled = nativePending;
          void read();
        });
        void read();
        return host.callTool("artwork", {});
      }).then(assets => {
        const { portrait, wallpaper } = assets.structuredContent ?? {};
        const image = document.querySelector(".brand img");
        if (typeof portrait === "string" && portrait.startsWith("data:image/webp;base64,")) image.src = portrait;
        if (typeof wallpaper === "string" && wallpaper.startsWith("data:image/webp;base64,")) {
          document.body.style.setProperty("--panel-wallpaper", `url("${wallpaper}")`);
        }
      }).catch(() => {
        if (!ready) acceptSnapshot({ state: "unavailable" });
      });
    } else {
      acceptSnapshot({ state: "unbound" });
    }
