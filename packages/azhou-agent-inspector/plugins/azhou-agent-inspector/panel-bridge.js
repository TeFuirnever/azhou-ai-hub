    let hostLocale;
    let legacyLocale = window.openai?.locale;
    let localeChangedBeforeHandshake = false;
    const noHostCopy = () => language === "en-US"
      ? "Open Workbench in Codex to see session data."
      : "在 Codex 中打开工作台，即可查看会话数据。";
    function syncLanguage() {
      const next = workbenchLocale(hostLocale, legacyLocale, navigator.language);
      if (next === language && document.querySelector("#duration-label").textContent ===
          (next === "en-US" ? "Turn duration (Codex record)" : "整轮耗时（Codex 记录）")) return;
      setPanelLanguage(next, {
        duration: next === "en-US" ? "Turn duration (Codex record)" : "整轮耗时（Codex 记录）",
        unavailable: next === "en-US" ? enNotices.unavailable : zhNotices.unavailable,
      });
      if (refresh.hidden && !state.hasAttribute("data-state")) state.textContent = noHostCopy();
    }
    let ready = false;
    let waitingForTool = false;
    const hasTransport = () => ready || typeof window.openai?.callTool === "function";
    const canRefresh = () => hasTransport() && !waitingForTool;
    const requestSnapshot = () => ready
      ? rpc("tools/call", { name: "session_performance", arguments: {} })
      : window.openai.callTool("session_performance", {});

    function syncRefreshAvailability() {
      refresh.hidden = !hasTransport();
      refresh.disabled = waitingForTool;
      if (refresh.hidden && !state.hasAttribute("data-state")) {
        state.textContent = noHostCopy();
      }
    }

    subscribeMcp(message => {
      if (message.method === "ui/notifications/host-context-changed" &&
          Object.hasOwn(message.params ?? {}, "locale")) {
        localeChangedBeforeHandshake = true;
        hostLocale = message.params.locale;
        syncLanguage();
      }
      if (message.method === "ui/notifications/tool-input") {
        waitingForTool = true;
        acceptSnapshot(null);
        syncRefreshAvailability();
      }
      if (message.method === "ui/notifications/tool-cancelled" && waitingForTool) {
        waitingForTool = false;
        acceptSnapshot({ state: "interrupted" });
        syncRefreshAvailability();
      }
      if (message.method === "ui/notifications/tool-result") {
        if (!acceptSnapshot(message.params?.structuredContent) && waitingForTool) {
          acceptSnapshot({ state: "unavailable" });
        }
        waitingForTool = false;
        syncRefreshAvailability();
      }
    });

    window.addEventListener("openai:set_globals", event => {
      const globals = event.detail?.globals ?? {};
      if (Object.hasOwn(globals, "locale")) legacyLocale = globals.locale;
      else if (window.openai?.locale != null) legacyLocale = window.openai.locale;
      syncLanguage();
      if (Object.hasOwn(globals, "toolInput") || globals.toolOutput === null) {
        waitingForTool = true;
        acceptSnapshot(null);
      }
      if (globals.toolOutput != null && acceptSnapshot(globals.toolOutput)) waitingForTool = false;
      syncRefreshAvailability();
    });

    window.addEventListener("languagechange", syncLanguage);
    syncLanguage();
    acceptSnapshot(window.openai?.toolOutput);
    if (canRefresh()) syncRefreshAvailability();
    if (parent !== window) {
      initializeMcp({ name: "azhou-agent-inspector", version: __PLUGIN_VERSION__ }).then(result => {
        if (!localeChangedBeforeHandshake) hostLocale = result?.hostContext?.locale;
        syncLanguage();
        ready = true;
        syncRefreshAvailability();
      }).catch(syncRefreshAvailability);
    } else {
      syncRefreshAvailability();
    }
