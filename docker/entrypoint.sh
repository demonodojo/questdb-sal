#!/bin/bash
set -euo pipefail

if [[ "$#" -gt 2 ]]; then
    echo "usage: qdb-sal-entrypoint [data-dir] [port]" >&2
    exit 2
fi

data_dir="${1:-/data}"
public_port="${2:-9000}"
internal_port="${QDB_SAL_INTERNAL_PORT:-19000}"

/usr/local/bin/questdb-sal server "$data_dir" "$internal_port" &
server_pid=$!
socat "TCP-LISTEN:${public_port},bind=0.0.0.0,reuseaddr,fork" "TCP:127.0.0.1:${internal_port}" &
relay_pid=$!

stop_children() {
    kill "$server_pid" "$relay_pid" 2>/dev/null || true
    wait "$server_pid" 2>/dev/null || true
    wait "$relay_pid" 2>/dev/null || true
}

on_signal() {
    trap - INT TERM
    stop_children
    exit 0
}
trap on_signal INT TERM

set +e
wait -n "$server_pid" "$relay_pid"
status=$?
set -e
stop_children
exit "$status"
