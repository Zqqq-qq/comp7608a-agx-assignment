#!/bin/sh
set -eu
cd "$(dirname "$0")"
printf '\nFPS Lab 本地策略实验室\n启动后在浏览器打开 http://127.0.0.1:8765\n按 Control+C 停止。\n\n'
exec python3 server.py --port 8765
