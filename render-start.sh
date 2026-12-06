#!/bin/sh
set -eu
python init_storage.py
application=server:app
if [ "${SOCIAL_EMPIRES_AZURE_TELEMETRY:-0}" = 1 ] && [ -n "${APPLICATIONINSIGHTS_CONNECTION_STRING:-}" ]; then
    application=azure_wsgi:app
fi
# Each open socket uses one HTTP worker thread. Leave room for saves and game assets.
export GUNICORN_THREADS="${GUNICORN_THREADS:-48}"
exec gunicorn --bind "0.0.0.0:${PORT:-10000}" --workers "${WEB_CONCURRENCY:-1}" --threads "$GUNICORN_THREADS" --timeout 120 "$application"
