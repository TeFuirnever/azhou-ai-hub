#!/usr/bin/env bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

PORT="17873"
BASE_URL="http://127.0.0.1:${PORT}"
PROBE_URL="${BASE_URL}/api/live"
SERVER_JS="${SCRIPT_DIR}/server.mjs"
SERVER_LOG="/tmp/zcode-tps-overlay-server.log"
BUILD_SCRIPT="${SCRIPT_DIR}/build-macos.sh"
PANEL_BIN="${SCRIPT_DIR}/build/OverlayPanel.app/Contents/MacOS/OverlayPanel"
SERVER_PID=""

stop_own_server() {
    [ -n "$SERVER_PID" ] || return 0
    local command_line
    command_line="$(ps -p "$SERVER_PID" -o command= 2>/dev/null || true)"
    case "$command_line" in
        *"$SERVER_JS"*)
            kill "$SERVER_PID" 2>/dev/null || true
            echo "[start-macos] 已停止本次拉起的悬浮窗服务(pid ${SERVER_PID})"
            ;;
    esac
}
trap stop_own_server EXIT

probe_server() {
    curl -fsS --max-time 2 "$PROBE_URL" >/dev/null 2>&1
}

if probe_server; then
    echo "[start-macos] 悬浮窗服务已就绪:${PROBE_URL}(复用已运行的服务,悬浮窗退出后保留)"
else
    echo "[start-macos] 服务未响应(${PROBE_URL}),尝试拉起 ${SERVER_JS}"
    if [ ! -f "$SERVER_JS" ]; then
        echo "[start-macos] 错误:overlay/ 下不存在 server.mjs(悬浮窗服务由服务侧提供),无法自动拉起" >&2
        exit 1
    fi
    if ! command -v node >/dev/null 2>&1; then
        echo "[start-macos] 错误:未找到 node,无法拉起悬浮窗服务" >&2
        exit 1
    fi
    nohup node "$SERVER_JS" --cwd "$PWD" --port "$PORT" >"$SERVER_LOG" 2>&1 &
    SERVER_PID=$!
    echo "[start-macos] 服务启动中(日志:${SERVER_LOG})……"
    ready=0
    for _ in $(seq 1 32); do
        if probe_server; then
            ready=1
            break
        fi
        sleep 0.25
    done
    if [ "$ready" -ne 1 ]; then
        echo "[start-macos] 错误:服务在等待窗口内未就绪,请查看日志:${SERVER_LOG}" >&2
        exit 1
    fi
    echo "[start-macos] 悬浮窗服务已就绪:${PROBE_URL}(由本次拉起,悬浮窗退出后自动停止)"
fi

if [ ! -x "$PANEL_BIN" ]; then
    echo "[start-macos] 面板未编译,调用 ${BUILD_SCRIPT}……"
    bash "$BUILD_SCRIPT"
fi
if [ ! -x "$PANEL_BIN" ]; then
    echo "[start-macos] 错误:编译后仍未找到可执行文件 ${PANEL_BIN}" >&2
    exit 1
fi

echo "[start-macos] 启动悬浮面板:${PANEL_BIN}"
"$PANEL_BIN" "$@" &
PANEL_PID=$!
stop_panel_then_exit() {
    kill -TERM "$PANEL_PID" 2>/dev/null
    exit "$1"
}
trap 'stop_panel_then_exit 129' HUP
trap 'stop_panel_then_exit 130' INT
trap 'stop_panel_then_exit 143' TERM
wait "$PANEL_PID"
