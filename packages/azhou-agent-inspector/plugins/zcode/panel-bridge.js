    const host = window.zcode;
    let hostLanguage;
    function syncHostLanguage() {
      const locale = host?.locale;
      const next = !locale || /^zh(?:[-_]|$)/i.test(locale) ? "zh-CN" : "en-US";
      if (next === hostLanguage) return false;
      hostLanguage = next;
      setPanelLanguage(next, next === "en-US"
        ? { duration: "Turn duration (submit to finish)", unavailable: "Complete usage for this turn is unavailable." }
        : { duration: "整轮耗时（提交至结束）", unavailable: "本轮暂无完整的用量统计。" });
      return true;
    }
    syncHostLanguage();
    let ready = false;
    let nativePending = false;
    const canRefresh = () => ready && !nativePending;
    const requestSnapshot = async () => {
      nativePending = true;
      const pending = Promise.resolve().then(() => host.callTool("session_performance", {})).finally(() => {
        nativePending = false;
        refresh.disabled = false;
        scheduleRead();
      });
      let timer;
      try {
        return await Promise.race([
          pending,
          new Promise((_, reject) => { timer = setTimeout(() => reject(Error("timeout")), 8000); }),
        ]);
      } finally {
        clearTimeout(timer);
        refresh.disabled = nativePending;
      }
    };
    const dashboard = document.querySelector("#open-dashboard");
    dashboard.addEventListener("click", async () => {
      try {
        const result = await host.callTool("open_dashboard", {});
        if (!result?.structuredContent?.opened) throw Error("dashboard");
      } catch {
        setFeedback("dashboardFailure");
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
        syncHostLanguage();
        refresh.hidden = false;
        dashboard.hidden = false;
        host.subscribe?.(() => {
          if (syncHostLanguage()) {
            void read();
            return;
          }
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
