    let ready = false;
    let binding = null;
    const canRefresh = () => ready && binding !== null;
    const requestSnapshot = async () => {
      const current = binding;
      const result = await rpc("tools/call", { name: "refresh_session", arguments: { token: current } });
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
        acceptSnapshot(null);
        syncRefreshAvailability();
      }
      if (message.method === "ui/notifications/tool-result") {
        const token = message.params?._meta?.["azhou/refresh_token"];
        binding = typeof token === "string" && /^[A-Za-z0-9_-]{43}$/.test(token) ? token : null;
        acceptSnapshot(message.params?.structuredContent);
        syncRefreshAvailability();
      }
    });
    if (parent !== window) {
      initializeMcp({ name: "azhou-agent-workbench", version: __PLUGIN_VERSION__ }).then(() => {
        ready = true;
        syncRefreshAvailability();
      }).catch(() => acceptSnapshot({ state: "unavailable" }));
    }
