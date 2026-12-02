#!/bin/sh
# Container start-up: prepare the database, then start the web server.
set -e
python manage.py migrate --noinput
# Create the first administrator from environment variables (skipped if it already exists).
if [ -n "$DJANGO_SUPERUSER_EMAIL" ] && [ -n "$DJANGO_SUPERUSER_PASSWORD" ]; then
  python manage.py createsuperuser --noinput >/dev/null 2>&1 || true
fi
# First start only: load real professors and papers from OpenAlex in the background.
python manage.py import_openalex --if-empty &
exec gunicorn config.wsgi:application --bind "0.0.0.0:${PORT:-8000}" --workers 1 --threads 8 --timeout 180 --access-logfile -
