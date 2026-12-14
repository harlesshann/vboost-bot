#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROFILE_DIR="$SCRIPT_DIR/chrome_profile"
mkdir -p "$PROFILE_DIR"

CHROME_BIN=""
if [[ "$OSTYPE" == "darwin"* ]]; then
  CHROME_BIN="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
else
  for candidate in google-chrome google-chrome-stable chromium chromium-browser; do
    if command -v "$candidate" >/dev/null 2>&1; then
      CHROME_BIN="$(command -v "$candidate")"
      break
    fi
  done
fi

if [[ -z "$CHROME_BIN" || ! -x "$CHROME_BIN" ]]; then
  echo "[ERROR] Google Chrome / Chromium tidak ditemukan."
  exit 1
fi

"$CHROME_BIN" \
  --remote-debugging-port=9223 \
  --user-data-dir="$PROFILE_DIR" \
  --no-first-run \
  --no-default-browser-check \
  "https://vboost.io" >/dev/null 2>&1 &

echo "Chrome DevTools dijalankan di port 9223 (profil: $PROFILE_DIR)"
