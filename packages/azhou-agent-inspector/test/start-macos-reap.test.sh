#!/usr/bin/env bash
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
OVERLAY="$(cd "$HERE/../plugins/zcode/dashboard/overlay" && pwd)"
PORT="17873"
PROBE="http://127.0.0.1:${PORT}/api/live"
WORK="$(mktemp -d "${TMPDIR%/}/start-macos-reap-test.XXXXXX")" || { echo "FAIL: mktemp -d could not create the test directory" >&2; exit 1; }
INSTALL="$WORK/plugins/zcode/dashboard/overlay"
PANEL_BIN="$INSTALL/build/OverlayPanel.app/Contents/MacOS/OverlayPanel"
START="$INSTALL/start-macos.sh"
RUN="$WORK/run"
NOTE="$WORK/server-note.log"
LP=""
PANEL_PID=""
PASSED=0
FAILED=0

cleanup() {
    pkill -f "$INSTALL/" 2>/dev/null
    sleep 0.3
    pkill -9 -f "$INSTALL/" 2>/dev/null
    rm -rf "$WORK"
}
trap cleanup EXIT

expect() {
    local label="$1"
    shift
    if "$@"; then
        printf 'PASS: %s\n' "$label"
        PASSED=$((PASSED + 1))
    else
        printf 'FAIL: %s\n' "$label"
        FAILED=$((FAILED + 1))
    fi
}

wait_for() {
    local label="$1" limit="$2" i
    shift 2
    for i in $(seq 1 $((limit * 5))); do
        "$@" && return 0
        sleep 0.2
    done
    printf 'FAIL: %s: not settled within %ss\n' "$label" "$limit"
    FAILED=$((FAILED + 1))
    return 1
}

alive() {
    kill -0 "$1" 2>/dev/null
}

gone() {
    ! kill -0 "$1" 2>/dev/null
}

port_free() {
    ! curl -fsS --max-time 1 "$PROBE" >/dev/null 2>&1
}

server_pid() {
    read -r first _ < "$RUN/server.pid"
    printf '%s\n' "$first"
}

panel_child() {
    local child
    for child in $(pgrep -P "$1"); do
        [ "$child" != "${2:-}" ] && printf '%s\n' "$child"
    done
}

panel_present() {
    [ -n "$(panel_child "$LP" "$(server_pid)")" ]
}

launch() {
    local name="$1"
    shift
    ( cd "$WORK" && exec env AZHOU_OVERLAY_RUN_DIR="$RUN" FAKE_OVERLAY_NOTE="$NOTE" "$@" bash "$START" ) >"$WORK/$name.out" 2>"$WORK/$name.err" &
    LP=$!
    PANEL_PID=""
    wait_for "launcher $name reports its panel" 20 grep -q "启动悬浮面板" "$WORK/$name.out" || return 1
    wait_for "launcher $name has a panel process" 10 panel_present || return 1
    PANEL_PID="$(panel_child "$LP" "$(server_pid)")"
}

fresh_run_dir() {
    pkill -f "$INSTALL/" 2>/dev/null
    sleep 0.5
    pkill -9 -f "$INSTALL/" 2>/dev/null
    rm -rf "$RUN"
    mkdir -p "$RUN"
    : > "$NOTE"
    wait_for "fixture: port ${PORT} is free again" 10 port_free
}

if pgrep -f "MacOS/OverlayPanel" >/dev/null 2>&1; then
    echo "FAIL: an OverlayPanel process is already running; results would not be trustworthy" >&2
    exit 1
fi
if ! port_free; then
    echo "FAIL: something already answers on ${PROBE}; results would not be trustworthy" >&2
    exit 1
fi
for tool in node python3 curl; do
    command -v "$tool" >/dev/null 2>&1 || { echo "FAIL: missing tool: $tool" >&2; exit 1; }
done

mkdir -p "$RUN" "$WORK/plugins/zcode/dashboard/overlay/build/OverlayPanel.app/Contents/MacOS"
cp "$OVERLAY/start-macos.sh" "$OVERLAY/build-macos.sh" "$OVERLAY/OverlayPanel.swift" "$INSTALL/"
{ shasum -a 256 "$INSTALL/OverlayPanel.swift" "$INSTALL/build-macos.sh" | shasum -a 256 | cut -c1-64; } > "$INSTALL/build/source.sha256"

cat > "$PANEL_BIN" <<'PANEL'
#!/bin/sh
trap 'kill "$child" 2>/dev/null; exit 0' TERM HUP INT
poll() {
    while :; do
        curl -fsS --max-time 2 "http://127.0.0.1:17873/api/live" >/dev/null 2>&1
        sleep 1
    done
}
poll &
child=$!
wait "$child"
PANEL
chmod +x "$PANEL_BIN"

