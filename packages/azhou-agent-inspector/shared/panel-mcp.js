    let sequence = 0;
    const mcpObservers = [];
    const subscribeMcp = observer => mcpObservers.push(observer);
    const pending = new Map();
    function rpc(method, params) {
      const id = ++sequence;
      return new Promise((resolve, reject) => {
        const timer = setTimeout(() => {
          pending.delete(id);
          reject(Error("timeout"));
        }, 8000);
        pending.set(id, { resolve, reject, timer });
        parent.postMessage({ jsonrpc: "2.0", id, method, params }, "*");
      });
    }

    window.addEventListener("message", event => {
      if (event.source !== parent || event.data?.jsonrpc !== "2.0") return;
      const message = event.data;
      for (const observer of mcpObservers) observer(message);
      const request = pending.get(message.id);
      if (!request) return;
      clearTimeout(request.timer);
      pending.delete(message.id);
      if (message.error) request.reject(Error("host"));
      else request.resolve(message.result);
    });

    async function initializeMcp(appInfo) {
      const result = await rpc("ui/initialize", {
        appInfo, protocolVersion: "2026-01-26", appCapabilities: {},
      });
      parent.postMessage({ jsonrpc: "2.0", method: "ui/notifications/initialized", params: {} }, "*");
      return result;
    }
