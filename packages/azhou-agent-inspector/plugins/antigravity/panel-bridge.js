    document.querySelector("#duration-label").textContent = "耗时（首次模型调用至空闲，含工具）";
    document.querySelector("#throughput-label").textContent = "输出吞吐（首次模型调用至空闲）";
    notices.unbound = "从当前对话请求「打开阿舟 Agent 工作台」后即可刷新。";
    notices.unavailable = "暂无可用的会话耗时。";

    let ready = false;
    let binding = null;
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

    subscribeMcp(message => {
      if (message.method === "ui/notifications/tool-input") {
        binding = null;
        acceptSnapshot({ state: "unbound" });
        syncRefreshAvailability();
      }
      if (message.method === "ui/notifications/tool-result") {
        const token = message.params?._meta?.["azhou/refresh_token"];
        const data = message.params?.structuredContent;
        binding = Object.hasOwn(notices, data?.state) && data.state !== "unbound" &&
          typeof token === "string" && /^[A-Za-z0-9_-]{43}$/.test(token)
          ? { token } : null;
        acceptSnapshot(binding ? data : { state: "unbound" });
        syncRefreshAvailability();
      }
    });
    acceptSnapshot({ state: "unbound" });
    syncRefreshAvailability();
    if (parent !== window) {
      initializeMcp({ name: "azhou-agent-workbench", version: __PLUGIN_VERSION__ }).then(() => {
        ready = true;
        syncRefreshAvailability();
      }).catch(syncRefreshAvailability);
    } else {
      state.textContent = "请在 Antigravity 当前对话中请求「打开阿舟 Agent 工作台」。";
    }