cat > "$INSTALL/server.mjs" <<'SERVER'
#!/usr/bin/env node
import fs from "node:fs";
import http from "node:http";

const idleMs = Number(process.env.FAKE_OVERLAY_IDLE_MIN || 480) * 60 * 1000;
let lastRequestAt = Date.now();
const server = http.createServer((req, res) => {
  lastRequestAt = Date.now();
  res.end("ok");
});
server.listen(17873, "127.0.0.1", () => {
  console.log(`[fake-overlay-server] 已启动 pid ${process.pid}`);
});
setInterval(() => {
  if (Date.now() - lastRequestAt > idleMs) {
    console.log("[fake-overlay-server] 长时间无访问,悬浮窗服务自动退出");
    if (process.env.FAKE_OVERLAY_NOTE) fs.appendFileSync(process.env.FAKE_OVERLAY_NOTE, "idle-exit\n");
    server.close(() => process.exit(0));
    setTimeout(() => process.exit(0), 2000).unref();
  }
}, 500);
SERVER

cat > "$WORK/pty-launch.py" <<'PTY'
import os, pty, select, subprocess, sys, time

out_path, marker, pid_path, cwd = sys.argv[1:5]
master, slave = pty.openpty()
with open(out_path, "wb") as out:
    proc = subprocess.Popen(
        sys.argv[5:], cwd=cwd, stdin=subprocess.DEVNULL, stdout=slave, stderr=slave,
        start_new_session=True,
    )
    os.close(slave)
    with open(pid_path, "w") as handle:
        handle.write(str(proc.pid))
    seen = b""
    deadline = time.time() + 30
    while marker.encode() not in seen and time.time() < deadline:
        if not select.select([master], [], [], 1)[0]:
            continue
        try:
            data = os.read(master, 4096)
        except OSError:
            break
        if not data:
            break
        seen += data
        out.write(data)
        out.flush()
os.close(master)
PTY

fresh_run_dir
launch owner || exit 1
OWNER="$LP"
svc="$(server_pid)"
launch joiner || exit 1
JOINER="$LP"
expect "shared server: the joiner reuses the owner's service" test "$(server_pid)" = "$svc"
kill -TERM "$JOINER" 2>/dev/null
wait "$JOINER" 2>/dev/null
expect "shared server: an exiting launcher leaves by its own status 143" test "$?" -eq 143
expect "shared server: the service is kept while another overlay is open" alive "$svc"
expect "shared server: the kept service is reported" grep -q "仍被其他悬浮窗使用,已保留" "$WORK/joiner.out"
expect "shared server: the kept service keeps its ownership record" test -e "$RUN/server.pid"
expect "shared server: the exiting launcher unregisters itself" test ! -e "$RUN/launchers/$JOINER"
expect "shared server: the exiting launcher leaves no lock" test ! -e "$RUN/lifecycle.lock"
kill -TERM "$OWNER" 2>/dev/null
wait_for "shared server: the owner exits" 10 gone "$OWNER"
expect "shared server: the last overlay's exit stops the service" gone "$svc"
expect "shared server: the stopped service loses its ownership record" test ! -e "$RUN/server.pid"
expect "shared server: the stop is reported" grep -q "已停止悬浮窗服务" "$WORK/owner.out"
expect "shared server: no launcher stays registered" test -z "$(ls "$RUN/launchers")"

for variant in birth token legacy other; do
    fresh_run_dir
    launch owner || exit 1
    OWNER="$LP"
    svc="$(server_pid)"
    opanel="$PANEL_PID"
    kill -9 "$OWNER" 2>/dev/null
    wait "$OWNER" 2>/dev/null
    kill -TERM "$opanel" 2>/dev/null
    wait_for "forged $variant: the killed owner's panel is closed" 10 gone "$opanel" || continue
    read -r rpid rbirth rtoken rpath < "$RUN/server.pid"
    case "$variant" in
        birth) printf '%s Thu_Jan_1_00:00:00_2026 %s %s\n' "$rpid" "$rtoken" "$rpath" > "$RUN/server.pid" ;;
        token) printf '%s %s azhou-overlay-instance-00000000000000000000000000000000 %s\n' "$rpid" "$rbirth" "$rpath" > "$RUN/server.pid" ;;
        legacy) printf '%s %s\n' "$rpid" "$rpath" > "$RUN/server.pid" ;;
        other) printf '999999 %s %s %s\n' "$rbirth" "$rtoken" "$rpath" > "$RUN/server.pid" ;;
    esac
    cp "$RUN/server.pid" "$WORK/forged"
    launch joiner || exit 1
    JOINER="$LP"
    expect "forged $variant: a launcher does not claim the unproven service" grep -q "复用不是启动器启动的服务" "$WORK/joiner.out"
    kill -TERM "$JOINER" 2>/dev/null
    wait "$JOINER" 2>/dev/null
    expect "forged $variant: the last exit keeps a service it cannot prove" alive "$svc"
    expect "forged $variant: the forged record is left untouched" cmp -s "$RUN/server.pid" "$WORK/forged"
