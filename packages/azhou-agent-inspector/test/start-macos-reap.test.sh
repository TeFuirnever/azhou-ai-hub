#!/usr/bin/env bash
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
OVERLAY="$(cd "$HERE/../plugins/zcode/dashboard/overlay" && pwd)"
START="$OVERLAY/start-macos.sh"
WORK="$(mktemp -d "${TMPDIR%/}/start-macos-reap-test.XXXXXX")"
RUN="$WORK/run"
FAKE="$OVERLAY/server.mjs"
PIDS_TO_KILL=""
PASSED=0
FAILED=0

cleanup() {
    local p
    for p in ${PIDS_TO_KILL:-}; do
        kill "$p" 2>/dev/null || true
    done
    sleep 0.2
    for p in ${PIDS_TO_KILL:-}; do
        kill -9 "$p" 2>/dev/null || true
    done
    rm -rf "$WORK"
}
trap cleanup EXIT

new_token() {
    local t=""
    if command -v uuidgen >/dev/null 2>&1; then
        t="$(uuidgen 2>/dev/null | tr -d '-' | tr 'A-Z' 'a-z')"
    fi
    [ -n "$t" ] || t="$(head -c 16 /dev/urandom 2>/dev/null | od -An -tx1 2>/dev/null | tr -d ' \n')"
    printf 'azhou-overlay-instance-%s\n' "$t"
}

spawn_service() {
    local token="$1" out="$2"
    ( exec -a "node $FAKE --port 17873 --instance $token" sleep 120 ) >/dev/null 2>&1 &
    local pid=$!
    sleep 0.3
    kill -0 "$pid" 2>/dev/null || { echo "spawn_service: process $pid died immediately" >&2; return 1; }
    printf '%s\n' "$pid" > "$out"
}

register() {
    PIDS_TO_KILL="$PIDS_TO_KILL $1"
}

birth_of() {
    ps -p "$1" -o lstart= 2>/dev/null | tr -s ' \t' '_'
}

run_reap() {
    local pid="$1" birth="$2" token="$3" wait_budget="${4:-}"
    ( cd "$WORK" && AZHOU_OVERLAY_RUN_DIR="$RUN" AZHOU_OVERLAY_REAP_PID="$pid" \
        AZHOU_OVERLAY_REAP_BIRTH="$birth" AZHOU_OVERLAY_REAP_TOKEN="$token" \
        AZHOU_OVERLAY_REAP_LOCK_WAIT="$wait_budget" \
        bash "$START" ) >"$WORK/reap.out" 2>"$WORK/reap.err"
}

run_reap_bg() {
    local pid="$1" birth="$2" token="$3" out="$4"
    ( cd "$WORK" && AZHOU_OVERLAY_RUN_DIR="$RUN" AZHOU_OVERLAY_REAP_PID="$pid" \
        AZHOU_OVERLAY_REAP_BIRTH="$birth" AZHOU_OVERLAY_REAP_TOKEN="$token" \
        bash "$START" ) >"$WORK/reap.out" 2>"$WORK/reap.err" &
    printf '%s\n' "$!" > "$out"
}

wait_exit() {
    local pid="$1" limit="$2" scene="${3:-<unnamed>}" i
    for i in $(seq 1 "$limit"); do
        kill -0 "$pid" 2>/dev/null || return 0
        sleep 1
    done
    printf 'FAIL: %s: process %s did not exit within %ss; leaving it for cleanup\n' "$scene" "$pid" "$limit"
    FAILED=$((FAILED + 1))
    return 1
}

natural_exit() {
    wait "$1" 2>/dev/null
    [ "$?" -eq "$2" ]
}

service_alive() {
    kill -0 "$1" 2>/dev/null
}

service_dead() {
    ! kill -0 "$1" 2>/dev/null
}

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

fresh_run_dir() {
    rm -rf "$RUN"
    mkdir -p "$RUN"
}

hold_lock() {
    sleep "$1" &
    holder=$!
    register "$holder"
    mkdir "$RUN/lifecycle.lock"
    printf '%s\n' "$holder" > "$RUN/lifecycle.lock/pid"
}

release_lock() {
    kill "$holder" 2>/dev/null || true
    wait "$holder" 2>/dev/null || true
}

