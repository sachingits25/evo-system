#!/usr/bin/env sh
# Evo System for macOS / Linux.  Usage:  ./start.sh          (local + Wi-Fi)
#                                       ./start.sh online   (also a public https link)
cd "$(dirname "$0")"
python3 -c "import openpyxl" 2>/dev/null || python3 -m pip install --quiet --user openpyxl || true
if [ "$1" = "online" ]; then
  command -v cloudflared >/dev/null || { echo "Install cloudflared first: https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/"; exit 1; }
  python3 server.py & SERVER=$!
  trap 'kill $SERVER' EXIT INT TERM
  sleep 2
  cloudflared tunnel --no-autoupdate --url http://127.0.0.1:${EVO_PORT:-8765}
else
  exec python3 server.py
fi
