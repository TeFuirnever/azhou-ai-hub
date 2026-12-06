#!/usr/bin/env bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

PORT="17873"
BASE_URL="http://127.0.0.1:${PORT}"
PROBE_URL="${BASE_URL}/api/live"
SERVER_JS="${SCRIPT_DIR}/server.mjs"
SERVER_LOG="${AZHOU_OVERLAY_SERVER_LOG:-/tmp/zcode-tps-overlay-server.log}"
BUILD_SCRIPT="${SCRIPT_DIR}/build-macos.sh"
PANEL_SOURCE="${SCRIPT_DIR}/OverlayPanel.swift"
PANEL_BUILD="${SCRIPT_DIR}/build"
PANEL_BIN="${PANEL_BUILD}/OverlayPanel.app/Contents/MacOS/OverlayPanel"
PANEL_STAMP="${PANEL_BUILD}/source.sha256"
if ! RUN_DIR="$(getconf DARWIN_USER_TEMP_DIR 2>/dev/null)"; then
    echo "[start-macos] 错误:无法确定当前用户的悬浮窗协调目录" >&2
    exit 1
fi
case "$RUN_DIR" in
    /*) ;;
    *) echo "[start-macos] 错误:当前用户的悬浮窗协调目录无效" >&2; exit 1 ;;
esac
if [ ! -d "$RUN_DIR" ] || [ ! -w "$RUN_DIR" ]; then
    echo "[start-macos] 错误:当前用户的悬浮窗协调目录不可用" >&2
    exit 1
fi
if [ -n "${AZHOU_OVERLAY_RUN_DIR:-}" ]; then
    RUN_DIR="$AZHOU_OVERLAY_RUN_DIR"
else
    RUN_DIR="${RUN_DIR%/}/zcode-tps-overlay-${PORT}-$(id -u)"
fi
OWNER_FILE="${RUN_DIR}/server.pid"
USERS_DIR="${RUN_DIR}/launchers"
LIFECYCLE_LOCK="${RUN_DIR}/lifecycle.lock"
BUILD_LOCK="${RUN_DIR}/build.lock"
SERVER_PID=""
SERVER_BIRTH=""
SERVER_TOKEN=""
PANEL_PID=""
JOINED=""
HELD_LOCKS=()

alive() {
    kill -0 "$1" 2>/dev/null
}

first_line() {
    head -n 1 "$1" 2>/dev/null || true
}

new_instance_token() {
    local t=""
    if command -v uuidgen >/dev/null 2>&1; then
        t="$(uuidgen 2>/dev/null | tr -d '-' | tr 'A-Z' 'a-z')"
    fi
    [ -n "$t" ] || t="$(head -c 16 /dev/urandom 2>/dev/null | od -An -tx1 2>/dev/null | tr -d ' \n')"
    printf 'azhou-overlay-instance-%s\n' "$t"
}

confirm_token_pid() {
    local found
    [ -n "$1" ] && [ -n "$2" ] || return 1
    found="$(pgrep -f -- "$1" 2>/dev/null)" || return 1
    printf '%s\n' "$found" | grep -qx -- "$2"
}

if ! mkdir -p "$RUN_DIR" 2>/dev/null || [ ! -w "$RUN_DIR" ]; then
    LIFECYCLE_LOCK=""
    BUILD_LOCK=""
fi

take_lock() {
    local dir="$1" attempts="${2:-300}" holder="" attempt mtime
    [ -n "$dir" ] || return 0
    for attempt in $(seq 1 "$attempts"); do
        if mkdir "$dir" 2>/dev/null; then
            if ! echo "$$" > "$dir/pid" 2>/dev/null; then
                HELD_LOCKS+=("$dir")
                return 0
            fi
            sleep 0.1
            if [ "$(first_line "$dir/pid")" = "$$" ]; then
                HELD_LOCKS+=("$dir")
                return 0
            fi
            continue
        fi
        holder="$(first_line "$dir/pid")"
        if [ -z "$holder" ]; then
            mtime="$(stat -f %m "$dir" 2>/dev/null)" || mtime=""
            if [ -n "$mtime" ] && [ "$mtime" -lt "$(($(date +%s) - 5))" ]; then
                rm -rf "$dir" 2>/dev/null || true
            fi
        elif ! alive "$holder"; then
            rm -rf "$dir" 2>/dev/null || true
        fi
        sleep 0.1
    done
    return 1
}

holds_lock() {
    local dir
    [ -n "$1" ] || return 0
    for dir in ${HELD_LOCKS[@]+"${HELD_LOCKS[@]}"}; do
        [ "$dir" = "$1" ] && return 0
    done
    return 1
}

drop_lock() {
    local dir="$1" kept=() item
    [ -n "$dir" ] || return 0
    if [ "$(first_line "$dir/pid")" = "$$" ]; then
        rm -rf "$dir" 2>/dev/null || true
    fi
    for item in ${HELD_LOCKS[@]+"${HELD_LOCKS[@]}"}; do
        if [ "$item" != "$dir" ]; then
            kept+=("$item")
        fi
    done
    HELD_LOCKS=("${kept[@]+"${kept[@]}"}")
}

record() {
    { printf '%s\n' "$2" > "${1%/*}/.$$.tmp" && mv -f "${1%/*}/.$$.tmp" "$1"; } 2>/dev/null || true
}

runs_overlay_server() {
    local command_line
    command_line="$(ps -p "$1" -o command= 2>/dev/null)" || return 1
    case "$command_line" in
        *"${2:-$SERVER_JS}"*" --port ${PORT}"*) return 0 ;;
    esac
    return 1
}

server_birth() {
    local birth
    birth="$(ps -p "$1" -o lstart= 2>/dev/null)" || return 1
    birth="$(printf '%s\n' "$birth" | tr -s ' \t' '_')"
    [ -n "$birth" ] || return 1
    printf '%s\n' "$birth"
}

owner_pid() {
    local record
    record="$(first_line "$OWNER_FILE")"
    printf '%s\n' "${record%% *}"
}

owner_birth() {
    local record rest
    record="$(first_line "$OWNER_FILE")"
    case "$record" in
        *" "*) rest="${record#* }" ;;
        *) return 0 ;;
    esac
    case "$rest" in
        *" "*) printf '%s\n' "${rest%% *}" ;;
    esac
}

owner_server() {
    local record rest
    record="$(first_line "$OWNER_FILE")"
    case "$record" in
        *" "*) rest="${record#* }" ;;
        *) printf '%s\n' "$SERVER_JS"; return 0 ;;
    esac
    rest="${rest#* }"
    case "$rest" in
        azhou-overlay-instance-*\ *) printf '%s\n' "${rest#* }" ;;
        azhou-overlay-instance-*) return 0 ;;
        *) printf '%s\n' "$rest" ;;
    esac
}

owner_token() {
    local record rest
    record="$(first_line "$OWNER_FILE")"
    case "$record" in
        *" "**" "*) rest="${record#* * }" ;;
        *) return 0 ;;
    esac
    case "$rest" in
        azhou-overlay-instance-*) printf '%s\n' "${rest%% *}" ;;
    esac
}

known_process_instance() {
    local command_line now=""
    [ -n "$1" ] && [ -n "$3" ] || return 1
    alive "$1" || return 1
    runs_overlay_server "$1" "${4:-}" || return 1
    command_line="$(ps -p "$1" -o command= 2>/dev/null)" || return 1
    case "$command_line" in
        *"$3"*) ;;
        *) return 1 ;;
    esac
    if [ -n "$2" ]; then
        now="$(server_birth "$1" 2>/dev/null)" || now=""
        [ -n "$now" ] && [ "$now" = "$2" ] || return 1
    fi
    return 0
}

record_owner() {
    if [ -n "$3" ] && [ -n "$4" ]; then
        record "$OWNER_FILE" "$1 $3 $4 $2"
    else
        record "$OWNER_FILE" "$1 $2"
    fi
}

owned_server() {
    local owner birth token
    owner="$(owner_pid)"
    birth="$(owner_birth)"
    token="$(owner_token)"
    if known_process_instance "$owner" "$birth" "$token" "$(owner_server)"; then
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
    snapshot="$(ps ax -o pid= -o command= 2>/dev/null)" || return 0
    printf '%s\n' "$snapshot" | awk -v own="${PANEL_PID:-}" -v bin="$PANEL_BIN" \
        '{ line = $0; sub(/^ *[0-9]+ /, "", line); if ((index(line, bin) || index(line, "/dashboard/overlay/build/OverlayPanel.app/Contents/MacOS/OverlayPanel")) && $1 != own) found = 1 } END { exit found ? 0 : 1 }'
}

if [ -n "${AZHOU_OVERLAY_REAP_PID:-}" ]; then
    reap_pid="$AZHOU_OVERLAY_REAP_PID"
    reap_birth="${AZHOU_OVERLAY_REAP_BIRTH:-}"
    reap_token="${AZHOU_OVERLAY_REAP_TOKEN:-}"
    unset AZHOU_OVERLAY_REAP_PID AZHOU_OVERLAY_REAP_BIRTH AZHOU_OVERLAY_REAP_TOKEN
    case "$reap_pid" in *[!0-9]*|'') exit 1 ;; esac
    case "$reap_birth" in ''|*[!A-Za-z0-9_:]*) reap_birth="" ;; esac
    [ -n "$LIFECYCLE_LOCK" ] || exit 1
    reap_wait="${AZHOU_OVERLAY_REAP_LOCK_WAIT:-120}"
    case "$reap_wait" in *[!0-9]*|'') reap_wait=120 ;; esac
    reap_waited=0
    while :; do
        reap_tick="$SECONDS"
        if take_lock "$LIFECYCLE_LOCK" 1; then
            reap_waited=0
            if [ "$(owner_pid)" != "$reap_pid" ] || ! alive "$reap_pid" \
                || ! runs_overlay_server "$reap_pid" "$(owner_server)"; then
                drop_lock "$LIFECYCLE_LOCK"
                exit 0
            fi
            reap_expected="$reap_birth"
            [ -n "$reap_expected" ] || reap_expected="$(owner_birth)"
            reap_record_token="$(owner_token)"
            if [ -z "$reap_expected" ] || [ -z "$reap_record_token" ] \
                || [ "$reap_token" != "$reap_record_token" ] \
                || ! known_process_instance "$reap_pid" "$reap_expected" "$reap_token" "$(owner_server)"; then
                if [ -z "$reap_record_token" ]; then
                    echo "[start-macos] 归属记录缺少实例令牌,无法确认服务实例,已保留,不回收(pid ${reap_pid})" >&2
                else
                    echo "[start-macos] 无法确认悬浮窗服务(pid ${reap_pid})仍是启动时的进程实例,已保留,不回收" >&2
                fi
                drop_lock "$LIFECYCLE_LOCK"
                exit 0
            fi
            if other_overlay_users; then
                drop_lock "$LIFECYCLE_LOCK"
                sleep 1
            else
                if confirm_token_pid "$reap_token" "$reap_pid"; then
                    kill "$reap_pid" 2>/dev/null || true
                    for _ in $(seq 1 20); do
                        alive "$reap_pid" || break
                        sleep 0.1
                    done
                fi
                if ! alive "$reap_pid" && [ "$(owner_pid)" = "$reap_pid" ]; then
                    rm -f "$OWNER_FILE"
                else
                    echo "[start-macos] 回收后无法确认服务实例已终止,保留归属记录(pid ${reap_pid})" >&2
                fi
                drop_lock "$LIFECYCLE_LOCK"
                exit 0
            fi
        elif [ $((reap_waited + SECONDS - reap_tick)) -ge "$reap_wait" ]; then
            reap_note="$(date '+%Y-%m-%dT%H:%M:%S') 协调锁持续被占用,放弃回收,悬浮窗服务保留(pid ${reap_pid})"
            printf '%s\n' "$reap_note" >> "${RUN_DIR}/reap-failed.log" 2>/dev/null || true
            echo "[start-macos] ${reap_note};失败记录:${RUN_DIR}/reap-failed.log" >&2
            exit 1
        else
            reap_waited=$((reap_waited + SECONDS - reap_tick))
            sleep 0.5
        fi
    done
fi

release_server() {
    trap - EXIT
    local server_pid="" dir
    if [ -n "$JOINED" ] && [ -n "$LIFECYCLE_LOCK" ] && { holds_lock "$LIFECYCLE_LOCK" || take_lock "$LIFECYCLE_LOCK"; }; then
        rm -f "${USERS_DIR}/$$" 2>/dev/null || true
        if [ -n "$SERVER_PID" ] && ! alive "$SERVER_PID" && [ "$(owner_pid)" = "$SERVER_PID" ]; then
            rm -f "$OWNER_FILE"
        elif [ -n "$SERVER_PID" ] && [ -n "$SERVER_TOKEN" ] \
            && known_process_instance "$SERVER_PID" "$SERVER_BIRTH" "$SERVER_TOKEN"; then
            server_pid="$SERVER_PID"
        fi
        if [ -n "$server_pid" ] && other_overlay_users; then
            echo "[start-macos] 悬浮窗服务仍被其他悬浮窗使用,已保留(pid ${server_pid})"
            if [ -n "$LIFECYCLE_LOCK" ]; then
                nohup env AZHOU_OVERLAY_REAP_PID="$server_pid" \
                    AZHOU_OVERLAY_REAP_BIRTH="$SERVER_BIRTH" \
                    AZHOU_OVERLAY_REAP_TOKEN="$SERVER_TOKEN" \
                    bash "$SCRIPT_DIR/start-macos.sh" </dev/null >/dev/null 2>&1 &
            fi
        elif [ -n "$server_pid" ]; then
            if confirm_token_pid "$SERVER_TOKEN" "$server_pid"; then
                kill "$server_pid" 2>/dev/null || true
                for _ in $(seq 1 20); do
                    alive "$server_pid" || break
                    sleep 0.1
                done
            fi
            if ! alive "$server_pid"; then
                if [ -n "$PANEL_PID" ]; then
                    echo "[start-macos] 最后一个悬浮窗已退出,已停止悬浮窗服务(pid ${server_pid})"
                else
                    echo "[start-macos] 已停止没有就绪的悬浮窗服务(pid ${server_pid})"
                fi
                if [ "$(owner_pid)" = "$server_pid" ]; then
                    rm -f "$OWNER_FILE"
                fi
            else
                echo "[start-macos] 无法确认悬浮窗服务已停止,保留归属记录(pid ${server_pid})" >&2
            fi
        fi
    elif [ -n "$JOINED" ]; then
        echo "[start-macos] 另一个悬浮窗长时间占着协调锁,本次不回收悬浮窗服务" >&2
    fi
    for dir in ${HELD_LOCKS[@]+"${HELD_LOCKS[@]}"}; do
        drop_lock "$dir"
    done
    return 0
}

probe_server() {
    curl -fsS --max-time 2 "$PROBE_URL" >/dev/null 2>&1
}

wait_for_server() {
    local tries="$1"
    for _ in $(seq 1 "$tries"); do
        if probe_server; then
            return 0
        fi
        if [ -n "$SERVER_PID" ] && ! alive "$SERVER_PID"; then
            return 1
        fi
        sleep 0.25
    done
    return 1
}

stop_panel_then_exit() {
    kill -TERM "$PANEL_PID" 2>/dev/null || true
    exit "$1"
}

trap release_server EXIT

if [ -z "$LIFECYCLE_LOCK" ] || ! take_lock "$LIFECYCLE_LOCK"; then
    echo "[start-macos] 错误:无法取得悬浮窗协调锁" >&2
    exit 1
fi
if ! mkdir -p "$USERS_DIR" 2>/dev/null; then
    echo "[start-macos] 错误:无法登记悬浮窗使用者" >&2
    drop_lock "$LIFECYCLE_LOCK"
    exit 1
fi
record "${USERS_DIR}/$$" "$$"
if [ "$(first_line "${USERS_DIR}/$$")" != "$$" ]; then
    echo "[start-macos] 错误:无法登记悬浮窗使用者" >&2
    drop_lock "$LIFECYCLE_LOCK"
    exit 1
fi
JOINED="yes"

reused=""
if probe_server; then
    if owned_server >/dev/null; then
        echo "[start-macos] 悬浮窗服务已就绪:${PROBE_URL} (复用由启动器启动的服务,最后一个悬浮窗退出后自动停止)"
    else
        echo "[start-macos] 悬浮窗服务已就绪:${PROBE_URL} (复用不是启动器启动的服务,悬浮窗退出后保留)"
    fi
else
    echo "[start-macos] 服务未响应(${PROBE_URL}),尝试启动 ${SERVER_JS}"
    if [ ! -f "$SERVER_JS" ]; then
        echo "[start-macos] 错误:overlay/ 下不存在 server.mjs(悬浮窗服务由服务侧提供),无法自动启动" >&2
        exit 1
    fi
    if ! command -v node >/dev/null 2>&1; then
        echo "[start-macos] 错误:未找到 node,无法启动悬浮窗服务" >&2
        exit 1
    fi
    if unresponsive="$(owned_server)"; then
        echo "[start-macos] 由启动器启动的悬浮窗服务(pid ${unresponsive})没有响应,等它恢复……"
        if wait_for_server 32; then
            echo "[start-macos] 悬浮窗服务已就绪:${PROBE_URL} (复用由启动器启动的服务,最后一个悬浮窗退出后自动停止)"
            reused="yes"
        else
            echo "[start-macos] 它没有恢复;此启动器没有停止该服务的权限,请检查服务后重试(pid ${unresponsive})" >&2
            exit 1
        fi
    fi
    if [ -z "$reused" ]; then
        SERVER_TOKEN="$(new_instance_token)"
        nohup node "$SERVER_JS" --cwd "$PWD" --port "$PORT" --instance "$SERVER_TOKEN" >"$SERVER_LOG" 2>&1 &
        SERVER_PID=$!
        SERVER_BIRTH="$(server_birth "$SERVER_PID" 2>/dev/null || true)"
        record_owner "$SERVER_PID" "$SERVER_JS" "$SERVER_BIRTH" "$SERVER_TOKEN"
        echo "[start-macos] 服务启动中(日志:${SERVER_LOG})……"
        if ! wait_for_server 32; then
            echo "[start-macos] 错误:服务在等待窗口内未就绪,请查看日志:${SERVER_LOG}" >&2
            exit 1
        fi
        echo "[start-macos] 悬浮窗服务已就绪:${PROBE_URL} (本次由本脚本启动,最后一个悬浮窗退出后自动停止)"
    fi
fi
drop_lock "$LIFECYCLE_LOCK"

panel_fingerprint() {
    shasum -a 256 "$PANEL_SOURCE" "$BUILD_SCRIPT" | shasum -a 256 | cut -c1-64
}

panel_is_current() {
    [ -x "$PANEL_BIN" ] && [ "$(first_line "$PANEL_STAMP")" = "$(panel_fingerprint)" ]
}

if ! panel_is_current; then
    if [ -x "$PANEL_BIN" ]; then
        echo "[start-macos] 面板源码或构建脚本有变化,重新编译……"
    else
        echo "[start-macos] 面板未编译,调用 ${BUILD_SCRIPT}……"
    fi
    if ! take_lock "$BUILD_LOCK" 900; then
        echo "[start-macos] 错误:另一个悬浮窗正在编译面板,等待超时" >&2
        exit 1
    fi
    if ! panel_is_current; then
        fingerprint="$(panel_fingerprint)"
        bash "$BUILD_SCRIPT"
        if [ ! -x "$PANEL_BIN" ]; then
            echo "[start-macos] 错误:编译后仍未找到可执行文件 ${PANEL_BIN}" >&2
            exit 1
        fi
        record "$PANEL_STAMP" "$fingerprint"
    fi
    drop_lock "$BUILD_LOCK"
fi

echo "[start-macos] 启动悬浮面板:${PANEL_BIN}"
"$PANEL_BIN" "$@" &
PANEL_PID=$!
trap 'stop_panel_then_exit 129' HUP
trap 'stop_panel_then_exit 130' INT
trap 'stop_panel_then_exit 143' TERM
wait "$PANEL_PID"
