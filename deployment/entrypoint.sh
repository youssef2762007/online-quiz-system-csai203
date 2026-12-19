#!/bin/sh
# Starts the app with gunicorn. Set SEED_DEMO_DATA=1 to add the demo users/course/quizzes on the first start.
set -e
cd /app/src
if [ "$SEED_DEMO_DATA" = "1" ]; then
    python seed.py || true
fi
exec gunicorn --workers "${WEB_WORKERS:-2}" --threads 2 --keep-alive 10 --bind 0.0.0.0:5000 --access-logfile - "app:create_app()"
