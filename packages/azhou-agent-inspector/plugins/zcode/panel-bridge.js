    const host = window.zcode;
    let hostLocale;
    let hostLanguage;
    function syncHostLanguage() {
      const locale = host?.locale;
      const changed = locale !== hostLocale;
      hostLocale = locale;
      const next = !locale || /^zh(?:[-_]|$)/i.test(locale) ? "zh-CN" : "en-US";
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
    const historyTerms = history.querySelectorAll("dt");
    const historyValues = history.querySelectorAll("dd");
    const historyCopy = {
      "zh-CN": {
        labels: ["会话历史", "累计生成 Token", "已完成模型请求", "近期生成均速", "近期生成峰值"],
        loading: "正在读取会话历史…", empty: "此会话暂无可用的历史数据。",
        failure: "无法读取会话历史，请刷新重试。", stale: "读取历史失败，仍显示上次数据。",
      },
      "en-US": {
        labels: ["Session history", "Total generated tokens", "Completed model requests", "Recent average generation rate", "Recent peak generation rate"],
        loading: "Reading session history…", empty: "No history available for this session.",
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
              ![data.avg, data.max].every(rate => rate === null || nonNegative(rate))))) {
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
        syncHostLanguage();
        renderHistory();
        refresh.hidden = false;
        history.hidden = false;
        host.subscribe?.(() => {
          const localeChanged = syncHostLanguage();
          resetHistory(localeChanged);
          if (localeChanged) return;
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
