    document.querySelector("#duration-label").textContent = "整轮耗时（提交至结束）";
    notices.unavailable = "本轮暂无完整的用量统计。";
    const host = window.zcode;
    let ready = false;
    const canRefresh = () => ready;
    const requestSnapshot = async () => {
      let timer;
      try {
        return await Promise.race([
          host.callTool("session_performance", {}),
          new Promise((_, reject) => { timer = setTimeout(() => reject(Error("timeout")), 8000); }),
        ]);
      } finally {
        clearTimeout(timer);
      }
    };
    const dashboard = document.querySelector("#open-dashboard");
    dashboard.addEventListener("click", async () => {
      try {
        const result = await host.callTool("open_dashboard", {});
        if (!result?.structuredContent?.opened) throw Error("dashboard");
      } catch {
        setFeedback("无法打开会话仪表盘，请重试。");
      }
    });
    function scheduleRead() {
      clearTimeout(readTimer);
      if (!document.hidden) readTimer = setTimeout(read, 1000);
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
        refresh.hidden = false;
        dashboard.hidden = false;
        host.subscribe?.(() => {
          acceptSnapshot(null);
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
