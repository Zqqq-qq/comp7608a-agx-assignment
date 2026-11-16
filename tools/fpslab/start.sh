#!/bin/sh
set -eu
cd "$(dirname "$0")"
exec python3 server.py --port "${PORT:-8765}"
