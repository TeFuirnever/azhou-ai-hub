    const antigravityCopy = {
      "zh-CN": {
        duration: "耗时（首次模型调用至空闲，含工具）",
        throughput: "输出吞吐（首次模型调用至空闲）",
        unbound: "在当前对话输入 /azhou-workbench 或请求「打开 Super Workbench」后即可刷新。",
        unavailable: "暂无可用的会话耗时。",
      },
      "en-US": {
        duration: "Duration (first model call to idle, including tools)",
        throughput: "Output throughput (first model call to idle)",
        unbound: "Type /azhou-workbench in this conversation or ask to open Super Workbench to refresh.",
        unavailable: "No session timing is available yet.",
      },
    };
    let hostLocale;
    let hostLocaleChanged = false;
    function syncAntigravityLanguage() {
      const next = workbenchLocale(hostLocale, navigator.language);
      setPanelLanguage(next, antigravityCopy[next]);
    }
    window.addEventListener("languagechange", syncAntigravityLanguage);
    syncAntigravityLanguage();

    let ready = false;
    let canMessage = false;
    let bindingPending = false;
    let binding = null;
    const canRefresh = () => ready && binding !== null;
    const requestSnapshot = async () => {
      const current = binding;
      const result = await rpc("tools/call", { name: "refresh_session", arguments: { token: current.token } });
      const state = result?.structuredContent?.state;
      if (current === binding && (state === "unbound" || state === "expired")) {
        binding = null;
        syncRefreshAvailability();
      }
      return result;
    };
    function syncRefreshAvailability() {
      const rebind = ready && canMessage && binding === null && !snapshot.hidden;
      const focused = document.hasFocus() ? document.activeElement : null;
      refresh.hidden = !ready || rebind;
      refresh.disabled = !canRefresh();
      bindSession.hidden = !(ready && canMessage && binding === null);
      bindSession.disabled = bindingPending;
      if (bindingPending) bindSession.setAttribute("aria-disabled", "true");
      else bindSession.removeAttribute("aria-disabled");
      renderBindAction();
      if (focused === refresh && refresh.hidden && !bindSession.hidden) bindSession.focus();
      else if (focused === bindSession && bindSession.hidden && !refresh.hidden && !refresh.disabled) refresh.focus();
    }

    bindSession.addEventListener("click", async () => {
      if (!ready || !canMessage || binding !== null || bindingPending) return;
      bindingPending = true;
      syncRefreshAvailability();
      setFeedback("binding");
      try {
        const result = await rpc("ui/message", {
          role: "user",
          content: [{ type: "text", text: language === "en-US" ? "/azhou-workbench Open Super Workbench" : "/azhou-workbench 打开 Super Workbench" }],
        });
        if (result?.isError) throw Error("bind");
        if (binding === null) setFeedback("bindSent");
      } catch {
        if (binding === null) setFeedback("bindFailure");
      } finally {
        bindingPending = false;
        syncRefreshAvailability();
      }
    });

    subscribeMcp(message => {
      if (message.method === "ui/notifications/host-context-changed" &&
          message.params && Object.hasOwn(message.params, "locale")) {
        hostLocaleChanged = true;
        hostLocale = message.params.locale;
        syncAntigravityLanguage();
      }
      if (message.method === "ui/notifications/tool-input") {
        binding = null;
        bindingPending = false;
        acceptSnapshot({ state: "unbound" });
        syncRefreshAvailability();
      }
      if (message.method === "ui/notifications/tool-result") {
        const token = message.params?._meta?.["azhou/refresh_token"];
        const data = message.params?.structuredContent;
        binding = Object.hasOwn(notices, data?.state) && data.state !== "unbound" &&
          typeof token === "string" && /^[A-Za-z0-9_-]{43}$/.test(token)
          ? { token } : null;
        if (binding !== null) bindingPending = false;
        acceptSnapshot(binding ? data : { state: "unbound" });
        syncRefreshAvailability();
      }
    });
    acceptSnapshot({ state: "unbound" });
    syncRefreshAvailability();
    if (parent !== window) {
      initializeMcp({ name: "azhou-agent-workbench", version: __PLUGIN_VERSION__ }).then(result => {
        if (!hostLocaleChanged) hostLocale = result?.hostContext?.locale;
        syncAntigravityLanguage();
        ready = true;
        canMessage = Boolean(result?.hostCapabilities?.message);
        syncRefreshAvailability();
      }).catch(syncRefreshAvailability);
    }
