#!/usr/bin/env bash
# Linux launcher: starts the server if needed and opens the app in a browser window.
cd "$(dirname "$0")"
URL="http://localhost:${STUDIO_PORT:-8770}"
mkdir -p data
if ! curl -s "$URL/api/heartbeat" >/dev/null; then
  nohup python3 BE/server.py >data/server.log 2>&1 &
  for i in {1..50}; do curl -s "$URL/api/heartbeat" >/dev/null && break; sleep 0.1; done
fi
for b in chromium google-chrome-stable google-chrome brave-browser brave microsoft-edge; do
  if command -v "$b" >/dev/null; then
    "$b" --app="$URL" >/dev/null 2>&1 &
    exit 0
  fi
done
xdg-open "$URL"
