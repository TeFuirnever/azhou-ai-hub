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

spawn_service() {
    ( exec -a "node $FAKE --port 17873" sleep 120 ) >/dev/null 2>&1 &
    local pid=$!
    sleep 0.3
    kill -0 "$pid" 2>/dev/null || { echo "spawn_service: process $pid died immediately" >&2; return 1; }
    printf '%s\n' "$pid"
}

register() {
    PIDS_TO_KILL="$PIDS_TO_KILL $1"
}

birth_of() {
    ps -p "$1" -o lstart= 2>/dev/null | tr -s ' \t' '_'
}

run_reap() {
    local pid="$1" birth="$2" wait_budget="${3:-}"
    ( cd "$WORK" && AZHOU_OVERLAY_RUN_DIR="$RUN" AZHOU_OVERLAY_REAP_PID="$pid" \
        AZHOU_OVERLAY_REAP_BIRTH="$birth" AZHOU_OVERLAY_REAP_LOCK_WAIT="$wait_budget" \
        bash "$START" ) >"$WORK/reap.out" 2>"$WORK/reap.err"
}

run_reap_bg() {
    local pid="$1" birth="$2"
    ( cd "$WORK" && AZHOU_OVERLAY_RUN_DIR="$RUN" AZHOU_OVERLAY_REAP_PID="$pid" \
        AZHOU_OVERLAY_REAP_BIRTH="$birth" \
        bash "$START" ) >"$WORK/reap.out" 2>"$WORK/reap.err" &
    printf '%s\n' "$!"
}

wait_exit() {
    local pid="$1" limit="$2" i
    for i in $(seq 1 "$limit"); do
        kill -0 "$pid" 2>/dev/null || return 0
        sleep 1
    done
    kill -9 "$pid" 2>/dev/null || true
    return 1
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

if pgrep -f "MacOS/OverlayPanel" >/dev/null 2>&1; then
    echo "FAIL: an OverlayPanel process is already running; results would not be trustworthy" >&2
    exit 1
fi

svc=$(spawn_service) || exit 1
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

fresh_run_dir
printf '%s %s %s\n' "$svc" "$dead_birth" "$FAKE" > "$RUN/server.pid"
rc=0
run_reap "$svc" "" || rc=$?
expect "P1 pid-reuse: mismatched recorded birth keeps the service alive" service_alive "$svc"
expect "P1 pid-reuse: reaper explains why it kept the service" grep -q "保留" "$WORK/reap.err"
expect "P1 pid-reuse: reaper exits zero on a kept service" test "$rc" -eq 0
expect "P1 pid-reuse: shared record is left untouched" cmp -s "$RUN/server.pid" <(printf '%s %s %s\n' "$svc" "$dead_birth" "$FAKE")

fresh_run_dir
printf '%s %s %s\n' "$svc" "$svc_birth" "$FAKE" > "$RUN/server.pid"
run_reap "$svc" "$dead_birth"
expect "P1 pid-reuse: caller-side birth wins over the shared record" service_alive "$svc"
expect "P1 pid-reuse: caller-side mismatch is reported" grep -q "保留" "$WORK/reap.err"

fresh_run_dir
printf '%s %s %s\n' "$svc" "$svc_birth" "$FAKE" > "$RUN/server.pid"
run_reap "$svc" "$svc_birth"
wait_exit "$svc" 5
expect "P1 pid-reuse: matching birth reclaims the service" service_dead "$svc"
expect "P1 pid-reuse: reclaimed service clears the shared record" test ! -e "$RUN/server.pid"

fresh_run_dir
svc=$(spawn_service) || exit 1
register "$svc"
svc_birth=$(birth_of "$svc")
printf '%s %s\n' "$svc" "$FAKE" > "$RUN/server.pid"
run_reap "$svc" ""
expect "P1 pid-reuse: legacy record without a birth keeps the service" service_alive "$svc"
expect "P1 pid-reuse: legacy-record keep is explained" grep -q "保留" "$WORK/reap.err"

fresh_run_dir
printf '%s %s %s\n' "999999" "$svc_birth" "$FAKE" > "$RUN/server.pid"
run_reap "$svc" ""
expect "P1 pid-reuse: record owned by another pid leaves the service alone" service_alive "$svc"

fresh_run_dir
svc=$(spawn_service) || exit 1
register "$svc"
svc_birth=$(birth_of "$svc")
printf '%s %s %s\n' "$svc" "$svc_birth" "$FAKE" > "$RUN/server.pid"
hold_lock 60
reaper=$(run_reap_bg "$svc" "$svc_birth")
register "$reaper"
sleep 45
release_lock
wait_exit "$reaper" 60
wait_exit "$svc" 5
expect "P2 lock-timeout: reaper eventually reclaims after a long-held lock is released" service_dead "$svc"
expect "P2 lock-timeout: reclaimed service clears the shared record" test ! -e "$RUN/server.pid"
expect "P2 lock-timeout: reaper leaves no lock behind" test ! -e "$RUN/lifecycle.lock"

fresh_run_dir
svc=$(spawn_service) || exit 1
register "$svc"
svc_birth=$(birth_of "$svc")
printf '%s %s %s\n' "$svc" "$svc_birth" "$FAKE" > "$RUN/server.pid"
hold_lock 60
start_ts=$(date +%s)
rc=0
run_reap "$svc" "$svc_birth" 2 || rc=$?
elapsed=$(( $(date +%s) - start_ts ))
expect "P2 lock-timeout: reaper gives up within the bounded budget" test "$elapsed" -lt 15
expect "P2 lock-timeout: reaper reports the kept service on stderr" grep -q "保留" "$WORK/reap.err"
expect "P2 lock-timeout: bounded give-up keeps the service alive" service_alive "$svc"
expect "P2 lock-timeout: bounded give-up exits non-zero" test "$rc" -ne 0
expect "P2 lock-timeout: shared record kept for the next owner" test -e "$RUN/server.pid"

printf '\n%d passed, %d failed\n' "$PASSED" "$FAILED"
[ "$FAILED" -eq 0 ]