done

for variant in "panel closed" "panel open"; do
    fresh_run_dir
    launch owner LC_ALL=zh_CN.UTF-8 TZ=Asia/Shanghai || exit 1
    OWNER="$LP"
    svc="$(server_pid)"
    opanel="$PANEL_PID"
    kill -9 "$OWNER" 2>/dev/null
    wait "$OWNER" 2>/dev/null
    if [ "$variant" = "panel closed" ]; then
        kill -TERM "$opanel" 2>/dev/null
        wait_for "orphan, $variant: the killed owner's panel is closed" 10 gone "$opanel" || exit 1
    fi
    launch joiner LC_ALL=en_US.UTF-8 TZ=UTC || exit 1
    JOINER="$LP"
    expect "orphan, $variant: a launcher in another locale recognises the recorded service" grep -q "复用由启动器启动的服务" "$WORK/joiner.out"
    kill -TERM "$JOINER" 2>/dev/null
    wait "$JOINER" 2>/dev/null
    if [ "$variant" = "panel closed" ]; then
        expect "orphan, $variant: the last exit stops the service another launcher started" gone "$svc"
        expect "orphan, $variant: the stopped service loses its ownership record" test ! -e "$RUN/server.pid"
        expect "orphan, $variant: no launcher stays registered" test -z "$(ls "$RUN/launchers")"
    else
        expect "orphan, $variant: the service is kept while an unregistered panel is still open" alive "$svc"
        expect "orphan, $variant: the kept service is reported" grep -q "仍被其他悬浮窗使用,已保留" "$WORK/joiner.out"
        expect "orphan, $variant: the kept service keeps its ownership record" test -e "$RUN/server.pid"
    fi
    expect "orphan, $variant: the exiting launcher leaves no lock" test ! -e "$RUN/lifecycle.lock"
done

fresh_run_dir
launch owner FAKE_OVERLAY_IDLE_MIN=0.1 || exit 1
OWNER="$LP"
svc="$(server_pid)"
opanel="$PANEL_PID"
kill -9 "$OWNER" 2>/dev/null
wait "$OWNER" 2>/dev/null
kill -TERM "$opanel" 2>/dev/null
wait_for "residual: the killed owner's panel is closed" 10 gone "$opanel" || exit 1
sleep 2
expect "residual: the service stays while no launcher exits" alive "$svc"
expect "residual: the ownership record stays for the next launcher" test -e "$RUN/server.pid"
wait_for "residual: the service ends by its own idle timeout" 20 grep -q "idle-exit" "$NOTE"
expect "residual: the service process is gone after the idle exit" gone "$svc"

fresh_run_dir
launch owner || exit 1
OWNER="$LP"
svc="$(server_pid)"
mkdir "$RUN/lifecycle.lock"
printf '%s\n' "$$" > "$RUN/lifecycle.lock/pid"
started="$(date +%s)"
kill -TERM "$OWNER" 2>/dev/null
wait "$OWNER" 2>/dev/null
elapsed=$(( $(date +%s) - started ))
expect "lock held: the exiting launcher waits out the bounded lock budget" test "$elapsed" -ge 25
expect "lock held: the service is kept" alive "$svc"
expect "lock held: the kept service keeps its ownership record" test -e "$RUN/server.pid"
expect "lock held: the report says this launcher does not stop the service" grep -q "协调锁,本次不停止悬浮窗服务" "$WORK/owner.err"
expect "lock held: the report says how the service ends instead" grep -q "自行退出" "$WORK/owner.err"
expect "lock held: the other launcher's lock is left alone" test "$(cat "$RUN/lifecycle.lock/pid")" = "$$"
expect "lock held: the kept service is not reported as stopped" test "$(grep -c "已停止" "$WORK/owner.out")" -eq 0

