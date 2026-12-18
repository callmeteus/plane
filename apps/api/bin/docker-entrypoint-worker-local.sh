#!/bin/bash
# Local development only (docker-compose-local.yml): like docker-entrypoint-worker.sh, restarted on code changes
set -e

python manage.py wait_for_db
# Wait for migrations
python manage.py wait_for_migrations
# Run the process, restarted whenever the code changes
exec ./bin/dev-autoreload.sh celery -A plane worker -l info
