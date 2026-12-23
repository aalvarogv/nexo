#!/usr/bin/env bash
# Runs the Playwright e2e suite against its own backend (`backend-test`)
# and a database recreated from scratch on every run — never the
# development database. Every extra argument goes to `playwright test`:
#   bash scripts/e2e.sh tests/approvals.spec.ts --repeat-each=2
#   bash scripts/e2e.sh --ui          # UI mode at http://localhost:9323
#
# Env: E2E_DATABASE_NAME (default app_e2e_test; must end in "_test"),
#      SKIP_BUILD=1 to reuse already-built images (CI builds them first).
set -euo pipefail
cd "$(dirname "$0")/.."

DEV_DATABASE_NAME=app
E2E_DATABASE_NAME="${E2E_DATABASE_NAME:-app_e2e_test}"

# The guard lives here, not behind an API: nothing ever exposes the
# database name over HTTP. Strict pattern, so it's also safe to quote
# into SQL below.
if [[ ! "$E2E_DATABASE_NAME" =~ ^[a-z][a-z0-9_]*_test$ ]]; then
  echo "refusing to run: E2E_DATABASE_NAME='$E2E_DATABASE_NAME' must match ^[a-z][a-z0-9_]*_test\$" >&2
  exit 1
fi
if [[ "$E2E_DATABASE_NAME" == "$DEV_DATABASE_NAME" ]]; then
  echo "refusing to run: E2E_DATABASE_NAME is the development database" >&2
  exit 1
fi
export E2E_DATABASE_NAME

compose() { docker compose --profile e2e "$@"; }

cleanup() { compose stop backend-test >/dev/null 2>&1 || true; }
trap cleanup EXIT

if [[ "${SKIP_BUILD:-}" != "1" ]]; then
  # The Playwright image bakes in the specs, so a stale image would run
  # stale tests.
  compose build backend playwright
fi

compose up -d --wait db mailpit
compose exec -T db psql -U postgres -v ON_ERROR_STOP=1 \
  -c "DROP DATABASE IF EXISTS \"$E2E_DATABASE_NAME\" WITH (FORCE)" \
  -c "CREATE DATABASE \"$E2E_DATABASE_NAME\""

# Same prestart as production (migrations + initial data), only pointed
# at the test database.
compose run --rm --no-deps backend-test bash scripts/prestart.sh
compose up -d --wait --force-recreate backend-test

# UI mode runs inside the container too (same backend, same guard), so
# it's served over HTTP on the port the service already publishes.
run_flags=(--rm)
playwright_args=("$@")
for arg in "$@"; do
  if [[ "$arg" == "--ui" ]]; then
    run_flags+=(--service-ports)
    playwright_args+=(--ui-host=0.0.0.0 --ui-port=9323)
    echo "Playwright UI mode: open http://localhost:9323"
    break
  fi
done

compose run "${run_flags[@]}" playwright bunx playwright test "${playwright_args[@]}"