for variant in "dead holder" "stale empty pid"; do
    fresh_run_dir
    mkdir "$RUN/lifecycle.lock"
    if [ "$variant" = "dead holder" ]; then
        sh -c 'exit 0' & dead=$!
        wait "$dead"
        printf '%s\n' "$dead" > "$RUN/lifecycle.lock/pid"
    else
        touch -t "$(date -v-60S +%Y%m%d%H%M.%S)" "$RUN/lifecycle.lock"
    fi
    started="$(date +%s)"
    launch owner || exit 1
    expect "stale lock, $variant: the launcher does not wait out the lock budget" test $(( $(date +%s) - started )) -lt 10
    expect "stale lock, $variant: the stale lock is gone once the panel is up" test ! -e "$RUN/lifecycle.lock"
    kill -TERM "$LP" 2>/dev/null
    wait "$LP" 2>/dev/null
done

fresh_run_dir
launch owner || exit 1
OWNER="$LP"
svc="$(server_pid)"
kill -TERM "$PANEL_PID" 2>/dev/null
wait "$OWNER" 2>/dev/null
expect "panel exit: the launcher leaves by its own status 0" test "$?" -eq 0
expect "panel exit: the last overlay's exit stops the service" gone "$svc"
expect "panel exit: the stopped service loses its ownership record" test ! -e "$RUN/server.pid"
expect "panel exit: the stop is reported" grep -q "已停止悬浮窗服务" "$WORK/owner.out"
expect "panel exit: no launcher stays registered" test -z "$(ls "$RUN/launchers")"
expect "panel exit: the exiting launcher leaves no lock" test ! -e "$RUN/lifecycle.lock"

fresh_run_dir
( cd "$WORK" && exec env AZHOU_OVERLAY_RUN_DIR="$RUN" FAKE_OVERLAY_NOTE="$NOTE" bash "$START" ) >"$WORK/early.out" 2>"$WORK/early.err" &
EARLY=$!
for _ in $(seq 1 200); do
    [ -e "$RUN/server.pid" ] && break
    sleep 0.02
done
kill -HUP "$EARLY" 2>/dev/null
sleep 0.01
kill -HUP "$EARLY" 2>/dev/null
wait "$EARLY" 2>/dev/null
expect "startup hangup: the hung-up launcher leaves no lock" test ! -e "$RUN/lifecycle.lock"
expect "startup hangup: the hung-up launcher unregisters itself" test -z "$(ls "$RUN/launchers")"
expect "startup hangup: the stopped service loses its ownership record" test ! -e "$RUN/server.pid"
expect "startup hangup: the service it started is stopped" port_free

fresh_run_dir
launch owner || exit 1
OWNER="$LP"
svc="$(server_pid)"
opanel="$PANEL_PID"
kill -9 "$OWNER" 2>/dev/null
wait "$OWNER" 2>/dev/null
kill -TERM "$opanel" 2>/dev/null
wait_for "dead terminal: the killed owner's panel is closed" 10 gone "$opanel" || exit 1
( cd "$WORK" && python3 -I "$WORK/pty-launch.py" "$WORK/joiner.out" "启动悬浮面板" "$WORK/joiner.pid" "$WORK" \
    env AZHOU_OVERLAY_RUN_DIR="$RUN" FAKE_OVERLAY_NOTE="$NOTE" bash "$START" )
JOINER="$(cat "$WORK/joiner.pid")"
expect "dead terminal: the launcher reached its panel before the terminal died" grep -q "启动悬浮面板" "$WORK/joiner.out"
kill -TERM "$JOINER" 2>/dev/null
sleep 0.01
kill -TERM "$JOINER" 2>/dev/null
wait_for "dead terminal: the launcher exits" 10 gone "$JOINER"
expect "dead terminal: the last exit still stops the service" gone "$svc"
expect "dead terminal: the stopped service loses its ownership record" test ! -e "$RUN/server.pid"
expect "dead terminal: the coordination lock is released" test ! -e "$RUN/lifecycle.lock"
expect "dead terminal: the launcher unregisters itself" test ! -e "$RUN/launchers/$JOINER"

fresh_run_dir
( cd "$WORK" && AZHOU_OVERLAY_RUN_DIR="$RUN" bash "$START" > >(true); echo "$?" > "$WORK/epipe.rc" ) 2>"$WORK/epipe.err" &
EPIPE_LAUNCHER=$!
wait "$EPIPE_LAUNCHER" 2>/dev/null
expect "broken pipe: the launcher does not die of SIGPIPE" test "$(cat "$WORK/epipe.rc" 2>/dev/null)" -ne 141
expect "broken pipe: the exiting launcher unregisters itself" test -z "$(ls "$RUN/launchers")"
expect "broken pipe: the exiting launcher leaves no lock" test ! -e "$RUN/lifecycle.lock"

printf '\n%d passed, %d failed\n' "$PASSED" "$FAILED"
[ "$FAILED" -eq 0 ]
