#! /usr/bin/env bash

set -e
set -x

cd /app/backend

bash scripts/prestart.sh

exec fastapi run --workers "${WEB_CONCURRENCY:-4}" --port "${PORT:-8000}"
