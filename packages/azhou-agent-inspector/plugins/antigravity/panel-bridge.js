    document.querySelector("#duration-label").textContent = "耗时（首次模型调用至空闲，含工具）";
    document.querySelector("#throughput-label").textContent = "输出吞吐（首次模型调用至空闲）";
    notices.unbound = "当前入口未绑定会话，请在当前对话中重新调用工作台。";
    notices.unavailable = "暂无可用的会话耗时。";

    let ready = false;
    let binding = null;
    let bindingTimer;
    const canRefresh = () => ready && binding !== null;
    const requestSnapshot = async () => {
      const current = binding;
      const result = await rpc("tools/call", { name: "refresh_session", arguments: { token: current.token } });
      if (current === binding && result?.structuredContent?.state === "unbound") {
        binding = null;
        syncRefreshAvailability();
      }
      return result;
    };
    function syncRefreshAvailability() {
      refresh.hidden = !ready;
      refresh.disabled = !canRefresh();
    }

    function waitForBinding() {
      clearTimeout(bindingTimer);
      bindingTimer = setTimeout(() => acceptSnapshot({ state: "unbound" }), 10000);
    }

    subscribeMcp(message => {
      if (message.method === "ui/notifications/tool-input") {
        binding = null;
        acceptSnapshot(null);
        syncRefreshAvailability();
        waitForBinding();
      }
      if (message.method === "ui/notifications/tool-result") {
        clearTimeout(bindingTimer);
        const token = message.params?._meta?.["azhou/refresh_token"];
        binding = typeof token === "string" && /^[A-Za-z0-9_-]{43}$/.test(token) ? { token } : null;
        if (!acceptSnapshot(message.params?.structuredContent)) {
          acceptSnapshot({ state: binding ? "unavailable" : "unbound" });
        }
        syncRefreshAvailability();
      }
    });
    if (parent !== window) {
      waitForBinding();
      initializeMcp({ name: "azhou-agent-workbench", version: __PLUGIN_VERSION__ }).then(() => {
        ready = true;
        syncRefreshAvailability();
      }).catch(() => {
        clearTimeout(bindingTimer);
        if (!state.dataset.state) acceptSnapshot({ state: "unbound" });
      });
    } else {
      acceptSnapshot({ state: "unbound" });
      state.textContent = "请在 Antigravity 中打开工作台。";
    }
