#! /usr/bin/env bash
#
# Run directly: bash scripts/check-playwright-version-sync.test.sh

set -e

here="$(cd "$(dirname "$0")" && pwd)"
script="$here/check-playwright-version-sync.sh"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

write_fixtures() {
  local npm_version="$1" image_version="$2"
  printf '{\n  "dependencies": {\n    "@playwright/test": "%s"\n  }\n}\n' "$npm_version" >"$tmp/package.json"
  printf 'FROM mcr.microsoft.com/playwright:v%s-noble\n' "$image_version" >"$tmp/Dockerfile.playwright"
}

write_fixtures "1.65.1" "1.65.1"
if ! "$script" "$tmp/package.json" "$tmp/Dockerfile.playwright" >/dev/null; then
  echo "FAIL: expected matching versions to pass" >&2
  exit 1
fi

write_fixtures "1.64.1" "1.65.2"
if "$script" "$tmp/package.json" "$tmp/Dockerfile.playwright" >/dev/null 2>&1; then
  echo "FAIL: expected mismatched versions to fail" >&2
  exit 1
fi

echo "ok: check-playwright-version-sync.sh"
