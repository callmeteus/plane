#!/bin/bash
# Local development only (docker-compose-local.yml): apply the migrations on start, then keep watching the
# migration files and apply them again whenever they change (a git pull, a branch switch, a makemigrations), so the
# API never sits on "Waiting for database migrations".
set -e

python manage.py wait_for_db "$@"
python manage.py migrate "$@"

# name, mtime and size of every migration file
snapshot() {
    find plane -path '*/migrations/*.py' -exec stat -c '%n %Y %s' {} + | sort | sha1sum
}

last=$(snapshot)
echo "Watching the migration files for changes"
while sleep 5; do
    current=$(snapshot)
    [ "$current" = "$last" ] && continue
    # a file may still be being written: give it a moment
    sleep 2
    current=$(snapshot)
    if python manage.py migrate "$@"; then
        last=$current
    else
        # a broken or half-written migration: try again on the next change, or in 30 seconds
        echo "migrate failed; retrying"
        sleep 30
    fi
done
