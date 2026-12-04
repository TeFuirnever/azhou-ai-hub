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
RUN_DIR="${TMPDIR:-/tmp}"
RUN_DIR="${RUN_DIR%/}/zcode-tps-overlay-${PORT}-$(id -u)"
OWNER_FILE="${RUN_DIR}/server.pid"
USERS_DIR="${RUN_DIR}/launchers"
SERVER_PID=""
PANEL_PID=""

alive() {
    kill -0 "$1" 2>/dev/null
}

runs_overlay_server() {
    local command_line
    command_line="$(ps -p "$1" -o command= 2>/dev/null)" || return 1
    case "$command_line" in
        *"$SERVER_JS"*" --port ${PORT}"*) return 0 ;;
    esac
    return 1
}

owned_server() {
    local owner
    owner="$(head -n 1 "$OWNER_FILE" 2>/dev/null)" || return 1
    if [ -n "$owner" ] && alive "$owner" && runs_overlay_server "$owner"; then
        printf '%s\n' "$owner"
        return 0
    fi
    return 1
}

other_overlay_users() {
    local file pid snapshot
    for file in "${USERS_DIR}"/*; do
        [ -e "$file" ] || continue
        pid="${file##*/}"
        [ "$pid" != "$$" ] || continue
        if alive "$pid"; then
            return 0
        fi
        rm -f "$file"
    done
    snapshot="$(ps ax -o pid= -o command= 2>/dev/null)" || return 1
    printf '%s\n' "$snapshot" | awk -v own="${PANEL_PID:-}" -v bin="$PANEL_BIN" \
        '{ line = $0; sub(/^ *[0-9]+ /, "", line); if (index(line, bin) == 1 && $1 != own) found = 1 } END { exit found ? 0 : 1 }'
}

release_server() {
    local server_pid="" owner=""
    rm -f "${USERS_DIR}/$$" 2>/dev/null || true
    if [ -n "$SERVER_PID" ]; then
        owner="$(head -n 1 "$OWNER_FILE" 2>/dev/null)" || owner=""
        if [ "$owner" = "$SERVER_PID" ]; then
            if alive "$SERVER_PID" && runs_overlay_server "$SERVER_PID"; then
                server_pid="$SERVER_PID"
            else
                rm -f "$OWNER_FILE"
            fi
        fi
    fi
    if [ -z "$server_pid" ]; then
        server_pid="$(owned_server)" || server_pid=""
    fi
    if [ -z "$server_pid" ] || ! runs_overlay_server "$server_pid"; then
        return 0
    fi
    if other_overlay_users; then
        echo "[start-macos] 悬浮窗服务仍被其他悬浮窗使用,保留(pid ${server_pid})"
        return 0
    fi
    kill "$server_pid" 2>/dev/null || true
    if [ "$server_pid" = "$SERVER_PID" ]; then
        echo "[start-macos] 已停止本次拉起的悬浮窗服务(pid ${server_pid})"
    else
        echo "[start-macos] 已停止悬浮窗服务(pid ${server_pid},最后一个悬浮窗已退出)"
    fi
    if [ -f "$OWNER_FILE" ]; then
        owner="$(head -n 1 "$OWNER_FILE" 2>/dev/null)" || owner=""
        if [ "$owner" = "$server_pid" ]; then
            rm -f "$OWNER_FILE"
        fi
    fi
    return 0
}

mkdir -p "$USERS_DIR" 2>/dev/null || true
echo "$$" > "${USERS_DIR}/$$" 2>/dev/null || true
trap release_server EXIT

probe_server() {
    curl -fsS --max-time 2 "$PROBE_URL" >/dev/null 2>&1
}

if probe_server; then
    if owner="$(owned_server)"; then
        echo "[start-macos] 悬浮窗服务已就绪:${PROBE_URL}(复用已运行的服务,最后一个悬浮窗退出后自动停止)"
    else
        echo "[start-macos] 悬浮窗服务已就绪:${PROBE_URL}(复用已运行的服务,悬浮窗退出后保留)"
    fi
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
    if alive "$SERVER_PID" && ! owned_server >/dev/null; then
        mkdir -p "$RUN_DIR" 2>/dev/null || true
        echo "$SERVER_PID" > "$OWNER_FILE" 2>/dev/null || true
    fi
    echo "[start-macos] 悬浮窗服务已就绪:${PROBE_URL}(由本次拉起,最后一个悬浮窗退出后自动停止)"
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