flicker_lock() {
    local i
    for i in $(seq 1 "$1"); do
        if mkdir "$RUN/lifecycle.lock" 2>/dev/null; then
            printf '%s\n' "$$" > "$RUN/lifecycle.lock/pid"
            sleep 1
            rm -rf "$RUN/lifecycle.lock"
        fi
        sleep 1
    done
}

if pgrep -f "MacOS/OverlayPanel" >/dev/null 2>&1; then
    echo "FAIL: an OverlayPanel process is already running; results would not be trustworthy" >&2
    exit 1
fi

token_a="$(new_token)"
token_b="$(new_token)"

spawn_service "$token_a" "$WORK/svc-a.pid" || exit 1
svc="$(cat "$WORK/svc-a.pid")"
register "$svc"
sleep 1.1
sleep 3 &
dead_probe=$!
register "$dead_probe"
dead_birth=$(birth_of "$dead_probe")
kill "$dead_probe" 2>/dev/null || true
wait "$dead_probe" 2>/dev/null || true
svc_birth=$(birth_of "$svc")

expect "fixture: exited process left a birth stamp" test -n "$dead_birth"
expect "fixture: service process carries a birth stamp" test -n "$svc_birth"
expect "fixture: the two birth stamps differ" test "$dead_birth" != "$svc_birth"
expect "fixture: service command line matches the overlay pattern" grep -q "$FAKE --port 17873" <(ps -p "$svc" -o command=)
expect "fixture: service command line carries the instance token" grep -q -- "$token_a" <(ps -p "$svc" -o command=)

fresh_run_dir
printf '%s %s %s %s\n' "$svc" "$dead_birth" "$token_a" "$FAKE" > "$RUN/server.pid"
rc=0
run_reap "$svc" "" "$token_a" || rc=$?
expect "P1 pid-reuse: mismatched recorded birth keeps the service alive" service_alive "$svc"
expect "P1 pid-reuse: reaper explains why it kept the service" grep -q "保留" "$WORK/reap.err"
expect "P1 pid-reuse: reaper exits zero on a kept service" test "$rc" -eq 0
expect "P1 pid-reuse: shared record is left untouched" cmp -s "$RUN/server.pid" <(printf '%s %s %s %s\n' "$svc" "$dead_birth" "$token_a" "$FAKE")

fresh_run_dir
printf '%s %s %s %s\n' "$svc" "$svc_birth" "$token_a" "$FAKE" > "$RUN/server.pid"
run_reap "$svc" "$dead_birth" "$token_a"
expect "P1 pid-reuse: caller-side birth wins over the shared record" service_alive "$svc"
expect "P1 pid-reuse: caller-side mismatch is reported" grep -q "保留" "$WORK/reap.err"

fresh_run_dir
printf '%s %s %s %s\n' "$svc" "$svc_birth" "$token_b" "$FAKE" > "$RUN/server.pid"
run_reap "$svc" "$svc_birth" "$token_b"
expect "P1 pid-reuse: a same-second instance with a different token keeps the service" service_alive "$svc"
expect "P1 pid-reuse: token mismatch is reported" grep -q "保留" "$WORK/reap.err"

fresh_run_dir
printf '%s %s %s %s\n' "$svc" "$svc_birth" "$token_a" "$FAKE" > "$RUN/server.pid"
rc=0
run_reap "$svc" "$svc_birth" "$token_a" || rc=$?
if wait_exit "$svc" 5 "P1 pid-reuse: matching birth and token reclaim the service"; then
    expect "P1 pid-reuse: matching birth and token reclaim the service" natural_exit "$svc" 143
    expect "P1 pid-reuse: reclaimed service clears the shared record" test ! -e "$RUN/server.pid"
fi
expect "P1 pid-reuse: reaper exits zero after reclaiming" test "$rc" -eq 0

fresh_run_dir
spawn_service "$token_a" "$WORK/svc-d.pid" || exit 1
svc="$(cat "$WORK/svc-d.pid")"
register "$svc"
printf '%s %s\n' "$svc" "$FAKE" > "$RUN/server.pid"
run_reap "$svc" "" ""
expect "P1 pid-reuse: legacy record without an instance token keeps the service" service_alive "$svc"
expect "P1 pid-reuse: legacy-record keep names the missing instance token" grep -q "缺少实例令牌" "$WORK/reap.err"

fresh_run_dir
printf '%s %s %s %s\n' "999999" "$svc_birth" "$token_a" "$FAKE" > "$RUN/server.pid"
run_reap "$svc" "" "$token_a"
expect "P1 pid-reuse: record owned by another pid leaves the service alone" service_alive "$svc"

