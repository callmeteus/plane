#!/bin/bash
# Local development only: run a command and restart it whenever a Python file under plane/ changes (tests left out).
# Used for the Celery worker and beat in docker-compose-local.yml, which, unlike runserver, never reload code.
# Usage: dev-autoreload.sh <command> [args...]
set -u

# name, mtime and size of every watched file
snapshot() {
    find plane -name '*.py' -not -path '*/tests/*' -exec stat -c '%n %Y %s' {} + | sort | sha1sum
}

child=0
start() {
    "$@" &
    child=$!
}
# warm shutdown first (Celery finishes the running tasks), then kill after 10 seconds
stop() {
    if kill -0 "$child" 2>/dev/null; then
        kill -TERM "$child" 2>/dev/null
        for _ in $(seq 1 20); do
            kill -0 "$child" 2>/dev/null || break
            sleep 0.5
        done
        kill -KILL "$child" 2>/dev/null
    fi
    wait "$child" 2>/dev/null
}
trap 'stop; exit 0' TERM INT

last=$(snapshot)
start "$@"
while true; do
    sleep 3 &
    wait $!
    current=$(snapshot)
    [ "$current" = "$last" ] && continue
    # an editor or a git checkout may still be writing files: wait for them to settle
    sleep 1
    last=$(snapshot)
    echo "dev-autoreload: code changed, restarting: $*"
    stop
    # a crash at import (e.g. a syntax error) leaves nothing running until the next change
    start "$@"
done
