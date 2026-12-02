#! /usr/bin/env bash
#
# Fails if frontend/Dockerfile.playwright pins a different Playwright
# version than @playwright/test in frontend/package.json. The two must
# match exactly, or the npm package can't find the browser build the
# Docker image ships (see PR #1).

set -e

package_json="${1:-frontend/package.json}"
dockerfile="${2:-frontend/Dockerfile.playwright}"

npm_version=$(grep -oP '"@playwright/test":\s*"\K[^"]+' "$package_json")
image_version=$(grep -oP 'FROM mcr\.microsoft\.com/playwright:v\K[0-9.]+(?=-noble)' "$dockerfile")

if [[ "$npm_version" != "$image_version" ]]; then
  echo "Playwright version mismatch:" >&2
  echo "  @playwright/test in $package_json is $npm_version" >&2
  echo "  Dockerfile image in $dockerfile is v$image_version-noble" >&2
  echo "Update the Dockerfile's FROM tag to v${npm_version}-noble." >&2
  exit 1
fi

echo "Playwright versions in sync: $npm_version"
