#!/bin/sh
set -e
cd /app
echo "Running database migrations (alembic upgrade head)..."
alembic upgrade head
python scripts/check_schema_after_migrations.py
exec "$@"
