    document.querySelector("#duration-label").textContent = "整轮耗时（Codex 记录）";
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
        state.textContent = "在 Codex 中打开工作台，即可查看会话数据。";
      }
    }

    subscribeMcp(message => {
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
      if (Object.hasOwn(globals, "toolInput") || globals.toolOutput === null) {
        waitingForTool = true;
        acceptSnapshot(null);
      }
      if (globals.toolOutput != null && acceptSnapshot(globals.toolOutput)) waitingForTool = false;
      syncRefreshAvailability();
    });

    acceptSnapshot(window.openai?.toolOutput);
    if (canRefresh()) syncRefreshAvailability();
    if (parent !== window) {
      initializeMcp({ name: "azhou-agent-inspector", version: __PLUGIN_VERSION__ }).then(() => {
        ready = true;
        syncRefreshAvailability();
      }).catch(syncRefreshAvailability);
    } else {
      syncRefreshAvailability();
    }