fresh_run_dir
spawn_service "$token_a" "$WORK/svc-f.pid" || exit 1
svc="$(cat "$WORK/svc-f.pid")"
register "$svc"
svc_birth=$(birth_of "$svc")
printf '%s %s %s %s\n' "$svc" "$svc_birth" "$token_a" "$FAKE" > "$RUN/server.pid"
hold_lock 60
run_reap_bg "$svc" "$svc_birth" "$token_a" "$WORK/reap-f.pid"
reaper="$(cat "$WORK/reap-f.pid")"
register "$reaper"
sleep 45
release_lock
if wait_exit "$reaper" 60 "P2 lock-timeout: reaper survives a long-held lock"; then
    expect "P2 lock-timeout: reaper exits zero after the lock clears" natural_exit "$reaper" 0
fi
if wait_exit "$svc" 5 "P2 lock-timeout: reaper eventually reclaims after a long-held lock is released"; then
    expect "P2 lock-timeout: reaper eventually reclaims after a long-held lock is released" natural_exit "$svc" 143
    expect "P2 lock-timeout: reclaimed service clears the shared record" test ! -e "$RUN/server.pid"
fi
expect "P2 lock-timeout: reaper leaves no lock behind" test ! -e "$RUN/lifecycle.lock"

fresh_run_dir
spawn_service "$token_a" "$WORK/svc-g.pid" || exit 1
svc="$(cat "$WORK/svc-g.pid")"
register "$svc"
svc_birth=$(birth_of "$svc")
printf '%s %s %s %s\n' "$svc" "$svc_birth" "$token_a" "$FAKE" > "$RUN/server.pid"
hold_lock 60
start_ts=$(date +%s)
rc=0
run_reap "$svc" "$svc_birth" "$token_a" 2 || rc=$?
elapsed=$(( $(date +%s) - start_ts ))
expect "P2 lock-timeout: reaper gives up within the bounded budget" test "$elapsed" -lt 15
expect "P2 lock-timeout: reaper reports the kept service on stderr" grep -q "保留" "$WORK/reap.err"
expect "P2 lock-timeout: bounded give-up keeps the service alive" service_alive "$svc"
expect "P2 lock-timeout: bounded give-up exits non-zero" test "$rc" -ne 0
expect "P2 lock-timeout: shared record kept for the next owner" test -e "$RUN/server.pid"
expect "P2 lock-timeout: give-up is visible in the failure record" grep -q "pid ${svc}" "$RUN/reap-failed.log"
release_lock

fresh_run_dir
spawn_service "$token_a" "$WORK/svc-h.pid" || exit 1
svc="$(cat "$WORK/svc-h.pid")"
register "$svc"
svc_birth=$(birth_of "$svc")
printf '%s %s %s %s\n' "$svc" "$svc_birth" "$token_a" "$FAKE" > "$RUN/server.pid"
spawn_service "$token_b" "$WORK/svc-other.pid" || exit 1
other_user="$(cat "$WORK/svc-other.pid")"
register "$other_user"
mkdir -p "$RUN/launchers"
printf '%s\n' "$other_user" > "$RUN/launchers/$other_user"
flicker_lock 5 &
flicker_pid=$!
register "$flicker_pid"
run_reap_bg "$svc" "$svc_birth" "$token_a" "$WORK/reap-h.pid"
reaper="$(cat "$WORK/reap-h.pid")"
register "$reaper"
(
    sleep 13
    kill "$other_user" 2>/dev/null || true
    rm -f "$RUN/launchers/$other_user"
) &
closer=$!
register "$closer"
if wait_exit "$svc" 25 "P2 lock-budget: reaper reclaims once the last user leaves"; then
    expect "P2 lock-budget: reaper reclaims once the last user leaves" natural_exit "$svc" 143
    expect "P2 lock-budget: a briefly held lock does not spend the reaper's budget" natural_exit "$reaper" 0
    expect "P2 lock-budget: reclaimed service clears the shared record" test ! -e "$RUN/server.pid"
fi
expect "P2 lock-budget: reaper leaves no lock behind" test ! -e "$RUN/lifecycle.lock"
expect "P2 lock-budget: no failure record for the patient reaper" test ! -e "$RUN/reap-failed.log"

printf '\n%d passed, %d failed\n' "$PASSED" "$FAILED"
[ "$FAILED" -eq 0 ]
